#!/usr/bin/env python3
"""Run cdr-reconcile's script on small made-up CDR and billing files and compare each exit code with the expected one.

  cdr_reconcile_cases.py <path to packs/telecom> <parent folder>

A NEW folder <parent>/telecom-cdr-reconcile/ is made (the run refuses if it exists) and filled with CDR, billing
and rules files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All accounts, record ids and prices are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
CDR_HEAD = ["record_id", "account", "start_time", "type", "duration_s", "bytes"]
BILL_HEAD = ["record_id", "account", "period", "quantity", "amount"]
RULES = {"rules": {
    "voice": {"value": {"increment": "60/60", "unit_size": 60, "price_per_unit": "0.10"}},
    "business/voice": {"value": {"increment": "30/6", "unit_size": 60, "price_per_unit": "0.08"}},
    "sms": {"value": {"first": 1, "increment": 1, "unit_size": 1, "price_per_unit": "0.05"}},
    "data": {"value": {"first": 0, "increment": 1024, "unit_size": 1048576, "price_per_unit": "0.01"}},
}}

# record id, account, start, type, seconds, bytes -> billed quantity, amount under RULES
GOOD = [
    ("R-1", "ACC-1", "2026-11-02T09:00:00", "voice", "125", "", "3", "0.30"),
    ("R-2", "ACC-1", "2026-11-03T10:00:00", "sms", "", "", "1", "0.05"),
    ("R-3", "ACC-1", "2026-11-04T11:00:00", "data", "", "5242880", "5", "0.05"),
    ("R-4", "ACC-2", "2026-11-05T12:00:00", "voice", "60", "", "1", "0.10"),
    ("R-5", "ACC-2", "2026-11-06T13:00:00", "voice", "0", "", "", ""),
]


def write_csv(path, head, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return path


def make(work, name, records=GOOD, bill_edit=None, cdr_edit=None, extra_bills=()):
    """Write cdrs.csv and billed.csv for a set of records; billed lines skip zero-amount records."""
    d = work / name
    cdr_rows = [list(r[:6]) for r in records]
    bill_rows = [[r[0], r[1], r[2][:7], r[6], r[7]] for r in records if r[7]]
    if cdr_edit:
        cdr_edit(cdr_rows)
    if bill_edit:
        bill_edit(bill_rows)
    bill_rows += [list(x) for x in extra_bills]
    return write_csv(d / "cdrs.csv", CDR_HEAD, cdr_rows), write_csv(d / "billed.csv", BILL_HEAD, bill_rows)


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
    script = (args.pack / "skills" / "cdr-reconcile" / "scripts" / "cdr_reconcile.py").resolve()
    work = args.parent / "telecom-cdr-reconcile"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    rules = work / "rules.json"
    rules.write_text(json.dumps(RULES))
    r = ["--rules", rules]

    case("help", script, ["--help"], 0, has=["Exit codes", "double-billed"])

    c, b = make(work, "clean")
    case("clean set passes", script, [c, b] + r, 0, has=["RESULT pass", "records reconciled: 5"], lacks=["FAIL"])
    case("zero-second call not billed is fine", script, [c, b] + r, 0, lacks=["R-5"])

    c, b = make(work, "unbilled", bill_edit=lambda rows: rows.pop(3))
    case("unbilled record fails", script, [c, b] + r, 1, has=["FAIL unbilled: R-4", "1 unbilled (R-4)"])

    c, b = make(work, "double", bill_edit=lambda rows: rows.append(list(rows[1])))
    case("double-billed record fails", script, [c, b] + r, 1, has=["FAIL double-billed: R-2", "billed 2 times"])

    c, b = make(work, "orphan", extra_bills=[("R-99", "ACC-1", "2026-11", "1", "0.10")])
    case("billed line with no CDR fails", script, [c, b] + r, 1, has=["FAIL no CDR: R-99"])

    def acct(rows):
        rows[0][1] = "ACC-2"
    c, b = make(work, "account", bill_edit=acct)
    case("billed to the wrong account fails", script, [c, b] + r, 1, has=["wrong account: R-1", "billed to ACC-2"])

    def per(rows):
        rows[0][2] = "2026-12"
    c, b = make(work, "period", bill_edit=per)
    case("billed in the wrong period fails", script, [c, b] + r, 1, has=["wrong period: R-1", "billed in 2026-12"])

    def qty(rows):
        rows[0][3], rows[0][4] = "2", "0.20"
    c, b = make(work, "minutes", bill_edit=qty)
    case("60/60 rounding: 125 s billed as 2 min fails", script, [c, b] + r, 1,
         has=["billed quantity 2, the rules give 3", "billed 0.20, rated 0.30"])

    def price(rows):
        rows[2][4] = "0.50"
    c, b = make(work, "price", bill_edit=price)
    case("data at ten times the price fails", script, [c, b] + r, 1, has=["mis-rated: R-3", "rated 0.05"])

    def cent(rows):
        rows[0][4] = "0.31"
    c, b = make(work, "cent", bill_edit=cent)
    case("one cent is rounding, not mis-rated", script, [c, b] + r, 0, has=["rounding difference"])
    case("zero tolerance fails the cent", script, [c, b, "--tolerance", "0"] + r, 1, has=["off by 0.01"])

    rec = [("B-1", "ACC-5", "2026-11-02T09:00:00", "voice", "40", "", "", "")]
    d = work / "plan"
    c = write_csv(d / "cdrs.csv", CDR_HEAD + ["plan"], [list(rec[0][:6]) + ["business"]])
    b = write_csv(d / "billed.csv", BILL_HEAD, [["B-1", "ACC-5", "2026-11", "0.7", "0.06"]])
    # 30/6: 40 s -> 30 + 12 = 42 s = 0.7 min x 0.08 = 0.056 -> 0.06
    case("plan rule 30/6 rates 40 s as 0.7 min", script, [c, b] + r, 0, has=["RESULT pass"])

    c, b = make(work, "hms", cdr_edit=lambda rows: rows[0].__setitem__(4, "00:02:05"))
    case("duration as HH:MM:SS is read", script, [c, b] + r, 0)

    c, b = make(work, "no-rules")
    case("no rules and no rated amount is not verified", script, [c, b], 2,
         has=["no rating rule for type 'voice'", "RESULT not verified"])

    d = work / "rated-col"
    c = write_csv(d / "cdrs.csv", CDR_HEAD + ["rated_amount"],
                  [["Q-1", "ACC-1", "2026-11-02T09:00:00", "voice", "125", "", "0.30"],
                   ["Q-2", "ACC-1", "2026-11-03T09:00:00", "sms", "", "", "0.05"]])
    b = write_csv(d / "billed.csv", BILL_HEAD, [["Q-1", "ACC-1", "2026-11", "3", "0.30"], ["Q-2", "ACC-1", "2026-11", "1", "0.07"]])
    case("CDR rated amount used without rules", script, [c, b], 1, has=["mis-rated: Q-2", "rated 0.05"], lacks=["Q-1:"])
    c2 = write_csv(d / "cdrs-conflict.csv", CDR_HEAD + ["rated_amount"],
                   [["Q-1", "ACC-1", "2026-11-02T09:00:00", "voice", "125", "", "0.20"],
                    ["Q-2", "ACC-1", "2026-11-03T09:00:00", "sms", "", "", "0.05"]])
    b2 = write_csv(d / "billed-ok.csv", BILL_HEAD, [["Q-1", "ACC-1", "2026-11", "3", "0.30"], ["Q-2", "ACC-1", "2026-11", "1", "0.05"]])
    case("CDR rated amount disagrees with the rules", script, [c2, b2] + r, 1, has=["the CDR says rated 0.20, the rules give 0.30"])

    c, b = make(work, "dup-cdr", cdr_edit=lambda rows: rows.append(list(rows[0])))
    case("duplicate CDR id is not verified", script, [c, b] + r, 2, has=["appears 2 times in the CDR file"])

    c, b = make(work, "bad-start", cdr_edit=lambda rows: rows[1].__setitem__(2, "yesterday"))
    case("unreadable start time is not verified", script, [c, b] + r, 2, has=["unreadable start time"])

    c, b = make(work, "later", records=GOOD + [("R-6", "ACC-1", "2026-12-01T00:10:00", "voice", "60", "", "1", "0.10")],
                bill_edit=lambda rows: rows.pop())
    case("next month's CDR is not called unbilled", script, [c, b] + r, 0, has=["outside the periods 2026-11"], lacks=["R-6"])
    case("--period brings it in and it is unbilled", script, [c, b, "--period", "2026-11", "--period", "2026-12"] + r, 1,
         has=["FAIL unbilled: R-6"])

    c, b = make(work, "cycle", records=[("Y-1", "ACC-1", "2026-11-10T09:00:00", "voice", "60", "", "1", "0.10")],
                bill_edit=lambda rows: rows[0].__setitem__(2, "2026-10"))
    case("cycle day 15 puts 10 Nov in the October cycle", script, [c, b, "--cycle-day", "15"] + r, 0)
    case("calendar month puts it in November", script, [c, b] + r, 1, has=["wrong period: Y-1"])

    c, b = make(work, "zoned", cdr_edit=lambda rows: rows[0].__setitem__(2, "2026-11-02T09:00:00+05:30"))
    case("time zone offsets warn", script, [c, b] + r, 0, has=["WARN 1 CDR start time(s) carry a time zone offset"])

    c, b = make(work, "no-id-line", extra_bills=[("", "ACC-1", "2026-11", "1", "0.10")])
    case("billed line without a record id is not verified", script, [c, b] + r, 2, has=["billed line without a record id"])

    # summary billed file
    d = work / "summary"
    c, _ = make(work, "summary")
    sh = ["account", "period", "type", "count", "quantity", "amount"]
    good = [["ACC-1", "2026-11", "voice", "1", "3", "0.30"], ["ACC-1", "2026-11", "sms", "1", "1", "0.05"],
            ["ACC-1", "2026-11", "data", "1", "5", "0.05"], ["ACC-2", "2026-11", "voice", "1", "1", "0.10"]]
    s = write_csv(d / "summary.csv", sh, good)
    case("summary without --totals-only is not verified", script, [c, s] + r, 2, has=["record level: the billed file has no record id"])
    case("summary totals match with --totals-only", script, [c, s, "--totals-only"] + r, 0, has=["totals only"])
    bad = [list(x) for x in good]
    bad[0][5] = "0.40"
    bad.pop(3)
    s2 = write_csv(d / "summary-bad.csv", sh, bad)
    case("summary amount off and a missing group fail", script, [c, s2, "--totals-only"] + r, 1,
         has=["mis-rated: ACC-1 2026-11 voice", "unbilled: ACC-2 2026-11 voice"])
    over = [list(x) for x in good]
    over[1][3] = "2"
    s3 = write_csv(d / "summary-count.csv", sh, over)
    case("summary count above the CDRs is double-billed", script, [c, s3, "--totals-only"] + r, 1,
         has=["double-billed: ACC-1 2026-11 sms", "billed 2 records"])

    later = write_csv(d / "cdrs-later.csv", CDR_HEAD,
                      [["L-1", "ACC-1", "2026-11-02T09:00:00", "voice", "60", ""],
                       ["L-2", "ACC-1", "2026-12-02T09:00:00", "voice", "60", ""]])
    s4 = write_csv(d / "summary-two.csv", sh, [["ACC-1", "2026-11", "voice", "1", "1", "0.10"],
                                              ["ACC-1", "2026-12", "voice", "1", "1", "0.10"]])
    case("summary row outside --period is not called no CDR", script,
         [later, s4, "--totals-only", "--period", "2026-12"] + r, 0,
         has=["1 billed row(s) outside the periods 2026-12"], lacks=["no CDR"])

    # --out
    c, b = make(work, "out", bill_edit=lambda rows: rows.pop(3))
    out = work / "out" / "findings.csv"
    case("--out writes a new findings file", script, [c, b, "--out", out] + r, 1, has=["findings written to"])
    rows = list(csv.reader(open(out))) if out.exists() else []
    ok = len(rows) == 2 and rows[1][0] == "R-4" and rows[1][3] == "unbilled"
    RESULTS["run"] += 1
    if ok:
        print("ok  findings file lists R-4 as unbilled")
    else:
        RESULTS["wrong"] += 1
        print(f"BAD findings file content: {rows}")
    case("--out refuses to overwrite", script, [c, b, "--out", out] + r, 2, has=["blocked:", "exists"])

    before = (work / "clean" / "billed.csv").read_bytes()
    case("input files are not changed", script, [work / "clean" / "cdrs.csv", work / "clean" / "billed.csv"] + r, 0)
    RESULTS["run"] += 1
    if (work / "clean" / "billed.csv").read_bytes() == before:
        print("ok  billed.csv unchanged after the run")
    else:
        RESULTS["wrong"] += 1
        print("BAD billed.csv changed")

    # blocked
    case("missing file is blocked", script, [work / "nope.csv", b] + r, 2, has=["does not exist"])
    d = work / "odd"
    c = write_csv(d / "cdrs.csv", ["Call Ref", "Acct", "Began", "Kind", "Secs"],
                  [["Z-1", "ACC-1", "2026-11-02T09:00:00", "voice", "60"]])
    b = write_csv(d / "billed.csv", BILL_HEAD, [["Z-1", "ACC-1", "2026-11", "1", "0.10"]])
    case("CDR file without a record id column is blocked", script, [c, b] + r, 2, has=["CDR columns seen: Call Ref", "--map record_id="])
    case("--map names the columns", script, [c, b, "--map", "record_id=Call Ref", "--map", "start=Began",
                                             "--map", "duration=Secs", "--map", "type=Kind"] + r, 0)
    case("bad --map is blocked", script, [c, b, "--map", "callid=Call Ref"] + r, 2, has=["not a canonical name"])
    b3 = write_csv(d / "billed-noamount.csv", ["record_id", "account", "period"], [["Z-1", "ACC-1", "2026-11"]])
    case("billed file without an amount is blocked", script, [c, b3, "--map", "record_id=Call Ref", "--map", "start=Began"] + r, 2,
         has=["billed columns seen"])
    case("bad --period is blocked", script, [c, b, "--period", "Nov"] + r, 2, has=["not YYYY-MM"])
    badrules = work / "bad-rules.json"
    badrules.write_text(json.dumps({"rules": {"voice": {"value": {"increment": "60/0", "price_per_unit": "0.1"}}}}))
    case("rules with a zero increment are blocked", script, [c, b, "--rules", badrules], 2, has=["cannot read the rules file"])
    ref = args.pack / "skills" / "cdr-reconcile" / "references" / "rating-rules.json"
    c, b = make(work, "ref-rules")
    case("the shipped example rules load and say unverified", script, [c, b, "--rules", ref], 0,
         has=["marks its values as not verified"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
