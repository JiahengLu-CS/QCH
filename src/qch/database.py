"""Local SDK interface. One connection, one metric profile, one thread."""
import contextlib, json, os, sqlite3
from pathlib import Path
from .exceptions import *
from .models import Graph, ImportReport
from . import query as q
PROFILES=("static-v1","mqt-structural-v1")
SCHEMA=Path(__file__).parent/"core"/"schema.sql"
REQUIRED={"mm_version":{"v","source","source_key","artifact_key","profile","width","gates","depth","twoq"},"mm_node":{"v","id","kind","wire","op","arity","params"},"mm_edge":{"v","src","sp","dst","dp","q"},"mm_source":{"v","name","qasm"}}

def _importer():
    try:from .core import store
    except ImportError as e:raise ImportDependencyError("Circuit import requires qiskit==2.2.3; install the [import] extra") from e
    return store

def _profile(profile):
    if profile not in PROFILES:raise InvalidDatabase("Unsupported metric profile")
    return profile

class QCH:
    def __init__(self,con,path,profile,readonly):
        self._con=con;self.path=path;self.profile=profile;self.readonly=readonly;self._closed=False
    @classmethod
    def create(cls,path,*,profile="static-v1"):
        profile=_profile(profile)
        p=Path(path).expanduser().resolve() if str(path)!=":memory:" else None
        if p is not None:
            # Never replace an existing database; exclusive creation avoids races.
            with p.open("xb"):pass
        con=None
        try:
            con=sqlite3.connect(str(p) if p else ":memory:")
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("PRAGMA temp_store=FILE")
            ddl=SCHEMA.read_text(encoding="utf-8")
            if sqlite3.sqlite_version_info<(3,37):ddl=ddl.replace(" STRICT","")
            con.executescript(ddl)
            con.execute("CREATE TABLE qch_sdk_meta(key TEXT PRIMARY KEY,value TEXT NOT NULL)")
            con.executemany("INSERT INTO qch_sdk_meta VALUES(?,?)",[("schema_version","1"),("profile",profile)])
            con.commit()
            return cls(con,p,profile,False)
        except Exception:
            if con:con.close()
            if p:p.unlink(missing_ok=True)
            raise
    @classmethod
    def open(cls,path,*,readonly=True,profile=None):
        p=Path(path).expanduser().resolve()
        if not p.is_file():raise FileNotFoundError(p)
        con=sqlite3.connect(p.as_uri()+("?mode=ro" if readonly else "?mode=rw"),uri=True)
        try:
            con.execute("PRAGMA foreign_keys=ON")
            con.execute("PRAGMA temp_store=FILE")
            for table,cols in REQUIRED.items():
                actual={r[1] for r in con.execute(f"PRAGMA table_info({table})")}
                if not cols<=actual:raise InvalidDatabase("Missing or incompatible table: "+table)
            got=[r[0] for r in con.execute("SELECT DISTINCT profile FROM mm_version")]
            if len(got)>1:raise InvalidDatabase("Mixed profiles are not supported")
            meta={}
            if con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='qch_sdk_meta'").fetchone():
                meta=dict(con.execute("SELECT key,value FROM qch_sdk_meta"))
                if meta.get("schema_version")!="1":raise InvalidDatabase("Unsupported SDK schema version")
            inferred=got[0] if got else meta.get("profile") or profile
            if not inferred:raise InvalidDatabase("Empty legacy database: specify profile explicitly")
            if (profile and inferred!=profile) or (meta.get("profile") and inferred!=meta["profile"]):raise InvalidDatabase("Profile mismatch")
            return cls(con,p,_profile(inferred),readonly)
        except sqlite3.DatabaseError as e:
            con.close()
            raise InvalidDatabase(str(e)) from e
        except Exception:con.close();raise
    def _db(self):
        if self._closed:raise QCHError("Database is closed")
        return self._con
    def _write(self):
        con=self._db()
        if self.readonly:raise ReadOnlyError("Open with readonly=False to import circuits")
        return con
    def __enter__(self):self._db();return self
    def __exit__(self,*args):self.close()
    def close(self):
        if not self._closed:self._con.close();self._closed=True
    def info(self,*,exact_graph_counts=False):
        con=self._db()
        n,g,nodes=con.execute("SELECT count(*),coalesce(sum(gates),0),coalesce(sum(gates+2*width),0) FROM mm_version").fetchone()
        result=dict(circuits=n,gates=g,nodes=nodes,node_count_kind="derived",edges=None,profile=self.profile,database_size_bytes=self.path.stat().st_size if self.path else None)
        if exact_graph_counts:
            result.update(nodes=con.execute("SELECT count(*) FROM mm_node").fetchone()[0],edges=con.execute("SELECT count(*) FROM mm_edge").fetchone()[0],node_count_kind="actual")
        return result
    def validate(self,*,full=False):
        con=self._db()
        check=[r[0] for r in con.execute("PRAGMA integrity_check" if full else "PRAGMA quick_check")]
        violations=con.execute("PRAGMA foreign_key_check").fetchmany(101)
        return dict(ok=check==["ok"] and not violations,check=check,foreign_key_violations=violations[:100],truncated=len(violations)>100)
    def add_circuit(self,qasm,*,name,source="upload",source_key=None):
        con=self._write()
        if not isinstance(qasm,str) or not isinstance(name,str) or not name.strip():raise CircuitImportError("Expected QASM text and nonempty name")
        store=_importer()
        try:return store.add(con,qasm,name,source,source_key,self.profile)
        except Exception as e:raise CircuitImportError(str(e)) from e
    def import_qasm(self,path,*,name=None):
        p=Path(path).expanduser().resolve()
        return self.add_circuit(p.read_text(encoding="utf-8"),name=name or p.stem,source="file",source_key=str(p))
    def add_qiskit_circuit(self,circuit,*,name):
        self._write();_importer()
        from qiskit import qasm2
        try:text=qasm2.dumps(circuit)
        except Exception as e:raise CircuitImportError(str(e)) from e
        return self.add_circuit(text,name=name,source="qiskit")
    def import_database(self,path,*,limit=1000):
        con=self._write();q.integer(limit,"limit",1,10000)
        p=Path(path).expanduser().resolve()
        if not p.is_file():raise FileNotFoundError(p)
        if self.path is not None and os.path.samefile(self.path,p):raise ValueError("Source and destination must differ")
        records=[dict(source_key=k,status=s,detail=d) for k,s,d in _importer().migrate(con,p,limit,self.profile)]
        accepted=sum(x["status"]=="ok" for x in records)
        return ImportReport(len(records),accepted,len(records)-accepted,records)
    def list_circuits(self,*,limit=100,offset=0):
        return self.filter_circuits(limit=limit,offset=offset)
    def filter_circuits(self,*,limit=100,offset=0,**limits):
        q.integer(limit,"limit",1,10000);q.integer(offset,"offset")
        cond=q.bounds(**limits)
        sql,args=q.engine.budget(cond,self.profile)
        rows=self._db().execute("SELECT m.v,s.name,m.width,m.gates,m.depth,m.twoq,m.source,m.source_key,m.artifact_key FROM mm_version m JOIN mm_source s USING(v) WHERE m.v IN ("+sql+") ORDER BY m.v LIMIT ? OFFSET ?",args+[limit,offset])
        return [self._circuit(r) for r in rows]
    @staticmethod
    def _circuit(r):
        return dict(zip(("circuit_id","name","num_qubits","gate_count","depth","two_qubit_gate_count","source","source_key","artifact_sha256"),r))
    def get_circuit(self,circuit_id):
        v=q.integer(circuit_id,"circuit_id",1)
        row=self._db().execute("SELECT m.v,s.name,m.width,m.gates,m.depth,m.twoq,m.source,m.source_key,m.artifact_key FROM mm_version m JOIN mm_source s USING(v) WHERE m.v=?",(v,)).fetchone()
        if row is None:raise CircuitNotFound(v)
        return self._circuit(row)
    def get_metrics(self,circuit_id):
        row=self.get_circuit(circuit_id)
        return {k:row[k] for k in ("num_qubits","gate_count","depth","two_qubit_gate_count")}
    def compare_metrics(self,circuit_ids):
        return [dict(circuit_id=v,**self.get_metrics(v)) for v in circuit_ids]
    def aggregate_metrics(self,**limits):
        sql,args=q.engine.budget(q.bounds(**limits),self.profile)
        row=self._db().execute("SELECT count(*),avg(width),avg(gates),avg(depth),avg(twoq) FROM mm_version WHERE v IN ("+sql+")",args).fetchone()
        return dict(zip(("circuits","mean_qubits","mean_gates","mean_depth","mean_twoq"),row))
    def get_qasm(self,circuit_id):
        self.get_circuit(circuit_id)
        return self._db().execute("SELECT qasm FROM mm_source WHERE v=?",(circuit_id,)).fetchone()[0]
    def get_import_notes(self,circuit_id):
        self.get_circuit(circuit_id);con=self._db()
        if not con.execute("SELECT 1 FROM sqlite_master WHERE name='mm_import_notes'").fetchone():return None
        r=con.execute("SELECT notes FROM mm_import_notes WHERE v=?",(circuit_id,)).fetchone()
        return json.loads(r[0]) if r else None
    def get_nodes(self,circuit_id,*,limit=100,offset=0):
        self.get_circuit(circuit_id);q.integer(limit,"limit",1,10000);q.integer(offset,"offset")
        return [dict(id=i,kind=k,wire=w,operator=op,arity=a,params=json.loads(p)) for i,k,w,op,a,p in self._db().execute("SELECT id,kind,wire,op,arity,params FROM mm_node WHERE v=? ORDER BY id LIMIT ? OFFSET ?",(circuit_id,limit,offset))]
    @staticmethod
    def _edge(r):return dict(zip(("src","src_port","dst","dst_port","wire"),r))
    def get_edges(self,circuit_id,*,limit=100,offset=0):
        self.get_circuit(circuit_id);q.integer(limit,"limit",1,10000);q.integer(offset,"offset")
        return [self._edge(r) for r in self._db().execute("SELECT src,sp,dst,dp,q FROM mm_edge WHERE v=? ORDER BY src,sp LIMIT ? OFFSET ?",(circuit_id,limit,offset))]
    def get_gates(self,circuit_id,*,limit=100,offset=0):
        self.get_circuit(circuit_id);q.integer(limit,"limit",1,10000);q.integer(offset,"offset")
        con=self._db();data=[]
        for i,op,a,p in con.execute("SELECT id,op,arity,params FROM mm_node WHERE v=? AND kind='G' ORDER BY id LIMIT ? OFFSET ?",(circuit_id,limit,offset)):
            wires=[r[0] for r in con.execute("SELECT q FROM mm_edge WHERE v=? AND dst=? ORDER BY dp",(circuit_id,i))]
            data.append(dict(id=i,operator=op,arity=a,params=json.loads(p),wires=wires))
        return data
    def _adjacent(self,circuit_id,node_id,forward):
        self.get_circuit(circuit_id);q.integer(node_id,"node_id",-4096);col="src" if forward else "dst"
        if not self._db().execute("SELECT 1 FROM mm_node WHERE v=? AND id=?",(circuit_id,node_id)).fetchone():raise KeyError(node_id)
        return [self._edge(r) for r in self._db().execute(f"SELECT src,sp,dst,dp,q FROM mm_edge WHERE v=? AND {col}=? ORDER BY src,sp",(circuit_id,node_id))]
    def get_predecessors(self,circuit_id,node_id):return self._adjacent(circuit_id,node_id,False)
    def get_successors(self,circuit_id,node_id):return self._adjacent(circuit_id,node_id,True)
    def get_dag(self,circuit_id,*,max_nodes=10000,max_edges=10000):
        q.integer(max_nodes,"max_nodes",1,10000);q.integer(max_edges,"max_edges",1,10000)
        self.get_circuit(circuit_id);con=self._db()
        if con.execute("SELECT count(*) FROM mm_node WHERE v=?",(circuit_id,)).fetchone()[0]>max_nodes or con.execute("SELECT count(*) FROM mm_edge WHERE v=?",(circuit_id,)).fetchone()[0]>max_edges:raise ResultLimitExceeded("DAG exceeds limit; use paged get_nodes/get_edges")
        return Graph(circuit_id,self.get_nodes(circuit_id,limit=max_nodes),self.get_edges(circuit_id,limit=max_edges))
    def get_subgraph(self,circuit_id,node_ids):
        self.get_circuit(circuit_id)
        ids=tuple(dict.fromkeys(q.integer(i,"node_id",-4096) for i in node_ids))
        if not 1<=len(ids)<=400:raise ValueError("Select 1–400 nodes")
        marks=",".join("?" for _ in ids);con=self._db()
        nodes=[dict(id=i,kind=k,wire=w,operator=op,arity=a,params=json.loads(p)) for i,k,w,op,a,p in con.execute(f"SELECT id,kind,wire,op,arity,params FROM mm_node WHERE v=? AND id IN ({marks}) ORDER BY id",(circuit_id,*ids))]
        if len(nodes)!=len(ids):raise KeyError("Unknown node ID")
        edges=[self._edge(r) for r in con.execute(f"SELECT src,sp,dst,dp,q FROM mm_edge WHERE v=? AND src IN ({marks}) AND dst IN ({marks}) ORDER BY src,sp",(circuit_id,*ids,*ids))]
        return Graph(circuit_id,nodes,edges)
    def query(self,text,*,strategy="integrated",timeout=8,max_results=50000):
        return q.execute(self._db(),text,self.profile,strategy,timeout,max_results)
    def match_pattern(self,pattern,*,strategy="integrated",timeout=8,max_results=50000,**limits):
        return self.query(q.pattern_query(pattern,**limits),strategy=strategy,timeout=timeout,max_results=max_results)
    def count_matches(self,pattern=None,*,query=None,strategy="integrated",timeout=8,max_results=100000,**limits):
        if (pattern is None)==(query is None) or (query is not None and limits):raise ValueError("Specify a preset with limits, or query text")
        text=query if query is not None else q.pattern_query(pattern,**limits)
        return q.execute(self._db(),text,self.profile,strategy,timeout,max_results,counts=True)
    def compare_query_plans(self,text,*,repeats=5,timeout=30,mode="count",max_results=250000,seed=42):
        return q.compare(self._db(),text,self.profile,repeats,timeout,mode,max_results,seed)
