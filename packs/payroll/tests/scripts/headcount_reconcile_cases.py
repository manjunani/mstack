#!/usr/bin/env python3
"""Run headcount-reconcile's script on small made-up rosters, registers and cost-centre files and compare each
exit code with the expected one.

  headcount_reconcile_cases.py <path to packs/payroll> <parent folder>

A NEW folder <parent>/payroll-headcount-reconcile/ is made (the run refuses if it exists) and filled with CSV and
JSON files built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The script exits 1 when any case is wrong. All ids and amounts are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HR_HEAD = ["employee_id", "status", "hire_date", "termination_date", "cost_centre"]
PAY_HEAD = ["employee_id", "cost_centre", "gross"]
FIN_HEAD = ["cost_centre", "headcount", "cost"]

# a clean month: 2026-11
ROSTER = [
    ["E01", "active", "2021-01-04", "", "CC-A"],
    ["E02", "active", "2022-03-01", "", "CC-A"],
    ["E03", "on_leave", "2020-06-15", "", "CC-B"],
    ["E04", "active", "2024-09-02", "", "CC-B"],
]
PAYROLL = [["E01", "CC-A", "4000.00"], ["E02", "CC-A", "3500.00"], ["E03", "CC-B", "3000.00"],
           ["E04", "CC-B", "2800.00"]]
FINANCE = [["CC-A", "2", "7500.00"], ["CC-B", "2", "5800.00"]]


def write(path, head, rows):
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
    script = (args.pack / "skills" / "headcount-reconcile" / "scripts" / "headcount_reconcile.py").resolve()
    work = args.parent / "payroll-headcount-reconcile"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    per = ["--period", "2026-11"]

    def run(name, roster=ROSTER, payroll=PAYROLL, finance=FINANCE, hr_head=HR_HEAD, pay_head=PAY_HEAD,
            fin_head=FIN_HEAD):
        d = work / name
        argv = ["--hr", write(d / "roster.csv", hr_head, roster), "--payroll", write(d / "payroll.csv", pay_head, payroll)]
        if finance is not None:
            argv += ["--finance", write(d / "finance.csv", fin_head, finance)]
        return argv

    case("help", script, ["--help"], 0, has=["Exit codes", "headcount_basis"])

    base = run("clean")
    case("clean month passes", script, base + per, 0,
         has=["RESULT pass", "headcount 2 agrees", "cost 7500.00 agrees", "rule set: Example"])

    case("no finance file is not verified", script, run("no-fin", finance=None) + per, 2,
         has=["no --finance file", "RESULT not verified"])

    case("not on payroll fails", script, run("missing-pay", payroll=PAYROLL[:3],
                                             finance=[["CC-A", "2", "7500.00"], ["CC-B", "2", "3000.00"]]) + per, 1,
         has=["E04: on the HR roster and employed in the period, but not in the payroll register"])

    case("paid but not on roster fails", script,
         run("ghost", payroll=PAYROLL + [["E99", "CC-A", "1000.00"]],
             finance=[["CC-A", "2", "8500.00"], ["CC-B", "2", "5800.00"]]) + per, 1,
         has=["E99: paid (1000.00) but not on the HR roster"], lacks=["FAIL cost centre"])

    leaver = ROSTER + [["E05", "terminated", "2020-01-06", "2026-09-30", "CC-A"]]
    case("leaver before the period still paid fails", script,
         run("leaver", roster=leaver, payroll=PAYROLL + [["E05", "CC-A", "2000.00"]],
             finance=[["CC-A", "2", "9500.00"], ["CC-B", "2", "5800.00"]]) + per, 1,
         has=["E05: terminated 2026-09-30, before the period, but still paid (2000.00)"])

    leaver_zero = run("leaver-zero", roster=leaver, payroll=PAYROLL + [["E05", "CC-A", "0.00"]])
    case("leaver with a zero row passes", script, leaver_zero + per, 0, lacks=["FAIL"])

    grace_rules = work / "grace-rules.json"
    rules = json.loads((args.pack / "skills" / "headcount-reconcile" / "references" / "reconcile-rules.json").read_text())
    rules["final_pay_grace_days"] = {"value": 45}
    rules["name"], rules["version"] = "Test rules", "t-1"
    grace_rules.write_text(json.dumps(rules))
    case("final pay within grace warns", script,
         run("grace", roster=leaver, payroll=PAYROLL + [["E05", "CC-A", "2000.00"]],
             finance=[["CC-A", "2", "9500.00"], ["CC-B", "2", "5800.00"]]) + per + ["--rules", grace_rules], 0,
         has=["WARN E05", "within the final pay grace of 45 days", "rule set: Test rules version t-1"])

    mid = ROSTER + [["E06", "terminated", "2023-02-01", "2026-11-14", "CC-B"]]
    case("leaver within the period paid is info, period_end headcount excludes", script,
         run("mid", roster=mid, payroll=PAYROLL + [["E06", "CC-B", "1200.00"]],
             finance=[["CC-A", "2", "7500.00"], ["CC-B", "2", "7000.00"]]) + per, 0,
         has=["INFO E06: left 2026-11-14", "CC-B: headcount 2 agrees"])
    any_rules = work / "any-day.json"
    rules2 = dict(rules, headcount_basis="any_day", final_pay_grace_days=0)
    any_rules.write_text(json.dumps(rules2))
    case("any_day basis counts the leaver", script,
         run("mid-any", roster=mid, payroll=PAYROLL + [["E06", "CC-B", "1200.00"]],
             finance=[["CC-A", "2", "7500.00"], ["CC-B", "2", "7000.00"]]) + per + ["--rules", any_rules], 1,
         has=["CC-B: finance headcount 2, HR roster has 3 (any day)"])

    future = ROSTER + [["E07", "active", "2026-12-07", "", "CC-A"]]
    case("new starter after the period not paid passes", script, run("future", roster=future) + per, 0)
    case("new starter after the period paid fails", script,
         run("future-paid", roster=future, payroll=PAYROLL + [["E07", "CC-A", "900.00"]],
             finance=[["CC-A", "2", "8400.00"], ["CC-B", "2", "5800.00"]]) + per, 1,
         has=["E07: hired 2026-12-07, after the period, but paid"])

    unpaid = ROSTER + [["E08", "unpaid_leave", "2019-04-01", "", "CC-B"]]
    case("unpaid leave not paid passes and counts in headcount", script,
         run("unpaid", roster=unpaid, finance=[["CC-A", "2", "7500.00"], ["CC-B", "3", "5800.00"]]) + per, 0,
         has=["CC-B: headcount 3 agrees"])

    case("duplicate roster id fails", script, run("dup-hr", roster=ROSTER + [ROSTER[0]]) + per, 1,
         has=["E01: on the HR roster 2 times"])
    case("paid twice fails", script,
         run("dup-pay", payroll=PAYROLL + [PAYROLL[1]], finance=[["CC-A", "2", "11000.00"], ["CC-B", "2", "5800.00"]]) + per,
         1, has=["E02: paid 2 times"])

    swapped = [r[:] for r in PAYROLL]
    swapped[3][1] = "CC-A"
    case("cost centre differs fails", script,
         run("cc-swap", payroll=swapped, finance=[["CC-A", "2", "10300.00"], ["CC-B", "2", "3000.00"]]) + per, 1,
         has=["E04: cost centre CC-B on the roster but CC-A on the register"])

    case("finance headcount differs fails", script,
         run("fin-hc", finance=[["CC-A", "3", "7500.00"], ["CC-B", "2", "5800.00"]]) + per, 1,
         has=["CC-A: finance headcount 3, HR roster has 2"])
    case("finance cost differs fails", script,
         run("fin-cost", finance=[["CC-A", "2", "7500.00"], ["CC-B", "2", "5900.00"]]) + per, 1,
         has=["CC-B: finance cost 5900.00, register pays 5800.00 (off by 100.00)"])
    case("one cent on cost is rounding", script,
         run("fin-cent", finance=[["CC-A", "2", "7500.01"], ["CC-B", "2", "5800.00"]]) + per, 0)
    case("zero tolerance fails the cent", script,
         run("fin-cent0", finance=[["CC-A", "2", "7500.01"], ["CC-B", "2", "5800.00"]]) + per + ["--tolerance", "0"], 1,
         has=["off by 0.01"])
    case("cost centre missing from finance fails", script, run("fin-miss", finance=FINANCE[:1]) + per, 1,
         has=["CC-B: 2 on the HR roster, not in the finance file"])
    case("finance TOTAL row that does not tie fails", script,
         run("fin-total", finance=FINANCE + [["TOTAL", "4", "13400.00"]]) + per, 1,
         has=["finance TOTAL row cost 13400.00, its cost-centre rows add up to 13300.00"])
    case("register TOTAL row that does not tie fails", script,
         run("reg-total", payroll=PAYROLL + [["TOTAL", "", "13000.00"]]) + per, 1,
         has=["register TOTAL row says 13000.00, the employee rows add up to 13300.00"])
    case("FTE headcount is not verified", script,
         run("fte", finance=[["CC-A", "1.5", "7500.00"], ["CC-B", "2", "5800.00"]]) + per, 2,
         has=["not a whole number"])

    odd = ROSTER + [["E09", "contractor", "2025-01-01", "", "CC-A"]]
    case("unknown status is not verified", script, run("odd-status", roster=odd) + per, 2,
         has=["E09: status 'contractor' is not in the rules file", "CC-A: headcount not compared"])
    nodate = ROSTER + [["E10", "terminated", "2020-01-01", "", "CC-A"]]
    case("leaver with no date is not verified", script, run("no-term", roster=nodate) + per, 2,
         has=["E10: status 'terminated' but no termination date"])
    case("unreadable date is not verified", script,
         run("bad-date", roster=ROSTER[:3] + [["E04", "active", "02/09/2024", "", "CC-B"]]) + per, 2,
         has=["unreadable hire date"])
    case("unreadable amount is not verified", script,
         run("bad-amt", payroll=PAYROLL[:3] + [["E04", "CC-B", "abc"]]) + per, 2, has=["unreadable amount", "CC-B: cost not compared"], lacks=["FAIL"])

    case("start and end instead of period", script, base + ["--start", "2026-11-01", "--end", "2026-11-30"], 0)
    case("no period is blocked", script, base, 2, has=["blocked: no period"])
    case("bad period is blocked", script, base + ["--period", "Nov"], 2, has=["blocked: the period"])
    case("missing file is blocked", script, ["--hr", work / "nope.csv", "--payroll", work / "clean" / "payroll.csv"] + per,
         2, has=["does not exist"])
    case("no payroll argument is blocked", script, ["--hr", work / "clean" / "roster.csv"] + per, 2,
         has=["blocked: give both"])

    odd_head = ["Person Ref", "status", "hire_date", "termination_date", "cost_centre"]
    mapped = run("odd-head", hr_head=odd_head)
    case("no id column is blocked", script, mapped + per, 2, has=["hr columns seen: Person Ref", "--map hr:employee_id="])
    case("--map names the column", script, mapped + per + ["--map", "hr:employee_id=Person Ref"], 0)
    case("bad --map is blocked", script, mapped + per + ["--map", "roster:id=Person Ref"], 2,
         has=["is not FILE:CANON=HEADER"])
    case("finance without headcount or cost is blocked", script,
         run("fin-cols", fin_head=["cost_centre", "budget_owner", "notes"]) + per, 2,
         has=["no headcount or cost column"])
    bad_rules = work / "bad-rules.json"
    bad_rules.write_text("{not json")
    case("unreadable rules file is blocked", script, base + per + ["--rules", bad_rules], 2,
         has=["cannot read the rules file"])

    before = (work / "clean" / "roster.csv").read_bytes()
    case("inputs are not changed", script, base + per, 0)
    if (work / "clean" / "roster.csv").read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD the roster file changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
