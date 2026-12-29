# Command-line reference

Use either `qch` or `python -m qch`. Commands print JSON on stdout (except help/version); errors and output-file notices go to stderr. All read commands open the database read-only. Report files are created exclusively.

| Command | Example |
|---|---|
| version | `qch --version` |
| list patterns | `qch patterns` |
| copy synthetic sample | `qch sample sample.db` |
| create empty database | `qch create new.db --profile mqt-structural-v1` |
| dataset info | `qch info sample.db` |
| exact graph counts | `qch info sample.db --exact-graph-counts` |
| integrity checks | `qch validate sample.db` |
| circuit metadata | `qch list sample.db --max-qubits 4 --limit 10` |
| count witnesses | `qch count sample.db --pattern GHZ_CHAIN --max-gates 3` |
| exact witnesses | `qch match sample.db --pattern BELL_PAIR --max-results 1000` |
| strategy comparison | `qch benchmark sample.db --pattern GHZ_CHAIN --repeats 5 --output run.json` |
| import QASM | `qch import-qasm new.db circuit.qasm --name example` |
| import legacy source | `qch import-db new.db legacy.db --limit 1000` |

For count, match and benchmark use either `--pattern` (with optional `--max-qubits`, `--max-gates`, `--max-depth`, `--max-two-qubit-gates`) or `--query-file` for a UTF-8 text file containing QCH-QL, with any predicates written inside the file. Specify `--timeout` in seconds (per strategy run, cooperative, 1–300 typical), `--max-results` (count mode caps returned version rows; witness mode caps actual matches). Use `--details` to include SQL and query plans. Count and match accept `--strategy integrated|relational_first|graph_first`. Benchmark accepts `--mode count|witness`, `--repeats`, `--seed`. Output JSON includes metadata, per-run times and status, medians and agreement; SQL and EXPLAIN included with details. Timing includes query compilation and cleanup, using one connection and warm/mixed caches.

Exit status 0 denotes success; 1 denotes runtime failure, failed validation, incomplete or disagreeing benchmark, or import with exclusions/zero attempts; 2 denotes invalid CLI syntax detected by argparse. Benchmark failures are still written as JSON. Count equality compares per-version count maps, not individual witness tuples.

For detailed circuit graph inspection, use the Python API rather than a CLI command.
