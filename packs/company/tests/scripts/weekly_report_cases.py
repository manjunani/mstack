#!/usr/bin/env python3
"""Run weekly-report's script on small made-up reports and metric CSVs and compare each exit code with the expected one.

  weekly_report_cases.py <path to packs/company> <parent folder>

A NEW folder <parent>/company-weekly-report/ is made (the run refuses if it exists) and filled with Markdown
reports and CSV sources built here. Each case prints one line: ok or BAD, the label, the exit code and the
expected one. A case can also require text in the output, or forbid it, and the last line must be a RESULT or
blocked line that fits the exit code. The script exits 1 when any case is wrong. All figures are made up.
No network.
"""
import argparse
import hashlib
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

MONEY = "week_start,revenue,expenses,cash\n2026-11-23,11200,9000,250000\n2026-11-30,12400,9300,253100\n"
SALES = "week_start,new_deals,pipeline_value\n2026-11-23,4,180000\n2026-11-30,5,195000\n"
SUPPORT = "week_start,tickets_opened,tickets_closed\n2026-11-23,140,132\n2026-11-30,126,130\n"
PRODUCT = "week_start,weekly_active_users,signups,churn\n2026-11-23,2310,180,0.018\n2026-11-30,2450,205,0.021\n"

GOOD = {
    "week": "Week of 2026-11-30",
    "Money": ["- Revenue: $12,400 (+10.7% WoW)", "- Expenses: $9,300 (+3.3% WoW)", "- Cash: $253,100"],
    "Sales": ["- New deals: 5 (+1 WoW)", "- Pipeline value: $195k (+8.3% WoW)"],
    "Support": ["- Tickets opened: 126 (down 10.0% WoW)", "- Tickets closed: 130"],
    "Product": ["| Metric | This week | Last week | WoW |", "|---|---|---|---|",
                "| Weekly active users | 2,450 | 2,310 | +6.1% |", "| Signups | 205 | 180 | +25 |"],
}


def report(path, week="Week of 2026-11-30", drop=(), empty=(), replace=None, extra=None):
    """Write a report built from GOOD; replace maps an old line to a new one."""
    out = ["# Weekly report", ""]
    if week:
        out += [week, ""]
    for sec in ["Money", "Sales", "Support", "Product"]:
        if sec in drop:
            continue
        out += [f"## {sec}", ""]
        if sec not in empty:
            for ln in GOOD[sec]:
                out.append((replace or {}).get(ln, ln))
        out.append("")
    out += extra or []
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    return path


def sources(folder, money=MONEY, sales=SALES, support=SUPPORT, product=PRODUCT):
    folder.mkdir(parents=True, exist_ok=True)
    for name, body in (("money", money), ("sales", sales), ("support", support), ("product", product)):
        if body is not None:
            (folder / f"{name}.csv").write_text(body, encoding="utf-8")
    return folder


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


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "weekly-report" / "scripts" / "weekly_report.py").resolve()
    work = args.parent / "company-weekly-report"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    src = sources(work / "metrics")
    s = ["--sources", src]

    case("help", script, ["--help"], 0, has=["Exit codes"])

    good = report(work / "good.md")
    before = digest(good)
    case("clean report passes", script, [good] + s, 0,
         has=["RESULT pass", "sections: 4 of 4", "Signups last week: 180"], lacks=["FAIL", "NOT VERIFIED"])

    f = report(work / "wrong-value.md", replace={"- New deals: 5 (+1 WoW)": "- New deals: 6 (+1 WoW)"})
    case("number that differs from the source fails", script, [f] + s, 1,
         has=["New deals: report says 6", "new_deals for 2026-11-30 is 5"])

    f = report(work / "wrong-pct.md", replace={"- Expenses: $9,300 (+3.3% WoW)": "- Expenses: $9,300 (+5.0% WoW)"})
    case("wrong % change fails", script, [f] + s, 1, has=["report says +5.0%", "+3.33%"])

    f = report(work / "wrong-sign.md",
               replace={"- Tickets opened: 126 (down 10.0% WoW)": "- Tickets opened: 126 (up 10.0% WoW)"})
    case("change in the wrong direction fails", script, [f] + s, 1, has=["Tickets opened change", "-10.00%"])

    f = report(work / "wrong-abs.md", replace={"| Signups | 205 | 180 | +25 |": "| Signups | 205 | 180 | +30 |"})
    case("wrong absolute change fails", script, [f] + s, 1, has=["report says +30", "source gives +25"])

    f = report(work / "wrong-prev.md",
               replace={"| Signups | 205 | 180 | +25 |": "| Signups | 205 | 170 | +25 |"})
    case("wrong last-week value fails", script, [f] + s, 1, has=["Signups last week: report says 170"])

    f = report(work / "no-support.md", drop=("Support",))
    case("missing section fails", script, [f] + s, 1, has=["section missing: Support", "sections: 3 of 4"])
    case("--sections drops the requirement", script, [f, "--sections", "Money,Sales,Product"] + s, 0)

    f = report(work / "empty-sales.md", empty=("Sales",))
    case("empty section fails", script, [f] + s, 1, has=["section empty: Sales"])

    f = report(work / "rounded.md", replace={"- Revenue: $12,400 (+10.7% WoW)": "- Revenue: $12.4k (+10.7% WoW)"})
    case("value shown rounded to 12.4k passes", script, [f] + s, 0)
    f = report(work / "rounded-bad.md",
               replace={"- Revenue: $12,400 (+10.7% WoW)": "- Revenue: $12.5k (+10.7% WoW)"})
    case("12.5k is outside the shown precision", script, [f] + s, 1, has=["report says $12.5k"])

    f = report(work / "unknown.md", extra=["## Team", "", "- Hires: 2"])
    case("label with no source is not verified", script, [f] + s, 2, has=["L", "Hires: no source column"])
    hires = work / "people.csv"
    hires.write_text("week,hires\n2026-11-30,2\n", encoding="utf-8")
    case("label with a source file passes", script, [f, "--sources", src, hires], 0)

    amb = sources(work / "ambiguous", sales=SALES.replace("new_deals", "revenue"))
    f = report(work / "amb.md", replace={"- New deals: 5 (+1 WoW)": "- Deals: 5"})
    case("label in two files is not verified", script, [f, "--sources", amb], 2, has=["pick one with --map"])
    case("--map picks the file", script, [f, "--sources", amb, "--map", "Revenue=money.csv:revenue",
                                          "--map", "Deals=sales.csv:revenue"], 0)
    case("--map to a missing column is blocked", script, [f, "--sources", amb, "--map", "Revenue=money.csv:nope"], 2,
         has=["blocked: --map names column"])

    f = report(work / "later.md", week="Week of 2026-12-07", drop=("Product",))
    case("no row for the stated week is not verified", script, [f, "--sections", "Money,Sales,Support"] + s, 2,
         has=["no row for the week of 2026-12-07"], lacks=["FAIL"])
    f = report(work / "later-table.md", week="Week of 2026-12-07")
    case("last-week column checked against the week before the stated one", script, [f] + s, 1,
         has=["Signups last week: report says 180", "for 2026-11-30 is 205"])

    noprev = sources(work / "noprev", money="week_start,revenue,expenses,cash\n2026-11-30,12400,9300,253100\n")
    case("no previous row leaves the change not verified", script, [good, "--sources", noprev], 2,
         has=["money.csv has no row for the week of 2026-11-23"])

    zero = sources(work / "zero", sales="week_start,new_deals,pipeline_value\n2026-11-23,0,180000\n2026-11-30,5,195000\n")
    f = report(work / "zero.md", replace={"- New deals: 5 (+1 WoW)": "- New deals: 5 (+100% WoW)"})
    case("% change from zero is not verified", script, [f, "--sources", zero], 2, has=["last week was 0"])

    f = report(work / "prose.md", extra=["We signed 3 pilots this week."])
    case("numbers in prose are not verified", script, [f] + s, 2, has=["numbers in prose"])
    case("--prose warn lets prose through", script, [f, "--prose", "warn"] + s, 0, has=["WARN"])

    f = report(work / "extra-num.md",
               replace={"- Tickets closed: 130": "- Tickets closed: 130 (target 150)"})
    case("unexplained number in a metric line is not verified", script, [f] + s, 2,
         has=["150 is not a value or a week-over-week change"])

    case("--week that differs from the report fails", script, [good, "--week", "2026-11-23"] + s, 1,
         has=["the report says week of 2026-11-30"])
    f = report(work / "noweek.md", week=None)
    case("no week anywhere is blocked", script, [f] + s, 2, has=["blocked: the report states no week"])
    case("--week supplies the week", script, [f, "--week", "2026-11-30"] + s, 0)
    f = report(work / "isoweek.md", week="Week: 2026-W49")
    case("ISO week 2026-W49 is read", script, [f] + s, 0, has=["week 2026-11-30"])

    oddsrc = sources(work / "odd", money="period_label,revenue,expenses,cash\n2026-11-23,11200,9000,250000\n"
                                         "2026-11-30,12400,9300,253100\n")
    case("source with no week column is blocked", script, [good, "--sources", oddsrc], 2,
         has=["money.csv has no week column", "period_label"])
    only = work / "odd-money"
    only.mkdir()
    (only / "money.csv").write_text((oddsrc / "money.csv").read_text())
    f = report(work / "money-only.md", drop=("Sales", "Support", "Product"))
    case("--week-column names it", script, [f, "--sources", only, "--week-column", "period_label",
                                            "--sections", "Money"], 0)

    alias = report(work / "alias.md", replace={"| Weekly active users | 2,450 | 2,310 | +6.1% |":
                                               "| WAU | 2,450 | 2,310 | +6.1% |"})
    case("alias WAU finds weekly_active_users", script, [alias] + s, 0)

    f = report(work / "pct.md", extra=["## Retention", "", "- Churn: 2.1% (+0.3pp WoW)"])
    case("percent metric from a fraction column with pp change", script, [f] + s, 0, has=["Churn change"])
    f = report(work / "pct-bad.md", extra=["## Retention", "", "- Churn: 2.4%"])
    case("wrong percent metric fails", script, [f] + s, 1, has=["Churn: report says 2.4%"])
    f = report(work / "pp-bad.md", extra=["## Retention", "", "- Churn: 2.1% (+0.9pp WoW)"])
    case("wrong pp change fails", script, [f] + s, 1, has=["report says +0.9pp", "source gives +0.300pp"])
    small = sources(work / "small", product="week_start,weekly_active_users,signups,churn\n"
                                            "2026-11-23,2310,180,0.004\n2026-11-30,2450,205,0.005\n")
    f = report(work / "small-pct.md", extra=["## Retention", "", "- Churn: 0.5% (+0.1pp WoW)"])
    case("percent under 1 from a fraction column passes", script, [f, "--sources", small], 0,
         has=["Churn: 0.5% = product.csv churn 0.005"])

    dup = sources(work / "dup", support=SUPPORT + "2026-11-30,127,131\n")
    case("two rows for the week is not verified", script, [good, "--sources", dup], 2, has=["2 rows for the week"])

    f = work / "nometrics.md"
    f.write_text("# Weekly report\n\nWeek of 2026-11-30\n\n## Money\n\nQuiet week.\n\n## Sales\n\nQuiet.\n\n"
                 "## Support\n\nQuiet.\n\n## Product\n\nQuiet.\n", encoding="utf-8")
    case("report with no metric lines is not verified", script, [f] + s, 2, has=["no metric lines"])

    out = work / "findings.json"
    case("--out writes a new findings file", script, [good, "--out", out] + s, 0, has=["findings written"])
    case("--out refuses to overwrite", script, [good, "--out", out] + s, 2, has=["blocked:", "exists"])
    ok = digest(good) == before
    RESULTS["run"] += 1
    if ok:
        print("ok  report left unchanged")
    else:
        RESULTS["wrong"] += 1
        print("BAD report was changed")

    case("missing report is blocked", script, [work / "nope.md"] + s, 2, has=["blocked: report"])
    empty = work / "empty-sources"
    empty.mkdir()
    case("folder with no CSV is blocked", script, [good, "--sources", empty], 2, has=["blocked: no source CSV"])
    case("missing source path is blocked", script, [good, "--sources", work / "none"], 2, has=["does not exist"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
