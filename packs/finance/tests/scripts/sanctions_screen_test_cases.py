#!/usr/bin/env python3
"""Run sanctions-screen-test's script on small made-up lists, test sets and exports, and compare each exit code.

  python3 packs/finance/tests/scripts/sanctions_screen_test_cases.py packs/finance <parent folder>

A NEW folder <parent>/finance-sanctions-screen-test/ is made (the run refuses if it exists) and filled with CSV
files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can require text in
the output or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The last
line printed is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All names are made up. No
network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
AS_OF = ["--as-of", "2026-12-10"]
LIST = [("X-1", "Dmitar Oskelov", "individual"), ("X-2", "Quillfern Shipping Ltd", "entity"),
        ("X-3", "Halvard Brennick", "individual")]
TESTS = [("T1", "Dmitar Oskelov", "exact", "hit", "X-1"), ("T2", "Dmytar Oskeloff", "transliterated", "hit", "X-1"),
         ("T3", "Quilfern Shiping", "fuzzy", "hit", "X-2"), ("T4", "Marisol Tenbury", "control", "miss", "")]
GOOD = {"T1": ("Hit", "X-1"), "T2": ("Hit", "X-1"), "T3": ("Hit", "X-2"), "T4": ("Clear", "")}


def write(path, head, rows, comment=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        if comment:
            fh.write(comment + "\n")
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return path


def make(work, name, date="2026-12-08", entries=LIST, list_head=("entry_id", "name", "entry_type"),
         tests=TESTS, results=None, drop=(), date_col=False):
    d = work / name
    if date_col:
        lrows = [e + (date,) for e in entries]
        lf = write(d / "list.csv", list(list_head) + ["list_date"], lrows)
    else:
        lf = write(d / "list.csv", list_head, entries, f"# list date: {date}" if date else None)
    tf = write(d / "tests.csv", ["test_id", "name", "variant", "expected", "expected_entry"], tests)
    res = dict(GOOD if results is None else results)
    rrows = [(k, v[0], v[1]) for k, v in res.items() if k not in drop]
    rf = write(d / "export.csv", ["test_id", "result", "matched_id"], rrows)
    return ["--list", lf, "--tests", tf, "--results", rf]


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
    script = (args.pack / "skills" / "sanctions-screen-test" / "scripts" / "sanctions_screen_test.py").resolve()
    work = args.parent / "finance-sanctions-screen-test"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "Not legal or compliance"])
    case("all as expected passes", script, make(work, "clean") + AS_OF, 0,
         has=["RESULT pass", "exact 1 of 1", "fuzzy 1 of 1", "2 days old"], lacks=["FAIL"])
    case("date from a list_date column", script, make(work, "datecol", date_col=True, date="2026-12-09") + AS_OF, 0,
         has=["from column list_date"])
    case("--list-date with no date in file", script, make(work, "flagdate", date=None) +
         ["--list-date", "2026-12-09"] + AS_OF, 0, has=["from --list-date"])
    case("stale list fails", script, make(work, "stale", date="2026-11-01") + AS_OF, 1,
         has=["list is stale", "39 days old"])
    case("--max-age widens the limit", script, make(work, "stale2", date="2026-11-01") + AS_OF +
         ["--max-age", "60"], 0)
    case("future-dated list fails", script, make(work, "future", date="2026-12-20") + AS_OF, 1,
         has=["after 2026-12-10"])
    case("no list date is not verified", script, make(work, "nodate", date=None) + AS_OF, 2,
         has=["NOT VERIFIED list date"])
    case("empty list fails", script, make(work, "empty", entries=[]) + AS_OF, 1,
         has=["list is empty"])
    case("missing list column fails", script, make(work, "cols", list_head=("uid", "name", "entry_type")) + AS_OF, 1,
         has=["missing expected column(s): entry_id"])
    case("--columns asks for more", script, make(work, "cols2") + AS_OF + ["--columns", "entry_id,name,program"], 1,
         has=["program"])
    case("missed fuzzy hit fails", script, make(work, "missed", results=dict(GOOD, T3=("Clear", ""))) + AS_OF, 1,
         has=["T3", "missed hit", "fuzzy 0 of 1"])
    case("missed transliterated hit fails", script,
         make(work, "missedtr", results=dict(GOOD, T2=("No match", ""))) + AS_OF, 1, has=["T2", "missed hit"])
    case("false positive fails", script, make(work, "fp", results=dict(GOOD, T4=("Alert", "X-3"))) + AS_OF, 1,
         has=["T4", "false positive", "X-3"])
    case("wrong entry fails", script, make(work, "wrong", results=dict(GOOD, T2=("Hit", "X-3"))) + AS_OF, 1,
         has=["wrong entry, expected X-1, screening matched X-3"])
    case("test without result is not verified", script, make(work, "norow", drop=("T3",)) + AS_OF, 2,
         has=["T3: no result row"])
    case("unreadable hit value is not verified", script,
         make(work, "odd", results=dict(GOOD, T1=("Escalated", "X-1"))) + AS_OF, 2, has=["'escalated'"])
    case("--hit-word reads it", script, make(work, "odd2", results=dict(GOOD, T1=("Escalated", "X-1"))) + AS_OF +
         ["--hit-word", "escalated"], 0)
    case("no fuzzy variants is not verified", script, make(work, "nofuzzy", tests=TESTS[:2] + TESTS[3:]) + AS_OF, 2,
         has=["no fuzzy variants"])
    case("expected entry not on list is not verified", script,
         make(work, "offlist", tests=TESTS[:3] + [("T5", "Arlo Venn", "exact", "hit", "X-9")] + TESTS[3:],
              results=dict(GOOD, T5=("Hit", "X-9"))) + AS_OF, 2, has=["X-9 is not on the list"])
    case("fail outranks not verified", script, make(work, "both", date="2026-10-01", drop=("T3",)) + AS_OF, 1,
         has=["list is stale", "and 1 not verified"])
    case("no expected-miss names warns", script, make(work, "nocontrol", tests=TESTS[:3]) + AS_OF, 0,
         has=["WARN test set has no expected-miss"])
    case("results matched by name when no test_id", script, ["--list", make(work, "byname")[1], "--tests",
                                                             make(work, "byname2")[3], "--results",
                                                             write(work / "byname" / "names.csv",
                                                                   ["name", "alert"],
                                                                   [(t[1], "yes" if t[3] == "hit" else "no")
                                                                    for t in TESTS])] + AS_OF, 0)
    case("missing results file is blocked", script, make(work, "nofile")[:4] + ["--results", work / "nope.csv"] +
         AS_OF, 2, has=["blocked:", "does not exist"])
    case("no --tests flag is blocked", script, make(work, "noflag")[:2] + AS_OF, 2, has=["blocked: --tests"])
    bad = write(work / "badtests" / "tests.csv", ["who", "kind"], [("A", "exact")])
    argv = make(work, "badtests2")
    argv[3] = bad
    case("test set without columns is blocked", script, argv + AS_OF, 2, has=["columns seen: who, kind"])
    badr = write(work / "badres" / "r.csv", ["ref_no", "score"], [("T1", "90")])
    argv = make(work, "badres2")
    argv[5] = badr
    case("results without a hit column is blocked", script, argv + AS_OF, 2, has=["need a test_id or name"])
    case("bad --as-of is blocked", script, make(work, "badasof") + ["--as-of", "10/12/2026"], 2,
         has=["not YYYY-MM-DD"])
    custom = work / "defaults.json"
    d = json.loads((script.parent.parent / "references" / "screening-defaults.json").read_text())
    d["max_age_days"]["value"] = 1
    custom.write_text(json.dumps(d))
    case("--defaults file sets the age limit", script, make(work, "custom") + AS_OF + ["--defaults", custom], 1,
         has=["limit 1"])
    before = (work / "clean" / "list.csv").read_bytes()
    case("input untouched after a run", script, make(work, "clean-again") + AS_OF, 0)
    if (work / "clean" / "list.csv").read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD list file changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
