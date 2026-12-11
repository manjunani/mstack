#!/usr/bin/env python3
"""Run ledger-balance's script on small made-up ledgers and compare each exit code with the expected one.

  ledger_balance_cases.py <path to packs/finance> <parent folder>

A NEW folder <parent>/finance-ledger-balance/ is made (the run refuses if it exists) and filled with journal,
chart of accounts and trial balance CSVs built here. Each case prints one line: ok or BAD, the label and the exit
code. A case can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line
that fits the exit code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All accounts and amounts are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
JHEAD = ["entry_id", "date", "account", "debit", "credit"]
CHART = [("1000", "Bank", "yes"), ("1200", "Receivables", "yes"), ("2000", "Payables", "yes"),
         ("3000", "Capital", "yes"), ("4000", "Sales", "yes"), ("5100", "Rent", "yes"), ("5900", "Old costs", "no")]


def write(path, head, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return path


def je(eid, date, dr_acct, cr_acct, amount, cr_amount=None):
    """Two lines of one entry; cr_amount differs from amount to make it unbalanced."""
    return [[eid, date, dr_acct, amount, ""], [eid, date, cr_acct, "", cr_amount or amount]]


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
    script = (args.pack / "skills" / "ledger-balance" / "scripts" / "ledger_balance.py").resolve()
    work = args.parent / "finance-ledger-balance"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    chart = write(work / "accounts.csv", ["account", "name", "active"], CHART)
    good = (je("JE-1", "2026-10-01", "1000", "3000", "5000.00") + je("JE-2", "2026-10-05", "1200", "4000", "1200.00")
            + je("JE-3", "2026-10-10", "5100", "1000", "800.00") + je("JE-4", "2026-11-02", "1000", "1200", "700.00"))
    jgood = write(work / "good.csv", JHEAD, good)
    # nets: 1000 = 5000 - 800 + 700 = 4900; 1200 = 1200 - 700 = 500; 3000 = -5000; 4000 = -1200; 5100 = 800
    tb_rows = [("1000", "4900.00", ""), ("1200", "500.00", ""), ("3000", "", "5000.00"), ("4000", "", "1200.00"),
               ("5100", "800.00", "")]
    tb = write(work / "tb.csv", ["account", "debit", "credit"], tb_rows)
    full = ["--accounts", chart, "--trial-balance", tb, "--closed-through", "2026-09-30"]

    case("help", script, ["--help"], 0, has=["Exit codes", "GAAP"])
    case("clean ledger passes", script, [jgood] + full, 0,
         has=["RESULT pass", "4 of 4 balance", "5 of 5 accounts tie"], lacks=["FAIL"])

    bad = good + je("JE-5", "2026-11-03", "5100", "1000", "300.00", "250.00")
    f = write(work / "unbalanced.csv", JHEAD, bad)
    case("unbalanced entry fails", script, [f, "--skip", "tb,accounts,periods"], 1,
         has=["JE-5: debits 300.00 vs credits 250.00, off by 50.00", "4 of 5 balance"], lacks=["FAIL JE-1"])
    case("tolerance accepts a small difference", script, [f, "--skip", "tb,accounts,periods", "--tolerance", "50"], 0,
         has=["accepted within tolerance"])

    f = write(work / "unknown.csv", JHEAD, good + je("JE-6", "2026-11-04", "6999", "1000", "40.00"))
    case("unknown account fails", script, [f, "--accounts", chart, "--skip", "tb,periods"], 1,
         has=["account 6999: not in the chart of accounts; used by JE-6"])

    f = write(work / "inactive.csv", JHEAD, good + je("JE-7", "2026-11-04", "5900", "1000", "40.00"))
    case("inactive account fails", script, [f, "--accounts", chart, "--skip", "tb,periods"], 1,
         has=["account 5900: inactive in the chart; used by JE-7"])

    f = write(work / "closed.csv", JHEAD, good + je("JE-8", "2026-09-29", "5100", "1000", "60.00"))
    case("posting on or before the lock date fails", script,
         [f, "--closed-through", "2026-09-30", "--skip", "tb,accounts"], 1,
         has=["JE-8: posted 2026-09-29, on or before the lock date 2026-09-30"], lacks=["FAIL JE-1"])
    case("closed month fails", script, [jgood, "--closed-period", "2026-11", "--skip", "tb,accounts"], 1,
         has=["JE-4: posted 2026-11-02, in closed period 2026-11"], lacks=["FAIL JE-3"])

    tb_off = write(work / "tb_off.csv", ["account", "debit", "credit"],
                   [("1000", "4900.00", ""), ("1200", "600.00", ""), ("3000", "", "5000.00"), ("4000", "", "1200.00"),
                    ("5100", "800.00", "")])
    case("trial balance account off fails", script, [jgood, "--trial-balance", tb_off, "--skip", "accounts,periods"], 1,
         has=["tb account 1200: trial balance 600.00 vs ledger net 500.00, off by 100.00",
              "trial balance: debits 6,300.00 vs credits 6,200.00"])

    tb_missing = write(work / "tb_missing.csv", ["account", "debit", "credit"], tb_rows[:4])
    case("account missing from trial balance fails", script,
         [jgood, "--trial-balance", tb_missing, "--skip", "accounts,periods"], 1,
         has=["tb account 5100: not in the trial balance; ledger net 800.00"])

    tb_extra = write(work / "tb_extra.csv", ["account", "debit", "credit"],
                     tb_rows + [("2000", "", "75.00"), ("1000", "75.00", "")])
    case("trial balance account with no ledger lines fails", script,
         [jgood, "--trial-balance", tb_extra, "--skip", "accounts,periods"], 1,
         has=["tb account 2000: trial balance -75.00, no ledger lines"])

    tb_signed = write(work / "tb_signed.csv", ["account", "balance"],
                      [("1000", "4900"), ("1200", "500"), ("3000", "(5000.00)"), ("4000", "-1200"), ("5100", "800")])
    case("signed balance trial balance ties", script, [jgood, "--trial-balance", tb_signed, "--skip", "accounts,periods"],
         0, has=["5 of 5 accounts tie"])

    tb_oct = write(work / "tb_oct.csv", ["account", "debit", "credit"],
                   [("1000", "4200.00", ""), ("1200", "1200.00", ""), ("3000", "", "5000.00"), ("4000", "", "1200.00"),
                    ("5100", "800.00", "")])
    case("--as-of leaves out later lines", script,
         [jgood, "--trial-balance", tb_oct, "--as-of", "2026-10-31", "--skip", "accounts,periods"], 0,
         has=["up to 2026-10-31"])
    case("without --as-of the later lines count", script,
         [jgood, "--trial-balance", tb_oct, "--skip", "accounts,periods"], 1, has=["tb account 1000"])

    signed = [["JE-1", "2026-10-01", "1000", "5000"], ["JE-1", "2026-10-01", "3000", "-5000"],
              ["JE-2", "2026-10-02", "1000", "10"], ["JE-2", "2026-10-02", "4000", "-9"]]
    f = write(work / "signed.csv", ["voucher", "posting_date", "gl_code", "amount"], signed)
    case("signed amount column found by alias", script, [f, "--skip", "tb,accounts,periods"], 1,
         has=["(signed amount)", "JE-2: debits 10.00 vs credits 9.00"])

    case("no inputs for the other checks is not verified", script, [jgood], 2,
         has=["NOT VERIFIED accounts", "NOT VERIFIED periods", "NOT VERIFIED tb"], lacks=["RESULT pass"])
    case("skipped checks are listed, entries-only passes", script, [jgood, "--skip", "tb,accounts,periods"], 0,
         has=["SKIPPED tb", "SKIPPED accounts", "SKIPPED periods"])

    f = write(work / "badamount.csv", JHEAD, good + [["JE-9", "2026-11-05", "5100", "12,0x", ""],
                                                     ["JE-9", "2026-11-05", "1000", "", "12.00"]])
    case("unreadable amount is not verified", script, [f, "--skip", "tb,accounts,periods"], 2,
         has=["'12,0x' is unreadable"], lacks=["FAIL JE-9"])

    f = write(work / "eurofmt.csv", JHEAD, [["JE-1", "2026-10-01", "1000", "1.234,50", ""],
                                            ["JE-1", "2026-10-01", "4000", "", "1234.50"]])
    case("comma-decimal amount is unreadable, not misread", script, [f, "--skip", "tb,accounts,periods"], 2,
         has=["'1.234,50' is unreadable"], lacks=["FAIL JE-1"])

    mixed = [["JE-1", "2026-10-01", "1000", "100.00", "", "USD"], ["JE-1", "2026-10-01", "4000", "", "90.00", "EUR"]]
    f = write(work / "mixed.csv", JHEAD + ["currency"], mixed)
    case("mixed currency entry is not verified", script, [f, "--skip", "tb,accounts,periods"], 2,
         has=["more than one currency (EUR, USD)"], lacks=["FAIL JE-1"])

    one = [["JE-1", "2026-10-01", "1000", "0.00", ""], ["JE-2", "2026-10-02", "1000", "5.00", "5.00"]]
    f = write(work / "warn.csv", JHEAD, one)
    case("single-line and two-sided lines warn only", script, [f, "--skip", "tb,accounts,periods"], 0,
         has=["WARN JE-1: a single-line entry", "both a debit (5.00) and a credit (5.00)"])

    f = write(work / "nocols.csv", ["ref", "when", "what", "value"], [["A", "2026-10-01", "x", "1"]])
    case("unmappable columns block", script, [f], 2, has=["columns seen", "blocked: cannot find"])
    case("--map names the columns", script,
         [f, "--map", "entry=ref", "--map", "account=what", "--map", "amount=value", "--skip", "tb,accounts,periods"], 1,
         has=["A: debits 1.00 vs credits 0.00"])

    case("missing journal blocks", script, [work / "nope.csv"], 2, has=["blocked:"])
    empty = write(work / "empty.csv", JHEAD, [])
    case("empty journal blocks", script, [empty], 2, has=["has no journal lines"])
    case("bad --skip name blocks", script, [jgood, "--skip", "everything"], 2, has=["blocked: --skip"])
    case("bad lock date blocks", script, [jgood, "--closed-through", "30/09/2026"], 2, has=["blocked: a date option"])
    case("missing accounts file blocks", script, [jgood, "--accounts", work / "nochart.csv"], 2, has=["blocked:"])
    badchart = write(work / "badchart.csv", ["code_name"], [["x"]])
    case("chart without account column blocks", script, [jgood, "--accounts", badchart, "--skip", "tb,periods"], 2,
         has=["no account column"])

    before = jgood.read_bytes()
    subprocess.run([sys.executable, str(script), str(jgood)] + [str(a) for a in full], capture_output=True)
    RESULTS["run"] += 1
    if jgood.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD journal changed by the run")
    else:
        print("ok  journal left unchanged")

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
