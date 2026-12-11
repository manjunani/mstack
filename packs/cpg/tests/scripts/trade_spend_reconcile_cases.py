#!/usr/bin/env python3
"""Run trade-spend-reconcile's script on small made-up plan, invoice and deduction files and compare each exit code.

  trade_spend_reconcile_cases.py <path to packs/cpg> <parent folder>

A NEW folder <parent>/cpg-trade-spend-reconcile/ is made (the run refuses if it exists) and filled with CSV files
built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in the
output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The script exits
1 when any case is wrong. All customers, promotions and amounts are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
PLAN = ["customer", "period", "promo_id", "planned_spend", "currency"]
DOCS = ["deduction_id", "customer", "date", "promo_id", "amount", "currency"]
INV = ["invoice_number", "customer", "period", "promo_id", "amount", "currency"]


def write_csv(path, head, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return path


def case(label, script, argv, want, has=(), lacks=()):
    out = subprocess.run([sys.executable, str(script)] + [str(a) for a in argv], capture_output=True, text=True)
    text = out.stdout + out.stderr
    lines = [ln for ln in out.stdout.strip().splitlines() if ln.strip()]
    last = lines[-1] if lines else ""
    problems = []
    if out.returncode != want:
        problems.append(f"exit {out.returncode}, expected {want}")
    if "--help" not in argv:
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
    script = (args.pack / "skills" / "trade-spend-reconcile" / "scripts" / "trade_spend_reconcile.py").resolve()
    work = args.parent / "cpg-trade-spend-reconcile"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "unplanned deduction"])

    plan = write_csv(work / "plan.csv", PLAN, [
        ["North Pier Grocers", "2026-10", "P-100", "5000.00", "USD"],
        ["North Pier Grocers", "2026-11", "P-101", "3000.00", "USD"],
        ["Hollow Oak Market", "2026-11", "P-200", "2000.00", "USD"],
        ["Hollow Oak Market", "2026-11", "P-201", "1000.00", "USD"],
    ])
    ded_ok = write_csv(work / "ded-ok.csv", DOCS, [
        ["D-1", "North Pier Grocers", "2026-10-14", "P-100", "4800.00", "USD"],
        ["D-2", "North Pier Grocers", "2026-11-09", "P-101", "2500.00", "USD"],
        ["D-3", "Hollow Oak Market", "2026-11-20", "P-200", "1900.00", "USD"],
    ])
    inv_ok = write_csv(work / "inv-ok.csv", INV, [
        ["BB-1", "Hollow Oak Market", "2026-11", "P-201", "1000.00", "USD"],
    ])
    case("within plan passes", script, ["--plan", plan, "--deductions", ded_ok, "--invoices", inv_ok], 0,
         has=["RESULT pass", "TOTAL | | 11,000.00 | 1,000.00 | 9,200.00 | 10,200.00 | 800.00",
              "500.00 of plan 3,000.00 not spent"], lacks=["FAIL"])
    case("deductions only passes", script, ["--plan", plan, "--deductions", ded_ok], 0, has=["3 have a plan"])
    case("invoices only passes", script, ["--plan", plan, "--invoices", inv_ok], 0)

    ded_unpl = write_csv(work / "ded-unplanned.csv", DOCS, [
        ["D-1", "North Pier Grocers", "2026-10-14", "P-100", "4800.00", "USD"],
        ["D-9", "Blue Kettle Stores", "2026-11-03", "P-900", "750.00", "USD"],
    ])
    case("deduction for unplanned customer fails", script, ["--plan", plan, "--deductions", ded_unpl], 1,
         has=["unplanned deduction D-9", "Blue Kettle Stores 2026-11", "1 unplanned deduction(s)"])

    ded_month = write_csv(work / "ded-month.csv", DOCS, [
        ["D-5", "North Pier Grocers", "2026-12-02", "P-101", "400.00", "USD"],
    ])
    case("deduction in unplanned period fails", script, ["--plan", plan, "--deductions", ded_month], 1,
         has=["unplanned deduction D-5", "North Pier Grocers 2026-12"])

    ded_promo = write_csv(work / "ded-promo.csv", DOCS, [
        ["D-6", "Hollow Oak Market", "2026-11-12", "P-299", "300.00", "USD"],
    ])
    case("deduction for unknown promo fails", script, ["--plan", plan, "--deductions", ded_promo], 1,
         has=["promo P-299", "has no such promotion"])

    inv_unpl = write_csv(work / "inv-unplanned.csv", INV, [
        ["BB-7", "Cedar Lane Foods", "2026-11", "", "1200.00", "USD"],
    ])
    case("invoice without a plan fails", script, ["--plan", plan, "--invoices", inv_unpl], 1,
         has=["invoice without a plan BB-7", "1 invoice(s) without a plan"])

    ded_over = write_csv(work / "ded-over.csv", DOCS, [
        ["D-1", "North Pier Grocers", "2026-10-14", "P-100", "4800.00", "USD"],
        ["D-2", "North Pier Grocers", "2026-10-28", "P-100", "700.00", "USD"],
    ])
    case("over-spend fails", script, ["--plan", plan, "--deductions", ded_over], 1,
         has=["over-spend: North Pier Grocers 2026-10 spent 5,500.00 against plan 5,000.00, over by 500.00"])
    case("tolerance of 10% accepts the over-spend", script,
         ["--plan", plan, "--deductions", ded_over, "--tolerance-percent", "10"], 0, has=["10% of plan"])
    case("over-spend split across invoice and deduction", script,
         ["--plan", plan, "--deductions", ded_ok, "--invoices", write_csv(work / "inv-over.csv", INV, [
             ["BB-2", "Hollow Oak Market", "2026-11", "P-201", "1200.00", "USD"]])], 1,
         has=["Hollow Oak Market 2026-11 spent 3,100.00 against plan 3,000.00"])

    ded_promo_over = write_csv(work / "ded-promo-over.csv", DOCS, [
        ["D-3", "Hollow Oak Market", "2026-11-20", "P-200", "2400.00", "USD"],
    ])
    case("promo over plan inside a group within plan fails", script,
         ["--plan", plan, "--deductions", ded_promo_over], 1,
         has=["promo P-200 spent 2,400.00 against plan 2,000.00"])

    ded_dup = write_csv(work / "ded-dup.csv", DOCS, [
        ["D-1", "North Pier Grocers", "2026-10-14", "P-100", "1000.00", "USD"],
        ["D-1", "North Pier Grocers", "2026-10-15", "P-100", "1000.00", "USD"],
    ])
    case("duplicate deduction id fails", script, ["--plan", plan, "--deductions", ded_dup], 1,
         has=["document D-1 for North Pier Grocers appears twice", "1 duplicate document(s)"])

    ded_bad = write_csv(work / "ded-bad.csv", DOCS, [
        ["D-1", "North Pier Grocers", "2026-10-14", "P-100", "four hundred", "USD"],
    ])
    case("unreadable amount is not verified", script, ["--plan", plan, "--deductions", ded_bad], 2,
         has=["unreadable amount", "RESULT not verified"])
    ded_nodate = write_csv(work / "ded-nodate.csv", DOCS, [
        ["D-1", "North Pier Grocers", "14/10/2026", "P-100", "400.00", "USD"],
    ])
    case("date it cannot read is not verified", script, ["--plan", plan, "--deductions", ded_nodate], 2,
         has=["no period and no readable"])
    ded_ccy = write_csv(work / "ded-ccy.csv", DOCS, [
        ["D-1", "North Pier Grocers", "2026-10-14", "P-100", "400.00", "EUR"],
    ])
    case("mixed currency is not verified", script, ["--plan", plan, "--deductions", ded_ccy], 2,
         has=["more than one currency (EUR, USD)"])

    ded_credit = write_csv(work / "ded-credit.csv", DOCS, [
        ["D-1", "North Pier Grocers", "2026-10-14", "P-100", "5300.00", "USD"],
        ["D-1R", "North Pier Grocers", "2026-10-30", "P-100", "(400.00)", "USD"],
    ])
    case("credit brings spend back within plan", script, ["--plan", plan, "--deductions", ded_credit], 0,
         has=["negative amount -400.00"])

    case("no comparison file is blocked", script, ["--plan", plan], 2, has=["blocked: give --deductions"])
    case("missing plan file is blocked", script, ["--plan", work / "nope.csv", "--deductions", ded_ok], 2,
         has=["does not exist"])
    empty = write_csv(work / "plan-empty.csv", PLAN, [])
    case("empty plan is blocked", script, ["--plan", empty, "--deductions", ded_ok], 2, has=["no readable plan rows"])

    odd = write_csv(work / "ded-odd.csv", ["Ref", "Sold-to party", "Posted", "Claim $"], [
        ["D-1", "North Pier Grocers", "2026-10-14", "4800.00"],
    ])
    case("unmapped columns are blocked", script, ["--plan", plan, "--deductions", odd], 2,
         has=["columns seen: Ref", "--map customer="])
    case("--map names the columns", script, ["--plan", plan, "--deductions", odd, "--map", "customer=Sold-to party",
                                             "--map", "amount=Claim $", "--map", "date=Posted"], 0)
    case("bad --map is blocked", script, ["--plan", plan, "--deductions", odd, "--map", "client=Sold-to party"], 2,
         has=["not a canonical name"])
    case("bad tolerance is blocked", script, ["--plan", plan, "--deductions", ded_ok, "--tolerance-percent", "-2"], 2,
         has=["not a number of 0 or more"])

    report = work / "report.csv"
    case("--out writes a new table", script, ["--plan", plan, "--deductions", ded_ok, "--out", report], 0,
         has=["table written to"])
    before = report.read_text() if report.exists() else None
    case("--out refuses to overwrite", script, ["--plan", plan, "--deductions", ded_ok, "--out", report], 2,
         has=["exists; --out only writes a new file"])
    RESULTS["run"] += 1
    if before is None or report.read_text() != before or "North Pier Grocers,2026-10,5000.00" not in before:
        RESULTS["wrong"] += 1
        print("BAD report file missing, changed or without the expected row")
    else:
        print("ok  report file kept unchanged")

    snapshot = plan.read_text()
    case("input left unchanged after runs", script, ["--plan", plan, "--deductions", ded_over], 1)
    RESULTS["run"] += 1
    if plan.read_text() != snapshot:
        RESULTS["wrong"] += 1
        print("BAD plan file was changed")
    else:
        print("ok  plan file unchanged")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
