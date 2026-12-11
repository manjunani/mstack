#!/usr/bin/env python3
"""Run haccp-log-check's script on small made-up HACCP plans and logs and compare each exit code with the expected one.

  haccp_log_check_cases.py <path to packs/food> <parent folder>

A NEW folder <parent>/food-haccp-log-check/ is made (the run refuses if it exists) and filled with plan JSON
and log CSV files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can
also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All CCPs, limits, initials and times are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["ccp", "timestamp", "value", "unit", "monitored_by", "corrective_action", "verified_by"]
PLAN = {"ccps": {
    "CCP-1": {"name": "Cook", "unit": "C", "min": "75", "frequency_minutes": 60},
    "CCP-2": {"name": "Chill", "unit": "C", "max": "5", "frequency_minutes": 120},
}}


def row(ccp, ts, value, unit="C", by="AB", action="", verified=""):
    return dict(ccp=ccp, timestamp=ts, value=value, unit=unit, monitored_by=by, corrective_action=action,
                verified_by=verified)


def good_day(day="2026-12-03"):
    rows = [row("CCP-1", f"{day} {h:02d}:00", "78.0") for h in range(8, 13)]
    rows += [row("CCP-2", f"{day} {h:02d}:00", "4.0") for h in (8, 10, 12)]
    return rows


def write(folder, name, plan, rows, head=HEAD):
    d = folder / name
    d.mkdir(parents=True)
    (d / "plan.json").write_text(json.dumps(plan) if not isinstance(plan, str) else plan)
    with open(d / "log.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return [d / "plan.json", d / "log.csv"]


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
    script = (args.pack / "skills" / "haccp-log-check" / "scripts" / "haccp_log_check.py").resolve()
    work = args.parent / "food-haccp-log-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "Not regulatory advice"])

    f = write(work, "clean", PLAN, good_day())
    case("clean log passes", script, f, 0, has=["RESULT pass", "checked 8 readings for 2 of 2"],
         lacks=["FAIL", "NOT VERIFIED"])
    before = f[1].read_bytes()
    case("log is not changed", script, f, 0)
    RESULTS["run"] += 1
    if f[1].read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD log file changed by the run")
    else:
        print("ok  log file bytes unchanged after the run")

    rows = good_day()
    rows[2] = row("CCP-1", "2026-12-03 10:00", "72.4", action="Cooked longer, 79.1", verified="RK")
    f = write(work, "handled", PLAN, rows)
    case("handled deviation passes and is listed", script, f, 0,
         has=["DEVIATION handled CCP-1 2026-12-03 10:00", "1 deviation(s) handled"], lacks=["FAIL"])

    rows = good_day()
    rows[2] = row("CCP-1", "2026-12-03 10:00", "72.4", action="Cooked longer, 79.1")
    f = write(work, "no-verify", PLAN, rows)
    case("deviation without verification fails", script, f, 1,
         has=["FAIL CCP-1 2026-12-03 10:00", "no verification signature"], lacks=["no corrective action"])

    rows = good_day()
    rows[6] = row("CCP-2", "2026-12-03 10:00", "6.8", verified="RK")
    f = write(work, "no-action", PLAN, rows)
    case("deviation without corrective action fails", script, f, 1,
         has=["6.8 C outside limit (max 5)", "no corrective action"], lacks=["no verification signature"])

    rows = good_day()
    rows[6] = row("CCP-2", "2026-12-03 10:00", "6.8")
    f = write(work, "neither", PLAN, rows)
    case("deviation with neither fails on both", script, f, 1,
         has=["no corrective action and no verification signature", "unhandled deviations 1"])

    rows = good_day()
    rows[0] = row("CCP-1", "2026-12-03 08:00", "75.0")
    rows[5] = row("CCP-2", "2026-12-03 08:00", "5")
    f = write(work, "on-limit", PLAN, rows)
    case("values exactly on the limit pass", script, f, 0, lacks=["FAIL"])

    rows = [r for r in good_day() if r["timestamp"] != "2026-12-03 10:00" or r["ccp"] != "CCP-1"]
    f = write(work, "gap", PLAN, rows)
    case("missed hourly check fails", script, f, 1,
         has=["120 min between 2026-12-03 09:00 and 2026-12-03 11:00", "missed checks 1"])
    case("--grace covers the gap", script, f + ["--grace", "60"], 0, lacks=["FAIL"])

    plan = json.loads(json.dumps(PLAN))
    plan["ccps"]["CCP-1"]["grace_minutes"] = 60
    f = write(work, "plan-grace", plan, rows)
    case("grace_minutes in the plan covers the gap", script, f, 0, lacks=["FAIL"])

    rows = good_day("2026-12-03") + good_day("2026-12-04")
    f = write(work, "two-days", PLAN, rows)
    case("overnight stop is not a gap", script, f, 0, has=["in 2 group(s)"], lacks=["FAIL"])

    head = ["batch"] + HEAD
    rows = [dict(r, batch="B-1") for r in good_day()] + [dict(r, batch="B-2") for r in good_day()]
    for r in rows[8:]:
        h = int(r["timestamp"][11:13]) + 6
        r["timestamp"] = f"2026-12-03 {h:02d}:00"
    f = write(work, "batches", PLAN, rows, head)
    case("readings grouped by batch", script, f, 0, has=["in 2 group(s)"], lacks=["FAIL"])

    rows = [r for r in good_day() if r["ccp"] == "CCP-1"]
    f = write(work, "no-readings", PLAN, rows)
    case("CCP in the plan with no readings fails", script, f, 1, has=["FAIL CCP-2 Chill: no readings"])

    plan = {"ccps": dict(PLAN["ccps"], **{"CCP-3": {"name": "Metal detector", "accept": ["pass"],
                                                    "frequency_minutes": 60}})}
    rows = good_day() + [row("CCP-3", f"2026-12-03 {h:02d}:30", "pass", unit="") for h in range(8, 12)]
    f = write(work, "accept-ok", plan, rows)
    case("accept list passes", script, f, 0, lacks=["FAIL"])
    rows[-1] = row("CCP-3", "2026-12-03 11:30", "FAIL", unit="")
    f = write(work, "accept-bad", plan, rows)
    case("result not in accept list fails", script, f, 1, has=["'FAIL' outside limit (accept pass)"])
    rows[-1] = row("CCP-3", "2026-12-03 11:30", "", unit="")
    f = write(work, "accept-blank", plan, rows)
    case("blank result is not verified, not a deviation", script, f, 2, has=["no result recorded"], lacks=["FAIL"])

    rows = good_day() + [row("CCP-9", "2026-12-03 09:00", "3.0")]
    f = write(work, "unknown-ccp", PLAN, rows)
    case("CCP not in the plan is not verified", script, f, 2,
         has=["NOT VERIFIED CCP-9", "RESULT not verified"])

    rows = good_day()
    rows[1] = row("CCP-1", "2026-12-03 09:00", "hot")
    f = write(work, "unreadable", PLAN, rows)
    case("unreadable value is not verified", script, f, 2, has=["unreadable value"])

    rows = good_day()
    rows[1] = row("CCP-1", "yesterday", "78.0")
    f = write(work, "bad-time", PLAN, rows)
    case("unreadable time is not verified", script, f, 2, has=["unreadable time", "may fall in this gap"],
         lacks=["FAIL"])

    rows = good_day()
    rows[1] = row("CCP-1", "2026-12-03 09:00", "172", unit="F")
    f = write(work, "unit", PLAN, rows)
    case("different unit is not verified, not converted", script, f, 2, has=["differs from the plan's 'C'"])

    plan = {"ccps": {"CCP-1": {"name": "Cook", "unit": "C", "min": "75"},
                     "CCP-2": PLAN["ccps"]["CCP-2"]}}
    f = write(work, "no-frequency", plan, good_day())
    case("CCP with no frequency is not verified", script, f, 2, has=["no frequency_minutes"])

    plan = {"ccps": {"CCP-1": {"name": "Cook", "frequency_minutes": 60}, "CCP-2": PLAN["ccps"]["CCP-2"]}}
    f = write(work, "no-limit", plan, good_day())
    case("CCP with no limit is not verified", script, f, 2, has=["gives no min, max or accept"])

    rows = good_day()
    rows[2] = row("CCP-1", "2026-12-03 10:00", "72.4")
    rows.append(row("CCP-9", "2026-12-03 09:00", "3.0"))
    f = write(work, "fail-and-nv", PLAN, rows)
    case("fail outranks not verified", script, f, 1, has=["NOT VERIFIED CCP-9", "RESULT fail"])

    rows = good_day()
    rows[0]["monitored_by"] = ""
    f = write(work, "no-initials", PLAN, rows)
    case("missing monitor initials warns", script, f, 0, has=["WARN CCP-1 2026-12-03 08:00", "no monitor initials"])

    odd = ["Control point", "When", "Temp", "Initials", "Action taken", "Checked by"]
    rows = [{"Control point": r["ccp"], "When": r["timestamp"], "Temp": r["value"], "Initials": "AB",
             "Action taken": "", "Checked by": ""} for r in good_day()]
    f = write(work, "odd-headers", PLAN, rows, odd)
    case("unknown columns are blocked", script, f, 2, has=["columns seen: Control point", "blocked: no column for"])
    case("--map names the columns", script, f + ["--map", "ccp=Control point", "--map", "timestamp=When"], 0)
    case("bad --map is blocked", script, f + ["--map", "point=Control point"], 2, has=["not a canonical name"])

    head = ["ccp", "date", "time", "value"]
    rows = [{"ccp": r["ccp"], "date": r["timestamp"][:10], "time": r["timestamp"][11:], "value": r["value"]}
            for r in good_day()]
    f = write(work, "date-time", PLAN, rows, head)
    case("separate date and time columns work", script, f, 0, lacks=["FAIL"])

    f = write(work, "empty-log", PLAN, [])
    case("log with no readings is blocked", script, f, 2, has=["blocked: the log has a header but no readings"])
    f = write(work, "latin1-log", PLAN, good_day())
    f[1].write_bytes(f[1].read_bytes().replace(b"AB", b"\xc9B"))
    case("log that is not UTF-8 is blocked", script, f, 2, has=["blocked: cannot read the log"])
    f = write(work, "bad-plan", "{not json", good_day())
    case("unreadable plan is blocked", script, f, 2, has=["blocked: cannot read plan"])
    f = write(work, "empty-plan", {"ccps": {}}, good_day())
    case("plan with no CCPs is blocked", script, f, 2, has=["has no \"ccps\" entries"])
    case("missing log is blocked", script, [work / "clean" / "plan.json", work / "nope.csv"], 2,
         has=["does not exist"])

    report = work / "report.json"
    case("report is written to a new file", script, write(work, "rep", PLAN, good_day()) + ["--report", report], 0,
         has=["report written to"])
    case("existing report is not overwritten", script, [work / "rep" / "plan.json", work / "rep" / "log.csv",
                                                         "--report", report], 2, has=["blocked: report file"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
