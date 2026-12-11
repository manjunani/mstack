#!/usr/bin/env python3
"""Run feedback-themes' script on small made-up feedback files and compare each exit code with the expected one.

  feedback_themes_cases.py <path to packs/support> <parent folder>

A NEW folder <parent>/support-feedback-themes/ is made (the run refuses if it exists) and filled with CSV, JSON
and JSON-lines feedback built here. Each case prints one line: ok or BAD, the label, the exit code and the
expected one. A case can also require text in the output, or forbid it, and the last line must be a RESULT or
blocked line that fits the exit code. The script exits 1 when any case is wrong. All text is made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
THEMES = {"themes": {"Billing": {"keywords": ["invoice*", "charged", "refund*"]},
                     "Login": {"keywords": ["login", "password", "sign in"]},
                     "Speed": {"keywords": ["slow", "loading"], "exclude": ["not slow"]}}}
BASE = [("A-1", "2026-11-02", "I was charged twice"), ("A-2", "2026-11-03", "Refunds take too long"),
        ("A-3", "2026-11-04", "Login fails on mobile"), ("A-4", "2026-11-05", "Password reset never arrives"),
        ("A-5", "2026-11-06", "Dashboard is slow"), ("A-6", "2026-11-07", "Reports keep loading"),
        ("A-7", "2026-11-08", "Invoice has the wrong address"), ("A-8", "2026-11-09", "Please add a dark theme")]


def write_csv(path, rows, head=("id", "date", "feedback")):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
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
        fits = {0: last == "RESULT pass", 1: last.startswith("RESULT fail"),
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
    ap.add_argument("pack", help="path to packs/support")
    ap.add_argument("parent", help="folder in which a NEW run folder is made")
    args = ap.parse_args()
    script = pathlib.Path(args.pack) / "skills" / "feedback-themes" / "scripts" / "feedback_themes.py"
    if not script.exists():
        print(f"blocked: {script} not found")
        return 2
    work = pathlib.Path(args.parent) / "support-feedback-themes"
    if work.exists():
        print(f"blocked: {work} already exists; give a new parent folder")
        return 2
    work.mkdir(parents=True)
    themes = work / "themes.json"
    themes.write_text(json.dumps(THEMES))
    t = ["--themes", themes]

    case("--help works", script, ["--help"], 0, has=["theme map", "RISE"])

    f = write_csv(work / "ok.csv", BASE)
    case("covered feedback passes", script, [f] + t, 0,
         has=["Billing: 3 rows (37.5%)", "Unthemed: 1 of 8 rows (12.5%)", "A-8"], lacks=["FAIL"])
    case("quotes are verbatim with ids", script, [f] + t, 0, has=['"I was charged twice" (A-1, matched \'charged\')'])
    case("--samples 1 limits quotes", script, [f, "--samples", "1"] + t, 0, lacks=["(A-2, matched"])
    case("wildcard matches word endings", script, [f] + t, 0, has=["(A-2, matched 'refund*')"])

    rows = BASE + [("A-9", "2026-11-10", "Export drops a column"), ("A-10", "2026-11-11", "Need keyboard shortcuts")]
    f = write_csv(work / "gaps.csv", rows)
    case("too many unthemed rows fail", script, [f] + t, 1, has=["3 of 10 rows (30.0%) match no theme", "A-9"])
    case("--max-unthemed raises the limit", script, [f, "--max-unthemed", "40"] + t, 0)

    f = write_csv(work / "exclude.csv", BASE + [("A-11", "2026-11-12", "The search is not slow at all")])
    case("exclude phrase keeps a row out", script, [f, "--max-unthemed", "50"] + t, 0,
         has=["A-11: \"The search is not slow"], lacks=["(A-11, matched"])

    f = write_csv(work / "substring.csv", [("B-1", "2026-11-02", "The slowness of reports"),
                                           ("B-2", "2026-11-03", "Payment was charged")])
    case("whole words only, no substring match", script, [f, "--max-unthemed", "60"] + t, 0,
         has=["B-1: \"The slowness"])

    dup = work / "dup-map.json"
    dup.write_text(json.dumps({"themes": {"Billing": ["refund*", "charged"], "Returns": ["refund*", "return"]}}))
    f = write_csv(work / "ok2.csv", BASE)
    case("keyword in two themes fails", script, [f, "--themes", dup, "--max-unthemed", "90"], 1,
         has=["keyword 'refund*' is in Billing and Returns"])

    f = write_csv(work / "conflict.csv", BASE + [("A-1", "2026-11-10", "Something else entirely")])
    case("same id, different text fails", script, [f, "--max-unthemed", "50"] + t, 1,
         has=["id A-1 appears twice with different text"])
    f = write_csv(work / "same.csv", BASE + [("A-1", "2026-11-02", "I was charged twice")])
    case("same id, same text is counted once", script, [f] + t, 0, has=["counted once", "Billing: 3 rows"])

    prev = write_csv(work / "prev.csv", [("P-1", "2026-10-02", "Charged wrong"), ("P-2", "2026-10-03", "Login fails"),
                                         ("P-3", "2026-10-04", "Password expired"), ("P-4", "2026-10-05", "Slow app"),
                                         ("P-5", "2026-10-06", "Slow reports"), ("P-6", "2026-10-07", "Login loop"),
                                         ("P-7", "2026-10-08", "Sign in broken"), ("P-8", "2026-10-09", "Dark theme")])
    cur = work / "ok.csv"
    case("previous period shows RISE as warning", script, [cur, "--previous", prev] + t, 0,
         has=["Billing: 1 (12.5%) -> 3 (37.5%), +25.0 points RISE", "WARN RISE"])
    case("--fail-on-rise makes RISE fail", script, [cur, "--previous", prev, "--fail-on-rise"] + t, 1,
         has=["FAIL RISE Billing"])
    case("--min-count holds back a small RISE", script, [cur, "--previous", prev, "--min-count", "4",
                                                          "--fail-on-rise"] + t, 0, lacks=["RISE"])
    prev2 = write_csv(work / "prev-new.csv", [("Q-1", "2026-10-02", "Login fails"), ("Q-2", "2026-10-03", "Slow")])
    case("NEW theme is tagged", script, [cur, "--previous", prev2] + t, 0, has=["Billing: 0 (0.0%) -> 3 (37.5%)", "NEW"])

    both = write_csv(work / "both.csv", [(i.replace("P", "X"), d, x) for i, d, x in
                                         [("P-1", "2026-10-02", "Charged wrong"), ("P-2", "2026-10-03", "Login fails")]]
                     + BASE)
    case("date filters split one file", script, [both, "--since", "2026-11-01", "--until", "2026-11-30",
                                                  "--prev-since", "2026-10-01", "--prev-until", "2026-10-31"] + t, 0,
         has=["8 rows", "Changes against the previous period (2 rows with text)"])

    case("empty previous period is not verified", script, [cur, "--previous", write_csv(work / "prev-empty.csv",
                                                           [("E-1", "2026-10-01", "")])] + t, 2,
         has=["previous period has no rows with text"])

    f = write_csv(work / "empty-text.csv", BASE + [("A-12", "2026-11-12", "")])
    case("row with no text is not verified", script, [f] + t, 2, has=["1 rows have no text: A-12"])
    case("--allow-empty skips it", script, [f, "--allow-empty"] + t, 0, has=["skipped, --allow-empty"])

    f = write_csv(work / "bad-date.csv", BASE + [("A-13", "13/11/2026", "Charged twice again")])
    case("unreadable date when filtering is not verified", script, [f, "--since", "2026-11-01"] + t, 2,
         has=["date that cannot be read", "A-13"])

    j = work / "rows.json"
    j.write_text(json.dumps({"rows": [{"review_id": i, "review": x} for i, _, x in BASE]}))
    case("json with rows passes", script, [j] + t, 0, has=["text column 'review'", "id column 'review_id'"])
    jl = work / "rows.jsonl"
    jl.write_text("\n".join(json.dumps({"comment": x}) for _, _, x in BASE))
    case("jsonl without ids uses row numbers", script, [jl] + t, 0, has=["rows.jsonl row 1"])

    case("example map is used and named", script, [work / "ok.csv", "--max-unthemed", "100"], 0,
         has=["made-up example map"])

    f = write_csv(work / "odd.csv", [("1", "x")], head=("ref_no", "words"))
    case("no text column is blocked", script, [f] + t, 2, has=["columns seen: ref_no, words", "--text-column"])
    case("--text-column names it", script, [f, "--text-column", "words", "--max-unthemed", "100"] + t, 0)
    case("missing input is blocked", script, [work / "nope.csv"] + t, 2, has=["does not exist"])
    case("non-number limit is blocked", script, [work / "ok.csv", "--max-unthemed", "abc"] + t, 2,
         has=["blocked: --max-unthemed 'abc' is not a number"], lacks=["Traceback"])
    case("bad theme map is blocked", script, [work / "ok.csv", "--themes", write_csv(work / "x.json", [])], 2,
         has=["blocked: theme map"])
    out = work / "report.json"
    case("--out writes a new report", script, [work / "ok.csv", "--out", out] + t, 0, has=["Wrote"])
    case("--out refuses to overwrite", script, [work / "ok.csv", "--out", out] + t, 2, has=["already exists"])
    before = (work / "ok.csv").read_text()
    case("input left unchanged", script, [work / "ok.csv"] + t, 0)
    RESULTS["run"] += 1
    if (work / "ok.csv").read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")
    else:
        print("ok  input file byte-identical after runs")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
