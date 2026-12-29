"""Small closed QCH-QL grammar. Only generated aliases and bound values enter SQL."""
import re,itertools,time
GHZ="""MATCH h:H(a), x:CX(a,b), y:CX(b,c)
NEXT h -> x ON a, x -> y ON b
DISTINCT WIRES (a,b,c)
RETURN MATCHES v,h,x,y,a,b,c"""
BELL="""MATCH h:H(a), x:CX(a,b)
NEXT h -> x ON a
RETURN MATCHES v,h,x,a,b"""
PAIR="""MATCH x:CX(a,b), y:CX(a,b)
NEXT x -> y ON a, x -> y ON b
RETURN MATCHES v,x,y,a,b"""
PLANS=['Relational-first','Graph-first','Integrated SQL']
def budget(s,profile="static-v1"):
    if profile not in ("static-v1","mqt-structural-v1"):raise ValueError("Unknown metric profile")
    clauses=["profile=?"]
    args=[profile]
    if s:
        for term in re.split(r'\s+and\s+',s.strip()):
            m=re.fullmatch(r'(width|depth|twoq|gates|v)\s*(<=|>=|=|<|>)\s*(\d{1,9})',term)
            if not m: raise ValueError('Expected numeric predicates joined by AND')
            clauses.append(m[1]+m[2]+'?')
            args.append(int(m[3]))
    return 'SELECT v FROM mm_version WHERE '+' AND '.join(clauses),args

def compile_query(text,profile="static-v1"):
    if len(text)>3000: raise ValueError('Query too long')
    s=' '.join(text.lower().split()).removesuffix(';')
    rel=re.fullmatch(r'select (.+?) from mm_version(?: where (.*))?',s)
    if rel:
        cols=[x.strip() for x in rel[1].split(',')]
        if len(set(cols))!=len(cols) or not set(cols)<=set('v width depth gates twoq'.split()):
            raise ValueError('Select unique columns v, width, depth, gates, twoq')
        sql,args=budget(rel[2],profile)
        return sql,args,None,cols
    prefix=re.match(r"^from circuits(?: profile '([^']+)')? ",s)
    if prefix:
        if prefix[1] is not None: profile=prefix[1]
        s=s[prefix.end():]
    m=re.fullmatch(r'(?:where (.+?) )?match (.+?)(?: next (.+?))?(?: distinct wires\s*\(([^()]*)\))? return matches (.+)',s)
    if not m: raise ValueError('Use MATCH … [NEXT …] RETURN MATCHES v,…')
    sql,args=budget(m[1],profile)
    gates={}; wires={}; tables=[]; cond=[]; vals=[]; fields={'v':'n0.v'}
    for i,term in enumerate(re.split(r'(?<=\))\s*,\s*',m[2])):
        g=re.fullmatch(r'([a-z]\w*)\s*:\s*([a-z]\w*)\s*\(([\w ,]+)\)',term)
        if not g or g[1] in fields or i>=6: raise ValueError('Use 1–6 uniquely named gates')
        name,op,qs=g.groups()
        qs=[q.strip() for q in qs.split(',')]
        if len(qs)>4 or len(set(qs))!=len(qs): raise ValueError('Use 1–4 distinct operands')
        n=f'n{i}'
        gates[name]=(n,qs)
        fields[name]=n+'.id'
        tables.append('mm_node '+n)
        cond.extend([n+".kind='G'",n+'.op=?',n+'.arity=?'])
        vals.extend([op,len(qs)])
        if i: cond.append(n+'.v=n0.v')
        for j,q in enumerate(qs):
            if not re.fullmatch(r'[a-z]\w*',q) or q in gates or q=='v': raise ValueError('Invalid wire name')
            e=f'e{i}_{j}'
            tables.append('mm_edge '+e)
            cond.extend([e+'.v=n0.v',e+'.dst='+n+'.id',e+'.dp='+str(j)])
            if q in wires: cond.append(e+'.q='+fields[q])
            else: fields[q]=e+'.q'
            wires[name,q]=e
            wires[q]=True
    net={a:set() for a in gates}
    for term in re.split(r'\s*,\s*',m[3]) if m[3] else []:
        link=re.fullmatch(r'(\w+)\s*->\s*(\w+) on (\w+)',term)
        if not link: raise ValueError('Use NEXT x -> y ON b')
        a,b,q=link.groups()
        if a==b or (a,q) not in wires or (b,q) not in wires: raise ValueError('Both gates must use the NEXT wire')
        n,qs=gates[a]
        edge=wires[b,q]
        cond.extend([edge+'.src='+n+'.id',edge+'.sp='+str(qs.index(q))])
        net[a].add(b);net[b].add(a)
    seen={next(iter(net))}
    for _ in net: seen.update(set().union(*(net[x] for x in seen)))
    if len(seen)!=len(net): raise ValueError('Connect all gates with NEXT')
    qnames=[q for q in wires if isinstance(q,str)]
    if m[4] is not None and sorted(x.strip() for x in m[4].split(','))!=sorted(qnames):
        raise ValueError('List every distinct wire exactly once')
    for group in [gates,qnames]:
        for a,b in itertools.combinations(group,2): cond.append(fields[a]+'<>'+fields[b])
    cols=[x.strip() for x in m[5].split(',')]
    if cols[0]!='v' or sorted(cols)!=sorted(fields): raise ValueError('Return v first, then all gate and wire variables')
    def build(first):
        frm=', '.join(tables)
        if first:
            frm='budget_ids z CROSS JOIN '+frm
        return ('SELECT '+', '.join(fields[k]+' AS c'+str(i) for i,k in enumerate(cols))+
                ' FROM '+frm+' WHERE '+('z.v=n0.v AND ' if first else '')+' AND '.join(cond))
    return sql,args,(build,vals),cols

def run(db,text,plan,seconds=8,profile="static-v1",max_rows=50000):
    if not 1<=max_rows<=1000000:raise ValueError("Invalid bounded result limit")
    sql,args,pattern,cols=compile_query(text,profile)
    if plan not in PLANS: raise ValueError('Unknown plan')
    statements=[]
    def execute(s,values=()):
        statements.append((s,values))
        return db.execute(s,values)
    start=time.perf_counter()
    db.set_progress_handler(lambda:int(time.perf_counter()-start>seconds),5000)
    try:
        if not pattern:
            query=sql.replace('SELECT v FROM','SELECT '+','.join(cols)+' FROM')
            cursor=execute(query,args)
            size=None
        else:
            build,vals=pattern
            if plan==PLANS[0]:
                execute('CREATE TEMP TABLE budget_ids(v INTEGER PRIMARY KEY)')
                execute('INSERT INTO budget_ids '+sql,args)
                size=execute('SELECT count(*) FROM budget_ids').fetchone()[0]
                cursor=execute(build(True),vals)
            elif plan==PLANS[1]:
                execute('CREATE TEMP TABLE witnesses AS '+build(False),vals)
                size=execute('SELECT count(*) FROM witnesses').fetchone()[0]
                cursor=execute('SELECT * FROM witnesses WHERE c0 IN ('+sql+')',args)
            else:
                size=None
                cursor=execute(build(False)+' AND n0.v IN ('+sql+')',vals+args)
        rows=cursor.fetchmany(max_rows+1)
        if len(rows)>max_rows: raise ValueError(f"Result limit exceeded ({max_rows:,} rows). Narrow the query or increase the benchmark limit.")
        ms=(time.perf_counter()-start)*1000
        traces=[]
        for s,values in statements:
            if s.startswith('CREATE TEMP TABLE witnesses'): s=s.split(' AS ',1)[1]
            if s.startswith('INSERT INTO budget_ids '): s=s[23:]
            if s.startswith('SELECT'):
                traces.extend(x[3] for x in db.execute('EXPLAIN QUERY PLAN '+s,values))
        return dict(columns=cols,rows=sorted(rows),ms=ms,size=size,plan=plan,sql=statements,trace=traces)
    finally:
        db.set_progress_handler(None,0)
        db.execute('DROP TABLE IF EXISTS temp.budget_ids')
        db.execute('DROP TABLE IF EXISTS temp.witnesses')
