from dataclasses import dataclass, field
from typing import Optional, Any

@dataclass(frozen=True)
class QueryResult:
    columns: tuple[str, ...]
    rows: tuple[tuple, ...]
    strategy: str
    elapsed_ms: float
    intermediate_count: Optional[int]
    intermediate_unit: Optional[str]
    sql: tuple[tuple[str, tuple], ...]
    explain: tuple[str, ...]
    @property
    def total_matches(self): return len(self.rows)
    def records(self): return [dict(zip(self.columns,row)) for row in self.rows]

@dataclass(frozen=True)
class CountResult:
    counts_by_circuit: dict[int, int]
    strategy: str
    elapsed_ms: float
    intermediate_count: Optional[int]
    intermediate_unit: Optional[str]
    sql: tuple[tuple[str, tuple], ...]
    explain: tuple[str, ...]
    @property
    def total_matches(self): return sum(self.counts_by_circuit.values())
    @property
    def matching_circuits(self): return len(self.counts_by_circuit)

@dataclass(frozen=True)
class Graph:
    circuit_id: int
    nodes: list[dict]
    edges: list[dict]

@dataclass(frozen=True)
class ImportReport:
    attempted: int
    accepted: int
    excluded: int
    records: list[dict]

@dataclass(frozen=True)
class BenchmarkReport:
    mode: str
    repeats: int
    timeout: float
    agreement: Optional[bool]
    runs: list[dict]
    summary: list[dict]
