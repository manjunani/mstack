#!/usr/bin/env python3
"""Run lot-trace's script on small made-up lot records and compare each exit code with the expected one.

  lot_trace_cases.py <path to packs/supply> <parent folder>

A NEW folder <parent>/supply-lot-trace/ is made (the run refuses if it exists) and filled with receipt, production,
shipment and on-hand CSVs built here. Each case prints one line: ok or BAD, the label and the exit code. A case can
also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The script exits 1 when any case is wrong. All lots, suppliers and customers are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
RH = ["lot", "supplier", "supplier_lot", "qty", "date"]
PH = ["output_lot", "input_lot", "qty", "output_qty", "date"]
SH = ["lot", "customer", "qty", "date"]


def write(path, head, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return path


def good_rows():
    rec = [["R-1", "Example Mills", "SL-1", "100", "2026-11-01"], ["R-2", "North Farm Example", "NF-1", "50", "2026-11-01"]]
    prod = [["P-1", "R-1", "100", "80", "2026-11-02"], ["P-1", "R-2", "50", "80", "2026-11-02"]]
    ship = [["P-1", "Corner Grocer (example)", "80", "2026-11-03"]]
    return rec, prod, ship


def folder(work, name, rec, prod, ship, onhand=None):
    d = work / name
    write(d / "receipts.csv", RH, rec)
    if prod is not None:
        write(d / "production.csv", PH, prod)
    if ship is not None:
        write(d / "shipments.csv", SH, ship)
    if onhand is not None:
        write(d / "on_hand.csv", ["lot", "qty"], onhand)
    return d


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
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", type=pathlib.Path, help="path to packs/supply")
    parser.add_argument("parent", type=pathlib.Path, help="folder in which a new run folder is made")
    args = parser.parse_args()
    script = args.pack / "skills" / "lot-trace" / "scripts" / "lot_trace.py"
    if not script.is_file():
        print(f"blocked: {script} not found")
        return 2
    work = args.parent / "supply-lot-trace"
    if work.exists():
        print(f"blocked: {work} exists; give a new parent folder")
        return 2
    work.mkdir(parents=True)

    case("--help works", script, ["--help"], 0, has=["broken link", "no origin"])

    rec, prod, ship = good_rows()
    d = folder(work, "good", rec, prod, ship)
    case("clean chain passes", script, [d], 0, has=["RESULT pass", "Checked 3 lots"], lacks=["FAIL"])
    case("--lot shows the chain", script, [d, "--lot", "P-1"], 0,
         has=["Example Mills lot SL-1", "North Farm Example lot NF-1", "Corner Grocer (example)"])
    case("--lot on a supplier-side lot goes forward", script, [d, "--lot", "R-2"], 0, has=["lots in chain: P-1, R-2"])
    case("unknown --lot is blocked", script, [d, "--lot", "X-9"], 2, has=["blocked: lot 'X-9'"])

    out = work / "trace.json"
    case("--out writes a new file", script, [d, "--out", out], 0, has=["Wrote"])
    case("--out refuses an existing file", script, [d, "--out", out], 2, has=["exists"])

    case("explicit files work", script, ["--receipts", d / "receipts.csv", "--production", d / "production.csv",
                                         "--shipments", d / "shipments.csv"], 0)

    rec, prod, ship = good_rows()
    rec[1][2] = ""
    d = folder(work, "no-supplier-lot", rec, prod, ship)
    case("receipt with no supplier lot fails", script, [d], 1,
         has=["R-2 received with no supplier lot", "no origin: P-1 traces back to R-2"])

    rec, prod, ship = good_rows()
    prod.append(["P-1", "R-77", "10", "80", "2026-11-02"])
    d = folder(work, "orphan-input", rec, prod, ship)
    case("input lot with no record is a broken link", script, [d], 1,
         has=["R-77 has no receipt and no production record but is used in P-1"])

    rec, prod, ship = good_rows()
    ship.append(["Q-5", "Harbor Deli (example)", "5", "2026-11-03"])
    d = folder(work, "orphan-ship", rec, prod, ship)
    case("shipped lot with no record is a broken link", script, [d], 1, has=["Q-5 has no receipt", "shipped"])

    rec, prod, ship = good_rows()
    ship[0][1] = ""
    d = folder(work, "no-customer", rec, prod, ship)
    case("shipment with no customer fails", script, [d], 1, has=["P-1 shipped with no customer"])

    rec, prod, ship = good_rows()
    prod.append(["P-2", "", "1", "1", "2026-11-02"])
    ship.append(["P-2", "Harbor Deli (example)", "1", "2026-11-03"])
    d = folder(work, "no-input", rec, prod, ship)
    case("production with no input lot fails", script, [d], 1, has=["P-2 produced with no input lot"])

    rec, prod, ship = good_rows()
    prod += [["P-2", "P-3", "1", "5", "2026-11-02"], ["P-3", "P-2", "1", "5", "2026-11-02"]]
    ship.append(["P-3", "Harbor Deli (example)", "1", "2026-11-03"])
    d = folder(work, "cycle", rec, prod, ship)
    case("cycle fails", script, [d], 1, has=["cycle:"])

    rec, prod, ship = good_rows()
    ship[0][3] = "2026-10-30"
    d = folder(work, "early-ship", rec, prod, ship)
    case("shipped before made fails", script, [d], 1, has=["out before in: P-1"])

    rec, prod, ship = good_rows()
    prod[0][4] = "2026-10-20"
    prod[1][4] = "2026-10-20"
    d = folder(work, "early-use", rec, prod, ship)
    case("used before received fails", script, [d], 1, has=["out before in: R-1 used in P-1"])

    rec, prod, ship = good_rows()
    ship.append(["P-1", "Harbor Deli (example)", "5", "2026-11-04"])
    d = folder(work, "over-use", rec, prod, ship)
    case("shipping more than made fails", script, [d], 1, has=["over-use: P-1 out 85", "only 80 came in"])
    case("--tolerance lets a small over-use pass", script, [d, "--tolerance", "5"], 0)
    case("bad --tolerance is blocked", script, [d, "--tolerance", "lots"], 2, has=["blocked: --tolerance"])

    rec, prod, ship = good_rows()
    rec.append(["R-3", "Example Mills", "SL-3", "10", "2026-11-01"])
    d = folder(work, "idle", rec, prod, ship)
    case("lot with no destination warns only", script, [d], 0, has=["WARN no destination: R-3"])
    d = folder(work, "idle-onhand-yes", rec, prod, ship, onhand=[["R-3", "10"]])
    case("idle lot on hand passes quietly", script, [d], 0, lacks=["no destination"])
    d = folder(work, "idle-onhand-no", rec, prod, ship, onhand=[["R-1", "0"]])
    case("idle lot not on hand fails", script, [d], 1, has=["no destination: R-3 was not shipped"])

    rec, prod, ship = good_rows()
    rec.append(["R-1", "Other Mill Example", "OM-1", "5", "2026-11-01"])
    d = folder(work, "two-suppliers", rec, prod, ship)
    case("lot from two suppliers warns", script, [d], 0, has=["two origins: R-1 received from 2 suppliers"])

    rec, prod, ship = good_rows()
    ship[0][3] = "3rd Nov"
    d = folder(work, "bad-date", rec, prod, ship)
    case("unreadable date is not verified", script, [d], 2, has=["unreadable date '3rd Nov'", "RESULT not verified"])

    rec, prod, ship = good_rows()
    ship[0][2] = "eighty"
    d = folder(work, "bad-qty", rec, prod, ship)
    case("unreadable quantity is not verified", script, [d], 2, has=["unreadable quantity 'eighty'"])

    rec, prod, ship = good_rows()
    rec[0][3] = ""
    d = folder(work, "blank-qty", rec, prod, ship)
    case("blank quantity is not verified, not a pass", script, [d], 2,
         has=["R-1: quantity blank (receipts.csv row 2)", "RESULT not verified"], lacks=["RESULT pass"])

    rec, prod, ship = good_rows()
    d = work / "ship-no-qty"
    write(d / "receipts.csv", RH, rec)
    write(d / "production.csv", PH, prod)
    write(d / "shipments.csv", ["lot", "customer", "date"], [["P-1", "Corner Grocer (example)", "2026-11-03"]])
    case("a file with no qty column is named in a warning", script, [d], 0,
         has=["quantities not checked for lots that move through shipments.csv"])

    rec, prod, ship = good_rows()
    d = folder(work, "no-prod", rec, None, [["R-1", "Corner Grocer (example)", "100", "2026-11-02"]])
    case("no production file warns and traces receipts", script, [d], 0, has=["WARN no production file"])

    d = work / "no-receipts"
    write(d / "shipments.csv", SH, [["P-1", "Corner Grocer (example)", "1", "2026-11-03"]])
    case("no receipts file is blocked", script, [d], 2, has=["blocked: no receipts file"])
    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty], 2, has=["blocked: no records found"])
    case("missing folder is blocked", script, [work / "nope"], 2, has=["does not exist"])

    d = work / "odd-headers"
    write(d / "receipts.csv", ["Ref", "Vendor", "Vendor Lot"], [["R-1", "Example Mills", "SL-1"]])
    write(d / "shipments.csv", ["Ref", "Sold to"], [["R-1", "Corner Grocer (example)"]])
    case("unmapped lot column is blocked", script, [d], 2, has=["columns seen: Ref", "--map lot="])
    case("--map names the columns", script, [d, "--map", "lot=Ref", "--map", "customer=Sold to"], 0,
         has=["quantities not checked"])
    case("bad --map is blocked", script, [d, "--map", "batch=Ref"], 2, has=["not a canonical name"])

    before = (work / "good" / "receipts.csv").read_bytes()
    case("input untouched after runs", script, [work / "good"], 0)
    if (work / "good" / "receipts.csv").read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD receipts.csv changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
