#!/usr/bin/env python3
"""Run cold-chain-check's script on small made-up logger files and compare each exit code with the expected one.

  cold_chain_check_cases.py <path to packs/food> <parent folder>

A NEW folder <parent>/food-cold-chain-check/ is made (the run refuses if it exists) and filled with CSV logger
files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require
text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code.
The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All data is made up.
No network.
"""
import argparse
import csv
import datetime
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
START = datetime.datetime(2026, 11, 3, 8, 0)


def series(temps, step=5, start=START, unit=None, fmt="%Y-%m-%dT%H:%M"):
    """Rows of readings every `step` minutes from `start`."""
    rows = []
    for i, v in enumerate(temps):
        t = (start + datetime.timedelta(minutes=step * i)).strftime(fmt)
        row = {"timestamp": t, "temperature": v}
        if unit:
            row["unit"] = unit
        rows.append(row)
    return rows


def write_csv(path, rows, head=("unit", "timestamp", "temperature")):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(head), extrasaction="ignore")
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
    script = (args.pack / "skills" / "cold-chain-check" / "scripts" / "cold_chain_check.py").resolve()
    work = args.parent / "food-cold-chain-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    rng = ["--min", "0", "--max", "5"]
    steady = ["3.2", "3.4", "3.3", "3.5", "3.6", "3.4", "3.3", "3.2", "3.4", "3.5"]

    case("help", script, ["--help"], 0, has=["Exit codes", "Not regulatory or food-safety"])

    f = write_csv(work / "clean.csv", series(steady, unit="SHP-1") + series(steady, unit="SHP-2"))
    case("clean loads pass", script, [f] + rng, 0, has=["RESULT pass", "2 of 2 unit(s)", "0 min outside"])

    # out from 08:10 to 08:35 = 25 min
    exc = ["3.2", "3.4", "5.8", "7.1", "8.0", "7.2", "6.0", "3.9", "3.5", "3.4"]
    f = write_csv(work / "excursion.csv", series(exc, unit="SHP-9"))
    case("excursion over tolerance fails", script, [f] + rng + ["--tolerance-minutes", "20"], 1,
         has=["25 min outside the range in total, over the 20 min tolerance", "peak 8.0"])
    case("excursion within tolerance passes", script, [f] + rng + ["--tolerance-minutes", "30"], 0,
         has=["INFO SHP-9: high excursion 25 min", "within tolerance"], lacks=["FAIL"])
    case("no tolerance means any time out fails", script, [f] + rng, 1, has=["no tolerance given", "over the 0 min"])
    case("single excursion longer than allowed fails", script,
         [f] + rng + ["--tolerance-minutes", "60", "--max-excursion-minutes", "15"], 1,
         has=["longer than the 15 min allowed for one excursion"], lacks=["in total, over"])

    f = write_csv(work / "open-end.csv", series(steady[:7] + ["6.2", "6.9", "7.4"], unit="SHP-3"))
    case("still out at the last reading fails", script, [f] + rng + ["--tolerance-minutes", "60"], 1,
         has=["still outside the range at the last reading"])

    low = ["1.0", "0.6", "0.2", "-0.4", "-0.9", "-0.5", "0.3", "0.8", "1.0", "1.1"]
    f = write_csv(work / "low.csv", series(low, unit="SHP-4"))
    case("below the minimum fails", script, [f] + rng, 1, has=["low excursion 15 min", "peak -0.9"])

    edge = ["0", "0.0", "5", "5.0", "4.9", "0.1", "5", "0", "2.5", "5"]
    f = write_csv(work / "edges.csv", series(edge, unit="SHP-5"))
    case("readings exactly on the limits pass", script, [f] + rng, 0, lacks=["excursion"])

    rows = series(steady[:5], unit="SHP-6") + series(steady[:5], unit="SHP-6",
                                                     start=START + datetime.timedelta(minutes=80))
    f = write_csv(work / "gap.csv", rows)
    case("logger gap fails", script, [f] + rng, 1, has=["logger gap of 60 min", "limit 10 min"])
    case("--max-gap-minutes allows it", script, [f] + rng + ["--max-gap-minutes", "60"], 0)

    rows = series(["3.0", "3.1", "6.5", "6.6"], unit="SHP-7") + series(
        ["6.4", "3.2", "3.1"], unit="SHP-7", start=START + datetime.timedelta(minutes=60))
    f = write_csv(work / "gap-in-excursion.csv", rows)
    case("excursion across a gap says time is unknown", script, [f] + rng, 1,
         has=["includes a logger gap, the true time is not known", "logger gap of 45 min"])

    spike = ["-20.0", "-20.1", "-19.9", "14.0", "-20.0", "-20.2", "-20.1", "-20.0"]
    f = write_csv(work / "spike.csv", series(spike, step=10, unit="FRZ-1"))
    case("implausible jump fails", script, [f, "--max", "-18", "--tolerance-minutes", "60"], 1,
         has=["implausible jump -19.9 to 14.0", "limit 1"])
    case("--max-rate above the jump passes", script,
         [f, "--max", "-18", "--tolerance-minutes", "60", "--max-rate", "5"], 0, lacks=["FAIL"])

    rows = series(steady, unit="SHP-8")
    rows[3]["temperature"] = "n/a"
    f = write_csv(work / "unreadable.csv", rows)
    case("unreadable temperature is not verified", script, [f] + rng, 2,
         has=["unreadable temperature 'n/a'", "RESULT not verified"], lacks=["  ok   SHP-8"])

    rows = series(steady, unit="SHP-8N")
    rows[4]["temperature"] = "NaN"
    f = write_csv(work / "nan.csv", rows)
    case("NaN reading is not verified, not a crash", script, [f] + rng, 2,
         has=["unreadable temperature 'NaN'", "RESULT not verified"], lacks=["Traceback"])
    case("non-finite limit is blocked", script, [f, "--min", "0", "--max", "inf"], 2, has=["not a number"])

    f = write_csv(work / "one.csv", series(["3.0"], unit="SHP-10") + series(steady, unit="SHP-11"))
    case("one reading is not verified", script, [f] + rng, 2, has=["SHP-10: only 1 readable reading"])

    rows = series(steady[:3], unit="SHP-12")
    rows[1]["timestamp"] = "2026-11-03T08:05:00+00:00"
    f = write_csv(work / "tz.csv", rows)
    case("mixed time zones are not verified", script, [f] + rng, 2, has=["mix with and without a time zone"])

    rows = series(exc, unit="SHP-13") + series(["3.0"], unit="SHP-14")
    f = write_csv(work / "fail-and-nv.csv", rows)
    case("fail wins over not verified", script, [f] + rng, 1, has=["RESULT fail", "1 not verified"])

    rows = series(steady, unit="SHP-15")
    rows.insert(2, {"unit": "SHP-15", "timestamp": rows[2]["timestamp"], "temperature": "3.9"})
    f = write_csv(work / "dup-time.csv", rows)
    case("two readings at one time warn", script, [f] + rng, 0, has=["WARN SHP-15: two readings at"])

    f = work / "clean.csv"
    case("no range is blocked", script, [f], 2, has=["blocked: no allowed range"])
    case("min above max is blocked", script, [f, "--min", "8", "--max", "2"], 2, has=["is above --max"])
    case("missing file is blocked", script, [work / "nope.csv"] + rng, 2, has=["does not exist"])
    case("non-number limit is blocked", script, [f, "--min", "cold", "--max", "5"], 2, has=["not a number"])

    rows = [{"Box": "SHP-1", "When": r["timestamp"], "Probe 1": r["temperature"]} for r in series(steady)]
    f2 = write_csv(work / "odd-headers.csv", rows, head=("Box", "When", "Probe 1"))
    case("no temperature column is blocked", script, [f2] + rng, 2,
         has=["columns seen: Box, When, Probe 1", "--map time="])
    case("--map names the columns", script,
         [f2, "--map", "time=When", "--map", "temperature=Probe 1", "--map", "unit=Box"] + rng, 0)
    case("bad --map is blocked", script, [f2, "--map", "probe=Probe 1"] + rng, 2, has=["not a canonical name"])

    folder = work / "loggers"
    write_csv(folder / "fridge-A.csv", series(steady), head=("timestamp", "temperature"))
    write_csv(folder / "fridge-B.csv", series(steady, step=15), head=("timestamp", "temperature"))
    case("folder: one unit per file", script, [folder] + rng, 0, has=["fridge-A:", "fridge-B:", "2 of 2 unit(s)"])
    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty] + rng, 2, has=["blocked: no readings"])

    f = work / "clean.csv"
    case("example profile is named as unverified", script, [f, "--profile", "chilled-example"], 0,
         has=["0 to 5 C", "made-up example", "verified: false"])
    case("unknown profile is blocked", script, [f, "--profile", "dairy-official"], 2,
         has=["no profile 'dairy-official'", "chilled-example"])
    fahr = series(["38.1", "38.4", "39.0", "38.6", "38.2", "38.0"], unit="SHP-F")
    f = write_csv(work / "fahrenheit.csv", fahr)
    case("profile converted to Fahrenheit", script, [f, "--profile", "chilled-example", "--scale", "F"], 0,
         has=["32 to 41 F", "1.8 F/min"])

    rows = series(steady[:5], fmt="%d/%m/%Y %H:%M", unit="SHP-16")
    f = write_csv(work / "dmy.csv", rows)
    case("day-first times unreadable without a format", script, [f] + rng, 2, has=["unreadable time"])
    case("--time-format reads them", script, [f, "--time-format", "%d/%m/%Y %H:%M"] + rng, 0)

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
