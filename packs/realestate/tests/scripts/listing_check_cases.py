#!/usr/bin/env python3
"""Run listing-check's script on small made-up listing files and compare each exit code with the expected one.

  listing_check_cases.py <path to packs/realestate> <parent folder>

A NEW folder <parent>/realestate-listing-check/ is made (the run refuses if it exists) and filled with CSV and
JSON listings built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A
case can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that
fits the exit code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All
addresses and amounts are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["listing_id", "address", "city", "price", "size_sqft", "beds", "baths", "type", "photos"]


def listing(lid, address, price="450000", size="1500", beds="3", baths="2", ptype="house", photos="6",
            city="Example City", **over):
    row = dict(listing_id=lid, address=address, city=city, price=price, size_sqft=size, beds=beds, baths=baths,
               type=ptype, photos=photos)
    row.update(over)
    return row


def base():
    """Five clean houses, all near 300 per sqft."""
    return [listing("H-1", "12 Elm Street"), listing("H-2", "48 Birch Road", "480000", "1600"),
            listing("H-3", "7 Cedar Lane", "465000", "1550"), listing("H-4", "90 Maple Avenue", "435000", "1450"),
            listing("H-5", "3 Oak Court", "470000", "1580", beds="4", baths="3")]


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
    script = (args.pack / "skills" / "listing-check" / "scripts" / "listing_check.py").resolve()
    work = args.parent / "realestate-listing-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "duplicates"])

    f = write_csv(work / "clean.csv", base())
    case("clean listings pass", script, [f], 0, has=["RESULT pass", "5 of 5", "no duplicates", "compared for 5"])

    rows = base() + [listing("H-6", "12 elm st.", "452000")]
    f = write_csv(work / "dup-address.csv", rows)
    case("same address in other spelling fails", script, [f], 1, has=["duplicate address: H-1, H-6"])

    rows = base() + [listing("H-6", "1 Harbour View Unit 2", "300000", "1000"),
                     listing("H-7", "1 Harbour View #5", "300000", "1000")]
    f = write_csv(work / "units.csv", rows)
    case("different units in one building are not duplicates", script, [f], 0, lacks=["duplicate address"])
    rows = base() + [listing("H-6", "1 Harbour View Apt 5", "300000", "1000"),
                     listing("H-7", "1 Harbour View #5", "300000", "1000")]
    f = write_csv(work / "same-unit.csv", rows)
    case("Apt 5 and #5 are the same unit", script, [f], 1, has=["duplicate address: H-6, H-7"])

    rows = base() + [listing("H-1", "5 Station Road")]
    f = write_csv(work / "dup-id.csv", rows)
    case("listing id used twice fails", script, [f], 1, has=["H-1: listing id used 2 times"])

    rows = base()
    rows[1]["price"] = ""
    rows[2]["photos"] = "0"
    rows[3]["address"] = ""
    f = write_csv(work / "missing.csv", rows)
    case("missing price, photos and address fail", script, [f], 1,
         has=["H-2: missing price", "H-3: 0 photos", "H-4: missing address"])

    head = [h for h in HEAD if h != "photos"]
    f = write_csv(work / "no-photo-column.csv", base(), head)
    case("no photos column fails with a --map hint", script, [f], 1, has=["no column for 'photos'", "--map photos="])

    rows = base()
    rows[0]["photos"] = "https://example.com/a.jpg;https://example.com/b.jpg"
    rows[1]["photos"] = ""
    f = write_csv(work / "photo-links.csv", rows)
    case("photo links are counted, empty fails", script, [f, "--min-comps", "3"], 1,
         has=["H-2: 0 photos"], lacks=["H-1: 0 photos"])

    rows = base() + [listing("H-6", "21 Pine Drive", size="12")]
    f = write_csv(work / "size-range.csv", rows)
    case("size out of range fails", script, [f], 1, has=["H-6: size 12 sqft is outside"])

    rows = base() + [listing("H-6", "21 Pine Drive", price="0")]
    f = write_csv(work / "price-range.csv", rows)
    case("price of zero fails", script, [f], 1, has=["H-6: price 0 is outside"])
    case("--price-min moves the range", script, [f, "--price-min", "0"], 1,
         has=["H-6: price per sqft"], lacks=["price 0 is outside"])

    rows = [listing(f"Z-{i}", f"{i} Zero Road", price="0") for i in range(1, 5)]
    f = write_csv(work / "zero-median.csv", rows)
    case("all-zero prices with --price-min 0 do not crash the band", script, [f, "--price-min", "0"], 2,
         has=["the median of its 3 comparables is 0"], lacks=["Traceback"])

    rows = base() + [listing("H-6", "21 Pine Drive", beds="2.5", baths="1.25")]
    f = write_csv(work / "rooms.csv", rows)
    case("half bed and quarter bath fail", script, [f], 1, has=["beds 2.5 is not a whole number", "baths 1.25"])

    rows = base() + [listing("H-6", "21 Pine Drive", ptype="castle")]
    f = write_csv(work / "type.csv", rows)
    case("unknown type fails", script, [f], 1, has=["type 'castle' is not in the allowed list"])
    types = work / "types.json"
    types.write_text(json.dumps({"types": {"value": ["house", "castle"]}}))
    case("--types file accepts it; its own type has no comparables", script, [f, "--types", types], 2,
         lacks=["not in the allowed list"], has=["H-6: price per sqft not compared"])
    case("--min-comps 0 is blocked", script, [f, "--min-comps", "0"], 2, has=["--min-comps must be"])

    rows = base() + [listing("H-6", "21 Pine Drive", "150000", "1500")]
    f = write_csv(work / "band.csv", rows)
    case("price per area far below comparables fails", script, [f], 1, has=["H-6: price per sqft 100.00 is -67%"])
    case("a wider band lets it through", script, [f, "--band", "80"], 0, lacks=["FAIL"])

    rows = base()[:3]
    f = write_csv(work / "few.csv", rows)
    case("too few comparables is not verified", script, [f], 2,
         has=["2 comparable(s) in its group, 3 needed", "RESULT not verified"])
    comps = write_csv(work / "comps.csv", [listing("C-1", "1 Comp Way", "300000", "1000"),
                                           listing("C-2", "2 Comp Way", "310000", "1000")])
    case("--comps file adds comparables", script, [f, "--comps", comps], 0, has=["comparables file: 2 usable"])

    rows = base() + [listing("L-1", "4 Field Lane", "90000", "40000", beds="", baths="", ptype="land")]
    f = write_csv(work / "land.csv", rows)
    case("land needs no beds or baths", script, [f], 2, lacks=["missing beds", "missing baths"],
         has=["L-1: price per sqft not compared"])

    rows = base() + [listing("H-6", "21 Pine Drive", price="call for price")]
    f = write_csv(work / "unreadable.csv", rows)
    case("unreadable price is not verified", script, [f], 2, has=["unreadable price 'call for price'"])

    rows = base() + [listing(f"N-{i}", f"{i} North Street", "900000", "1500", city="Other Town") for i in range(1, 6)]
    f = write_csv(work / "two-cities.csv", rows)
    case("two cities without --group-by warn and fail the band", script, [f], 1, has=["WARN column 'city'"])
    case("--group-by city compares within each city", script, [f, "--group-by", "city"], 0,
         lacks=["WARN column 'city'"])
    case("--group-by a missing column is blocked", script, [f, "--group-by", "suburb"], 2, has=["not in the file"])

    j = work / "listings.json"
    items = [dict(r, photos=["https://example.org/1.jpg", "https://example.org/2.jpg"]) for r in base()]
    j.write_text(json.dumps({"listings": items}))
    case("json listings pass", script, [j], 0, has=["5 listings", "RESULT pass"])

    head = ["Ref", "Where", "Asking", "Floor m2", "Bedrooms", "Bathrooms", "Kind", "Pictures"]
    rows = [dict(zip(head, [r["listing_id"], r["address"], r["price"], str(int(r["size_sqft"]) // 10), r["beds"],
                            r["baths"], r["type"], r["photos"]])) for r in base()]
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("no address or price column is blocked", script, [f], 2, has=["columns seen: Ref", "--map address="])
    case("--map names the columns, sqm inferred", script,
         [f, "--map", "address=Where", "--map", "price=Asking", "--map", "size=Floor m2", "--map", "id=Ref"], 0,
         has=["sqm"])
    case("bad --map is blocked", script, [f, "--map", "street=Where"], 2, has=["not a canonical name"])

    empty = write_csv(work / "empty.csv", [])
    case("no listings is blocked", script, [empty], 2, has=["blocked: no listings"])
    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])
    case("bad --band is blocked", script, [work / "clean.csv", "--band", "-5"], 2, has=["not a positive percent"])

    before = (work / "clean.csv").read_bytes()
    case("input is left unchanged", script, [work / "clean.csv"], 0)
    if (work / "clean.csv").read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
