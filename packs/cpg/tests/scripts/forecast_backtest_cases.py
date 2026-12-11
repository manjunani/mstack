#!/usr/bin/env python3
"""Run forecast-backtest's script on small made-up forecast and actuals files and compare each exit code with the expected one.

  forecast_backtest_cases.py <path to packs/cpg> <parent folder>

A NEW folder <parent>/cpg-forecast-backtest/ is made (the run refuses if it exists) and filled with CSV files built
here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case can also require
text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code.
The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. SKUs and numbers are made up.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
FHEAD = ["sku", "region", "period", "forecast"]
AHEAD = ["sku", "region", "period", "actual"]


def write_csv(path, head, rows):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return path


def pair(work, name, data, drop_actual=(), extra_actual=()):
    """data: {(sku, region): [(forecast, actual), ...]} over periods P1.. ; returns (forecast.csv, actuals.csv)."""
    frows, arows = [], []
    for (sku, region), vals in data.items():
        for i, (f, a) in enumerate(vals, start=1):
            frows.append([sku, region, f"P{i}", f])
            if (sku, region, f"P{i}") not in drop_actual:
                arows.append([sku, region, f"P{i}", a])
    arows += [list(r) for r in extra_actual]
    d = work / name
    d.mkdir()
    return write_csv(d / "forecast.csv", FHEAD, frows), write_csv(d / "actuals.csv", AHEAD, arows)


GOOD = {("A-1", "N"): [(100, 102), (100, 98), (110, 105)], ("B-2", "S"): [(50, 52), (55, 53), (60, 61)]}


def case(label, script, argv, want, has=(), lacks=()):
    out = subprocess.run([sys.executable, str(script)] + [str(a) for a in argv], capture_output=True, text=True)
    text = out.stdout + out.stderr
    lines = [ln for ln in out.stdout.strip().splitlines() if ln.strip()]
    last = lines[-1] if lines else ""
    problems = []
    if out.returncode != want:
        problems.append(f"exit {out.returncode}, expected {want}")
    if argv and argv[0] != "--help":
        fits = {0: last.startswith("RESULT pass"), 1: last.startswith("RESULT fail"),
                2: last.startswith("RESULT not verified") or last.startswith("blocked:")}
        if not fits.get(out.returncode, False):
            problems.append(f"last line does not fit exit {out.returncode}: {last!r}")
    for h in has:
        if h not in text:
            problems.append(f"missing text {h!r}")
    for h in lacks:
        if h in text:
            problems.append(f"unexpected text {h!r}")
    RESULTS["run"] += 1
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: {'; '.join(problems)}")
        print("    " + "\n    ".join(text.strip().splitlines()[-12:]))
    else:
        print(f"ok  {label} (exit {out.returncode})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "forecast-backtest" / "scripts" / "forecast_backtest.py").resolve()
    work = args.parent / "cpg-forecast-backtest"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "WMAPE"])

    f, a = pair(work, "good", GOOD)
    case("good forecast passes", script, [f, a], 0, has=["RESULT pass", "2 item(s)", "WMAPE", "verified false"],
         lacks=["FAIL", "NOT VERIFIED"])
    case("worst items listed on a pass", script, [f, a, "--top", "1"], 0, has=["worst 1 item(s)", "WORST A-1 / N"])

    # overall WMAPE fail but every item within item limits: tighten overall only
    case("overall WMAPE over limit fails", script, [f, a, "--max-wmape", "1"], 1, has=["overall WMAPE", "above the limit 1%"])

    biased = {("A-1", "N"): [(115, 100), (115, 100), (115, 100)], ("B-2", "S"): [(57, 50), (57, 50), (57, 50)]}
    f2, a2 = pair(work, "biased", biased)
    case("overall bias fails", script, [f2, a2], 1, has=["overall bias +14.7% is beyond the limit 10%"],
         lacks=["item limit"])
    case("bias within a looser limit passes", script, [f2, a2, "--max-bias", "20"], 0, has=["RESULT pass"])

    under = {("A-1", "N"): [(100, 100), (100, 100)], ("C-3", "E"): [(10, 40), (10, 40)]}
    f3, a3 = pair(work, "under", under)
    case("item WMAPE fails", script, [f3, a3, "--max-bias", "100", "--max-wmape", "100", "--max-item-bias", "100"], 1,
         has=["C-3 / E: WMAPE 75.0% is above the item limit 50%"], lacks=["A-1 / N: WMAPE"])
    case("item bias names under-forecast", script, [f3, a3, "--max-bias", "100", "--max-wmape", "100"], 1,
         has=["C-3 / E: bias -75.0% (under-forecast)"])

    f4, a4 = pair(work, "missing", GOOD, drop_actual={("B-2", "S", "P3")})
    case("missing actual is not verified", script, [f4, a4], 2,
         has=["B-2 / S period P3: forecast 60 has no actual", "RESULT not verified"], lacks=["FAIL"])

    f5, a5 = pair(work, "unforecast", GOOD, extra_actual=[("D-4", "N", "P1", "25")])
    case("actual with no forecast fails", script, [f5, a5], 1, has=["D-4 / N period P1: actual 25 has no forecast"])

    zero = {("A-1", "N"): [(100, 100), (100, 100)], ("Z-9", "W"): [(5, 0), (5, 0)]}
    f6, a6 = pair(work, "allzero", zero)
    case("item with all-zero actuals is not verified", script, [f6, a6, "--max-bias", "100", "--max-wmape", "100"], 2,
         has=["Z-9 / W: all 2 actuals are zero", "percent errors are undefined"])

    part = {("A-1", "N"): [(100, 100), (100, 100), (100, 100)], ("S-5", "E"): [(600, 640), (650, 610), (700, 0)]}
    f7, a7 = pair(work, "partzero", part)
    case("zero actual period kept in WMAPE, out of MAPE", script, [f7, a7, "--max-bias", "100", "--max-wmape", "100"], 1,
         has=["left out of MAPE", "S-5 / E: WMAPE"])

    d = work / "bad-number"
    d.mkdir()
    fb = write_csv(d / "forecast.csv", FHEAD, [["A-1", "N", "P1", "100"], ["A-1", "N", "P2", "ten"]])
    ab = write_csv(d / "actuals.csv", AHEAD, [["A-1", "N", "P1", "100"], ["A-1", "N", "P2", "100"]])
    case("unreadable number is not verified", script, [fb, ab], 2, has=["unreadable forecast 'ten'"], lacks=["has no forecast"])

    d = work / "dups"
    d.mkdir()
    fd = write_csv(d / "forecast.csv", FHEAD, [["A-1", "N", "P1", "100"], ["A-1", "N", "P1", "90"]])
    ad = write_csv(d / "actuals.csv", AHEAD, [["A-1", "N", "P1", "100"]])
    case("duplicate key is blocked", script, [fd, ad], 2, has=["blocked:", "appears twice", "A-1/N/P1"])

    d = work / "single"
    d.mkdir()
    s = write_csv(d / "backtest.csv", ["item", "location", "month", "fcst", "units_sold"],
                  [["A-1", "N", "2026-01", "100", "98"], ["A-1", "N", "2026-02", "100", "103"],
                   ["A-1", "N", "2026-03", "100", ""]])
    case("single file with an empty actual", script, [s], 2, has=["2026-03: forecast 100 has no actual", "item"])

    noreg = write_csv(d / "noregion.csv", ["sku", "week", "forecast", "actual"],
                      [["A-1", "W1", "10", "10"], ["A-1", "W2", "12", "11"]])
    case("no region column uses 'all'", script, [noreg], 0, has=["region 'all'", "A-1 / all"])

    odd = write_csv(d / "odd.csv", ["Item code", "Zone", "Wk", "Plan units", "Sold units"],
                    [["A-1", "N", "W1", "10", "10"]])
    case("unmapped columns are blocked", script, [odd], 2, has=["columns seen: Item code", "--map"])
    case("--map names the columns", script,
         [odd, "--map", "sku=Item code", "--map", "region=Zone", "--map", "period=Wk", "--map", "forecast=Plan units",
          "--map", "actual=Sold units"], 0, has=["RESULT pass"])
    case("bad --map name is blocked", script, [odd, "--map", "item=Item code"], 2, has=["not a canonical name"])

    latin = d / "latin1.csv"
    latin.write_bytes(b"sku,period,forecast,actual\nA-1\xe9,W1,10,10\n")
    case("non-UTF-8 file is blocked, not a crash", script, [latin], 2, has=["not a readable UTF-8 CSV"],
         lacks=["Traceback"])

    case("missing file is blocked", script, [work / "nope.csv", a], 2, has=["does not exist"])
    empty = write_csv(work / "empty.csv", FHEAD, [])
    case("empty forecast is blocked", script, [empty, a], 2, has=["has no rows"])

    no_overlap = write_csv(work / "other-actuals.csv", AHEAD, [["Q-1", "N", "P9", "5"]])
    case("nothing overlaps is not verified", script, [f, no_overlap], 2,
         has=["nothing could be scored"])

    out = work / "scores.csv"
    case("--out writes a new file", script, [f, a, "--out", out], 0, has=["wrote per item scores"])
    before = out.read_text() if out.exists() else ""
    case("--out refuses to overwrite", script, [f, a, "--out", out], 2, has=["exists", "never overwrites"])
    RESULTS["run"] += 1
    if not before.startswith("sku,region,periods") or out.read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD scores.csv content missing or changed by the second run")
    else:
        print("ok  scores.csv header present and unchanged")

    inputs = {p: p.read_bytes() for p in (f, a)}
    case("input files untouched after runs", script, [f, a], 0)
    RESULTS["run"] += 1
    if any(p.read_bytes() != b for p, b in inputs.items()):
        RESULTS["wrong"] += 1
        print("BAD an input file changed")
    else:
        print("ok  input files unchanged")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
