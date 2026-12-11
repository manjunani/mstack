#!/usr/bin/env python3
"""Run leave-balance-check's script on small made-up leave balance files and compare each exit code with the expected one.

  leave_balance_check_cases.py <path to packs/payroll> <parent folder>

A NEW folder <parent>/payroll-leave-balance-check/ is made (the run refuses if it exists) and filled with CSV
balances and JSON policies built here. Each check prints one line: ok or BAD, the label, the exit code and the
expected one. A check can also require text in the output, or forbid it, and the last line must be a RESULT or
blocked line that fits the exit code. The script exits 1 when any check is wrong. All ids and numbers are made
up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["employee_id", "leave_type", "period", "fte", "opening", "accrual", "taken", "adjustment", "reason", "closing"]

POLICY = {
    "policy": "Test policy", "version": "t-1", "year_start_month": 1,
    "leave_types": {
        "ANNUAL": {"accrual_per_period": "2", "pro_rata_by_fte": True, "carry_over_cap": "5", "max_balance": "20",
                   "allow_negative": False},
        "SICK": {"accrual_per_period": {"value": "1", "source": "test", "checked": "2026-12-10", "verified": False},
                 "pro_rata_by_fte": False, "allow_negative": True, "negative_limit": "-2"},
    },
}


def row(emp, period, opening, accrual, taken, closing, ltype="ANNUAL", fte="1", adjustment="0", reason=""):
    return dict(employee_id=emp, leave_type=ltype, period=period, fte=fte, opening=opening, accrual=accrual,
                taken=taken, adjustment=adjustment, reason=reason, closing=closing)


def good():
    """Rows that roll forward and meet POLICY (no year start inside)."""
    return [row("E1", "2026-02", "3.00", "2.00", "1.00", "4.00"),
            row("E1", "2026-03", "4.00", "2.00", "0", "6.00"),
            row("E2", "2026-02", "1.00", "1.00", "0", "2.00", fte="0.5"),
            row("E2", "2026-03", "2.00", "1.00", "2.50", "0.50", fte="0.5"),
            row("E1", "2026-02", "0", "1", "2", "-1.00", ltype="SICK"),
            row("E1", "2026-03", "-1.00", "1", "0", "0", ltype="SICK")]


def write_csv(path, rows, head=HEAD):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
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
    script = (args.pack / "skills" / "leave-balance-check" / "scripts" / "leave_balance_check.py").resolve()
    work = args.parent / "payroll-leave-balance-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    pol = work / "policy.json"
    pol.write_text(json.dumps(POLICY))
    P = ["--policy", pol]

    case("help", script, ["--help"], 0, has=["Exit codes", "carry_over_cap"])

    f = write_csv(work / "good.csv", good())
    case("clean balances pass", script, [f] + P, 0,
         has=["RESULT pass", "6 of 6 readable rows add up", "continuity ok", "version t-1", "verified false"],
         lacks=["FAIL"])
    before = f.read_bytes()
    case("input file left unchanged", script, [f] + P, 0)
    if f.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file was changed by the script")

    rows = good()
    rows[0]["closing"] = "4.50"
    rows[1]["opening"] = "4.50"
    rows[1]["closing"] = "6.50"
    f = write_csv(work / "closing.csv", rows)
    case("closing that does not roll forward fails", script, [f] + P, 1,
         has=["FAIL E1 ANNUAL 2026-02 (row 2): closing says 4.50", "= 4.00 (off by 0.50)"],
         lacks=["E1 ANNUAL 2026-03 (row 3): opening"])

    rows = good()
    rows[1]["opening"] = "5.00"
    rows[1]["closing"] = "7.00"
    f = write_csv(work / "continuity.csv", rows)
    case("opening not following last closing fails", script, [f] + P, 1,
         has=["opening 5.00 does not follow the closing 4.00 of 2026-02", "continuity broken"])

    rows = good() + [row("E1", "2026-03", "4.00", "2.00", "0", "6.00")]
    f = write_csv(work / "dup.csv", rows)
    case("duplicate period fails", script, [f] + P, 1, has=["duplicate of row 3"])

    rows = good()
    rows[0]["taken"] = "-1.00"
    rows[0]["closing"] = "6.00"
    rows[1]["opening"] = "6.00"
    rows[1]["closing"] = "8.00"
    f = write_csv(work / "neg-taken.csv", rows)
    case("negative taken fails", script, [f] + P, 1, has=["taken is negative"])

    rows = good()
    rows[0]["accrual"] = "2.50"
    rows[0]["closing"] = "4.50"
    rows[1]["opening"] = "4.50"
    rows[1]["closing"] = "6.50"
    f = write_csv(work / "accrual.csv", rows)
    case("accrual above the policy rate fails", script, [f] + P, 1,
         has=["accrual 2.50, the policy gives 2.00"], lacks=["closing says"])

    rows = good()
    rows[2]["accrual"] = "2.00"
    rows[2]["closing"] = "3.00"
    rows[3]["opening"] = "3.00"
    rows[3]["closing"] = "1.50"
    f = write_csv(work / "prorata.csv", rows)
    case("part-timer given full accrual fails", script, [f] + P, 1, has=["the policy gives 1.00 (2 x fte 0.5)"])

    rows = good()
    rows[3]["taken"] = "3.50"
    rows[3]["closing"] = "-0.50"
    f = write_csv(work / "neg-annual.csv", rows)
    case("negative balance not allowed fails", script, [f] + P, 1,
         has=["closing -0.50 is negative; the policy does not allow negative ANNUAL"])

    rows = good()
    rows[5]["taken"] = "2.50"
    rows[5]["closing"] = "-2.50"
    f = write_csv(work / "neg-limit.csv", rows)
    case("below negative limit fails", script, [f] + P, 1, has=["below the negative limit -2.00"],
         lacks=["E1 SICK 2026-02 (row 6): closing"])

    rows = [row("E5", "2025-12", "6.00", "2.00", "0", "8.00"), row("E5", "2026-01", "8.00", "2.00", "0", "10.00")]
    f = write_csv(work / "carry-high.csv", rows)
    case("carry-over above the cap fails", script, [f] + P, 1,
         has=["opening 8.00 is above the carry-over cap 5.00", "expected 5.00"], lacks=["does not follow"])

    rows = [row("E5", "2025-12", "6.00", "2.00", "0", "8.00"), row("E5", "2026-01", "3.00", "2.00", "0", "5.00")]
    f = write_csv(work / "carry-low.csv", rows)
    case("carry-over below the capped amount fails", script, [f] + P, 1,
         has=["opening 3.00 does not follow the closing 8.00 of 2025-12 capped at 5.00 (expected 5.00)"])

    rows = [row("E5", "2025-12", "6.00", "2.00", "0", "8.00"), row("E5", "2026-01", "5.00", "2.00", "0", "7.00")]
    f = write_csv(work / "carry-ok.csv", rows)
    case("carry-over capped correctly passes", script, [f] + P, 0,
         has=["3.00 above the carry-over cap of 5.00 was not carried"])

    rows = [row("E6", "2026-02", "18.00", "2.00", "0", "20.00"), row("E6", "2026-03", "20.00", "2.00", "0", "22.00")]
    f = write_csv(work / "max.csv", rows)
    case("balance above maximum fails", script, [f] + P, 1, has=["closing 22.00 is above the maximum balance 20.00"],
         lacks=["closing 20.00 is above"])

    rows = good()
    rows[1]["adjustment"] = "1.00"
    rows[1]["closing"] = "7.00"
    f = write_csv(work / "adj.csv", rows)
    case("adjustment without reason is a warning only", script, [f] + P, 0, has=["adjustment of 1.00 has no reason"])

    rows = good()
    rows[0]["closing"] = "4.01"
    rows[1]["opening"] = "4.01"
    rows[1]["closing"] = "6.01"
    f = write_csv(work / "cent.csv", rows)
    case("one-unit rounding accepted", script, [f] + P, 0, has=["rounding difference of 0.01 accepted"])
    case("zero tolerance fails the cent", script, [f, "--tolerance", "0"] + P, 1, has=["off by 0.01"])

    rows = good()
    rows[1]["period"] = "2026-05"
    f = write_csv(work / "gap.csv", rows)
    case("missing month is a warning", script, [f] + P, 0, has=["no row between 2026-02 and 2026-05"])

    f = write_csv(work / "good2.csv", good())
    case("no policy is not verified", script, [f], 2,
         has=["policy: none given", "no --policy file", "closing -1.00 is negative; no policy"])

    rows = good() + [row("E1", "2026-02", "0", "0.5", "0", "0.50", ltype="STUDY")]
    f = write_csv(work / "study.csv", rows)
    case("leave type not in policy is not verified", script, [f] + P, 2,
         has=["leave type STUDY: not in the policy file"])

    pol2 = work / "policy-no-accrual.json"
    p2 = json.loads(json.dumps(POLICY))
    del p2["leave_types"]["SICK"]["accrual_per_period"]
    pol2.write_text(json.dumps(p2))
    case("rule missing from policy is not verified", script, [work / "good.csv", "--policy", pol2], 2,
         has=["no accrual_per_period for SICK"])

    rows = good()
    rows[2]["fte"] = ""
    f = write_csv(work / "nofte.csv", rows)
    case("pro rata without fte is not verified", script, [f] + P, 2, has=["pro rata by FTE but no fte value"])

    rows = good()
    rows[0]["taken"] = "one"
    f = write_csv(work / "unreadable.csv", rows)
    case("unreadable number is not verified", script, [f] + P, 2, has=["unreadable taken 'one'"])

    rows = good()
    rows[0]["period"] = "Feb 2026"
    f = write_csv(work / "badperiod.csv", rows)
    case("unreadable period is not verified", script, [f] + P, 2, has=["continuity was not checked"])

    pol3 = work / "policy-no-cap.json"
    p3 = json.loads(json.dumps(POLICY))
    del p3["leave_types"]["ANNUAL"]["carry_over_cap"]
    pol3.write_text(json.dumps(p3))
    case("year-start drop with no cap is not verified", script, [work / "carry-ok.csv", "--policy", pol3], 2,
         has=["at the start of the leave year; no carry_over_cap for ANNUAL"])

    case("missing file is blocked", script, [work / "nope.csv"] + P, 2, has=["blocked:", "does not exist"])
    empty = work / "empty.csv"
    empty.write_text(",".join(HEAD) + "\n")
    case("no rows is blocked", script, [empty] + P, 2, has=["blocked: no balance rows"])

    head = ["Staff #", "Leave", "Month", "FTE", "Opening", "Accrual", "Taken", "Adjustment", "Reason", "Balance c/f x"]
    rows = [dict(zip(head, [r[h] for h in HEAD])) for r in good()]
    f = write_csv(work / "odd.csv", rows, head)
    case("unmapped columns are blocked", script, [f] + P, 2, has=["columns seen: Staff #", "--map employee="])
    case("--map names the columns", script,
         [f, "--map", "employee=Staff #", "--map", "closing=Balance c/f x", "--map", "period=Month"] + P, 0)
    case("bad --map is blocked", script, [f, "--map", "staff=Staff #"] + P, 2, has=["not a canonical name"])

    bad = work / "bad-policy.json"
    bad.write_text("{not json")
    case("unreadable policy is blocked", script, [work / "good.csv", "--policy", bad], 2,
         has=["blocked: cannot read the policy file"])
    bad2 = work / "bad-policy2.json"
    bad2.write_text(json.dumps({"leave_types": {"ANNUAL": {"allow_negative": "no"}}}))
    case("policy with a non-boolean flag is blocked", script, [work / "good.csv", "--policy", bad2], 2,
         has=["not true or false"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
