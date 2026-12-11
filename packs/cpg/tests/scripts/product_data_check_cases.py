#!/usr/bin/env python3
"""Run product-data-check's script on small made-up product feeds and compare each exit code with the expected one.

  product_data_check_cases.py <path to packs/cpg> <parent folder>

A NEW folder <parent>/cpg-product-data-check/ is made (the run refuses if it exists) and filled with CSV and JSON
feeds built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text
in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The
script exits 1 when any case is wrong. All products, brands and GTINs are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["gtin", "name", "brand", "category", "net_content", "net_content_uom", "pack_count", "unit_content",
        "unit_content_uom", "allergens", "country_of_origin", "hazard_class"]


def check_digit(body):
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(body)))
    return str((10 - total % 10) % 10)


def gtin(body):
    """A valid GTIN made from a body (all digits but the last)."""
    return body + check_digit(body)


def wrong(body):
    """A GTIN with a wrong check digit."""
    return body + str((int(check_digit(body)) + 1) % 10)


def product(code, **over):
    row = dict(gtin=code, name="Test Sparkling Water", brand="Brookfield Example", category="beverage",
               net_content="500", net_content_uom="ml", pack_count="", unit_content="", unit_content_uom="",
               allergens="", country_of_origin="XX", hazard_class="")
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
    script = (args.pack / "skills" / "product-data-check" / "scripts" / "product_data_check.py").resolve()
    work = args.parent / "cpg-product-data-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "check digit"])

    g13, g12, g8 = gtin("200123400001"), gtin("01234567890"), gtin("1234567")
    g14 = gtin("1061414100041")
    clean = [product(g13), product(g12, name="Test Cola 6 pack", net_content="1980", pack_count="6",
                                      unit_content="330"),
             product(g8, name="Test Crisps", category="snack", net_content="150", net_content_uom="g",
                      allergens="none declared"),
             product(g14, name="Test Bleach", category="household", net_content="1", net_content_uom="l",
                     hazard_class="corrosive")]
    f = write_csv(work / "clean.csv", clean)
    case("clean feed passes", script, [f], 0, has=["RESULT pass", "4 of 4 GTINs valid", "1 pack sizes add up"])

    f = write_csv(work / "check-digit.csv", [product(g13), product(wrong("950110153000"))])
    case("wrong check digit fails", script, [f], 1, has=["check digit is", "expected 3"])

    f = write_csv(work / "short.csv", [product("1234567890")])
    case("10-digit GTIN fails with zero hint", script, [f], 1, has=["has 10 digits", "leading zeros"])

    f = write_csv(work / "letters.csv", [product("20012340000A")])
    case("non-digit GTIN fails", script, [f], 1, has=["other than digits"])

    f = write_csv(work / "sci.csv", [product("2.00123E+12")])
    case("scientific notation GTIN fails", script, [f], 1, has=["scientific notation"])

    f = write_csv(work / "empty-gtin.csv", [product(g13), product("")])
    case("missing GTIN fails", script, [f], 1, has=["no GTIN"])

    f = write_csv(work / "dup.csv", [product(g13), product(g12), product("0" + g12, name="Other")])
    case("duplicate across GTIN-12 and GTIN-13 fails", script, [f], 1, has=["is on 2 rows", "00" + g12])

    f = write_csv(work / "dup-same.csv", [product(g13), product(g13)])
    case("plain duplicate fails", script, [f], 1, has=["is on 2 rows"])

    f = write_csv(work / "uom.csv", [product(g13, net_content_uom="litres")])
    case("unknown unit fails", script, [f], 1, has=["'litres' is not in the units list"])

    f = write_csv(work / "uom-case.csv", [product(g13, net_content_uom="ML")])
    case("unit code case does not matter", script, [f], 0)

    f = write_csv(work / "pack.csv", [product(g13, net_content="2000", pack_count="6", unit_content="330")])
    case("pack size off fails", script, [f], 1, has=["6 x 330", "1980", "says 2000"])
    case("tolerance accepts the difference", script, [f, "--tolerance", "25"], 0)

    f = write_csv(work / "pack-convert.csv", [product(g13, net_content="1.5", net_content_uom="kg", pack_count="10",
                                                      unit_content="150", unit_content_uom="g")])
    case("pack size converts g to kg", script, [f], 0, has=["1 pack sizes add up"])

    f = write_csv(work / "pack-dim.csv", [product(g13, net_content="1", net_content_uom="kg", pack_count="4",
                                                  unit_content="250", unit_content_uom="ml")])
    case("mass vs volume is not verified", script, [f], 2, has=["NOT VERIFIED", "volume but net content is mass"])

    f = write_csv(work / "pack-nan.csv", [product(g13, net_content="lots", pack_count="6", unit_content="330")])
    case("unreadable number is not verified", script, [f], 2, has=["unreadable number"])

    f = write_csv(work / "pack-partial.csv", [product(g13, pack_count="6")])
    case("partial pack data warns but passes", script, [f], 0, has=["WARN", "pack size not checked"])

    f = write_csv(work / "attrs.csv", [product(g8, category="snack", net_content_uom="g", allergens="")])
    case("missing required attribute fails", script, [f], 1, has=["requires allergens"])

    f = write_csv(work / "no-cat.csv", [product(g13, category="")])
    case("no category is not verified", script, [f], 2, has=["no category"])

    f = write_csv(work / "odd-cat.csv", [product(g13, category="pet food")])
    case("category without a rule is not verified", script, [f], 2, has=["has no rule"])

    cats = work / "cats.json"
    cats.write_text(json.dumps({"pet food": ["name", "brand"]}))
    case("own categories file is used", script, [f, "--categories", cats], 0)

    units = work / "units.json"
    units.write_text(json.dumps({"units": {"value": {"cc": {"dimension": "volume", "to_base": "1"}}}}))
    f2 = write_csv(work / "cc.csv", [product(g13, net_content_uom="cc")])
    case("own units file is used", script, [f2, "--units", units], 0)
    case("own units file drops ml", script, [f, "--units", units, "--categories", cats], 1,
         has=["'ml' is not in the units list"])

    badjson = work / "bad.json"
    badjson.write_text("{not json")
    case("unreadable units file is blocked", script, [f, "--units", badjson], 2, has=["blocked: cannot read the units"])

    jf = work / "feed.json"
    jf.write_text(json.dumps([product(g13), product(g12)]))
    case("json feed passes", script, [jf], 0, has=["2 rows"])
    jf2 = work / "feed-dup.json"
    jf2.write_text(json.dumps({"products": [product(g13), product(g13)]}))
    case("json feed duplicate fails", script, [jf2], 1, has=["is on 2 rows", "row 1", "row 2"])

    jf3 = work / "feed-number.json"
    jf3.write_text("42")
    case("json feed that is not a list is blocked", script, [jf3], 2, has=["blocked: no product rows"])

    f = write_csv(work / "empty.csv", [])
    case("empty feed is blocked", script, [f], 2, has=["blocked: no product rows"])
    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])

    head = ["EAN Code"] + HEAD[1:]
    rows = [dict(product(g13), **{"EAN Code": g13})]
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("no GTIN column is blocked", script, [f], 2, has=["columns seen: EAN Code", "--map gtin="])
    case("--map names the column", script, [f, "--map", "gtin=EAN Code"], 0)
    case("bad --map is blocked", script, [f, "--map", "barcode=EAN Code"], 2, has=["not a canonical name"])

    before = (work / "clean.csv").read_bytes()
    case("input untouched after run", script, [work / "clean.csv"], 0)
    if (work / "clean.csv").read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
