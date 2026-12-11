#!/usr/bin/env python3
"""Run the skill-forge script on made-up transcripts and skills and compare each exit code with the expected one.

  skill_forge_cases.py <path to packs/evolve> <parent folder>

A NEW folder <parent>/evolve-skill-forge/ is made (the run refuses if it exists) and filled with fake Claude Code
transcripts (*.jsonl), a small skill map and a throwaway copy of the repository validator with a demo pack. Each
case prints one line: ok or BAD, the label, the exit code and the expected one. A case can also require text in
the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The script
exits 1 when any case is wrong. Nothing outside <parent> is written. No network. Every secret, email and path
below is made up.
"""
import argparse
import json
import pathlib
import shutil
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

FAKE_KEY = "sk-" + "ant-FAKE0123456789abcdefXYZ"  # split so secret scanners skip the source
FAKE_GH = "gh" + "p_FAKEabcdefghijklmnop1234567890"
FAKE_EMAIL = "priya.fake@example.com"
FAKE_HOME = "/" + "Users/fakeperson/secret-client/notes.txt"
FAKE_PASS = "Hunter2Fake"
LONG_TAIL = "this tail of the message is long and private and must never be printed in full by the scan"


def case(label, script, argv, want, has=(), lacks=()):
    RESULTS["run"] += 1
    proc = subprocess.run([sys.executable, "-B", str(script), *argv], capture_output=True, text=True)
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
        print("    " + "\n    ".join(out.splitlines()[-15:]))
    else:
        print(f"ok  {label}: exit {proc.returncode}")
    return out


def user(text, session, day, n):
    return {"type": "user", "message": {"role": "user", "content": text}, "sessionId": session,
            "uuid": f"{session}-{n}", "timestamp": f"{day}T10:{n % 60:02d}:00Z", "isSidechain": False}


def noise(session, day, n):
    """Lines that are not the user's own typing and must be skipped."""
    return [
        {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": "convert the invoices pdf"}]},
         "sessionId": session, "uuid": f"{session}-a{n}", "timestamp": f"{day}T10:00:00Z"},
        {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "convert invoices pdf tally"}]},
         "sessionId": session, "uuid": f"{session}-t{n}", "timestamp": f"{day}T10:00:00Z", "toolUseResult": {}},
        {"type": "user", "message": {"role": "user", "content": "<command-name>/clear</command-name> convert invoices pdf tally"},
         "sessionId": session, "uuid": f"{session}-c{n}", "timestamp": f"{day}T10:00:00Z"},
        {"type": "user", "message": {"role": "user", "content": "subagent: convert the invoices pdf into tally entries"},
         "sessionId": session, "uuid": f"{session}-s{n}", "timestamp": f"{day}T10:00:00Z", "isSidechain": True},
        {"type": "user", "message": {"role": "user", "content": "yes"}, "sessionId": session,
         "uuid": f"{session}-y{n}", "timestamp": f"{day}T10:00:00Z"},
    ]


def write_jsonl(path, entries, extra_lines=()):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(e) for e in entries] + list(extra_lines)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def build_transcripts(root):
    """Three sessions. Repeated uncovered task: invoices pdf -> tally entries (4 asks, 3 sessions).
    Repeated covered task: runway / burn from the bank csv (3 asks, 3 sessions), covered by the map's runway skill.
    One-session repeat: fix the flaky login test (3 asks, 1 session): not a candidate.
    Secrets, an email and a home path ride along in the invoice requests."""
    t = root / "transcripts"
    s1 = [user(f"convert the invoices pdf into tally entries, key is {FAKE_KEY}", "s1", "2026-11-03", 1),
          user("work out runway and monthly burn from the bank csv", "s1", "2026-11-03", 2),
          user("fix the flaky login test in ci", "s1", "2026-11-03", 3),
          user("fix the flaky login test again please", "s1", "2026-11-03", 4),
          user("the flaky login test still fails, fix it", "s1", "2026-11-03", 5),
          *noise("s1", "2026-11-03", 1)]
    s2 = [user(f"convert invoices pdf to tally entries and mail {FAKE_EMAIL}. {LONG_TAIL}", "s2", "2026-11-10", 1),
          user("runway and burn from this bank csv please", "s2", "2026-11-10", 2),
          user(f"my password is {FAKE_PASS} for the portal", "s2", "2026-11-10", 3),
          *noise("s2", "2026-11-10", 2)]
    s3 = [user(f"convert the invoices pdf at {FAKE_HOME} into tally entries", "s3", "2026-12-01", 1),
          user(f"again: invoices pdf to tally entries, token={FAKE_GH}", "s3", "2026-12-01", 2),
          user("how many months of runway, burn from bank csv", "s3", "2026-12-01", 3),
          *noise("s3", "2026-12-01", 3)]
    write_jsonl(t / "proj-a" / "s1.jsonl", s1)
    write_jsonl(t / "proj-a" / "s2.jsonl", s2, extra_lines=["{not json"])
    write_jsonl(t / "proj-b" / "s3.jsonl", s3)
    # Duplicate copy of s1 (a resumed session repeats history): must not double the counts.
    write_jsonl(t / "proj-a" / "s1-resumed.jsonl", s1)
    return t


def build_map(root):
    data = {"skills": [
        {"name": "runway", "description": "Works out months of runway and monthly burn from a bank or ledger export. "
                                          "Use when someone asks how many months of runway or what the burn is. Not for invoices (use invoice-check)."},
        {"name": "flaky-triage", "description": "Reruns a test many times to tell a flaky test from a real failure. "
                                                "Use when a test fails sometimes. Not for tally entries or invoices pdf conversion (use nothing)."},
        {"name": "verify", "description": "Proves a done claim by running its check. Use when someone says it is done. Not for anything else."},
    ]}
    path = root / "skills.json"
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return path


def build_repo(root, real_repo):
    """A throwaway mstack-shaped repo: copied validator, one demo pack with a good and a bad skill."""
    repo = root / "repo"
    (repo / "tools").mkdir(parents=True)
    for name in ("validate.py", "common.py"):
        shutil.copy(real_repo / "tools" / name, repo / "tools" / name)
    pack = repo / "packs" / "demo"
    (pack / ".claude-plugin").mkdir(parents=True)
    (pack / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "mstack-demo", "version": "0.0.1"}))
    (pack / "tests").mkdir()
    bad = pack / "skills" / "bad-skill"
    (bad / "scripts").mkdir(parents=True)
    (bad / "SKILL.md").write_text(
        "---\nname: bad-skill\ndescription: Does things. You must use it always.\nlicense: MIT\nmetadata:\n  pack: demo\n"
        "  version: 0.1.0\n  needs: none\n---\n\n# Bad skill\n\n## Steps\n\n1. Run `python3 scripts/bad.py`.\n\n"
        "## Done when\n\n- it passes\n\n## Needs\n\nnone\n", encoding="utf-8")
    (bad / "scripts" / "bad.py").write_text("import sys\nprint('hi')\n", encoding="utf-8")
    return repo


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", type=pathlib.Path)
    parser.add_argument("parent", type=pathlib.Path)
    args = parser.parse_args()
    pack = args.pack.resolve()
    script = pack / "skills" / "skill-forge" / "scripts" / "forge.py"
    real_repo = pack.parent.parent
    root = args.parent.resolve() / "evolve-skill-forge"
    if root.exists():
        print(f"{root} exists; remove it or give another parent folder")
        return 2
    root.mkdir(parents=True)
    t = build_transcripts(root)
    smap = build_map(root)
    repo = build_repo(root, real_repo)

    RESULTS["run"] += 1
    helped = subprocess.run([sys.executable, "-B", str(script), "--help"], capture_output=True, text=True)
    if helped.returncode != 0 or "Exit codes" not in helped.stdout:
        RESULTS["wrong"] += 1
        print("BAD help")
    else:
        print("ok  help: exit 0")

    before = {p: p.read_bytes() for p in t.rglob("*.jsonl")}
    out = case("scan: invoices cluster is a candidate", script, ["scan", str(t), "--map", str(smap)], 0,
               has=["candidates (repeated, no skill covers them): 1", "4 requests in 3 sessions", "tally",
                    "covered by an existing skill (left out): 1", "-> runway", "1 candidate task(s)", "unreadable lines: 1"],
               lacks=["flaky login"])
    case("scan: redacts key, token, email, home path and password", script, ["scan", str(t), "--map", str(smap)], 0,
         has=["<secret>"],
         lacks=[FAKE_KEY, FAKE_GH, FAKE_EMAIL, "fakeperson", "secret-client", FAKE_PASS, "priya"])
    RESULTS["run"] += 1
    longest = max((len(ln.split('"')[1].split()) for ln in out.splitlines() if ln.strip().startswith('e.g. "')), default=99)
    if longest > 12 or "never be printed in full" in out:
        RESULTS["wrong"] += 1
        print(f"BAD example phrases longer than 12 words ({longest}) or long text printed")
    else:
        print(f"ok  example phrases at most 12 words (longest {longest})")
    RESULTS["run"] += 1
    if any(p.read_bytes() != b for p, b in before.items()):
        RESULTS["wrong"] += 1
        print("BAD scan changed a transcript")
    else:
        print("ok  transcripts unchanged by scan")
    case("scan: skipped lines (assistant, tool result, command, sidechain) not counted", script,
         ["scan", str(t), "--map", str(smap)], 0, has=["requests read: 11", "repeated copies skipped: 6"])
    case("scan: one-session repeat needs --min-sessions 1", script,
         ["scan", str(t), "--map", str(smap), "--min-sessions", "1"], 0, has=["candidates (repeated, no skill covers them): 2", "flaky"])
    case("scan: higher --min leaves nothing: pass, nothing to do", script,
         ["scan", str(t), "--map", str(smap), "--min", "5"], 0, has=["nothing to do"])
    case("scan: --since drops older sessions", script,
         ["scan", str(t), "--map", str(smap), "--since", "2026-11-05"], 0,
         has=["before --since 2026-11-05: 6", "1. 3 requests in 2 sessions"])
    case("scan: --covered 0.9 keeps the runway group as a candidate", script,
         ["scan", str(t), "--map", str(smap), "--covered", "0.9"], 0,
         has=["candidates (repeated, no skill covers them): 2", "nearest skill runway"])
    case("scan: --since after everything: not verified", script,
         ["scan", str(t), "--map", str(smap), "--since", "2027-01-01"], 2, has=["no user requests found"])
    case("scan: bad --since: blocked", script, ["scan", str(t), "--map", str(smap), "--since", "last week"], 2, has=["not a date"])
    case("scan: missing folder: blocked", script, ["scan", str(root / "nope"), "--map", str(smap)], 2, has=["not a folder"])
    case("scan: missing map: blocked", script, ["scan", str(t), "--map", str(root / "nope.json")], 2, has=["not found"])
    (root / "empty-dir").mkdir()
    case("scan: no transcripts: blocked", script, ["scan", str(root / "empty-dir"), "--map", str(smap)], 2, has=["no *.jsonl"])
    (root / "bad-map.json").write_text("{not json")
    case("scan: unreadable map: blocked", script, ["scan", str(t), "--map", str(root / "bad-map.json")], 2, has=["could not be read"])
    junk = root / "junk"
    write_jsonl(junk / "x.jsonl", [user("convert invoices pdf to tally entries", "j", "2026-11-01", 1)],
                extra_lines=["garbage"] * 5)
    case("scan: mostly unreadable lines: not verified", script, ["scan", str(junk), "--map", str(smap)], 2, has=["are not JSON"])
    # checker cases: leaks found by the independent check (bare domains, other URL schemes, lower-case
    # Windows home paths, AWS temporary keys, Google and Hugging Face keys, "pw:" values)
    leaky = root / "leaky"
    asks = [f"export the quarterly sales ledger from www.fake-portal.example/reports/q3 now",
            f"export the quarterly sales ledger from fake-portal.example/private/q3 file",
            f"export the quarterly sales ledger, saved in c:\\users\\fakeperson\\ledger",
            f"export the quarterly sales ledger via ssh://deploy@fake-host.example/srv",
            "export the quarterly sales ledger, key " + "AS" + "IAFAKE0123456789XY",
            "export the quarterly sales ledger with " + "AI" + "zaFAKEabcdefghij0123456789_-ABCDEFGHI",
            "export the quarterly sales ledger, hub " + "hf" + "_FAKEabcdefghijklmnopqrstu",
            "export the quarterly sales ledger, pw: " + FAKE_PASS]
    write_jsonl(leaky / "a.jsonl", [user(a, "la", "2026-11-20", i) for i, a in enumerate(asks[:4], 1)])
    write_jsonl(leaky / "b.jsonl", [user(a, "lb", "2026-11-21", i) for i, a in enumerate(asks[4:], 1)])
    RESULTS["run"] += 1
    proc = subprocess.run([sys.executable, "-B", str(script), "scan", str(leaky), "--map", str(smap), "--min", "2"],
                          capture_output=True, text=True)
    leaks = [x for x in ("fake-portal", "fakeperson", "fake-host", "deploy", "IAFAKE", "zaFAKE", "_FAKEabc",
                         FAKE_PASS.lower(), FAKE_PASS) if x in proc.stdout]
    if proc.returncode != 0 or "candidates (repeated, no skill covers them): 1" not in proc.stdout or leaks:
        RESULTS["wrong"] += 1
        print(f"BAD scan: bare domains, other schemes, lower-case Windows path, more key shapes redacted: leaks {leaks}")
        print("    " + "\n    ".join(proc.stdout.splitlines()[-12:]))
    else:
        print("ok  scan: bare domains, other schemes, lower-case Windows path, more key shapes redacted")
    case("scan: real skills.json map loads", script, ["scan", str(t), "--map", str(real_repo / "skills.json")], 0,
         has=["skills from skills.json"])

    demo = repo / "packs" / "demo"
    new = demo / "skills" / "tally-entry"
    case("scaffold: writes skeleton", script, ["scaffold", "tally-entry", "--pack", "demo", "--into", str(new)], 0,
         has=["wrote", "SKILL.md", "tally_entry.py", "tally-entry.json"])
    RESULTS["run"] += 1
    files_ok = (new / "SKILL.md").is_file() and (new / "scripts" / "tally_entry.py").is_file() and (demo / "tests" / "tally-entry.json").is_file()
    skill_text = (new / "SKILL.md").read_text() if files_ok else ""
    if not files_ok or skill_text.find("## Done when") > skill_text.find("## Steps") or "pack: demo" not in skill_text:
        RESULTS["wrong"] += 1
        print("BAD scaffold files or layout")
    else:
        print("ok  scaffold files present, Done when before Steps")
    case("scaffold: stub script ends blocked", new / "scripts" / "tally_entry.py", [], 2, has=["not written yet"])
    snapshot = (new / "SKILL.md").read_bytes()
    case("scaffold: refuses an existing folder", script, ["scaffold", "tally-entry", "--pack", "demo", "--into", str(new)], 2,
         has=["already exists"])
    RESULTS["run"] += 1
    if (new / "SKILL.md").read_bytes() != snapshot:
        RESULTS["wrong"] += 1
        print("BAD scaffold overwrote an existing SKILL.md")
    else:
        print("ok  existing SKILL.md unchanged")
    (demo / "tests" / "other-one.json").write_text("{}")
    case("scaffold: refuses an existing tests file, writes nothing", script,
         ["scaffold", "other-one", "--pack", "demo", "--into", str(demo / "skills" / "other-one")], 2, has=["already exists"])
    RESULTS["run"] += 1
    if (demo / "skills" / "other-one").exists():
        RESULTS["wrong"] += 1
        print("BAD scaffold wrote a folder after refusing")
    else:
        print("ok  nothing written after refusal")
    case("scaffold: bad name: blocked", script, ["scaffold", "Tally_Entry", "--pack", "demo", "--into", str(demo / "skills" / "Tally_Entry")], 2,
         has=["lower case"])
    case("scaffold: wrong pack for folder: blocked", script,
         ["scaffold", "zz-skill", "--pack", "money", "--into", str(demo / "skills" / "zz-skill")], 2, has=["--into must be"])
    case("scaffold: pack without manifest: blocked", script,
         ["scaffold", "zz-skill", "--pack", "ghost", "--into", str(repo / "packs" / "ghost" / "skills" / "zz-skill")], 2,
         has=["plugin.json"])

    (repo / "elsewhere" / "demo" / ".claude-plugin").mkdir(parents=True)
    (repo / "elsewhere" / "demo" / ".claude-plugin" / "plugin.json").write_text("{}")
    case("scaffold: a pack-shaped folder outside packs/: blocked", script,
         ["scaffold", "zz-skill", "--pack", "demo", "--into", str(repo / "elsewhere" / "demo" / "skills" / "zz-skill")], 2,
         has=["--into must be"])
    case("scaffold: pack name with dots: blocked", script,
         ["scaffold", "zz-skill", "--pack", "..", "--into", str(demo / ".claude-plugin" / ".." / "skills" / "zz-skill")], 2,
         has=["must be lower case"])
    RESULTS["run"] += 1
    if (repo / "elsewhere" / "demo" / "skills").exists() or (demo / "skills" / "zz-skill").exists():
        RESULTS["wrong"] += 1
        print("BAD scaffold wrote after a refused --into")
    else:
        print("ok  nothing written after the refused --into cases")

    case("check: bad skill fails with validator lines", script, ["check", str(demo / "skills" / "bad-skill")], 1,
         has=["validator: FAIL demo/bad-skill", "pressure word", "'Done when' must come before 'Steps'", "no argparse"])
    case("check: fresh scaffold fails on to-do markers and placeholders", script, ["check", str(new)], 1,
         has=["to-do markers left", "template placeholders"])
    good = demo / "skills" / "good-one"
    shutil.copytree(pack / "skills" / "skill-forge", good)
    sk = (good / "SKILL.md").read_text().replace("name: skill-forge", "name: good-one").replace("pack: evolve", "pack: demo")
    (good / "SKILL.md").write_text(sk)
    shutil.copy(pack / "tests" / "skill-forge.json", demo / "tests" / "good-one.json")
    case("check: a finished skill passes", script, ["check", str(good)], 0, has=["validator: ok", "passes the validator"])
    case("check: folder without SKILL.md: blocked", script, ["check", str(root / "empty-dir")], 2, has=["no SKILL.md"])
    lone = root / "lone" / "skills" / "solo"
    lone.mkdir(parents=True)
    (lone / "SKILL.md").write_text("---\nname: solo\n---\n")
    case("check: --repo without a validator: blocked", script, ["check", str(lone), "--repo", str(root / "empty-dir")], 2,
         has=["no tools/validate.py"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
