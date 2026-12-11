#!/usr/bin/env python3
"""Run bom-check's script on small made-up BOMs and item masters and compare each exit code with the expected one.

  bom_check_cases.py <path to packs/mfg> <parent folder>

A NEW folder <parent>/mfg-bom-check/ is made (the run refuses if it exists) and filled with CSV files built here.
Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in the output,
or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The script exits 1 when
any case is wrong. All part numbers are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

ITEMS = [("FG-1", "EA"), ("SA-1", "EA"), ("SA-2", "EA"), ("SCR-1", "EA"), ("TUBE-1", "M"), ("GLUE-1", "ML"),
         ("BOX-1", "EA")]
GOOD = [("FG-1", "SA-1", "2", "EA"), ("FG-1", "SCR-1", "3", "EA"), ("FG-1", "BOX-1", "1", "EA"),
        ("SA-1", "SA-2", "2", "EA"), ("SA-1", "TUBE-1", "0.75", "M"), ("SA-2", "SCR-1", "4", "EA"),
        ("SA-2", "GLUE-1", "2.5", "ML")]
# per FG-1: SA-1 2, SA-2 4, SCR-1 3 + 4*4 = 19, TUBE-1 1.5, GLUE-1 10, BOX-1 1


def write_csv(path, head, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return path


def bom(work, name, rows, head=("parent", "component", "qty", "uom")):
    return write_csv(work / f"{name}.csv", head, rows)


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
    script = (args.pack / "skills" / "bom-check" / "scripts" / "bom_check.py").resolve()
    work = args.parent / "mfg-bom-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    items = write_csv(work / "items.csv", ["item", "description", "uom"], [(i, "made-up part", u) for i, u in ITEMS])
    it = ["--items", items]

    case("help", script, ["--help"], 0, has=["Exit codes"])

    f = bom(work, "good", GOOD)
    case("clean BOM passes", script, [f] + it, 0,
         has=["RESULT pass", "no loops", "FG-1  SCR-1  19 EA", "FG-1  GLUE-1  10 ML", "FG-1  TUBE-1  1.5 M"])
    case("build quantity multiplies", script, [f, "--build", "200"] + it, 0,
         has=["FG-1  SCR-1  3800 EA", "FG-1  SA-2  800 EA"])
    case("--top flattens a sub-assembly", script, [f, "--top", "SA-1"] + it, 0,
         has=["SA-1  SCR-1  8 EA"], lacks=["FG-1  SCR-1"])

    f = bom(work, "loop", GOOD + [("SA-2", "SA-1", "1", "EA")])
    case("two-item loop fails", script, [f] + it, 1,
         has=["loop: SA-1 -> SA-2 -> SA-1", "FG-1: not flattened"], lacks=["RESULT pass", "ok   no loops"])
    f = bom(work, "self", GOOD + [("SA-2", "SA-2", "1", "EA")])
    case("self reference is a loop", script, [f] + it, 1, has=["loop: SA-2 -> SA-2"])
    f = bom(work, "deep-loop", [("FG-1", "SA-1", "1", "EA"), ("SA-1", "SA-2", "1", "EA"),
                                ("SA-2", "BOX-1", "1", "EA"), ("BOX-1", "SA-1", "1", "EA")])
    case("three-item loop fails", script, [f] + it, 1, has=["loop: BOX-1 -> SA-1 -> SA-2 -> BOX-1"])

    f = bom(work, "missing", GOOD + [("SA-2", "WASHER-9", "4", "EA")])
    case("component missing from item master fails", script, [f] + it, 1,
         has=["WASHER-9: not in the item master (used in SA-2)"])
    f = bom(work, "missing-parent", GOOD + [("FG-9", "SA-1", "1", "EA")])
    case("parent missing from item master fails", script, [f] + it, 1, has=["FG-9: not in the item master"])

    f = bom(work, "zero", [r if r[1] != "BOX-1" else (r[0], r[1], "0", r[3]) for r in GOOD])
    case("zero quantity fails", script, [f] + it, 1, has=["FG-1 -> BOX-1: quantity 0 is not above zero",
                                                         "FG-1: not flattened"])
    f = bom(work, "negative", [r if r[1] != "GLUE-1" else (r[0], r[1], "-2.5", r[3]) for r in GOOD])
    case("negative quantity fails", script, [f] + it, 1, has=["quantity -2.5 is not above zero"])
    f = bom(work, "unreadable", [r if r[1] != "GLUE-1" else (r[0], r[1], "two", r[3]) for r in GOOD])
    case("unreadable quantity is not verified", script, [f] + it, 2,
         has=["quantity 'two' is not a number", "RESULT not verified"])

    f = bom(work, "unit", [r if r[1] != "TUBE-1" else (r[0], r[1], "2.5", "FT") for r in GOOD])
    case("unit mismatch fails, no conversion", script, [f] + it, 1,
         has=["unit FT on the BOM line, item master says M"])
    f = bom(work, "alias", [r if r[1] != "SCR-1" else (r[0], r[1], r[2], "pcs") for r in GOOD])
    case("PCS matches EA through the alias file", script, [f] + it, 0, has=["RESULT pass"])
    strict = work / "strict-aliases.json"
    strict.write_text(json.dumps({"aliases": {"EA": {"value": ["EA"]}}}))
    case("own alias file without PCS makes it a mismatch", script, [f, "--uom-aliases", strict] + it, 1,
         has=["unit pcs on the BOM line, item master says EA"])
    f = bom(work, "no-line-unit", [r if r[1] != "BOX-1" else (r[0], r[1], r[2], "") for r in GOOD])
    case("blank unit on a line is not verified", script, [f] + it, 2, has=["no unit on the BOM line"])
    items2 = write_csv(work / "items-no-unit.csv", ["item", "uom"], [(i, "" if i == "GLUE-1" else u) for i, u in ITEMS])
    f = bom(work, "good2", GOOD)
    case("item with no unit in master is not verified", script, [f, "--items", items2], 2,
         has=["GLUE-1 has no unit in the item master"])
    f = bom(work, "no-uom-col", [r[:3] for r in GOOD], head=("parent", "component", "qty"))
    case("BOM with no unit column still passes", script, [f] + it, 0, has=["BOM has no unit column"])

    f = bom(work, "dup", GOOD + [("FG-1", "SCR-1", "1", "EA")])
    case("duplicate line warns and adds up", script, [f] + it, 0,
         has=["FG-1 -> SCR-1 is on 2 lines", "FG-1  SCR-1  20 EA"])

    out = work / "flat.csv"
    f = bom(work, "good3", GOOD)
    case("--out writes a new file", script, [f, "--out", out] + it, 0, has=["written to"])
    case("--out refuses an existing file", script, [f, "--out", out] + it, 2, has=["blocked:", "exists"])
    if not out.exists() or "SCR-1" not in out.read_text():
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD --out file content missing SCR-1")
    else:
        RESULTS["run"] += 1
        print("ok  --out file holds the totals")

    before = (work / "good.csv").read_text()
    case("input untouched after runs", script, [work / "good.csv"] + it, 0)
    if (work / "good.csv").read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    case("missing BOM is blocked", script, [work / "nope.csv"] + it, 2, has=["does not exist"])
    case("missing item master is blocked", script, [work / "good.csv", "--items", work / "nope.csv"], 2,
         has=["does not exist"])
    f = bom(work, "empty", [])
    case("empty BOM is blocked", script, [f] + it, 2, has=["blocked: no BOM lines"])
    f = bom(work, "odd", GOOD, head=("Assembly", "Part No", "Qty Per", "UOM"))
    case("unknown headers are blocked with a hint", script, [f] + it, 2,
         has=["columns seen: Assembly", '--map component="<header>"'])
    case("--map names the columns", script,
         [f, "--map", "parent=Assembly", "--map", "component=Part No", "--map", "qty=Qty Per"] + it, 0)
    case("bad --map is blocked", script, [f, "--map", "assembly=Assembly"] + it, 2, has=["not a canonical name"])
    case("bad --build is blocked", script, [work / "good.csv", "--build", "0"] + it, 2, has=["--build"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
