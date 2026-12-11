#!/usr/bin/env python3
"""Run report-tie-out's script on small made-up reports, trial balances and ledgers and compare each result.

  report_tie_out_cases.py <path to packs/finance> <parent folder>

A NEW folder <parent>/finance-report-tie-out/ is made (the run refuses if it exists) and filled with CSV and
Markdown files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All figures are made
up. No network.
"""
import argparse
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

TB = """account,name,debit,credit
1000,Cash,70000.00,
2000,Payables,,15000.00
3000,Equity,,19400.00
4000,Product sales,,120000.00
4100,Services,,30000.00
5000,Cost of goods,60000.00,
6000,Salaries,40000.00,
6100,Rent,14400.00,
"""
MAP = """account,line,sign
1*,EXCLUDE,1
2*,EXCLUDE,1
3*,EXCLUDE,1
4*,Revenue,-1
5000,Cost of sales,1
6000,Operating expenses,1
6100,Operating expenses,1
"""
TOTALS = """line,parts
Gross profit,Revenue;-Cost of sales
Operating profit,Gross profit;-Operating expenses
"""
REPORT = """Line,FY2026
Revenue,"150,000.00"
Cost of sales,"60,000.00"
Gross profit,"90,000.00"
Operating expenses,"54,400.00"
Operating profit,"35,600.00"
"""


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
    script = (args.pack / "skills" / "report-tie-out" / "scripts" / "report_tie_out.py").resolve()
    work = args.parent / "finance-report-tie-out"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    def w(name, text):
        p = work / name
        p.write_text(text)
        return p

    tb, mp, tt, rp = w("tb.csv", TB), w("map.csv", MAP), w("totals.csv", TOTALS), w("report.csv", REPORT)
    base = ["--source", tb, "--mapping", mp, "--totals", tt]

    case("help", script, ["--help"], 0, has=["Exit codes", "EXCLUDE"])
    case("clean P&L ties and foots", script, ["--report", rp] + base, 0,
         has=["RESULT pass", "3 of 3 mapped lines tie", "2 total cells foot", "trial balance", "IFRS"])
    before = rp.read_text()
    case("input left unchanged", script, ["--report", rp] + base, 0)
    if rp.read_text() != before:
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD the report file was changed")

    md = w("report.md", "# P&L (made up)\n\n| Line | FY2026 |\n|---|---:|\n| Revenue | 150,000.00 |\n"
                        "| Cost of sales | 60,000.00 |\n| **Gross profit** | **90,000.00** |\n"
                        "| Operating expenses | 54,400.00 |\n| **Operating profit** | **35,600.00** |\n")
    case("markdown table with bold totals", script, ["--report", md] + base, 0, has=["RESULT pass"])

    bad = w("bad-line.csv", REPORT.replace('"54,400.00"', '"52,000.00"').replace('"35,600.00"', '"38,000.00"'))
    case("line off from the source fails", script, ["--report", bad] + base, 1,
         has=["'Operating expenses' does not tie", "off by -2,400.00"], lacks=["'Revenue' does not tie"])

    foot = w("bad-foot.csv", REPORT.replace('"90,000.00"', '"95,000.00"'))
    case("subtotal that does not foot fails", script, ["--report", foot] + base, 1,
         has=["'Gross profit' column FY2026 does not foot", "parts add to 90,000.00"])

    unm = w("map-gap.csv", MAP.replace("6100,Operating expenses,1\n", ""))
    case("unmapped account fails", script, ["--report", rp, "--source", tb, "--mapping", unm, "--totals", tt], 1,
         has=["account 6100", "not in the mapping"])

    twice = w("map-twice.csv", MAP + "6100,Cost of sales,1\n")
    case("account mapped twice fails", script, ["--report", rp, "--source", tb, "--mapping", twice, "--totals", tt],
         1, has=["mapped twice"])

    wild = w("map-wild.csv", MAP + "41*,Other income,-1\n")
    case("account matching two prefix rules fails", script,
         ["--report", rp, "--source", tb, "--mapping", wild, "--totals", tt], 1, has=["more than one mapping rule"])

    gone = w("report-missing.csv", "\n".join(l for l in REPORT.splitlines() if not l.startswith("Cost of sales")) + "\n")
    case("mapped line missing from report fails", script, ["--report", gone] + base, 1,
         has=["'cost of sales'", "not in the report"])

    dup = w("report-dup.csv", REPORT + 'Revenue,"150,000.00"\n')
    case("line twice in the report fails", script, ["--report", dup] + base, 1, has=["appears twice"])

    extra = w("report-extra.csv", REPORT + 'Other income,"1,000.00"\n')
    case("line with no mapping is not verified", script, ["--report", extra] + base, 2,
         has=["'Other income': no mapping", "RESULT not verified"])

    unread = w("report-unread.csv", REPORT.replace('"60,000.00"', "sixty thousand"))
    case("unreadable amount is not verified", script, ["--report", unread] + base, 2, has=["unreadable amount"])

    neg = w("report-neg.csv", "Line,FY2026\nRevenue,150000\nCost of sales,(60000)\nGross profit,90000\n"
                              "Operating expenses,54400\nOperating profit,35600\n")
    negmap = w("map-neg.csv", MAP.replace("5000,Cost of sales,1", "5000,Cost of sales,-1"))
    negtot = w("totals-neg.csv", "line,parts\nGross profit,Revenue;Cost of sales\n"
                                 "Operating profit,Gross profit;-Operating expenses\n")
    case("brackets read as negative", script,
         ["--report", neg, "--source", tb, "--mapping", negmap, "--totals", negtot], 0, has=["RESULT pass"])

    cur = w("report-cur.csv", 'Line,FY2026\nRevenue,"$150,000"\nCost of sales,"$(60,000)"\nGross profit,"$90,000"\n'
                              'Operating expenses,"-$54,400"\nOperating profit,"$35,600"\n')
    curtot = w("totals-cur.csv", "line,parts\nGross profit,Revenue;Cost of sales\n"
                                 "Operating profit,Gross profit;Operating expenses\n")
    curmap = w("map-cur.csv", negmap.read_text().replace("6000,Operating expenses,1", "6000,Operating expenses,-1")
               .replace("6100,Operating expenses,1", "6100,Operating expenses,-1"))
    case("currency sign outside brackets or minus still negative", script,
         ["--report", cur, "--source", tb, "--mapping", curmap, "--totals", curtot], 0, has=["RESULT pass"])

    ledger = w("ledger.csv", "date,account,amount\n2026-01-31,4000,-60000\n2026-06-30,4000,-60000\n"
                             "2026-03-31,4100,-30000\n2026-12-31,5000,60000\n2026-12-31,6000,40000\n"
                             "2026-12-31,6100,14400\n2026-12-31,1000,-4400\n")
    case("ledger rows summed per account", script, ["--report", rp, "--source", ledger, "--mapping", mp,
                                                   "--totals", tt], 0, has=["read as a ledger", "RESULT pass"])

    off = w("tb-off.csv", TB + "9999,Suspense,100.00,\n")
    offmap = w("map-off.csv", MAP + "9999,EXCLUDE,1\n")
    case("source not netting to zero warns", script,
         ["--report", rp, "--source", off, "--mapping", offmap, "--totals", tt], 0,
         has=["WARN the source does not net to zero", "ledger-balance"])

    k = w("report-k.csv", "Line,FY2026\nRevenue,150\nCost of sales,60\nGross profit,90\n"
                          "Operating expenses,15\nOperating profit,75\n")
    kmap = w("map-k.csv", MAP.replace("6000,Operating expenses,1\n", "6000,EXCLUDE,1\n"))
    case("report in thousands, rounding within tolerance", script,
         ["--report", k, "--source", tb, "--mapping", kmap, "--totals", tt, "--scale", "1000", "--decimals", "0",
          "--tolerance", "1"], 0, has=["rounding difference"])
    case("report in thousands, zero tolerance fails", script,
         ["--report", k, "--source", tb, "--mapping", kmap, "--totals", tt, "--scale", "1000", "--decimals", "0",
          "--tolerance", "0"], 1, has=["does not tie"])

    q = w("quarters.csv", "Line,Q1,Q2,Total\nRevenue,70000,80000,150000\nCost of sales,30000,30000,60000\n"
                          "Gross profit,40000,50000,90000\nOperating expenses,27200,27200,54400\n"
                          "Operating profit,12800,22800,35600\n")
    case("cross-foot passes", script, ["--report", q] + base + ["--column", "Total", "--cross-foot", "Total"], 0,
         has=["5 of 5 rows cross-foot"])
    q2 = w("quarters-bad.csv", q.read_text().replace("Cost of sales,30000,30000", "Cost of sales,30000,35000")
           .replace("Gross profit,40000,50000", "Gross profit,40000,45000"))
    case("row that does not cross-foot fails", script,
         ["--report", q2] + base + ["--column", "Total", "--cross-foot", "Total=Q1,Q2"], 1,
         has=["'Cost of sales' does not cross-foot", "'Gross profit' does not cross-foot"],
         lacks=["'Revenue' does not cross-foot"])
    case("cross-foot on an unknown column is blocked", script,
         ["--report", q] + base + ["--cross-foot", "Year"], 2, has=["blocked: --cross-foot"])
    case("unknown --column is blocked", script, ["--report", rp] + base + ["--column", "FY2025"], 2,
         has=["blocked: no column 'FY2025'"])

    nocols = w("tb-nocols.csv", "ref,what,value_a\n1,x,2\n")
    case("source without account column is blocked", script,
         ["--report", rp, "--source", nocols, "--mapping", mp], 2, has=["columns seen: ref", "--account-col"])
    case("--account-col and --amount-col name them", script,
         ["--report", w("one.csv", "Line,FY\nRevenue,2\n"), "--source", nocols,
          "--mapping", w("map-one.csv", "account,line,sign\n1,Revenue,1\n"),
          "--account-col", "ref", "--amount-col", "value_a"], 0, has=["RESULT pass"])
    badmap = w("map-bad.csv", "code_x,caption_y\n4000,Revenue\n")
    case("mapping without account and line is blocked", script,
         ["--report", rp, "--source", tb, "--mapping", badmap], 2, has=["the mapping needs account and line"])
    case("missing file is blocked", script, ["--report", work / "nope.csv"] + base, 2, has=["does not exist"])
    empty = w("empty.md", "no table here\n")
    case("report with no table is blocked", script, ["--report", empty] + base, 2, has=["blocked: no table"])
    badtot = w("totals-bad.csv", "line,parts\nGross profit,Revenue;-Cost of goods\n")
    case("totals naming a line not in the report fails", script,
         ["--report", rp, "--source", tb, "--mapping", mp, "--totals", badtot], 1, has=["are not in the report"])
    case("no totals file says subtotals not checked", script,
         ["--report", rp, "--source", tb, "--mapping", mp], 2, has=["subtotals not checked", "no mapping and no totals"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
