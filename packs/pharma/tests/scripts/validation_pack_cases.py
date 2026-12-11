#!/usr/bin/env python3
"""Run validation-pack's script on small made-up validation evidence and compare each exit code with the expected one.

  validation_pack_cases.py <path to packs/pharma> <parent folder>

A NEW folder <parent>/pharma-validation-pack/ is made (the run refuses if it exists) and filled with CSV files
built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in
the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The last
line printed is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All ids and names are made
up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
RHEAD = ["req_id", "description"]
THEAD = ["test_id", "title", "req_ids"]
XHEAD = ["test_id", "result", "executed_by", "executed_on", "signed_by", "signed_on", "deviation"]


def write(path, head, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return path


def good():
    """A complete, correct pack: three requirements, three tests, all passed and signed."""
    reqs = [["URS-1", "Login"], ["URS-2", "Audit trail"], ["URS-3", "Report"]]
    tests = [["TS-1", "Login test", "URS-1"], ["TS-2", "Trail test", "URS-2;URS-3"], ["TS-3", "Report test", "URS-3"]]
    res = [["TS-1", "Pass", "A. Tester", "2026-11-01", "B. Reviewer", "2026-11-02", ""],
           ["TS-2", "Passed", "A. Tester", "2026-11-01", "B. Reviewer", "2026-11-02", ""],
           ["TS-3", "pass", "A. Tester", "2026-11-01T10:00", "B. Reviewer", "2026-11-01 16:30", ""]]
    return reqs, tests, res


def pack(folder, reqs, tests, res, devs=None, xhead=XHEAD):
    write(folder / "requirements.csv", RHEAD, reqs)
    write(folder / "tests.csv", THEAD, tests)
    if res is not None:
        write(folder / "results.csv", xhead, res)
    if devs is not None:
        write(folder / "deviations.csv", ["deviation_id", "status"], devs)
    return folder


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
    ap.add_argument("pack", help="path to packs/pharma")
    ap.add_argument("parent", help="folder in which a NEW folder pharma-validation-pack/ is made")
    args = ap.parse_args()
    script = pathlib.Path(args.pack) / "skills" / "validation-pack" / "scripts" / "validation_pack.py"
    if not script.exists():
        print(f"blocked: {script} not found")
        return 2
    work = pathlib.Path(args.parent) / "pharma-validation-pack"
    if work.exists():
        print(f"blocked: {work} already exists; give a new parent folder")
        return 2
    work.mkdir(parents=True)

    case("--help explains the checks", script, ["--help"], 0, has=["coverage", "deviation", "Not regulatory"])

    f = pack(work / "ok", *good())
    case("complete pack passes", script, [f], 0, has=["checked 3 requirements, 3 tests", "verified false"],
         lacks=["FAIL", "NOT VERIFIED"])

    r, t, x = good()
    f = pack(work / "uncovered", r + [["URS-4", "Lockout"]], t, x)
    case("uncovered requirement fails", script, [f], 1, has=["URS-4: not covered by any test"])

    r, t, x = good()
    t[0][2] = ""
    f = pack(work / "no-link", r[1:], t, x)
    case("test with no requirement fails", script, [f], 1, has=["TS-1: links to no requirement"])

    r, t, x = good()
    t[2][2] = "URS-3,URS-9"
    f = pack(work / "unknown-req", r, t, x)
    case("link to unknown requirement fails", script, [f], 1, has=["links to URS-9, which is not in the requirements"])

    r, t, x = good()
    f = pack(work / "dup-req", r + [["URS-2", "Again"]], t, x)
    case("duplicate requirement id fails", script, [f], 1, has=["URS-2: requirement id used more than once"])

    r, t, x = good()
    f = pack(work / "dup-test", r, t + [["TS-1", "Again", "URS-1"]], x)
    case("duplicate test id fails", script, [f], 1, has=["TS-1: test id used more than once"])

    r, t, x = good()
    f = pack(work / "no-result", r, t, x[:2])
    case("test with no result fails", script, [f], 1, has=["TS-3: no result recorded"])

    r, t, x = good()
    x[1][1] = "Not run"
    f = pack(work / "not-run", r, t, x)
    case("'not run' counts as no result", script, [f], 1, has=["TS-2: no result recorded"])

    r, t, x = good()
    x[0][4] = ""
    f = pack(work / "no-signer", r, t, x)
    case("sign-off with no name fails", script, [f], 1, has=["TS-1: sign-off has no name"])

    r, t, x = good()
    x[0][5] = ""
    f = pack(work / "no-sign-date", r, t, x)
    case("sign-off with no date fails", script, [f], 1, has=["TS-1: sign-off has no date"])

    r, t, x = good()
    x[0][5] = "2026-10-30"
    f = pack(work / "signed-early", r, t, x)
    case("sign-off before execution fails", script, [f], 1, has=["signed on 2026-10-30, before it was executed"])

    r, t, x = good()
    x[2][1] = "Fail"
    f = pack(work / "fail-no-dev", r, t, x)
    case("failed test with no deviation fails", script, [f], 1, has=["TS-3: failed with no deviation reference"])

    r, t, x = good()
    x[2][1], x[2][6] = "Fail", "DEV-1"
    f = pack(work / "fail-with-dev", r, t, x)
    case("failed test with a deviation passes", script, [f], 0, lacks=["FAIL"])

    f = pack(work / "dev-known", r, t, x, devs=[["DEV-1", "open"]])
    case("deviation found in deviations file passes", script, [f], 0, has=["deviations deviations.csv"])

    f = pack(work / "dev-unknown", r, t, x, devs=[["DEV-2", "closed"]])
    case("deviation missing from deviations file fails", script, [f], 1, has=["deviation DEV-1 is not in the deviations"])

    r, t, x = good()
    x[2][1], x[2][6] = "Fail", "DEV-1; DEV-2"
    f = pack(work / "dev-two", r, t, x, devs=[["DEV-1", "open"], ["DEV-2", "open"]])
    case("two deviation ids both found passes", script, [f], 0, lacks=["FAIL"])
    f = pack(work / "dev-two-one-missing", r, t, x, devs=[["DEV-1", "open"]])
    case("one of two deviation ids missing fails", script, [f], 1, has=["deviation DEV-2 is not in the deviations"])

    r, t, x = good()
    x[0][3] = ""
    f = pack(work / "no-exec-date", r, t, x)
    case("missing execution date warns", script, [f], 0, has=["WARN TS-1: no execution date"])

    r, t, x = good()
    x.insert(0, ["TS-1", "Fail", "A. Tester", "2026-10-20", "B. Reviewer", "2026-10-21", ""])
    f = pack(work / "rerun", r, t, x)
    case("latest execution is checked", script, [f], 0, has=["TS-1: executed 2 times"])

    r, t, x = good()
    x[0][4] = "A. Tester"
    f = pack(work / "self-sign", r, t, x)
    case("same executor and signer warns", script, [f], 0, has=["WARN TS-1: executed and signed by the same person"])

    r, t, x = good()
    x[1][1] = "Inconclusive"
    f = pack(work / "odd-word", r, t, x)
    case("unknown result word is not verified", script, [f], 2, has=["NOT VERIFIED TS-2: result word 'Inconclusive'"])

    r, t, x = good()
    x[0][5] = "5th Nov"
    f = pack(work / "bad-date", r, t, x)
    case("unreadable date is not verified", script, [f], 2, has=["unreadable sign-off date '5th Nov'"])

    r, t, x = good()
    x[0][3], x[0][5] = "01/11/2026", "02/11/2026"
    x[1][3], x[1][5] = "01/11/2026", "02/11/2026"
    x[2][3], x[2][5] = "01/11/2026", "01/11/2026"
    f = pack(work / "dmy", r, t, x)
    case("--date-format reads other dates", script, [f, "--date-format", "%d/%m/%Y"], 0)

    r, t, x = good()
    x[2][1], x[2][6] = "Fail", ""
    x[0][4] = ""
    f = pack(work / "fail-and-odd", r, t, [x[0], x[2], ["TS-2", "Maybe", "A. Tester", "2026-11-01", "B. R", "2026-11-02", ""]])
    case("fail outranks not verified", script, [f], 1, has=["NOT VERIFIED TS-2", "FAIL TS-3"])

    r, t, x = good()
    merged = [tt + xx[1:] for tt, xx in zip(t, x)]
    f = work / "merged"
    write(f / "requirements.csv", RHEAD, r)
    write(f / "tests.csv", THEAD + XHEAD[1:], merged)
    case("result columns inside tests.csv are used", script, [f], 0, has=["tests.csv (result columns)"])

    f = pack(work / "no-results", *good()[:2], None)
    case("no results anywhere is blocked", script, [f], 2, has=["blocked: no results file"])

    case("missing folder is blocked", script, [work / "nope"], 2, has=["is not a folder"])
    empty = work / "empty"
    empty.mkdir()
    case("folder without files is blocked", script, [empty], 2, has=["need a requirements file and a tests file"])

    f = pack(work / "no-req-rows", [], *good()[1:])
    case("empty requirements file is blocked", script, [f], 2, has=["has no requirement rows"])

    r, t, x = good()
    f = pack(work / "odd-head", r, t, x, xhead=["Script No"] + XHEAD[1:])
    case("unmapped column is blocked", script, [f], 2, has=["columns seen: Script No", "--map test_id="])
    case("--map names the column", script, [f, "--map", "test_id=Script No"], 0)
    case("file-scoped --map works", script, [f, "--map", "results.test_id=Script No"], 0)
    case("file-scoped --map to a missing header is blocked", script, [f, "--map", "tests.test_id=Script No"], 2,
         has=["no such column in the tests file"])
    case("bad --map is blocked", script, [f, "--map", "script=Script No"], 2, has=["not a canonical name"])

    f = pack(work / "with-out", *good())
    out = work / "matrix.csv"
    case("--out writes a new matrix", script, [f, "--out", out], 0, has=["matrix written to"])
    rows = list(csv.reader(open(out))) if out.exists() else []
    RESULTS["run"] += 1
    if len(rows) == 5 and rows[0][0] == "req_id" and ["URS-3", "TS-3"] == rows[4][:2]:
        print("ok  matrix has one row per requirement and test")
    else:
        RESULTS["wrong"] += 1
        print(f"BAD matrix rows: {rows}")
    before = out.read_bytes() if out.exists() else b""
    case("--out refuses to overwrite", script, [f, "--out", out], 2, has=["already exists"])
    RESULTS["run"] += 1
    if out.exists() and out.read_bytes() == before:
        print("ok  existing matrix left unchanged")
    else:
        RESULTS["wrong"] += 1
        print("BAD existing matrix was changed")

    src = (work / "ok" / "results.csv").read_bytes()
    case("input is read only", script, [work / "ok"], 0)
    RESULTS["run"] += 1
    if (work / "ok" / "results.csv").read_bytes() == src:
        print("ok  results.csv unchanged after a run")
    else:
        RESULTS["wrong"] += 1
        print("BAD results.csv changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
