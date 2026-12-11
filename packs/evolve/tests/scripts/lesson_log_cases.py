#!/usr/bin/env python3
"""Run the lesson-log skill's script on made-up lessons files and compare each exit code with the expected one.

  lesson_log_cases.py <path to packs/evolve> <parent folder>

A NEW folder <parent>/evolve-lesson-log/ is made (the run refuses if it exists) and filled with lessons files
built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case can
also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. File checks confirm that add only appends and that refused input writes nothing. The script
exits 1 when any case is wrong. Nothing outside <parent> is written. No network. All text is made up.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


def case(label, script, argv, want, has=(), lacks=(), cwd=None):
    RESULTS["run"] += 1
    proc = subprocess.run([sys.executable, str(script), *argv], capture_output=True, text=True, cwd=cwd)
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
    return out


def expect(label, ok, detail=""):
    RESULTS["run"] += 1
    if ok:
        print(f"ok  {label}")
    else:
        RESULTS["wrong"] += 1
        print(f"BAD {label}" + (f": {detail}" if detail else ""))


def add(f, skill, kind, what, why, evidence=None, date=None):
    argv = ["add", "--file", str(f), "--skill", skill, "--kind", kind, "--what", what, "--why", why]
    if evidence:
        argv += ["--evidence", evidence]
    if date:
        argv += ["--date", date]
    return argv


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", type=pathlib.Path)
    parser.add_argument("parent", type=pathlib.Path)
    args = parser.parse_args()
    script = (args.pack / "skills" / "lesson-log" / "scripts" / "lessons.py").resolve()
    root = args.parent / "evolve-lesson-log"
    if root.exists():
        print(f"{root} exists; remove it or give another parent folder")
        return 2
    root.mkdir(parents=True)
    root = root.resolve()

    helped = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    expect("help", helped.returncode == 0 and "Exit codes" in helped.stdout)

    f = root / "project" / ".mstack" / "lessons.jsonl"
    W1 = "runway said pass but October had no rows"
    Y1 = "the gap check only looks at the last three months"
    case("add first lesson creates the file", script,
         add(f, "runway", "wrong-verdict", W1, Y1, "runway_cases.py: gap month", "2026-12-01"), 0,
         has=["added L-0001 for runway", "RESULT pass: added L-0001"])
    expect("file created under .mstack", f.is_file())
    case("add second lesson, other skill", script,
         add(f, "verify", "missed-trigger", "I asked is it done and verify did not start",
             "the description has no phrase like is it done", date="2026-12-02"), 0, has=["added L-0002"])
    case("add third lesson, same skill other text", script,
         add(f, "verify", "wrong-verdict", "verify said pass on an empty test run",
             "zero tests collected is read as a pass", date="2026-12-03"), 0, has=["added L-0003"])
    before = f.read_text(encoding="utf-8")
    case("same what and why: counted, not added", script,
         add(f, "runway", "wrong-verdict", "Runway said pass but  October had no rows.", Y1, "session 2026-12-05", "2026-12-05"), 0,
         has=["same lesson as L-0001", "now seen 2 times", "RESULT pass: counted L-0001 again"], lacks=["added L-0004"])
    case("counted a third time", script, add(f, "runway", "wrong-verdict", W1, Y1, date="2026-12-06"), 0, has=["now seen 3 times"])
    after = f.read_text(encoding="utf-8")
    expect("append only: earlier lines unchanged", after.startswith(before), "earlier content was rewritten")
    lines = after.splitlines()
    expect("repeat lines appended", len(lines) == 5 and json.loads(lines[3]) == {"repeat": "L-0001", "date": "2026-12-05", "evidence": "session 2026-12-05"},
           f"lines: {lines}")
    case("same what and why, other skill: new lesson", script, add(f, "verify", "wrong-verdict", W1, Y1, date="2026-12-06"), 0,
         has=["added L-0004 for verify"])
    case("kind does not change a repeat into a new lesson", script, add(f, "runway", "other", W1, Y1, date="2026-12-07"), 0,
         has=["same lesson as L-0001"])

    size = f.stat().st_size
    case("refuses an API key", script,
         add(f, "verify", "other", "the run printed " + "sk-" + "ant-api03-abcdefghijklmnopqrstuvwxyz0123", "x"), 2,
         has=["looks like it holds an API key", "Nothing was written"])
    case("refuses a GitHub token in evidence", script,
         add(f, "verify", "other", "token leaked", "x", "gh" + "p_abcdefghijklmnopqrstuvwxyz0123456789"), 2, has=["a GitHub token"])
    case("refuses an email address", script, add(f, "verify", "other", "send it to jo.bloggs@example.com", "x"), 2, has=["an email address"])
    case("refuses a password value", script, add(f, "verify", "other", "it failed", "the password is hunter22!"), 2, has=["a credential value"])
    case("refuses a card number", script, add(f, "verify", "other", "card 4111 1111 1111 1111 was in the log", "x"), 2,
         has=["a long card or account number"])
    case("refuses a private key", script, add(f, "verify", "other", "-----BEGIN RSA " + "PRIVATE KEY----- was pasted", "x"), 2,
         has=["a private key"])
    case("refuses a field over 300 characters", script, add(f, "verify", "other", "a" * 301, "x"), 2,
         has=["301 characters; the limit is 300"])
    case("300 characters is allowed", script, add(f, "verify", "other", "word " * 59 + "words", "the limit is inclusive", date="2026-12-08"), 0,
         has=["added L-0005"])
    size = f.stat().st_size
    case("refuses a line break", script, add(f, "verify", "other", "one\ntwo", "x"), 2, has=["line break"])
    case("refuses an empty what", script, add(f, "verify", "other", "  ", "x"), 2, has=["what is empty"])
    case("refuses a bad skill name", script, add(f, "Verify Skill", "other", "x", "y"), 2, has=["not a skill name"])
    case("refuses a future date", script, add(f, "verify", "other", "x", "y", date="2999-01-01"), 2, has=["in the future"])
    case("refuses a date that is not a day", script, add(f, "verify", "other", "x", "y", date="2026-02-30"), 2, has=["not a real day"])
    RESULTS["run"] += 1
    bad_kind = subprocess.run([sys.executable, str(script), *add(f, "verify", "guess", "x", "y")], capture_output=True, text=True)
    if bad_kind.returncode != 2 or "invalid choice" not in bad_kind.stderr:
        RESULTS["wrong"] += 1
        print("BAD unknown kind rejected")
    else:
        print("ok  unknown kind rejected: exit 2")
    case("ordinary words are not secrets", script,
         add(f, "env-check", "blocked", "it stopped because the api key is missing from env", "probably reads only .env.local",
             "packs/ops/skills/env-check/scripts/env_check.py:120", "2026-12-08"), 0, has=["added L-0006"])
    size = f.stat().st_size
    case("refuses a file inside the plugin folder", script,
         add(args.pack.resolve() / "lessons.jsonl", "verify", "other", "x", "y"), 2, has=["inside a plugin folder"])
    expect("nothing written inside the plugin folder", not (args.pack / "lessons.jsonl").exists())
    expect("refused input wrote nothing", f.stat().st_size == size)

    # Default file: .mstack/lessons.jsonl under the folder the script runs from.
    proj = root / "default-project"
    proj.mkdir()
    case("default file location", script, ["add", "--skill", "runway", "--kind", "other", "--what", "x", "--why", "y"], 0,
         has=["file: .mstack/lessons.jsonl"], cwd=proj)
    expect("default file created", (proj / ".mstack" / "lessons.jsonl").is_file())

    case("list groups by skill and kind", script, ["list", "--file", str(f)], 0,
         has=["runway: 1 lesson(s), seen 4 time(s)", "  wrong-verdict: 1 lesson(s), seen 4 time(s)", "L-0001 x4 (2026-12-01..2026-12-07)",
              "verify: 4 lesson(s), seen 4 time(s)", "  missed-trigger: 1 lesson(s)", "  wrong-verdict: 2 lesson(s)",
              "env-check: 1 lesson(s)", "RESULT pass: 6 lesson(s) in 3 skill(s)"])
    case("list filtered by skill", script, ["list", "--file", str(f), "--skill", "verify"], 0,
         has=["verify: 4 lesson(s)"], lacks=["runway:", "env-check:"])
    case("list filtered by kind", script, ["list", "--file", str(f), "--kind", "wrong-verdict"], 0,
         has=["runway: 1 lesson(s)", "verify: 2 lesson(s)"], lacks=["missed-trigger", "env-check:"])
    case("list with no file: nothing recorded", script, ["list", "--file", str(root / "none.jsonl")], 0, has=["nothing recorded"])

    out_json = root / "out" / "runway-summary.json"
    case("summary for one skill", script, ["summary", "--file", str(f), "--skill", "runway", "--json", str(out_json)], 0,
         has=["lessons: 1, seen 4 time(s)", "1. L-0001 [wrong-verdict] x4", "evidence: session 2026-12-05", "wrote"],
         lacks=["L-0002", "L-0006"])
    data = json.loads(out_json.read_text()) if out_json.exists() else {}
    expect("summary json content", data.get("skill") == "runway" and data.get("times_seen") == 4
           and data.get("top", [{}])[0].get("id") == "L-0001" and data["top"][0].get("count") == 4, str(data)[:200])
    case("summary json refuses to overwrite", script, ["summary", "--file", str(f), "--skill", "runway", "--json", str(out_json)], 2,
         has=["exists"])
    case("repeat an older verify lesson", script, add(f, "verify", "wrong-verdict", "verify said pass on an empty test run",
         "zero tests collected is read as a pass", date="2026-12-04"), 0, has=["same lesson as L-0003", "now seen 2 times"])
    case("summary ranks by count, then most recent", script, ["summary", "--file", str(f), "--skill", "verify", "--top", "2"], 0,
         has=["1. L-0003 [wrong-verdict] x2", "2. L-0005", "top 2 shown"], lacks=["3. "])
    case("summary for a skill with no lessons", script, ["summary", "--file", str(f), "--skill", "gltf-gate"], 0,
         has=["no lessons recorded for gltf-gate"])

    case("check passes on a good file", script, ["check", "--file", str(f)], 0, has=["6 lesson(s)", "RESULT pass"])
    case("check with no file: not verified", script, ["check", "--file", str(root / "none.jsonl")], 2, has=["no file at"])

    broken = root / "broken" / "lessons.jsonl"
    broken.parent.mkdir()
    good = f.read_text(encoding="utf-8").splitlines()
    broken.write_text("\n".join(good[:3] + [
        '{"id": "L-0009", "date": "2026-12-01", "skill": "runway", "kind": "wrong-verdict", "what": "x"',
        '{"id": "L-0010", "date": "2026-13-01", "skill": "runway", "kind": "guess", "what": "x", "why": "y"}',
        '{"repeat": "L-0042", "date": "2026-12-01"}',
        '{"id": "L-0001", "date": "2026-12-01", "skill": "runway", "kind": "other", "what": "x", "why": "y"}',
        '{"id": "L-0011", "date": "2026-12-01", "skill": "runway", "kind": "other", "what": "mail a@b.io", "why": "y"}',
    ] + good[3:]) + "\n", encoding="utf-8")
    original = broken.read_bytes()
    case("check catches malformed lines with numbers", script, ["check", "--file", str(broken)], 1,
         has=["line 4: not valid JSON", "line 5: kind 'guess'",
              "line 6: repeat of 'L-0042'", "line 7: id L-0001 is used on an earlier line", "line 8: what looks like it holds an email address",
              "RESULT fail: 5 bad line(s), first at line 4"])
    case("check catches an impossible date", script, ["check", "--file", str(broken)], 1, has=["'2026-13-01' is not a real day"])
    case("list on a bad file: not verified, bad lines named", script, ["list", "--file", str(broken)], 2,
         has=["skipped line 4", "RESULT not verified: 5 line(s)"])
    case("summary on a bad file: not verified", script, ["summary", "--file", str(broken), "--skill", "runway"], 2,
         has=["the summary may miss lessons"])
    case("add refuses to append to a bad file", script, add(broken, "runway", "other", "x", "y"), 2,
         has=["has 5 bad line(s)", "Nothing was written"])
    expect("bad file left untouched", broken.read_bytes() == original)

    nonl = root / "nonl" / "lessons.jsonl"
    nonl.parent.mkdir()
    nonl.write_text(good[0], encoding="utf-8")
    case("add after a last line with no newline", script, add(nonl, "verify", "other", "x", "y"), 0, has=["added L-0002"])
    case("that file still checks", script, ["check", "--file", str(nonl)], 0)
    expect("first line kept byte for byte", nonl.read_text(encoding="utf-8").splitlines()[0] == good[0])

    blank = root / "blank" / "lessons.jsonl"
    blank.parent.mkdir()
    blank.write_text(good[0] + "\n\n" + good[1] + "\n", encoding="utf-8")
    case("check catches a blank line", script, ["check", "--file", str(blank)], 1, has=["line 2: blank line"])

    # checker cases: key shapes that slipped through, --top below 1, and two adds at once
    keys = root / "keys" / "lessons.jsonl"
    for label, text, what in (
            ("AWS temporary key", "the log had " + "AS" + "IAFAKE0123456789XY in it", "an AWS access key"),
            ("AWS secret key", "secret was " + "wJalrXUtnFEMI/K7MDENG" + "/bPxRfiCYFAKEKEY123", "an AWS secret key"),
            ("Google API key", "maps key " + "AI" + "zaSyFAKE-abcdefghijklmnopqrstuvwxyz0", "a Google API key"),
            ("Hugging Face token", "hub token " + "hf" + "_FAKEabcdefghijklmnopqrstuv", "a Hugging Face token"),
            ("Slack app token", "app token " + "xa" + "pp-1-AFAKE-abcdefghijkl", "a Slack token")):
        case(f"refuses a {label}", script, add(keys, "verify", "other", text, "x"), 2, has=[what, "Nothing was written"])
    expect("no lessons file made by the refused keys", not keys.exists())
    case("ordinary paths are not AWS secret keys", script,
         add(keys, "verify", "other", "see packs/evolve/skills/goal-loop/references/limits for it", "x"), 0, has=["added L-0001"])
    case("summary --top 0: blocked", script, ["summary", "--file", str(f), "--skill", "verify", "--top", "0"], 2,
         has=["--top must be 1 or more"])
    race = root / "race" / "lessons.jsonl"
    procs = [subprocess.Popen([sys.executable, str(script), *add(race, "verify", "other", f"parallel lesson {i}", "two sessions at once")],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for i in range(8)]
    codes = [p.wait() for p in procs]
    ids = [json.loads(line)["id"] for line in race.read_text(encoding="utf-8").splitlines()] if race.exists() else []
    expect("eight adds at once: eight distinct ids", codes == [0] * 8 and len(set(ids)) == 8, f"codes {codes}, ids {ids}")
    case("that file still checks", script, ["check", "--file", str(race)], 0)

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
