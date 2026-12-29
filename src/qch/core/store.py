"""One independent SQLite snapshot. Source databases are never opened for writing."""
import sqlite3, hashlib, json, re
from pathlib import Path
from qiskit import qasm2

def connect(path=':memory:'):
    con=sqlite3.connect(path)
    con.execute('PRAGMA foreign_keys=ON')
    if not con.execute("SELECT 1 FROM sqlite_master WHERE name='mm_version'").fetchone():
        con.executescript(Path(__file__).with_name('schema.sql').read_text(encoding='utf-8').replace(' STRICT','') if sqlite3.sqlite_version_info < (3,37,0) else Path(__file__).with_name('schema.sql').read_text(encoding='utf-8'))
    return con

def parse(text):
    # Flat, explicit gate applications. Never expand includes supplied by a user.
    if len(text)>2_000_000:
        raise ValueError('Input exceeds 2 million characters')
    clean=re.sub(r'//[^\n]*','',text)
    parts=[s.strip() for s in clean.split(';') if s.strip()]
    if parts[:1]!=['OPENQASM 2.0'] or not clean.strip().endswith(';'):
        raise ValueError('Expected OPENQASM 2.0 and complete statements')
    width=0
    for s in parts[1:]:
        if s=='include "qelib1.inc"':
            continue
        decl=re.fullmatch(r'qreg\s+[a-z]\w*\s*\[\s*([0-9]+)\s*\]',s)
        if decl:
            width+=int(decl[1])
            continue
        if not re.fullmatch(r'(?:[a-z]\w*|U|CX)(?:\s*\([\d.,+*/()^\s pieE-]+\)\s*|\s+)[a-z]\w*\s*\[\s*\d+\s*\](?:\s*,\s*[a-z]\w*\s*\[\s*\d+\s*\])*',s) or s.split()[0] in ('include','barrier','reset','measure','creg','opaque'):
            raise ValueError('Unsupported static-v1 statement: '+s[:70])
    if not 1<=width<=4096 or len(parts)>100005:
        raise ValueError('Width or statement limit exceeded')
    qc=qasm2.loads(clean,include_path=())
    ops=[]
    for inst in qc.data:
        op=inst.operation
        wires=[qc.find_bit(q).index for q in inst.qubits]
        if inst.clbits or op.name in ('barrier','reset','measure') or len(set(wires))!=len(wires):
            raise ValueError('Not a static gate')
        ops.append((op.name,wires,json.dumps([float(p) for p in op.params],allow_nan=False)))
    return width,ops


PROFILES=("static-v1","mqt-structural-v1")

def load_mqt_qasm(text):
    """Use only known Qiskit extension gates when their declarations are missing."""
    clean=re.sub(r'//[^\n]*','',text)
    if any(x.strip()!='"qelib1.inc"' for x in re.findall(r'\binclude\s+([^;]*);',clean)):
        raise ValueError("Unsupported include; only qelib1.inc is allowed")
    declared=set(re.findall(r'\b(?:gate|opaque)\s+([A-Za-z_]\w*)',clean))
    known={x.name for x in qasm2.LEGACY_CUSTOM_INSTRUCTIONS if x.builtin and x.name!="delay"}
    custom=tuple(x for x in qasm2.LEGACY_CUSTOM_INSTRUCTIONS if x.name in known-declared)
    return qasm2.loads(clean,include_path=(),custom_instructions=custom)

def parse_mqt(text):
    """Gate-only structural projection; preserves original QASM separately.
    Opaque gates keep name, operands and parameters, not inferred semantics.
    """
    from qiskit.circuit import Gate
    if not isinstance(text,str) or len(text)>10_000_000:
        raise ValueError("MQT QASM must be text of at most 10 million characters")
    clean=re.sub(r'//[^\n]*','',text)
    # Strictly permit only the bundled standard include, never local includes.
    if any(x.strip()!='"qelib1.inc"' for x in re.findall(r'\binclude\s+([^;]*);',clean)):
        raise ValueError("Unsupported include; only qelib1.inc is allowed")
    widths=[int(x) for x in re.findall(r'\bqreg\s+[A-Za-z_]\w*\s*\[\s*(\d+)\s*\]\s*;',clean)]
    if not widths or not 1<=sum(widths)<=4096:
        raise ValueError("Width limit exceeded or missing quantum register")
    qc=load_mqt_qasm(clean)
    if not 1<=qc.num_qubits<=4096 or len(qc.data)>500000:
        raise ValueError("Width or expanded instruction limit exceeded")
    ops=[]; indices=[]; measurements=[]; barriers=[]; opaque={}; seen_measure=False
    for i,inst in enumerate(qc.data):
        op=inst.operation
        wires=[qc.find_bit(q).index for q in inst.qubits]
        if op.name=='barrier':
            barriers.append({"instruction":i,"qubits":wires})
            continue
        if op.name=='measure':
            seen_measure=True
            measurements.append({"instruction":i,"qubits":wires,"clbits":[qc.find_bit(c).index for c in inst.clbits]})
            continue
        if seen_measure:
            raise ValueError("Non-terminal measurement: operation follows a measurement")
        if inst.clbits or getattr(op,'condition',None) is not None or not isinstance(op,Gate):
            raise ValueError("Unsupported dynamic/non-gate operation: "+op.name)
        if not wires or len(wires)!=len(set(wires)):
            raise ValueError("Invalid gate operands")
        if type(op) is Gate:
            opaque[op.name]=opaque.get(op.name,0)+1
        ops.append((op.name,wires,json.dumps([float(p) for p in op.params],allow_nan=False)))
        indices.append(i)
    notes={"raw_instruction_count":len(qc.data),"classical_bits":qc.num_clbits,
           "measurement_count":len(measurements),"barrier_count":len(barriers),
           "opaque_gate_counts":opaque,"gate_to_instruction":indices,
           "measurements":measurements,"barriers":barriers}
    return qc.num_qubits,ops,notes

def parse_profile(text,profile):
    if profile=='static-v1':
        n,ops=parse(text);return n,ops,None
    if profile=='mqt-structural-v1':return parse_mqt(text)
    raise ValueError("Unsupported profile: "+profile)

def add(con,text,name,source='upload',key=None,profile='static-v1'):
    n,ops,notes=parse_profile(text,profile)
    m=len(ops)
    digest=hashlib.sha256(text.encode()).hexdigest()
    key=str(key if key is not None else name)
    existing=con.execute('SELECT v FROM mm_version WHERE source=? AND source_key=? AND artifact_key=? AND profile=?',(source,key,digest,profile)).fetchone()
    if existing:
        return existing[0]
    with con:
        v=con.execute('INSERT INTO mm_version VALUES(NULL,?,?,?,?,?,?,?,?)',
            (source,key,digest,profile,n,m,0,sum(len(o[1])==2 for o in ops))).lastrowid
        con.execute('INSERT INTO mm_source VALUES(?,?,?)',(v,name,text))
        if notes is not None:
            con.execute('CREATE TABLE IF NOT EXISTS mm_import_notes(v INTEGER PRIMARY KEY REFERENCES mm_version ON DELETE CASCADE, notes TEXT NOT NULL)')
            con.execute('INSERT INTO mm_import_notes VALUES(?,?)',(v,json.dumps(notes,separators=(',',':'))))
        con.executemany('INSERT INTO mm_node VALUES(?,?,?,?,?,?,?)',
           ((v,i,'G',None,g,len(qs),p) for i,(g,qs,p) in enumerate(ops)))
        con.executemany('INSERT INTO mm_node VALUES(?,?,?,?,?,?,?)',
           ((v,j,k,q,None,1,'[]') for q in range(n) for j,k in [(q-n,'IN'),(m+q,'OUT')]))
        last=[(q-n,0) for q in range(n)]
        level=[0]*n
        def edges():
            for i,(_,qs,_) in enumerate(ops):
                layer=1+max(level[q] for q in qs)
                for port,q in enumerate(qs):
                    yield v,*last[q],i,port,q
                    last[q]=(i,port)
                    level[q]=layer
            for q in range(n):
                yield v,*last[q],m+q,0,q
        con.executemany('INSERT INTO mm_edge VALUES(?,?,?,?,?,?)',edges())
        con.execute('UPDATE mm_version SET depth=? WHERE v=?',(max(level),v))
        got=con.execute('SELECT gate_index,operand,q FROM mm_gate WHERE v=? ORDER BY 1,2',(v,))
        expected=((i,j,q) for i,(_,qs,_) in enumerate(ops) for j,q in enumerate(qs))
        from itertools import zip_longest
        if any(a!=b for a,b in zip_longest(got,expected)):
            raise ValueError('Wire round-trip mismatch')
    return v

def migrate(con,path,limit=1000,profile="static-v1"):
    from contextlib import closing
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as src:
        src.execute('PRAGMA query_only=ON')
        versioned=src.execute("SELECT 1 FROM sqlite_master WHERE name='circuit_versions'").fetchone()
        sql=("SELECT c.id,c.name,c.qasm,x.id FROM circuits c LEFT JOIN circuit_versions x ON x.circuit_id=c.id ORDER BY c.id,x.id"
             if versioned else 'SELECT id,name,qasm,NULL FROM circuits ORDER BY id')
        for cid,name,text,vid in src.execute(sql+' LIMIT ?',(limit,)):
            key='v:'+str(vid) if vid is not None else 'c:'+str(cid)
            try:
                v=add(con,text,name,'qch:'+str(Path(path).resolve()),key,profile=profile)
            except (ValueError,TypeError,qasm2.QASM2Error,OverflowError) as e:
                yield key,'excluded',str(e)[:160]
            else:
                yield key,'ok',v

def seed(con):
    for file in sorted(Path(__file__).with_name('examples').glob('*.qasm')):
        add(con,file.read_text(encoding='utf-8'),file.stem,'fixture')

if __name__=='__main__':
    import argparse,csv,sys
    p=argparse.ArgumentParser()
    p.add_argument('source')
    p.add_argument('output')
    p.add_argument('--limit',type=int,default=1000)
    p.add_argument('--profile',choices=PROFILES,default='static-v1')
    args=p.parse_args()
    if not Path(args.source).is_file() or Path(args.output).exists() or args.limit<1:
        p.error('Choose an existing source, a NEW output path and a positive limit')
    db=connect(args.output)
    csv.writer(sys.stdout).writerows(migrate(db,args.source,args.limit,args.profile))
    db.close()
