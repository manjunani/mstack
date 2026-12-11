#!/usr/bin/env python3
"""Run reading-level's script on small made-up texts and compare each exit code with the expected one.

  reading_level_cases.py <path to packs/public> <parent folder>

A NEW folder <parent>/public-reading-level/ is made (the run refuses if it exists) and filled with Markdown,
HTML and text files built here. Each check prints one line: ok or BAD, the label, the exit code and the
expected one. A check can also require text in the output, or forbid it, and the last line must be a RESULT or
blocked line that fits the exit code. The script exits 1 when any check is wrong. All text is made up. No network.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

EASY = ["We will fix the road on your street next week.", "The work will take two days.",
        "You can still park near your home.", "Please keep your car off the road on those days.",
        "Our team will put up signs before we start.", "Call us if you have a question about the work.",
        "We are sorry for the noise.", "The road will be safe and smooth after that."]
HARD = ["Comprehensive infrastructure rehabilitation necessitates considerable organisational coordination.",
        "Intergovernmental administrative responsibilities complicate operational prioritisation considerably.",
        "Environmental sustainability considerations substantially influence procurement methodologies.",
        "Municipal regulatory frameworks occasionally necessitate supplementary documentation."]


def para(sentences, times=1):
    return " ".join(sentences * times)


def write(path, text, encoding="utf-8"):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text, encoding=encoding)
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
    script = (args.pack / "skills" / "reading-level" / "scripts" / "reading_level.py").resolve()
    work = args.parent / "public-reading-level"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    t8 = ["--target-grade", "8"]

    case("help", script, ["--help"], 0, has=["Exit codes", "--target-grade"])

    easy_md = "# Road works\n\n" + para(EASY[:4], 2) + "\n\n## More\n\n" + para(EASY[4:], 2) + "\n"
    f = write(work / "easy.md", easy_md)
    case("plain markdown passes", script, [f] + t8, 0, has=["RESULT pass", "grade"], lacks=["FAIL"])

    f = write(work / "hard.md", "# Plan\n\n" + para(EASY, 2) + "\n\n" + para(HARD, 2) + "\n\n" + para(HARD, 2) + "\n")
    case("document grade above target fails", script, [f] + t8, 1, has=["document grade", "above the target 8"])

    f = write(work / "one-hard-para.md", para(EASY, 4) + "\n\n" + para(HARD, 2) + "\n")
    case("hard paragraph fails while document passes", script, [f] + t8, 1,
         has=["paragraph 2 grade", "more than 2 above"], lacks=["document grade"])
    case("--paragraph-margin lets the paragraph through", script, [f, "--paragraph-margin", "40"] + t8, 0)

    long_s = "We will " + " ".join(["fix the road and"] * 8) + " then go home."
    f = write(work / "long.md", para(EASY, 2) + "\n\n" + long_s + "\n")
    case("long sentence fails", script, [f] + t8, 1, has=["long sentence", "(limit 25)"])
    case("--max-sentence-words raises the limit", script, [f, "--max-sentence-words", "60", "--target-grade", "12"], 0)
    f2 = write(work / "mid.md", para(EASY, 3) + "\n")
    case("--max-sentence-words lowers the limit", script, [f2, "--max-sentence-words", "6"] + t8, 1,
         has=["long sentence"])

    f = write(work / "jargon.md", para(EASY, 2) + "\n\nWe will utilise a new truck. Prior to the work we will write to you.\n")
    case("default jargon list fails", script, [f] + t8, 1,
         has=['jargon "utilise", try "use"', 'jargon "prior to"', "example set"])
    case("--no-jargon skips the list", script, [f, "--no-jargon"] + t8, 0, lacks=["jargon \""])
    jj = write(work / "words.json", json.dumps({"terms": {"truck": {"value": "lorry"}}}))
    case("own jargon json", script, [f, "--jargon", jj] + t8, 1, has=['jargon "truck", try "lorry"'],
         lacks=['jargon "utilise"'])
    jt = write(work / "words.txt", "# our list\nroad = street\nsigns\n")
    case("own jargon txt counts repeats", script, [f, "--jargon", jt] + t8, 1, has=['jargon "road" x', 'try "street"'])

    f = write(work / "ease.md", para(EASY, 3) + "\n")
    case("--min-ease met passes", script, [f, "--min-ease", "50"] + t8, 0)
    f = write(work / "ease-low.md", para(EASY, 2) + "\n\n" + para(HARD, 2) + "\n")
    case("--min-ease fails a low ease", script, [f, "--min-ease", "50", "--target-grade", "40",
                                                 "--paragraph-margin", "40"], 1,
         has=["below the minimum 50"], lacks=["document grade"])

    passive = para(EASY, 2) + " The bins were emptied. The road was closed. The signs were put up by our team."
    f = write(work / "passive.md", passive + "\n")
    case("passive voice only warns", script, [f] + t8, 0, has=["WARN", "may be passive", "were emptied"])

    f = write(work / "seen.md", para(EASY, 2) + " The work is seen by our team each day.\n")
    case("irregular participle 'is seen' warns", script, [f] + t8, 0, has=["is seen"])

    f = write(work / "head-jargon.md", "# Utilise the new bins\n\n" + para(EASY, 2) + "\n")
    case("jargon in a heading fails", script, [f] + t8, 1, has=['jargon "utilise" in a heading'])

    f = write(work / "short.md", "We will fix the road next week. Call us with any question.\n")
    case("short text is not verified", script, [f] + t8, 2, has=["too short to score", "NOT VERIFIED"])
    case("--min-document-words scores a short text", script, [f, "--min-document-words", "5"] + t8, 0)

    d = work / "mixed"
    write(d / "ok.md", easy_md)
    write(d / "letter.docx", b"PK\x03\x04 not a real document")
    write(d / ".hidden" / "x.md", para(HARD, 4))
    case("docx in a folder is not verified", script, [d] + t8, 2, has=["letter.docx", "not read"],
         lacks=["x.md"])

    f = write(work / "latin1.txt", ("Caf\xe9 hours. " + para(EASY, 2)).encode("latin-1"))
    case("non-UTF-8 file is not verified", script, [f] + t8, 2, has=["cannot read as UTF-8"])

    d = work / "fail-and-nv"
    write(d / "a.md", easy_md + "\nWe will commence on Monday.\n")
    write(d / "b.md", "Too short.\n")
    case("fail wins over not verified", script, [d] + t8, 1, has=['jargon "commence"', "1 not verified"])

    html = ("<html><head><title>Pool</title><style>p{color:red}</style></head><body><h1>"
            + "Extraordinarily complicated institutional heading" * 3 + "</h1><p>" + para(EASY, 2) + "</p>"
            + "<ul><li>Open at nine</li><li>Shut at six</li></ul><script>var x = 'utilise utilise';</script>"
            + "<pre>" + para(HARD, 3) + "</pre></body></html>")
    f = write(work / "pool.html", html)
    case("html skips script, pre and headings", script, [f] + t8, 0, lacks=["utilise", "FAIL"])

    md = ("---\ntitle: Notwithstanding the aforementioned\n---\n\n" + para(EASY, 2)
          + "\n\n```\n" + " ".join(["utilise"] * 40) + "\n```\n\n| a | facilitate |\n|---|---|\n\n"
          + "See [the map](https://example.org/utilise/map) for e.g. the route.\n")
    f = write(work / "frontmatter.md", md)
    case("front matter, code, tables and link targets skipped", script, [f] + t8, 0,
         lacks=["notwithstanding", "utilise", "facilitate", "FAIL"])

    case("no target grade is blocked", script, [work / "easy.md"], 2, has=["blocked: no target grade"])
    case("no path is blocked", script, t8, 2, has=["blocked: no file"])
    case("missing path is blocked", script, [work / "nope.md"] + t8, 2, has=["does not exist"])
    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty] + t8, 2, has=["blocked: no .md"])
    bad = write(work / "bad.json", "{not json")
    case("bad jargon file is blocked", script, [work / "easy.md", "--jargon", bad] + t8, 2,
         has=["cannot read the jargon list"])
    case("missing jargon file is blocked", script, [work / "easy.md", "--jargon", work / "none.json"] + t8, 2,
         has=["jargon list", "does not exist"])

    rep = work / "out" / "report.json"
    rep.parent.mkdir()
    case("report written to a new file", script, [work / "easy.md", "--report", rep] + t8, 0, has=["report written"])
    ok = rep.exists() and json.loads(rep.read_text()).get("target_grade") == 8
    RESULTS["run"] += 1
    if not ok:
        RESULTS["wrong"] += 1
        print("BAD report file has the target grade")
    else:
        print("ok  report file has the target grade")
    case("existing report is not overwritten", script, [work / "easy.md", "--report", rep] + t8, 2,
         has=["exists", "only to a new file"])
    before = (work / "easy.md").read_text()
    case("input file unchanged", script, [work / "easy.md"] + t8, 0)
    RESULTS["run"] += 1
    if (work / "easy.md").read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")
    else:
        print("ok  input file unchanged after runs")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
