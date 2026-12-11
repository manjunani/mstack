#!/usr/bin/env python3
"""Recount every pack's benefit from the eval results saved on this machine, with the fair score.

  rescore_benefit.py [--dry-run] [PACK ...]

Reads packs/<pack>/evals/results/*/aggregate-result.json (local, git-ignored), keeps the newest finished
run of each task case, and scores both arms with record_results.fair_score: graders that only a run with
the skill can pass ('ran-script', 'end-state', with-only graders) are left out. Writes 'benefit'
(better/total) and 'worse' into tests/results.json and leaves every other field alone. A skill whose
saved results are missing keeps its old figure and is listed. Exit 0 = done, 2 = no saved results.
"""
import argparse
import collections
import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import common  # noqa: E402
from record_results import failed, mean  # noqa: E402


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("packs", nargs="*")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    root = common.ROOT
    packs = a.packs or sorted(p.name for p in (root / "packs").iterdir() if (p / "skills").is_dir())
    totals = collections.Counter()
    found_any = False
    for pack in packs:
        latest = {}
        for f in sorted((root / "packs" / pack / "evals" / "results").glob("*/aggregate-result.json")):
            data = json.loads(f.read_text(encoding="utf-8"))
            for case in data.get("cases", []):
                parts = case["name"].split(".")
                if len(parts) < 3 or parts[1] != "task":
                    continue
                arms = case.get("arms", {})
                runs = arms.get("with", []) + arms.get("without", [])
                if not arms.get("without") or any(failed(r) for r in runs):
                    continue
                stamp = data.get("startedAt", "")
                if case["name"] not in latest or stamp >= latest[case["name"]][0]:
                    latest[case["name"]] = (stamp, case)
        counts = collections.defaultdict(collections.Counter)
        for _, case in latest.values():
            w, wo = mean(case["arms"]["with"]), mean(case["arms"]["without"])
            if w is None or wo is None:
                continue
            skill = case["name"].split(".")[0]
            counts[skill]["total"] += 1
            counts[skill]["better" if w > wo else "worse" if w < wo else "same"] += 1
        target = root / "packs" / pack / "tests" / "results.json"
        results = json.loads(target.read_text(encoding="utf-8")) if target.exists() else {}
        skills = sorted(p.name for p in (root / "packs" / pack / "skills").iterdir() if p.is_dir())
        missing = [s for s in skills if "benefit" in results.get(s, {}) and s not in counts]
        for skill, c in counts.items():
            found_any = True
            entry = results.setdefault(skill, {})
            old = entry.get("benefit")
            entry["benefit"] = f"{c['better']}/{c['total']}"
            entry["worse"] = c["worse"]
            for k in ("better", "same", "worse", "total"):
                totals[k] += c[k]
            if old != entry["benefit"]:
                print(f"{pack}/{skill}: benefit {old} -> {entry['benefit']}, worse {c['worse']}")
        for s in missing:
            print(f"{pack}/{s}: no saved task results here, kept {results[s]['benefit']}")
        if counts and not a.dry_run:
            target.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    if not found_any:
        print("no saved task results found")
        return 2
    print(f"TOTAL better {totals['better']}, same {totals['same']}, worse {totals['worse']} of {totals['total']} tasks")
    return 0


if __name__ == "__main__":
    sys.exit(main())
