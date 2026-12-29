# QCH SDK 0.1.1 API contract

All API names below are implemented in this version. Python 3.10+. Public imports from `qch`; do not depend on `qch.core`. The distribution name is `qch-sdk` (subject to successful PyPI registration). No public service or dataset distribution is required.

| API | Result / contract |
|---|---|
| QCH.create(path, profile="static-v1") | QCH object; exclusive new file (or :memory:) |
| QCH.open(path, readonly=True, profile=None) | existing compatible snapshot; no implicit creation/migration |
| db.info(exact_graph_counts=False) | dict; derived nodes and optional actual counts |
| db.validate(full=False) | quick/ integrity check + up to 100 FK violations, explicit truncation |
| db.close() | idempotent |
| db.add_circuit(qasm, name=..., source="upload", source_key=None) | release-local integer ID; identical source/key/hash/profile deduplicated |
| db.import_qasm(path, name=None) | ID; reads UTF-8 |
| db.add_qiskit_circuit(circuit, name=...) | ID; exports QASM2, follows chosen profile restrictions |
| db.import_database(path, limit=1000) | ImportReport(attempted, accepted, excluded, records); legacy circuits table only; accepted includes reused IDs |
| db.list_circuits(limit=100, offset=0) | list[dict], stable ascending ID order |
| db.filter_circuits(limit=100, offset=0, **limits) | same; max_qubits/max_gates/max_depth/max_two_qubit_gates |
| db.get_circuit(id) | dict with source key and SHA-256 |
| db.get_qasm(id) | complete original QASM text |
| db.get_import_notes(id) | dict or None |
| db.get_metrics(id) | num_qubits, gate_count, depth, two_qubit_gate_count |
| db.compare_metrics(ids) | list of metric dicts with circuit IDs |
| db.aggregate_metrics(**limits) | count, means; None means no rows |
| db.get_nodes(id, limit=100, offset=0) | list, includes boundary nodes, ordered by id |
| db.get_edges(id, limit=100, offset=0) | list, ordered by src/src_port |
| db.get_gates(id, limit=100, offset=0) | gate records with ordered wires and parameters |
| db.get_dag(id, max_nodes=10000, max_edges=10000) | Graph; raises if limits exceeded |
| db.get_subgraph(id, node_ids) | Graph induced by 1–400 selected nodes; no fabricated adjacency |
| db.get_predecessors(id,node_id) | incoming edges (preserves ports and wire) |
| db.get_successors(id,node_id) | outgoing edges |
| db.query(text, strategy="integrated", timeout=8, max_results=50000) | QueryResult; graph witness tuples or relational rows |
| db.match_pattern(pattern, strategy="integrated", timeout=8, max_results=50000, **limits) | QueryResult |
| db.count_matches(pattern=None, query=None, strategy="integrated", timeout=8, max_results=100000, **limits) | CountResult; preset+limits OR custom QCH-QL |
| db.compare_query_plans(text, repeats=5, timeout=30, mode="count", max_results=250000, seed=42) | BenchmarkReport including runs and medians |

Keyword-only arguments for options. Public exceptions: QCHError, InvalidQuery, ResultLimitExceeded, QueryTimeout, ReadOnlyError, InvalidDatabase, CircuitNotFound, ImportDependencyError, CircuitImportError. Invalid parameters may raise ValueError or TypeError; file errors use normal Python exceptions. SQLite errors may propagate for storage operations.

## Query semantics
Presets: GHZ_CHAIN, BELL_PAIR, PARALLEL_CX, RZ_SX, SX_CX, SX_ECR. Strategies: relational_first, graph_first, integrated. All use one SQLite database. `NEXT` denotes direct gate dependency on named qubit, respecting source and destination port positions. Gate and wire mappings are injective, wires may be renamed. One to six connected gates, one to four ordered distinct operands per gate. No parameter conditions or equivalence claim. `RETURN MATCHES` must enumerate v followed by all gate/wire variables. The SQL subset supports SELECT of v/width/gates/depth/twoq from mm_version with numeric predicates; a query may select an explicit matching metric profile but must not override the open database profile.

```python
r = db.query("""
WHERE width <= 12 AND depth <= 64
MATCH h:H(a), x:CX(a,b)
NEXT h -> x ON a
RETURN MATCHES v,h,x,a,b
""")
print(r.columns, r.rows)
print(r.records())
```

- QueryResult.rows: sorted tuple of complete rows; .total_matches is row count (for relational-only queries, number of rows).
- CountResult.counts_by_circuit: nonzero witness counts by version. .total_matches and .matching_circuits are properties. max_results is maximum returned count rows (versions), not maximum total witnesses.
- Both expose strategy, elapsed_ms, intermediate_count, intermediate_unit, emitted SQL plus bound parameters and SELECT stage EXPLAIN (including materialization source SELECTs). For integrated, explicit intermediate count is None; SQLite may still use internal structures. Timings include compile, execution, retrieval and temporary-table cleanup. No cold-cache guarantee.
- BenchmarkReport.agreement: True if all completed executions agree and none failed; False if observed answers differ; None if incomplete with no observed mismatch. In count mode compare entire per-version maps; in witness mode compare exact rows. Report failed and successful samples separately. A benchmark uses one connection, seeded randomized order, not independent cold starts.

## Compatibility
Existing QCH5C database read-only opening is supported for single-profile files with the four required tables. SDK-created files use a separate metadata table; no mutation of old releases on opening. Legacy empty snapshots require an explicit profile. Source circuit IDs are not globally unique. Graph node IDs are zero-based gate indices; boundary IDs are negative (IN) or at/above gate count (OUT). Source text is kept verbatim. Full DAG includes boundary nodes, while get_subgraph returns induced stored edges only. Import requires Qiskit 2.2.3. Static profile rejects measurements/barriers; MQT gate-only projection preserves their annotations and rejects nonterminal measurements, dynamic control and resets. The Qiskit adapter only supports circuits expressible in OpenQASM 2 and the selected profile.

## Additions in 0.1.1

`from qch import pattern_query` is now public. Example:
`pattern_query("RZ_SX", max_gates=2799)` produces QCH-QL with resource filters; pass it to `query` or `compare_query_plans`. Preset names are case-insensitive. Existing v0.1.0 API signatures, schema and SQL strategies are unchanged. SQLite corruption/invalid format is reported as InvalidDatabase when encountered on open. The CLI uses these same APIs, not a second query implementation.
