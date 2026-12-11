#!/usr/bin/env python3
"""Run spc-check's script on small made-up measurement files and compare each exit code with the expected one.

  spc_check_cases.py <path to packs/mfg> <parent folder>

A NEW folder <parent>/mfg-spc-check/ is made (the run refuses if it exists) and filled with CSV files built
here. Most cases use given limits (centre 0, sigma 1) so every zone is known exactly. Each case prints one line:
ok or BAD, the label and the exit code. A case can also require text in the output, or forbid it, and the last
line must be a RESULT or blocked line that fits the exit code. The last line printed is "<n> checks, <w> wrong";
the script exits 1 when any case is wrong. All data is made up. No network.
"""
import argparse
import csv
import hashlib
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
SIG = ["--center", "0", "--sigma", "1"]


def alt(n, a=0.5):
    """n points alternating +a, -a: never breaks a rule against centre 0, sigma 1."""
    return [a if i % 2 == 0 else -a for i in range(n)]


def write_csv(path, values, head=("sample", "value"), labels=None):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        for i, v in enumerate(values):
            lab = labels[i] if labels else f"S{i + 1:02d}"
            w.writerow([lab, v])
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
    return text


def check(label, ok, detail=""):
    RESULTS["run"] += 1
    if ok:
        print(f"ok  {label}")
    else:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: {detail}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "spc-check" / "scripts" / "spc_check.py").resolve()
    work = args.parent / "mfg-spc-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    w = lambda name, vals, **k: write_csv(work / name, vals, **k)

    case("help", script, ["--help"], 0, has=["Exit codes", "Western Electric"])

    # pass
    f = w("clean.csv", alt(24))
    case("clean data, given sigma, passes", script, [f] + SIG, 0, has=["RESULT pass", "24 points", "limits: given"],
         lacks=["FAIL"])
    stable = [0.3, -0.4, 0.6, -0.2, 0.1, -0.5, 0.4, -0.3, 0.2, -0.6, 0.5, -0.1,
              0.3, -0.4, 0.6, -0.2, 0.1, -0.5, 0.4, -0.3, 0.2, -0.6, 0.5, -0.1]
    f = w("stable.csv", [10 + v for v in stable])
    case("stable data, computed limits, passes", script, [f, "--id", "sample"], 0,
         has=["computed from points 1-24", "moving range chart", "RESULT pass"], lacks=["FAIL"])

    # rule 1
    v = alt(20); v[6] = 3.5
    f = w("r1-up.csv", v)
    case("rule 1 upper", script, [f, "--id", "sample"] + SIG, 1, has=["FAIL rule 1 (upper side): points 7 (S07)"])
    v = alt(20); v[11] = -3.2
    f = w("r1-low.csv", v)
    case("rule 1 lower", script, [f] + SIG, 1, has=["FAIL rule 1 (lower side): points 12"], lacks=["upper side"])

    # rule 2
    v = alt(20); v[4], v[5], v[6] = 2.5, 0.5, 2.5
    f = w("r2.csv", v)
    case("rule 2: 2 of 3 beyond 2 sigma", script, [f] + SIG, 1, has=["FAIL rule 2 (upper side): points 5, 7"],
         lacks=["FAIL rule 1", "FAIL rule 3", "FAIL rule 4"])
    v = alt(20); v[4], v[5], v[6] = 2.0, 0.5, 2.0
    f = w("r2-edge.csv", v)
    case("exactly 2 sigma is not beyond", script, [f] + SIG, 0, lacks=["FAIL"])

    # rule 3
    v = alt(20); v[8:13] = [1.5, 1.5, 0.5, 1.5, 1.5]
    f = w("r3.csv", v)
    case("rule 3: 4 of 5 beyond 1 sigma", script, [f] + SIG, 1, has=["FAIL rule 3 (upper side): points 9, 10, 12, 13"],
         lacks=["FAIL rule 1", "FAIL rule 2", "FAIL rule 4"])
    v = alt(20); v[8:13] = [-1.5, -1.5, -0.5, -1.5, 0.5]
    f = w("r3-short.csv", v)
    case("3 of 5 beyond 1 sigma passes", script, [f] + SIG, 0, lacks=["FAIL"])

    # rule 4
    v = alt(20); v[2:10] = [0.3] * 8
    f = w("r4.csv", v)
    case("rule 4: 8 in a row one side", script, [f] + SIG, 1,
         has=["FAIL rule 4 (upper side): points 3, 4, 5, 6, 7, 8, 9, 10"], lacks=["FAIL rule 1", "FAIL rule 3"])
    v = alt(20); v[3:10] = [-0.3] * 7
    f = w("r4-seven.csv", v)
    case("7 in a row passes", script, [f] + SIG, 0, lacks=["FAIL"])
    v = alt(20); v[2:11] = [0.3] * 4 + [0] + [0.3] * 4
    f = w("r4-centre.csv", v)
    case("a point on the centre line breaks the run", script, [f] + SIG, 0, lacks=["FAIL"])
    v = alt(20); v[3:13] = [-0.3] * 10; v[13] = 0.5
    f = w("r4-long.csv", v)
    t = case("10 in a row is one merged finding", script, [f] + SIG, 1,
             has=["FAIL rule 4 (lower side): points 4, 5, 6, 7, 8, 9, 10, 11, 12, 13"])
    check("merged finding counted once", t.count("FAIL rule 4") == 1, t.count("FAIL rule 4"))
    v = alt(20); v[2:10] = [0.3] * 8
    f = w("r4-only1.csv", v)
    case("--rules 1 skips rule 4", script, [f, "--rules", "1"] + SIG, 0, has=["rules applied: 1"], lacks=["FAIL"])
    case("unknown rule is blocked", script, [f, "--rules", "1,5"] + SIG, 2, has=["blocked: unknown rule(s) 5"])

    # given UCL/LCL
    v = [10 + x / 10 for x in alt(20)]; v[3] = 10.31
    f = w("ucl.csv", v)
    case("given UCL/LCL, point above UCL", script, [f, "--center", "10", "--ucl", "10.3", "--lcl", "9.7"], 1,
         has=["FAIL rule 1 (upper side): points 4", "UCL 10.3"])
    case("asymmetric limits noted", script, [f, "--center", "10", "--ucl", "10.4", "--lcl", "9.7"], 0,
         has=["not symmetric"])
    v = [25.4 + x / 100 for x in alt(20)]; v[4], v[6] = 25.42, 25.42
    f = w("boundary.csv", v)
    case("value on the 2 sigma line of given limits is not beyond", script,
         [f, "--center", "25.4", "--ucl", "25.43", "--lcl", "25.37"], 0, lacks=["FAIL"])
    case("LCL above centre is blocked", script, [f, "--center", "10", "--ucl", "10.3", "--lcl", "10.1"], 2,
         has=["LCL < centre < UCL"])
    case("--ucl without --center is blocked", script, [f, "--ucl", "10.3"], 2, has=["need --center"])
    case("--center alone is blocked", script, [f, "--center", "10"], 2, has=["--ucl and --lcl, or --sigma"])
    case("sigma 0 is blocked", script, [f, "--center", "10", "--sigma", "0"], 2, has=["above 0"])
    case("nan limit is blocked", script, [f, "--center", "nan", "--sigma", "1"], 2, has=["finite"])
    case("sigma with ucl is blocked", script, [f, "--center", "10", "--sigma", "1", "--ucl", "11"], 2,
         has=["not both"])

    # not verified
    v = [str(x) for x in alt(24)]; v[5] = ""
    f = w("empty-value.csv", v)
    case("empty value is not verified", script, [f] + SIG, 2, has=["NOT VERIFIED row 7", "value is empty"])
    v = [str(x) for x in alt(24)]; v[5] = "n/a"
    f = w("text-value.csv", v)
    case("text value is not verified", script, [f] + SIG, 2, has=["'n/a' is not a number"])
    v = [str(x) for x in alt(24)]; v[5] = "n/a"; v[10] = "4.0"
    f = w("text-and-fail.csv", v)
    case("a rule failure still fails with a value left out", script, [f] + SIG, 1, has=["FAIL rule 1", "NOT VERIFIED"])
    f = w("short.csv", [10 + x for x in stable[:10]])
    case("computed limits from 10 points not verified", script, [f], 2, has=["at least 20"])
    f = w("flat.csv", [5.0] * 22)
    case("all values equal is not verified", script, [f], 2, has=["zero width"])

    # subgroups
    def sub_rows(groups):
        rows, labs = [], []
        for g, vals in groups:
            for x in vals:
                rows.append(x); labs.append(g)
        return rows, labs
    base = [[10.1, 9.9, 10.0, 10.2, 9.8], [10.0, 10.1, 9.9, 9.8, 10.2], [9.9, 10.0, 10.2, 10.1, 9.8],
            [10.2, 9.8, 10.0, 9.9, 10.1]]
    groups = [(f"L{i + 1:02d}", base[i % 4]) for i in range(20)]
    rows, labs = sub_rows(groups)
    f = write_csv(work / "xbar.csv", rows, head=("lot", "value"), labels=labs)
    case("x-bar and R, stable, passes", script, [f, "--subgroup", "lot"], 0,
         has=["X-bar and R, subgroup size 5", "20 points", "R chart"], lacks=["FAIL"])
    groups[12] = ("L13", [10.6, 10.5, 10.7, 10.6, 10.5])
    rows, labs = sub_rows(groups)
    f = write_csv(work / "xbar-shift.csv", rows, head=("lot", "value"), labels=labs)
    case("x-bar shifted subgroup fails", script, [f, "--subgroup", "lot"], 1,
         has=["FAIL rule 1 (upper side): points 13 (subgroup L13)"])
    groups[12] = ("L13", [10.0, 10.1, 9.9])
    rows, labs = sub_rows(groups)
    f = write_csv(work / "xbar-unequal.csv", rows, head=("lot", "value"), labels=labs)
    case("unequal subgroups are blocked", script, [f, "--subgroup", "lot"], 2, has=["subgroup sizes differ"])

    # baseline
    v = [10 + x for x in stable[:20]] + [10.8] * 8
    f = w("baseline.csv", v)
    case("baseline limits catch a later shift", script, [f, "--baseline", "20"], 1,
         has=["computed from points 1-20", "FAIL rule 4 (upper side)", "FAIL rule 3 (upper side)"])
    case("baseline past the data is blocked", script, [f, "--baseline", "99"], 2, has=["outside 2..28"])

    # fill-weight style: one outlier and a moving-range jump
    fw = [499.1, 500.8, 498.9, 501.2, 499.5, 500.6, 499.0, 501.0, 507.2, 499.4, 500.5, 498.6, 501.3,
          499.2, 500.4, 499.7, 500.9, 501.4, 500.3, 501.8, 500.6, 501.1, 500.2, 501.5, 499.6]
    f = write_csv(work / "fill.csv", fw, head=("sample", "weight_g"), labels=[f"S-{i + 1:03d}" for i in range(25)])
    case("outlier and moving range jump", script, [f, "--value", "weight_g", "--id", "sample"], 1,
         has=["FAIL rule 1 (upper side): points 9 (S-009)", "moving range chart (above limit): point 10 (S-010)"],
         lacks=["FAIL rule 2", "FAIL rule 3", "FAIL rule 4"])

    # blocked
    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["not found"])
    hdr = work / "header-only.csv"
    hdr.write_text("sample,value\n")
    case("no data rows is blocked", script, [hdr], 2, has=["no data rows"])
    two = work / "two-cols.csv"
    with open(two, "w", newline="") as fh:
        cw = csv.writer(fh); cw.writerow(["a", "b"])
        for x in alt(22):
            cw.writerow([x, x * 2])
    case("two unnamed numeric columns are blocked", script, [two], 2, has=["--value"])
    case("--value names the column", script, [two, "--value", "b"] + SIG, 0)
    case("--value not in file is blocked", script, [two, "--value", "weight"], 2, has=["no value column"])
    case("--id not in file is blocked", script, [two, "--value", "a", "--id", "part"], 2, has=["--id column 'part'"])

    # report file and read-only
    f = work / "r4.csv"
    before = hashlib.sha256(f.read_bytes()).hexdigest()
    rep = work / "report.json"
    case("--out writes a new report", script, [f, "--out", rep] + SIG, 1, has=["report written"])
    check("report has the rule 4 violation", rep.exists() and '"rule": 4' in rep.read_text(), "no rule 4 in report")
    size = rep.stat().st_size if rep.exists() else -1
    case("--out refuses to overwrite", script, [f, "--out", rep] + SIG, 2, has=["exists"])
    check("existing report unchanged", rep.exists() and rep.stat().st_size == size, "report changed")
    check("input file unchanged", hashlib.sha256(f.read_bytes()).hexdigest() == before, "input changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
