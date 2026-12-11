#!/usr/bin/env python3
"""Build directory/mstack-finder: a script-free edition of the mstack finder for Anthropic's plugin directory.

  build_directory_plugin.py          write the folder from skills.json
  build_directory_plugin.py --check  exit 1 if the folder is out of date (used in CI)

The directory accepts only Markdown, JSON, YAML and images from organisations that are not verified: no
scripts, hooks or agents, and under 500 KiB of non-image files. So this plugin holds one skill that reads a
slim skill map (JSON) with Claude's own file tools and tells the user which mstack skill fits. It points to
the README for installing the full packs, which carry the scripts. The icon in .claude-plugin/ is kept as is.
"""
import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "directory" / "mstack-finder"
LIMIT = 500 * 1024

SKILL = """---
name: mstack
description: "Finds which mstack skill or pack fits a task from a map of 223 agent skills in 45 packs, each of which runs a Python check on the user's own files and ends in pass, fail, not verified or blocked. Use when the user asks \\"is there a skill for this?\\", \\"which mstack skill checks X?\\", \\"what can mstack do?\\" or wants the list of packs. Not for doing the task itself: this names a skill and where to get it; it never runs one."
license: MIT
metadata:
  version: "{version}"
---

# mstack finder

Names the one mstack skill that fits a task, with the reason and the pack that holds it, or says that none fits.

## Done when

- The reply names at most one skill, why it fits, what it needs, its test results and the pack that holds it.
- Or it says that no mstack skill fits, which is a complete answer.
- Nothing was run.

## Steps

1. Read `references/skills.json` in this skill's folder. Each entry has the skill name, its pack, its description, what it needs and its measured tests. `packs` lists every pack with its status: "experimental" means some skills are untested or the field is regulated and its rule files are unverified.
2. Match the user's own words against the descriptions, including each "Not for" line. Pick at most one skill. If two fit, choose the closer "Use when" and mention the other in one clause.
3. Answer in this shape: the skill, one sentence on why, what it needs, its tests (say "not tested" plainly), the pack name, and that the pack is installed from the mstack marketplace as the README describes: {readme}
4. Stop. The full packs carry the scripts that give each verdict; this finder only points to them.

## Rules

- Never claim a skill ran or passed. This plugin holds no scripts.
- "No skill fits" is a good answer. Do not stretch a skill over a task it was not written for.
- Name at most three skills in any reply.
- Pack status "experimental" is said out loud when the named skill's pack has it.
"""

README = """# mstack finder

A small, script-free plugin that helps Claude pick the right skill from [mstack]({repo}), a library of {skills} agent
skills in {packs} packs. Each mstack skill runs a Python check on your own files and ends in pass, fail, not verified
or blocked, so the verdict comes from a script rather than the model.

This plugin only recommends. The skills themselves, with their scripts, are installed from the mstack marketplace;
see the install section of the [README]({repo}#install). Browse every skill at {site}.

MIT licence. Generated from `skills.json` by `tools/build_directory_plugin.py`; do not edit by hand.
"""


def render():
    data = json.loads((ROOT / "skills.json").read_text(encoding="utf-8"))
    version = data["version"]
    repo, site = "https://github.com/manjunani/mstack", "https://manjunani.github.io/mstack/"
    slim = {
        "version": version,
        "packs": [{"name": p["name"], "status": p.get("status", "stable"),
                   "description": p["description"].removeprefix("Experimental: "), "skills": p["skills"]}
                  for p in data["packs"]],
        "skills": [{"name": s["name"], "pack": s["pack"], "description": s["description"],
                    "needs": s.get("needs") or ["python3"],
                    "tests": s["tests"] if isinstance(s["tests"], str) else
                    {k: v for k, v in s["tests"].items() if k in ("trigger", "silence", "benefit", "worse")}}
                   for s in data["skills"]],
    }
    manifest = {
        "name": "mstack-finder",
        "version": version,
        "description": f"Finds the right skill among mstack's {len(data['skills'])} script-checked agent skills "
                       f"in {len(data['packs'])} packs and says where to get it. Script-free; recommends only.",
        "author": {"name": "manjunani", "url": "https://github.com/manjunani"},
        "homepage": site,
        "repository": repo,
        "license": "MIT",
        "keywords": ["agent-skills", "skills", "checks", "verification", "developer-tools"],
        "icon": ".claude-plugin/icon.png",
    }
    return {
        ".claude-plugin/plugin.json": json.dumps(manifest, indent=2) + "\n",
        "skills/mstack/SKILL.md": SKILL.format(version=version, readme=repo + "#install"),
        "skills/mstack/references/skills.json": json.dumps(slim, separators=(",", ":"), ensure_ascii=False) + "\n",
        "README.md": README.format(repo=repo, site=site, skills=len(data["skills"]), packs=len(data["packs"])),
        "LICENSE": (ROOT / "LICENSE").read_text(encoding="utf-8"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    files = render()
    size = sum(len(t.encode("utf-8")) for t in files.values())
    if size > LIMIT:
        print(f"RESULT fail: {size} bytes of text, over the directory's {LIMIT} limit")
        return 1
    stale = [p for p, t in files.items() if not (OUT / p).exists() or (OUT / p).read_text(encoding="utf-8") != t]
    if a.check:
        if stale:
            print("RESULT fail: directory/mstack-finder is out of date: " + ", ".join(stale)
                  + "; run python3 tools/build_directory_plugin.py")
            return 1
        print(f"RESULT pass: directory/mstack-finder matches skills.json ({size} bytes)")
        return 0
    for p, t in files.items():
        (OUT / p).parent.mkdir(parents=True, exist_ok=True)
        (OUT / p).write_text(t, encoding="utf-8")
    print(f"wrote directory/mstack-finder ({len(files)} files, {size} bytes of text)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
