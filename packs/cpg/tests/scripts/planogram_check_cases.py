#!/usr/bin/env python3
"""Run planogram-check's script on small made-up shelf plans and compare each exit code with the expected one.

  planogram_check_cases.py <path to packs/cpg> <parent folder>

A NEW folder <parent>/cpg-planogram-check/ is made (the run refuses if it exists) and filled with fixture, plan,
listing and product-size CSVs built here. Each case prints one line: ok or BAD, the label and the exit code. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The last line printed is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All SKUs and sizes are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


def write(path, head, rows):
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
    if "--help" not in argv:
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
    script = (args.pack / "skills" / "planogram-check" / "scripts" / "planogram_check.py").resolve()
    work = args.parent / "cpg-planogram-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    FH = ["fixture", "shelf", "width", "clearance"]
    PH = ["fixture", "shelf", "sku", "facings", "width", "height"]
    LH = ["sku", "min_facings"]
    shelves = write(work / "shelves.csv", FH, [["A", "1", "100", "30"], ["A", "2", "100", "40"]])
    good_plan = [["A", "1", "P-1", "3", "20", "25"], ["A", "1", "P-2", "2", "20", "28"],
                 ["A", "2", "P-3", "4", "15", "35"], ["A", "2", "P-4", "2", "20", "20"]]
    plan = write(work / "plan.csv", PH, good_plan)
    listing = write(work / "listing.csv", LH, [["P-1", "2"], ["P-2", "2"], ["P-3", "2"], ["P-4", ""]])

    def run(label, fx, pl, li, want, extra=(), **kw):
        argv = ["--fixture", fx, "--placements", pl] + (["--listing", li] if li else []) + list(extra)
        case(label, script, argv, want, **kw)

    case("help", script, ["--help"], 0, has=["Exit codes"])
    run("clean plan passes", shelves, plan, listing, 0, has=["RESULT pass", "shelf 1: 100 of 100 cm", "shelf 2: 100 of 100 cm"])

    p = write(work / "wide.csv", PH, good_plan + [["A", "1", "P-5", "1", "5", "20"]])
    l5 = write(work / "listing5.csv", LH, [["P-1", "2"], ["P-2", "2"], ["P-3", "2"], ["P-4", ""], ["P-5", ""]])
    run("shelf over width fails", shelves, p, l5, 1, has=["shelf 1: facings take 105 cm", "over by 5 cm"],
        lacks=["shelf 2: facings take"])
    run("tolerance accepts the overhang", shelves, p, l5, 0, extra=["--tolerance", "5"])
    run("gap between facings pushes over", shelves, plan, listing, 1, extra=["--gap", "0.5"],
        has=["shelf 1: facings take 102 cm", "incl. 2 cm of gaps"])

    p = write(work / "tall.csv", PH, good_plan[:3] + [["A", "2", "P-4", "2", "20", "41"]])
    run("product too tall fails", shelves, p, listing, 1, has=["SKU P-4: height 41 cm exceeds", "by 1 cm"])
    PHS = PH + ["stack"]
    p = write(work / "stack3.csv", PHS, [r + ["1"] for r in good_plan[:3]] + [["A", "2", "P-4", "2", "20", "15", "3"]])
    run("stacked height over clearance fails", shelves, p, listing, 1, has=["height 45 cm", "15 x 3 high"])
    run("stacked height within clearance passes", shelves,
        write(work / "stack2.csv", PHS, [r + ["1"] for r in good_plan[:3]] + [["A", "2", "P-4", "2", "20", "20", "2"]]),
        listing, 0)

    l = write(work / "listing-extra.csv", LH, [["P-1", "2"], ["P-2", "2"], ["P-3", "2"], ["P-4", ""], ["P-9", "1"]])
    run("listed SKU not placed fails", shelves, plan, l, 1, has=["SKU P-9: on the listing but not placed"])
    l = write(work / "listing-short.csv", LH, [["P-1", "2"], ["P-2", "2"], ["P-3", "2"]])
    run("unlisted SKU placed fails", shelves, plan, l, 1, has=["SKU P-4: placed but not on the listing"])
    l = write(work / "listing-min.csv", LH, [["P-1", "4"], ["P-2", "2"], ["P-3", "2"], ["P-4", ""]])
    run("below minimum facings fails", shelves, plan, l, 1, has=["SKU P-1: 3 facing(s) placed, the minimum is 4"])
    run("default minimum from flag", shelves, plan, listing, 1, extra=["--min-facings", "3"],
        has=["SKU P-4: 2 facing(s) placed, the minimum is 3"], lacks=["SKU P-1:"])

    s3 = write(work / "shelves3.csv", FH, [["A", "1", "100", "30"], ["A", "2", "100", "40"], ["A", "3", "100", "30"]])
    p = write(work / "split.csv", PH, good_plan + [["A", "3", "P-1", "1", "20", "25"]])
    l = write(work / "listing-split.csv", LH, [["P-1", "4"], ["P-2", "2"], ["P-3", "2"], ["P-4", ""]])
    run("facings summed across shelves", s3, p, l, 0, has=["shelf 3: 20 of 100 cm"])

    p = write(work / "zero.csv", PH, good_plan + [["A", "2", "P-7", "0", "10", "10"]])
    run("zero facings is not a placement", shelves, p, listing, 0, lacks=["P-7"])

    p = write(work / "noshelf.csv", PH, good_plan + [["A", "3", "P-4", "1", "10", "10"]])
    run("unknown shelf fails", shelves, p, listing, 1, has=["shelf 3 of fixture A is not in the fixture file"])
    s = write(work / "dup-shelves.csv", FH, [["A", "1", "100", "30"], ["A", "2", "100", "40"], ["A", "1", "90", "30"]])
    run("shelf listed twice fails", s, plan, listing, 1, has=["listed twice"])
    p = write(work / "half.csv", PH, good_plan[:3] + [["A", "2", "P-4", "1.5", "20", "20"]])
    run("fractional facings fails", shelves, p, listing, 1, has=["not a whole number"])

    p = write(work / "nosize.csv", PH, good_plan[:3] + [["A", "2", "P-4", "2", "", ""]])
    run("missing size is not verified", shelves, p, listing, 2, has=["no unit width", "no unit height"])
    sizes = write(work / "sizes.csv", ["sku", "width", "height"], [["P-4", "20", "20"]])
    run("sizes from products file pass", shelves, p, listing, 0, extra=["--products", sizes])
    p = write(work / "badnum.csv", PH, good_plan[:3] + [["A", "2", "P-4", "two", "20", "20"]])
    run("unreadable facings not verified", shelves, p, listing, 2, has=["unreadable facings", "SKU P-4: a facing count is unreadable"],
        lacks=["SKU P-4: on the listing but not placed"])
    run("no listing is not verified", shelves, plan, None, 2, has=["no --listing given"])
    run("no listing still finds a width fail", shelves, write(work / "wide2.csv", PH, good_plan + [["A", "1", "P-5", "1", "5", "20"]]),
        None, 1, has=["over by 5 cm"])

    noid = write(work / "plan-nofixture.csv", PH[1:], [r[1:] for r in good_plan])
    run("plan without fixture column matches the one fixture", shelves, noid, listing, 0,
        has=["matched to fixture A"], lacks=["not in the fixture file"])
    two = write(work / "shelves-two-bays.csv", FH, [["A", "1", "100", "30"], ["B", "1", "100", "30"]])
    run("plan without fixture column, two bays blocked", two, noid, listing, 2, has=["names 2 fixtures"])

    run("missing fixture file blocked", work / "nope.csv", plan, listing, 2, has=["does not exist"])
    case("no placements argument blocked", script, ["--fixture", shelves], 2, has=["give both"])
    odd = write(work / "odd-head.csv", ["Bay", "Lvl", "Item", "Faces", "Facing W", "Unit H"],
                [["A", "1", "P-1", "3", "20", "25"]])
    run("unmapped columns blocked", shelves, odd, listing, 2, has=["columns seen", "--map shelf="])
    run("mapped columns run", shelves, odd, listing, 1,
        extra=["--map", "shelf=Lvl", "--map", "width=Facing W", "--map", "height=Unit H"],
        has=["SKU P-2: on the listing but not placed"])
    empty = write(work / "empty.csv", PH, [])
    run("empty plan blocked", shelves, empty, listing, 2, has=["has no rows"])
    run("bad --map blocked", shelves, plan, listing, 2, extra=["--map", "colour=X"], has=["not a canonical name"])

    before = plan.read_bytes()
    run("input left unchanged", shelves, plan, listing, 0)
    if plan.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD plan.csv changed")

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
