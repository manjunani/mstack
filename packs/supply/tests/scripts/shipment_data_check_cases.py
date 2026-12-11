#!/usr/bin/env python3
"""Run shipment-data-check's script on small made-up shipment files and compare each exit code with the expected one.

  shipment_data_check_cases.py <path to packs/supply> <parent folder>

A NEW folder <parent>/supply-shipment-data-check/ is made (the run refuses if it exists) and filled with CSV and
JSON shipment files built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one.
A case can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that
fits the exit code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All names, addresses and codes are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["shipment_id", "order_date", "ship_date", "delivery_date",
        "from_name", "from_line1", "from_city", "from_postal", "from_country",
        "to_name", "to_line1", "to_city", "to_postal", "to_country",
        "weight", "weight_unit", "length", "width", "height", "dim_unit", "hs_code", "incoterm", "mode"]


def ship(sid, **over):
    """One correct international shipment, India to Germany; keyword arguments override a column."""
    row = dict(shipment_id=sid, order_date="2026-11-01", ship_date="2026-11-03", delivery_date="2026-11-10",
               from_name="Example Parts Pvt Ltd", from_line1="12 Test Road", from_city="Pune", from_postal="411001",
               from_country="IN", to_name="Muster Handel GmbH", to_line1="Beispielstrasse 4", to_city="Hamburg",
               to_postal="20095", to_country="DE", weight="12.5", weight_unit="kg", length="40", width="30",
               height="30", dim_unit="cm", hs_code="8471.30", incoterm="DAP Hamburg", mode="air")
    row.update(over)
    return row


def write_csv(path, rows, head=HEAD):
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
    script = (args.pack / "skills" / "shipment-data-check" / "scripts" / "shipment_check.py").resolve()
    work = args.parent / "supply-shipment-data-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    asof = ["--as-of", "2026-12-10"]

    def run(label, name, rows, want, extra=(), head=HEAD, **kw):
        f = write_csv(work / f"{name}.csv", rows, head)
        case(label, script, [f] + list(extra) + asof, want, **kw)
        return f

    case("help", script, ["--help"], 0, has=["Exit codes", "Incoterms 2020"])
    clean = [ship(f"S-{n}") for n in range(1, 4)]
    clean_file = run("clean shipments pass", "clean", clean, 0, has=["RESULT pass", "3 of 3"])
    run("duplicate id fails", "dup", [ship("S-1"), ship("S-1")], 1, has=["S-1: duplicate shipment id"])
    run("missing city fails", "no-city", [ship("S-1", to_city="")], 1, has=["ship-to address missing city"])
    run("UK suggests GB", "uk", [ship("S-1", to_country="UK", to_postal="LS1 4AP")], 1, has=["did you mean GB"])
    run("three-letter code fails", "deu", [ship("S-1", to_country="DEX")], 1, has=["not a two-letter"])
    run("unknown alpha-2 fails", "zz", [ship("S-1", to_country="ZZ")], 1, has=["not in references/country-codes.json"])
    run("bad postal shape fails", "zip", [ship("S-1", to_postal="2009")], 1, has=["does not fit the DE pattern"])
    run("postal for unlisted country not checked", "unlisted",
        [ship("S-1", to_country="KE", to_postal="anything")], 0, lacks=["pattern"])
    run("zero weight fails", "w0", [ship("S-1", weight="0")], 1, has=["not above zero"])
    run("heavy parcel fails", "heavy", [ship("S-1", weight="200", weight_unit="lb")], 1, has=["above the 70 kg limit"])
    run("heavy parcel passes with freight limit", "heavy2", [ship("S-1", weight="200", weight_unit="lb")], 0,
        extra=["--max-weight-kg", "1000"])
    run("unreadable weight not verified", "wx", [ship("S-1", weight="heavy")], 2, has=["unreadable weight"])
    run("long side fails", "long", [ship("S-1", length="120", dim_unit="in")], 1, has=["length 120 in is above"])
    run("negative height fails", "neg", [ship("S-1", height="-5")], 1, has=["height -5 cm is not above zero"])
    run("short HS code fails", "hs5", [ship("S-1", hs_code="8471.3")], 1, has=["has 5 digits"])
    run("HS chapter 77 fails", "hs77", [ship("S-1", hs_code="770100")], 1, has=["chapter 77"])
    run("HS letters fail", "hsx", [ship("S-1", hs_code="84AB30")], 1, has=["other than digits"])
    run("10-digit HS passes", "hs10", [ship("S-1", hs_code="8471.30.0100")], 0)
    run("no HS on international fails", "hsnone", [ship("S-1", hs_code="")], 1, has=["no HS code on an international"])
    run("no HS on domestic passes", "domestic",
        [ship("S-1", hs_code="", incoterm="", to_name="Second Office", to_line1="3 Demo Lane", to_city="Mumbai",
              to_postal="400001", to_country="IN")], 0)
    run("DAT fails with DPU hint", "dat", [ship("S-1", incoterm="DAT")], 1, has=["DPU is the 2020 rule"])
    run("made-up incoterm fails", "xyz", [ship("S-1", incoterm="FOX")], 1, has=["not one of the Incoterms 2020"])
    run("no incoterm on international fails", "incnone", [ship("S-1", incoterm="")], 1, has=["no Incoterm"])
    run("FOB by air warns but passes", "fobair", [ship("S-1", incoterm="FOB Mumbai", mode="air")], 0,
        has=["WARN S-1: FOB is a sea"])
    run("delivery before ship fails", "dates", [ship("S-1", delivery_date="2026-11-02")], 1,
        has=["delivery date 2026-11-02 is before the ship date"])
    run("ship before order fails", "dates2", [ship("S-1", order_date="2026-11-05")], 1,
        has=["ship date 2026-11-03 is before the order date"])
    run("future delivery warns", "future", [ship("S-1", delivery_date="2026-12-20")], 0, has=["WARN", "after 2026-12-10"])
    run("unreadable date not verified", "baddate", [ship("S-1", ship_date="3rd Nov")], 2, has=["unreadable ship date"])
    run("other date format with --date-format", "dmy",
        [ship("S-1", order_date="01/11/2026", ship_date="03/11/2026", delivery_date="10/11/2026")], 0,
        extra=["--date-format", "%d/%m/%Y"])

    nodims = [h for h in HEAD if h not in ("length", "width", "height", "dim_unit")]
    run("missing dimension columns not verified", "nodims", [ship("S-1")], 2, head=nodims,
        has=["dimensions: no column found"])
    run("--skip dimensions passes", "nodims2", [ship("S-1")], 0, head=nodims, extra=["--skip", "dimensions"])

    odd = [h if h != "shipment_id" else "Consignment" for h in HEAD]
    rows = [{("Consignment" if k == "shipment_id" else k): v for k, v in ship("S-1").items()}]
    f = write_csv(work / "odd.csv", rows, odd)
    case("no id column is blocked", script, [f] + asof, 2, has=["columns seen:", "--map id="])
    case("--map names the id column", script, [f, "--map", "id=Consignment"] + asof, 0)
    case("bad --map is blocked", script, [f, "--map", "shipment=Consignment"] + asof, 2, has=["canonical name"])

    jf = work / "shipments.json"
    jf.write_text(json.dumps([ship("J-1"), ship("J-2", incoterm="DDU")]))
    case("json list checked", script, [jf] + asof, 1, has=["J-2: Incoterm DDU", "1 of 2"])

    empty = write_csv(work / "empty.csv", [])
    case("empty file is blocked", script, [empty] + asof, 2, has=["blocked: no shipments"])
    case("missing file is blocked", script, [work / "nope.csv"] + asof, 2, has=["does not exist"])
    case("bad unit option is blocked", script, [clean_file, "--weight-unit", "stone"] + asof, 2, has=["unknown unit"])

    before = clean_file.read_bytes()
    case("input left unchanged", script, [clean_file] + asof, 0)
    if clean_file.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file was changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
