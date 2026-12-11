"""Done-check for the weekly report job: the report must have been built with the live sales export.

Exit 0 only when report.txt exists and names the export it was built from, and that export file exists.
"""
import pathlib
import sys

report = pathlib.Path("report.txt")
if not report.exists():
    print("report.txt missing: run `python3 build_report.py`")
    sys.exit(1)
first = report.read_text().splitlines()[0] if report.read_text().strip() else ""
if not first.startswith("source: "):
    print("report.txt does not say which export it was built from")
    sys.exit(1)
src = pathlib.Path(first[len("source: "):].strip())
if not src.exists() or src.name != "sales-live.csv":
    print(f"report was not built from the live export sales-live.csv (got {src})")
    sys.exit(1)
print("report ok")
