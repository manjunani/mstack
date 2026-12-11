#!/usr/bin/env python3
"""Run rent-roll-check's script on small made-up rent rolls and compare each exit code with the expected one.

  python3 packs/realestate/tests/scripts/rent_roll_check_cases.py packs/realestate <parent folder>

A NEW folder <parent>/realestate-rent-roll-check/ is made (the run refuses if it exists) and filled with rent
rolls and unit lists built here. Each case prints one line: ok or BAD, the label and the exit code. A case can
also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the
exit code. The script exits 1 when any case is wrong. All units, names and amounts are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys
from decimal import Decimal as D

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["unit", "tenant", "lease_start", "lease_end", "monthly_rent", "annual_rent", "status"]
ASOF = ["--as-of", "2026-12-10"]


def lease(unit, start="2026-06-01", end="2027-05-31", monthly="1000.00", tenant=None, status="occupied", **over):
    row = dict(unit=unit, tenant=tenant or f"Resident {unit}", lease_start=start, lease_end=end,
               monthly_rent=monthly, annual_rent=str(D(monthly.replace(",", "")) * 12), status=status)
    row.update(over)
    return row


def vacant(unit):
    return dict(unit=unit, tenant="", lease_start="", lease_end="", monthly_rent="", annual_rent="", status="vacant")


def write_csv(path, rows, head=HEAD):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def units_file(path, units):
    path.write_text("unit\n" + "\n".join(units) + "\n")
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
    script = (args.pack / "skills" / "rent-roll-check" / "scripts" / "rent_roll_check.py").resolve()
    work = args.parent / "realestate-rent-roll-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "--units"])

    clean = [lease("A1"), lease("A2", start="2026-01-01", end="2026-12-31"), lease("A2", start="2027-01-01",
             end="2027-12-31"), lease("A3", monthly="1,250.50"), vacant("A4")]
    f = write_csv(work / "clean.csv", clean)
    u = units_file(work / "units-a.csv", ["A1", "A2", "A3", "A4"])
    case("clean roll with unit list passes", script, [f, "--units", u] + ASOF, 0,
         has=["RESULT pass", "3 occupied, 1 vacant of 4", "match the unit list", "no overlapping"])
    case("back-to-back leases are not an overlap", script, [f, "--units", u] + ASOF, 0, lacks=["overlap from"])
    case("stated totals that match pass", script,
         [f, "--units", u, "--total-units", "4", "--occupied", "3", "--vacant", "1"] + ASOF, 0,
         has=["occupied units 3 as stated", "vacant units 1 as stated"])
    case("A2 ending 2026-12-31 is listed as expiring", script, [f, "--units", u] + ASOF, 0,
         has=["unit A2", "lease ends 2026-12-31, 21 days"])
    case("--days 10 leaves A2 out of the expiring list", script, [f, "--units", u, "--days", "10"] + ASOF, 0,
         has=["within 10 days (by 2026-12-20): 0"], lacks=["lease ends 2026-12-31"])
    case("no unit list is not verified", script, [f] + ASOF, 2, has=["no unit list", "RESULT not verified"])
    case("unit count instead of a list passes", script, [f, "--total-units", "4"] + ASOF, 0, has=["total units 4"])

    f = write_csv(work / "end-before-start.csv", [lease("B1", start="2026-10-01", end="2025-09-30"), lease("B2")])
    case("end before start fails", script, [f, "--total-units", "2"] + ASOF, 1,
         has=["unit B1", "is not before lease end 2025-09-30", "occupancy on 2026-12-10 not worked out"])
    f = write_csv(work / "same-day.csv", [lease("B3", start="2026-06-01", end="2026-06-01")])
    case("start equal to end fails", script, [f, "--total-units", "1"] + ASOF, 1, has=["is not before"])

    f = write_csv(work / "overlap.csv", [lease("C1", start="2025-09-01", end="2026-08-31", status="past"),
                                         lease("C1", start="2026-08-15", end="2027-08-14"), lease("C2")])
    case("overlapping leases fail", script, [f, "--total-units", "2"] + ASOF, 1,
         has=["unit C1: leases overlap from 2026-08-15 to 2026-08-31"], lacks=["unit C2: leases"])
    f = write_csv(work / "overlap-one-day.csv", [lease("C3", start="2026-01-01", end="2026-06-30"),
                                                 lease("C3", start="2026-06-30", end="2027-06-29")])
    case("a shared last day is an overlap", script, [f, "--total-units", "1"] + ASOF, 1,
         has=["overlap from 2026-06-30 to 2026-06-30"])

    f = write_csv(work / "annual.csv", [lease("D1", monthly="1450.00", annual_rent="17000.00"), lease("D2")])
    case("annual rent not monthly x 12 fails", script, [f, "--total-units", "2"] + ASOF, 1,
         has=["unit D1", "x 12 = 17400.00", "off by 400.00"], lacks=["FAIL row 3"])
    f = write_csv(work / "annual-cent.csv", [lease("D3", monthly="1000.00", annual_rent="12000.01")])
    case("one cent on the annual rent is rounding", script, [f, "--total-units", "1"] + ASOF, 0,
         has=["rounding difference"])
    case("zero tolerance fails the cent", script, [f, "--total-units", "1", "--tolerance", "0"] + ASOF, 1,
         has=["off by 0.01"])
    head = [h for h in HEAD if h != "annual_rent"]
    f = write_csv(work / "no-annual.csv", [lease("D4")], head)
    case("no annual column is info, not a failure", script, [f, "--total-units", "1"] + ASOF, 0,
         has=["no annual rent column"])

    f = write_csv(work / "vacant-with-lease.csv", [lease("E1", status="vacant"), lease("E2")])
    case("unit listed vacant with a current lease fails", script, [f, "--total-units", "2"] + ASOF, 1,
         has=["unit E1: listed vacant"])
    f = write_csv(work / "expired-not-vacant.csv", [lease("E3", start="2025-01-01", end="2025-12-31"), lease("E4")])
    case("unit with no current lease not listed vacant fails", script, [f, "--total-units", "2"] + ASOF, 1,
         has=["unit E3: no lease covers 2026-12-10, but the unit is not listed vacant"])
    f = write_csv(work / "future.csv", [lease("E5", start="2027-01-01", end="2027-12-31"), vacant("E5"), lease("E6")])
    case("future lease on a vacant unit passes", script, [f, "--total-units", "2"] + ASOF, 0,
         has=["1 occupied, 1 vacant of 2"])

    f = write_csv(work / "units.csv", [lease("F1"), lease("F2"), lease("F9")])
    u = units_file(work / "units-f.csv", ["F1", "F2", "F3"])
    case("unit missing from roll and extra unit fail", script, [f, "--units", u] + ASOF, 1,
         has=["unit F3: in the unit list but not on the rent roll", "unit F9: on the rent roll but not in the unit list"])
    plain = work / "units-plain.txt"
    plain.write_text("F1\nF2\nF9\n")
    case("plain unit list, one per line", script, [f, "--units", plain] + ASOF, 0)

    f = write_csv(work / "totals.csv", [lease("G1"), lease("G2"), vacant("G3")])
    case("stated occupied and vacant that do not match fail", script,
         [f, "--total-units", "3", "--occupied", "3", "--vacant", "0"] + ASOF, 1,
         has=["occupied units stated 3, but 2", "vacant units stated 0, but 1"])
    case("stated total units that do not match fail", script, [f, "--total-units", "4"] + ASOF, 1,
         has=["total units stated 4, but the rent roll has 3"])

    f = write_csv(work / "no-end.csv", [lease("H1", end=""), lease("H2")])
    case("missing end date is not verified", script, [f, "--total-units", "2"] + ASOF, 2,
         has=["no lease end date", "RESULT not verified"])
    f = write_csv(work / "bad-date.csv", [lease("H3", start="01/06/2026")])
    case("unreadable date is not verified", script, [f, "--total-units", "1"] + ASOF, 2, has=["unreadable lease start"])
    f = write_csv(work / "dmy-dates.csv", [lease("H5", start="01/06/2026", end="31/05/2027")])
    case("--date-format reads other dates", script, [f, "--total-units", "1", "--date-format", "%d/%m/%Y"] + ASOF, 0,
         has=["1 occupied, 0 vacant of 1"])
    f = write_csv(work / "bad-rent.csv", [lease("H4", monthly="1000.00", annual_rent="twelve thousand")])
    case("unreadable rent is not verified", script, [f, "--total-units", "1"] + ASOF, 2, has=["unreadable rent amount"])

    case("missing file is blocked", script, [work / "nope.csv"] + ASOF, 2, has=["blocked:", "does not exist"])
    f = write_csv(work / "empty.csv", [])
    case("empty rent roll is blocked", script, [f] + ASOF, 2, has=["blocked: no rows"])
    head = ["Flat Ref", "Resident", "From", "Expires", "Rent", "Annual", "Status"]
    rows = [dict(zip(head, [r[h] for h in HEAD])) for r in [lease("K1"), lease("K2")]]
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("no unit column is blocked", script, [f] + ASOF, 2, has=["columns seen: Flat Ref", "--map unit="])
    case("no lease date columns is blocked", script, [f, "--map", "unit=Flat Ref"] + ASOF, 2,
         has=["blocked: no lease start or end column"])
    case("--map names the columns", script, [f, "--map", "unit=Flat Ref", "--map", "lease_start=From",
                                             "--map", "lease_end=Expires", "--total-units", "2"] + ASOF, 0)
    case("bad --map is blocked", script, [f, "--map", "apartment=Flat Ref"] + ASOF, 2, has=["not a canonical name"])
    case("bad --as-of is blocked", script, [f, "--as-of", "10/12/2026"], 2, has=["blocked: --as-of"])
    u = work / "no-units.csv"
    u.write_text("")
    case("empty unit list is blocked", script, [work / "clean.csv", "--units", u] + ASOF, 2, has=["has no units"])

    before = (work / "clean.csv").read_bytes()
    case("input left unchanged", script, [work / "clean.csv", "--total-units", "4"] + ASOF, 0)
    if (work / "clean.csv").read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD the rent roll was changed by the script")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
