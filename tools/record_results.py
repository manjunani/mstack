#!/usr/bin/env python3
"""Copy test results from `claude plugin eval --json` output into a pack's tests/results.json.

  record_results.py PACK RESULT.json [RESULT.json ...]

Case names tell what was tested: <skill>.fire.NN, <skill>.quiet.NN, <skill>.task.NAME.
  trigger  how many fire cases started the skill
  silence  how many quiet cases started the skill (lower is better)
  benefit  how many tasks scored higher with the pack than without it, counting only graders a run without\n           the pack can also pass (not 'ran-script', 'end-state' or with-only graders); 'worse' counts lower
Results are only ever written by this script, from eval output. Exit 0 = recorded, 2 = nothing usable found.
"""
import argparse
import collections
import datetime
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common  # noqa: E402


def failed(run, kind=""):
    """A run that never really happened: usage limit, sign-in, network or API error.
    Running out of turns is a real outcome (the model did not start the skill), so it is not a failure.
    A quiet case that hit the time limit is also a real outcome: the model worked on the request for the whole
    time and its grader judged whether the skill started in that time."""
    error = str(run.get("error") or "")
    if kind == "quiet" and error.startswith("timed out"):
        return False
    return bool(error) and "maximum number of turns" not in error


# Graders that only a run with the skill can pass: they say the skill ran, not that the answer is better.
SKILL_ONLY = {"ran-script", "end-state"}


def fair_score(run):
    """Share of graders passed, leaving out graders a run without the skill cannot pass (its own script ran,
    its end-state word was said) and graders the eval marks with-only. None when no grader is left."""
    graders = [g for g in run.get("graders") or []
               if g.get("scored", True) and not g.get("withOnly") and g.get("name") not in SKILL_ONLY]
    total = sum(g.get("weight", 1) for g in graders)
    if not total:
        return None
    return sum(g.get("weight", 1) for g in graders if g.get("passed")) / total


def mean(runs):
    scores = [s for s in (fair_score(r) for r in runs) if s is not None]
    return sum(scores) / len(scores) if scores else None


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", help="pack folder name, for example core")
    parser.add_argument("files", nargs="+", type=pathlib.Path)
    parser.add_argument("--root", type=pathlib.Path, default=common.ROOT)
    parser.add_argument("--smoke", action="store_true", help="mark these results as a smoke test (a few prompts per skill)")
    parser.add_argument("--partial-ok", action="store_true",
                        help="use a run the cost ceiling cut short: cases are judged on the runs that finished, and "
                             "every case with fewer runs than the others is listed")
    args = parser.parse_args()

    counts = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    broken = collections.Counter()
    cost, version, runs_per_case = 0.0, "", set()
    for path in args.files:
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("partial") and not args.partial_ok:
            print(f"skipped {path.name}: the run was partial (cost ceiling or sign-in problem); "
                  f"--partial-ok uses the runs that finished")
            continue
        if data.get("partial"):
            full = max((len(r) for c in data.get("cases", []) for r in c["arms"].values()), default=0)
            for case in data.get("cases", []):
                for arm, runs in case["arms"].items():
                    if len(runs) < full:
                        print(f"SHORT {case['name']} ({arm}): {len(runs)} of {full} runs finished before the cost ceiling")
        cost += data.get("costUsd", 0)
        version = data.get("claudeVersion", version)
        for case in data.get("cases", []):
            parts = case["name"].split(".")
            if len(parts) < 3 or parts[1] not in ("fire", "quiet", "task"):
                continue
            skill, kind = parts[0], parts[1]
            all_runs = case["arms"].get("with", [])
            with_runs = [r for r in all_runs if not failed(r, kind)]
            broken[skill] += len(all_runs) - len(with_runs) + sum(1 for r in case["arms"].get("without", []) if failed(r, kind))
            runs_per_case.add((kind == "task", len(all_runs)))
            if not with_runs:
                continue
            case_passed = sum(1 for r in with_runs if r.get("passed")) * 2 > len(with_runs)  # majority of runs
            if kind == "fire":  # a fire case passes when the skill started
                counts[skill]["trigger"][0] += case_passed
                counts[skill]["trigger"][1] += 1
            elif kind == "quiet":  # a quiet case passes when the skill stayed quiet, so a failed one means it started
                counts[skill]["silence"][0] += not case_passed
                counts[skill]["silence"][1] += 1
            else:
                without, with_mean = mean(case["arms"].get("without", [])), mean(with_runs)
                if without is not None and with_mean is not None:
                    counts[skill]["benefit"][0] += with_mean > without
                    counts[skill]["benefit"][1] += 1
                    counts[skill]["worse"][0] += with_mean < without
    if not counts:
        print("nothing usable found in the given files")
        return 2

    target = args.root / "packs" / args.pack / "tests" / "results.json"
    results = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
    skipped = []
    for skill in sorted(set(counts) | set(broken)):
        if broken[skill]:
            skipped.append(f"{skill} ({broken[skill]} runs failed to run)")
            continue
        kinds = counts[skill]
        entry = results.get(skill, {})
        if kinds["trigger"][1]:
            entry["trigger"] = f"{kinds['trigger'][0]}/{kinds['trigger'][1]}"
        if kinds["silence"][1]:
            entry["silence"] = f"{kinds['silence'][0]}/{kinds['silence'][1]}"
        if kinds["benefit"][1]:
            entry["benefit"] = f"{kinds['benefit'][0]}/{kinds['benefit'][1]}"
            entry["worse"] = kinds["worse"][0]
        if args.smoke:
            entry["kind"] = "smoke"
        else:
            entry.pop("kind", None)
        trigger_runs = [n for is_task, n in runs_per_case if not is_task]
        task_runs = [n for is_task, n in runs_per_case if is_task]
        if kinds["trigger"][1] or kinds["silence"][1]:
            entry["runs"] = max(trigger_runs) if trigger_runs else 1
        if kinds["benefit"][1]:
            entry["benefit_runs"] = max(task_runs) if task_runs else 1
        entry["tested"] = datetime.date.today().isoformat()
        entry["with"] = f"Claude Code {version}"
        results[skill] = entry
        print(f"{skill}: " + ", ".join(f"{k} {v}" for k, v in entry.items()))
    for line in skipped:
        print(f"NOT RECORDED {line}: a usage limit, sign-in or API error stopped some runs; run this skill again")
    target.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {target.relative_to(args.root)} (usage in these files: about ${cost:.2f} at list price)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
