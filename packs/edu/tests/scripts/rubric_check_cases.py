#!/usr/bin/env python3
"""Run rubric-check's script on small made-up rubrics and compare each exit code with the expected one.

  rubric_check_cases.py <path to packs/edu> <parent folder>

A NEW folder <parent>/edu-rubric-check/ is made (the run refuses if it exists) and filled with CSV and JSON
rubrics built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require
text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code.
The script exits 1 when any case is wrong. All rubrics are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["criterion", "weight", "level", "points", "description", "max_points"]
LEVELS = ["Beginning", "Developing", "Proficient", "Exemplary"]
WORDS = ["shows little of the skill yet", "shows the skill in part", "shows the skill reliably",
         "shows the skill with insight and care"]


def rubric_rows(criteria=("Ideas", "Evidence", "Style", "Accuracy"), weight="25", points=("1", "2", "3", "4"),
                max_points="16"):
    rows = []
    for c in criteria:
        for name, pts, words in zip(LEVELS, points, WORDS):
            rows.append(dict(criterion=c, weight=weight, level=name, points=pts,
                             description=f"{c}: {words}", max_points=max_points))
    return rows


def write_csv(path, rows, head=HEAD):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2))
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
    script = (args.pack / "skills" / "rubric-check" / "scripts" / "rubric_check.py").resolve()
    work = args.parent / "edu-rubric-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes"])

    f = write_csv(work / "clean.csv", rubric_rows())
    case("clean weighted rubric passes", script, [f], 0,
         has=["RESULT pass", "weights add up to 100 percent", "total 16 matches"], lacks=["FAIL", "WARN"])
    before = f.read_bytes()

    rows = rubric_rows()
    rows = [dict(r, weight="30") if r["criterion"] == "Evidence" else r for r in rows]
    f = write_csv(work / "weights-105.csv", rows)
    case("weights over 100 fail", script, [f], 1, has=["weights add up to 105 percent", "Evidence 30"])

    f = write_csv(work / "frac.csv", rubric_rows(weight="0.25"))
    case("fraction weights adding to 1 pass", script, [f], 0, has=["read as fractions"])
    f = write_csv(work / "frac-short.csv", rubric_rows(weight="0.2"))
    case("fraction weights short of 1 fail as fractions", script, [f], 1,
         has=["read as fractions add up to 0.8, not 1"], lacks=["0.8 percent"])

    rows = rubric_rows()
    rows = [dict(r, weight="") if r["criterion"] == "Style" else r for r in rows]
    f = write_csv(work / "weight-missing.csv", rows)
    case("one criterion without a weight fails", script, [f], 1, has=["Style: no weight"])

    f = write_csv(work / "unweighted.csv", rubric_rows(weight=""))
    case("no weights at all passes with info", script, [f], 0, has=["no weights; each criterion counts"])
    case("--require-weights fails an unweighted rubric", script, [f, "--require-weights"], 1, has=["--require-weights"])

    rows = rubric_rows()
    rows = [dict(r, weight="about a quarter") if r["criterion"] == "Ideas" else r for r in rows]
    f = write_csv(work / "weight-text.csv", rows)
    case("unreadable weight is not verified", script, [f], 2, has=["unreadable weight"])

    rows = rubric_rows()
    for r in rows:
        if r["criterion"] == "Evidence" and r["level"] == "Exemplary":
            r["points"] = "2.5"
    f = write_csv(work / "drop.csv", rows)
    case("points that fall at the top level fail", script, [f], 1,
         has=["'Exemplary' (2.5) is listed after 'Proficient' (3)"])

    rows = rubric_rows()
    for r in rows:
        if r["criterion"] == "Style" and r["level"] == "Proficient":
            r["points"] = "2"
    f = write_csv(work / "tie.csv", rows)
    case("two levels with the same points fail", script, [f], 1, has=["give the same points (2)"])

    rows = list(reversed(rubric_rows()))
    f = write_csv(work / "best-first.csv", rows)
    case("levels listed best first pass", script, [f], 0, lacks=["FAIL"])

    rows = rubric_rows(points=("0-1", "2-3", "4-5", "6"), max_points="24")
    f = write_csv(work / "ranges.csv", rows)
    case("point ranges that do not overlap pass", script, [f], 0, has=["total 24 matches"])
    rows = rubric_rows(points=("0-2", "2-3", "4-5", "6"), max_points="24")
    f = write_csv(work / "overlap.csv", rows)
    case("overlapping ranges fail", script, [f], 1, has=["overlap"])

    rows = rubric_rows()
    for r in rows:
        if r["criterion"] == "Accuracy" and r["level"] == "Beginning":
            r["points"] = "-1"
    f = write_csv(work / "negative.csv", rows)
    case("negative points fail", script, [f], 1, has=["negative points"])

    rows = rubric_rows()
    for r in rows:
        if r["criterion"] == "Ideas" and r["level"] == "Developing":
            r["points"] = "two"
    f = write_csv(work / "points-text.csv", rows)
    case("unreadable points are not verified", script, [f], 2, has=["unreadable points 'two'", "total not checked"])

    rows = rubric_rows()
    for r in rows:
        if r["criterion"] == "Style" and r["level"] == "Proficient":
            r["description"] = ""
    f = write_csv(work / "no-desc.csv", rows)
    case("missing description fails", script, [f], 1, has=["'Proficient' has no description"])

    rows = rubric_rows()
    for r in rows:
        if r["criterion"] == "Accuracy" and r["level"] in ("Developing", "Proficient"):
            r["description"] = "Some errors, mostly minor."
    f = write_csv(work / "same-desc.csv", rows)
    case("repeated description fails", script, [f], 1,
         has=["'Developing' and 'Proficient' have the same description"])

    f = write_csv(work / "no-desc-col.csv", rubric_rows(), [h for h in HEAD if h != "description"])
    case("no description column fails", script, [f], 1, has=["no description column"])

    rows = rubric_rows()
    for r in rows:
        if r["criterion"] == "Ideas" and r["level"] == "Exemplary":
            r["description"] = "Great"
    f = write_csv(work / "short-desc.csv", rows)
    case("one-word description warns but passes", script, [f], 0, has=["WARN", "under 3 words"])

    f = write_csv(work / "total-wrong.csv", rubric_rows(max_points="20"))
    case("total below the stated maximum fails", script, [f], 1,
         has=["highest points add up to 16, but the stated maximum is 20"])

    f = write_csv(work / "no-max.csv", rubric_rows(), [h for h in HEAD if h != "max_points"])
    case("no stated maximum is not verified", script, [f], 2, has=["no stated maximum"])
    case("--max supplies the maximum", script, [f, "--max", "16"], 0, has=["total 16 matches"])
    case("--max that does not match fails", script, [f, "--max", "12"], 1, has=["stated maximum is 12"])

    rows = rubric_rows(max_points="100")
    f = write_csv(work / "percent-max.csv", rows)
    case("weighted rubric stated out of 100 passes", script, [f], 0, has=["weighted percentage"])
    rows = rubric_rows(weight="", max_points="100")
    f = write_csv(work / "percent-no-weights.csv", rows)
    case("unweighted rubric out of 100 with 16 points fails", script, [f], 1, has=["stated maximum is 100"])

    rows = rubric_rows(points=("1", "2", "3", "8"), max_points="20", weight="25")
    rows = [dict(r, points={"1": "1", "2": "2", "3": "3", "8": "4"}[r["points"]]) if r["criterion"] != "Ideas" else r
            for r in rows]
    f = write_csv(work / "share.csv", rows)
    case("weight differing from point share warns", script, [f], 0, has=["percent of the points"])

    rows = [r for r in rubric_rows() if not (r["criterion"] == "Style" and r["level"] != "Exemplary")]
    f = write_csv(work / "one-level.csv", rows)
    case("criterion with one level fails", script, [f, "--max", "16"], 1, has=["Style: 1 level(s)"])

    rows = rubric_rows()
    for r in rows:
        if r["criterion"] == "Accuracy":
            r["level"] = {"Developing": "Proficient", "Proficient": "Developing"}.get(r["level"], r["level"])
    f = write_csv(work / "names-swapped.csv", rows)
    case("level names ranked differently fail", script, [f], 1, has=["Accuracy: level names rank differently"],
         lacks=["Ideas: level names"])

    jok = write_json(work / "ok.json", {
        "title": "Made-up poster rubric", "max_points": 10,
        "criteria": [{"name": n, "weight": w, "levels": [
            {"name": "Beginning", "points": pts[0], "description": f"{n} is only sketched in"},
            {"name": "Developing", "points": pts[1], "description": f"{n} is partly worked out"},
            {"name": "Proficient", "points": pts[2], "description": f"{n} is clear and complete"}]}
            for n, w, pts in (("Design", "40%", (1, 2, 4)), ("Content", "40%", (1, 2, 4)), ("Sources", "20%", (0, 1, 2)))]})
    case("json rubric passes", script, [jok], 0, has=["Made-up poster rubric", "3 criteria, 9 levels"],
         lacks=["percent of the points"])

    jbad = write_json(work / "order-col.json", {"max_points": 6, "criteria": [{"name": "Talk", "levels": [
        {"name": "Low", "order": 1, "points": 3, "description": "Hard to follow and too long"},
        {"name": "Mid", "order": 2, "points": 2, "description": "Mostly clear, some drift"},
        {"name": "High", "order": 3, "points": 6, "description": "Clear, timed and well paced"}]}]})
    case("order column with points out of line fails", script, [jbad], 1, has=["gives fewer points"])

    folder = work / "folder"
    write_csv(folder / "a.csv", rubric_rows())
    write_json(folder / "b.json", json.loads(jok.read_text()))
    case("folder of rubrics passes", script, [folder], 0, has=["2 of 2 rubric(s)"])

    head = ["Row", "Weight", "Level", "Marks", "Description", "Max points"]
    rows = [{"Row": r["criterion"], "Weight": r["weight"], "Level": r["level"], "Marks": r["points"],
             "Description": r["description"], "Max points": r["max_points"]} for r in rubric_rows()]
    f = write_csv(work / "odd.csv", [dict(zip(head, [r[h] for h in head])) for r in rows], head)
    case("aliases Row and Marks are found", script, [f], 0)
    head2 = ["Area", "Weight", "Level", "Credit", "Description", "Max points"]
    rows2 = [dict(zip(head2, [r[h] for h in head])) for r in rows]
    f2 = write_csv(work / "unmapped.csv", rows2, head2)
    case("unknown columns are blocked", script, [f2], 2, has=["columns seen in unmapped.csv: Area", "--map criterion="])
    case("--map names the columns", script, [f2, "--map", "criterion=Area", "--map", "points=Credit"], 0)
    case("bad --map is blocked", script, [f2, "--map", "row=Area"], 2, has=["not a canonical name"])

    broken = work / "broken.json"
    broken.write_text("{ not json")
    case("unreadable json is blocked", script, [broken], 2, has=["blocked: cannot read broken.json"])
    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty], 2, has=["blocked: no rubric"])
    case("missing path is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])
    case("bad --max is blocked", script, [work / "clean.csv", "--max", "lots"], 2, has=["is not a number"])

    if (work / "clean.csv").read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD the script changed its input file")
    else:
        print("ok  input file unchanged")
    RESULTS["run"] += 1

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
