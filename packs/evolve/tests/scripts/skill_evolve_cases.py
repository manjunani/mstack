#!/usr/bin/env python3
"""Run the skill-evolve skill's script on small made-up inputs and compare each exit code with the expected one.

  skill_evolve_cases.py <path to packs/evolve> <parent folder>

A NEW folder <parent>/evolve-skill-evolve/ is made (the run refuses if it exists) and filled with a tiny fake
skill, a fake results.json, fake eval output and throwaway git repositories, all built here. Each case prints
one line: ok or BAD, the label, the exit code and the expected one. A case can also require text in the output,
or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The script exits 1
when any case is wrong. Nothing outside <parent> is written. No network. Needs git for the guard cases.
"""
import argparse
import json
import os
import pathlib
import shutil
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


def case(label, script, argv, want, has=(), lacks=(), cwd=None, env=None):
    RESULTS["run"] += 1
    proc = subprocess.run([sys.executable, str(script), *argv], capture_output=True, text=True, cwd=cwd,
                          env=None if env is None else dict(os.environ, **env))
    out = proc.stdout + proc.stderr
    last = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    problems = []
    if proc.returncode != want:
        problems.append(f"exit {proc.returncode}, expected {want}")
    if want == 0 and not last.startswith("RESULT pass"):
        problems.append(f"last line '{last}'")
    if want == 1 and not last.startswith("RESULT fail"):
        problems.append(f"last line '{last}'")
    if want == 2 and not (last.startswith("RESULT not verified") or last.startswith("blocked:")):
        problems.append(f"last line '{last}'")
    for text in has:
        if text not in out:
            problems.append(f"missing '{text}'")
    for text in lacks:
        if text in out:
            problems.append(f"should not contain '{text}'")
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: " + "; ".join(problems))
        print("    " + "\n    ".join(out.splitlines()[-12:]))
    else:
        print(f"ok  {label}: exit {proc.returncode}")


def check(label, ok):
    RESULTS["run"] += 1
    if ok:
        print(f"ok  {label}")
    else:
        RESULTS["wrong"] += 1
        print(f"BAD {label}")


SKILL = """---
name: greet
description: Writes a short welcome message for a new team member. Use when someone asks for a welcome note. Not for farewell notes (use farewell).
license: MIT
metadata:
  pack: demo
  version: 0.1.0
  needs: none
---

# Greet

## Steps

1. Write three friendly sentences.
"""


def grader(name, passed, expl, with_only=False):
    return {"name": name, "passed": passed, "weight": 1, "explanation": expl, "withOnly": with_only, "scored": True}


def run(passed, graders, error=None):
    return {"passed": passed, "score": 1 if passed else 0, "costUsd": 0.1, "judgeCostUsd": 0.01,
            "error": error, "graders": graders}


def trigger_case(name, prompt, passed, kind, runs=1, error=None):
    expl = {("fire", True): "Skill called 1x", ("fire", False): "Skill called 0x (expected 1..)",
            ("quiet", True): "Skill called 0x", ("quiet", False): "Skill called 1x (expected 0..0)"}[(kind, passed)]
    return {"name": name, "promptMarkdown": prompt,
            "arms": {"with": [run(passed, [grader(kind, passed, expl)], error) for _ in range(runs)]}}


def task_case(name, with_pass, without_pass):
    """with_pass / without_pass: whether the fair grader 'right-answer' passes in each arm."""
    def arm(ok, with_arm):
        gs = [grader("right-answer", ok, "matched" if ok else "no match for the right figure")]
        if with_arm:
            gs.append(grader("ran-script", True, "Bash called 1x"))
        return [run(ok, gs) for _ in range(3)]
    return {"name": name, "promptMarkdown": "task", "arms": {"with": arm(with_pass, True), "without": arm(without_pass, False)}}


def agg(cases, started, partial=False):
    return {"schemaVersion": 1, "startedAt": started, "costUsd": 1.0, "partial": partial, "cases": cases}


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return path


def git(repo, *argv):
    env = dict(os.environ, GIT_AUTHOR_NAME="Sam Example", GIT_AUTHOR_EMAIL="sam@example.test",
               GIT_COMMITTER_NAME="Sam Example", GIT_COMMITTER_EMAIL="sam@example.test")
    subprocess.run(["git", "-C", str(repo), *argv], check=True, capture_output=True, env=env)


def make_repo(root, name):
    repo = root / name
    write(repo / "packs/demo/skills/greet/SKILL.md", SKILL)
    write(repo / "packs/demo/skills/greet/scripts/check.py", "LIMITS = 'limits.json'\n")
    write(repo / "packs/demo/skills/greet/references/limits.json", '{"max": 5}\n')
    write(repo / "packs/demo/skills/greet/references/tone.md", "Warm, short.\n")
    write(repo / "packs/demo/skills/other/SKILL.md", SKILL.replace("greet", "other"))
    write(repo / "packs/demo/tests/greet.json", '{"fire": ["hi"], "quiet": ["bye"]}\n')
    write(repo / "packs/demo/tests/results.json", '{"greet": {"trigger": "7/10"}}\n')
    write(repo / "tools/validate.py", "print('ok')\n")
    git(repo, "init", "-q")
    git(repo, "symbolic-ref", "HEAD", "refs/heads/main")
    git(repo, "config", "commit.gpgsign", "false")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    git(repo, "checkout", "-q", "-b", "evolve/greet-2026-12-10")
    return repo


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", type=pathlib.Path)
    parser.add_argument("parent", type=pathlib.Path)
    args = parser.parse_args()
    script = (args.pack / "skills" / "skill-evolve" / "scripts" / "evolve.py").resolve()
    root = (args.parent / "evolve-skill-evolve").resolve()
    if root.exists():
        print(f"{root} exists; remove it or give another parent folder")
        return 2
    root.mkdir(parents=True)

    RESULTS["run"] += 1
    helped = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    if helped.returncode != 0 or "Exit codes" not in helped.stdout:
        RESULTS["wrong"] += 1
        print("BAD help")
    else:
        print("ok  help: exit 0")

    # ---- baseline ----
    skill = root / "packs/demo/skills/greet"
    write(skill / "SKILL.md", SKILL)
    results = write(root / "results.json", {"greet": {"trigger": "7/10", "silence": "1/10", "benefit": "1/2", "worse": 1,
                                                      "runs": 1, "benefit_runs": 3}})
    fire = [trigger_case(f"greet.fire.{i:02d}", f"fire prompt {i}", i not in (3, 7, 9), "fire") for i in range(1, 11)]
    fire[2]["promptMarkdown"] = "say hi to the new hire"
    quiet = [trigger_case(f"greet.quiet.{i:02d}", f"quiet prompt {i}", i != 1, "quiet") for i in range(1, 11)]
    quiet[0]["promptMarkdown"] = "write a farewell note"
    tasks = [task_case("greet.task.good", True, False), task_case("greet.task.bad", False, True)]
    other = [trigger_case("runway.fire.01", "runway prompt", False, "fire")]
    ev_fire = write(root / "ev/fire.json", agg(fire + other, "2026-12-10T10:00:00Z"))
    ev_quiet = write(root / "ev/quiet.json", agg(quiet, "2026-12-10T10:01:00Z"))
    ev_task = write(root / "ev/task.json", agg(tasks, "2026-12-10T10:02:00Z"))
    ev_other = write(root / "ev/other.json", agg(other, "2026-12-10T10:03:00Z"))
    base_out = root / "out/baseline.json"
    case("baseline lists failing cases with reasons", script,
         ["baseline", str(skill), "--results", str(results), "--evals", str(ev_fire), str(ev_quiet), str(ev_task),
          "--out", str(base_out)], 0,
         has=["trigger 7/10", "silence 1/10", "failed fire greet.fire.03", "say hi to the new hire",
              "Skill called 0x", "failed quiet greet.quiet.01", "write a farewell note", "failed task greet.task.bad",
              "grader right-answer failed 3/3", "cost about $"],
         lacks=["runway.fire.01", "greet.task.good"])
    data = json.loads(base_out.read_text()) if base_out.exists() else {}
    check("baseline file has scores and failing lists",
          data.get("scores", {}).get("trigger") == "7/10" and len(data.get("failing", {}).get("fire", [])) == 3
          and len(data.get("failing", {}).get("quiet", [])) == 1 and data.get("runs", {}).get("benefit") == 3)
    case("baseline refuses to overwrite", script,
         ["baseline", str(skill), "--results", str(results), "--evals", str(ev_fire), "--out", str(base_out)], 2,
         has=["never overwrites"])
    check("baseline file unchanged after refusal", json.loads(base_out.read_text()) == data)
    case("baseline default path under .mstack/evolve", script,
         ["baseline", str(skill), "--results", str(results), "--evals", str(ev_fire)], 0,
         has=[".mstack/evolve/greet-baseline-"], cwd=root)
    case("baseline without eval output: not verified", script,
         ["baseline", str(skill), "--results", str(results), "--out", str(root / "out/b-noevals.json")], 2,
         has=["failing cases are unknown"])
    case("baseline, eval files without this skill: blocked", script,
         ["baseline", str(skill), "--results", str(results), "--evals", str(ev_other), "--out", str(root / "out/b2.json")], 2,
         has=["has a case named greet"])
    no_entry = write(root / "results-empty.json", {"runway": {"trigger": "9/10"}})
    case("baseline, no results entry: blocked", script,
         ["baseline", str(skill), "--results", str(no_entry), "--out", str(root / "out/b3.json")], 2, has=["no entry for 'greet'"])
    case("baseline, not a skill folder: blocked", script,
         ["baseline", str(root / "ev"), "--results", str(results)], 2, has=["no SKILL.md"])
    bad_json = write(root / "broken.json", "{not json")
    case("baseline, broken results file: blocked", script,
         ["baseline", str(skill), "--results", str(bad_json)], 2, has=["not valid JSON"])
    bad_score = write(root / "results-bad.json", {"greet": {"trigger": "eleven"}})
    case("baseline, malformed score: blocked", script,
         ["baseline", str(skill), "--results", str(bad_score), "--out", str(root / "out/b4.json")], 2, has=["should look like 9/10"])
    smoke = write(root / "results-smoke.json", {"greet": {"trigger": "3/3", "kind": "smoke"}})
    case("baseline from a smoke test: not verified", script,
         ["baseline", str(skill), "--results", str(smoke), "--evals", str(ev_fire), "--out", str(root / "out/b5.json")], 2,
         has=["smoke test"])
    perfect = write(root / "results-perfect.json", {"greet": {"trigger": "10/10", "silence": "0/10"}})
    all_ok = write(root / "ev/allok.json", agg([trigger_case("greet.fire.01", "p", True, "fire")], "2026-12-10T11:00:00Z"))
    case("baseline, nothing failing: pass with reason", script,
         ["baseline", str(skill), "--results", str(perfect), "--evals", str(all_ok), "--out", str(root / "out/b6.json")], 0,
         has=["nothing to improve"])

    # ---- measure ----
    fire_after = [trigger_case(f"greet.fire.{i:02d}", f"fire prompt {i}", True, "fire") for i in range(1, 11)]
    quiet_after = [trigger_case(f"greet.quiet.{i:02d}", f"quiet prompt {i}", True, "quiet") for i in range(1, 11)]
    tasks_after = [task_case("greet.task.good", True, False), task_case("greet.task.bad", True, False)]
    a_fire = write(root / "after/fire.json", agg(fire_after, "2026-12-11T10:00:00Z"))
    a_quiet = write(root / "after/quiet.json", agg(quiet_after, "2026-12-11T10:01:00Z"))
    a_task = write(root / "after/task.json", agg(tasks_after, "2026-12-11T10:02:00Z"))
    after_good = root / "out/after-good.json"
    case("measure reads scores from eval output", script,
         ["measure", str(skill), "--evals", str(a_fire), str(a_quiet), str(a_task), "--out", str(after_good)], 0,
         has=["trigger 10/10", "silence 0/10", "benefit 2/2", "worse 0"])
    case("measure, no cases for the skill: blocked", script,
         ["measure", str(skill), "--evals", str(ev_other), "--out", str(root / "out/m2.json")], 2, has=["has a case named greet"])
    partial_f = write(root / "after/fire-partial.json", agg(fire_after[:6], "2026-12-11T10:00:00Z", partial=True))
    after_partial = root / "out/after-partial.json"
    case("measure on a partial run: not verified", script,
         ["measure", str(skill), "--evals", str(partial_f), str(a_quiet), str(a_task), "--out", str(after_partial)], 2,
         has=["marked partial"])
    errored = [trigger_case(f"greet.fire.{i:02d}", "p", True, "fire", error="exit 1: usage limit reached" if i == 2 else None)
               for i in range(1, 11)]
    a_err = write(root / "after/fire-error.json", agg(errored, "2026-12-11T10:00:00Z"))
    after_err = root / "out/after-error.json"
    case("measure with a run that did not run: not verified", script,
         ["measure", str(skill), "--evals", str(a_err), str(a_quiet), str(a_task), "--out", str(after_err)], 2,
         has=["did not run"])
    after_trig = root / "out/after-trigger-only.json"
    case("measure, trigger only", script,
         ["measure", str(skill), "--evals", str(a_fire), "--out", str(after_trig)], 0, has=["trigger 10/10"])

    # ---- compare ----
    case("compare: rose, none dropped: pass", script, ["compare", str(base_out), str(after_good)], 0,
         has=["trigger", "better", "got better and nothing got worse"], lacks=["WORSE"])
    worse_after = [trigger_case(f"greet.quiet.{i:02d}", "q", i > 3, "quiet") for i in range(1, 11)]
    a_quiet_bad = write(root / "after/quiet-bad.json", agg(worse_after, "2026-12-11T10:01:00Z"))
    after_drop = root / "out/after-drop.json"
    case("measure for the drop case", script,
         ["measure", str(skill), "--evals", str(a_fire), str(a_quiet_bad), str(a_task), "--out", str(after_drop)], 0)
    case("compare: silence rose (worse): fail", script, ["compare", str(base_out), str(after_drop)], 1,
         has=["silence", "WORSE", "silence got worse"])
    case("compare: partial after run: not verified", script, ["compare", str(base_out), str(after_partial)], 2,
         has=["not comparable", "not verified"])
    case("compare: run that did not run: not verified", script, ["compare", str(base_out), str(after_err)], 2,
         has=["did not run"])
    case("compare: missing scores after: not verified", script, ["compare", str(base_out), str(after_trig)], 2,
         has=["NOT MEASURED", "silence was not measured"])
    same = write(root / "out/same.json", {"skill": "greet", "scores": {"trigger": "7/10", "silence": "1/10", "benefit": "1/2", "worse": 1}})
    case("compare: nothing rose: fail", script, ["compare", str(base_out), str(same)], 1, has=["no score rose"])
    other_skill = write(root / "out/other.json", {"skill": "runway", "scores": {"trigger": "9/10"}})
    case("compare: different skills: blocked", script, ["compare", str(base_out), str(other_skill)], 2, has=["different skills"])
    case("compare: missing file: blocked", script, ["compare", str(base_out), str(root / "out/nope.json")], 2, has=["not a file"])
    noscores = write(root / "out/noscores.json", {"skill": "greet"})
    case("compare: file without scores: blocked", script, ["compare", str(base_out), str(noscores)], 2, has=["no 'scores'"])
    fewer = write(root / "out/fewer.json", {"skill": "greet", "scores": {"trigger": "8/9", "silence": "1/10", "benefit": "1/2", "worse": 1}})
    case("compare: different case count: not verified", script, ["compare", str(base_out), str(fewer)], 2,
         has=["measured on 9 cases after and 10 before"])
    mixed = write(root / "out/mixed.json", {"skill": "greet", "partial": ["x is marked partial"],
                                            "scores": {"trigger": "6/10", "silence": "1/10", "benefit": "1/2", "worse": 1}})
    case("compare: a drop beats partial: fail", script, ["compare", str(base_out), str(mixed)], 1, has=["trigger got worse"])

    fewer_runs = write(root / "out/fewer-runs.json", {"skill": "greet", "kind": "after", "runs": {"trigger": 1, "benefit": 1},
                                                      "scores": {"trigger": "10/10", "silence": "0/10", "benefit": "2/2", "worse": 0}})
    case("compare: after run used fewer runs per case: not verified", script, ["compare", str(base_out), str(fewer_runs)], 2,
         has=["benefit ran 1 time(s) per case after the change and 3 before"])
    case("compare: a baseline file given as the after file: blocked", script, ["compare", str(base_out), str(base_out)], 2,
         has=["is a baseline file"])

    # ---- guard ----
    if not shutil.which("git"):
        print("git not found: guard cases not run")
        RESULTS["wrong"] += 1
    else:
        repo = make_repo(root, "repo-ok")
        write(repo / "packs/demo/skills/greet/SKILL.md", SKILL.replace("a welcome note", "a welcome note or an intro post"))
        write(repo / "packs/demo/skills/greet/references/examples.md", "New file.\n")
        write(repo / ".mstack/evolve/greet-baseline-2026-12-10.json", "{}\n")
        case("guard: SKILL.md and a new reference only: pass", script, ["guard", str(repo), "--base", "main"], 0,
             has=["skill: packs/demo/skills/greet", "ok  packs/demo/skills/greet/SKILL.md", "references/examples.md", "skipped 1 path(s) under .mstack/"])
        repo = make_repo(root, "repo-test")
        write(repo / "packs/demo/skills/greet/SKILL.md", SKILL.replace("a welcome note", "any greeting"))
        write(repo / "packs/demo/tests/greet.json", '{"fire": [], "quiet": ["bye"]}\n')
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "tune")
        case("guard: committed test-file edit: fail", script, ["guard", str(repo), "--base", "main"], 1,
             has=["BAD packs/demo/tests/greet.json", "tests, fixtures and graders"])
        repo = make_repo(root, "repo-many")
        write(repo / "packs/demo/tests/results.json", '{"greet": {"trigger": "10/10"}}\n')
        write(repo / "tools/validate.py", "print('always ok')\n")
        write(repo / "packs/demo/skills/greet/scripts/check.py", "LIMITS = 'limits.json'  # loosened\n")
        write(repo / "packs/demo/skills/greet/references/limits.json", '{"max": 50}\n')
        write(repo / "packs/demo/skills/other/SKILL.md", "changed\n")
        write(repo / ".claude/hooks/guard.sh", "exit 0\n")
        git(repo, "add", "packs/demo/tests/results.json")
        case("guard: results, validator, scripts, read reference, other skill, hook: fail", script,
             ["guard", str(repo), "--base", "main"], 1,
             has=["recorded results", "the validator", "verdict logic", "the skill's scripts read", "another skill",
                  "hooks or settings", "6 changed path(s)"])
        # checker cases: holes found by the independent check
        repo = make_repo(root, "repo-undone")
        write(repo / "tools/validate.py", "print('always ok')\n")
        git(repo, "commit", "-q", "-am", "loosen the validator")
        git(repo, "checkout", "main", "--", "tools/validate.py")
        case("guard: committed change undone in the working tree: fail", script, ["guard", str(repo), "--base", "main"], 1,
             has=["BAD tools/validate.py"])
        repo = make_repo(root, "repo-dataref")
        write(repo / "packs/demo/skills/greet/references/thresholds.json", '{"max": 50}\n')
        case("guard: new data file in references/ not named by the scripts: fail", script,
             ["guard", str(repo), "--base", "main"], 1, has=["only prose .md files"])
        repo = make_repo(root, "repo-link")
        os.symlink("../../../../tools/validate.py", repo / "packs/demo/skills/greet/references/notes.md")
        case("guard: symbolic link in references/: fail", script, ["guard", str(repo), "--base", "main"], 1,
             has=["symbolic link"])
        case("guard: --skill with a path in it: blocked", script,
             ["guard", str(repo), "--base", "main", "--skill", "greet/../other"], 2, has=["is not a skill name"])
        repo = make_repo(root, "repo-clean")
        case("guard: nothing changed: pass", script, ["guard", str(repo), "--base", "main"], 0, has=["nothing changed"])
        git(repo, "checkout", "-q", "-b", "feature-x")
        case("guard: branch name gives no skill: blocked", script, ["guard", str(repo), "--base", "main"], 2,
             has=["give --skill"])
        case("guard: --skill given: pass", script, ["guard", str(repo), "--base", "main", "--skill", "greet"], 0)
        case("guard: unknown skill: blocked", script, ["guard", str(repo), "--base", "main", "--skill", "nope"], 2,
             has=["found 0 times"])
        case("guard: base not a commit: blocked", script, ["guard", str(repo), "--base", "no-such-branch", "--skill", "greet"], 2,
             has=["is not a commit"])
        plain = root / "not-a-repo"
        plain.mkdir()
        case("guard: not a git repository: blocked", script, ["guard", str(plain), "--base", "main"], 2,
             has=["not a git repository"], env={"GIT_CEILING_DIRECTORIES": str(root)})

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
