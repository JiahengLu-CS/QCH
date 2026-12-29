"""Read-only verification of the user's existing QCH5C release (no import)."""
import argparse,json
from dataclasses import asdict
from pathlib import Path
from qch import QCH, PATTERNS, __version__
p=argparse.ArgumentParser()
p.add_argument("--release",type=Path,required=True)
p.add_argument("--max-gates",type=int,default=2799)
p.add_argument("--seconds",type=float,default=30)
p.add_argument("--expect-matches",type=int)
p.add_argument("--expect-circuits",type=int)
p.add_argument("--expect-matching-circuits",type=int)
p.add_argument("--compare",action="store_true")
a=p.parse_args()
before=a.release.stat()
with QCH.open(a.release) as db:
    print("QCH SDK",__version__)
    info=db.info()
    print(json.dumps(info,indent=2))
    if a.expect_circuits is not None and info["circuits"]!=a.expect_circuits:raise SystemExit("Expected circuit count differs")
    r=db.count_matches("RZ_SX",max_gates=a.max_gates,timeout=a.seconds)
    print(json.dumps({"matches":r.total_matches,"matching_circuits":r.matching_circuits,"elapsed_ms":r.elapsed_ms,"strategy":r.strategy,"counts_by_circuit":r.counts_by_circuit},indent=2))
    if a.expect_matches is not None and r.total_matches!=a.expect_matches:raise SystemExit("Expected match count differs; check dataset and budget")
    if a.expect_matching_circuits is not None and r.matching_circuits!=a.expect_matching_circuits:raise SystemExit("Expected matching circuit count differs")
    if a.compare:
        report=db.compare_query_plans(f"WHERE gates <= {a.max_gates}\n"+PATTERNS["RZ_SX"],repeats=3,timeout=a.seconds)
        print(json.dumps(asdict(report),indent=2))
        if report.agreement is not True:raise SystemExit("Plan checks incomplete or mismatch")
after=a.release.stat()
unchanged=before.st_size==after.st_size and before.st_mtime_ns==after.st_mtime_ns
print("Release unchanged (size and mtime):",unchanged)
if not unchanged:raise SystemExit("Release file changed")
