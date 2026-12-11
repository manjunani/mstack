#!/usr/bin/env python3
"""Run retention-check's script on small made-up record inventories and compare each exit code with the expected one.

  retention_check_cases.py <path to packs/public> <parent folder>

A NEW folder <parent>/public-retention-check/ is made (the run refuses if it exists) and filled with inventory CSVs
and schedule JSON files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can
also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the
exit code. The script exits 1 when any case is wrong. All record ids, titles and series codes are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["record_id", "title", "record_type", "created", "last_action", "legal_hold", "hold_reason"]
SCHEDULE = {
    "name": "Test Schedule (made up)", "version": "t-1", "fiscal_year_start": "07-01",
    "series": {
        "T-FIN": {"retention": "7y", "trigger": "created", "disposition": "destroy"},
        "T-COR": {"retention": "3y", "trigger": "last_action", "cutoff": "calendar_year", "disposition": "destroy"},
        "T-FY": {"retention": "2y", "trigger": "created", "cutoff": "fiscal_year", "disposition": "destroy"},
        "T-MON": {"retention": "18m", "trigger": "last_action", "disposition": "transfer to archive"},
        "T-MIN": {"retention": "permanent", "disposition": "transfer to archive"},
    },
}


def rec(rid, rtype, created="2025-01-10", last="2025-02-01", hold="no", reason="", title="Test file"):
    return dict(record_id=rid, title=title, record_type=rtype, created=created, last_action=last,
                legal_hold=hold, hold_reason=reason)


def write_csv(path, rows, head=HEAD):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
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
    script = (args.pack / "skills" / "retention-check" / "scripts" / "retention_check.py").resolve()
    work = args.parent / "public-retention-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    sched = work / "schedule.json"
    sched.write_text(json.dumps(SCHEDULE))
    base = ["--schedule", sched, "--as-of", "2026-12-10"]

    case("help", script, ["--help"], 0, has=["Exit codes", "not legal advice"])

    clean = [rec("C-1", "T-FIN", created="2024-03-01"), rec("C-2", "T-COR", last="2025-06-01"),
             rec("C-3", "T-MIN", created="1990-01-01", last="1990-01-01"),
             rec("C-4", "T-FIN", created="2010-01-01", hold="yes", reason="Matter T-7 (test)")]
    f = write_csv(work / "clean.csv", clean)
    case("clean inventory passes", script, [f] + base, 0,
         has=["RESULT pass", "4 of 4", "Test Schedule (made up) version t-1", "on legal hold (Matter T-7"])

    f = write_csv(work / "due.csv", [rec("D-1", "T-FIN", created="2018-05-01"), rec("D-2", "T-FIN", created="2024-01-01")])
    case("past retention and not on hold fails", script, [f] + base, 1,
         has=["FAIL D-1", "ended 2025-05-01", "disposition: destroy", "1 record(s) due"], lacks=["FAIL D-2"])

    f = write_csv(work / "boundary.csv", [rec("B-1", "T-FIN", created="2019-12-10"), rec("B-2", "T-FIN", created="2019-12-11")])
    case("retention ending on the as-of date is due, a day later is not", script, [f] + base, 1,
         has=["FAIL B-1", "ended 2026-12-10"], lacks=["FAIL B-2"])

    f = write_csv(work / "cutoff.csv", [rec("K-1", "T-COR", last="2023-03-01")])
    case("calendar cutoff pushes the end to 1 January", script, [f] + base, 0, has=["RESULT pass"])
    case("calendar cutoff: due after the cutoff year", script, [f, "--schedule", sched, "--as-of", "2027-01-01"], 1,
         has=["cutoff 2024-01-01", "ended 2027-01-01"])

    f = write_csv(work / "fiscal.csv", [rec("F-1", "T-FY", created="2024-06-30"), rec("F-2", "T-FY", created="2024-07-01")])
    case("fiscal year cutoff counts from the next 1 July", script, [f] + base, 1,
         has=["FAIL F-1", "cutoff 2024-07-01", "ended 2026-07-01"], lacks=["FAIL F-2"])

    f = write_csv(work / "months.csv", [rec("M-1", "T-MON", last="2025-05-31"), rec("M-2", "T-MON", last="2025-06-30")])
    case("18-month period from last action", script, [f] + base, 1, has=["FAIL M-1", "ended 2026-11-30"],
         lacks=["FAIL M-2"])

    f = write_csv(work / "leap.csv", [rec("L-1", "T-FIN", created="2016-02-29")])
    case("29 February start clamps to 28 February", script, [f] + base, 1, has=["ended 2023-02-28"])

    f = write_csv(work / "held.csv", [rec("H-1", "T-FIN", created="2010-01-01", hold="Y", reason="Audit T-3")])
    case("past retention but on hold is info, not fail", script, [f] + base, 0,
         has=["INFO H-1", "kept"], lacks=["FAIL"])

    f = write_csv(work / "hold-no-reason.csv", [rec("H-2", "T-FIN", created="2025-01-01", hold="yes", reason="")])
    case("hold without a reason fails", script, [f] + base, 1, has=["on legal hold with no hold reason"])

    f = write_csv(work / "unknown.csv", [rec("U-1", "T-XYZ"), rec("U-2", "")])
    case("unknown and empty record types fail", script, [f] + base, 1,
         has=["type T-XYZ is not in the schedule", "U-2 (row 3): no record type"])

    f = write_csv(work / "lower.csv", [rec("U-3", "t-fin", created="2024-01-01")])
    case("record type matched without case", script, [f] + base, 0)

    f = write_csv(work / "perm.csv", [rec("P-1", "T-MIN", created="1900-01-01", last="")])
    case("permanent series is never due", script, [f] + base, 0, has=["permanent 1"])

    f = write_csv(work / "no-date.csv", [rec("N-1", "T-FIN", created="")])
    case("missing trigger date is not verified", script, [f] + base, 2,
         has=["NOT VERIFIED N-1", "no created date"])
    f = write_csv(work / "bad-date.csv", [rec("N-2", "T-COR", last="31/12/2020")])
    case("unreadable trigger date is not verified", script, [f] + base, 2, has=["unreadable last action date"])
    case("--date-format reads the other format", script, [f] + base + ["--date-format", "%d/%m/%Y"], 1,
         has=["FAIL N-2"])
    f = write_csv(work / "other-date-bad.csv", [rec("N-3", "T-COR", created="soon", last="2025-06-01")])
    case("an unreadable date the trigger does not use is ignored", script, [f] + base, 0)

    f = write_csv(work / "odd-hold.csv", [rec("O-1", "T-FIN", created="2010-01-01", hold="pending")])
    case("unreadable hold value is not verified, not listed as due", script, [f] + base, 2,
         has=["'pending' is not a yes or no", "hold value cannot be read"], lacks=["FAIL O-1"])

    f = write_csv(work / "mixed.csv", [rec("X-1", "T-FIN", created="2010-01-01"), rec("X-2", "T-FIN", created="")])
    case("fail outranks not verified", script, [f] + base, 1, has=["1 not verified"])

    f = write_csv(work / "soon.csv", [rec("S-1", "T-FIN", created="2020-01-31")])
    case("due within --soon is info", script, [f] + base, 0, has=["within 90 days"])
    case("--soon 10 does not list it", script, [f] + base + ["--soon", "10"], 0, lacks=["within 10 days"])

    f = write_csv(work / "dups.csv", [rec("Z-1", "T-FIN", created="2025-01-01", last="2024-01-01"),
                                     rec("Z-1", "T-FIN", created="2025-01-01")])
    case("duplicate id and last action before creation warn", script, [f] + base, 0,
         has=["record id Z-1 appears 2 times", "is before the created date"])

    bad_sched = work / "bad-series.json"
    bad_sched.write_text(json.dumps({"name": "Bad", "version": "1", "series": {"T-FIN": {"retention": "a while"}}}))
    f = write_csv(work / "bad-series.csv", [rec("Q-1", "T-FIN")])
    case("unusable schedule entry is not verified", script, [f, "--schedule", bad_sched, "--as-of", "2026-12-10"], 2,
         has=["unusable schedule entry", "WARN series T-FIN"])

    noname = work / "noname.json"
    noname.write_text(json.dumps({"series": {"T-FIN": {"retention": 7}}}))
    f = write_csv(work / "noname.csv", [rec("Q-2", "T-FIN", created="2024-01-01")])
    case("schedule without name or version warns", script, [f, "--schedule", noname, "--as-of", "2026-12-10"], 0,
         has=["no name or version"])

    out = work / "review.csv"
    f = work / "due.csv"
    case("--out writes the due list to a new file", script, [f] + base + ["--out", out], 1,
         has=["wrote 1 record(s) due for review"])
    rows = list(csv.DictReader(open(out))) if out.exists() else []
    RESULTS["run"] += 1
    if len(rows) == 1 and rows[0]["record_id"] == "D-1" and rows[0]["retention_ended"] == "2025-05-01":
        print("ok  --out file has the due record")
    else:
        RESULTS["wrong"] += 1
        print(f"BAD --out file has the due record: {rows}")
    case("--out refuses to overwrite", script, [f] + base + ["--out", out], 2, has=["blocked:", "exists"])
    before = (work / "due.csv").read_bytes()
    case("input is not changed", script, [f] + base, 1)
    RESULTS["run"] += 1
    if (work / "due.csv").read_bytes() == before:
        print("ok  inventory bytes unchanged")
    else:
        RESULTS["wrong"] += 1
        print("BAD inventory bytes changed")

    head = ["File code", "Series", "Opened", "Closed", "On hold", "Why held"]
    rows = [dict(zip(head, ["G-1", "T-FIN", "2010-01-01", "2010-02-01", "no", ""]))]
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("no id column is blocked", script, [f] + base, 2, has=["columns seen: File code", "--map"])
    case("--map names the columns", script,
         [f] + base + ["--map", "record_id=File code", "--map", "hold=On hold", "--map", "hold_reason=Why held"], 1,
         has=["FAIL G-1", "hold=On hold"])
    case("bad --map is blocked", script, [f] + base + ["--map", "identifier=File code"], 2, has=["not a canonical name"])

    f = write_csv(work / "no-hold-col.csv", [rec("W-1", "T-FIN", created="2024-01-01")],
                  ["record_id", "record_type", "created"])
    case("no hold column warns and treats records as not held", script, [f] + base, 0, has=["no legal hold column"])

    f = write_csv(work / "empty.csv", [])
    case("empty inventory is blocked", script, [f] + base, 2, has=["blocked: no records"])
    case("missing inventory is blocked", script, [work / "nope.csv"] + base, 2, has=["does not exist"])
    case("no schedule is blocked", script, [work / "clean.csv", "--as-of", "2026-12-10"], 2,
         has=["blocked: no retention schedule"])
    broken = work / "broken.json"
    broken.write_text("{not json")
    case("unreadable schedule is blocked", script, [work / "clean.csv", "--schedule", broken], 2,
         has=["cannot read the schedule"])
    empty_s = work / "empty-schedule.json"
    empty_s.write_text(json.dumps({"name": "x", "series": {}}))
    case("schedule with no series is blocked", script, [work / "clean.csv", "--schedule", empty_s], 2,
         has=["no \"series\""])
    case("bad --as-of is blocked", script, [work / "clean.csv", "--schedule", sched, "--as-of", "10/12/2026"], 2,
         has=["not YYYY-MM-DD"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
