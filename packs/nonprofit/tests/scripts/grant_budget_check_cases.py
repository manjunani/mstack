#!/usr/bin/env python3
"""Run grant-budget-check's script on small made-up grant files and compare each exit code with the expected one.

  grant_budget_check_cases.py <path to packs/nonprofit> <parent folder>

A NEW folder <parent>/nonprofit-grant-budget-check/ is made (the run refuses if it exists) and filled with budget,
spend and terms CSVs built here. Each case prints one line: ok or BAD, the label, the exit code and the expected
one. A case can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line
that fits the exit code. The script exits 1 when any case is wrong. All grants, names and amounts are made up.
No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

BUDGET = [["grant", "line", "amount"],
          ["GR-1", "Salaries", "10000.00"], ["GR-1", "Travel", "2000.00"], ["GR-1", "Indirect", "1200.00"]]
SPEND = [["date", "grant", "line", "amount", "description"],
         ["2026-03-01", "GR-1", "Salaries", "9800.00", "Coordinator"],
         ["2026-05-01", "GR-1", "Travel", "1900.00", "Site visits"],
         ["2026-06-01", "GR-1", "Indirect", "1100.00", "Allocation"]]
TERMS = [["grant", "start", "end", "indirect_cap_pct", "variance_pct", "restricted"],
         ["GR-1", "2026-01-01", "2026-12-31", "12", "10", "yes"]]


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        csv.writer(fh).writerows(rows)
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
    script = (args.pack / "skills" / "grant-budget-check" / "scripts" / "grant_budget_check.py").resolve()
    work = args.parent / "nonprofit-grant-budget-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    def files(name, budget=BUDGET, spend=SPEND, terms=TERMS):
        d = work / name
        out = [write(d / "budget.csv", budget), write(d / "actuals.csv", spend)]
        if terms is not None:
            out += ["--terms", write(d / "terms.csv", terms)]
        return out

    case("help", script, ["--help"], 0, has=["Exit codes"])

    base = files("clean")
    case("clean grant passes", script, base, 0,
         has=["RESULT pass", "9.40%, cap 12%", "under-spent"], lacks=["FAIL"])
    before = (work / "clean" / "budget.csv").read_bytes()
    case("input files are not changed", script, base, 0)
    if (work / "clean" / "budget.csv").read_bytes() != before:
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD the budget file changed")

    spend = SPEND + [["2026-07-01", "GR-1", "Travel", "400.00", "Extra trip"]]
    case("over-spend beyond variance fails", script, files("over", spend=spend), 1,
         has=["GR-1 / Travel: spent 2300.00 against budget 2000.00", "15.00%", "allowed variance 10%"])
    spend = SPEND + [["2026-07-01", "GR-1", "Travel", "150.00", "Small extra"]]
    case("over-spend within variance is info", script, files("within", spend=spend), 0,
         has=["within the allowed 10%"])
    case("--variance is used when the terms give none", script,
         files("cli-var", spend=spend, terms=[[c for c in r if c] for r in
                                              [["grant", "start", "end", "indirect_cap_pct"],
                                               ["GR-1", "2026-01-01", "2026-12-31", "12"]]]) + ["--variance", "0"],
         1, has=["allowed variance 0%"])
    budget = [BUDGET[0] + ["variance_pct"]] + [r + ["0"] for r in BUDGET[1:]]
    case("budget row variance wins over the terms", script, files("row-var", budget=budget, spend=spend), 1,
         has=["allowed variance 0%"])

    spend = SPEND + [["2027-01-05", "GR-1", "Salaries", "100.00", "Late invoice"]]
    case("spend after the end date fails", script, files("late", spend=spend), 1,
         has=["dated 2027-01-05 is outside the grant period", "Late invoice"])
    spend = SPEND + [["2025-12-20", "GR-1", "Salaries", "100.00", "Early"]]
    case("spend before the start date fails", script, files("early", spend=spend), 1,
         has=["dated 2025-12-20 is outside"])

    spend = SPEND + [["2026-04-01", "GR-1", "Gala dinner", "500.00", "Event"]]
    case("restricted funds on an off-budget line fail", script, files("restricted", spend=spend), 1,
         has=["GR-1 / Gala dinner: restricted funds used"])
    terms = [TERMS[0], TERMS[1][:5] + ["no"]]
    case("unrestricted grant off-budget line warns", script, files("unrestricted", spend=spend, terms=terms), 0,
         has=["WARN GR-1 / Gala dinner"], lacks=["FAIL"])

    spend = [r if r[2] != "Indirect" else r[:3] + ["1500.00", "Allocation"] for r in SPEND]
    case("indirect above the cap fails", script, files("indirect-high", spend=spend), 1,
         has=["indirect charged 1500.00 on a direct base of 11700.00 = 12.82%, cap 12% (above the cap)"])
    terms = [TERMS[0], TERMS[1][:3] + ["10"] + TERMS[1][4:]]
    case("indirect rate at a 10% cap passes", script, files("cap10", terms=terms), 0,
         has=["= 9.40%, cap 10%", "indirect budgeted 1200.00 on a direct base of 12000.00 = 10.00%"],
         lacks=["FAIL GR-1: indirect budgeted"])
    terms = [TERMS[0], TERMS[1][:3] + ["8"] + TERMS[1][4:]]
    case("budgeted indirect above the cap fails", script, files("cap8", terms=terms), 1,
         has=["FAIL GR-1: indirect budgeted 1200.00", "(above the cap)"])
    case("--base-exclude shrinks the base", script, files("exclude") + ["--base-exclude", "Travel"], 0,
         has=["direct base of 9800.00 = 11.22%"])

    budget = [["grant", "line", "period", "amount"], ["GR-1", "Salaries", "2026-Q1", "5000.00"],
              ["GR-1", "Salaries", "2026-Q2", "5000.00"]]
    spend = [SPEND[0], ["2026-02-01", "GR-1", "Salaries", "4900.00", "Q1"], ["2026-05-01", "GR-1", "Salaries", "5600.00", "Q2"]]
    case("quarter over-spend fails per period", script, files("quarters", budget=budget, spend=spend), 1,
         has=["GR-1 / Salaries 2026-Q2: spent 5600.00"], lacks=["Salaries 2026-Q1: spent 4900.00 against"])
    spend = spend[:2] + [["2026-08-01", "GR-1", "Salaries", "300.00", "Q3"]]
    case("spend in a period with no budget fails", script, files("no-period", budget=budget, spend=spend), 1,
         has=["Salaries 2026-Q3: spent 300.00 in a period with no budget"])
    budget = [["grant", "line", "period", "amount"], ["GR-1", "Salaries", "2026-M1", "5000.00"]]
    case("unreadable period is not verified", script, files("bad-period", budget=budget, spend=spend), 2,
         has=["unreadable value 2026-M1"])

    case("no terms file is not verified", script, files("no-terms", terms=None), 2,
         has=["no --terms file", "RESULT not verified"])
    terms = [TERMS[0], ["GR-9", "2026-01-01", "2026-12-31", "12", "10", "yes"]]
    case("grant missing from terms is not verified", script, files("other-grant", terms=terms), 2,
         has=["GR-1: not in the terms file"])
    terms = [TERMS[0], TERMS[1][:3] + [""] + TERMS[1][4:]]
    case("indirect with no cap is not verified", script, files("no-cap", terms=terms), 2,
         has=["no indirect_cap_pct"])
    spend = SPEND + [["2026-07-01", "GR-1", "Travel", "about fifty", "Taxi"]]
    case("unreadable amount is not verified", script, files("bad-amount", spend=spend), 2,
         has=["unreadable value about fifty"])
    spend = SPEND + [["2027-02-01", "GR-1", "Travel", "fifty", "Taxi"]]
    spend[1] = ["2027-03-01"] + spend[1][1:]
    case("a fail outranks not verified", script, files("fail-and-nv", spend=spend), 1,
         has=["RESULT fail", "1 not verified"])

    case("missing budget file is blocked", script, [work / "nope.csv", base[1]], 2, has=["does not exist"])
    odd = [["Award", "Category", "Approved USD"], ["GR-1", "Salaries", "10000.00"]]
    d = files("odd", budget=odd)
    case("unmapped amount column is blocked", script, d, 2, has=["columns seen in budget.csv", "--map amount="])
    case("--map names the column", script, d + ["--map", "amount=Approved USD"], 1,
         has=["restricted funds used"])
    case("bad --map is blocked", script, d + ["--map", "cash=Approved USD"], 2, has=["not a canonical name"])
    empty = write(work / "empty" / "actuals.csv", [SPEND[0]])
    case("empty spend file is blocked", script, [base[0], empty], 2, has=["has no rows"])
    case("bad --variance is blocked", script, base + ["--variance", "ten"], 2, has=["is not a number"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
