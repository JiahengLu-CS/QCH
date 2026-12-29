# QCH — Quantum Circuit Hub

A local multi-model database SDK for quantum circuit search and analysis.

QCH integrates circuit resource metadata, explicit gate dependencies and OpenQASM artifacts in SQLite. It exposes a Python API and command-line interface for circuit management, structural matching and comparison of relational-first, graph-first and integrated SQL execution strategies.

## Quick start

Python 3.10+; use an existing local wheel until the package is published on PyPI.

```bash
python -m pip install --no-deps dist/qch_sdk-0.1.1-py3-none-any.whl
python -m qch sample sample.db
python -m qch count sample.db --pattern GHZ_CHAIN --max-gates 3
```

After successful public publication: `python -m pip install qch-sdk`. To import circuits, use the optional Qiskit extra `qch-sdk[import]`.

```python
from qch import QCH, pattern_query

with QCH.open("sample.db") as db:
    result = db.count_matches("GHZ_CHAIN", max_gates=3)
    print(result.total_matches)  # 2 in the bundled synthetic sample
    report = db.compare_query_plans(
        pattern_query("GHZ_CHAIN", max_gates=3), repeats=3
    )
    print(report.agreement, report.summary)
```

## Explore

- [Public API reference](API.md)
- [Command-line reference](CLI.md)
- [Validation and experimental scope](VALIDATION.md)
- [Windows installation](WINDOWS.md)
- [Maintainer publishing guide](PUBLISHING.md)

QCH 0.1 is alpha research software under Apache-2.0; use trusted local inputs. Structural matching does not imply quantum-state or unitary equivalence.
