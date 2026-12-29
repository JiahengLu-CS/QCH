# Validation record

## Real-data baseline: MQT Bench, Windows

Recorded from local PowerShell output, 2026-12-29. The research database is not distributed with QCH.

- 1,000/1,000 source records accepted by QCH5C; 14,619,972 gates, 14,749,240 graph nodes and 19,229,834 edges; SQLite file size 2,053,279,744 bytes; import about 309.06 s; quick-check OK.
- Profile: mqt-structural-v1. Query: an RZ gate followed immediately by SX on the same qubit, under a gate-count predicate of <= 2,799.
- SDK 0.1.0 smoke test returned 22,297 witnesses across 213 matching versions; 522 resource-qualified candidate versions were reported in its benchmark.
- SDK 0.1.1: Python 3.10.4, SQLite 3.37.2, Windows 10-compatible environment, three strategy runs each. All nine completed, and `agreement=True` confirms equality of the complete per-version witness-count maps across runs.

| Strategy | v0.1.0 median (ms) | v0.1.1 median (ms) | v0.1.1 min (ms) | v0.1.1 max (ms) |
|---|---:|---:|---:|---:|
| Relational-first | 1558.016 | 1559.100 | 1555.083 | 1562.888 |
| Graph-first | 7756.937 | 7854.676 | 7844.514 | 7871.798 |
| Integrated SQL | 165.182 | 169.158 | 168.065 | 171.725 |

Integrated SQL in v0.1.1 was about 9.22x faster than this relational-first formulation and 46.43x faster than this graph-first formulation for this workload alone. Query timing includes compilation, EXPLAIN, retrieval and temporary-table cleanup on one connection with mixed/warm cache. These are not controlled cold-cache experiments, comprehensive optimizer comparisons or comparisons with external database products.

Map equality verifies counts by version, not the identity of every witness tuple. The software version and workload are fixed for the recorded comparison. No claim is made that integrated SQL is always faster, or that performance generalizes across workloads.

## Release tests

The repository includes 21 unit tests, including three optional Qiskit integration tests, and a CI matrix for Python 3.10 and 3.12 on Windows and Linux. See RELEASE_STATUS.md in the repository for the precise current validation stage. Synthetic examples are for correctness and smoke testing, not real-world performance benchmarks.

The maintainer subsequently confirmed that the complete Windows unit test suite, including Qiskit integration, passed. The release build also passed all 21 tests in a Linux Python 3.12.16 environment with Qiskit 2.2.3.
