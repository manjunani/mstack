#!/usr/bin/env python3
"""Run meter-data-check's script on small made-up interval files and compare each exit code with the expected one.

  meter_data_check_cases.py <path to packs/energy> <parent folder>

A NEW folder <parent>/energy-meter-data-check/ is made (the run refuses if it exists) and filled with CSV files
built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The run exits 1 when any case is wrong. Meter ids and values are made up. No network.
"""
import argparse
import csv
import datetime as dt
import hashlib
import pathlib
import random
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["timestamp", "meter_id", "kwh"]
START = dt.datetime(2026, 11, 3, 0, 0)
BASE = ["0.41", "0.38", "0.36", "0.35", "0.37", "0.39", "0.44", "0.52", "0.61", "0.58", "0.55", "0.49"]


def series(meter, minutes=30, n=12, values=BASE, start=START, fmt="%Y-%m-%dT%H:%M"):
    return [{"timestamp": (start + dt.timedelta(minutes=minutes * i)).strftime(fmt), "meter_id": meter,
             "kwh": values[i % len(values)]} for i in range(n)]


def write_csv(path, rows, head=HEAD):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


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
    script = (args.pack / "skills" / "meter-data-check" / "scripts" / "meter_data_check.py").resolve()
    work = args.parent / "energy-meter-data-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "--spike-multiple"])

    clean = series("MTR-A01") + series("MTR-B02", values=BASE[::-1])
    f = write_csv(work / "clean.csv", clean)
    before = digest(f)
    case("clean two meters pass", script, [f], 0,
         has=["RESULT pass", "12 of 12 intervals present", "interval 30 min", "upper limit not checked"],
         lacks=["FAIL"])

    shuffled = list(clean)
    random.Random(7).shuffle(shuffled)
    f2 = write_csv(work / "shuffled.csv", shuffled)
    case("rows out of file order still pass", script, [f2], 0, lacks=["FAIL"])

    rows = [r for r in series("MTR-A01") if r["timestamp"][11:] not in ("02:00", "02:30")]
    case("gap names the missing intervals", script, [write_csv(work / "gap.csv", rows)], 1,
         has=["2 interval(s) missing", "2026-11-03T02:00", "2026-11-03T02:30", "10 of 12"])

    rows = series("MTR-A01")
    rows.insert(5, dict(rows[4]))
    case("duplicate with the same value", script, [write_csv(work / "dup-same.csv", rows)], 1,
         has=["duplicate", "same value"], lacks=["gap:"])
    rows = series("MTR-A01")
    rows.insert(5, dict(rows[4], kwh="0.99"))
    case("duplicate with conflicting values", script, [write_csv(work / "dup-conflict.csv", rows)], 1,
         has=["conflicting values", "(0.99)"])

    rows = series("MTR-A01")
    rows.insert(4, {"timestamp": "2026-11-03T01:40", "meter_id": "MTR-A01", "kwh": "0.30"})
    case("step shorter than the interval is an overlap", script,
         [write_csv(work / "overlap.csv", rows), "--interval", "30"], 1, has=["overlap", "10 min after"])

    rows = series("MTR-A01", n=6) + series("MTR-A01", n=6, start=START + dt.timedelta(minutes=200))
    case("step off the grid is a gap", script, [write_csv(work / "offgrid.csv", rows), "--interval", "30"], 1,
         has=["off the 30 min grid"])

    head = ["start", "end", "meter_id", "kwh"]

    def ended(n, length=30, step=30, at=START):
        return [{"start": (at + dt.timedelta(minutes=step * i)).isoformat(timespec="minutes"),
                 "end": (at + dt.timedelta(minutes=step * i + length)).isoformat(timespec="minutes"),
                 "meter_id": "MTR-E05", "kwh": BASE[i % 12]} for i in range(n)]
    case("start and end columns pass", script, [write_csv(work / "ends-ok.csv", ended(8), head)], 0)
    rows = ended(8)
    rows[3]["end"] = "2026-11-03T02:15"
    rows[4]["start"] = "2026-11-03T02:00"
    rows[4]["end"] = "2026-11-03T02:30"
    case("interval starting before the last one ends", script,
         [write_csv(work / "ends-overlap.csv", rows, head), "--interval", "30"], 1, has=["before the previous"])
    rows = ended(8)
    del rows[4]
    case("end column gap", script, [write_csv(work / "ends-gap.csv", rows, head), "--interval", "30"], 1,
         has=["nothing from 2026-11-03T02:00"])
    rows = ended(8)
    rows[2]["end"] = "2026-11-03T01:20"
    case("interval of the wrong length", script, [write_csv(work / "ends-length.csv", rows, head), "--interval", "30"],
         1, has=["not 30 min"])

    rows = series("MTR-A01")
    rows[3]["kwh"] = ""
    case("empty value is missing", script, [write_csv(work / "missing.csv", rows)], 1, has=["has no kWh value"])

    rows = series("MTR-A01")
    rows[3]["kwh"] = "-0.20"
    f = write_csv(work / "negative.csv", rows)
    case("negative kWh fails", script, [f], 1, has=["negative", "-0.20 kWh"])
    case("negative allowed for export channels", script, [f, "--allow-negative"], 0, lacks=["negative:"])

    case("value above --max-kwh fails", script, [work / "clean.csv", "--max-kwh", "0.6"], 1,
         has=["above --max-kwh 0.6", "0.61"], lacks=["upper limit not checked"])

    rows = series("MTR-A01")
    rows[7]["kwh"] = "6.50"
    f = write_csv(work / "spike.csv", rows)
    case("spike above 10x the median fails", script, [f], 1, has=["spike", "6.50 kWh", "limit 10x"])
    case("spike as a warning passes", script, [f, "--spike-warn"], 0, has=["WARN MTR-A01 spike", "1 warning(s)"])
    case("higher spike multiple passes", script, [f, "--spike-multiple", "20"], 0, lacks=["spike:"])
    case("spike multiple of 1 or less is blocked", script, [f, "--spike-multiple", "1"], 2, has=["above 1"])
    case("NaN spike multiple is blocked, not a crash", script, [f, "--spike-multiple", "NaN"], 2,
         has=["finite numbers"], lacks=["Traceback"])
    case("infinite --max-kwh is blocked", script, [f, "--max-kwh", "Infinity"], 2, has=["finite numbers"])
    case("NaN --interval is blocked, not a crash", script, [f, "--interval=nan"], 2,
         has=["finite numbers"], lacks=["Traceback"])

    rhead = ["timestamp", "meter_id", "reading"]

    def register(values, meter="MTR-R07"):
        return [{"timestamp": (START + dt.timedelta(hours=i)).strftime("%Y-%m-%dT%H:%M"), "meter_id": meter,
                 "reading": v} for i, v in enumerate(values)]
    ok = ["1000.0", "1001.2", "1002.3", "1003.5", "1004.4", "1005.6", "1006.9"]
    case("rising register passes", script, [write_csv(work / "reg-ok.csv", register(ok), rhead)], 0,
         has=["register readings only"])
    down = ok[:3] + ["1001.8"] + ok[4:]
    case("register that goes down fails", script, [write_csv(work / "reg-down.csv", register(down), rhead)], 1,
         has=["register went down", "1001.8 after 1002.3"])
    wrap = ["99996.0", "99997.1", "99998.3", "99999.2", "0.4", "1.5", "2.7"]
    f = write_csv(work / "reg-wrap.csv", register(wrap), rhead)
    case("register wrap without --rollover fails", script, [f], 1, has=["register went down"])
    case("register wrap with --rollover warns", script, [f, "--rollover", "100000"], 0, has=["WARN", "rollover"])
    case("drop mid-range is not a wrap", script,
         [write_csv(work / "reg-mid.csv", register(down), rhead), "--rollover", "100000"], 1,
         has=["register went down"], lacks=["rollover:"])
    jump = ok[:4] + ["1050.0", "1051.1", "1052.3"]
    case("register step spike", script, [write_csv(work / "reg-jump.csv", register(jump), rhead)], 1,
         has=["step between register readings"])
    case("negative register reading", script,
         [write_csv(work / "reg-neg.csv", register(["-5.0", "-4.0", "-3.0", "-2.0"]), rhead)], 1,
         has=["register reading -5.0"])

    rows = series("MTR-A01")
    rows[-1]["timestamp"] = "03/11/2026 05:30"
    case("unreadable timestamp is not verified", script, [write_csv(work / "bad-ts.csv", rows)], 2,
         has=["NOT VERIFIED", "cannot read '03/11/2026 05:30'"])
    rows = series("MTR-A01", fmt="%d/%m/%Y %H:%M")
    case("--date-format reads other dates", script,
         [write_csv(work / "dmy.csv", rows), "--date-format", "%d/%m/%Y %H:%M"], 0)
    rows = series("MTR-A01")
    rows[2]["kwh"] = "ERR"
    case("unreadable value is not verified", script, [write_csv(work / "bad-val.csv", rows)], 2,
         has=["unreadable kwh 'ERR'"], lacks=["gap:"])
    rows = series("MTR-A01") + series("MTR-S09", n=1)
    case("single-row meter is not verified", script, [write_csv(work / "single.csv", rows)], 2,
         has=["cannot find the interval", "too few"])
    case("all-zero meter has no spike check", script,
         [write_csv(work / "zero.csv", series("MTR-Z00", values=["0"]))], 2, has=["median kWh is 0"])
    rows = series("MTR-A01")
    for r in rows[:6]:
        r["timestamp"] += "+05:30"
    case("mixed offset and naive times not verified", script, [write_csv(work / "mixed-tz.csv", rows)], 2,
         has=["some timestamps have a UTC offset"])
    rows = series("MTR-A01", start=dt.datetime(2026, 11, 3, 5, 30))
    for r in rows:
        r["timestamp"] += "+05:30"
    rows2 = series("MTR-A01", start=dt.datetime(2026, 11, 3, 6, 0), n=1)
    rows2[0]["timestamp"] = "2026-11-03T00:30Z"
    case("offsets compared in UTC", script, [write_csv(work / "utc.csv", rows + rows2)], 1,
         has=["duplicate", "2026-11-03T06:00+05:30"])

    times = [0, 15, 45, 50, 110, 130, 200]
    rows = [{"timestamp": (START + dt.timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M"), "meter_id": "MTR-X11",
             "kwh": "0.40"} for m in times]
    f = write_csv(work / "ragged.csv", rows)
    case("no clear interval is not verified", script, [f], 2, has=["no clear interval"])
    case("given interval checks the ragged file", script, [f, "--interval", "15"], 1, has=["overlap", "gap"])

    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])
    case("folder is blocked", script, [work], 2, has=["is a folder"])
    case("header only is blocked", script, [write_csv(work / "empty.csv", [])], 2, has=["no data rows"])
    odd = ["Logged At", "Meter", "Usage kWh"]
    rows = [{"Logged At": r["timestamp"], "Meter": r["meter_id"], "Usage kWh": r["kwh"]} for r in series("MTR-A01")]
    f = write_csv(work / "odd.csv", rows, odd)
    case("unknown columns are blocked", script, [f], 2, has=["columns seen: Logged At", "--map timestamp="])
    case("--map names the columns", script, [f, "--map", "timestamp=Logged At", "--map", "kwh=Usage kWh"], 0)
    case("bad --map is blocked", script, [f, "--map", "time=Logged At"], 2, has=["not a canonical name"])

    a = write_csv(work / "part-a.csv", series("MTR-A01", n=6))
    b = write_csv(work / "part-b.csv", series("MTR-A01", n=6, start=START + dt.timedelta(minutes=150)))
    case("two files sharing a row", script, [a, b], 1, has=["part-a.csv:7", "part-b.csv:2", "duplicate"])

    out = work / "findings.csv"
    case("--out writes a new findings file", script, [work / "gap.csv", "--out", out], 1, has=["findings written"])
    if not out.exists() or "gap" not in out.read_text():
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD --out file has no gap row")
    case("--out refuses to overwrite", script, [work / "gap.csv", "--out", out], 2, has=["does not overwrite"])
    RESULTS["run"] += 1
    if digest(work / "clean.csv") != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")
    else:
        print("ok  input file unchanged after all runs")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
