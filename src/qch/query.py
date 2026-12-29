"""Public query presets and bounded SQL execution."""
import math, random, sqlite3, statistics, time
from .core import engine
from .models import QueryResult, CountResult, BenchmarkReport
from .exceptions import InvalidQuery, ResultLimitExceeded, QueryTimeout, QCHError
PATTERNS = {
    "GHZ_CHAIN": engine.GHZ,
    "BELL_PAIR": engine.BELL,
    "PARALLEL_CX": engine.PAIR,
    "RZ_SX": "MATCH x:RZ(a), y:SX(a) NEXT x -> y ON a RETURN MATCHES v,x,y,a",
    "SX_CX": "MATCH x:SX(a), y:CX(a,b) NEXT x -> y ON a RETURN MATCHES v,x,y,a,b",
    "SX_ECR": "MATCH x:SX(a), y:ECR(a,b) NEXT x -> y ON a RETURN MATCHES v,x,y,a,b",
}
STRATEGIES = ("relational_first","graph_first","integrated")

def integer(value, name, low=0, high=999999999):
    if type(value) is not int or not low<=value<=high:
        raise ValueError(f"{name} must be an integer in [{low}, {high}]")
    return value

def bounds(max_qubits=None,max_gates=None,max_depth=None,max_two_qubit_gates=None):
    vals={"width":max_qubits,"gates":max_gates,"depth":max_depth,"twoq":max_two_qubit_gates}
    return " and ".join(f"{key} <= {integer(val,key)}" for key,val in vals.items() if val is not None)

def pattern_query(pattern, **limits):
    if not isinstance(pattern,str) or pattern.upper() not in PATTERNS:
        raise InvalidQuery(f"Unknown preset: {pattern!r}")
    cond=bounds(**limits)
    return ("WHERE "+cond+"\n" if cond else "")+PATTERNS[pattern.upper()]

def compile_checked(text, profile):
    import re
    if not isinstance(text,str):raise InvalidQuery("Query must be text")
    m=re.match(r"^\s*from\s+circuits\s+profile\s+'([^']+)'",text,re.I)
    if m and m.group(1).lower()!=profile:raise InvalidQuery("Query profile differs from database profile")
    try:return engine.compile_query(text,profile)
    except (ValueError,TypeError,KeyError,IndexError) as e:raise InvalidQuery(str(e)) from e

def execute(con,text,profile,strategy="integrated",timeout=8,max_results=50000,counts=False):
    if strategy not in STRATEGIES:raise InvalidQuery("Unknown execution strategy")
    if isinstance(timeout,bool) or not isinstance(timeout,(int,float)) or not math.isfinite(timeout) or not 0<timeout<=300:raise ValueError("timeout must be in (0, 300] seconds")
    integer(max_results,"max_results",1,1000000)
    start=time.perf_counter()
    sql,args,pattern,cols=compile_checked(text,profile)
    if counts and not pattern:raise InvalidQuery("count_matches requires a graph pattern")
    stmts=[];size=None;unit=None;trace=();rows=();data={}
    # TEMP data is connection-local; main database can remain read-only.
    con.set_progress_handler(lambda:int(time.perf_counter()-start>timeout),2000)
    def run(s,values=()):
        stmts.append((s,tuple(values)))
        return con.execute(s,values)
    try:
        if not pattern:
            selected=sql.replace("SELECT v FROM","SELECT "+",".join(cols)+" FROM",1);values=args
        else:
            build,vals=pattern
            if strategy=="relational_first":
                run("CREATE TEMP TABLE budget_ids(v INTEGER PRIMARY KEY)")
                run("INSERT INTO budget_ids "+sql,args)
                size=run("SELECT count(*) FROM budget_ids").fetchone()[0];unit="candidate_versions"
                selected,values=build(True),vals
            elif strategy=="graph_first":
                run("CREATE TEMP TABLE witnesses AS "+build(False),vals)
                size=run("SELECT count(*) FROM witnesses").fetchone()[0];unit="witness_rows"
                selected,values="SELECT * FROM witnesses WHERE c0 IN ("+sql+")",args
            else:
                selected,values=build(False)+" AND n0.v IN ("+sql+")",vals+args
        if counts:
            selected="SELECT c0, count(*) FROM ("+selected+") GROUP BY c0 ORDER BY c0"
        cursor=run(selected,values);raw=cursor.fetchmany(max_results+1);cursor.close()
        if len(raw)>max_results:raise ResultLimitExceeded(f"More than {max_results} result rows; narrow the query or increase max_results")
        if counts:data=dict(raw)
        else:rows=tuple(sorted(raw))
        traces=[]
        for statement,params in stmts:
            candidate=statement
            if candidate.startswith("CREATE TEMP TABLE witnesses AS "):candidate=candidate[len("CREATE TEMP TABLE witnesses AS "):]
            elif candidate.startswith("INSERT INTO budget_ids "):candidate=candidate[len("INSERT INTO budget_ids "):]
            if candidate.startswith("SELECT "):
                traces.append("SQL stage: "+candidate)
                traces.extend(r[3] for r in con.execute("EXPLAIN QUERY PLAN "+candidate,params))
        trace=tuple(traces)
    except sqlite3.OperationalError as e:
        if "interrupted" in str(e).lower():raise QueryTimeout(f"Query exceeded {timeout} seconds") from e
        raise QCHError(str(e)) from e
    finally:
        con.set_progress_handler(None,0)
        con.execute("DROP TABLE IF EXISTS temp.budget_ids")
        con.execute("DROP TABLE IF EXISTS temp.witnesses")
        # No writes to main DB occurred; close the temp DML transaction.
        con.commit()
    elapsed=(time.perf_counter()-start)*1000
    common=dict(strategy=strategy,elapsed_ms=elapsed,intermediate_count=size,intermediate_unit=unit,sql=tuple(stmts),explain=trace)
    return CountResult(counts_by_circuit=data,**common) if counts else QueryResult(columns=tuple(cols),rows=rows,**common)

def compare(con,text,profile,repeats=5,timeout=30,mode="count",max_results=250000,seed=42):
    integer(repeats,"repeats",1,20)
    if mode not in ("count","witness"):raise ValueError("mode must be count or witness")
    # Validate text and timeout before recording actual runs.
    if not compile_checked(text,profile)[2]:raise InvalidQuery("compare_query_plans requires a graph pattern")
    if isinstance(timeout,bool) or not isinstance(timeout,(int,float)) or not math.isfinite(timeout) or not 0<timeout<=300:raise ValueError("Invalid timeout")
    integer(max_results,"max_results",1,1000000)
    rng=random.Random(seed);runs=[];reference=None;equal=True
    for i in range(repeats):
        order=list(STRATEGIES);rng.shuffle(order)
        for plan in order:
            t=time.perf_counter()
            try:
                r=execute(con,text,profile,plan,timeout,max_results,counts=mode=="count")
                answer=r.counts_by_circuit if mode=="count" else (r.columns,r.rows)
                if reference is None:reference=answer
                elif answer!=reference:equal=False
                runs.append(dict(iteration=i,strategy=plan,status="ok",elapsed_ms=r.elapsed_ms,matches=r.total_matches,intermediate_count=r.intermediate_count,intermediate_unit=r.intermediate_unit,sql=r.sql,explain=r.explain))
            except (QCHError,ValueError) as e:
                runs.append(dict(iteration=i,strategy=plan,status="timeout" if isinstance(e,QueryTimeout) else "error",elapsed_ms=(time.perf_counter()-t)*1000,error=str(e)))
    summary=[]
    for plan in STRATEGIES:
        items=[r for r in runs if r["strategy"]==plan];times=[r["elapsed_ms"] for r in items if r["status"]=="ok"]
        summary.append(dict(strategy=plan,successful=len(times),failed=len(items)-len(times),median_ms=statistics.median(times) if times else None,min_ms=min(times) if times else None,max_ms=max(times) if times else None))
    agreement=False if not equal else True if all(r["status"]=="ok" for r in runs) else None
    return BenchmarkReport(mode,repeats,timeout,agreement,runs,summary)
