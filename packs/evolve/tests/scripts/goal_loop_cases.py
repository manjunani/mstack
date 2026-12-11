#!/usr/bin/env python3
"""Run the goal-loop skill's script through whole loops on throwaway folders and compare each exit code.

  goal_loop_cases.py <path to packs/evolve> <parent folder>

A NEW folder <parent>/evolve-goal-loop/ is made (the run refuses if it exists). Each case runs one loop.py
command and prints one line: ok or BAD, the label, the exit code. A case can require text in the output or
forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The script exits 1
when any case is wrong. Nothing outside <parent> is written. No network.
"""
import argparse
import json
import pathlib
import subprocess
import sys
import time

RESULTS = {"run": 0, "wrong": 0}


def note(label, ok, detail=""):
    RESULTS["run"] += 1
    if ok:
        print(f"ok  {label}")
    else:
        RESULTS["wrong"] += 1
        print(f"BAD {label}" + (f": {detail}" if detail else ""))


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


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", type=pathlib.Path)
    parser.add_argument("parent", type=pathlib.Path)
    args = parser.parse_args()
    script = (args.pack / "skills" / "goal-loop" / "scripts" / "loop.py").resolve()
    root = args.parent / "evolve-goal-loop"
    if root.exists():
        print(f"{root} exists; remove it or give another parent folder")
        return 2
    root.mkdir(parents=True)
    root = root.resolve()

    helped = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    note("help", helped.returncode == 0 and "Exit codes" in helped.stdout)

    # --- start ---------------------------------------------------------------------------------------
    work = root / "work"
    work.mkdir()
    led = root / "goals" / "main.json"
    case("start: new ledger, next is plan", script,
         ["start", "make", "ok.txt", "--done", "test -f ok.txt", "--ledger", str(led), "--max-rounds", "2",
          "--max-replans", "1", "--workdir", str(work)], 2, has=["next: plan", "plan round 1", "done-check 1: test -f ok.txt"])
    before = led.read_bytes()
    case("start: existing ledger refused", script,
         ["start", "other goal", "--done", "true", "--ledger", str(led)], 2, has=["exists", "never overwritten"])
    note("start: existing ledger unchanged", led.read_bytes() == before)
    case("start: empty goal blocked", script, ["start", " ", "--done", "true", "--ledger", str(root / "e.json")], 2,
         has=["goal text is empty"])
    case("start: zero rounds blocked", script,
         ["start", "g", "--done", "true", "--ledger", str(root / "z.json"), "--max-rounds", "0"], 2, has=["--max-rounds"])
    case("start: missing workdir blocked", script,
         ["start", "g", "--done", "true", "--ledger", str(root / "w.json"), "--workdir", str(root / "nope")], 2,
         has=["is not a folder"])
    note("start: refused ledgers not written",
         not any((root / n).exists() for n in ("e.json", "z.json", "w.json")))

    # --- baseline check and order rules ---------------------------------------------------------------
    case("check: baseline fails, not verified", script, ["check", "--ledger", str(led)], 2,
         has=["FAIL", "`test -f ok.txt` exit 1", "0 of 1 done-check(s) pass", "next: plan"])
    data = json.loads(led.read_text())
    note("check: exit code and round recorded", data["checks"][0]["results"][0]["exit"] == 1 and data["checks"][0]["round"] == 0)
    case("record: before any plan blocked", script, ["record", "--ledger", str(led), "--step", "1", "--status", "done"], 2,
         has=["no plan yet"])
    case("plan: round 1 recorded, do step 1", script,
         ["plan", "--ledger", str(led), "--step", "write ok.txt", "--step", "check its content"], 2,
         has=["plan recorded for round 1: 2 step(s)", "do step 1 of round 1: write ok.txt"])
    case("plan: not due while steps are pending", script, ["plan", "--ledger", str(led), "--step", "x"], 2,
         has=["a plan is not due", "needs a step recorded failed"])
    case("record: step out of range blocked", script, ["record", "--ledger", str(led), "--step", "3", "--status", "done"], 2,
         has=["not in the current plan"])
    case("record: failed step without note blocked", script,
         ["record", "--ledger", str(led), "--step", "1", "--status", "failed"], 2, has=["needs --note"])
    case("record: step 1 failed, next is replan", script,
         ["record", "--ledger", str(led), "--step", "1", "--status", "failed", "--note", "permission denied: ok.txt"], 2,
         has=["next: replan", "replan 1 of 1", "permission denied: ok.txt"])
    case("next: replan after a failure", script, ["next", "--ledger", str(led)], 2,
         has=["next: replan", "round 1 step 1 (write ok.txt): permission denied"])
    case("record: more steps after a failure blocked", script,
         ["record", "--ledger", str(led), "--step", "2", "--status", "done"], 2, has=["replan before recording"])
    case("plan: replan accepted", script, ["plan", "--ledger", str(led), "--step", "write ok.txt with sudo-free path"], 2,
         has=["round 1, replan 1", "do step 1 of round 1: write ok.txt with sudo-free path"])
    case("record: replanned step fails again, replan limit blocked", script,
         ["record", "--ledger", str(led), "--step", "1", "--status", "failed", "--note", "still denied"], 2,
         has=["replan limit (1) reached", "last failure: round 1 step 1", "still denied"])
    case("next: still blocked at the replan limit", script, ["next", "--ledger", str(led)], 2, has=["replan limit (1) reached"])
    case("plan: refused at the replan limit", script, ["plan", "--ledger", str(led), "--step", "again"], 2,
         has=["replan limit"])

    # --- round limit ---------------------------------------------------------------------------------
    led2 = root / "goals" / "rounds.json"
    case("start: second loop", script, ["start", "never", "--done", "test -f never.txt", "--ledger", str(led2),
                                         "--max-rounds", "2", "--workdir", str(work)], 2)
    case("plan: round 1", script, ["plan", "--ledger", str(led2), "--step", "try once"], 2, has=["do step 1"])
    case("record: done, next is check", script, ["record", "--ledger", str(led2), "--step", "1", "--status", "done"], 2,
         has=["next: check", "run the done-checks"])
    case("plan: not due before the check", script, ["plan", "--ledger", str(led2), "--step", "x"], 2, has=["not due"])
    case("check: fails, next plans round 2 from it", script, ["check", "--ledger", str(led2)], 2,
         has=["next: plan", "plan round 2 from the failing done-check(s): `test -f never.txt` exit 1"])
    case("plan: round 2", script, ["plan", "--ledger", str(led2), "--step", "try twice"], 2, has=["plan recorded for round 2"])
    case("record: round 2 done", script, ["record", "--ledger", str(led2), "--step", "1", "--status", "done"], 2,
         has=["next: check"])
    case("check: fails at the round limit, blocked", script, ["check", "--ledger", str(led2)], 2,
         has=["round limit (2) reached", "last failure: `test -f never.txt` exit 1"])
    case("next: blocked at the round limit", script, ["next", "--ledger", str(led2)], 2, has=["round limit (2) reached"])
    case("plan: refused at the round limit", script, ["plan", "--ledger", str(led2), "--step", "x"], 2, has=["round limit"])
    case("report: history and blocked state", script, ["report", "--ledger", str(led2)], 2,
         has=["[plan]  round 1", "[plan]  round 2", "[step]  round 2 step 1: done", "[check] round 2: 0 of 1 pass",
              "used: 2 round(s), 0 replan(s)", "round limit (2) reached"])

    # --- a loop that reaches pass ---------------------------------------------------------------------
    led3 = root / "goals" / "pass.json"
    plan_md = root / "plan.md"
    plan_md.write_text("# Plan: two files\n\nGoal: a and b exist\n\n## Task 1: create a.txt\n\nFiles: a.txt (new)\n\n"
                       "## Task 2: create b.txt\n\nFiles: b.txt (new)\n", encoding="utf-8")
    case("start: two done-checks", script, ["start", "a and b", "--done", "test -f a.txt", "--done", "test -f b.txt",
                                            "--ledger", str(led3), "--workdir", str(work)], 2)
    case("plan: --from-plan reads task headings", script, ["plan", "--ledger", str(led3), "--from-plan", str(plan_md)], 2,
         has=["1. create a.txt", "2. create b.txt", "do step 1 of round 1: create a.txt"])
    (work / "a.txt").write_text("a")
    case("record: step 1 done, next is step 2", script,
         ["record", "--ledger", str(led3), "--step", "1", "--status", "done", "--note", "wrote a.txt"], 2,
         has=["do step 2 of round 1: create b.txt"])
    case("record: same step twice blocked", script, ["record", "--ledger", str(led3), "--step", "1", "--status", "done"], 2,
         has=["already recorded"])
    case("check: mid-round, one of two fails", script, ["check", "--ledger", str(led3)], 2,
         has=["1 of 2 done-check(s) pass", "`test -f b.txt` exit 1", "next: do", "do step 2"], lacks=["RESULT pass"])
    (work / "b.txt").write_text("b")
    case("record: step 2 done, next is check", script, ["record", "--ledger", str(led3), "--step", "2", "--status", "done"], 2,
         has=["next: check"])
    case("check: both pass, goal done", script, ["check", "--ledger", str(led3)], 0, has=["2 of 2 done-check(s) pass"])
    case("next: pass after the passing check", script, ["next", "--ledger", str(led3)], 0, has=["goal done"])
    case("plan: refused once the goal is done", script, ["plan", "--ledger", str(led3), "--step", "x"], 2,
         has=["already done"])
    case("report: pass", script, ["report", "--ledger", str(led3)], 0, has=["[check] round 1: 2 of 2 pass", "goal done"])
    case("plan: --from-plan without task headings blocked", script,
         ["plan", "--ledger", str(led2), "--from-plan", str(led2)], 2)

    # --- baseline already done -------------------------------------------------------------------------
    led4 = root / "goals" / "already.json"
    case("start: goal already met", script, ["start", "a exists", "--done", "test -f a.txt", "--ledger", str(led4),
                                             "--workdir", str(work)], 2)
    case("check: baseline pass, nothing to do (runs in --workdir, not the caller's folder)", script,
         ["check", "--ledger", str(led4)], 0, cwd=str(root),
         has=["nothing to do", "goal done"])

    # --- tampering -----------------------------------------------------------------------------------
    led5 = root / "goals" / "tamper.json"
    case("start: loop to tamper with", script, ["start", "t", "--done", "test -f never.txt", "--ledger", str(led5),
                                                "--workdir", str(work)], 2)
    data = json.loads(led5.read_text())
    data["done_checks"] = ["true"]
    led5.write_text(json.dumps(data))
    for cmd in ("check", "next", "report"):
        case(f"tampered done-checks: {cmd} blocked", script, [cmd, "--ledger", str(led5)], 2,
             has=["changed since start"], lacks=["RESULT pass"])
    case("tampered done-checks: plan blocked", script, ["plan", "--ledger", str(led5), "--step", "x"], 2,
         has=["changed since start"])
    note("tampered check command was not run", not json.loads(led5.read_text()).get("checks"))
    led6 = root / "goals" / "limits.json"
    case("start: loop whose limits get raised", script, ["start", "t", "--done", "false", "--ledger", str(led6),
                                                        "--max-rounds", "1", "--workdir", str(work)], 2)
    data = json.loads(led6.read_text())
    data["limits"]["max_rounds"] = 99
    led6.write_text(json.dumps(data))
    case("tampered limits: next blocked", script, ["next", "--ledger", str(led6)], 2, has=["changed since start"])

    # --- timeouts and odd checks -----------------------------------------------------------------------
    led7 = root / "goals" / "slow.json"
    case("start: slow done-check", script, ["start", "slow", "--done", "sleep 6", "--done", "true", "--ledger", str(led7),
                                            "--timeout", "1", "--workdir", str(work)], 2)
    t0 = time.monotonic()
    case("check: timeout counts as failing", script, ["check", "--ledger", str(led7)], 2,
         has=["TIMEOUT", "`sleep 6` timed out", "1 of 2 done-check(s) pass"])
    took = time.monotonic() - t0
    note(f"check: timeout stopped the command ({took:.1f}s)", took < 5, f"took {took:.1f}s")
    data = json.loads(led7.read_text())
    res = data["checks"][0]["results"][0]
    note("check: timeout recorded in the ledger", res["timed_out"] is True and res["exit"] is None and res["passed"] is False)
    led8 = root / "goals" / "missing-tool.json"
    case("start: done-check calls a missing tool", script,
         ["start", "m", "--done", "no-such-tool-xyz --version", "--ledger", str(led8), "--workdir", str(work)], 2)
    case("check: missing tool is a failing check, not a pass", script, ["check", "--ledger", str(led8)], 2,
         has=["exit 127"], lacks=["RESULT pass"])
    led9 = root / "goals" / "output.json"
    case("start: noisy done-check", script, ["start", "o", "--done", "for i in $(seq 1 40); do echo line$i; done; exit 3",
                                             "--ledger", str(led9), "--workdir", str(work)], 2)
    case("check: last lines of output shown", script, ["check", "--ledger", str(led9)], 2, has=["line40", "exit 3"],
         lacks=["line1\n"])
    tail = json.loads(led9.read_text())["checks"][0]["results"][0]["tail"]
    note("check: tail kept short in the ledger", len(tail) <= 15 and tail[-1] == "line40", str(tail[-3:]))

    # --- checker cases: holes found by the independent check -------------------------------------------
    chk = root / "checker"
    for bad_t in ("nan", "inf"):
        case(f"start: --timeout {bad_t}: blocked", script, ["start", "t", "--done", "false", "--ledger", str(chk / f"t-{bad_t}.json"),
                                                         "--timeout", bad_t, "--workdir", str(work)], 2, has=["--timeout a number"])
    note("no ledger written for a bad --timeout", not (chk / "t-nan.json").exists() and not (chk / "t-inf.json").exists())
    led10 = chk / "fake-pass.json"
    case("start: loop whose check result gets faked", script, ["start", "t", "--done", "false", "--ledger", str(led10),
                                                               "--workdir", str(work)], 2)
    data = json.loads(led10.read_text())
    data["checks"].append({"seq": 99, "at": "2026-12-11T10:00:00", "round": 0, "passed": True,
                           "results": [{"cmd": "false", "exit": 0, "timed_out": False, "tail": [], "passed": True}]})
    led10.write_text(json.dumps(data))
    case("hand-added passing check: next blocked, not pass", script, ["next", "--ledger", str(led10)], 2,
         has=["edited outside loop.py"], lacks=["RESULT pass"])
    led11 = chk / "replans.json"
    case("start: loop whose replan counter gets reset", script, ["start", "t", "--done", "false", "--ledger", str(led11),
                                                                 "--max-replans", "0", "--workdir", str(work)], 2)
    case("plan round 1", script, ["plan", "--ledger", str(led11), "--step", "s"], 2)
    case("step 1 failed: replan limit 0 reached", script,
         ["record", "--ledger", str(led11), "--step", "1", "--status", "failed", "--note", "boom"], 2, has=["replan limit (0)"])
    data = json.loads(led11.read_text())
    data["replans"] = -5
    led11.write_text(json.dumps(data))
    case("hand-lowered replan counter: blocked", script, ["plan", "--ledger", str(led11), "--step", "again"], 2,
         has=["edited outside loop.py"])
    led12 = chk / "neighbour.json"
    neighbour = chk / "neighbour.json.tmp"
    neighbour.write_text("the user's own file\n")
    case("start: ledger next to a user's .tmp file", script, ["start", "t", "--done", "true", "--ledger", str(led12),
                                                              "--workdir", str(work)], 2)
    case("check: writes the ledger", script, ["check", "--ledger", str(led12)], 0)
    note("a file named <ledger>.tmp is left unchanged", neighbour.read_text() == "the user's own file\n")
    note("no temporary files left behind", sorted(p.name for p in chk.iterdir()) ==
         sorted(["fake-pass.json", "replans.json", "neighbour.json", "neighbour.json.tmp"]))

    # --- bad ledgers ---------------------------------------------------------------------------------
    case("next: missing ledger blocked", script, ["next", "--ledger", str(root / "nope.json")], 2, has=["no ledger"])
    bad = root / "bad.json"
    bad.write_text("{not json")
    case("next: unreadable ledger blocked", script, ["next", "--ledger", str(bad)], 2, has=["cannot read ledger"])
    other = root / "other.json"
    other.write_text(json.dumps({"tool": "something-else"}))
    case("check: foreign JSON blocked", script, ["check", "--ledger", str(other)], 2, has=["not a goal-loop ledger"])
    note("foreign JSON left unchanged", json.loads(other.read_text()) == {"tool": "something-else"})
    note("only ledgers written in goals/", sorted(p.name for p in (root / "goals").iterdir()) ==
         sorted(["main.json", "rounds.json", "pass.json", "already.json", "tamper.json", "limits.json", "slow.json",
                 "missing-tool.json", "output.json"]))

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
