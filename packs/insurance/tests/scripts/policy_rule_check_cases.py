#!/usr/bin/env python3
"""Run policy-rule-check's script on small made-up rule tables and compare each exit code with the expected one.

  policy_rule_check_cases.py <path to packs/insurance> <parent folder>

A NEW folder <parent>/insurance-policy-rule-check/ is made (the run refuses if it exists) and filled with CSV rule
tables and spec files built here. Each case prints one line: ok or BAD, the label, the exit code. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All data is made up.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = "rule_id,region,cover,age_min,age_max,factor"
GOOD = [
    "R1,north,basic,18,40,1.0", "R2,north,basic,41,80,1.2",
    "R3,north,plus,18,80,1.4",
    "R4,south,*,18,80,1.1",
]
SPEC = {"id": "rule_id", "bands": {"age": {"min": "18", "max": "80"}},
        "keys": {"region": ["north", "south"], "cover": ["basic", "plus"]}}


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def table(work, name, rows, head=HEAD):
    return write(work / f"{name}.csv", "\n".join([head] + list(rows)) + "\n")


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
    ap.add_argument("pack", help="path to packs/insurance")
    ap.add_argument("parent", help="folder in which a new run folder is made")
    args = ap.parse_args()
    script = pathlib.Path(args.pack) / "skills" / "policy-rule-check" / "scripts" / "policy_rule_check.py"
    work = pathlib.Path(args.parent) / "insurance-policy-rule-check"
    if work.exists():
        print(f"{work} already exists; give a new parent folder")
        sys.exit(2)
    work.mkdir(parents=True)
    spec = write(work / "spec.json", json.dumps(SPEC))
    full = ["--band", "age=18:80", "--key", "region=north,south", "--key", "cover=basic,plus"]

    case("help", script, ["--help"], 0, has=["exactly one rule"])
    case("clean table passes", script, [table(work, "good", GOOD), "--spec", spec], 0,
         has=["combinations checked", "0 gaps, 0 overlaps"])
    case("clean table passes with flags", script, [table(work, "good2", GOOD)] + full, 0)

    case("gap inside a band", script, [table(work, "gap", GOOD[:1] + ["R2,north,basic,45,80,1.2"] + GOOD[2:]),
                                       "--spec", spec], 1,
         has=["no rule for cover basic, region north, age 41 to 44"])
    case("gap at the top edge", script, [table(work, "top", GOOD[:3] + ["R4,south,*,18,70,1.1"]), "--spec", spec], 1,
         has=["region south, age 71 to 80"])
    case("gap at the bottom edge", script, [table(work, "bottom", ["R1,north,basic,21,40,1.0"] + GOOD[1:]),
                                            "--spec", spec], 1, has=["age 18 to 20"])
    case("overlap names both rules", script, [table(work, "ovl", ["R1,north,basic,18,45,1.0"] + GOOD[1:]),
                                              "--spec", spec], 1,
         has=["age 41 to 45 matches rules R1, R2"])
    case("overlap with the same result is noted", script,
         [table(work, "same", GOOD + ["R5,south,basic,30,40,1.1"]), "--spec", spec], 1, has=["(same result)"])
    case("missing value combination is a gap", script, [table(work, "combo", GOOD[:2] + GOOD[3:]), "--spec", spec], 1,
         has=["no rule for cover plus, region north, age 18 to 80"])
    case("declared region with no rule is a gap", script,
         [table(work, "east", GOOD), "--band", "age=18:80", "--key", "region=north,south,east",
          "--key", "cover=basic,plus"], 1, has=["region east"])
    case("value outside the list fails", script, [table(work, "west", GOOD + ["R9,west,basic,18,80,1"]),
                                                  "--spec", spec], 1, has=["'west' is not in the declared list"])
    case("min above max fails", script, [table(work, "inv", GOOD + ["R9,south,basic,60,30,1"]), "--spec", spec], 1,
         has=["min 60 is above max 30"])
    case("duplicate rule id fails", script, [table(work, "dup", GOOD[:3] + ["R3,south,*,18,80,1.1"]),
                                             "--spec", spec], 1, has=["duplicate rule id R3"])
    case("multi-value cell covers both", script,
         [table(work, "multi", GOOD[:3] + ["R4,south,basic|plus,18,80,1.1"]), "--spec", spec], 0)

    sih = "rule_id,region,sum_insured_min,sum_insured_max,rate"
    si = ["H1,north,0,500000,0.004", "H2,north,500000,2000000,0.003", "H3,south,0,2000000,0.004"]
    sargs = ["--band", "sum_insured=0:2000000", "--key", "region=north,south"]
    case("exclusive bounds pass", script, [table(work, "si", si, sih)] + sargs + ["--upper", "exclusive"], 0)
    case("inclusive bounds see edge overlap and warn", script, [table(work, "si2", si, sih)] + sargs, 1,
         has=["sum_insured 500000 matches rules H1, H2", "--upper exclusive"])
    case("exclusive gap is reported", script,
         [table(work, "si3", ["H1,north,0,400000,0.004"] + si[1:], sih)] + sargs + ["--upper", "exclusive"], 1,
         has=["sum_insured 400000 up to 500000"])
    case("open upper bound reaches the edge", script,
         [table(work, "open", ["H1,north,0,500000,0.004", "H2,north,500000,,0.003", "H3,south,,,0.004"], sih)]
         + sargs + ["--upper", "exclusive"], 0)
    case("money step 0.01", script,
         [table(work, "cents", ["H1,north,0,999.99,1", "H2,north,1000,5000,2", "H3,south,0,5000,1"], sih),
          "--band", "sum_insured=0:5000", "--key", "region=north,south", "--step", "0.01"], 0)

    case("no range given is not verified", script, [table(work, "nr", GOOD), "--key", "region", "--key", "cover"], 2,
         has=["NOT VERIFIED age", "NOT VERIFIED region"])
    case("fail outranks not verified", script,
         [table(work, "nr2", GOOD[:1] + ["R2,north,basic,45,80,1.2"] + GOOD[2:]), "--key", "region", "--key", "cover"],
         1, has=["age 41 to 44", "NOT VERIFIED"])
    case("unreadable bound is not verified", script,
         [table(work, "bad", GOOD + ["R9,south,basic,eighteen,80,1"]), "--spec", spec], 2,
         has=["unreadable age bound 'eighteen'"])
    case("unreadable rule left out leaves a gap", script,
         [table(work, "bad2", GOOD[:3] + ["R4,south,plus,18,80,1.1", "R9,south,basic,x,80,1"]), "--spec", spec], 1,
         has=["NOT VERIFIED rule R9", "cover basic, region south, age 18 to 80"])
    case("too many combinations is not verified", script,
         [table(work, "big", GOOD), "--spec", spec, "--max-cells", "3"], 2, has=["more than --max-cells 3"])

    case("missing file is blocked", script, [work / "nope.csv", "--spec", spec], 2, has=["does not exist"])
    case("empty table is blocked", script, [table(work, "empty", []), "--spec", spec], 2, has=["blocked: no rules"])
    case("no key columns is blocked", script, [table(work, "nokeys", ["a,1"], "name,value")], 2,
         has=["blocked: no keys found"])
    case("unknown key column is blocked", script, [table(work, "nk", GOOD), "--key", "state=a,b"], 2,
         has=["'state' is not a column"])
    case("band in spec with no columns is blocked", script, [table(work, "nb", GOOD), "--band", "weight=0:100"], 2,
         has=["band 'weight' has no column pair"])

    out = work / "findings.csv"
    case("--out writes findings", script, [table(work, "o", GOOD[:2] + GOOD[3:]), "--spec", spec, "--out", out], 1,
         has=["Wrote 1 findings"])
    case("--out refuses to overwrite", script, [work / "good.csv", "--spec", spec, "--out", out], 2,
         has=["already exists"])
    before = (work / "good.csv").read_text()
    case("input is unchanged", script, [work / "good.csv", "--spec", spec], 0)
    if (work / "good.csv").read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    sys.exit(1 if RESULTS["wrong"] else 0)


if __name__ == "__main__":
    main()
