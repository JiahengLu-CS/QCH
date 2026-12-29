# Changelog

## 0.1.1 — Open-source release

- Preserve QCH5C schema compatibility, local read-only default, structural profiles and existing v0.1.0 Python API.
- Publicly export pattern_query to construct filtered preset queries.
- Add qch console script and python -m qch, with sample, create, info, validate, list, import-qasm, import-db, patterns, count, match and benchmark.
- Bundle a nine-circuit synthetic SQLite fixture in the wheel for offline quick start.
- JSON benchmark reports include query, environment, seed, mode, database metadata, failure status, medians and optional SQL/EXPLAIN; no overwrite.
- Normalize invalid SQLite file opening to InvalidDatabase and reject source/destination aliases when importing.
- Explicitly close test connections before Windows temporary-directory cleanup.
- Add CLI regression tests, CI matrix and publication checklist.
- Apache-2.0 license, contribution guide, documentation site configuration and gated Trusted Publishing workflow.
- No optimizer or database-schema redesign; no real MQT Bench redistribution.
