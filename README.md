# QCH Python SDK 0.1.1

QCH (Quantum Circuit Hub) is a local multi-model database for structural exploration of quantum circuits. It integrates resource metadata, port-aware gate dependencies and OpenQASM 2 artifacts in SQLite.

**Version 0.1.1 · Apache-2.0 · Research software (alpha).** This package includes synthetic examples, not MQT Bench source data. See [release status](RELEASE_STATUS.md) for publication and testing milestones.

## Installation

Once the package is published on PyPI, install with `python -m pip install qch-sdk`. Until then, install the local wheel using the instructions below.

Python 3.10 or later; SQLite 3.37+ recommended for existing STRICT databases. The read/query SDK uses only the Python standard library. From the extracted source tree:

```bash
python -m pip install --no-deps dist/qch_sdk-0.1.1-py3-none-any.whl
python -m qch --version
```

For importing OpenQASM 2 or Qiskit circuits, install the optional extra (requires internet access or a local dependency cache):

```bash
python -m pip install "dist/qch_sdk-0.1.1-py3-none-any.whl[import]"
```

The dependency is pinned to Qiskit 2.2.3. No server, Streamlit or external quantum hardware is required.

## Try it in under a minute

```bash
python -m qch sample sample.db
python -m qch info sample.db
python -m qch count sample.db --pattern GHZ_CHAIN --max-gates 3
python -m qch benchmark sample.db --pattern GHZ_CHAIN --repeats 3 --output benchmark.json
```

The bundled sample contains nine synthetic circuits, not MQT Bench circuits; the count with max-gates 3 is two. Sample creation and report output refuse to overwrite existing files. After installation the `qch` console command is equivalent to `python -m qch`.

## Python API

```python
from qch import QCH, pattern_query

with QCH.open("sample.db") as db:
    print(db.info())
    print(db.filter_circuits(max_qubits=3, limit=5))
    print(db.get_metrics(1))
    print(db.get_dag(1))
    result = db.count_matches("GHZ_CHAIN", max_gates=3)
    print(result.total_matches, result.counts_by_circuit)
    report = db.compare_query_plans(
        pattern_query("GHZ_CHAIN", max_gates=3),
        repeats=3,
        mode="count",
    )
    print(report.agreement, report.summary)
```

## Use your own circuits

Install the optional import extra first. This example creates an independent new release:

```python
from qch import QCH

with QCH.create("my_circuits.db", profile="static-v1") as db:
    v = db.add_circuit(
        'OPENQASM 2.0; include "qelib1.inc"; qreg q[3]; h q[0]; cx q[0],q[1]; cx q[1],q[2];',
        name="GHZ-3",
    )
    print(db.get_metrics(v))
    print(db.match_pattern("GHZ_CHAIN").records())
```

For native OpenQASM gates and terminal measurement annotations, use the `mqt-structural-v1` profile. To import the project's legacy SQLite source schema (circuits table), use `db.import_database(source_path, limit=1000)`. For an already constructed QCH5C release, use `QCH.open` instead. A new database must not already exist. Existing databases default to read-only mode; explicitly open with `readonly=False` for imports.

## Real MQT Bench releases

```python
from qch import QCH
with QCH.open("release.db") as db:
    print(db.info())
    r = db.count_matches("RZ_SX", max_gates=2799, timeout=30)
    print(r.total_matches, r.matching_circuits)
```

SDK 0.1.1 passed the real-data strategy comparison on a 1,000-circuit Windows release, with 9 successful runs and per-circuit count-map agreement. See [validation record](docs/VALIDATION.md) for the exact workload and caveats. The real release is not bundled.

## Documentation

- [Public API](docs/API.md): signatures, result objects, query semantics.
- [CLI reference](docs/CLI.md): command examples, JSON reports and exit codes.
- [Release process](docs/PUBLISHING.md): local checks, CI, name and license gates.
- [Validation record](docs/VALIDATION.md): what has and has not been tested.
- [Windows upgrade guide](docs/WINDOWS.md): local installation and real-data smoke tests.
- `examples/`: five notebooks, small synthetic fixture and a real-release smoke test.
- `CHANGELOG.md` and `RELEASE_STATUS.md`: changes and release blockers.

## Scope and limitations

QCH-QL is a constrained graph-pattern and numeric-predicate syntax, not general SQL/PGQ. NEXT is immediate port-aware dependency on a qubit; a structural witness is not a quantum equivalence proof. Resource metrics refer to the profile's gate graph. MQT structural projection excludes barriers and terminal measurements from that graph but retains annotations. Dynamic circuits, semantic equivalence, workflow provenance, similarity ranking and a cost-based plan selector are not implemented. All three strategies use SQLite; they are execution formulations, not comparisons against external graph databases.

The SDK uses one synchronous connection per object. Use a context manager. Query deadlines are cooperative, result caps fail rather than truncate, and count-mode caps refer to version rows rather than total witnesses. Huge intermediates may use disk. Only use trusted local SQLite and QASM files: this is not a hardened, multi-tenant or sandboxed input-processing service. `info()` derives node counts and does not count edges by default. Exact graph counts and integrity checks can be expensive on large releases.

## License and contributions

QCH is licensed under the [Apache License 2.0](LICENSE); see [NOTICE](NOTICE). Contributions are welcome; read [CONTRIBUTING.md](CONTRIBUTING.md). Publication of software does not license or redistribute external datasets. See [SECURITY.md](SECURITY.md) for the trusted-input scope.
