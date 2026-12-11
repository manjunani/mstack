#!/usr/bin/env python3
"""Run help-docs-check's script on small made-up help articles and compare each exit code with the expected one.

  help_docs_check_cases.py <path to packs/support> <parent folder>

A NEW folder <parent>/support-help-docs-check/ is made (the run refuses if it exists) and filled with Markdown
and HTML articles, strings files and a source folder built here. Each case prints one line: ok or BAD, the label
and the exit code. A case can also require text in the output, or forbid it, and the last line must be a RESULT
or blocked line that fits the exit code. The script exits 1 when any case is wrong. All names are made up.
No network.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
PNG = b"\x89PNG\r\n\x1a\nfake"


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


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text)
    return path


GOOD_MD = """---
title: Start
version: 3.2
---
# Start here

Open **Settings > Billing** and click **Save changes**.

**Note:** nothing here.

![Home](img/home.png)

See [the guide](guide.md#first-steps), [top](#start-here) and [site](https://example.com/help).
Mail [us](mailto:help@example.com).

```
**Not a button** and [not a link](nowhere.md)
```

Inline `**Code bold**` is skipped.
"""
GUIDE_MD = """# Guide

## First steps

Applies to version 3.1

Click **Invite member**.
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "help-docs-check" / "scripts" / "help_docs_check.py").resolve()
    work = args.parent / "support-help-docs-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes"])

    # a clean Markdown set
    good = work / "good"
    write(good / "docs" / "start.md", GOOD_MD)
    write(good / "docs" / "guide.md", GUIDE_MD)
    write(good / "docs" / "img" / "home.png", PNG)
    strings = write(good / "ui.json", json.dumps({"a": {"b": "Settings", "c": "Billing"},
                                                  "list": ["Save changes…", "&Invite member"]}))
    docs = good / "docs"
    case("clean set passes", script, [docs, "--strings", strings, "--min-version", "3.0"], 0,
         has=["RESULT pass", "2 article(s)", "INFO", "web link not fetched"],
         lacks=["Not a button", "nowhere.md", "Code bold", "FAIL"])
    case("no strings: names not verified", script, [docs], 2,
         has=["UI names were not checked", "RESULT not verified"])
    case("min version newer than articles fails", script, [docs, "--strings", strings, "--min-version", "3.2"],
         1, has=["guide.md:5: written for version 3.1, older than 3.2"], lacks=["start.md:3: written"])
    case("bad --min-version is blocked", script, [docs, "--strings", strings, "--min-version", "three"], 2,
         has=["blocked:", "not a version"])

    # broken link, missing anchor, missing and empty screenshot, unknown name
    bad = work / "bad" / "docs"
    write(bad / "a.md", "# A\n\n[gone](missing.md)\n[anchor](b.md#nope)\n[ok](b.md#real-heading)\n"
                        "![shot](shots/none.png)\n![empty](shots/empty.png)\n![blank]()\n"
                        "Click **Publish now**.\n")
    write(bad / "b.md", "# B\n\n## Real heading\n")
    write(bad / "shots" / "empty.png", b"")
    s2 = write(work / "bad" / "ui.txt", "Publish\nSave\n")
    case("missing file link fails", script, [bad, "--strings", s2], 1, has=["a.md:3: link missing.md -> no such file"])
    case("missing anchor fails", script, [bad, "--strings", s2], 1, has=["no heading or id '#nope' in b.md"],
         lacks=["#real-heading ->"])
    case("missing screenshot fails", script, [bad, "--strings", s2], 1, has=["screenshot shots/none.png -> no such file"])
    case("empty screenshot fails", script, [bad, "--strings", s2], 1, has=["shots/empty.png is an empty file"])
    case("empty image src fails", script, [bad, "--strings", s2], 1, has=["image with an empty src"])
    case("unknown UI name fails", script, [bad, "--strings", s2], 1,
         has=["UI name \"Publish now\" not found in the strings file"])

    # site-absolute links and folder index
    site = work / "site"
    write(site / "docs" / "guides" / "index.md", "# Guides\n")
    write(site / "docs" / "faq.html", "<h1>FAQ</h1>")
    write(site / "docs" / "x.md", "# X\n[g](/guides)\n[f](/faq)\n[h](/faq#faq)\n[k](/nothing)\n")
    case("absolute links resolve against root", script, [site / "docs", "--strings", s2], 1,
         has=["link /nothing -> no such file"], lacks=["/guides ->", "/faq ->", "/faq#faq"])

    # HTML with a source folder
    h = work / "html"
    write(h / "src" / "Menu.tsx", '<MenuItem>Archive project</MenuItem>\nconst t = { r: "Rename project" };\n')
    write(h / "help" / "p.html", '<html><head><meta name="product-version" content="2.4"></head><body>'
                                 '<h2 id="share">Share</h2>\n<p><strong>Archive project</strong> or '
                                 '<b>Rename project</b> or <strong>Duplicate project</strong></p>\n'
                                 '<a href="#share">s</a> <a href="#sharing">t</a> <img src="pic.png">\n'
                                 '<pre><strong>Ignored code</strong></pre></body></html>')
    hargs = [h / "help", "--source", h / "src"]
    case("html name not in source fails", script, hargs, 1,
         has=["UI name \"Duplicate project\" not found in the source"], lacks=["\"Archive project\" not",
                                                                             "\"Rename project\" not",
                                                                             "Ignored code"])
    case("html missing anchor fails", script, hargs, 1, has=["'#sharing' in this article"], lacks=["'#share' in"])
    case("html missing image fails", script, hargs, 1, has=["screenshot pic.png -> no such file"])
    case("html meta version older fails", script, hargs + ["--min-version", "3"], 1,
         has=["written for version 2.4, older than 3"])

    # version missing -> not verified; version line in body
    nv = work / "nv" / "docs"
    write(nv / "a.md", "# A\n\nNo version here.\n")
    write(nv / "b.md", "# B\n\n*Applies to version 4.0*\n")
    case("article with no version is not verified", script, [nv, "--min-version", "3.0"], 2,
         has=["a.md: states no product version"], lacks=["b.md: states"])

    # emphasis and call-outs
    em = work / "em" / "docs"
    write(em / "a.md", "# A\n\n**This whole sentence is bold for emphasis only, okay.**\n\n**Warning:** careful.\n")
    case("long bold is emphasis, call-outs skipped", script, [em, "--strings", s2], 0,
         has=["1 long bold runs skipped as emphasis"], lacks=["Warning\" not", "FAIL"])

    # a bold name written as a link: the link text is the name, not "[name]"
    bl = work / "bl" / "docs"
    write(bl / "a.md", "# A\n\n## Export\n\nClick **[Export to CSV](#export)**.\n")
    write(work / "bl" / "ui.json", json.dumps({"x": "Export to CSV"}))
    case("bold link text is checked as the name", script, [bl, "--strings", work / "bl" / "ui.json"], 0,
         lacks=["FAIL", "[Export"])

    # strings formats
    fmt = work / "fmt"
    write(fmt / "docs" / "a.md", "# A\n\nClick **Export**, **Import**, **Delete**, **Archive** and **Merge**.\n")
    sp = write(fmt / "a.properties", "# c\nbtn.export = Export\n")
    sx = write(fmt / "strings.xml", '<resources><string name="imp">Import</string></resources>')
    spo = write(fmt / "m.po", 'msgid "Delete"\nmsgstr ""\n\nmsgid "Archive"\nmsgstr "Archive"\n')
    sst = write(fmt / "Localizable.strings", '"merge" = "Merge";\n')
    case("properties, xml, po and .strings read", script,
         [fmt / "docs", "--strings", sp, "--strings", sx, "--strings", spo, "--strings", sst], 0, has=["RESULT pass"])
    case("name missing from all files fails", script, [fmt / "docs", "--strings", sp], 1,
         has=["\"Import\" not found", "\"Merge\" not found"], lacks=["\"Export\" not found"])

    # blocked paths
    case("missing docs path is blocked", script, [work / "nope"], 2, has=["blocked:", "does not exist"])
    empty = work / "empty"
    write(empty / "readme.txt", "x")
    case("folder with no articles is blocked", script, [empty], 2, has=["blocked: no help articles"])
    badjson = write(work / "broken.json", "{not json")
    case("unreadable strings file is blocked", script, [docs, "--strings", badjson], 2,
         has=["blocked:", "not valid JSON"])
    case("missing source folder is blocked", script, [docs, "--source", work / "nosrc"], 2,
         has=["blocked:", "is not a folder"])
    case("strings file with nothing in it is blocked", script, [docs, "--strings", write(work / "e.json", "{}")], 2,
         has=["has no strings"])

    # read-only: inputs unchanged
    before = (good / "docs" / "start.md").read_text()
    subprocess.run([sys.executable, str(script), docs, "--strings", strings], capture_output=True)
    RESULTS["run"] += 1
    if (good / "docs" / "start.md").read_text() != before or sorted(p.name for p in docs.rglob("*")) != \
            ["guide.md", "home.png", "img", "start.md"]:
        RESULTS["wrong"] += 1
        print("BAD script changed or added files in the docs folder")
    else:
        print("ok  docs folder unchanged after a run")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
