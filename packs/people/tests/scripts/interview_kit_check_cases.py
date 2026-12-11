#!/usr/bin/env python3
"""Run interview-kit-check's script on small made-up interview kits and compare each exit code with the expected one.

  interview_kit_check_cases.py <path to packs/people> <parent folder>

A NEW folder <parent>/people-interview-kit-check/ is made (the run refuses if it exists) and filled with JSON
and CSV kits built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A
case can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that
fits the exit code. The script exits 1 when any case is wrong. All roles, names and questions are made up.
"""
import argparse
import copy
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
RUBRIC = {"1": "Misses the point", "2": "Partly right, gaps named", "3": "Complete and reasoned"}


def q(qid, text, skill, interviewer="Interviewer A", rubric="default"):
    item = {"id": qid, "text": text, "skill": skill}
    if interviewer is not None:
        item["interviewer"] = interviewer
    if rubric == "default":
        item["rubric"] = dict(RUBRIC)
    elif rubric is not None:
        item["rubric"] = rubric
    return item


def good_kit():
    return {"role": "Support Engineer", "skills": ["Troubleshooting", "Writing", "Networking"],
            "questions": [q("S1", "A customer cannot log in. What do you check first?", "Troubleshooting", "Interviewer A"),
                          q("S2", "Rewrite this reply so a new user understands it.", "Writing", "Interviewer B"),
                          q("S3", "Explain what happens when a browser loads a page.", "Networking", "Interviewer C")]}


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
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
    script = (args.pack / "skills" / "interview-kit-check" / "scripts" / "interview_kit_check.py").resolve()
    work = args.parent / "people-interview-kit-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes"])

    f = write_json(work / "good.json", good_kit())
    case("clean kit passes", script, [f], 0, has=["RESULT pass", "3 of 3 role skills"], lacks=["FAIL"])

    k = good_kit()
    k["questions"][1]["skill"] = "Sales"
    f = write_json(work / "unmapped.json", k)
    case("skill not in role list fails", script, [f], 1, has=["S2: skill \"Sales\" is not in", "\"Writing\" has no question"])

    k = good_kit()
    k["questions"][0]["skill"] = "  troubleshooting "
    f = write_json(work / "case.json", k)
    case("skill match ignores case and spacing", script, [f], 0)

    k = good_kit()
    del k["questions"][0]["skill"]
    k["questions"].append(q("S4", "Walk me through a slow page.", "Troubleshooting", "Interviewer D"))
    f = write_json(work / "noskill.json", k)
    case("question with no skill fails", script, [f], 1, has=["S1: names no skill"])

    k = good_kit()
    k["questions"][2]["skill"] = ["Networking", "Writing"]
    f = write_json(work / "multi.json", k)
    case("question with two listed skills passes", script, [f], 0)

    k = good_kit()
    del k["questions"][2]["rubric"]
    f = write_json(work / "norubric.json", k)
    case("missing rubric fails", script, [f], 1, has=["S3: has no scoring rubric"])

    k = good_kit()
    k["questions"][0]["rubric"] = {"1": "Weak", "2": "Strong"}
    f = write_json(work / "twolevels.json", k)
    case("two levels fail at default min 3", script, [f], 1, has=["rubric has 2 level(s), needs at least 3"])
    case("two levels pass with --min-levels 2", script, [f, "--min-levels", "2"], 0)
    case("--min-levels 4 fails the 3-level rubrics", script, [write_json(work / "g4.json", good_kit()), "--min-levels", "4"], 1,
         has=["needs at least 4"])

    k = good_kit()
    k["questions"][1]["rubric"] = {"1": "Unclear", "2": "TBD", "3": ""}
    f = write_json(work / "placeholder.json", k)
    case("placeholder and empty levels fail", script, [f], 1, has=["S2: rubric level(s) 2, 3 have no real description"])

    k = good_kit()
    k["questions"][1]["rubric"] = {"1": "Unclear", "2": "Clear", "3": "clear "}
    f = write_json(work / "samelevels.json", k)
    case("two levels with the same text fail", script, [f], 1, has=["levels 2 and 3 have the same text"])

    k = good_kit()
    k["questions"][0]["rubric"] = [{"level": "weak", "text": "No order"}, {"level": "ok", "text": "Some order"},
                                   {"level": "strong", "text": "Checks in a sensible order"}]
    f = write_json(work / "listrubric.json", k)
    case("rubric as a list of levels passes", script, [f], 0)

    k = good_kit()
    k["skills"].append("Customer empathy")
    f = write_json(work / "uncovered.json", k)
    case("uncovered skill fails", script, [f], 1, has=["skill \"Customer empathy\" has no question", "3 of 4 role skills"])

    k = good_kit()
    k["questions"].append(q("S4", k["questions"][0]["text"], "Troubleshooting", "Interviewer B"))
    f = write_json(work / "dup-two.json", k)
    case("same question to two interviewers fails", script, [f], 1,
         has=["S1, S4: same question given to 2 interviewers (Interviewer A, Interviewer B)"])

    k = good_kit()
    k["questions"].append(q("S4", k["questions"][0]["text"].upper() + "!!", "Troubleshooting", "Interviewer A"))
    f = write_json(work / "dup-same.json", k)
    case("same question twice to one interviewer fails", script, [f], 1, has=["given twice to Interviewer A"],
         lacks=["given to 2 interviewers"])

    k = good_kit()
    k["questions"].append(q("S1", "A different question with a reused id.", "Writing", "Interviewer D"))
    f = write_json(work / "dup-id.json", k)
    case("one id for two different questions fails", script, [f], 1, has=["S1: id used for 2 different questions"])

    k = good_kit()
    for item in k["questions"]:
        item.pop("interviewer")
    k["interviewers"] = [{"name": "Interviewer A", "questions": ["S1", "S2"]},
                         {"name": "Interviewer B", "questions": ["S3", "S2"]}]
    f = write_json(work / "panel.json", k)
    case("interviewer list giving S2 twice fails", script, [f], 1, has=["S2: same question given to 2 interviewers"])

    k = good_kit()
    k["interviewers"] = [{"name": item["interviewer"], "questions": [item["id"]]} for item in k["questions"]]
    f = write_json(work / "panel-both.json", k)
    case("same interviewer on question and in list is one assignment", script, [f], 0, lacks=["given twice"])

    k = good_kit()
    for item in k["questions"]:
        item.pop("interviewer")
    k["interviewers"] = [{"name": "Interviewer A", "questions": ["S1", "S9"]},
                         {"name": "Interviewer B", "questions": ["S2", "S3"]}]
    f = write_json(work / "panel-unknown.json", k)
    case("interviewer given an unknown question id fails", script, [f], 1, has=["Interviewer A is given question S9"])

    k = good_kit()
    k["questions"].append(q("S4", "A customer cannot log in. What would you check first?", "Troubleshooting", "Interviewer D"))
    f = write_json(work / "near.json", k)
    case("near copy across interviewers warns, passes", script, [f], 0, has=["WARN S1", "similar"])

    k = good_kit()
    k["questions"][2].pop("interviewer")
    f = write_json(work / "nointerviewer.json", k)
    case("question with no interviewer is not verified", script, [f], 2,
         has=["NOT VERIFIED S3: no interviewer", "RESULT not verified"])

    k = good_kit()
    k["questions"][2].pop("interviewer")
    k["skills"].append("Customer empathy")
    f = write_json(work / "fail-beats-nv.json", k)
    case("fail outranks not verified", script, [f], 1, has=["NOT VERIFIED S3", "RESULT fail"])

    k = good_kit()
    k["skills"] = []
    f = write_json(work / "noskills.json", k)
    case("kit with no skill list is blocked", script, [f], 2, has=["blocked:", "--skills"])
    sk = work / "skills.txt"
    sk.write_text("# support role\nTroubleshooting\n- Writing\nNetworking\n")
    case("--skills text file supplies the list", script, [f, "--skills", sk], 0)
    skj = write_json(work / "skills.json", {"skills": ["Troubleshooting", "Writing", "Networking", "On-call"]})
    case("--skills json overrides the kit list", script, [work / "good.json", "--skills", skj], 1,
         has=["\"On-call\" has no question"])
    case("missing --skills file is blocked", script, [f, "--skills", work / "nope.txt"], 2, has=["does not exist"])

    k = good_kit()
    k["questions"] = []
    f = write_json(work / "noq.json", k)
    case("kit with no questions is blocked", script, [f], 2, has=["has no questions"])

    bad = work / "broken.json"
    bad.write_text("{ not json")
    case("unreadable JSON is blocked", script, [bad], 2, has=["could not be read as JSON"])
    case("missing path is blocked", script, [work / "nope.json"], 2, has=["does not exist"])
    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty], 2, has=["no interview kits"])

    folder = work / "kits"
    write_json(folder / "a.json", good_kit())
    k = good_kit()
    k["skills"].append("Customer empathy")
    write_json(folder / "b.json", k)
    case("folder of kits reports per kit", script, [folder], 1, has=["b.json: skill \"Customer empathy\""],
         lacks=["a.json: skill"])

    csvf = work / "questions.csv"
    with open(csvf, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "question", "skill", "interviewer", "rubric_1", "rubric_2", "rubric_3"])
        w.writerow(["C1", "Find the bug in this function.", "Troubleshooting", "Interviewer A", "None", "Some", "All"])
        w.writerow(["C2", "Write release notes for this change.", "Writing", "Interviewer B", "Vague", "Clear", "Clear and short"])
        w.writerow(["C3", "What does DNS do?", "Networking; Troubleshooting", "Interviewer C", "", "", ""])
    case("csv without --skills is blocked", script, [csvf], 2, has=["--skills"])
    case("csv row with empty rubric fails", script, [csvf, "--skills", sk], 1, has=["C3: has no scoring rubric"],
         lacks=["C1:", "C2:"])
    csv2 = work / "odd.csv"
    csv2.write_text("ref,prompt\nX1,hello\n")
    case("csv without question and skill columns is blocked", script, [csv2, "--skills", sk], 2, has=["columns seen"])

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
