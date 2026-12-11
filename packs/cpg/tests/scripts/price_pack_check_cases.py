#!/usr/bin/env python3
"""Run price-pack-check's script on small made-up price lists and compare each exit code with the expected one.

  price_pack_check_cases.py <path to packs/cpg> <parent folder>

A NEW folder <parent>/cpg-price-pack-check/ is made (the run refuses if it exists) and filled with CSV price lists
built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in the
output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The last line
is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All names and prices are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["sku", "family", "channel", "size", "unit", "price", "currency"]


def write_csv(path, rows, head=HEAD):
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


GOOD = [
    ["OC-250", "Oat Crunch", "grocery", "250", "g", "2.50", "USD"],
    ["OC-500", "Oat Crunch", "grocery", "500", "g", "4.50", "USD"],
    ["OC-1000", "Oat Crunch", "grocery", "1", "kg", "8.10", "USD"],
    ["OC-250", "Oat Crunch", "online", "250", "g", "2.60", "USD"],
    ["SW-500", "Sparkle Water", "grocery", "500", "ml", "0.80", "USD"],
    ["SW-1500", "Sparkle Water", "grocery", "1.5", "l", "1.80", "USD"],
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "price-pack-check" / "scripts" / "price_pack_check.py").resolve()
    work = args.parent / "cpg-price-pack-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "inversion"])

    f = write_csv(work / "good.csv", GOOD)
    case("clean ladder passes", script, [f], 0, has=["RESULT pass", "no inversions", "per 100 g", "3 size steps"],
         lacks=["FAIL"])

    rows = [r[:] for r in GOOD]
    rows[2][5] = "9.80"
    f = write_csv(work / "inversion.csv", rows)
    case("bigger pack dearer per unit fails", script, [f], 1, has=["inversion, OC-1000", "0.9800", "OC-500 at 0.9000"],
         lacks=["Sparkle Water in grocery"])

    rows = [r[:] for r in GOOD]
    rows[1][5] = "4.95"  # 0.99 vs 1.00 per 100 g: 1% saving
    rows[2][5] = "9.00"
    f = write_csv(work / "narrow.csv", rows)
    case("gap below the floor fails", script, [f], 1, has=["gap too small, OC-500 saves 1.00%", "floor is 3%"])
    case("--min-gap 0 accepts the 1% step", script, [f, "--min-gap", "0"], 0)

    rows = [r[:] for r in GOOD]
    rows[5][5] = "1.20"  # 0.08 vs 0.16 per 100 ml: 50%
    f = write_csv(work / "wide.csv", rows)
    case("gap above the ceiling fails", script, [f], 1, has=["gap too wide, SW-1500 saves 50.00%", "ceiling is 35%"])
    case("--max-gap 60 accepts it", script, [f, "--max-gap", "60"], 0)
    case("min gap above max gap is blocked", script, [f, "--min-gap", "40", "--max-gap", "30"], 2,
         has=["blocked: --min-gap 40"])

    rows = [r[:] for r in GOOD] + [["OC-500", "Oat Crunch", "grocery", "500", "g", "4.70", "USD"]]
    f = write_csv(work / "two-prices.csv", rows)
    case("same SKU two prices in one channel fails", script, [f], 1,
         has=["OC-500 in grocery: priced two ways (4.50 and 4.70", "left out of the ladder"])
    rows = [r[:] for r in GOOD] + [["OC-500", "Oat Crunch", "grocery", "500", "g", "4.50", "USD"]]
    f = write_csv(work / "dup-same-price.csv", rows)
    case("duplicate row at the same price passes", script, [f], 0, lacks=["priced two ways"])

    rows = [r[:] for r in GOOD] + [["OC-250", "Oat Crunch", "convenience", "250", "g", "3.25", "USD"]]
    f = write_csv(work / "spread.csv", rows)
    case("channel spread over the limit fails", script, [f], 1, has=["OC-250: channel spread 30.00%", "limit is 20%"])
    case("--max-spread 40 accepts it", script, [f, "--max-spread", "40"], 0, has=["1 SKUs sold in more than one"])

    rows = [r[:] for r in GOOD] + [["OC-750", "Oat Crunch", "grocery", "750", "oz", "6.00", "USD"]]
    f = write_csv(work / "unit.csv", rows)
    case("unknown unit is not verified", script, [f], 2, has=["unit 'oz' is not in references/units.json"])

    rows = [r[:] for r in GOOD] + [["OC-DRINK", "Oat Crunch", "grocery", "330", "ml", "1.50", "USD"]]
    f = write_csv(work / "mixed.csv", rows)
    case("mass and volume in one family not verified", script, [f], 2, has=["sizes mix g and ml"])

    rows = [r[:] for r in GOOD]
    rows[0][5] = "two fifty"
    f = write_csv(work / "bad-price.csv", rows)
    case("unreadable price is not verified", script, [f], 2, has=["unreadable price 'two fifty'"])

    rows = [r[:] for r in GOOD]
    rows[1][6] = "EUR"
    f = write_csv(work / "currency.csv", rows)
    case("two currencies in one ladder not verified", script, [f], 2, has=["prices in EUR and USD"])

    rows = [r[:] for r in GOOD]
    rows[2][5] = "9.80"
    rows[0][5] = "abc"
    f = write_csv(work / "fail-and-nv.csv", rows)
    case("fail outranks not verified", script, [f], 1, has=["NOT VERIFIED", "FAIL"])

    head = ["sku", "family", "channel", "size", "price"]
    rows = [["MP-1", "Fizz", "grocery", "330 ml", "0.60"], ["MP-6", "Fizz", "grocery", "6 x 330 ml", "3.00"],
            ["MP-12", "Fizz", "grocery", "12x330ml", "5.40"]]
    f = write_csv(work / "multipack.csv", rows, head)
    case("multipack sizes in the size text pass", script, [f], 0, has=["MP-6", "MP-12", "2 size steps"])

    head = ["sku", "family", "channel", "size", "unit", "count", "price"]
    rows = [["CB-1", "Choc Bar", "grocery", "45", "g", "1", "1.00"],
            ["CB-4", "Choc Bar", "grocery", "45", "g", "4", "4.20"]]
    f = write_csv(work / "count.csv", rows, head)
    case("count column multiplies size, inversion found", script, [f], 1, has=["inversion, CB-4"])

    head = ["sku", "family", "size", "unit", "price"]
    rows = [["A-1", "Solo", "100", "g", "1.00"]]
    f = write_csv(work / "single.csv", rows, head)
    case("nothing to compare is a pass with reason", script, [f], 0, has=["nothing to compare"])

    rows = [r[:] for r in GOOD]
    rows.insert(1, ["OC-500B", "Oat Crunch", "grocery", "500", "g", "4.40", "USD"])
    f = write_csv(work / "same-size.csv", rows)
    case("same size at two prices warns", script, [f], 0, has=["WARN", "same size at different prices"])

    head = ["Item", "Range", "Where", "Pack", "RSP"]
    rows = [["OC-250", "Oat Crunch", "grocery", "250 g", "2.50"], ["OC-500", "Oat Crunch", "grocery", "500 g", "4.50"]]
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("unmapped size is blocked", script, [f], 2, has=["columns seen: Item", '--map size="<header>"'])
    case("--map names the column", script, [f, "--map", "size=Pack", "--map", "channel=Where"], 0,
         has=["Oat Crunch / grocery"])
    case("bad --map name is blocked", script, [f, "--map", "weight=Pack"], 2, has=["not a canonical name"])

    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])
    f = write_csv(work / "empty.csv", [])
    case("no rows is blocked", script, [f], 2, has=["blocked: no price rows"])

    out = work / "unit-prices.csv"
    case("--out writes a new file", script, [work / "good.csv", "--out", out], 0, has=["wrote:"])
    case("--out refuses to overwrite", script, [work / "good.csv", "--out", out], 2, has=["exists"])
    before = (work / "good.csv").read_bytes()
    case("input left unchanged", script, [work / "good.csv"], 0)
    if (work / "good.csv").read_bytes() != before:
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD input file was changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
