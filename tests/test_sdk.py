from contextlib import closing
import hashlib, importlib.util, shutil, sqlite3, tempfile, unittest
from pathlib import Path
from qch import *
from qch.query import PATTERNS
SAMPLE=Path(__file__).resolve().parents[1]/"examples"/"constructed.db"
QASM='OPENQASM 2.0; include "qelib1.inc"; qreg q[3]; h q[0]; cx q[0],q[1]; cx q[1],q[2];'
QISKIT=importlib.util.find_spec("qiskit") is not None
class SDKTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/"sample.db";shutil.copyfile(SAMPLE,self.path)
        self.sha=hashlib.sha256(self.path.read_bytes()).hexdigest();self.db=QCH.open(self.path)
    def tearDown(self):
        self.db.close();self.assertEqual(self.sha,hashlib.sha256(self.path.read_bytes()).hexdigest());self.tmp.cleanup()
    def test_open_create(self):
        self.assertEqual(self.db.profile,"static-v1")
        with QCH.create(Path(self.tmp.name)/"new.db",profile="mqt-structural-v1") as x:self.assertEqual(x.info()["circuits"],0)
        with QCH.open(Path(self.tmp.name)/"new.db") as x:self.assertEqual(x.profile,"mqt-structural-v1")
        with self.assertRaises(FileExistsError):QCH.create(self.path)
        with self.assertRaises(FileNotFoundError):QCH.open(Path(self.tmp.name)/"missing")
    def test_readonly(self):
        with self.assertRaises(ReadOnlyError):self.db.add_circuit(QASM,name="x")
    def test_validate(self):
        self.assertTrue(self.db.validate()["ok"])
        self.assertEqual(self.db.info(exact_graph_counts=True)["circuits"],9)
    def test_metrics_and_pagination(self):
        self.assertEqual(self.db.get_metrics(1),dict(num_qubits=3,gate_count=3,depth=3,two_qubit_gate_count=2))
        self.assertEqual(len(self.db.list_circuits(limit=2,offset=1)),2)
        self.assertEqual(self.db.list_circuits(limit=2,offset=1)[0]["circuit_id"],2)
        self.assertEqual(len(self.db.filter_circuits(max_qubits=2)),0)
        self.assertEqual(self.db.aggregate_metrics(max_qubits=2)["circuits"],0)
        self.assertEqual(len(self.db.compare_metrics([1,2])),2)
        with self.assertRaises(CircuitNotFound):self.db.get_metrics(99)
    def test_graph(self):
        g=self.db.get_dag(1);self.assertEqual(len(g.nodes),9);self.assertEqual(len(g.edges),8)
        self.assertEqual(self.db.get_gates(1)[1]["wires"],[0,1])
        self.assertEqual(len(self.db.get_subgraph(4,[0,1]).edges),2)
        self.assertEqual(len(self.db.get_successors(4,0)),2)
        self.assertEqual(len(self.db.get_predecessors(4,1)),2)
        self.assertEqual(self.db.get_nodes(1,limit=1,offset=1)[0]["id"],-2)
        with self.assertRaises(ResultLimitExceeded):self.db.get_dag(1,max_nodes=1)
    def test_plans(self):
        for plan in STRATEGIES:
            r=self.db.match_pattern("GHZ_CHAIN",max_qubits=3,max_depth=3,max_two_qubit_gates=2,strategy=plan)
            self.assertEqual([x["v"] for x in r.records()],[1,3])
            self.assertEqual(r.total_matches,2)
            c=self.db.count_matches("GHZ_CHAIN",max_qubits=3,max_depth=3,max_two_qubit_gates=2,strategy=plan)
            self.assertEqual(c.counts_by_circuit,{1:1,3:1})
        r=self.db.compare_query_plans(PATTERNS["GHZ_CHAIN"],repeats=3,mode="witness")
        self.assertTrue(r.agreement);self.assertEqual(len(r.runs),9)
        c=self.db.compare_query_plans(PATTERNS["GHZ_CHAIN"],repeats=2)
        self.assertTrue(c.agreement)
    def test_limits_and_errors(self):
        with self.assertRaises(ResultLimitExceeded):self.db.match_pattern("GHZ_CHAIN",max_results=1)
        with self.assertRaises(InvalidQuery):self.db.query("DROP TABLE mm_version")
        with self.assertRaises(InvalidQuery):self.db.query("FROM CIRCUITS PROFILE 'mqt-structural-v1' "+PATTERNS["GHZ_CHAIN"])
        with self.assertRaises(ValueError):self.db.filter_circuits(max_gates="1 OR 1=1")
        self.assertEqual(self.db.count_matches("GHZ_CHAIN",max_qubits=1).total_matches,0)
        self.assertEqual(self.db.query("SELECT v, gates FROM mm_version WHERE width <= 3").columns,("v","gates"))
        self.assertEqual(self.db.count_matches("GHZ_CHAIN").total_matches,5)
    def test_mock_native_queries(self):
        # Constructed SQL records with MQT profile; this does not test the parser.
        p=Path(__file__).with_name("native_fixture.db")
        before=p.read_bytes()
        with QCH.open(p) as db:
            self.assertEqual(db.profile,"mqt-structural-v1")
            for pattern in ("RZ_SX","SX_CX","SX_ECR"):
                for strategy in STRATEGIES:
                    self.assertEqual(db.count_matches(pattern,strategy=strategy).counts_by_circuit,{1:3})
                    self.assertEqual(db.match_pattern(pattern,strategy=strategy).total_matches,3)
            self.assertTrue(db.compare_query_plans(PATTERNS["RZ_SX"],repeats=1).agreement)
        self.assertEqual(p.read_bytes(),before)
    def test_profile_conflict(self):
        with self.assertRaises(InvalidDatabase):QCH.open(self.path,profile="mqt-structural-v1")
        p=Path(self.tmp.name)/"invalid.db"
        with closing(sqlite3.connect(p)) as c, c:c.execute("CREATE TABLE foo(x)")
        with self.assertRaises(InvalidDatabase):QCH.open(p)
    def test_context_closed(self):
        with QCH.open(self.path) as d:self.assertEqual(d.info()["circuits"],9)
        with self.assertRaises(QCHError):d.info()
    @unittest.skipUnless(QISKIT,"Qiskit optional import dependency not installed")
    def test_import_qasm(self):
        with QCH.create(Path(self.tmp.name)/"built.db") as db:
            v=db.add_circuit(QASM,name="GHZ")
            self.assertEqual(db.get_qasm(v),QASM)
            self.assertEqual(db.add_circuit(QASM,name="GHZ"),v)
            self.assertEqual(db.get_metrics(v)["gate_count"],3)
            self.assertEqual(db.match_pattern("GHZ_CHAIN").total_matches,1)
    @unittest.skipUnless(QISKIT,"Qiskit optional import dependency not installed")
    def test_native_import_migration(self):
        with QCH.create(Path(self.tmp.name)/"native.db",profile="mqt-structural-v1") as db:
            text='OPENQASM 2.0; include "qelib1.inc"; qreg q[2]; creg c[2]; rz(pi/2) q[0]; sx q[0]; cx q[0],q[1]; barrier q; measure q -> c;'
            v=db.add_circuit(text,name="native")
            self.assertEqual(db.count_matches("RZ_SX").total_matches,1)
            self.assertEqual(db.get_import_notes(v)["measurement_count"],2)
            with self.assertRaises(CircuitImportError):db.add_circuit('OPENQASM 2.0; include "qelib1.inc"; qreg q[1]; creg c[1]; measure q[0] -> c[0]; x q[0];',name="bad")
        old=Path(self.tmp.name)/"legacy.db"
        with closing(sqlite3.connect(old)) as c, c:
            c.execute("CREATE TABLE circuits(id INTEGER,name TEXT,qasm TEXT)")
            c.execute("INSERT INTO circuits VALUES(1,'GHZ',?)",(QASM,))
        with QCH.create(Path(self.tmp.name)/"migrated.db") as db:
            self.assertEqual(db.import_database(old).accepted,1)
    @unittest.skipUnless(QISKIT,"Qiskit optional import dependency not installed")
    def test_qiskit_adapter(self):
        from qiskit import QuantumCircuit
        qc=QuantumCircuit(3);qc.h(0);qc.cx(0,1);qc.cx(1,2)
        with QCH.create(":memory:") as db:
            v=db.add_qiskit_circuit(qc,name="GHZ")
            self.assertEqual(db.get_metrics(v)["depth"],3)
if __name__=="__main__":unittest.main()
