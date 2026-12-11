#!/usr/bin/env python3
"""Run rating-test's script on small made-up expected tables and engine outputs and compare each exit code.

  rating_test_cases.py <path to packs/insurance> <parent folder>

A NEW folder <parent>/insurance-rating-test/ is made (the run refuses if it exists) and filled with CSV and
JSON files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the
exit code. The last line printed is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All case ids and premiums are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

EXP = [
    {"case_id": "C-1", "age": "30", "region": "north", "sum_insured": "100000", "expected_premium": "412.50"},
    {"case_id": "C-2", "age": "45", "region": "south", "sum_insured": "250000", "expected_premium": "1187.30"},
    {"case_id": "C-3", "age": "52", "region": "east", "sum_insured": "250000", "expected_premium": "1640.00"},
    {"case_id": "C-4", "age": "28", "region": "west", "sum_insured": "50000", "expected_premium": "198.75"},
]


def write_csv(path, rows, head=None):
    head = head or list(rows[0].keys())
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def out_rows(over=None, drop=(), echo=False):
    rows = []
    for r in EXP:
        if r["case_id"] in drop:
            continue
        row = {"case_id": r["case_id"], "premium": r["expected_premium"]}
        if echo:
            row.update(age=r["age"], region=r["region"], sum_insured=r["sum_insured"])
        row.update((over or {}).get(r["case_id"], {}))
        rows.append(row)
    return rows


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
    script = (args.pack / "skills" / "rating-test" / "scripts" / "rating_test.py").resolve()
    work = args.parent / "insurance-rating-test"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    exp = write_csv(work / "expected.csv", EXP)

    case("help", script, ["--help"], 0, has=["Exit codes", "Decimal"])

    f = write_csv(work / "match.csv", out_rows())
    case("all cases match", script, [exp, f], 0, has=["RESULT pass", "4 of 4"], lacks=["FAIL"])

    f = write_csv(work / "off.csv", out_rows({"C-3": {"premium": "1652.40"}}))
    case("premium outside tolerance fails", script, [exp, f], 1,
         has=["FAIL C-3", "off by +12.40", "+0.76%"], lacks=["FAIL C-1"])

    f = write_csv(work / "cent.csv", out_rows({"C-2": {"premium": "1187.31"}}))
    case("one cent is info within default tolerance", script, [exp, f], 0, has=["info C-2", "within tolerance"])
    case("zero tolerance fails the cent", script, [exp, f, "--tolerance", "0"], 1, has=["FAIL C-2", "off by +0.01"])

    f = write_csv(work / "pct.csv", out_rows({"C-3": {"premium": "1645.00"}}))
    case("percentage band accepts 5.00 on 1640", script, [exp, f, "--tolerance-pct", "0.5"], 0, has=["info C-3"])
    case("without percentage band 5.00 fails", script, [exp, f], 1, has=["FAIL C-3"])

    f = write_csv(work / "missing.csv", out_rows(drop=("C-4",)))
    case("missing case fails", script, [exp, f], 1, has=["FAIL C-4: no output row"])

    rows = out_rows() + [{"case_id": "C-1", "premium": "415.00"}]
    f = write_csv(work / "repeat.csv", rows)
    case("repeated output case fails", script, [exp, f], 1, has=["FAIL C-1: 2 output rows"])

    rows = out_rows() + [{"case_id": "C-9", "premium": "10.00"}]
    f = write_csv(work / "extra.csv", rows)
    case("extra output case is a warning", script, [exp, f], 0, has=["not tested: C-9"])

    rows = out_rows() + [{"case_id": "", "premium": "77.00"}]
    f = write_csv(work / "noid.csv", rows)
    case("output row with no case id is a warning", script, [exp, f], 0, has=["1 output row(s) have no case id"])

    f = write_csv(work / "echo-ok.csv", out_rows(echo=True))
    case("echoed inputs that agree pass", script, [exp, f], 0, has=["inputs compared: age, region, sum_insured"])

    f = write_csv(work / "echo-bad.csv", out_rows({"C-2": {"age": "46"}}, echo=True))
    case("echoed input that differs fails", script, [exp, f], 1, has=["FAIL C-2: inputs differ", "age expected '45'"])

    f = write_csv(work / "decline.csv", out_rows({"C-4": {"premium": "DECLINE"}}))
    case("non-numeric output premium is not verified", script, [exp, f], 2,
         has=["NOT VERIFIED C-4", "RESULT not verified"])

    exp_bad = write_csv(work / "exp-bad.csv", EXP[:3] + [dict(EXP[3], expected_premium="tbc")])
    f = write_csv(work / "m2.csv", out_rows())
    case("non-numeric expected premium is not verified", script, [exp_bad, f], 2, has=["expected premium 'tbc'"])

    exp_tol = write_csv(work / "exp-tol.csv", [dict(r, tolerance="20" if r["case_id"] == "C-3" else "")
                                               for r in EXP])
    f = write_csv(work / "off2.csv", out_rows({"C-3": {"premium": "1652.40"}}))
    case("per-case tolerance column wins", script, [exp_tol, f], 0, has=["info C-3", "(case)"])

    j = work / "out.json"
    j.write_text(json.dumps({"cases": out_rows()}))
    case("JSON output with cases key", script, [exp, j], 0, has=["RESULT pass"])

    f = write_csv(work / "money.csv", out_rows({"C-2": {"premium": "$1,187.30"}}))
    case("currency sign and comma are stripped", script, [exp, f], 0)

    f = write_csv(work / "cur.csv", [dict(r, currency="USD" if r["case_id"] != "C-1" else "EUR") for r in out_rows()])
    exp_cur = write_csv(work / "exp-cur.csv", [dict(r, currency="USD") for r in EXP])
    case("currency mismatch fails", script, [exp_cur, f], 1, has=["FAIL C-1", "currency expected 'USD'"])

    odd = write_csv(work / "odd.csv", [{"Test No": r["case_id"], "Gross Amt": r["expected_premium"]} for r in EXP])
    case("unknown columns block", script, [exp, odd], 2, has=["blocked:", "columns seen"])
    case("mapped columns pass", script, [exp, odd, "--map", "id=Test No", "--map", "actual=Gross Amt"], 0)

    case("map to an unknown column blocks", script, [exp, odd, "--map", "id=Nope"], 2, has=["in neither file"])

    dup = write_csv(work / "exp-dup.csv", EXP + [EXP[0]])
    case("repeated expected case id blocks", script, [dup, f], 2, has=["repeats case id(s) C-1"])

    case("missing file blocks", script, [work / "nope.csv", exp], 2, has=["not found"])
    empty = work / "empty.csv"
    empty.write_text("")
    case("empty file blocks", script, [exp, empty], 2, has=["is empty"])

    m = write_csv(work / "m3.csv", out_rows())
    rep = work / "report.csv"
    case("report written to a new file", script, [exp, m, "--out", rep], 0, has=["wrote"])
    case("report refuses to overwrite", script, [exp, m, "--out", rep], 2, has=["exists"])

    before = exp.read_text()
    case("bad --map blocks", script, [exp, m, "--map", "premium"], 2, has=["--map needs"])
    if exp.read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
