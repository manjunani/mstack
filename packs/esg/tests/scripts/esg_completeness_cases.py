#!/usr/bin/env python3
"""Run esg-data-completeness's script on small made-up ESG data files and compare each exit code with the expected one.

  esg_completeness_cases.py <path to packs/esg> <parent folder>

A NEW folder <parent>/esg-data-completeness/ is made (the run refuses if it exists) and filled with CSV and JSON
data and checklists built here. Each check prints one line: ok or BAD, the label, the exit code and the expected
one. A check can also require text in the output, or forbid it, and the last line must be a RESULT or blocked
line that fits the exit code. The script exits 1 when any check is wrong. All sites, owners and numbers are made
up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["metric", "period", "site", "value", "unit", "source", "owner", "explanation"]
SITES = ["North Plant", "South Office"]
CHECKLIST = {
    "framework": "Test checklist", "version": "1.0", "periods": ["2024", "2025"], "sites": SITES,
    "yoy_threshold_percent": 20,
    "metrics": [
        {"id": "energy_total", "unit": "MWh", "level": "site"},
        {"id": "water_withdrawal", "unit": ["m3", "cubic metres"], "level": "site"},
        {"id": "employees_total", "unit": "headcount", "level": "group", "yoy_threshold_percent": 10},
        {"id": "climate_policy", "type": "text", "level": "group"},
    ],
}


def complete_rows():
    """Rows that satisfy CHECKLIST, with every change inside its threshold."""
    rows = []
    for metric, unit, base in (("energy_total", "MWh", 1000), ("water_withdrawal", "m3", 5000)):
        for i, site in enumerate(SITES):
            for year, factor in (("2024", 100), ("2025", 105)):
                rows.append(dict(metric=metric, period=year, site=site, value=str(base * (i + 1) * factor // 100),
                                 unit=unit, source=f"Bills {year}", owner="facilities@example.com", explanation=""))
    for year, v in (("2024", "100"), ("2025", "105")):
        rows.append(dict(metric="employees_total", period=year, site="Group", value=v, unit="headcount",
                         source="HR export", owner="people@example.com", explanation=""))
        rows.append(dict(metric="climate_policy", period=year, site="", value="Policy approved by the board",
                         unit="", source="Board minutes", owner="legal@example.org", explanation=""))
    return rows


def find(rows, metric, period, site=None):
    for r in rows:
        if r["metric"] == metric and r["period"] == period and (site is None or r["site"] == site):
            return r
    raise KeyError((metric, period, site))


def write_csv(path, rows, head=HEAD):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def write_json(path, data):
    path.write_text(json.dumps(data, indent=1))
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
    script = (args.pack / "skills" / "esg-data-completeness" / "scripts" / "esg_completeness.py").resolve()
    work = args.parent / "esg-data-completeness"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    cl = write_json(work / "checklist.json", CHECKLIST)

    case("help", script, ["--help"], 0, has=["Exit codes"])

    f = write_csv(work / "complete.csv", complete_rows())
    case("complete data passes", script, [f, cl], 0,
         has=["RESULT pass", "12 data points", "metrics complete: 4 of 4", "framework: Test checklist; version: 1.0"])

    rows = complete_rows()
    rows.remove(find(rows, "water_withdrawal", "2025", "South Office"))
    f = write_csv(work / "missing-row.csv", rows)
    case("missing row fails", script, [f, cl], 1,
         has=["FAIL water_withdrawal 2025 South Office: missing: no row"], lacks=["FAIL energy_total"])

    rows = complete_rows()
    rows.append(dict(find(rows, "energy_total", "2024", "North Plant")))
    f = write_csv(work / "duplicate.csv", rows)
    case("duplicate row fails", script, [f, cl], 1, has=["energy_total 2024 North Plant: reported 2 times"])

    rows = complete_rows()
    find(rows, "energy_total", "2025", "South Office")["value"] = ""
    f = write_csv(work / "blank-value.csv", rows)
    case("blank value fails", script, [f, cl], 1, has=["blank value"])

    rows = complete_rows()
    find(rows, "water_withdrawal", "2024", "North Plant")["source"] = ""
    f = write_csv(work / "blank-source.csv", rows)
    case("blank source fails", script, [f, cl], 1, has=["water_withdrawal 2024 North Plant: blank source"])

    rows = complete_rows()
    find(rows, "employees_total", "2025")["owner"] = ""
    f = write_csv(work / "blank-owner.csv", rows)
    case("blank owner on a group metric fails", script, [f, cl], 1, has=["employees_total 2025 (group): blank owner"])

    rows = complete_rows()
    find(rows, "energy_total", "2024", "North Plant")["unit"] = ""
    f = write_csv(work / "blank-unit.csv", rows)
    case("blank unit fails", script, [f, cl], 1, has=["blank unit"])

    rows = complete_rows()
    find(rows, "energy_total", "2024", "South Office")["unit"] = "kWh"
    f = write_csv(work / "wrong-unit.csv", rows)
    case("wrong unit fails and its change is not verified", script, [f, cl], 1,
         has=["unit kWh, the checklist expects MWh", "NOT VERIFIED energy_total 2024 to 2025 South Office"])

    rows = complete_rows()
    for r in rows:
        if r["metric"] == "water_withdrawal":
            r["unit"] = "Cubic Metres"
    f = write_csv(work / "alt-unit.csv", rows)
    case("accepted alternative unit, other case, passes", script, [f, cl], 0)

    rows = complete_rows()
    find(rows, "energy_total", "2025", "North Plant")["value"] = "1500"
    f = write_csv(work / "jump.csv", rows)
    case("unexplained jump fails", script, [f, cl], 1, has=["1000 to 1500 (+50.0%)", "with no explanation"])
    case("--threshold 60 lets the jump pass", script, [f, cl, "--threshold", "60"], 0, has=["60% (--threshold)"])

    rows = complete_rows()
    r = find(rows, "energy_total", "2025", "North Plant")
    r["value"], r["explanation"] = "1500", "New production line from May 2025"
    f = write_csv(work / "explained.csv", rows)
    case("explained jump is info and passes", script, [f, cl], 0, has=["INFO energy_total", "explained: New production"])

    rows = complete_rows()
    find(rows, "employees_total", "2025")["value"] = "115"
    f = write_csv(work / "metric-threshold.csv", rows)
    case("per-metric threshold (10%) catches a 15% change", script, [f, cl], 1, has=["above the 10% threshold"])

    rows = complete_rows()
    find(rows, "energy_total", "2024", "South Office")["value"] = "0"
    f = write_csv(work / "from-zero.csv", rows)
    case("change from zero counts as above threshold", script, [f, cl], 1, has=["(from 0)"])

    rows = complete_rows()
    find(rows, "water_withdrawal", "2024", "South Office")["value"] = "about 10k"
    f = write_csv(work / "unreadable.csv", rows)
    case("unreadable number is not verified", script, [f, cl], 2,
         has=["NOT VERIFIED water_withdrawal 2024 South Office", "not a number"], lacks=["RESULT pass"])

    rows = complete_rows()
    find(rows, "energy_total", "2024", "North Plant")["value"] = "1,000"
    f = write_csv(work / "thousands.csv", rows)
    case("thousands separator is read", script, [f, cl], 0)

    rows = complete_rows() + [dict(metric="scope3_travel", period="2025", site="North Plant", value="12",
                                   unit="tCO2e", source="Travel agent", owner="x@example.com", explanation=""),
                              dict(metric="energy_total", period="2025", site="East Depot", value="40", unit="MWh",
                                   source="Bills", owner="x@example.com", explanation="")]
    f = write_csv(work / "extra.csv", rows)
    case("rows off the checklist are info and warn, not checked", script, [f, cl], 0,
         has=["scope3_travel is not on the checklist", "site 'East Depot' appears in the data"])

    rows = complete_rows()
    find(rows, "employees_total", "2025")["site"] = "North Plant"
    f = write_csv(work / "group-on-site.csv", rows)
    case("group metric reported for a site is not counted", script, [f, cl], 1,
         has=["one value for the whole company", "employees_total 2025 (group): missing: no row"])

    jrows = complete_rows()
    for r in jrows:
        r["year"] = r.pop("period")
    f = write_json(work / "data.json", {"rows": jrows})
    case("JSON rows with a year column pass", script, [f, cl], 0)

    alias_cl = json.loads(json.dumps(CHECKLIST))
    alias_cl["metrics"][0]["aliases"] = ["Total energy consumption"]
    acl = write_json(work / "alias-checklist.json", alias_cl)
    rows = complete_rows()
    for r in rows:
        if r["metric"] == "energy_total":
            r["metric"] = "total energy consumption"
    f = write_csv(work / "alias.csv", rows)
    case("metric found by alias", script, [f, acl], 0)

    wrapped = {k: {"value": v, "source": "test", "checked": "2026-12-10", "verified": False} for k, v in CHECKLIST.items()}
    wcl = write_json(work / "wrapped-checklist.json", wrapped)
    f = work / "complete.csv"
    case("checklist with value-wrapped entries", script, [f, wcl], 0)

    head = ["KPI code", "Year", "Facility", "Reported", "UoM", "Evidence", "Data owner", "Notes"]
    rows = [dict(zip(head, [r[h] for h in HEAD])) for r in complete_rows()]
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("no metric column is blocked", script, [f, cl], 2, has=["columns seen: KPI code", "--map metric="])
    case("--map names the columns", script,
         [f, cl, "--map", "metric=KPI code", "--map", "value=Reported", "--map", "site=Facility"], 0)
    case("bad --map is blocked", script, [f, cl, "--map", "kpi=KPI code"], 2, has=["not CANON=HEADER"])

    f = work / "complete.csv"
    out = work / "findings.json"
    case("--out writes a new findings file", script, [f, cl, "--out", out], 0, has=["findings written to"])
    case("--out refuses to overwrite", script, [f, cl, "--out", out], 2, has=["exists"])

    case("missing data file is blocked", script, [work / "nope.csv", cl], 2, has=["does not exist"])
    case("missing checklist is blocked", script, [f, work / "nope.json"], 2, has=["does not exist"])
    bad = work / "bad-checklist.json"
    bad.write_text("{not json")
    case("unreadable checklist is blocked", script, [f, bad], 2, has=["cannot read the checklist"])
    empty_cl = write_json(work / "empty-checklist.json", {"periods": ["2025"], "sites": SITES, "metrics": []})
    case("checklist with no metrics is blocked", script, [f, empty_cl], 2, has=["lists no required metrics"])
    nop = write_json(work / "no-periods.json", {"sites": SITES, "metrics": [{"id": "energy_total"}]})
    case("checklist with no periods is blocked", script, [f, nop], 2, has=["no periods for energy_total"])
    f = write_csv(work / "header-only.csv", [])
    case("data with no rows is blocked", script, [f, cl], 2, has=["no data rows"])

    before = (work / "complete.csv").read_bytes()
    case("input is left unchanged", script, [work / "complete.csv", cl], 0)
    if (work / "complete.csv").read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
