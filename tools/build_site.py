#!/usr/bin/env python3
"""Build the agent-readable files and the static site from skills.json and each SKILL.md.

  build_site.py                 write llms-full.txt at the repository root
  build_site.py --check         exit 1 if llms-full.txt is out of date (used in CI)
  build_site.py --site <dir>    also write the GitHub Pages site into <dir> (a new or empty folder)

llms-full.txt is one plain-text file an agent can read in a single fetch: what mstack is, how to install
it, the four end states, then every pack and every skill with its description, "Done when" lines, needs,
path and measured test results. The site is plain HTML with schema.org data, one page per pack, plus
copies of skills.json, llms.txt and llms-full.txt, a sitemap and robots.txt. Standard library only.
"""
import argparse
import html
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
REPO = "https://github.com/manjunani/mstack"
SITE = "https://manjunani.github.io/mstack"
INTRO = (
    "mstack is a library of agent skills for Claude Code, Codex and other agents that read the Agent Skills "
    "format. Each skill is a folder with a SKILL.md (when to start, what to do) and a Python script that runs "
    "a real check on the user's own files, so the verdict comes from the script, not from the model's opinion. "
    "Skills are grouped into small packs, one per domain; install only the pack the work needs. MIT licence."
)
STATES = [
    ("pass", "the script checked the input and found no problem (exit 0)"),
    ("fail", "the script found problems and lists each one with where it is (exit 1)"),
    ("not verified", "some of the input could not be checked; the script says what and why (exit 2)"),
    ("blocked", "the check could not run, for example a missing file or tool; the script says what is needed (exit 2)"),
]


def load():
    data = json.loads((ROOT / "skills.json").read_text())
    packs = data["packs"]
    skills = {s["name"] + "@" + s["pack"]: s for s in data["skills"]}
    return data, packs, skills


def done_when(path):
    """The bullet lines under '## Done when' in a SKILL.md, joined into plain sentences."""
    text = (ROOT / path / "SKILL.md").read_text()
    m = re.search(r"^## Done when\s*\n(.*?)(?=^## )", text, re.S | re.M)
    if not m:
        return []
    lines, cur = [], ""
    for raw in m.group(1).splitlines():
        line = raw.strip()
        if line.startswith(("- ", "* ")) or re.match(r"^\d+\. ", line):
            if cur:
                lines.append(cur)
            cur = re.sub(r"^(?:[-*]|\d+\.)\s+", "", line)
        elif line and cur:
            cur += " " + line
        elif line and not cur:
            cur = line
    if cur:
        lines.append(cur)
    return lines


def tests_line(t):
    if not t or isinstance(t, str):
        return t or "not tested"
    parts = []
    if "trigger" in t:
        parts.append(f"started on {t['trigger']} fitting requests")
    if "silence" in t:
        parts.append(f"on {t['silence']} near misses")
    if "benefit" in t:
        parts.append(f"better with the skill on {t['benefit']} tasks")
    if "tested" in t:
        parts.append(f"tested {t['tested']}")
    return ", ".join(parts) or "not tested"


def llms_full(data, packs, skills):
    out = [f"# mstack {data['version']}", "", f"> {INTRO}", "",
           f"Repository: {REPO}", f"Site: {SITE}",
           f"Skill map (JSON): https://raw.githubusercontent.com/manjunani/mstack/main/skills.json", "",
           "## Install", "",
           "Claude Code:", "", "    /plugin marketplace add manjunani/mstack",
           "    /plugin install mstack-core@mstack", "    /plugin install mstack-<pack>@mstack", "",
           "Codex and other agents that read Agent Skills folders (clone the repository first):", "",
           "    python3 tools/install_skills.py --agent codex --packs core <pack>",
           "    python3 tools/install_skills.py --agent project --packs core <pack>   # into ./.agents/skills", "",
           "## How a skill ends", "", "Every skill ends in exactly one of four states, printed on the script's last line:", ""]
    out += [f"- {name}: {what}" for name, what in STATES]
    out += ["", "## How to choose a skill", "",
            "Match the user's request against each skill's description. The description says what the skill "
            "checks, when to use it, and which skill to use instead ('Not for'). Skills need python3 unless "
            "'Needs' says more. Rules and limits ship as dated example files marked unverified; the user's "
            "own rule files take their place.", "", f"## Packs ({len(packs)})", ""]
    for p in packs:
        out.append(f"- {p['name']}: {p['description']} Install: {p['install']}")
    for p in packs:
        out += ["", f"## {p['name']}", "", p["description"], "", f"Install: {p['install']}", ""]
        for name in p["skills"]:
            s = skills[name + "@" + p["name"]]
            out += [f"### {name}", "", s["description"], ""]
            dw = done_when(s["path"])
            if dw:
                out.append("Done when:")
                out += [f"- {d}" for d in dw]
                out.append("")
            needs = ", ".join(s.get("needs") or []) or "python3"
            out += [f"Needs: {needs}", f"Path: {s['path']}", f"Tests: {tests_line(s.get('tests'))}", ""]
    return "\n".join(out).rstrip() + "\n"


CSS = """body{font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif;color:#18181B;background:#FAFAFA;margin:0}
main{max-width:920px;margin:0 auto;padding:32px 20px 64px}a{color:#2563EB}h1{font-size:30px;margin:0 0 8px}
h2{margin-top:36px;font-size:22px}h3{margin:24px 0 4px;font-size:17px}code,pre{font:14px ui-monospace,Menlo,monospace}
pre{background:#fff;border:1px solid #D4D4D8;border-radius:8px;padding:12px;overflow:auto}
.card{background:#fff;border:1px solid #D4D4D8;border-radius:10px;padding:14px 16px;margin:10px 0}
.muted{color:#52525B;font-size:14px}table{border-collapse:collapse;width:100%;background:#fff}
td,th{border:1px solid #E4E4E7;padding:8px;text-align:left;vertical-align:top}th{background:#F4F4F5}
nav{font-size:14px;margin-bottom:20px}"""


def page(title, desc, body, url, ld):
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title><meta name="description" content="{html.escape(desc)}">
<link rel="canonical" href="{url}"><link rel="alternate" type="text/plain" title="llms.txt" href="{SITE}/llms.txt">
<style>{CSS}</style>
<script type="application/ld+json">{json.dumps(ld)}</script></head>
<body><main>{body}</main></body></html>
"""


def site(out, data, packs, skills, full_text):
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        sys.exit(f"blocked: {out} is not empty")
    e = html.escape
    software = {"@context": "https://schema.org", "@type": "SoftwareSourceCode", "name": "mstack",
                "description": INTRO, "codeRepository": REPO, "license": "https://opensource.org/licenses/MIT",
                "programmingLanguage": "Python", "version": data["version"], "url": SITE + "/",
                "keywords": "agent skills, Claude Code plugin, Claude skills, Codex skills, AI agents, checks"}
    rows = "".join(f'<tr><td><a href="packs/{p["name"].removeprefix("mstack-")}.html">{e(p["name"])}</a></td>'
                   f'<td>{len(p["skills"])}</td><td>{e(p["description"])}</td></tr>' for p in packs)
    states = "".join(f"<li><b>{e(n)}</b>: {e(w)}</li>" for n, w in STATES)
    body = (f"<h1>mstack</h1><p>{e(INTRO)}</p>"
            f'<p class="muted">Version {e(data["version"])} · {len(data["skills"])} skills in {len(packs)} packs · '
            f'<a href="{REPO}">GitHub</a> · <a href="skills.json">skills.json</a> · <a href="llms.txt">llms.txt</a> · '
            f'<a href="llms-full.txt">llms-full.txt</a></p>'
            "<h2>Install</h2><pre>/plugin marketplace add manjunani/mstack\n/plugin install mstack-core@mstack\n"
            "/plugin install mstack-&lt;pack&gt;@mstack</pre>"
            "<p>Codex and other agents: <code>python3 tools/install_skills.py --agent codex --packs core &lt;pack&gt;</code></p>"
            f"<h2>Four end states</h2><ul>{states}</ul>"
            f"<h2>Packs</h2><table><tr><th>Pack</th><th>Skills</th><th>What it checks</th></tr>{rows}</table>")
    (out / "index.html").write_text(page("mstack: agent skills that run real checks", INTRO, body, SITE + "/", software))
    (out / "packs").mkdir()
    urls = [SITE + "/"]
    for p in packs:
        short = p["name"].removeprefix("mstack-")
        items = []
        for name in p["skills"]:
            s = skills[name + "@" + p["name"]]
            dw = "".join(f"<li>{e(d)}</li>" for d in done_when(s["path"]))
            items.append(f'<div class="card" id="{e(name)}"><h3>{e(name)}</h3><p>{e(s["description"])}</p>'
                         + (f"<p><b>Done when</b></p><ul>{dw}</ul>" if dw else "")
                         + f'<p class="muted">Needs: {e(", ".join(s.get("needs") or []) or "python3")} · '
                         f'Tests: {e(tests_line(s.get("tests")))} · <a href="{REPO}/tree/main/{s["path"]}">source</a></p></div>')
        ld = {"@context": "https://schema.org", "@type": "SoftwareSourceCode", "name": p["name"],
              "description": p["description"], "codeRepository": f"{REPO}/tree/main/packs/{short}",
              "isPartOf": {"@type": "SoftwareSourceCode", "name": "mstack", "codeRepository": REPO},
              "license": "https://opensource.org/licenses/MIT", "version": p["version"]}
        body = (f'<nav><a href="../index.html">mstack</a> / {e(p["name"])}</nav><h1>{e(p["name"])}</h1>'
                f'<p>{e(p["description"])}</p><pre>{e(p["install"])}</pre>' + "".join(items))
        url = f"{SITE}/packs/{short}.html"
        (out / "packs" / f"{short}.html").write_text(page(f"{p['name']} · mstack", p["description"], body, url, ld))
        urls.append(url)
    for name in ("skills.json", "llms.txt"):
        (out / name).write_bytes((ROOT / name).read_bytes())
    (out / "llms-full.txt").write_text(full_text)
    (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n")
    (out / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                                     '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                     + "".join(f"  <url><loc>{u}</loc></url>\n" for u in urls) + "</urlset>\n")
    (out / ".nojekyll").write_text("")
    return len(urls)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--site")
    a = ap.parse_args()
    data, packs, skills = load()
    text = llms_full(data, packs, skills)
    target = ROOT / "llms-full.txt"
    if a.check:
        if not target.exists() or target.read_text() != text:
            print("RESULT fail: llms-full.txt is out of date; run python3 tools/build_site.py")
            return 1
        print("RESULT pass: llms-full.txt matches skills.json")
        return 0
    target.write_text(text)
    print(f"wrote llms-full.txt ({len(text.splitlines())} lines)")
    if a.site:
        n = site(pathlib.Path(a.site), data, packs, skills, text)
        print(f"wrote site to {a.site} ({n} pages)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
