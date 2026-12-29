# Contributing to QCH

Please use a new branch and include a focused regression test for behavior changes. Discuss large API, graph-schema or query-semantics changes before implementing them. Contributions are intended to be distributed under Apache-2.0; submit only code and artifacts you have the right to contribute.

## Development

Python 3.10+ and SQLite 3.37+ are recommended.

```bash
python -m venv .venv
# Activate the environment for your platform.
python -m pip install -e ".[import]"
python -m unittest discover -s tests -v
```

For query-engine changes test all three strategies in count and witness mode; test bounds, empty matches, operand ordering, invalid query handling and read-only behavior. Report timing distributions, failures and settings, not just speedups. Any change to supported profiles or persistent schema needs a migration/compatibility plan. Avoid modifying or checking in private or externally licensed datasets.

Run the packaging checks before tagging:
```bash
python -m pip install build twine
python -m build
python -m twine check --strict dist/*
```

## Reporting issues

Include SDK, Python, SQLite and Qiskit versions, a small synthetic reproducible example, expected and actual output, and a traceback. Do not include private data, credentials or sensitive local paths.
