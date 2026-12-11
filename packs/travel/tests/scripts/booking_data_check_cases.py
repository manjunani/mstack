#!/usr/bin/env python3
"""Run booking-data-check's script on small made-up booking files and compare each exit code with the expected one.

  booking_data_check_cases.py <path to packs/travel> <parent folder>

A NEW folder <parent>/travel-booking-data-check/ is made (the run refuses if it exists) and filled with CSV and
JSON bookings built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The last line printed is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All names,
flights and bookings are made up. No network.
"""
import argparse
import csv
import hashlib
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["booking_ref", "booking_date", "pax_count", "passenger", "segment", "flight", "origin", "destination",
        "depart", "arrive", "status"]


def booking(ref, segs, pax=("Ada Example",), booked="2026-11-20", count=None, status="HK", **over):
    """Rows of one booking. segs: (flight, origin, destination, depart, arrive) tuples."""
    rows = []
    for n, (flight, org, dst, dep, arr) in enumerate(segs, 1):
        for p in pax:
            row = dict(booking_ref=ref, booking_date=booked, pax_count=str(count if count is not None else len(pax)),
                       passenger=p, segment=str(n), flight=flight, origin=org, destination=dst, depart=dep,
                       arrive=arr, status=status)
            row.update(over)
            rows.append(row)
    return rows


TRIP = [("EXA101", "BLR", "DEL", "2026-12-01 08:00", "2026-12-01 10:45"),
        ("EXA411", "DEL", "LHR", "2026-12-01 12:30", "2026-12-01 17:30")]


def write_csv(path, rows, head=HEAD):
    path.parent.mkdir(parents=True, exist_ok=True)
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
    script = (args.pack / "skills" / "booking-data-check" / "scripts" / "booking_data_check.py").resolve()
    work = args.parent / "travel-booking-data-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes"])

    rows = booking("BK1", TRIP, pax=("Ada Example", "Ben Example")) + \
        booking("BK2", [("EXA220", "BOM", "BLR", "2026-12-03 07:00", "2026-12-03 08:40")], pax=("Cy Sample",))
    f = write_csv(work / "clean.csv", rows)
    before = hashlib.sha256(f.read_bytes()).hexdigest()
    case("clean bookings pass", script, [f], 0, has=["RESULT pass", "2 of 2", "1h45 at DEL", "example values"])
    case("input file is not changed", script, [f], 0)
    if hashlib.sha256(f.read_bytes()).hexdigest() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    short = [TRIP[0], ("EXA411", "DEL", "LHR", "2026-12-01 11:10", "2026-12-01 16:30")]
    f = write_csv(work / "short.csv", booking("BK3", short))
    case("short connection fails", script, [f], 1, has=["25 min to connect at DEL", "below the 45 min"])
    case("--min-connection 20 lets it pass", script, [f, "--min-connection", "20"], 0)
    rules = work / "rules.json"
    rules.write_text(json.dumps({"min_connection_minutes": {"value": 20}, "by_airport": {"value": {"DEL": 60}}}))
    case("airport override in --rules fails it again", script, [f, "--rules", rules], 1, has=["below the 60 min"],
         lacks=["example values"])

    back = [("EXA330", "MAA", "DXB", "2026-12-15 21:00", "2026-12-16 00:10"),
            ("EXA331", "DXB", "FRA", "2026-12-15 23:50", "2026-12-16 04:30")]
    f = write_csv(work / "order.csv", booking("BK4", back))
    case("next segment departs before arrival fails", script, [f], 1, has=["out of time order", "20 min before"])

    f = write_csv(work / "booked-late.csv", booking("BK5", TRIP, booked="2026-12-05"))
    case("travel before booking date fails", script, [f], 1, has=["before the booking date 2026-12-05"])
    f = write_csv(work / "same-day.csv", booking("BK6", TRIP, booked="2026-12-01"))
    case("booking on the travel day passes", script, [f], 0)

    rows = booking("BK7", TRIP, pax=("Ada Example", "Ben Example", "Cy Example"))
    rows = [r for r in rows if not (r["segment"] == "2" and r["passenger"] == "Cy Example")]
    f = write_csv(work / "missing-pax.csv", rows)
    case("passenger missing on a segment fails", script, [f], 1,
         has=["Cy Example is on segment 1 but not on segment 2", "booking says 3 passengers, segment 2 has 2"])

    rows = booking("BK8", TRIP, pax=("Dana Sample",))
    rows[1]["passenger"] = "Dana Sampel"
    f = write_csv(work / "spelling.csv", rows)
    case("misspelt name fails with a hint", script, [f], 1, has=["possibly the same person as Dana Sampel"])

    rows = booking("BK9", TRIP, pax=("Finn Sample",))
    rows[0]["passenger"], rows[1]["passenger"] = "Mr Finn Sample", "SAMPLE/FINN"
    f = write_csv(work / "titles.csv", rows)
    case("title and order variants only warn", script, [f], 0, has=["WARN BK9: one passenger spelled 2 ways"])

    rows = booking("BK10", TRIP, pax=("Ada Example", "Ada Example"), count=1)
    f = write_csv(work / "twice.csv", rows)
    case("same passenger twice on a segment fails", script, [f], 1, has=["is listed 2 times"])

    rows = booking("BK11", TRIP, count=2)
    f = write_csv(work / "count.csv", rows)
    case("stated count differs fails", script, [f], 1, has=["booking says 2 passengers, segment 1 has 1"])

    seg = [("EXA210", "SIN", "BLR", "2026-12-20 08:00", "2026-12-20 09:40")]
    rows = booking("BK12", seg, pax=("Eli Sample",)) + booking("BK13", seg, pax=("Eli Sample",), booked="2026-11-30")
    f = write_csv(work / "dup.csv", rows)
    case("duplicate booking fails", script, [f], 1, has=["duplicate booking: Eli Sample on EXA210", "BK12 and BK13"])
    rows = booking("BK14", seg, pax=("Eli Sample",), status="XX") + booking("BK15", seg, pax=("Eli Sample",))
    f = write_csv(work / "dup-cancelled.csv", rows)
    case("cancelled copy is not a duplicate", script, [f], 0, has=["status XX, left out"], lacks=["duplicate booking"])

    trip = [("EXA105", "BLR", "SIN", "2026-12-12 23:30", "2026-12-13 06:30"),
            ("EXA106", "SIN", "BLR", "2026-12-20 18:30", "2026-12-20 20:15")]
    f = write_csv(work / "return.csv", booking("BK16", trip, booked="2026-11-25"))
    case("return after days is a stopover, not a failure", script, [f], 0, has=["not a connection"])

    tz = [("EXA001", "LHR", "JFK", "2026-12-02T10:00+00:00", "2026-12-02T13:00-05:00"),
          ("EXA002", "JFK", "SFO", "2026-12-02T15:00-05:00", "2026-12-02T18:20-08:00")]
    f = write_csv(work / "offsets.csv", booking("BK17", tz))
    case("westbound times with offsets pass", script, [f], 0, lacks=["durations are not checked"])
    bad_tz = [("EXA001", "LHR", "JFK", "2026-12-02T10:00+00:00", "2026-12-02T04:00-05:00")]
    f = write_csv(work / "offsets-bad.csv", booking("BK18", bad_tz))
    case("arrival before departure with offsets fails", script, [f], 1, has=["before or at its departure"])
    mixed = [("EXA001", "LHR", "JFK", "2026-12-02T10:00+00:00", "2026-12-02 13:00")]
    f = write_csv(work / "mixed.csv", booking("BK19", mixed))
    case("mixed offsets are not verified", script, [f], 2, has=["mix UTC offsets"])

    no_arr = [TRIP[0][:4] + ("",), TRIP[1]]
    f = write_csv(work / "no-arrival.csv", booking("BK20", no_arr))
    case("missing arrival time is not verified", script, [f], 2, has=["no arrival time for segment 1"])
    f = write_csv(work / "bad-time.csv", booking("BK21", TRIP, depart="soon"))
    case("unreadable time is not verified", script, [f], 2, has=["unreadable depart time"])
    head = [h for h in HEAD if h != "booking_date"]
    f = write_csv(work / "no-booked.csv", booking("BK22", TRIP), head)
    case("no booking date column is not verified", script, [f], 2, has=["no booking date column"])

    loop = [("EXA101", "BLR", "BLR", "2026-12-01 08:00", "2026-12-01 10:45")]
    f = write_csv(work / "loop.csv", booking("BK23", loop))
    case("origin equals destination fails", script, [f], 1, has=["origin and destination are both BLR"])

    head = ["PNR", "booking_date", "Pax Full Name", "segment", "flight", "origin", "destination", "depart", "arrive"]
    rows = [{"PNR": r["booking_ref"], "Pax Full Name": r["passenger"], **{k: r[k] for k in head if k in r}}
            for r in booking("BK24", TRIP)]
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("unmapped passenger column is blocked", script, [f], 2, has=["columns seen: PNR", "blocked: no column"])
    case("--map names the columns", script, [f, "--map", "passenger=Pax Full Name"], 0)
    case("bad --map is blocked", script, [f, "--map", "guest=Pax Full Name"], 2, has=["not a canonical name"])

    jfile = work / "bookings.json"
    jfile.write_text(json.dumps([
        {"booking_ref": "J1", "booking_date": "2026-11-20", "pax_count": 2, "passengers": ["Ada Example", "Ben Example"],
         "segments": [{"flight": "EXA101", "origin": "BLR", "destination": "DEL", "depart": "2026-12-01 08:00",
                       "arrive": "2026-12-01 10:45"},
                      {"flight": "EXA411", "origin": "DEL", "destination": "LHR", "depart": "2026-12-01 12:30",
                       "arrive": "2026-12-01 17:30"}]}]))
    case("json file passes", script, [jfile], 0, has=["1 bookings", "RESULT pass"])
    jdir = work / "json-dir"
    jdir.mkdir()
    one = {"booking_date": "2026-11-20", "passengers": ["Eli Sample"],
           "segments": [{"flight": "EXA210", "origin": "SIN", "destination": "BLR", "depart": "2026-12-20 08:00",
                         "arrive": "2026-12-20 09:40"}]}
    (jdir / "a.json").write_text(json.dumps(dict(one, booking_ref="J2")))
    (jdir / "b.json").write_text(json.dumps(dict(one, booking_ref="J3")))
    case("json folder duplicate fails", script, [jdir], 1, has=["J2 and J3"])

    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty], 2, has=["blocked: no bookings"])
    case("missing path is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])
    badrules = work / "bad-rules.json"
    badrules.write_text("{not json")
    case("unreadable rules file is blocked", script, [work / "clean.csv", "--rules", badrules], 2,
         has=["cannot read the rules file"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
