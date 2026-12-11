#!/usr/bin/env python3
"""Run parts-fitment-check's script on small made-up fitment tables and compare each exit code with the expected one.

  fitment_check_cases.py <path to packs/auto> <parent folder>

A NEW folder <parent>/auto-parts-fitment-check/ is made (the run refuses if it exists) and filled with fitment
tables and vehicle lists built here. Each case prints one line: ok or BAD, the label and the exit code. A case can
also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the
exit code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All makes, models
and part numbers are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["part", "make", "model", "year_from", "year_to", "engine"]
VEH = [("Arden", "Sparrow", "2012", "2020", "1.6L"), ("Arden", "Sparrow", "2015", "2020", "2.0L"),
       ("Arden", "Kite", "2011", "2014", "1.4L"), ("Arden", "Kite", "2016", "2019", "1.4L"),
       ("Coriva", "Mesa", "2008", "2018", "2.0L"), ("Coriva", "Ridge", "2014", "2020", "2.5L")]


def write_csv(path, head, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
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
    script = (args.pack / "skills" / "parts-fitment-check" / "scripts" / "fitment_check.py").resolve()
    work = args.parent / "auto-parts-fitment-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    veh = write_csv(work / "vehicles.csv", ["make", "model", "year_from", "year_to", "engine"], VEH)
    v = ["--vehicles", veh]

    case("help", script, ["--help"], 0, has=["Exit codes", "--vehicles"])

    good = [("BP-1001", "Arden", "Sparrow", "2014", "2017", "1.6L"), ("BP-1001", "Arden", "Sparrow", "2018", "2020", "1.6L"),
            ("FL-2002", "Coriva", "Mesa", "2010", "2016", "2.0L"), ("SP-4004", "Coriva", "Ridge", "2014", "2020", "2.5L")]
    f = write_csv(work / "clean.csv", HEAD, good)
    before = f.read_bytes()
    case("clean table passes", script, [f] + v, 0, has=["RESULT pass", "4 of 4", "could be one row"])
    case("input file unchanged", script, [f] + v, 0)
    if f.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file was changed")
    case("no vehicle list is not verified", script, [f], 2, has=["no --vehicles list"])
    case("--skip-vehicles passes", script, [f, "--skip-vehicles"], 0, has=["--skip-vehicles was given"])

    f = write_csv(work / "overlap.csv", HEAD, [("BP-1001", "Arden", "Sparrow", "2014", "2017", "1.6L"),
                                              ("BP-1001", "Arden", "Sparrow", "2016", "2019", "1.6L")])
    case("overlap fails", script, [f] + v, 1, has=["overlap in 2016-2017"])

    f = write_csv(work / "dup.csv", HEAD, [("BP-1001", "Arden", "Sparrow", "2014", "2017", "1.6L")] * 2)
    case("duplicate rows fail", script, [f] + v, 1, has=["rows 2 and 3 are duplicates"])

    f = write_csv(work / "other-engine.csv", HEAD, [("BP-1001", "Arden", "Sparrow", "2015", "2017", "1.6L"),
                                                   ("BP-1001", "Arden", "Sparrow", "2015", "2017", "2.0L")])
    case("same years on two engines is fine", script, [f] + v, 0, lacks=["overlap in", "FAIL"])

    gap = [("FL-2002", "Coriva", "Mesa", "2010", "2012", "2.0L"), ("FL-2002", "Coriva", "Mesa", "2014", "2016", "2.0L")]
    f = write_csv(work / "gap.csv", HEAD, gap)
    case("gap fails", script, [f] + v, 1, has=["gap between rows 2 and 3, 2013 not covered"])
    case("gap without a vehicle list fails too", script, [f, "--skip-vehicles"], 1, has=["2013 not covered"])
    case("--allow-gaps warns", script, [f] + v + ["--allow-gaps"], 0, has=["WARN", "2013"])

    f = write_csv(work / "not-built.csv", HEAD, [("AF-3003", "Arden", "Kite", "2011", "2014", "1.4L"),
                                                ("AF-3003", "Arden", "Kite", "2016", "2019", "1.4L")])
    case("gap year not built is no gap", script, [f] + v, 0, has=["2015 not in the vehicle list, so no gap"])

    f = write_csv(work / "typo.csv", HEAD, [("OF-7007", "Arden", "Sparow", "2018", "2020", "1.6L")])
    case("misspelt model is unknown with a hint", script, [f] + v, 1, has=["did you mean Arden Sparrow"])
    f = write_csv(work / "late.csv", HEAD, [("SP-4004", "Coriva", "Ridge", "2019", "2021", "2.5L")])
    case("year past the vehicle list fails", script, [f] + v, 1, has=["2.5L 2021 is not in the vehicle list"])
    f = write_csv(work / "eng.csv", HEAD, [("SP-4004", "Coriva", "Ridge", "2015", "2016", "3.0L")])
    case("unknown engine fails", script, [f] + v, 1, has=["3.0L 2015-2016 is not in the vehicle list"])
    f = write_csv(work / "all-eng.csv", HEAD, [("SP-4005", "Arden", "Sparrow", "2015", "2016", "all")])
    case("all engines matches any engine", script, [f] + v, 0, has=["no fitment rows"])

    head = HEAD + ["position"]
    f = write_csv(work / "wide.csv", head, [("WB-5005", "Arden", "Kite", "2012", "2014", "", "front"),
                                           ("WB-5005", "Arden", "Kite", "2012", "2014", "1.4L", "front")])
    case("all engines and one engine conflict", script, [f] + v, 1, has=["fits all engines but row 3 fits only engine 1.4L"])
    f = write_csv(work / "lr.csv", head, [("MR-6006", "Coriva", "Ridge", "2018", "2020", "2.5L", "left"),
                                         ("MR-6006", "Coriva", "Ridge", "2018", "2020", "2.5L", "Right")])
    case("left and right conflict", script, [f] + v, 1, has=["both position left and right"])
    rules = work / "rules.json"
    rules.write_text(json.dumps({"exclusive": {"value": {}}}))
    case("own rules file drops the pair", script, [f] + v + ["--rules", rules], 0, lacks=["exclusive"])
    f = write_csv(work / "fl.csv", head, [("HB-9009", "Coriva", "Ridge", "2018", "2020", "2.5L", "front"),
                                         ("HB-9009", "Coriva", "Ridge", "2018", "2020", "2.5L", "left")])
    case("non-exclusive positions pass", script, [f] + v, 0)

    one = ["part", "make", "model", "years", "engine"]
    f = write_csv(work / "years-col.csv", one, [("BP-1", "Arden", "Sparrow", "2014-2016", "1.6L"),
                                               ("BP-1", "Arden", "Sparrow", "2017 to 2019", "1.6L"),
                                               ("BP-2", "Arden", "Sparrow", "2016", "1.6L")])
    case("years column forms parse", script, [f] + v, 0)
    f = write_csv(work / "open.csv", one, [("BP-3", "Arden", "Sparrow", "2018-present", "1.6L")])
    case("open range is not verified", script, [f] + v, 2, has=["open year range"])
    case("--open-end closes the range", script, [f] + v + ["--open-end", "2020"], 0)
    f = write_csv(work / "bad-year.csv", one, [("BP-4", "Arden", "Sparrow", "20l5", "1.6L")])
    case("unreadable year is not verified", script, [f] + v, 2, has=["unreadable year"])

    f = write_csv(work / "backwards.csv", HEAD, [("BP-5", "Arden", "Sparrow", "2019", "2016", "1.6L")])
    case("backwards range fails", script, [f] + v, 1, has=["runs backwards"])
    f = write_csv(work / "future.csv", HEAD, [("BP-6", "Arden", "Sparrow", "2016", "2099", "1.6L")])
    case("impossible year fails", script, [f] + v, 1, has=["is outside 1900-"])
    f = write_csv(work / "no-part.csv", HEAD, [("", "Arden", "Sparrow", "2016", "2017", "1.6L")])
    case("missing part fails", script, [f] + v, 1, has=["row 2: missing part"])

    odd = ["Part #", "Brand", "Line", "Yrs", "Motor"]
    f = write_csv(work / "odd.csv", odd, [("BP-7", "Arden", "Sparrow", "2016-2017", "1.6L")])
    case("unmapped columns are blocked", script, [f] + v, 2, has=["columns seen: Part #", "--map"])
    case("--map names the columns", script, [f, "--map", "part=Part #", "--map", "make=Brand", "--map", "model=Line"] + v, 0)
    case("bad --map is blocked", script, [f, "--map", "sku=Part #"] + v, 2, has=["not CANON=HEADER"])
    f = write_csv(work / "empty.csv", HEAD, [])
    case("no rows is blocked", script, [f] + v, 2, has=["blocked: no rows"])
    case("missing file is blocked", script, [work / "nope.csv"] + v, 2, has=["does not exist"])
    case("missing vehicle list is blocked", script, [work / "clean.csv", "--vehicles", work / "nope.csv"], 2,
         has=["vehicle list"])
    vbad = write_csv(work / "vbad.csv", ["brand", "line"], [("Arden", "Sparrow")])
    case("vehicle list without columns is blocked", script, [work / "clean.csv", "--vehicles", vbad], 2,
         has=["vehicle list columns seen"])
    vnoeng = write_csv(work / "vnoeng.csv", ["make", "model", "year"], [("Coriva", "Ridge", y) for y in range(2014, 2021)])
    f = write_csv(work / "ridge.csv", HEAD, [("SP-4004", "Coriva", "Ridge", "2014", "2020", "9.9L")])
    case("vehicle list without engines matches make and model", script, [f, "--vehicles", vnoeng], 0,
         has=["engines not matched"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
