#!/usr/bin/env python3
"""Run meeting-actions' script on small made-up meeting notes and compare each exit code with the expected one.

  meeting_actions_cases.py <path to packs/company> <parent folder>

A NEW folder <parent>/company-meeting-actions/ is made (the run refuses if it exists) and filled with Markdown
notes built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require
text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code.
The script exits 1 when any case is wrong. All names are made up. No network.
"""
import argparse
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


def note(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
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


GOOD = """# Ops sync 2026-12-01

## Action items

- [ ] @dana Update the pricing page due 2026-12-15
- [ ] Ravi to send the board pack due 2026-12-18
- [x] Mei to renew the licence
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "meeting-actions" / "scripts" / "meeting_actions.py").resolve()
    work = args.parent / "company-meeting-actions"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    asof = ["--as-of", "2026-12-10"]

    case("help", script, ["--help"], 0, has=["Exit codes", "action item"])

    f = note(work / "good" / "2026-12-01.md", GOOD)
    case("clean notes pass", script, [f] + asof, 0,
         has=["RESULT pass", "2 open", "1 done", "open without owner: 0"], lacks=["FAIL"])
    case("done item needs no owner or date", script, [f] + asof, 0, lacks=["renew the licence\" "])

    f = note(work / "no-owner.md", "# Sync 2026-12-01\n\n## Action items\n\n- [ ] Send the Q1 budget draft due 2026-12-18\n")
    case("no owner fails", script, [f] + asof, 1, has=["FAIL no owner", "Send the Q1 budget draft", "1 without owner"])

    f = note(work / "no-due.md", "# Sync 2026-12-01\n\n- [ ] @dana Write the release notes\n")
    case("no due date fails", script, [f] + asof, 1, has=["FAIL no due date", "1 without a due date"])

    f = note(work / "vague.md", "# Sync 2026-12-01\n\nTODO: Ravi to book the venue by next week\n")
    case("vague due fails", script, [f] + asof, 1, has=["is not a date (\"next week\")"])

    f = note(work / "friday.md", "# Sync 2026-12-01\n\n- [ ] @mei Call the printer due Friday\n")
    case("weekday is not a date", script, [f] + asof, 1, has=["(\"Friday\")"])

    f = note(work / "overdue.md", "# Sync 2026-12-01\n\n- [ ] @dana Update the pricing page due 2026-12-05\n")
    case("overdue fails", script, [f] + asof, 1, has=["overdue by 5 day(s) (due 2026-12-05, owner dana)", "1 overdue"])
    case("not overdue before the due date", script, [f, "--as-of", "2026-12-05"], 0, has=["overdue on 2026-12-05: 0"])

    f = note(work / "overdue-done.md", "# Sync 2026-12-01\n\n## Action items\n\n- [x] @dana Update the pricing page due 2026-12-05\n"
                                       "- ~~@ravi Order badges due 2026-12-02~~\n"
                                       "Action: @mei Fix the form due 2026-12-03 (done)\n")
    case("done items are never overdue", script, [f] + asof, 0, has=["0 open, 3 done"])

    f = note(work / "badday.md", "# Sync 2026-12-01\n\n- [ ] @dana Pay the hosting bill due 2026-02-30\n")
    case("impossible due date is not verified", script, [f] + asof, 2, has=["NOT VERIFIED due date not a real", "2026-02-30"])

    f = note(work / "slash.md", "# Sync 2026-12-01\n\n- [ ] @dana Pay the hosting bill due 12/15\n")
    case("non-ISO due date is not verified", script, [f] + asof, 2, has=["12/15"])

    rep = work / "repeat"
    for d, line in (("2026-11-24", "- Ravi to fix the onboarding email typo, due 2026-12-15"),
                    ("2026-12-01", "- [ ] @ravi Fix the onboarding email typo due 2026-12-15"),
                    ("2026-12-08", "Action: Fix the onboarding email typo (owner: Ravi, due 2026-12-15)")):
        note(rep / f"{d}.md", f"# Weekly\n\nDate: {d}\n\n## Next steps\n\n{line}\n")
    case("open in 3 meetings fails", script, [rep] + asof, 1,
         has=["open in 3 meetings (2026-11-24, 2026-12-01, 2026-12-08)", "1 open in 3+ meetings"])
    case("--repeat-limit 4 makes it a warning", script, [rep, "--repeat-limit", "4"] + asof, 0,
         has=["WARN open in 3 meetings"])

    rep2 = work / "repeat2"
    note(rep2 / "2026-12-01.md", "# Weekly 2026-12-01\n\n- [ ] @mei Collect laptop quotes due 2026-12-19\n")
    note(rep2 / "2026-12-08.md", "# Weekly 2026-12-08\n\n- [ ] @mei Collect laptop quotes due 2026-12-19\n")
    case("open in 2 meetings warns", script, [rep2] + asof, 0, has=["WARN open in 2 meetings", "1 in fewer"])

    rep3 = work / "repeat3"
    for d, box in (("2026-11-24", " "), ("2026-12-01", " "), ("2026-12-08", "x")):
        note(rep3 / f"{d}.md", f"# Weekly {d}\n\n- [{box}] @dana Renew the company domain due 2026-12-12\n")
    case("repeated then done is closed", script, [rep3] + asof, 0, has=["0 open, 1 done"], lacks=["open in 3"])

    f = note(work / "running.md", "# Team notes\n\n## 2026-11-24\n\n- [ ] @dana Draft the rota due 2026-12-16\n\n"
                                  "## 2026-12-01\n\n- [ ] @dana Draft the rota due 2026-12-16\n\n"
                                  "## 2026-12-08\n\n- [ ] @dana Draft the rota due 2026-12-16\n")
    case("one running file splits by dated heading", script, [f] + asof, 1,
         has=["3 meeting(s) in 1 file(s)", "open in 3 meetings"])

    f = note(work / "front.md", "---\ntitle: Sync\ndate: 2026-12-01\n---\n\n## Follow-ups\n\n- @dana Send notes due 2026-12-12\n")
    case("front matter date and Follow-ups heading", script, [f] + asof, 0, has=["from front matter", "1 open"])

    f = note(work / "nodate" / "sync.md", "# Sync\n\n- [ ] @dana Send notes due 2026-12-12\n")
    case("meeting without a date is not verified", script, [f] + asof, 2, has=["no meeting date in"])

    f = note(work / "prose.md", "# Sync 2026-12-01\n\nWe talked about the roadmap. Need to look at it again.\n")
    case("no action items is not verified", script, [f] + asof, 2, has=["no action items found"])

    f = note(work / "needto.md", "# Sync 2026-12-01\n\n## Action items\n\n- Need to check the backups due 2026-12-12\n")
    case("'Need to' is not an owner", script, [f] + asof, 1, has=["FAIL no owner"])

    f = note(work / "verbto.md", "# Sync 2026-12-01\n\n## Action items\n\n- Send to finance the Q1 draft due 2026-12-18\n"
                                 "- Talk to legal about the contract due 2026-12-18\n")
    case("'Send to' / 'Talk to' are not owners", script, [f] + asof, 1, has=["2 without owner"])

    f = note(work / "closedloop.md", "# Sync 2026-12-01\n\n## Action items\n\n- Closed-loop test of the pump @dana due 2026-12-18\n"
                                     "- Done: @mei Order the banners due 2026-12-20\n")
    case("'Closed-loop' is open, 'Done:' is done", script, [f] + asof, 0, has=["1 open, 1 done"])

    f = note(work / "ai-label.md", "# Sync 2026-12-01\n\n- AI: @mei Order the banners due 2026-12-20\n"
                                   "- Ai: we talked about models\n")
    case("upper-case AI label counts, prose does not", script, [f] + asof, 0, has=["1 action item line(s)"])

    f = note(work / "before.md", "# Sync 2026-12-08\n\n- [ ] @dana Ship the fix due 2026-12-11\n- [ ] @mei Old thing due 2026-12-01\n")
    case("due before the meeting warns and is overdue", script, [f] + asof, 1,
         has=["WARN due 2026-12-01 is before the meeting", "overdue by 9 day(s)"])

    empty = work / "empty"
    empty.mkdir()
    case("folder with no .md is blocked", script, [empty] + asof, 2, has=["blocked: no .md files"])
    case("missing path is blocked", script, [work / "nope.md"] + asof, 2, has=["does not exist"])
    case("bad --as-of is blocked", script, [work / "good", "--as-of", "10/12/2026"], 2, has=["blocked: give --as-of"])

    out = work / "out" / "items.csv"
    case("--out writes a new CSV", script, [work / "good", "--out", out] + asof, 0, has=["wrote", "3 items"])
    before = (work / "good" / "2026-12-01.md").read_text(encoding="utf-8")
    case("--out refuses to overwrite", script, [work / "good", "--out", out] + asof, 2, has=["never overwrites"])
    RESULTS["run"] += 1
    if before != GOOD or "meeting_date" not in out.read_text(encoding="utf-8"):
        RESULTS["wrong"] += 1
        print("BAD notes unchanged and CSV has a header")
    else:
        print("ok  notes unchanged and CSV has a header")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
