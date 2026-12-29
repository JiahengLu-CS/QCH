# Windows: upgrade from 0.1.0 to 0.1.1

Extract the new ZIP independently into your QCH5C working directory. Do not overwrite the old SDK or any database. Run these commands from the extracted directory containing pyproject.toml and dist. Set $py to your existing Python 3.10+ virtual environment; if you need a new one, run py -3.10 -m venv .venv first:

```powershell
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install --no-deps --force-reinstall .\dist\qch_sdk-0.1.1-py3-none-any.whl
& $py -m qch --version
& $py -m unittest discover -s tests -v
```

Expected version: QCH SDK 0.1.1. With Qiskit 2.2.3 installed, none of the optional tests should be skipped. If the optional tests are skipped, check `& $py -m pip show qiskit`. Install the wheel with the [import] extra only if needed.

Try the bundled synthetic database (new path):

```powershell
& $py -m qch sample sample011.db
& $py -m qch count sample011.db --pattern GHZ_CHAIN --max-gates 3
```

Expected: total_matches 2.

Run the compatibility test on the existing real release, with a new report filename:

```powershell
$db = "..\real1000_import\release.db"
& $py .\examples\smoke_real.py --release $db --max-gates 2799 --expect-matches 22297 --expect-circuits 1000 --expect-matching-circuits 213
& $py -m qch benchmark $db --pattern RZ_SX --max-gates 2799 --repeats 3 --timeout 30 --output real1000_v011.json --details
```

Expected: 1,000 circuits; 22,297 witnesses, 213 matching versions, agreement true and all nine statuses ok. Record actual new timings instead of expecting exact v0.1.0 times. Count-mode agreement compares per-version maps. To do full witness comparison, add --mode witness and choose a sufficient result cap. A report that already exists is never overwritten. Both real checks are read-only; the smoke script also checks size/mtime before and after.

If the run fails, keep the complete console output and JSON (if written), and do not publish until the cause is resolved.
