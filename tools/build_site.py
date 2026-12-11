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
        out += ["", f"## {p['name']}", "", p["description"], "", f"Status: {p.get('status', 'stable')}",
                f"Install: {p['install']}", ""]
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


# ---------------------------------------------------------------------------------------------------------
# Static site. Plain HTML and CSS with a little vanilla JavaScript (search and copy buttons). Every piece of
# text that comes from skills.json or a SKILL.md goes through html.escape (e) before it reaches the page.
# ---------------------------------------------------------------------------------------------------------

TAGLINE = ("Agent skills for Claude Code, Codex and other agents, where a Python script runs a real check "
           "on your own files and gives the verdict, not the model's opinion.")
GROUPS = [
    ("stack", "The stack", "Start here: core is the daily flow every install begins with, dev carries a change "
     "from plan to release.", ["core", "dev"]),
    ("addons", "Add-on packs", "Optional packs by kind of work. Install only the ones the work needs.",
     ["design", "data", "ops", "web", "apps", "test", "writing", "media", "product", "growth", "3d", "xr", "ai",
      "lean"]),
    ("company", "Company packs", "Checks for running a company, by arithmetic and rule.",
     ["money", "sales", "support", "legal", "people", "company"]),
    ("industry", "Industry packs", "Checks for specialist and regulated fields. Experimental packs ship rule "
     "files as dated examples marked unverified; use your own rules in their place.", None),
]
STATE_TONE = {"pass": "good", "fail": "bad", "not verified": "warn", "blocked": "neutral"}
EXPERIMENTAL_NOTE = ("Some skills in this pack are not tested yet, or its rule files are dated "
                     "examples marked unverified. Check the results against your own rules.")
FONT = '"Geist",ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,"Helvetica Neue",Arial,sans-serif'
MONO = '"Geist Mono",ui-monospace,SFMono-Regular,Menlo,Consolas,"Liberation Mono",monospace'

CSS = """
:root{--bg:#F4F4F5;--card:#FFFFFF;--line:#D4D4D8;--div:#E4E4E7;--text:#18181B;--muted:#52525B;
--accent:#2563EB;--accent-soft:#EFF4FF;--good:#15803D;--good-soft:#ECFDF3;--warn:#A16207;--warn-soft:#FEF9E7;
--bad:#B91C1C;--bad-soft:#FEF2F2;--code:#FAFAFA;--shadow:0 1px 2px rgba(24,24,27,.05);
--font:FONT;--mono:MONO;color-scheme:light}
@media (prefers-color-scheme:dark){:root{--bg:#0B0B0D;--card:#141417;--line:#33333A;--div:#26262B;--text:#F4F4F5;
--muted:#A1A1AA;--accent:#60A5FA;--accent-soft:#16213A;--good:#4ADE80;--good-soft:#0F2418;--warn:#FACC15;
--warn-soft:#2A2310;--bad:#F87171;--bad-soft:#2A1414;--code:#0F0F12;--shadow:none;color-scheme:dark}}
*,*::before,*::after{box-sizing:border-box}
html{-webkit-text-size-adjust:100%;scroll-padding-top:16px}
body{margin:0;background:var(--bg);color:var(--text);font:15px/1.6 var(--font);-webkit-font-smoothing:antialiased}
a{color:var(--accent);text-decoration-thickness:1px;text-underline-offset:2px}
a:hover{text-decoration-thickness:2px}
:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:4px}
code,pre,kbd,.mono{font-family:var(--mono);font-size:13px}
h1,h2,h3{line-height:1.25;letter-spacing:-.01em;margin:0}
p{margin:0}
.skip{position:absolute;left:-999px;top:8px;background:var(--card);padding:8px 12px;border:1px solid var(--line);
border-radius:8px;z-index:10}.skip:focus{left:8px}
.wrap{max-width:1120px;margin:0 auto;padding:0 20px}
.top{background:var(--card);border-bottom:1px solid var(--line)}
.top .wrap{display:flex;align-items:center;gap:16px;min-height:56px;flex-wrap:wrap}
.brand{font-weight:650;font-size:16px;color:var(--text);text-decoration:none;display:flex;align-items:center;gap:8px}
.brand .dot{width:10px;height:10px;border-radius:3px;background:var(--accent)}
.top nav{margin-left:auto;display:flex;gap:18px;font-size:14px}
.top nav a{color:var(--muted);text-decoration:none}.top nav a:hover{color:var(--text)}
.pill{display:inline-flex;align-items:center;font:500 12px/1 var(--mono);padding:4px 7px;border-radius:999px;
border:1px solid var(--line);color:var(--muted);background:var(--bg)}
main{padding:40px 0 72px}
.hero{display:grid;gap:28px;grid-template-columns:minmax(0,1.25fr) minmax(0,1fr);align-items:start}
.hero h1{font-size:40px;font-weight:700;letter-spacing:-.025em}
.lede{font-size:18px;color:var(--text);margin-top:12px;max-width:40em}
.sub{color:var(--muted);margin-top:12px;max-width:44em}
.stats{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.stat{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px;box-shadow:var(--shadow)}
.stat b{display:block;font:600 26px/1.1 var(--mono);font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.stat span{color:var(--muted);font-size:13px}
.states{margin-top:24px}
.states h2,.label{font-size:12px;font-weight:600;letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.chips{list-style:none;padding:0;margin:10px 0 0;display:flex;flex-wrap:wrap;gap:8px}
.chip{display:inline-flex;align-items:center;gap:6px;font-size:13px;padding:4px 10px 4px 8px;border-radius:999px;
border:1px solid var(--line);background:var(--card);cursor:help}
.chip::before{content:"";width:7px;height:7px;border-radius:50%;background:currentColor}
.chip.good{color:var(--good)}.chip.bad{color:var(--bad)}.chip.warn{color:var(--warn)}.chip.neutral{color:var(--muted)}
.chip span{color:var(--text)}
.states p{font-size:13px;color:var(--muted);margin-top:8px}
.panel{background:var(--card);border:1px solid var(--line);border-radius:12px;box-shadow:var(--shadow)}
.install{margin-top:36px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.install .panel{padding:16px}
.install h2{font-size:15px;font-weight:600}
.install p{color:var(--muted);font-size:13px;margin-top:2px}
.code{margin-top:12px;border:1px solid var(--div);border-radius:8px;background:var(--code);overflow:hidden}
.code .bar{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:6px 8px 6px 12px;
border-bottom:1px solid var(--div);font-size:12px;color:var(--muted)}
.code pre{margin:0;padding:12px 14px;overflow-x:auto;line-height:1.7;white-space:pre}
.copy{font:500 12px/1 var(--font);padding:6px 10px;border-radius:6px;
border:1px solid var(--line);background:var(--card);color:var(--text);cursor:pointer}
.copy:hover{border-color:var(--accent);color:var(--accent)}
.copy[data-done]{color:var(--good);border-color:var(--good)}
.search{margin-top:40px}
.search label{display:block}
.field{position:relative;margin-top:8px}
.field svg{position:absolute;left:12px;top:50%;transform:translateY(-50%);color:var(--muted)}
.field input{width:100%;font:15px/1.4 var(--font);color:var(--text);background:var(--card);border:1px solid var(--line);
border-radius:10px;padding:11px 44px 11px 38px;box-shadow:var(--shadow)}
.field input::placeholder{color:var(--muted)}
.field input:focus{outline:2px solid var(--accent);outline-offset:1px;border-color:var(--accent)}
.field input:focus~kbd{display:none}
.field kbd{position:absolute;right:10px;top:50%;transform:translateY(-50%);border:1px solid var(--line);
border-radius:5px;padding:1px 6px;color:var(--muted);background:var(--bg);font-size:12px}
.count{color:var(--muted);font-size:13px;margin-top:8px}.count:empty{display:none}
.results{list-style:none;padding:0;margin:8px 0 0;display:grid;gap:8px}
.results a{display:block;background:var(--card);border:1px solid var(--line);border-radius:10px;padding:12px 14px;
text-decoration:none;color:var(--text)}
.results a:hover{border-color:var(--accent)}
.results .rh{display:flex;align-items:baseline;gap:8px;flex-wrap:wrap}
.results .rn{font:600 14px var(--mono);color:var(--accent)}
.results .rk{font-size:12px;color:var(--muted)}
.results .rd{font-size:14px;color:var(--muted);margin-top:4px}
.group{margin-top:48px}
.group>header{display:flex;align-items:baseline;gap:10px;flex-wrap:wrap;border-bottom:1px solid var(--div);
padding-bottom:10px}
.group h2{font-size:22px;font-weight:650}
.group>header .n{font:500 13px var(--mono);color:var(--muted)}
.group>header p{flex-basis:100%;color:var(--muted);font-size:14px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px;margin-top:16px}
.pack{display:flex;flex-direction:column;gap:8px;padding:16px;text-decoration:none;color:var(--text);
transition:border-color .15s,transform .15s}
.pack:hover{border-color:var(--accent)}
.pack .ph{display:flex;align-items:center;justify-content:space-between;gap:8px}
.pack h3{font:600 15px var(--mono);color:var(--text)}
.pack p{font-size:14px;color:var(--muted);flex:1}
.pack .pf{display:flex;justify-content:space-between;align-items:center;border-top:1px solid var(--div);padding-top:10px;
font-size:13px;color:var(--muted)}
.pack .pf .go{color:var(--accent);font-weight:500}
.badge{display:inline-flex;align-items:center;gap:5px;font:600 11px/1 var(--font);letter-spacing:.02em;
padding:4px 8px;border-radius:999px;border:1px solid;white-space:nowrap}
.badge.stable{color:var(--good);background:var(--good-soft);border-color:color-mix(in srgb,var(--good) 30%,transparent)}
.badge.experimental{color:var(--warn);background:var(--warn-soft);border-color:color-mix(in srgb,var(--warn) 35%,transparent)}
.crumbs{font-size:14px;color:var(--muted)}
.crumbs ol{list-style:none;padding:0;margin:0;display:flex;gap:6px;flex-wrap:wrap}
.crumbs li+li::before{content:"/";margin-right:6px;color:var(--line)}
.crumbs a{color:var(--muted)}.crumbs [aria-current]{color:var(--text)}
.phead{margin-top:16px;display:grid;gap:12px}
.phead .t{display:flex;align-items:center;gap:12px;flex-wrap:wrap}
.phead h1{font:700 32px/1.2 var(--mono);letter-spacing:-.02em}
.meta{display:flex;gap:14px;flex-wrap:wrap;color:var(--muted);font-size:13px}
.meta b{color:var(--text);font-weight:600;font-variant-numeric:tabular-nums}
.note{margin-top:4px;padding:10px 14px;border-radius:8px;border:1px solid color-mix(in srgb,var(--warn) 35%,transparent);
background:var(--warn-soft);color:var(--text);font-size:14px}
.note b{color:var(--warn)}
.toc{margin-top:24px}
.toc ul{list-style:none;padding:0;margin:8px 0 0;display:flex;flex-wrap:wrap;gap:6px}
.toc a{display:inline-block;font:13px var(--mono);padding:4px 10px;border:1px solid var(--line);border-radius:999px;
background:var(--card);text-decoration:none}
.toc a:hover{border-color:var(--accent)}
.skills{display:grid;gap:14px;margin-top:28px}
.skill{padding:0;overflow:hidden}
.skill .sb{padding:18px 20px}
.skill h2{font:600 17px var(--mono);display:flex;align-items:center;gap:8px}
.skill h2 a.anchor{color:var(--line);text-decoration:none;font-weight:400}
.skill h2 a.anchor:hover,.skill h2 a.anchor:focus-visible{color:var(--accent)}
.skill .d{margin-top:8px;color:var(--text);max-width:72em}
details{margin-top:14px;border:1px solid var(--div);border-radius:8px;background:var(--code)}
summary{cursor:pointer;padding:9px 12px;font-size:14px;font-weight:600;list-style-position:inside}
summary .n{font:500 12px var(--mono);color:var(--muted);margin-left:4px}
details ul{margin:0;padding:4px 14px 12px 32px;font-size:14px;color:var(--text)}
details li+li{margin-top:6px}
.sf{display:flex;flex-wrap:wrap;align-items:center;gap:10px 18px;padding:12px 20px;border-top:1px solid var(--div);
background:color-mix(in srgb,var(--bg) 55%,var(--card));font-size:13px}
.needs{display:flex;flex-wrap:wrap;gap:6px;align-items:center}
.needs code{padding:2px 7px;border-radius:5px;border:1px solid var(--div);background:var(--card)}
.tests{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:6px}
.tests li{display:inline-flex;align-items:baseline;gap:6px;padding:2px 8px;border-radius:6px;border:1px solid var(--div);
background:var(--card);color:var(--muted)}
.tests b{font:600 12px var(--mono);font-variant-numeric:tabular-nums;color:var(--text)}
.tests .good b{color:var(--good)}.tests .warn b,.tests li.warn{color:var(--warn)}
.tests .na{border-color:color-mix(in srgb,var(--warn) 35%,transparent);background:var(--warn-soft);color:var(--warn);font-weight:600}
.sf .src{margin-left:auto;white-space:nowrap}
.sf .label{font-size:11px}
footer{border-top:1px solid var(--line);background:var(--card);font-size:14px;color:var(--muted)}
footer .wrap{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:center;padding-top:24px;padding-bottom:32px}
footer nav{display:flex;flex-wrap:wrap;gap:8px 18px}
footer nav a{color:var(--muted)}footer nav a:hover{color:var(--accent)}
[hidden]{display:none!important}
@media (max-width:860px){.hero,.install{grid-template-columns:minmax(0,1fr)}}
@media (max-width:560px){main{padding:28px 0 56px}.hero h1{font-size:32px}.lede{font-size:16px}
.top nav{gap:14px}.top nav .wide{display:none}.phead h1{font-size:24px}.grid{grid-template-columns:minmax(0,1fr)}
.skill .sb{padding:16px}.sf{padding:12px 16px}.sf .src{margin-left:0}}
@media (prefers-reduced-motion:reduce){*{transition:none!important;scroll-behavior:auto!important}}
""".replace("FONT", FONT).replace("MONO", MONO).strip()

COPY_JS = """document.querySelectorAll('button.copy').forEach(function(b){b.hidden=false;b.addEventListener('click',function(){
var t=document.getElementById(b.getAttribute('data-target')).innerText;function ok(){b.textContent='Copied';b.setAttribute('data-done','');
setTimeout(function(){b.textContent='Copy';b.removeAttribute('data-done')},1600)}
if(navigator.clipboard&&window.isSecureContext){navigator.clipboard.writeText(t).then(ok,fb)}else{fb()}
function fb(){var a=document.createElement('textarea');a.value=t;a.setAttribute('readonly','');a.style.position='fixed';a.style.opacity='0';
document.body.appendChild(a);a.select();try{document.execCommand('copy');ok()}catch(e){}document.body.removeChild(a)}})});"""

SEARCH_JS = """(function(){var box=document.getElementById('search');if(!box)return;box.hidden=false;
var data=JSON.parse(document.getElementById('search-data').textContent),q=document.getElementById('q'),
out=document.getElementById('results'),count=document.getElementById('count'),groups=document.getElementById('packs');
data.forEach(function(r){r.h=(r.n+' '+(r.p||'')+' '+r.d).toLowerCase()});
function el(t,c,x){var n=document.createElement(t);if(c)n.className=c;if(x)n.textContent=x;return n}
function run(){var v=q.value.trim().toLowerCase();out.textContent='';if(!v){groups.hidden=false;count.textContent='';return}
groups.hidden=true;var terms=v.split(/\\s+/),hits=data.filter(function(r){return terms.every(function(t){return r.h.indexOf(t)>-1})});
hits.sort(function(a,b){var an=a.n.toLowerCase().indexOf(v)>-1,bn=b.n.toLowerCase().indexOf(v)>-1;
return (bn-an)||(a.k==='pack'?-1:0)-(b.k==='pack'?-1:0)});
var packs=hits.filter(function(r){return r.k==='pack'}).length;
count.textContent=hits.length?(hits.length-packs)+' skills and '+packs+' packs match':'Nothing matches. Try a shorter word.';
hits.slice(0,60).forEach(function(r){var li=el('li'),a=el('a');a.href=r.u;var h=el('div','rh');h.appendChild(el('span','rn',r.n));
h.appendChild(el('span','rk',r.k==='pack'?'pack':'skill in '+r.p));if(r.s==='experimental'){h.appendChild(el('span','badge experimental','Experimental'))}
a.appendChild(h);a.appendChild(el('div','rd',r.d));li.appendChild(a);out.appendChild(li)})}
q.addEventListener('input',run);if(q.value)run();
document.addEventListener('keydown',function(ev){if(ev.key==='/'&&document.activeElement!==q&&!/input|textarea/i.test(document.activeElement.tagName)){ev.preventDefault();q.focus()}
else if(ev.key==='Escape'&&document.activeElement===q){q.value='';run()}})})();"""


def short_name(pack):
    return pack["name"].removeprefix("mstack-")


def plain_desc(text):
    """A pack description without the 'Experimental: ' prefix; the badge carries that instead."""
    return re.sub(r"^Experimental:\s*", "", text)


def safe_json(obj):
    """JSON that is safe inside a <script> element: no '<', '>' or '&' can end it or start markup."""
    return json.dumps(obj, ensure_ascii=False).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def badge(status):
    status = status if status in ("stable", "experimental") else "stable"
    title = ("Every skill tested and no unverified rule files" if status == "stable"
             else "Some skills untested, or rule files are unverified examples")
    return f'<span class="badge {status}" title="{title}">{status.capitalize()}</span>'


def copy_block(block_id, text, label):
    return (f'<div class="code"><div class="bar"><span>{html.escape(label)}</span>'
            f'<button type="button" class="copy" data-target="{block_id}" hidden '
            f'aria-label="Copy {html.escape(label)} commands">Copy</button></div>'
            f'<pre id="{block_id}"><code>{html.escape(text)}</code></pre></div>')


def ratio(value):
    """'8/10' -> (8, 10); anything else -> None."""
    m = re.fullmatch(r"\s*(\d+)\s*/\s*(\d+)\s*", str(value))
    return (int(m.group(1)), int(m.group(2))) if m else None


def test_strip(t):
    e = html.escape
    if not isinstance(t, dict) or not t:
        return '<ul class="tests" aria-label="Test results"><li class="na">Not tested</li></ul>'
    items = []
    if "trigger" in t:
        r = ratio(t["trigger"])
        tone = "good" if r and r[1] and r[0] / r[1] >= 0.8 else "warn"
        items.append(f'<li class="{tone}" title="Fitting requests that started the skill">Trigger <b>{e(str(t["trigger"]))}</b></li>')
    if "silence" in t:
        r = ratio(t["silence"])
        tone = "good" if r and r[0] == 0 else "warn"
        items.append(f'<li class="{tone}" title="Near-miss requests that wrongly started the skill">Near misses <b>{e(str(t["silence"]))}</b></li>')
    if "benefit" in t:
        items.append(f'<li title="Tasks done better with the skill than without">Benefit <b>{e(str(t["benefit"]))}</b></li>')
    worse = t.get("worse")
    if isinstance(worse, int) and worse > 0:
        items.append(f'<li class="warn" title="Tasks done worse with the skill">Worse <b>{worse}</b></li>')
    if "tested" in t:
        items.append(f'<li title="Date of the last test run">Tested <b>{e(str(t["tested"]))}</b></li>')
    return '<ul class="tests" aria-label="Test results">' + "".join(items) + "</ul>"


def page(title, desc, body, url, ld, root="", scripts=""):
    e = html.escape
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(title)}</title><meta name="description" content="{e(desc)}">
<meta name="color-scheme" content="light dark"><meta name="theme-color" content="#F4F4F5">
<meta property="og:type" content="website"><meta property="og:title" content="{e(title)}">
<meta property="og:description" content="{e(desc)}"><meta property="og:url" content="{url}">
<link rel="canonical" href="{url}"><link rel="alternate" type="text/plain" title="llms.txt" href="{SITE}/llms.txt">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 16 16'%3E%3Crect width='16' height='16' rx='4' fill='%232563EB'/%3E%3C/svg%3E">
<style>{CSS}</style>
<script type="application/ld+json">{safe_json(ld)}</script></head>
<body><a class="skip" href="#main">Skip to content</a>
<header class="top"><div class="wrap"><a class="brand" href="{root}index.html"><span class="dot" aria-hidden="true"></span>mstack</a>
<nav aria-label="Site"><a href="{root}index.html#packs">Packs</a><a href="{root}index.html#install">Install</a>
<a class="wide" href="{root}llms.txt">llms.txt</a><a href="{REPO}">GitHub</a></nav></div></header>
<main id="main"><div class="wrap">{body}</div></main>
<footer><div class="wrap"><span>mstack · MIT licence</span><nav aria-label="Footer">
<a href="{REPO}">GitHub repository</a><a href="{root}skills.json">skills.json</a><a href="{root}llms.txt">llms.txt</a>
<a href="{root}llms-full.txt">llms-full.txt</a><a href="{REPO}/blob/main/LICENSE">MIT licence</a></nav></div></footer>
<script>{COPY_JS}{scripts}</script>
</body></html>
"""


def group_packs(packs):
    by_short = {short_name(p): p for p in packs}
    used, out = set(), []
    for gid, title, blurb, names in GROUPS:
        if names is None:
            members = [p for p in packs if short_name(p) not in used]
        else:
            members = [by_short[n] for n in names if n in by_short]
        used.update(short_name(p) for p in members)
        if members:
            out.append((gid, title, blurb, members))
    return out


def index_body(data, packs, skills):
    e = html.escape
    tested = sum(1 for s in data["skills"] if isinstance(s.get("tests"), dict))
    stats = [(len(data["skills"]), "skills"), (len(packs), "packs"), (tested, "skills tested"),
             (data["version"], "current version")]
    stat_html = "".join(f'<div class="stat"><b>{e(str(v))}</b><span>{e(k)}</span></div>' for v, k in stats)
    chips = "".join(f'<li class="chip {STATE_TONE[n]}" title="{e(w)}"><span>{e(n)}</span></li>' for n, w in STATES)
    hero = (f'<section class="hero" aria-labelledby="title"><div><h1 id="title">mstack</h1>'
            f'<p class="lede">{e(TAGLINE)}</p><p class="sub">Skills are grouped into small packs, one per domain; '
            f'install only the pack the work needs. Each skill is a folder with a SKILL.md and a script.</p>'
            f'<div class="states"><h2>How every skill ends</h2><ul class="chips">{chips}</ul>'
            f'<p>The script prints exactly one of these four states on its last line.</p></div></div>'
            f'<div class="stats" role="list" aria-label="Key numbers">'
            + stat_html.replace('<div class="stat">', '<div class="stat" role="listitem">') + "</div></section>")
    claude = ("/plugin marketplace add manjunani/mstack\n/plugin install mstack-core@mstack\n"
              "/plugin install mstack-<pack>@mstack")
    codex = ("git clone https://github.com/manjunani/mstack\ncd mstack\n"
             "python3 tools/install_skills.py --agent codex --packs core <pack>")
    install = (f'<section class="install" id="install" aria-label="Install">'
               f'<div class="panel"><h2>Claude Code</h2><p>Add the marketplace, then core and any pack.</p>'
               f'{copy_block("install-claude", claude, "In Claude Code")}</div>'
               f'<div class="panel"><h2>Codex and other agents</h2><p>Copies skill folders where the agent reads them; '
               f'<code>--agent project</code> installs into <code>./.agents/skills</code>.</p>'
               f'{copy_block("install-codex", codex, "In a terminal")}</div></section>')
    search = ('<section class="search" id="search" hidden aria-label="Search skills">'
              '<label for="q" class="label">Search skills and packs</label><div class="field">'
              '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true"><circle cx="7" cy="7" r="5" '
              'stroke="currentColor" stroke-width="1.6"/><path d="m11 11 3.5 3.5" stroke="currentColor" stroke-width="1.6" '
              'stroke-linecap="round"/></svg><input id="q" type="search" autocomplete="off" spellcheck="false" '
              'placeholder="Try: accessibility, invoice, flaky test, GTIN" aria-describedby="count">'
              '<kbd aria-hidden="true">/</kbd></div><p class="count" id="count" aria-live="polite"></p>'
              '<ul class="results" id="results"></ul></section>')
    sections = []
    for gid, title, blurb, members in group_packs(packs):
        cards = []
        for p in members:
            n = len(p["skills"])
            cards.append(f'<a class="panel pack" href="packs/{e(short_name(p))}.html"><div class="ph"><h3>{e(p["name"])}</h3>'
                         f'{badge(p.get("status", "stable"))}</div><p>{e(plain_desc(p["description"]))}</p>'
                         f'<div class="pf"><span>{n} skill{"s" if n != 1 else ""}</span>'
                         f'<span class="go" aria-hidden="true">View pack →</span></div></a>')
        count = sum(len(p["skills"]) for p in members)
        sections.append(f'<section class="group" id="{gid}" aria-labelledby="{gid}-h"><header><h2 id="{gid}-h">{e(title)}</h2>'
                        f'<span class="n">{len(members)} packs · {count} skills</span><p>{e(blurb)}</p></header>'
                        f'<div class="grid">{"".join(cards)}</div></section>')
    index = []
    for p in packs:
        sp = short_name(p)
        index.append({"k": "pack", "n": p["name"], "d": plain_desc(p["description"]), "u": f"packs/{sp}.html",
                      "s": p.get("status", "stable")})
        for name in p["skills"]:
            s = skills[name + "@" + p["name"]]
            index.append({"k": "skill", "n": name, "p": p["name"], "d": s["description"], "u": f"packs/{sp}.html#{name}"})
    data_tag = f'<script type="application/json" id="search-data">{safe_json(index)}</script>'
    return hero + install + search + f'<div id="packs">{"".join(sections)}</div>' + data_tag


def pack_body(p, skills):
    e = html.escape
    status = p.get("status", "stable")
    n = len(p["skills"])
    tested = sum(1 for name in p["skills"] if isinstance(skills[name + "@" + p["name"]].get("tests"), dict))
    install = "/plugin marketplace add manjunani/mstack\n" + p["install"]
    toc = "".join(f'<li><a href="#{e(name)}">{e(name)}</a></li>' for name in p["skills"])
    cards = []
    for name in p["skills"]:
        s = skills[name + "@" + p["name"]]
        dw = done_when(s["path"])
        details = (f'<details><summary>Done when<span class="n">{len(dw)}</span></summary><ul>'
                   + "".join(f"<li>{e(d)}</li>" for d in dw) + "</ul></details>") if dw else ""
        needs = "".join(f"<code>{e(x)}</code>" for x in (s.get("needs") or ["python3"]))
        cards.append(f'<article class="panel skill" id="{e(name)}" aria-labelledby="{e(name)}-h"><div class="sb">'
                     f'<h2 id="{e(name)}-h">{e(name)}<a class="anchor" href="#{e(name)}" aria-label="Link to {e(name)}">#</a></h2>'
                     f'<p class="d">{e(s["description"])}</p>{details}</div>'
                     f'<div class="sf"><div class="needs"><span class="label">Needs</span>{needs}</div>'
                     f'{test_strip(s.get("tests"))}'
                     f'<a class="src" href="{REPO}/tree/main/{e(s["path"])}">Source on GitHub →</a></div></article>')
    note = f'<p class="note"><b>Experimental.</b> {e(EXPERIMENTAL_NOTE)}</p>' if status == "experimental" else ""
    return (f'<nav class="crumbs" aria-label="Breadcrumb"><ol><li><a href="../index.html">mstack</a></li>'
            f'<li><a href="../index.html#packs">Packs</a></li><li><span aria-current="page">{e(p["name"])}</span></li></ol></nav>'
            f'<div class="phead"><div class="t"><h1>{e(p["name"])}</h1>{badge(status)}</div>'
            f'<p class="lede">{e(plain_desc(p["description"]))}</p>'
            f'<div class="meta"><span><b>{n}</b> skill{"s" if n != 1 else ""}</span><span><b>{tested}</b> tested</span>'
            f'<span>Version <b>{e(p["version"])}</b></span>'
            f'<a href="{REPO}/tree/main/packs/{e(short_name(p))}">Pack on GitHub</a></div>{note}'
            f'<div>{copy_block("install", install, "In Claude Code")}</div></div>'
            f'<nav class="toc" aria-label="Skills in this pack"><span class="label">Skills in this pack</span><ul>{toc}</ul></nav>'
            f'<div class="skills">{"".join(cards)}</div>')


def site(out, data, packs, skills, full_text):
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        sys.exit(f"blocked: {out} is not empty")
    software = {"@context": "https://schema.org", "@type": "SoftwareSourceCode", "name": "mstack",
                "description": INTRO, "codeRepository": REPO, "license": "https://opensource.org/licenses/MIT",
                "programmingLanguage": "Python", "version": data["version"], "url": SITE + "/",
                "keywords": "agent skills, Claude Code plugin, Claude skills, Codex skills, AI agents, checks"}
    (out / "index.html").write_text(page("mstack: agent skills that run real checks", INTRO,
                                         index_body(data, packs, skills), SITE + "/", software, scripts=SEARCH_JS))
    (out / "packs").mkdir()
    urls = [SITE + "/"]
    for p in packs:
        short = short_name(p)
        ld = {"@context": "https://schema.org", "@type": "SoftwareSourceCode", "name": p["name"],
              "description": p["description"], "codeRepository": f"{REPO}/tree/main/packs/{short}",
              "isPartOf": {"@type": "SoftwareSourceCode", "name": "mstack", "codeRepository": REPO},
              "license": "https://opensource.org/licenses/MIT", "version": p["version"]}
        url = f"{SITE}/packs/{short}.html"
        (out / "packs" / f"{short}.html").write_text(
            page(f"{p['name']} · mstack", plain_desc(p["description"]), pack_body(p, skills), url, ld, root="../"))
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
