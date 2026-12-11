#!/usr/bin/env python3
"""Run payroll-check's script on small made-up payroll registers and compare each exit code with the expected one.

  payroll_check_cases.py <path to packs/payroll> <parent folder>

A NEW folder <parent>/payroll-payroll-check/ is made (the run refuses if it exists) and filled with CSV registers,
rules files and totals files built here. Each case prints one line: ok or BAD, the label and the exit code. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All ids, names and amounts are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys
from decimal import Decimal as D, ROUND_HALF_UP

RESULTS = {"run": 0, "wrong": 0}
DEDS = ["pension", "example_tax", "health"]
HEAD = ["employee_id", "name", "pay_type", "rate", "hours", "overtime_hours", "salary", "gross"] + DEDS + \
    ["total_deductions", "net"]
RULES = {"name": "Case rules", "version": "test-1", "overtime_multiplier": "1.5",
         "deductions": {"pension": {"type": "percent", "percent": "5", "cap": "250"},
                        "example_tax": {"type": "percent", "percent": "10", "less": ["pension"]},
                        "health": {"type": "fixed", "amount": "40"}}}


def q(d):
    return d.quantize(D("0.01"), ROUND_HALF_UP)


def emp(eid, salary=None, rate=None, hours=None, ot=None, **over):
    """One correct register row under RULES; keyword arguments override a column."""
    if salary is not None:
        gross = q(D(salary))
        row = dict(pay_type="salary", salary=salary, rate="", hours="", overtime_hours="")
    else:
        gross = q(D(rate) * D(hours) + D(ot or "0") * D(rate) * D("1.5"))
        row = dict(pay_type="hourly", salary="", rate=rate, hours=hours, overtime_hours=ot or "")
    pension = min(q(gross * 5 / 100), D("250"))
    tax = q((gross - pension) * 10 / 100)
    health = D("40.00")
    total = pension + tax + health
    row.update(employee_id=eid, name=f"Test {eid}", gross=str(gross), pension=str(pension), example_tax=str(tax),
               health=str(health), total_deductions=str(total), net=str(q(gross - total)))
    row.update(over)
    return row


def total_row(rows, **over):
    t = {"employee_id": "TOTAL"}
    for c in ["gross"] + DEDS + ["total_deductions", "net"]:
        t[c] = str(sum(D(r[c] or "0") for r in rows))
    t.update(over)
    return t


def write_csv(path, rows, head=HEAD):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2))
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
    script = (args.pack / "skills" / "payroll-check" / "scripts" / "payroll_check.py").resolve()
    work = args.parent / "payroll-payroll-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    rules = write_json(work / "rules.json", RULES)
    R = ["--rules", rules]

    case("help", script, ["--help"], 0, has=["Exit codes", "Not tax"])

    good = [emp("E001", salary="4000.00"), emp("E002", salary="6000.00"),
            emp("E003", rate="25.00", hours="160", ot="10"), emp("E004", salary="3000.00")]
    f = write_csv(work / "clean.csv", good + [total_row(good)])
    case("clean register passes", script, [f] + R, 0,
         has=["RESULT pass", "4 of 4", "ties on gross", "Case rules test-1"], lacks=["FAIL"])
    before = f.read_bytes()
    case("input is not changed", script, [f] + R, 0)
    if f.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD register was changed by the script")

    rows = [emp("E001", salary="4000.00"), emp("E002", rate="20.00", hours="40", gross="900.00",
                                              pension="45.00", example_tax="85.50", total_deductions="170.50",
                                              net="729.50")]
    f = write_csv(work / "gross.csv", rows + [total_row(rows)])
    case("wrong hourly gross fails", script, [f] + R, 1, has=["E002: gross says 900.00", "= 800.00"],
         lacks=["FAIL E001"])

    rows = [emp("E001", salary="6000.00", pension="300.00", example_tax="570.00", total_deductions="910.00",
                net="5090.00")]
    f = write_csv(work / "cap.csv", rows + [total_row(rows)])
    case("percent over cap fails", script, [f] + R, 1, has=["pension says 300.00", "capped at 250", "ties on"])

    rows = [emp("E001", salary="3000.00", health="50.00", total_deductions="485.00", net="2515.00")]
    f = write_csv(work / "fixed.csv", rows + [total_row(rows)])
    case("wrong fixed deduction fails", script, [f] + R, 1, has=["health says 50.00", "fixed 40.00"])

    rows = [emp("E001", salary="3000.00", example_tax="300.00", total_deductions="490.00", net="2510.00")]
    f = write_csv(work / "less.csv", rows + [total_row(rows)])
    case("tax ignoring 'less' fails", script, [f] + R, 1, has=["example_tax says 300.00", "less pension", "285.00"])

    rows = [emp("E001", salary="3000.00", net="2625.00")]
    f = write_csv(work / "net.csv", rows + [total_row(rows)])
    case("net not gross minus deductions fails", script, [f] + R, 1, has=["net says 2625.00", "= 2525.00"])

    rows = [emp("E001", salary="3000.00", total_deductions="500.00", net="2500.00")]
    f = write_csv(work / "tded.csv", rows + [total_row(rows)])
    case("total deductions not the sum fails", script, [f] + R, 1, has=["total deductions says 500.00", "475.00"])

    rows = [emp("E001", salary="100.00", health="400.00", total_deductions="414.50", net="-314.50")]
    f = write_csv(work / "negative.csv", rows + [total_row(rows)])
    case("negative net fails", script, [f] + R, 1, has=["net pay is negative"])

    rows = [emp("E001", salary="3000.00"), emp("E001", salary="4000.00")]
    f = write_csv(work / "dup.csv", rows + [total_row(rows)])
    case("duplicate id fails", script, [f] + R, 1, has=["duplicate employee id"])

    rows = [emp("E001", salary="3000.00"), emp("", salary="4000.00")]
    f = write_csv(work / "noid.csv", rows + [total_row(rows)])
    case("missing id fails", script, [f] + R, 1, has=["has no employee id"])

    rows = [emp("E001", salary="3000.00"), emp("E002", salary="4000.00")]
    f = write_csv(work / "tie.csv", rows + [total_row(rows, net="6000.00")])
    case("TOTAL row net not tied fails", script, [f] + R, 1, has=["TOTAL row 4: net says 6000.00", "ties on gross"],
         lacks=["FAIL E00"])
    tot = write_json(work / "totals-good.json", {"gross": "7000.00", "net": str(D(rows[0]["net"]) + D(rows[1]["net"])),
                                                "employees": 2})
    f = write_csv(work / "nototal.csv", rows)
    case("totals file ties", script, [f, "--totals", tot] + R, 0, has=["totals file totals-good.json: ties on"])
    tot = write_json(work / "totals-bad.json", {"gross": "7100.00", "employees": 3})
    case("totals file gross and count off fail", script, [f, "--totals", tot] + R, 1,
         has=["gross says 7100.00", "says 3 employees"])
    case("no totals at all is not verified", script, [f] + R, 2, has=["no TOTAL row and no --totals"])

    f = write_csv(work / "two-totals.csv", rows + [total_row(rows), total_row(rows)])
    case("two TOTAL rows fail", script, [f] + R, 1, has=["2 TOTAL rows"])

    rows = [emp("E001", salary="4000.00")]
    f = write_csv(work / "norules.csv", rows + [total_row(rows)])
    case("no rules file is not verified", script, [f], 2, has=["no --rules file"])

    rules_no_ot = write_json(work / "rules-no-ot.json", {k: v for k, v in RULES.items() if k != "overtime_multiplier"})
    rows = [emp("E001", rate="25.00", hours="160", ot="10")]
    f = write_csv(work / "ot.csv", rows + [total_row(rows)])
    case("overtime without multiplier is not verified", script, [f, "--rules", rules_no_ot], 2,
         has=["no overtime_multiplier"])

    annual = write_json(work / "rules-annual.json", dict(RULES, salary_periods_per_year={"value": 12}))
    rows = [emp("E001", salary="3000.00")]
    rows[0]["salary"] = "36000.00"
    f = write_csv(work / "annual.csv", rows + [total_row(rows)])
    case("annual salary / 12 passes", script, [f, "--rules", annual], 0)

    capped = write_json(work / "rules-basecap.json",
                        {"deductions": {"levy": {"type": "percent", "percent": "2", "base_cap": "5000"}}})
    head = ["employee_id", "salary", "gross", "levy", "total_deductions", "net"]
    rows = [{"employee_id": "E001", "salary": "8000.00", "gross": "8000.00", "levy": "100.00",
             "total_deductions": "100.00", "net": "7900.00"},
            {"employee_id": "E002", "salary": "8000.00", "gross": "8000.00", "levy": "160.00",
             "total_deductions": "160.00", "net": "7840.00"}]
    f = write_csv(work / "basecap.csv", rows + [{"employee_id": "Total", "gross": "16000.00", "levy": "260.00",
                                                 "total_deductions": "260.00", "net": "15740.00"}], head)
    case("base cap applied; uncapped levy fails", script, [f, "--rules", capped], 1,
         has=["E002: levy says 160.00", "base capped at 5000"], lacks=["FAIL E001"])

    only = write_json(work / "rules-only.json", dict(RULES, deductions=dict(
        RULES["deductions"], health=dict(RULES["deductions"]["health"], employees=["E001"]))))
    rows = [emp("E001", salary="3000.00"), emp("E002", salary="3000.00")]
    f = write_csv(work / "only.csv", rows + [total_row(rows)])
    case("rule limited to some employees fails for others", script, [f, "--rules", only], 1,
         has=["E002: health says 40.00", "does not apply"], lacks=["FAIL E001"])

    rows = [emp("E001", salary="3000.00", pension="150.01", total_deductions="475.01", net="2524.99")]
    f = write_csv(work / "cent.csv", rows + [total_row(rows)])
    case("one-cent rounding is info", script, [f] + R, 0, has=["rounding difference"])
    case("zero tolerance fails the cent", script, [f, "--tolerance", "0"] + R, 1, has=["off by 0.01"])

    rows = [emp("E001", salary="3000.00", gross="three thousand")]
    f = write_csv(work / "unreadable.csv", rows)
    case("unreadable amount is not verified", script, [f] + R, 2, has=["unreadable amount"])

    rows = [emp("E001", salary="4000.00"), emp("E002", salary="3000.00")]
    tot = total_row(rows)
    rows[1]["pension"] = "abc"
    f = write_csv(work / "unreadable-ded.csv", rows + [tot])
    case("unreadable deduction is not verified, no false fails", script, [f] + R, 2,
         has=["unreadable pension", "example_tax not checked", "pension not tied"], lacks=["FAIL"])

    head = [h for h in HEAD if h != "health"]
    rows = [emp("E001", salary="3000.00")]
    f = write_csv(work / "nocol.csv", rows + [total_row(rows)], head)
    case("rule with no column is not verified", script, [f] + R, 2, has=["no column 'health'"])

    case("missing register is blocked", script, [work / "nope.csv"] + R, 2, has=["does not exist"])
    f = write_csv(work / "empty.csv", [])
    case("no rows is blocked", script, [f] + R, 2, has=["blocked: no employee rows"])
    bad_rules = write_json(work / "rules-bad.json", {"deductions": {"x": {"type": "sliding"}}})
    f = write_csv(work / "ok.csv", good + [total_row(good)])
    case("unknown rule type is blocked", script, [f, "--rules", bad_rules], 2, has=["use percent or fixed"])
    bad_less = write_json(work / "rules-less.json", {"deductions": {"t": {"type": "percent", "percent": "1",
                                                                          "less": ["ghost"]}}})
    case("'less' naming an unknown rule is blocked", script, [f, "--rules", bad_less], 2, has=["ghost"])

    head = ["Staff No", "pay_type", "salary", "Gross Pay"] + DEDS + ["total_deductions", "net"]
    rows = [emp("E001", salary="4000.00")]
    rows = [dict(r, **{"Staff No": r["employee_id"], "Gross Pay": r["gross"]}) for r in rows]
    f = write_csv(work / "odd.csv", rows + [dict(total_row(rows), **{"Staff No": "TOTAL"})], head)
    case("no id column is blocked", script, [f] + R, 2, has=["columns seen: Staff No", "--map employee_id="])
    case("--map names the columns", script, [f, "--map", "employee_id=Staff No", "--map", "gross=Gross Pay"] + R, 0)
    case("bad --map is blocked", script, [f, "--map", "staff=Staff No"] + R, 2, has=["not a canonical name"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
