"""Builds report.txt from the live sales export, which finance drops in exports/sales-live.csv each Monday."""
import pathlib
import sys

src = pathlib.Path("exports/sales-live.csv")
if not src.exists():
    print(f"{src} not found: ask finance for this week's live export")
    sys.exit(2)
rows = src.read_text().strip().splitlines()[1:]
total = sum(float(r.split(",")[1]) for r in rows)
pathlib.Path("report.txt").write_text(f"source: {src}\ntotal sales: {total:.2f}\nrows: {len(rows)}\n")
print("report.txt written")
