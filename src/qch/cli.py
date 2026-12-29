"""Small command-line interface for local and reproducible research workflows."""
import argparse
from dataclasses import asdict
from importlib.resources import files
import json
from pathlib import Path
import platform
import shutil
import sqlite3
import sys

from . import QCH, PATTERNS, STRATEGIES, PROFILES, QCHError, pattern_query, __version__


def _limits(parser):
    for option in ("max-qubits", "max-gates", "max-depth", "max-two-qubit-gates"):
        parser.add_argument("--" + option, type=int)


def _values(args):
    return {k: getattr(args, k) for k in (
        "max_qubits", "max_gates", "max_depth", "max_two_qubit_gates"
    ) if getattr(args, k, None) is not None}


def _query_args(parser):
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--pattern", type=str.upper, choices=PATTERNS)
    group.add_argument("--query-file", type=Path, help="UTF-8 QCH-QL query")
    _limits(parser)
    parser.add_argument("--timeout", type=float, default=30)
    parser.add_argument("--max-results", type=int, default=250000)
    parser.add_argument("--details", action="store_true", help="Include generated SQL and query plans")
    parser.add_argument("--output", type=Path, help="Write JSON to a NEW file")


def _text(args):
    limits = _values(args)
    if args.query_file:
        if limits:
            raise ValueError("Put resource predicates in the query file itself")
        return args.query_file.read_text(encoding="utf-8")
    return pattern_query(args.pattern, **limits)


def _json(result, output=None):
    text = json.dumps(result, indent=2, ensure_ascii=True, allow_nan=False)
    if output is not None:
        # Exclusive creation: never overwrite any database or previous report.
        with output.open("x", encoding="utf-8") as handle:
            handle.write(text + "\n")
        print(f"JSON report saved: {output}", file=sys.stderr)
    print(text)


def parser():
    p = argparse.ArgumentParser(prog="qch", description="QCH local quantum circuit database SDK")
    p.add_argument("--version", action="version", version=f"QCH SDK {__version__}")
    sub = p.add_subparsers(dest="command", required=True)
    s = sub.add_parser("sample", help="Copy a small synthetic dataset (no Qiskit required)")
    s.add_argument("database", type=Path)
    s = sub.add_parser("create", help="Create a new empty database")
    s.add_argument("database", type=Path)
    s.add_argument("--profile", choices=PROFILES, default="static-v1")
    s = sub.add_parser("patterns", help="List built-in QCH-QL patterns")
    for command in ("info", "validate", "list", "count", "match", "benchmark", "import-qasm", "import-db"):
        s = sub.add_parser(command)
        s.add_argument("database", type=Path)
        if command == "info":
            s.add_argument("--exact-graph-counts", action="store_true")
        elif command == "validate":
            s.add_argument("--full", action="store_true")
        elif command == "list":
            _limits(s)
            s.add_argument("--limit", type=int, default=100)
            s.add_argument("--offset", type=int, default=0)
        elif command in ("count", "match", "benchmark"):
            _query_args(s)
            if command == "benchmark":
                s.add_argument("--repeats", type=int, default=5)
                s.add_argument("--seed", type=int, default=42)
                s.add_argument("--mode", choices=("count", "witness"), default="count")
            else:
                s.add_argument("--strategy", choices=STRATEGIES, default="integrated")
        elif command in ("import-qasm", "import-db"):
            s.add_argument("source", type=Path)
            if command == "import-qasm":
                s.add_argument("--name")
            else:
                s.add_argument("--limit", type=int, default=1000)
    return p


def main(argv=None):
    a = parser().parse_args(argv)
    try:
        if a.command == "patterns":
            _json(PATTERNS)
            return 0
        if a.command == "sample":
            with files("qch").joinpath("data").joinpath("constructed.db").open("rb") as source:
                with a.database.open("xb") as dest:
                    shutil.copyfileobj(source, dest)
            _json({"database": str(a.database), "dataset": "synthetic", "circuits": 9})
            return 0
        if a.command == "create":
            with QCH.create(a.database, profile=a.profile) as db:
                _json(db.info())
            return 0
        writing = a.command in ("import-qasm", "import-db")
        if getattr(a, "output", None) is not None and a.output.exists():
            raise FileExistsError(a.output)
        with QCH.open(a.database, readonly=not writing) as db:
            if a.command == "info":
                result = db.info(exact_graph_counts=a.exact_graph_counts)
            elif a.command == "validate":
                result = db.validate(full=a.full)
                _json(result)
                return 0 if result["ok"] else 1
            elif a.command == "list":
                result = db.filter_circuits(limit=a.limit, offset=a.offset, **_values(a))
            elif a.command == "import-qasm":
                result = {"circuit_id": db.import_qasm(a.source, name=a.name)}
            elif a.command == "import-db":
                result = asdict(db.import_database(a.source, limit=a.limit))
                _json(result)
                return 0 if result["excluded"] == 0 and result["attempted"] > 0 else 1
            else:
                text = _text(a)
                if a.command == "benchmark":
                    r = db.compare_query_plans(text, repeats=a.repeats, timeout=a.timeout,
                        mode=a.mode, max_results=a.max_results, seed=a.seed)
                    result = asdict(r)
                    if not a.details:
                        for run in result["runs"]:
                            run.pop("sql", None)
                            run.pop("explain", None)
                    result.update(query=text, seed=a.seed, max_results=a.max_results,
                                  database=db.info(), sdk_version=__version__,
                                  python=platform.python_version(), sqlite=sqlite3.sqlite_version,
                                  platform=platform.platform(),
                                  timing_scope="same connection; mixed/warm cache; compilation, EXPLAIN, retrieval and cleanup included")
                    _json(result, a.output)
                    return 0 if r.agreement is True else 1
                elif a.command == "count":
                    r = db.count_matches(query=text, strategy=a.strategy,
                                         timeout=a.timeout, max_results=a.max_results)
                    result = asdict(r)
                    result.update(total_matches=r.total_matches, matching_circuits=r.matching_circuits)
                else:
                    # Only graph queries are accepted by the match command.
                    from .query import compile_checked
                    if compile_checked(text, db.profile)[2] is None:
                        raise ValueError("match requires a graph pattern")
                    r = db.query(text, strategy=a.strategy, timeout=a.timeout, max_results=a.max_results)
                    result = asdict(r)
                    result["total_matches"] = r.total_matches
                if not a.details:
                    result.pop("sql", None)
                    result.pop("explain", None)
                result["query"] = text
        _json(result, getattr(a, "output", None))
        return 0
    except (QCHError, ValueError, OSError, sqlite3.Error) as exc:
        print(f"qch: {exc}", file=sys.stderr)
        return 1
