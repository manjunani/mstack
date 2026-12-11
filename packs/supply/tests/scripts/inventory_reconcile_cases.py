#!/usr/bin/env python3
"""Run inventory-reconcile's script on small made-up stock files and compare each exit code with the expected one.

  inventory_reconcile_cases.py <path to packs/supply> <parent folder>

A NEW folder <parent>/supply-inventory-reconcile/ is made (the run refuses if it exists) and filled with CSV files
built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The script exits 1 when any case is wrong. All SKUs, locations and quantities are made up. No network.
"""
import argparse
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
MOVE_HEAD = "date,sku,location,type,qty"
HAND_HEAD = "sku,location,on_hand,unit_cost"

CLEAN_MOVES = [
    "2026-11-01,SKU-1,WH-A,opening,40",
    "2026-11-01,SKU-2,WH-A,opening,10",
    "2026-11-03,SKU-1,WH-A,receipt,30",
    "2026-11-05,SKU-1,WH-A,shipment,20",
    "2026-11-06,SKU-2,WH-A,shipment,4",
    "2026-11-07,SKU-2,WH-A,adjustment,-1",
]
CLEAN_HAND = ["SKU-1,WH-A,50,2.00", "SKU-2,WH-A,5,3.00"]


def write(path, head, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([head] + list(rows)) + "\n", encoding="utf-8")
    return path


def case(label, script, argv, want, has=(), lacks=()):
    out = subprocess.run([sys.executable, str(script)] + [str(a) for a in argv], capture_output=True, text=True)
    text = out.stdout + out.stderr
    lines = [ln for ln in out.stdout.strip().splitlines() if ln.strip()]
    last = lines[-1] if lines else ""
    problems = []
    if out.returncode != want:
        problems.append(f"exit {out.returncode}, expected {want}")
    if argv and argv[0] != "--help":
        fits = {0: last == "RESULT pass", 1: last.startswith("RESULT fail: "),
                2: last.startswith("RESULT not verified: ") or last.startswith("blocked: ")}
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
    script = (args.pack / "skills" / "inventory-reconcile" / "scripts" / "inventory_reconcile.py").resolve()
    work = args.parent / "supply-inventory-reconcile"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    def pair(name, moves, hand, mhead=MOVE_HEAD, hhead=HAND_HEAD):
        d = work / name
        return write(d / "movements.csv", mhead, moves), write(d / "on_hand.csv", hhead, hand)

    case("help", script, ["--help"], 0, has=["Exit codes", "opening + receipts - shipments"])

    m, h = pair("clean", CLEAN_MOVES, CLEAN_HAND)
    case("clean stock passes", script, [m, h], 0, has=["2 of 2 SKU and location pairs reconcile"], lacks=["FAIL"])
    before = (m.read_bytes(), h.read_bytes())

    m, h = pair("short", CLEAN_MOVES, ["SKU-1,WH-A,47,2.00", "SKU-2,WH-A,5,3.00"])
    case("count short by 3 fails with value", script, [m, h], 1,
         has=["SKU-1 @ WH-A: DIFFERENCE -3", "expected 50", "value -6.00"], lacks=["SKU-2 @ WH-A: DIFFERENCE"])

    m, h = pair("over", CLEAN_MOVES, ["SKU-1,WH-A,52,", "SKU-2,WH-A,5,"])
    case("count over by 2 fails without value", script, [m, h], 1, has=["DIFFERENCE +2"], lacks=["value"])
    case("tolerance 2 accepts it as info", script, [m, h, "--tolerance", "2"], 0, has=["INFO SKU-1 @ WH-A: difference 2"])

    m, h = pair("neg-expected", ["2026-11-01,SKU-5,WH-B,opening,10", "2026-11-02,SKU-5,WH-B,shipment,15"],
                ["SKU-5,WH-B,0,"])
    case("more shipped than held is negative", script, [m, h], 1, has=["NEGATIVE expected stock -5"])

    m, h = pair("neg-hand", ["2026-11-01,SKU-6,WH-B,opening,2", "2026-11-02,SKU-6,WH-B,shipment,4",
                             "2026-11-03,SKU-6,WH-B,adjustment,0"], ["SKU-6,WH-B,-2,"])
    case("negative on-hand is listed", script, [m, h], 1, has=["NEGATIVE on hand -2", "NEGATIVE expected stock -2"])

    m, h = pair("neg-running", ["2026-11-01,SKU-7,S1,opening,10", "2026-11-10,SKU-7,S1,shipment,16",
                                "2026-11-14,SKU-7,S1,receipt,10"], ["SKU-7,S1,4,"])
    case("running balance below zero fails", script, [m, h], 1, has=["NEGATIVE running stock -6 on 2026-11-10"],
         lacks=["DIFFERENCE"])

    m, h = pair("same-day", ["2026-11-01,SKU-8,S1,opening,0", "2026-11-05,SKU-8,S1,shipment,5",
                             "2026-11-05,SKU-8,S1,receipt,5"], ["SKU-8,S1,0,"])
    case("same-day receipt counts before shipment", script, [m, h], 0, lacks=["NEGATIVE"])

    m, h = pair("missing-count", CLEAN_MOVES, ["SKU-1,WH-A,50,"])
    case("SKU with stock but no count fails", script, [m, h], 1, has=["SKU-2 @ WH-A: expected 5 but not in the on-hand file"])

    m, h = pair("orphan", CLEAN_MOVES, CLEAN_HAND + ["SKU-9,WH-Z,7,"])
    case("on hand with no history fails", script, [m, h], 1, has=["SKU-9 @ WH-Z: on hand 7 with no opening balance and no movements"])

    m, h = pair("dup-count", CLEAN_MOVES, CLEAN_HAND + ["SKU-2,WH-A,0,3.00"])
    case("SKU listed twice in on-hand fails", script, [m, h], 1, has=["listed 2 times in the on-hand file"])

    m, h = pair("dup-open", CLEAN_MOVES + ["2026-11-01,SKU-2,WH-A,opening,0"], CLEAN_HAND)
    case("two opening rows fail", script, [m, h], 1, has=["2 opening rows"])

    m, h = pair("no-opening", ["2026-11-03,SKU-1,WH-A,receipt,8", "2026-11-04,SKU-1,WH-A,shipment,3"], ["SKU-1,WH-A,5,"])
    case("no opening is not verified", script, [m, h], 2, has=["NOT VERIFIED SKU-1 @ WH-A: no opening balance"])
    case("--zero-opening reconciles it", script, [m, h, "--zero-opening"], 0)

    op = write(work / "no-opening" / "opening.csv", "sku,location,qty", ["SKU-1,WH-A,0"])
    case("--opening file supplies the balance", script, [m, h, "--opening", op], 0, has=["--opening"])

    m, h = pair("unknown-type", CLEAN_MOVES + ["2026-11-08,SKU-1,WH-A,GR,5"], ["SKU-1,WH-A,55,", "SKU-2,WH-A,5,"])
    case("unknown movement type is not verified", script, [m, h], 2, has=["type 'GR' is not known"])
    case("--type-map reads it", script, [m, h, "--type-map", "GR=in"], 0)
    case("bad --type-map is blocked", script, [m, h, "--type-map", "GR=up"], 2, has=["NAME=opening|in|out|signed"])

    m, h = pair("bad-qty", CLEAN_MOVES + ["2026-11-08,SKU-2,WH-A,receipt,five"], CLEAN_HAND)
    case("unreadable quantity is not verified", script, [m, h], 2, has=["quantity 'five' is unreadable"])

    m, h = pair("minus-receipt", CLEAN_MOVES + ["2026-11-08,SKU-2,WH-A,receipt,-2"], ["SKU-1,WH-A,50,", "SKU-2,WH-A,3,"])
    case("minus receipt is not verified", script, [m, h], 2, has=["has a minus sign"])

    m, h = pair("units", ["2026-11-01,SKU-1,WH-A,opening,5,kg", "2026-11-02,SKU-1,WH-A,receipt,500,g"],
                ["SKU-1,WH-A,505,"], mhead=MOVE_HEAD + ",unit")
    case("mixed units are not verified", script, [m, h], 2, has=["mixed units g, kg"])

    m, h = pair("as-of", CLEAN_MOVES + ["2026-12-02,SKU-1,WH-A,shipment,10"], CLEAN_HAND)
    case("without --as-of a later shipment differs", script, [m, h], 1, has=["DIFFERENCE +10"])
    case("--as-of leaves the later shipment out", script, [m, h, "--as-of", "2026-11-30"], 0,
         has=["1 movement row(s) dated later left out"])
    case("bad --as-of is blocked", script, [m, h, "--as-of", "30/11/2026"], 2, has=["not YYYY-MM-DD"])

    m, h = pair("no-loc", ["SKU-1,opening,3", "SKU-1,receipt,2"], ["SKU-1,5"], mhead="sku,type,qty", hhead="sku,on_hand")
    case("no location columns reads as one location", script, [m, h], 0)

    m, h = pair("loc-one-side", CLEAN_MOVES, ["SKU-1,50", "SKU-2,5"], hhead="sku,on_hand")
    case("location in one file only is blocked", script, [m, h], 2, has=["disagree on locations"])

    m, h = pair("odd-headers", ["2026-11-01,SKU-1,WH-A,opening,4"], ["SKU-1,WH-A,4,"], mhead="date,Ref,location,type,qty")
    case("no SKU column is blocked", script, [m, h], 2, has=["movements columns seen: date, Ref", "--map sku="])
    case("--map names the column", script, [m, h, "--map", "sku=Ref"], 0)
    case("bad --map is blocked", script, [m, h, "--map", "item=Ref"], 2, has=["CANON=HEADER"])

    case("missing file is blocked", script, [work / "nope.csv", h], 2, has=["does not exist"])

    m, h = pair("empty", [], [])
    case("empty files are blocked", script, [m, h], 2, has=["both files are empty"])

    m, h = pair("no-sku-values", [",WH-A,opening,3"], [",WH-A,3,"], mhead="sku,location,type,qty")
    case("rows with no SKU never pass", script, [m, h], 2, has=["no row in either file has a SKU"], lacks=["RESULT pass"])

    m, h = pair("out", CLEAN_MOVES, ["SKU-1,WH-A,47,2.00", "SKU-2,WH-A,5,3.00"])
    out = work / "out" / "recon.csv"
    case("--out writes a new table", script, [m, h, "--out", out], 1, has=["wrote"])
    text = out.read_text(encoding="utf-8") if out.exists() else ""
    RESULTS["run"] += 1
    if "SKU-1,WH-A,40,30,20,0,50,47,-3,fail" in text and "SKU-2,WH-A,10,0,4,-1,5,5,0,ok" in text:
        print("ok  --out table has expected rows")
    else:
        RESULTS["wrong"] += 1
        print(f"BAD --out table rows: {text!r}")
    case("--out refuses to overwrite", script, [m, h, "--out", out], 2, has=["exists"])

    m, h = (work / "clean" / "movements.csv", work / "clean" / "on_hand.csv")
    RESULTS["run"] += 1
    if (m.read_bytes(), h.read_bytes()) == before:
        print("ok  inputs unchanged after runs")
    else:
        RESULTS["wrong"] += 1
        print("BAD inputs changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
