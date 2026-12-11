#!/usr/bin/env python3
"""Run gradebook-check's script on small made-up gradebooks and compare each exit code with the expected one.

  gradebook_check_cases.py <path to packs/edu> <parent folder>

A NEW folder <parent>/edu-gradebook-check/ is made (the run refuses if it exists) and filled with CSV gradebooks
and JSON schemes built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. Students are made-up
ids. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
SCALE = [{"letter": "A", "min": 90}, {"letter": "B", "min": 80}, {"letter": "C", "min": 70},
         {"letter": "D", "min": 60}, {"letter": "F", "min": 0}]


def scheme(path, **over):
    data = {"categories": {"Homework": {"weight": 40, "drop_lowest": 1, "items": {"HW1": 10, "HW2": 10, "HW3": 10}},
                           "Exams": {"weight": 60, "items": {"Mid": 50, "Fin": 50}}},
            "missing": "zero", "scale": SCALE}
    for k, v in over.items():
        if v is None:
            data.pop(k, None)
        else:
            data[k] = v
    path.write_text(json.dumps(data))
    return path


def gradebook(path, rows, head=("student", "HW1", "HW2", "HW3", "Mid", "Fin", "total", "letter")):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return path


# HW 10,8,6 drop 6 -> 18/20 = 90%; exams 40+45 = 85/100 = 85%; total 0.4*90 + 0.6*85 = 87.00 B
GOOD = ["a01", "10", "8", "6", "40", "45", "87.00", "B"]
# HW 9,9,9 drop one -> 90%; exams 47+48 = 95%; total 36 + 57 = 93.00 A
GOOD2 = ["a02", "9", "9", "9", "47", "48", "93.00", "A"]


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
    script = (args.pack / "skills" / "gradebook-check" / "scripts" / "gradebook_check.py").resolve()
    work = args.parent / "edu-gradebook-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    s = scheme(work / "scheme.json")

    case("help", script, ["--help"], 0, has=["Exit codes", "drop_lowest"])

    f = gradebook(work / "clean.csv", [GOOD, GOOD2])
    case("clean gradebook passes", script, [f, "--scheme", s], 0, has=["RESULT pass", "2 of 2", "dropped HW3"])

    f = gradebook(work / "no-drop.csv", [GOOD2, ["a03", "10", "8", "6", "40", "45", "83.00", "B"]])
    case("total without the drop fails", script, [f, "--scheme", s], 1,
         has=["a03: total says 83.00, recomputed 87.00"], lacks=["FAIL a02"])

    f = gradebook(work / "letter.csv", [["a04", "10", "8", "6", "40", "45", "87.00", "A"]])
    case("wrong letter fails", script, [f, "--scheme", s], 1, has=["letter says A, the scale gives B for 87.00"])

    f = gradebook(work / "precision.csv", [["a05", "10", "8", "6", "40", "45", "87", "B"]])
    case("stated total at its own precision passes", script, [f, "--scheme", s], 0)

    # HW 10,10,10 -> 100%; exams 44+44 = 88%; total 40 + 52.8 = 92.80; stated 92.79
    f = gradebook(work / "tol.csv", [["a06", "10", "10", "10", "44", "44", "92.79", "A"]])
    case("one hundredth off fails", script, [f, "--scheme", s], 1, has=["recomputed 92.80"])
    case("--tolerance accepts it", script, [f, "--scheme", s, "--tolerance", "0.01"], 0)

    f = gradebook(work / "over.csv", [["a07", "11", "8", "6", "40", "45", "89.00", "B"]])
    case("score above maximum fails", script, [f, "--scheme", s], 1, has=["HW1 score 11 is above the maximum 10"])
    s_extra = scheme(work / "extra.json", extra_credit=True)
    case("extra credit allowed passes", script, [f, "--scheme", s_extra], 0, has=["extra credit allowed"])

    f = gradebook(work / "neg.csv", [["a08", "10", "8", "-1", "40", "45", "87.00", "B"]])
    case("negative score fails", script, [f, "--scheme", s], 1, has=["below zero"])

    # HW 10, blank, 6: as zero -> drop 0 -> 16/20 = 80%; total 32 + 51 = 83.00 B
    f = gradebook(work / "missing.csv", [["a09", "10", "", "6", "40", "45", "83.00", "B"]])
    case("missing counted as zero is listed and passes", script, [f, "--scheme", s], 0,
         has=["MISSING a09 HW2 (counted as 0)", "1 missing score"])
    s_nopol = scheme(work / "nopolicy.json", missing=None)
    case("missing with no policy is not verified", script, [f, "--scheme", s_nopol], 2,
         has=["no missing policy", "RESULT not verified"])
    # excluded: HW 10, 6 -> drop 6 -> 10/10 = 100%; total 40 + 51 = 91.00 A
    f2 = gradebook(work / "missing-excl.csv", [["a10", "10", "", "6", "40", "45", "91.00", "A"]])
    s_excl = scheme(work / "excluded.json", missing="excluded")
    case("missing excluded is left out", script, [f2, "--scheme", s_excl], 0, has=["(counted as left out)"])

    f = gradebook(work / "excused.csv", [["a11", "10", "EX", "6", "40", "45", "91.00", "A"]])
    case("EX is left out like an excused item", script, [f, "--scheme", s], 0, has=["excused, left out"])

    head = ("student", "HW1", "HW2", "HW2 late", "HW3", "Mid", "Fin", "total", "letter")
    late = {"percent_per_day": 10, "max_percent": 30, "of": "max"}
    s_late = scheme(work / "late.json", late_penalty=late)
    # HW2 8, 2 days late, 20% of max 10 = -2 -> 6; HW 10,6,6 drop 6 -> 16/20 = 80%; total 32 + 51 = 83.00 B
    f = gradebook(work / "late.csv", [["a12", "10", "8", "2", "6", "40", "45", "83.00", "B"]], head)
    case("late penalty of the max applied", script, [f, "--scheme", s_late], 0, has=["2 days late", "8 -> 6"])
    f = gradebook(work / "late-ignored.csv", [["a13", "10", "8", "2", "6", "40", "45", "87.00", "B"]], head)
    case("late penalty left out of the stated total fails", script, [f, "--scheme", s_late], 1,
         has=["total says 87.00, recomputed 83.00"])
    # 9 days late, capped at 30% of max = -3 -> 5; HW 10,5,6 drop 5 -> 80%; 83.00
    f = gradebook(work / "late-cap.csv", [["a14", "10", "8", "9", "6", "40", "45", "83.00", "B"]], head)
    case("late penalty cap holds", script, [f, "--scheme", s_late], 0, has=["-30.00%"])
    case("late days with no late rule is not verified", script, [f, "--scheme", s], 2, has=["no late_penalty"])

    s_w = scheme(work / "weights.json", categories={
        "Homework": {"weight": 40, "drop_lowest": 1, "items": {"HW1": 10, "HW2": 10, "HW3": 10}},
        "Exams": {"weight": 50, "items": {"Mid": 50, "Fin": 50}}})
    f = gradebook(work / "w.csv", [GOOD])
    case("weights not summing to 100 fail", script, [f, "--scheme", s_w], 1, has=["weights sum to 90, not 100"])

    s_d = scheme(work / "drop-all.json", categories={
        "Homework": {"weight": 40, "drop_lowest": 3, "items": {"HW1": 10, "HW2": 10, "HW3": 10}},
        "Exams": {"weight": 60, "items": {"Mid": 50, "Fin": 50}}})
    case("drop rule that leaves nothing fails", script, [f, "--scheme", s_d], 1, has=["leaving none"])

    s_scale = scheme(work / "short-scale.json", scale=[{"letter": "A", "min": 90}, {"letter": "B", "min": 80}])
    f = gradebook(work / "low.csv", [["a15", "5", "5", "5", "30", "30", "56.00", "F"]])
    case("total below the scale fails", script, [f, "--scheme", s_scale], 1, has=["no letter"])
    s_dup = scheme(work / "dup-scale.json", scale=[{"letter": "A", "min": 90}, {"letter": "A-", "min": 90},
                                                  {"letter": "F", "min": 0}])
    case("duplicate scale minimum fails", script, [gradebook(work / "g.csv", [GOOD2]), "--scheme", s_dup], 1,
         has=["share the same minimum"])

    # HW 10,10,9 drop 9 -> 100%; exams 165/200 = 82.5%; total 40 + 49.5 = 89.50; rounded to 0 decimals = 90 -> A
    s_r = scheme(work / "round.json", round_before_letter=0,
                 categories={"Homework": {"weight": 40, "drop_lowest": 1, "items": {"HW1": 10, "HW2": 10, "HW3": 10}},
                             "Exams": {"weight": 60, "items": {"Mid": 100, "Fin": 100}}})
    f = gradebook(work / "round.csv", [["a16", "10", "10", "9", "82", "83", "89.50", "A"]])
    case("round before letter gives A for 89.50", script, [f, "--scheme", s_r], 0)
    s_nr = scheme(work / "noround.json",
                  categories={"Homework": {"weight": 40, "drop_lowest": 1, "items": {"HW1": 10, "HW2": 10, "HW3": 10}},
                              "Exams": {"weight": 60, "items": {"Mid": 100, "Fin": 100}}})
    case("without rounding 89.50 is a B", script, [f, "--scheme", s_nr], 1, has=["the scale gives B for 89.50"])

    s_eq = scheme(work / "equal.json", categories={
        "Homework": {"weight": 100, "within": "equal", "items": {"HW1": 10, "HW2": 20}}}, scale=SCALE)
    # equal: (100% + 50%) / 2 = 75.00 C; points would be 20/30 = 66.67 D
    f = gradebook(work / "equal.csv", [["a17", "10", "10", "75.00", "C"]], ("student", "HW1", "HW2", "total", "letter"))
    case("equal weighting within a category", script, [f, "--scheme", s_eq], 0)

    f = gradebook(work / "unreadable.csv", [["a18", "ten", "8", "6", "40", "45", "87.00", "B"]])
    case("unreadable score is not verified", script, [f, "--scheme", s], 2, has=["'ten' is not a number"])

    f = gradebook(work / "nostated.csv", [GOOD[:6]], ("student", "HW1", "HW2", "HW3", "Mid", "Fin"))
    case("no stated total or letter is not verified", script, [f, "--scheme", s], 2,
         has=["no stated total or letter to compare (recomputed 87.00 B)"])
    out = work / "computed.csv"
    case("--out writes a new file", script, [f, "--scheme", s, "--out", out], 2, has=["wrote"])
    case("--out refuses to overwrite", script, [f, "--scheme", s, "--out", out], 2, has=["blocked:", "never overwritten"])

    f = gradebook(work / "no-col.csv", [["a19", "10", "8", "40", "45", "87.00", "B"]],
                  ("student", "HW1", "HW2", "Mid", "Fin", "total", "letter"))
    case("item column missing is blocked", script, [f, "--scheme", s], 2, has=["not in the gradebook: HW3"])
    f = gradebook(work / "who.csv", [GOOD], ("Learner Ref", "HW1", "HW2", "HW3", "Mid", "Fin", "total", "letter"))
    case("no student column is blocked", script, [f, "--scheme", s], 2, has=["--student-col"])
    case("--student-col names it", script, [f, "--scheme", s, "--student-col", "Learner Ref"], 0)
    case("no scheme is blocked", script, [f], 2, has=["blocked: no --scheme"])
    bad = work / "bad-scheme.json"
    bad.write_text("{\"categories\": {}}")
    case("empty scheme is blocked", script, [f, "--scheme", bad], 2, has=["cannot use the scheme"])
    case("missing file is blocked", script, [work / "nope.csv", "--scheme", s], 2, has=["does not exist"])

    before = (work / "clean.csv").read_bytes()
    case("input untouched after a run", script, [work / "clean.csv", "--scheme", s], 0)
    RESULTS["run"] += 1
    if (work / "clean.csv").read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")
    else:
        print("ok  input file unchanged")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
