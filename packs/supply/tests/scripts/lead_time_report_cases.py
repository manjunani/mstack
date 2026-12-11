#!/usr/bin/env python3
"""Run lead-time-report's script on small made-up order files and compare each exit code with the expected one.

  lead_time_report_cases.py <path to packs/supply> <parent folder>

A NEW folder <parent>/supply-lead-time-report/ is made (the run refuses if it exists) and filled with CSV files
built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in
the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The script
exits 1 when any case is wrong. All supplier names and orders are made up. No network.
"""
import argparse
import csv
import datetime as dt
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["po", "line", "supplier", "order_date", "promised_date", "receipt_date", "qty"]
ASOF = ["--as-of", "2026-12-10"]


def lines(sup, leads, promise, prefix, start="2026-08-03", gap=7):
    """One row per lead time; None means an open order."""
    out = []
    for k, lead in enumerate(leads):
        od = dt.date.fromisoformat(start) + dt.timedelta(days=gap * k)
        out.append(dict(po=f"{prefix}-{k + 1:03d}", line="1", supplier=sup, order_date=str(od),
                        promised_date=str(od + dt.timedelta(days=promise)),
                        receipt_date="" if lead is None else str(od + dt.timedelta(days=lead)), qty="10"))
    return out


def write_csv(path, rows, head=HEAD):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def case(label, script, argv, want, has=(), lacks=()):
    out = subprocess.run([sys.executable, str(script)] + [str(a) for a in argv], capture_output=True, text=True)
    text = out.stdout + out.stderr
    rows = [ln for ln in out.stdout.strip().splitlines() if ln.strip()]
    last = rows[-1] if rows else ""
    problems = []
    if out.returncode != want:
        problems.append(f"exit {out.returncode}, expected {want}")
    if argv and argv[0] != "--help" and out.returncode in (0, 1, 2) and "usage:" not in out.stderr:
        fits = {0: last.startswith("RESULT pass"), 1: last.startswith("RESULT fail"),
                2: last.startswith("RESULT not verified") or last.startswith("blocked:")}
        if not fits[out.returncode]:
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
    script = (args.pack / "skills" / "lead-time-report" / "scripts" / "lead_time_report.py").resolve()
    work = args.parent / "supply-lead-time-report"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "Tukey"])

    clean = lines("Alder Fasteners", [10, 11, 10, 12, 11], 14, "A") + lines("Birch Castings", [14, 15, 14, 15], 15, "B")
    f = write_csv(work / "clean.csv", clean)
    case("clean file passes", script, [f] + ASOF, 0,
         has=["Alder Fasteners | 5 | 100.0% (5 of 5) | 10.8", "Birch Castings | 4 | 100.0%", "2 suppliers"],
         lacks=["FAIL", "OUTLIER"])
    case("clean file passes a target", script, [f, "--target", "95"] + ASOF, 0, has=["at or above 95% on time"])

    late = lines("Birch Castings", [14, 15, 14, 16, 15, 40], 15, "B")
    f = write_csv(work / "late.csv", late)
    case("no target: late supplier reported, passes", script, [f] + ASOF, 0,
         has=["66.7% (4 of 6)", "B-004/1) 1 day late", "B-006/1) 25 days late"])
    case("outlier listed", script, [f] + ASOF, 0, has=["OUTLIER Birch Castings", "B-006/1): 40 days",
                                                      "usual range 12.0 to 18.0"], lacks=["B-004/1): 16 days"])
    case("below target fails", script, [f, "--target", "90"] + ASOF, 1,
         has=["FAIL Birch Castings: on time 66.7% is below the target 90%"])
    case("target given with percent sign", script, [f, "--target", "60%"] + ASOF, 0)
    case("grace days turn a late line on time", script, [f, "--grace", "1", "--target", "80"] + ASOF, 0,
         has=["83.3% (5 of 6)", "grace set by --grace: 1"])
    case("bad target is a usage error", script, [f, "--target", "abc"] + ASOF, 2, has=["not a percent"])

    few = lines("Cedar Plastics", [20, 21, 22], 22, "C")
    f = write_csv(work / "few.csv", few)
    case("few receipts: no outliers, warned", script, [f] + ASOF, 0, has=["fewer than 4; outliers not computed"])

    rows = lines("Dune Metals", [12, 13, 12, 14], 14, "D")
    rows[2]["receipt_date"] = "2026-08-10"   # ordered 2026-08-17
    f = write_csv(work / "before-order.csv", rows)
    case("receipt before order fails", script, [f] + ASOF, 1,
         has=["D-003/1) Dune Metals: received 2026-08-10 before it was ordered 2026-08-17"])

    rows = lines("Dune Metals", [12, 13, 12, 14], 14, "D")
    rows[1]["promised_date"] = "2026-08-01"  # ordered 2026-08-10
    f = write_csv(work / "promise-before-order.csv", rows)
    case("promise before order fails", script, [f] + ASOF, 1, has=["promised 2026-08-01 is before the order date"])

    rows = lines("Elm Fabrics", [9, 10, 9, 11], 12, "E")
    rows.append(dict(rows[1]))
    f = write_csv(work / "duplicate.csv", rows)
    case("duplicate receipt fails", script, [f] + ASOF, 1, has=["duplicate receipt of E-002/1", "also row 3"])

    rows = lines("Elm Fabrics", [9, 10, 9, 11], 12, "E")
    split = dict(rows[1], receipt_date="2026-08-22")
    f = write_csv(work / "split.csv", rows + [split])
    case("split delivery on another date is not a duplicate", script, [f] + ASOF, 0, lacks=["duplicate"])

    rows = lines("Fir Glass", [12, 13, 12, 14], 14, "F")
    rows[3]["promised_date"] = ""
    f = write_csv(work / "no-promise-row.csv", rows)
    case("received row without promise not verified", script, [f] + ASOF, 2,
         has=["NOT VERIFIED", "F-004/1) Fir Glass: received but no promised date", "RESULT not verified"])

    rows = lines("Fir Glass", [12, 13, 12, 14], 14, "F")
    rows[0]["order_date"] = "03/08/2026"
    f = write_csv(work / "bad-date.csv", rows)
    case("unreadable order date not verified", script, [f] + ASOF, 2, has=["order date unreadable '03/08/2026'"])
    case("--date-format reads it, other rows then unreadable", script,
         [f, "--date-format", "%d/%m/%Y"] + ASOF, 2, has=["unreadable"])

    rows = lines("Fir Glass", [12, 13, 12, 14], 14, "F")
    rows[2]["promised_date"] = "soon"
    f = write_csv(work / "bad-promise.csv", rows)
    case("unreadable promise counted once", script, [f] + ASOF, 2,
         has=["promised date unreadable 'soon'", "1 not verified"], lacks=["received but no promised date"])
    case("negative --grace is blocked", script, [f, "--grace", "-1"] + ASOF, 2, has=["blocked: --grace -1"])

    head = ["po", "line", "supplier", "order_date", "receipt_date"]
    f = write_csv(work / "no-promise-col.csv", lines("Gum Paper", [5, 6, 5, 7], 7, "G"), head)
    case("no promised column not verified", script, [f] + ASOF, 2,
         has=["on time is not computed", "on time not computed", "not computed |"])

    rows = lines("Hazel Wire", [10, 11, None], 14, "H", start="2026-11-01")
    f = write_csv(work / "open.csv", rows)
    case("open order past promise listed, passes", script, [f] + ASOF, 0,
         has=["open orders (no receipt date): 1", "H-003/1) Hazel Wire: open, promised 2026-11-29, 11 days overdue"])
    case("open order before promise not listed", script, [f, "--as-of", "2026-11-20"], 0, lacks=["overdue"])

    f = write_csv(work / "all-open.csv", lines("Hazel Wire", [None, None], 14, "H"))
    case("only open orders not verified", script, [f] + ASOF, 2, has=["no received rows"])

    f = write_csv(work / "empty.csv", [])
    case("no rows is blocked", script, [f] + ASOF, 2, has=["blocked: no order rows"])
    case("missing file is blocked", script, [work / "nope.csv"] + ASOF, 2, has=["does not exist"])

    head = ["PO Ref", "Vendor Name", "Placed", "Promise", "GRN"]
    rows = [{"PO Ref": r["po"], "Vendor Name": r["supplier"], "Placed": r["order_date"],
             "Promise": r["promised_date"], "GRN": r["receipt_date"]} for r in lines("Ivy Labels", [8, 9, 8, 9], 10, "I")]
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("unmapped columns are blocked", script, [f] + ASOF, 2,
         has=["columns seen: PO Ref", "blocked: no column for order_date, receipt_date"])
    case("--map names the columns", script,
         [f, "--map", "supplier=Vendor Name", "--map", "order_date=Placed", "--map", "receipt_date=GRN",
          "--map", "promised_date=Promise", "--map", "po=PO Ref"] + ASOF, 0, has=["Ivy Labels | 4 | 100.0%"])
    case("bad --map is blocked", script, [f, "--map", "vendor=Vendor Name"] + ASOF, 2, has=["not a canonical name"])

    f = write_csv(work / "for-out.csv", clean)
    out = work / "summary.csv"
    case("--out writes a new file", script, [f, "--out", out] + ASOF, 0, has=["summary written to"])
    ok = out.exists() and "Alder Fasteners" in out.read_text()
    RESULTS["run"] += 1
    if not ok:
        RESULTS["wrong"] += 1
    print(f"{'ok ' if ok else 'BAD'} summary file has the suppliers")
    case("--out refuses to overwrite", script, [f, "--out", out] + ASOF, 2, has=["exists; the report never overwrites"])
    before = (work / "for-out.csv").read_text()
    case("input left unchanged", script, [f] + ASOF, 0)
    same = (work / "for-out.csv").read_text() == before
    RESULTS["run"] += 1
    if not same:
        RESULTS["wrong"] += 1
    print(f"{'ok ' if same else 'BAD'} input file unchanged")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
