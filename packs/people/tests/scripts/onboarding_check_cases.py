#!/usr/bin/env python3
"""Run onboarding-check's script on small made-up checklists and compare each exit code with the expected one.

  onboarding_check_cases.py <path to packs/people> <parent folder>

A NEW folder <parent>/people-onboarding-check/ is made (the run refuses if it exists) and filled with CSV and JSON
checklists and a role template built here. Each case prints one line: ok or BAD, the label, the exit code and the
expected one. A case can also require text in the output, or forbid it, and the last line must be a RESULT or
blocked line that fits the exit code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case
is wrong. All names, roles and dates are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["item", "category", "owner", "due_date", "status", "done_date"]
START = "2026-12-14"
TEMPLATE = {
    "version": "test-1",
    "roles": {
        "analyst": {"value": [
            {"item": "Email account", "category": "accounts", "by_day": 1},
            {"item": "Laptop", "category": "equipment", "by_day": 1},
            {"item": "Signed contract", "category": "documents", "by_day": 1},
            {"item": "Privacy training", "category": "trainings", "by_day": 5},
        ], "source": "made-up test", "checked": "2026-12-10", "verified": False}
    }
}


def good_rows():
    return [
        dict(item="Email account", category="accounts", owner="IT Desk", due_date="2026-12-11", status="done",
             done_date="2026-12-10"),
        dict(item="Laptop", category="equipment", owner="IT Desk", due_date="2026-12-12", status="pending", done_date=""),
        dict(item="Signed contract", category="documents", owner="HR Ops", due_date="2026-12-09", status="signed",
             done_date="2026-12-08"),
        dict(item="Privacy training", category="trainings", owner="HR Ops", due_date="2026-12-18", status="pending",
             done_date=""),
    ]


def write_csv(path, rows, head=HEAD):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def edit(label, **over):
    rows = good_rows()
    for r in rows:
        if r["item"] == label:
            r.update(over)
    return rows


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
    script = (args.pack / "skills" / "onboarding-check" / "scripts" / "onboarding_check.py").resolve()
    work = args.parent / "people-onboarding-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    tpl = work / "template.json"
    tpl.write_text(json.dumps(TEMPLATE))
    base = ["--template", tpl, "--role", "analyst", "--start", START]
    before = ["--as-of", "2026-12-10"]
    after = ["--as-of", "2026-12-15"]

    case("help", script, ["--help"], 0, has=["Exit codes"])

    f = write_csv(work / "clean.csv", good_rows())
    case("complete checklist passes before day one", script, [f] + base + before, 0,
         has=["RESULT pass", "4 of 4", "version test-1"], lacks=["FAIL"])
    before_input = f.read_bytes()

    rows = good_rows()
    rows = [r for r in rows if r["item"] != "Privacy training"]
    f = write_csv(work / "missing.csv", rows)
    case("item missing for the role fails", script, [f] + base + before, 1,
         has=["Privacy training [trainings]: missing for role analyst"])

    f = write_csv(work / "no-owner.csv", edit("Laptop", owner=""))
    case("no owner fails", script, [f] + base + before, 1, has=["Laptop [equipment]: no owner"])

    f = write_csv(work / "no-due.csv", edit("Laptop", due_date=""))
    case("no due date fails", script, [f] + base + before, 1, has=["Laptop [equipment]: no due date"])

    f = write_csv(work / "late-due.csv", edit("Signed contract", due_date="2026-12-16", status="pending", done_date=""))
    case("day-one item due after the start date fails", script, [f] + base + before, 1,
         has=["due 2026-12-16 is after its deadline 2026-12-14 (day one)"])

    f = write_csv(work / "training-late.csv", edit("Privacy training", due_date="2026-12-19"))
    case("day-5 item due after day 5 fails", script, [f] + base + before, 1, has=["after its deadline 2026-12-18 (day 5)"])
    f = write_csv(work / "training-ok.csv", edit("Privacy training", due_date="2026-12-18"))
    case("day-5 item due on day 5 passes", script, [f] + base + before, 0)

    f = write_csv(work / "overdue.csv", edit("Laptop", due_date="2026-12-08"))
    case("open item past its due date is overdue", script, [f] + base + before, 1,
         has=["Laptop [equipment]: overdue: not done, due 2026-12-08"])
    f = write_csv(work / "done-late.csv", edit("Laptop", due_date="2026-12-08", status="done", done_date="2026-12-09"))
    case("done item is not overdue", script, [f] + base + before, 0, lacks=["overdue"])

    f = write_csv(work / "day-one-open.csv", edit("Laptop", due_date="2026-12-14"))
    case("day-one item open after the start date fails", script, [f] + base + after, 1,
         has=["Laptop [equipment]: not done by day one (2026-12-14)"])
    rows = good_rows()
    rows[1].update(status="done", done_date="2026-12-12")
    f = write_csv(work / "after-start-ok.csv", rows)
    case("after day one with day-one items done passes", script, [f] + base + after, 0)
    case("day-five item still open on day two is fine", script, [f] + base + after, 0,
         has=["Privacy training [trainings]: open"])

    f = write_csv(work / "done-after-deadline.csv", edit("Laptop", status="done", done_date="2026-12-15"))
    case("done after its deadline warns only", script, [f] + base + after, 0, has=["WARN Laptop [equipment]: done 2026-12-15"])

    f = write_csv(work / "unknown-status.csv", edit("Laptop", status="maybe"))
    case("unknown status is not verified", script, [f] + base + before, 2,
         has=["NOT VERIFIED Laptop", "'maybe'"], lacks=["RESULT pass"])
    f = write_csv(work / "bad-date.csv", edit("Laptop", due_date="next week"))
    case("unreadable due date is not verified", script, [f] + base + before, 2, has=["unreadable due date next week"])

    rows = good_rows() + [dict(item="Parking permit", category="equipment", owner="Facilities", due_date="2026-12-16",
                               status="pending", done_date="")]
    f = write_csv(work / "extra.csv", rows)
    case("extra item is information, not a fail", script, [f] + base + before, 0,
         has=["INFO Parking permit: on the checklist but not in the analyst template"])

    rows = good_rows() + [good_rows()[0]]
    f = write_csv(work / "dup.csv", rows)
    case("duplicate row warns", script, [f] + base + before, 0, has=["listed more than once"])

    rows = edit("Laptop", category="accounts")
    f = write_csv(work / "cat.csv", rows)
    case("category differs from the template warns", script, [f] + base + before, 0, has=["under 'accounts'"])

    rows = edit("Email account", item="EMAIL  account!")
    f = write_csv(work / "case.csv", rows)
    case("item names match without case or punctuation", script, [f] + base + before, 0, lacks=["missing for role"])

    j = work / "hire.json"
    j.write_text(json.dumps({"hire": {"name": "Test Hire", "role": "analyst", "start_date": START},
                             "items": good_rows()}))
    case("json with hire block passes", script, [j, "--template", tpl] + before, 0, has=["role analyst"])
    j2 = work / "hire-list.json"
    j2.write_text(json.dumps(good_rows()[:3]))
    case("json list missing an item fails", script, [j2] + base + before, 1, has=["Privacy training [trainings]: missing"])

    f = write_csv(work / "clean2.csv", good_rows())
    case("role not in the template is blocked", script, [f, "--template", tpl, "--role", "pilot", "--start", START]
         + before, 2, has=["blocked: role 'pilot'", "roles there: analyst"])
    case("no role is blocked", script, [f, "--template", tpl, "--start", START] + before, 2, has=["blocked: no role"])
    case("no start date is blocked", script, [f, "--template", tpl, "--role", "analyst"] + before, 2,
         has=["blocked: no start date"])
    case("bad start date is blocked", script, [f, "--template", tpl, "--role", "analyst", "--start", "14/12/2026"]
         + before, 2, has=["is not a date"])
    case("missing checklist is blocked", script, [work / "nope.csv"] + base + before, 2, has=["does not exist"])
    case("missing template is blocked", script, [f, "--template", work / "nope.json", "--role", "analyst",
                                                 "--start", START] + before, 2, has=["template", "does not exist"])
    empty = write_csv(work / "empty.csv", [])
    case("checklist with no rows is blocked", script, [empty] + base + before, 2, has=["blocked: no checklist items"])

    head = ["Task", "Group", "Assigned", "Deadline", "State", "Finished"]
    f2 = write_csv(work / "odd.csv", [dict(zip(["Thing"] + head[1:], [r[h] for h in HEAD])) for r in good_rows()],
                   ["Thing"] + head[1:])
    case("no item column is blocked", script, [f2] + base + before, 2, has=["columns seen: Thing", "--map item="])
    case("--map names the item column", script, [f2, "--map", "item=Thing", "--map", "owner=Assigned"] + base + before,
         0, has=["RESULT pass"])
    case("bad --map is blocked", script, [f2, "--map", "thing=Thing"] + base + before, 2, has=["not a canonical name"])

    f = write_csv(work / "default.csv", [dict(r, item="Email account") for r in good_rows()[:1]])
    case("default example template warns and needs a known role", script,
         [f, "--role", "engineer", "--start", START] + before, 1, has=["made-up example", "missing for role engineer"])

    for name, roles in [("empty-role", {"analyst": []}), ("no-item-name", {"analyst": [{"name": "Laptop"}]}),
                        ("bad-by-day", {"analyst": [{"item": "Laptop", "by_day": "one"}]}),
                        ("roles-list", ["analyst"])]:
        bad_tpl = work / f"tpl-{name}.json"
        bad_tpl.write_text(json.dumps({"version": "bad", "roles": roles}))
        case(f"malformed template ({name}) is blocked, not a crash or pass", script,
             [work / "clean.csv", "--template", bad_tpl, "--role", "analyst", "--start", START] + before, 2,
             has=["blocked:"], lacks=["Traceback", "RESULT pass"])

    if (work / "clean.csv").read_bytes() != before_input:
        RESULTS["wrong"] += 1
        print("BAD input file changed by the script")
    else:
        RESULTS["run"] += 1
        print("ok  input file unchanged")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
