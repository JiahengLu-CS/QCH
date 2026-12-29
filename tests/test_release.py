"""Public CLI and release regression tests (no Qiskit needed)."""
from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest

from qch import QCH, InvalidDatabase, pattern_query, __version__
from qch.cli import main


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.sample = self.root / "sample with spaces.db"
        status, _ = self.run_cli("sample", self.sample)
        self.assertEqual(status, 0)
        self.original = self.sample.read_bytes()

    def run_cli(self, *args):
        with redirect_stdout(io.StringIO()) as out, redirect_stderr(io.StringIO()) as err:
            status = main([str(a) for a in args])
        return status, json.loads(out.getvalue()) if out.getvalue() else err.getvalue()

    def test_version_and_sample(self):
        self.assertEqual(__version__, "0.1.1")
        self.assertEqual(self.run_cli("info", self.sample)[1]["circuits"], 9)
        self.assertEqual(self.run_cli("validate", self.sample)[0], 0)
        self.assertEqual(self.run_cli("sample", self.sample)[0], 1)
        self.assertEqual(self.sample.read_bytes(), self.original)

    def test_public_pattern_and_count(self):
        text = pattern_query("ghz_chain", max_qubits=3, max_gates=3)
        with QCH.open(self.sample) as db:
            self.assertEqual(db.count_matches(query=text).counts_by_circuit, {1: 1, 3: 1})
        status, result = self.run_cli("count", self.sample, "--pattern", "GHZ_CHAIN", "--max-gates", 3)
        self.assertEqual(status, 0)
        self.assertEqual(result["total_matches"], 2)
        self.assertEqual(result["matching_circuits"], 2)
        self.assertNotIn("sql", result)

    def test_benchmark_export(self):
        path = self.root / "results.json"
        status, result = self.run_cli("benchmark", self.sample, "--pattern", "GHZ_CHAIN",
                                    "--repeats", 2, "--output", path, "--details")
        self.assertEqual(status, 0)
        self.assertTrue(result["agreement"])
        self.assertEqual(len(result["runs"]), 6)
        self.assertTrue(all(run["matches"] == 5 for run in result["runs"]))
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), result)
        self.assertEqual(result["sdk_version"], "0.1.1")
        self.assertEqual(self.run_cli("benchmark", self.sample, "--pattern", "GHZ_CHAIN", "--output", path)[0], 1)
        self.assertEqual(self.sample.read_bytes(), self.original)

    def test_failed_comparison(self):
        status, result = self.run_cli("benchmark", self.sample, "--pattern", "GHZ_CHAIN",
                                     "--mode", "witness", "--max-results", 1, "--repeats", 1)
        self.assertEqual(status, 1)
        self.assertIsNone(result["agreement"])
        self.assertTrue(all(run["status"] == "error" for run in result["runs"]))

    def test_match_query_file(self):
        p = self.root / "query.qch"
        p.write_text(pattern_query("BELL_PAIR"), encoding="utf-8")
        status, result = self.run_cli("match", self.sample, "--query-file", p)
        self.assertEqual(status, 0)
        self.assertGreater(result["total_matches"], 0)
        self.assertEqual(self.run_cli("match", self.sample, "--query-file", p, "--max-gates", 1)[0], 1)

    def test_invalid_and_protected_database(self):
        path = self.root / "bad.db"
        path.write_text("not sqlite", encoding="utf-8")
        with self.assertRaises(InvalidDatabase):
            QCH.open(path)
        self.assertEqual(self.run_cli("count", self.sample, "--pattern", "GHZ_CHAIN", "--output", self.sample)[0], 1)
        self.assertEqual(self.sample.read_bytes(), self.original)

    def test_create_and_list(self):
        path = self.root / "new.db"
        self.assertEqual(self.run_cli("create", path)[0], 0)
        self.assertEqual(self.run_cli("list", path)[1], [])
        self.assertEqual(self.run_cli("create", path)[0], 1)
        self.assertEqual(len(self.run_cli("list", self.sample, "--limit", 3)[1]), 3)

    def test_cleanup_after_limit(self):
        with QCH.open(self.sample) as db:
            from qch import ResultLimitExceeded
            for plan in ("relational_first", "graph_first", "integrated"):
                with self.assertRaises(ResultLimitExceeded):
                    db.match_pattern("GHZ_CHAIN", strategy=plan, max_results=1)
                self.assertEqual(db.count_matches("GHZ_CHAIN", strategy=plan).total_matches, 5)
        self.assertEqual(self.sample.read_bytes(), self.original)
