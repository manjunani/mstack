#!/usr/bin/env python3
"""Run okr-check's script on small made-up OKR files and compare each exit code with the expected one.

  okr_check_cases.py <path to packs/company> <parent folder>

A NEW folder <parent>/company-okr-check/ is made (the run refuses if it exists) and filled with OKR and metrics
files built here. Each check prints one line: ok or BAD, the label, the exit code and the expected one. A check
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The script exits 1 when any check is wrong. All names and numbers are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["objective", "key_result", "owner", "due_date", "start", "target", "current", "unit", "progress", "metric"]


def kr(name, start="0", target="100", current="50", unit="signups", progress="50%", owner="Owner A",
       due="2026-12-31", metric=None, objective="Objective One"):
    return dict(objective=objective, key_result=name, owner=owner, due_date=due, start=start, target=target,
                current=current, unit=unit, progress=progress, metric=name.lower() if metric is None else metric)


def write_csv(path, rows, head=HEAD):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def metrics_for(path, rows, date="2026-12-07"):
    return write_csv(path, [{"metric": r["metric"], "value": r["current"], "date": date} for r in rows if r["metric"]],
                     ["metric", "value", "date"])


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
    script = (args.pack / "skills" / "okr-check" / "scripts" / "okr_check.py").resolve()
    work = args.parent / "company-okr-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    asof = ["--as-of", "2026-12-10"]

    case("help", script, ["--help"], 0, has=["Exit codes"])

    good = [kr("Signups"), kr("Churn", start="5", target="2", current="3.5", unit="%", progress="50%"),
            kr("Revenue", start="10,000", target="$20,000", current="15000", unit="USD", progress="50")]
    f = write_csv(work / "good.csv", good)
    m = metrics_for(work / "good-metrics.csv", good)
    case("clean set passes", script, [f, "--metrics", m] + asof, 0, has=["RESULT pass", "3 of 3"])
    case("no metrics file is not verified", script, [f] + asof, 2, has=["not tied to a source"])
    case("decreasing target recomputes", script, [f, "--metrics", m] + asof, 0, has=["Churn: 2 %"],
         lacks=["FAIL"])

    f = write_csv(work / "wrong-pct.csv", [kr("Signups", start="80", target="120", current="100", progress="75%")])
    case("wrong progress fails", script, [f] + asof, 1, has=["progress says 75%", "= 50%"])
    case("wide tolerance accepts it", script, [f, "--tolerance", "30"] + asof, 2, lacks=["FAIL"])
    f = write_csv(work / "close-pct.csv", [kr("Signups", start="0", target="3", current="1", progress="33%")])
    case("rounding within tolerance", script, [f] + asof, 2, lacks=["FAIL"])
    f = write_csv(work / "fraction.csv", [kr("Signups", start="0", target="100", current="50", progress="0.5")])
    case("progress as a fraction is read", script, [f] + asof, 2, lacks=["FAIL"])

    f = write_csv(work / "no-number.csv", [kr("Onboarding", target="launch it", start="", current="")])
    case("target with no number fails", script, [f] + asof, 1, has=["not measurable"])
    f = write_csv(work / "no-unit.csv", [kr("Signups", unit="")])
    case("target with no unit fails", script, [f] + asof, 1, has=["no unit"])
    f = write_csv(work / "unit-in-target.csv", [kr("Signups", unit="", target="100 signups")])
    case("unit written after the number", script, [f] + asof, 2, lacks=["no unit"])
    f = write_csv(work / "no-owner.csv", [kr("Signups", owner="")])
    case("no owner fails", script, [f] + asof, 1, has=["no owner"])
    f = write_csv(work / "no-due.csv", [kr("Signups", due="")])
    case("no due date fails", script, [f] + asof, 1, has=["no due date"])
    f = write_csv(work / "bad-due.csv", [kr("Signups", due="end of Q4")])
    case("unreadable due date fails", script, [f] + asof, 1, has=["is not a date"])
    f = write_csv(work / "flat.csv", [kr("Signups", start="100", target="100", current="100", progress="100%")])
    case("target equal to start fails", script, [f] + asof, 1, has=["no change to measure"])

    f = write_csv(work / "no-start.csv", [kr("Signups", start="")])
    case("missing start is not verified", script, [f] + asof, 2, has=["no start value"], lacks=["FAIL"])
    f = write_csv(work / "bad-current.csv", [kr("Signups", current="about half")])
    case("unreadable current is not verified", script, [f] + asof, 2, has=["current value 'about half'"])

    rows = [kr("Signups", current="50"), kr("Leads", current="30", progress="30%")]
    f = write_csv(work / "tie.csv", rows)
    m = write_csv(work / "tie-metrics.csv", [{"metric": "signups", "value": "45", "date": "2026-12-07"},
                                              {"metric": "signups", "value": "50", "date": "2026-12-14"},
                                              {"metric": "leads", "value": "30", "date": "2026-12-07"}],
                  ["metric", "value", "date"])
    case("current differs from source fails", script, [f, "--metrics", m] + asof, 1,
         has=["current says 50 but tie-metrics.csv has signups = 45 on 2026-12-07"], lacks=["FAIL Leads"])
    case("later as-of picks the newer value", script, [f, "--metrics", m, "--as-of", "2026-12-20"], 0)
    m = write_csv(work / "tie-metrics-dmy.csv", [{"metric": "signups", "value": "50", "date": "30/11/2026"},
                                                  {"metric": "signups", "value": "45", "date": "07/12/2026"},
                                                  {"metric": "leads", "value": "30", "date": "07/12/2026"}],
                  ["metric", "value", "date"])
    fd = write_csv(work / "tie-dmy.csv", [kr("Signups", current="50", due="31/12/2026"),
                                          kr("Leads", current="30", progress="30%", due="31/12/2026")])
    case("latest value by date, not by text", script, [fd, "--metrics", m, "--date-format", "%d/%m/%Y"] + asof,
         1, has=["signups = 45 on 07/12/2026"], lacks=["is not a date", "FAIL Leads"])
    mj = work / "tie.json"
    mj.write_text(json.dumps({"signups": 50, "leads": "30"}))
    case("json metrics file", script, [f, "--metrics", mj] + asof, 0)

    f = write_csv(work / "missing-metric.csv", [kr("Signups", metric="weekly_signups")])
    m = metrics_for(work / "missing-metric-m.csv", [kr("Signups")])
    case("metric not in source is not verified", script, [f, "--metrics", m] + asof, 2,
         has=["'weekly_signups' is not in"])
    f = write_csv(work / "no-metric-col.csv", [kr("Signups", metric="")])
    case("no metric named is not verified", script, [f, "--metrics", m] + asof, 2, has=["names no source metric"])

    rows = [kr("Signups", due="2026-11-30")]
    f = write_csv(work / "late.csv", rows)
    m = metrics_for(work / "late-m.csv", rows)
    case("past due is info, not fail", script, [f, "--metrics", m] + asof, 0, has=["past due on 2026-12-10 at 50%"])

    doc = {"objectives": [{"objective": "Grow", "owner": "Owner B", "due": "2026-12-31", "key_results": [
        {"kr": "Signups", "start": 0, "target": 100, "current": 50, "unit": "signups", "progress": 50,
         "metric": "signups"}]}]}
    j = work / "okrs.json"
    j.write_text(json.dumps(doc))
    m = metrics_for(work / "json-m.csv", [kr("Signups")])
    case("json OKRs inherit owner and due", script, [j, "--metrics", m] + asof, 0, has=["taken from its objective"])

    case("missing file is blocked", script, [work / "nope.csv"] + asof, 2, has=["does not exist"])
    case("missing metrics file is blocked", script, [work / "good.csv", "--metrics", work / "nope.csv"] + asof, 2,
         has=["blocked: no metrics file"])
    f = write_csv(work / "empty.csv", [])
    case("no key results is blocked", script, [f] + asof, 2, has=["blocked:"])
    head = ["Goal", "KR text", "Owner", "Due", "Start", "Target", "Current", "Unit", "Progress", "Metric"]
    f = write_csv(work / "odd.csv", [dict(zip(head, [kr("Signups")[h] for h in HEAD]))], head)
    case("no key result column is blocked", script, [f] + asof, 2, has=["columns seen: Goal", "--map key_result="])
    case("--map names the column", script, [f, "--map", "key_result=KR text"] + asof, 2, lacks=["blocked"])
    case("bad --map is blocked", script, [f, "--map", "kr=KR text"] + asof, 2, has=["not a canonical name"])
    bad = work / "bad-metrics.csv"
    bad.write_text("name_of_thing,amount_x\nsignups,50\n")
    case("unmappable metrics columns are blocked", script, [work / "good.csv", "--metrics", bad] + asof, 2,
         has=["metrics columns seen"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
