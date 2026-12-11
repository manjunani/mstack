#!/usr/bin/env python3
"""Run course-a11y-check's script on small made-up course files and compare each exit code with the expected one.

  course_a11y_check_cases.py <path to packs/edu> <parent folder>

A NEW folder <parent>/edu-course-a11y-check/ is made (the run refuses if it exists) and filled with HTML, Markdown,
caption and placeholder video files built here. Each case prints one line: ok or BAD, the label and the exit code.
A case can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that
fits the exit code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All content is made up. No network.
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
VTT = "WEBVTT\n\n00:00:00.000 --> 00:00:03.000\nHello and welcome.\n"


def page(body, title="Lesson"):
    return f"<!DOCTYPE html>\n<html lang=\"en\"><head><title>{title}</title></head><body>\n{body}\n</body></html>\n"


GOOD_BODY = """<h1>Week 2: Energy</h1>
<p>See the <a href="reading.html">week 2 reading list</a>.</p>
<img src="sun.png" alt="Sunlight falling on a leaf">
<h2>Data</h2>
<table><tr><th>Day</th><th>Topic</th></tr><tr><td>Mon</td><td>Light</td></tr></table>
<h3>Notes</h3>"""


def write(path, text, mode="w"):
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text, encoding="utf-8")
    return path


def video(path):
    return write(path, "placeholder bytes, not a real video\n")


def record(label, problems, detail=""):
    RESULTS["run"] += 1
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: {'; '.join(problems)}")
        if detail:
            print("    " + "\n    ".join(detail.strip().splitlines()[-12:]))
    else:
        print(f"ok  {label}")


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
    record(f"{label} (exit {out.returncode})", problems, text)
    return text


def digest(folder):
    h = hashlib.sha256()
    for p in sorted(folder.rglob("*")):
        if p.is_file():
            h.update(str(p.relative_to(folder)).encode())
            h.update(p.read_bytes())
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "course-a11y-check" / "scripts" / "course_a11y_check.py").resolve()
    work = args.parent / "edu-course-a11y-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    def folder(name, files):
        d = work / name
        for rel, content in files.items():
            if content is None:
                video(d / rel)
            else:
                write(d / rel, content)
        return d

    case("help", script, ["--help"], 0, has=["Exit codes", "WCAG 2.2"])

    d = folder("clean", {"week2.html": page(GOOD_BODY)})
    case("clean page passes", script, [d], 0, has=["RESULT pass", "1 of 1 images", "1 of 1 tables"], lacks=["FAIL"])

    # alt text
    d = folder("no-alt", {"p.html": page('<h1>A</h1><img src="cell-diagram.png">')})
    case("img with no alt fails", script, [d], 1, has=['p.html:3 [alt] <img src="cell-diagram.png"> has no alt'])
    d = folder("decorative", {"p.html": page('<h1>A</h1><img src="divider.png" alt="">')})
    case("alt=\"\" is decorative and passes", script, [d], 0, has=["decorative"])
    d = folder("alt-filename", {"p.html": page('<h1>A</h1><img src="img/DSC_0042.JPG" alt="DSC_0042.JPG">')})
    case("alt that is a file name fails", script, [d], 1, has=["only a file name"])
    d = folder("alt-generic", {"p.html": page('<h1>A</h1><img src="x.png" alt="Image">')})
    case("generic alt warns but passes", script, [d], 0, has=["WARN", "generic word"])
    d = folder("alt-long", {"p.html": page('<h1>A</h1><img src="x.png" alt="' + "a long description " * 10 + '">')})
    case("very long alt warns", script, [d], 0, has=["over 150"])
    d = folder("md-empty-alt", {"u.md": "# Unit\n\n![](graph.png)\n"})
    case("markdown image with empty alt fails", script, [d], 1, has=["u.md:3 [alt]", "empty alt text"])
    d = folder("md-alt-ok", {"u.md": "# Unit\n\n![Bar chart of test scores by week](graph.png)\n"})
    case("markdown image with alt passes", script, [d], 0)

    # captions
    d = folder("video-none", {"lesson.html": page("<h1>A</h1>"), "media/lecture2.mp4": None})
    case("video with no captions fails", script, [d], 1, has=["media/lecture2.mp4 [captions] no caption file"])
    d = folder("video-vtt", {"lesson.html": page("<h1>A</h1>"), "media/lecture1.mp4": None, "media/lecture1.en.vtt": VTT})
    case("video with .en.vtt passes", script, [d], 0, has=["has caption media/lecture1.en.vtt"])
    d = folder("video-transcript-dir", {"lesson.html": page("<h1>A</h1>"), "m/talk.mov": None,
                                        "m/transcripts/talk.txt": "Talk transcript.\nWe begin.\n"})
    case("transcript in transcripts/ folder passes", script, [d], 0, has=["has transcript"])
    d = folder("video-same-stem-page", {"lecture.md": "# Lecture\n\nNotes.\n", "lecture.mp4": None})
    case("a lesson page with the same name is not a transcript", script, [d], 1, has=["no caption file"])
    d = folder("vtt-empty", {"lesson.html": page("<h1>A</h1>"), "v.mp4": None, "v.vtt": ""})
    case("empty caption file fails", script, [d], 1, has=["is empty"])
    d = folder("vtt-no-cues", {"lesson.html": page("<h1>A</h1>"), "v.mp4": None, "v.vtt": "WEBVTT\n\nno timings here\n"})
    case("caption file with no cues fails", script, [d], 1, has=["has no cues"])
    d = folder("track-missing", {"p.html": page('<h1>A</h1><video src="https://media.example.org/v.mp4">'
                                                '<track kind="captions" src="v.vtt"></video>')})
    case("<track> pointing at a missing file fails", script, [d], 1, has=["<track> file v.vtt not found"])
    d = folder("track-ok", {"p.html": page('<h1>A</h1><video src="v.mp4"><track kind="captions" src="v.vtt"></video>'),
                            "v.mp4": None, "v.vtt": VTT})
    case("<video> with a good track passes, counted once", script, [d], 0, has=["1 of 1 videos"])
    d = folder("no-track-sibling", {"p.html": page('<h1>A</h1><video src="v.mp4"></video>'), "v.mp4": None,
                                    "v.srt": "1\n00:00:00,000 --> 00:00:02,000\nHi\n"})
    case("<video> with captions beside it but no track warns", script, [d], 0, has=["no captions <track>"])
    d = folder("youtube", {"p.html": page('<h1>A</h1><iframe title="Lecture" '
                                          'src="https://www.youtube.com/embed/abc123"></iframe>')})
    case("YouTube embed is not verified", script, [d], 2, has=["cannot be checked offline", "RESULT not verified"])
    d = folder("remote-link", {"u.md": "# U\n\nWatch [lecture 4](https://media.example.org/lecture4.mp4).\n"})
    case("linked video on another host is not verified", script, [d], 2, has=["linked video on media.example.org"])

    # headings
    d = folder("skip", {"u.md": "# Unit\n\n## Practice\n\n#### Worked example\n\nText.\n"})
    case("h2 to h4 fails", script, [d], 1, has=['u.md:5 [headings] h2 "Practice" jumps to h4', "skipping h3"])
    d = folder("empty-heading", {"p.html": page("<h1>A</h1><h2></h2>")})
    case("empty heading fails", script, [d], 1, has=["empty h2 heading"])
    d = folder("no-h1", {"u.md": "## Practice\n\n### Q1\n"})
    case("no h1 warns but passes", script, [d], 0, has=["no h1"], lacks=["FAIL"])
    d = folder("fenced", {"u.md": "# Unit\n\n```\n#### not a heading\n[here](x.html)\n```\n\n## Next\n"})
    case("code fences are ignored", script, [d], 0, lacks=["skipping", "[links]"])
    d = folder("setext", {"u.md": "Unit five\n=========\n\nPart one\n--------\n\n#### Deep\n"})
    case("setext headings are read", script, [d], 1, has=['h2 "Part one" jumps to h4'])

    # links
    d = folder("click-here", {"p.html": page('<h1>A</h1><p>For the syllabus <a href="syllabus.pdf">click here</a>.</p>')})
    case("'click here' fails", script, [d], 1, has=['link text "click here"'])
    d = folder("aria-label", {"p.html": page('<h1>A</h1><a href="s.pdf" aria-label="Course syllabus (PDF)">here</a>')})
    case("aria-label rescues vague text", script, [d], 0)
    d = folder("empty-link", {"p.html": page('<h1>A</h1><a href="next.html"><img src="arrow.png"></a>')})
    case("link with only an image with no alt fails twice", script, [d], 1, has=["has no text", "has no alt attribute"])
    d = folder("img-link", {"p.html": page('<h1>A</h1><a href="next.html"><img src="arrow.png" alt="Next lesson"></a>')})
    case("link named by its image alt passes", script, [d], 0)
    d = folder("bare-url", {"u.md": "# U\n\nSee <https://example.org/fractions>.\n"})
    case("bare URL link text warns", script, [d], 0, has=["bare URL"])

    # tables
    d = folder("table-no-th", {"p.html": page("<h1>A</h1><table><tr><td>1</td><td>2</td></tr></table>")})
    case("table with no <th> fails", script, [d], 1, has=["no header cells"])
    d = folder("table-empty-th", {"p.html": page("<h1>A</h1><table><tr><th></th><th> </th></tr>"
                                                 "<tr><td>1</td><td>2</td></tr></table>")})
    case("table with empty <th> fails", script, [d], 1, has=["are all empty"])
    d = folder("layout-table", {"p.html": page('<h1>A</h1><table role="presentation"><tr><td>x</td></tr></table>')})
    case("role=presentation table is skipped", script, [d], 0, has=["layout table"])
    d = folder("md-table-empty", {"u.md": "# U\n\n|   |   |\n|---|---|\n| 1 | 2 |\n"})
    case("markdown table with empty header fails", script, [d], 1, has=["header row is empty"])

    # not verified and blocked
    d = folder("with-pdf", {"week2.html": page(GOOD_BODY), "handout.pdf": "%PDF-1.4 placeholder"})
    case("a PDF is listed as not verified", script, [d], 2, has=["handout.pdf [other] .pdf is not read"])
    d = folder("latin1", {})
    write(d / "old.html", "<h1>Caf\xe9</h1>".encode("latin-1"))
    case("non-UTF-8 page is not verified", script, [d], 2, has=["not UTF-8"])
    case("missing path is blocked", script, [work / "nope"], 2, has=["blocked:", "does not exist"])
    d = work / "empty"
    d.mkdir()
    case("empty folder is blocked", script, [d], 2, has=["blocked: no .html, .md or video files"])
    d = folder("only-pdf", {"a.pdf": "%PDF placeholder"})
    case("only PDFs is blocked", script, [d], 2, has=["1 other documents"])
    f = write(work / "single" / "notes.txt", "just text\n")
    case("a single unsupported file is blocked", script, [f], 2, has=["is not an .html, .md or video file"])
    d = folder("single-ok", {"week2.html": page(GOOD_BODY)})
    case("one page given directly passes", script, [d / "week2.html"], 0)

    # rules file
    bad = write(work / "rules-bad.json", "{not json")
    case("unreadable rules file is blocked", script, [work / "clean", "--rules", bad], 2, has=["blocked: rules file"])
    rules = json.loads((args.pack / "skills" / "course-a11y-check" / "references" / "a11y-rules.json").read_text())
    rules["vague_link_text"]["value"].append("week 2 reading list")
    own = write(work / "rules-own.json", json.dumps(rules))
    case("own phrase list is used", script, [work / "clean", "--rules", own], 1, has=['link text "week 2 reading list"'])

    # output file and read-only
    d = work / "clean"
    before = digest(d)
    report = work / "out" / "report.json"
    case("--json-out writes a new file", script, [d, "--json-out", report], 0, has=["wrote"])
    ok = report.is_file() and "counts" in json.loads(report.read_text())
    record("report file has counts", [] if ok else ["report missing or has no counts"])
    case("--json-out refuses to overwrite", script, [d, "--json-out", report], 2, has=["exists"])
    record("input folder unchanged", [] if digest(d) == before else ["input files changed"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
