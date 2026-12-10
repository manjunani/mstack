#!/usr/bin/env python3
"""Run the investor-update-check script on small made-up updates and metrics sheets, and compare each exit code
with the expected one.

  update_check_cases.py <path to packs/money> <parent folder>

A NEW folder <parent>/money-investor-update-check/ is made (the run refuses if it exists) and filled with the
updates and sheets built here. Each case prints one line: ok or BAD, the label, the exit code and the expected
one. A case can also require text in the output, or forbid it, and the last line must be a RESULT or blocked
line that fits the exit code. The script exits 1 when any case is wrong. Nothing outside <parent> is written.
No network. Every company, person and figure is made up.
"""
import argparse
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


def case(label, script, argv, want, has=(), lacks=()):
    RESULTS["run"] += 1
    proc = subprocess.run([sys.executable, str(script), *argv], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    last = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    problems = []
    if proc.returncode != want:
        problems.append(f"exit {proc.returncode}, expected {want}")
    if want == 0 and not last.startswith("RESULT pass"):
        problems.append(f"last line '{last}'")
    if want == 1 and not last.startswith("RESULT fail"):
        problems.append(f"last line '{last}'")
    if want == 2 and not (last.startswith("RESULT not verified") or last.startswith("blocked:")):
        problems.append(f"last line '{last}'")
    for text in has:
        if text not in out:
            problems.append(f"missing '{text}'")
    for text in lacks:
        if text in out:
            problems.append(f"should not contain '{text}'")
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: " + "; ".join(problems))
        print("    " + "\n    ".join(out.splitlines()[-14:]))
    else:
        print(f"ok  {label}: exit {proc.returncode}")


SHEET = """month,mrr,revenue,cash,burn,customers,new_customers,churned,headcount
2025-11,61000,61500,1650000,70000,250,18,4,9
2026-08,88000,88400,1220000,80000,360,22,5,11
2026-09,92500,93000,1140000,81000,372,19,7,12
2026-10,94300,95100,1060000,83000,380,14,6,12
2026-11,101800,102600,980000,81500,391,17,6,13
"""

GOOD = """# Northwind update, November 2026

Hi all,

- MRR grew 8% MoM to $102k, so ARR is now about $1.2M.
- We added 17 new customers and ended at 391 paying customers.
- Net burn was $81.5k and we have $980k in the bank, about 12 months of runway.
- Team of 13.

It was our best month yet.
"""

WRONG = """# Northwind update, November 2026

- MRR grew 8% MoM to $102k, so ARR is now $1.4M.
- Net burn was $81.5k and we have $980k in the bank, which gives us 18 months of runway.
"""

FILES = {
    "metrics.csv": SHEET,
    "good.md": GOOD,
    "wrong.md": WRONG,
    "table.md": """Update for 2026-11

| Metric | Value |
|---|---|
| MRR | $101.8k |
| Revenue | about $100k |
| Customers | 391 |
""",
    "margin.md": """# November 2026

MRR was $101.8k. Gross margin held at 78%.
""",
    "twice.md": """# November 2026 update

MRR closed at $101.8k.

Later in the letter: with MRR at $98k we are on plan.
""",
    "nomonth.md": "MRR is $101.8k and we have 391 customers.\n",
    "nofigures.md": "# November 2026\n\nHi all, a quiet month. More soon.\n",
    "yoy.md": "# November 2026\n\nRevenue is up 67% YoY to $102.6k.\n",
    "yoy-nolastyear.md": "# October 2026\n\nRevenue is up 40% YoY.\n",
    "atleast.md": "# November 2026\n\nWe have 12+ months of runway and over 380 customers.\n",
    "atleast-bad.md": "# November 2026\n\nWe have over 15 months of runway.\n",
    "approx-bad.md": "# November 2026\n\nWe closed with roughly $1.2M in the bank.\n",
    "churn.md": "# November 2026\n\nMonthly churn was 1.6% and we lost 6 customers.\n",
    "churn-bad.md": "# November 2026\n\nMonthly churn was 0.5%.\n",
    "years.md": "# November 2026\n\nCash of $980k gives us 1 year of runway at a burn of $81.5k.\n",
    "falling.md": "# November 2026\n\nNet burn fell 2% from last month to $81.5k.\n",
    "inr.md": "# November 2026\n\nRevenue was ₹8.5 L and cash in bank is ₹1.2 Cr.\n",
    "inr.csv": "month,revenue,cash\n2026-10,800000,12500000\n2026-11,850000,12000000\n",
    "mapped.csv": "Period,Monthly Recurring,Paying\nNov 2026,101800,391\n",
    "mapped.md": "# November 2026\n\nMRR is $101.8k across 391 customers.\n",
    "nomonthcol.csv": "label,mrr\nNov,101800\n",
    "empty.csv": "month,mrr\n",
    "book.xlsx": "not really a workbook\n",
    "words.md": "# November 2026\n\nA record month: MRR hit $101.8k, an all-time high.\n",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", type=pathlib.Path, help="path to packs/money")
    parser.add_argument("parent", type=pathlib.Path, help="folder in which to make money-investor-update-check/")
    args = parser.parse_args()
    script = args.pack / "skills" / "investor-update-check" / "scripts" / "update_check.py"
    if not script.is_file():
        print(f"no script at {script}")
        return 2
    root = args.parent / "money-investor-update-check"
    if root.exists():
        print(f"{root} exists; give a new parent folder")
        return 2
    root.mkdir(parents=True)
    for name, body in FILES.items():
        (root / name).write_text(body, encoding="utf-8")
    p = lambda name: str(root / name)  # noqa: E731
    sheet = p("metrics.csv")

    RESULTS["run"] += 1
    proc = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    if proc.returncode != 0 or "investor update" not in proc.stdout:
        RESULTS["wrong"] += 1
        print("BAD help: --help did not print the description")
    else:
        print("ok  help: exit 0")

    case("good update passes", script, [p("good.md"), sheet], 0,
         has=("month checked: 2026-11", "PASS MRR", "PASS ARR", "PASS runway", "PASS MRR growth",
              "not checked (claims, not figures): 'best month'"))
    case("wrong ARR and runway fail", script, [p("wrong.md"), sheet], 1,
         has=("FAIL ARR: '$1.4M'", "$1.2M", "FAIL runway: '18 months'", "12.0 months",
              "does not equal MRR '$102k' x 12"))
    case("table rows are read", script, [p("table.md"), sheet], 0,
         has=("PASS MRR: '$101.8k'", "PASS revenue: '$100k'", "written as approximate", "PASS customers: '391'"))
    case("metric with no column is not verified", script, [p("margin.md"), sheet], 2,
         has=("NOT VERIFIED gross margin: '78%'", "no column for it in the sheet", "RESULT not verified"))
    case("same metric written two ways fails", script, [p("twice.md"), sheet], 1,
         has=("MRR is written two ways", "FAIL MRR: '$98k'"))
    case("no month in the update is blocked", script, [p("nomonth.md"), sheet], 2,
         has=("blocked: no month found", "--month"))
    case("--month given", script, [p("nomonth.md"), sheet, "--month", "2026-11"], 0,
         has=("month checked: 2026-11 (from --month)",))
    case("bad --month is blocked", script, [p("nomonth.md"), sheet, "--month", "soon"], 2,
         has=("blocked: --month 'soon'",))
    case("month not in the sheet is blocked", script, [p("good.md"), sheet, "--month", "2027-01"], 2,
         has=("blocked: month 2027-01",))
    case("no figures is not verified", script, [p("nofigures.md"), sheet], 2,
         has=("RESULT not verified: no metric figures found",))
    case("YoY growth checked against last year", script, [p("yoy.md"), sheet], 0,
         has=("PASS revenue growth year on year", "2025-11"))
    case("YoY with no row a year back is not verified", script, [p("yoy-nolastyear.md"), sheet], 2,
         has=("NOT VERIFIED revenue growth", "2025-10"))
    case("at least: 12+ months and over 380 customers", script, [p("atleast.md"), sheet], 0,
         has=("written as at least",))
    case("at least: over 15 months fails", script, [p("atleast-bad.md"), sheet], 1,
         has=("FAIL runway: '15 months'",))
    case("approximate outside 5% fails", script, [p("approx-bad.md"), sheet], 1,
         has=("FAIL cash: '$1.2M'", "980,000"))
    case("churn rate derived from the month before", script, [p("churn.md"), sheet], 0,
         has=("PASS churn rate: '1.6%'", "churned / customers of the month before", "PASS customers churned: '6'"))
    case("wrong churn rate fails", script, [p("churn-bad.md"), sheet], 1,
         has=("FAIL churn rate: '0.5%'",))
    case("years read as months", script, [p("years.md"), sheet], 0,
         has=("PASS runway: '1 year'", "PASS runway '1 year' agrees with cash"))
    case("falling growth word", script, [p("falling.md"), sheet], 0,
         has=("PASS burn growth month on month: '2%'", "PASS burn: '$81.5k'"))
    case("lakh and crore", script, [p("inr.md"), p("inr.csv")], 0,
         has=("PASS revenue: '₹8.5 L'", "PASS cash: '₹1.2 Cr'"))
    case("columns mapped with --map", script,
         [p("mapped.md"), p("mapped.csv"), "--map", "mrr=Monthly Recurring", "--map", "customers=Paying"], 0,
         has=("mrr=Monthly Recurring", "PASS MRR", "PASS customers"))
    case("unmapped columns leave metrics not verified", script, [p("mapped.md"), p("mapped.csv")], 2,
         has=("NOT VERIFIED MRR",))
    case("--map to a missing column is blocked", script,
         [p("mapped.md"), p("mapped.csv"), "--map", "mrr=Nope"], 2, has=("blocked: --map mrr=Nope",))
    case("--map with an unknown metric is blocked", script,
         [p("mapped.md"), p("mapped.csv"), "--map", "nps=Paying"], 2, has=("blocked: --map: unknown metric 'nps'",))
    case("no month column is blocked", script, [p("good.md"), p("nomonthcol.csv")], 2,
         has=("blocked: no month column",))
    case("empty sheet is blocked", script, [p("good.md"), p("empty.csv")], 2, has=("blocked:",))
    case("workbook is blocked", script, [p("good.md"), p("book.xlsx")], 2, has=("blocked:", "export"))
    case("missing sheet is blocked", script, [p("good.md"), p("none.csv")], 2, has=("blocked: no metrics sheet",))
    case("missing update is blocked", script, [p("none.md"), sheet], 2, has=("blocked: no update file",))
    case("claim words listed, not checked", script, [p("words.md"), sheet], 0,
         has=("'record'", "'all-time high'", "not checked"))
    case("inputs unchanged", script, [p("good.md"), sheet], 0)
    if (root / "good.md").read_text(encoding="utf-8") != GOOD or (root / "metrics.csv").read_text(encoding="utf-8") != SHEET:
        RESULTS["wrong"] += 1
        print("BAD inputs were changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
