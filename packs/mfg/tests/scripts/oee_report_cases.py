#!/usr/bin/env python3
"""Run oee-report's script on small made-up machine logs and compare each exit code with the expected one.

  oee_report_cases.py <path to packs/mfg> <parent folder>

A NEW folder <parent>/mfg-oee-report/ is made (the run refuses if it exists) and filled with shift and downtime
CSV files built here. Each check prints one line: ok or BAD, the label and the exit code. A check can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The script exits 1 when any check is wrong. All machines and numbers are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["machine", "date", "shift", "start", "end", "planned_stop_min", "ideal_cycle_s", "total_count",
        "good_count"]
DHEAD = ["machine", "start", "end", "reason", "planned"]


def shift(machine, name="Day", date="2026-11-03", start="06:00", end="14:00", stop="30", ideal="30",
          total="780", good="768", **over):
    row = dict(machine=machine, date=date, shift=name, start=start, end=end, planned_stop_min=stop,
               ideal_cycle_s=ideal, total_count=total, good_count=good)
    row.update(over)
    return row


def write_csv(path, rows, head):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def down(machine, start, end, reason="jam", planned="no"):
    return dict(machine=machine, start=start, end=end, reason=reason, planned=planned)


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
    script = (args.pack / "skills" / "oee-report" / "scripts" / "oee_report.py").resolve()
    work = args.parent / "mfg-oee-report"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "availability"])

    # clean: 450 planned, 45 down, 405 run; 780 x 30s = 390 min -> P 96.3%; Q 768/780 = 98.5%; OEE 85.3%
    good = [shift("PRESS-1"), shift("PRESS-1", "Swing", start="14:00", end="22:00", total="760", good="741"),
            shift("PRESS-2", total="700", good="690"),
            shift("PRESS-2", "Swing", start="14:00", end="22:00", total="690", good="684")]
    s = write_csv(work / "clean" / "shifts.csv", good, HEAD)
    d = write_csv(work / "clean" / "downtime.csv",
                  [down("PRESS-1", "2026-11-03 09:10", "2026-11-03 09:55"),
                   down("PRESS-1", "2026-11-03 17:00", "2026-11-03 17:20"),
                   down("PRESS-2", "2026-11-03 15:00", "2026-11-03 15:40", "die change", "yes")], DHEAD)
    case("clean logs pass with known numbers", script, [s, "--downtime", d], 0,
         has=["A 90.0%, P 96.3%, Q 98.5%, OEE 85.3%", "planned 410", "4 of 4", "RESULT pass"],
         lacks=["FAIL", "GAP"])
    case("per machine and per shift totals", script, [s, "--downtime", d], 0,
         has=["PRESS-1: 2 shift(s)", "shift Swing: 2 shift(s)", "benchmark for comparison only"])
    out = work / "report.csv"
    case("--out writes a new file", script, [s, "--downtime", d, "--out", out], 0, has=[f"wrote {out}"])
    case("--out refuses to overwrite", script, [s, "--downtime", d, "--out", out], 2, has=["never overwrites"])

    case("no downtime source is not verified", script, [s], 2, has=["no unplanned downtime given"])
    case("--no-downtime states none", script, [s, "--no-downtime"], 0, has=["A 100.0%"])
    case("--downtime with --no-downtime is blocked", script, [s, "--downtime", d, "--no-downtime"], 2,
         has=["not both"])

    s = write_csv(work / "good-over.csv", [shift("PRESS-1", total="500", good="520")], HEAD)
    case("good above total fails", script, [s, "--no-downtime"], 1, has=["good count 520 is more than the total"])

    s = write_csv(work / "fast.csv", [shift("PRESS-2", total="900", good="885")], HEAD)
    d = write_csv(work / "fast-down.csv", [down("PRESS-2", "2026-11-03 10:00", "2026-11-03 10:30")], DHEAD)
    case("performance above 100% fails", script, [s, "--downtime", d], 1, has=["performance 107.1%"],
         lacks=["OEE 98.3%"])
    # 450 planned, 0 down: 905 x 30s = 452.5 min -> 100.6%, inside the 2-point tolerance
    s = write_csv(work / "edge.csv", [shift("PRESS-2", total="905", good="900")], HEAD)
    case("performance within tolerance passes", script, [s, "--no-downtime"], 0, has=["P 100.6%"])
    case("zero tolerance fails it", script, [s, "--no-downtime", "--perf-tolerance", "0"], 1,
         has=["performance 100.6%"])

    case("non-numeric tolerance is blocked", script, [s, "--no-downtime", "--perf-tolerance", "abc"], 2,
         has=["is not a number"], lacks=["Traceback"])
    s = write_csv(work / "zero-out.csv", [shift("PRESS-1", total="0", good="0")], HEAD)
    case("no pieces in run time is OEE 0, not a silent pass", script, [s, "--no-downtime"], 0,
         has=["P 0.0%, Q -, OEE 0.0%", "1 of 1"])

    s = write_csv(work / "neg.csv", [shift("PRESS-1", total="-5", good="")], HEAD)
    case("negative count fails", script, [s, "--no-downtime"], 1, has=["below zero"])

    head = HEAD + ["reject_count"]
    s = write_csv(work / "sum.csv", [shift("PRESS-1", total="780", good="768", reject_count="20")], head)
    case("good + rejects not equal to total fails", script, [s, "--no-downtime"], 1, has=["= 788, but the total"])
    s = write_csv(work / "rejects.csv", [shift("PRESS-1", total="780", good="", reject_count="12")], head)
    case("good worked out from rejects", script, [s, "--no-downtime"], 0, has=["Q 98.5%"])

    s = write_csv(work / "backwards.csv", [shift("PRESS-1", start="2026-11-03 14:00", end="2026-11-03 06:00",
                                                 date="")], HEAD)
    case("end before start fails", script, [s, "--no-downtime"], 1, has=["is not after start"])
    s = write_csv(work / "night.csv", [shift("PRESS-1", "Night", start="22:00", end="06:00")], HEAD)
    case("night shift over midnight is read as next day", script, [s, "--no-downtime"], 0, has=["planned 450"])

    s = write_csv(work / "too-much-down.csv", [shift("PRESS-1")], HEAD)
    d = write_csv(work / "too-much-down-d.csv", [down("PRESS-1", "2026-11-03 06:00", "2026-11-03 14:00")], DHEAD)
    case("downtime above planned time fails", script, [s, "--downtime", d], 1, has=["is more than the planned time"])

    s = write_csv(work / "all-break.csv", [shift("PRESS-1", stop="480")], HEAD)
    case("counts in a fully planned-off shift fail", script, [s, "--no-downtime"], 1, has=["fill the 480 min"])
    s = write_csv(work / "off.csv", [shift("PRESS-1"), shift("PRESS-1", "Swing", start="14:00", end="22:00",
                                                             stop="480", total="0", good="0")], HEAD)
    case("planned-off shift with no counts is left out", script, [s, "--no-downtime"], 0, has=["not scheduled"])

    s = write_csv(work / "zero-ideal.csv", [shift("PRESS-1", ideal="0")], HEAD)
    case("ideal cycle of zero fails", script, [s, "--no-downtime"], 1, has=["zero or less"])

    s = write_csv(work / "dup.csv", [shift("PRESS-1"), shift("PRESS-1")], HEAD)
    case("duplicate shift record fails", script, [s, "--no-downtime"], 1, has=["duplicate shift record"])

    s = write_csv(work / "ovl.csv", [shift("PRESS-1")], HEAD)
    d = write_csv(work / "ovl-d.csv", [down("PRESS-1", "2026-11-03 09:00", "2026-11-03 09:40"),
                                       down("PRESS-1", "2026-11-03 09:30", "2026-11-03 10:00")], DHEAD)
    case("overlapping downtime fails and counts once", script, [s, "--downtime", d], 1,
         has=["overlap from 2026-11-03 09:30", "down 60"])

    s = write_csv(work / "gap.csv", [shift("CNC-1"), shift("CNC-1", "Swing", start="14:00", end="22:00"),
                                     shift("CNC-2")], HEAD)
    case("missing record of one machine is a gap, not a fail", script, [s, "--no-downtime"], 0,
         has=["GAP CNC-2: no record for 2026-11-03 Swing", "1 log gap(s)"])
    d = write_csv(work / "gap-d.csv", [down("CNC-2", "2026-11-03 13:30", "2026-11-03 14:30")], DHEAD)
    case("downtime outside logged shifts is a gap", script, [s, "--downtime", d], 0,
         has=["30 min outside every logged shift"])

    s = write_csv(work / "no-ideal.csv", [shift("PRESS-1", ideal="")], HEAD)
    case("missing ideal cycle is not verified", script, [s, "--no-downtime"], 2, has=["no ideal cycle time"])
    ideal = work / "ideal.json"
    ideal.write_text(json.dumps({"machines": {"PRESS-1": {"ideal_cycle_s": 30}}}))
    case("ideal cycle from --ideal file", script, [s, "--no-downtime", "--ideal", ideal], 0, has=["P 86.7%"])
    s = write_csv(work / "bad-num.csv", [shift("PRESS-1", total="lots")], HEAD)
    case("unreadable count is not verified", script, [s, "--no-downtime"], 2, has=["unreadable total_count"])
    d = write_csv(work / "bad-time-d.csv", [down("PRESS-1", "yesterday", "2026-11-03 10:00")], DHEAD)
    s = write_csv(work / "bt.csv", [shift("PRESS-1")], HEAD)
    case("unreadable downtime time is not verified", script, [s, "--downtime", d], 2, has=["unreadable time"])

    dmin = work / "minutes-d.csv"
    write_csv(dmin, [{"machine": "PRESS-1", "start": "2026-11-03 09:10", "minutes": "45"}],
              ["machine", "start", "minutes"])
    case("downtime given as minutes", script, [s, "--downtime", dmin], 0, has=["down 45"])

    odd = ["Asset", "Begin", "Finish", "Parts", "OK"]
    s = write_csv(work / "odd.csv", [{"Asset": "PRESS-1", "Begin": "2026-11-03 06:00", "Finish": "2026-11-03 14:00",
                                      "Parts": "780", "OK": "768"}], odd)
    case("unknown start and end columns are blocked", script, [s, "--no-downtime"], 2, has=["columns seen: Asset", "--map"])
    case("--map names the columns", script,
         [s, "--no-downtime", "--map", "machine=Asset", "--map", "start=Begin", "--map", "end=Finish",
          "--map", "total_count=Parts", "--map", "good_count=OK"], 2, has=["no ideal cycle time"])
    case("bad --map is blocked", script, [s, "--map", "asset=Asset"], 2, has=["not a column name"])
    empty = write_csv(work / "empty.csv", [], HEAD)
    case("no rows is blocked", script, [empty, "--no-downtime"], 2, has=["blocked: no shift rows"])
    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
