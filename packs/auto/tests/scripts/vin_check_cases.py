#!/usr/bin/env python3
"""Run vin-check's script on small made-up VIN files and compare each exit code with the expected one.

  vin_check_cases.py <path to packs/auto> <parent folder>

A NEW folder <parent>/auto-vin-check/ is made (the run refuses if it exists) and filled with CSV and text files
built here. VINs are made up; their check digits are computed here with the same weights, so a correct VIN is
built rather than copied. Each case prints one line: ok or BAD, the label and the exit code. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. Last line: "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
VALUES = dict(zip("ABCDEFGHJKLMNPRSTUVWXYZ", [1, 2, 3, 4, 5, 6, 7, 8, 1, 2, 3, 4, 5, 7, 9, 2, 3, 4, 5, 6, 7, 8, 9]))
WEIGHTS = [8, 7, 6, 5, 4, 3, 2, 10, 0, 9, 8, 7, 6, 5, 4, 3, 2]


def digit(vin):
    total = sum((int(c) if c.isdigit() else VALUES[c]) * w for c, w in zip(vin, WEIGHTS))
    r = total % 11
    return "X" if r == 10 else str(r)


def vin(stem):
    """Give 17 characters (position 9 anything); returns the VIN with a correct check digit."""
    assert len(stem) == 17, stem
    s = stem[:8] + "0" + stem[9:]
    return s[:8] + digit(s) + s[9:]


def write_csv(path, rows, head):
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
    script = (args.pack / "skills" / "vin-check" / "scripts" / "vin_check.py").resolve()
    work = args.parent / "auto-vin-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    a = vin("1KTAB12C0LN100231")   # 2020
    b = vin("2KTCD34E0MP200452")   # 2021
    c = vin("3KTFG56H0NR300673")   # 2022
    d = vin("4KTJK78L0PS400894")   # 2023
    e = vin("5KTMN90P0RT500115")   # 2024
    k = vin("4KTCD34E0KA200452")   # K = 1989 or 2019
    eu = vin("WKTJK78L0NC400894")  # maker region outside North America
    eu_bad = eu[:8] + "Z" + eu[9:]
    wrong = lambda v: v[:8] + ("1" if v[8] != "1" else "2") + v[9:]
    head = ["stock_no", "vin", "model_year"]

    case("help", script, ["--help"], 0, has=["Exit codes", "49 CFR Part 565"])
    case("known example VIN passes", script, ["--vin", "1M8GDM9AXKP042788"], 0, has=["RESULT pass"])

    f = write_csv(work / "clean.csv", [["S1", a, 2020], ["S2", b, 2021], ["S3", c, 2022], ["S4", d, 2023]], head)
    case("clean stock passes", script, [f], 0, has=["RESULT pass", "4 of 4", "duplicates: none"], lacks=["FAIL"])

    f = write_csv(work / "short.csv", [["S1", a[:16], ""]], head)
    case("16 characters fails", script, [f], 1, has=["16 characters, a VIN has 17"])
    f = write_csv(work / "long.csv", [["S1", a + "7", ""]], head)
    case("18 characters fails", script, [f], 1, has=["18 characters"])

    f = write_csv(work / "letter-o.csv", [["S1", a[:12] + "O" + a[13:], ""]], head)
    case("letter O fails with its position", script, [f], 1, has=["letter O at position 13", "often a 0"])
    f = write_csv(work / "letter-i.csv", [["S1", "I" + a[1:], ""]], head)
    case("letter I fails", script, [f], 1, has=["letter I at position 1"])
    f = write_csv(work / "letter-q.csv", [["S1", a[:15] + "Q" + a[16:], ""]], head)
    case("letter Q fails", script, [f], 1, has=["letter Q at position 16"], lacks=["check digit (position 9)"])
    f = write_csv(work / "dash.csv", [["S1", a[:5] + "-" + a[6:], ""]], head)
    case("dash fails", script, [f], 1, has=["'-' at position 6"])

    f = write_csv(work / "check.csv", [["S1", wrong(a), ""]], head)
    case("wrong check digit fails (North America)", script, [f], 1, has=["check digit (position 9)", f"computed one is {a[8]}"])
    f = write_csv(work / "eu.csv", [["S1", eu_bad, ""]], head)
    case("non-NA mismatch only warns", script, [f], 0, has=["WARN", "--market na"], lacks=["FAIL"])
    case("--market na enforces it", script, [f, "--market", "na"], 1, has=["FAIL", "check digit"])
    f2 = write_csv(work / "na-other.csv", [["S1", wrong(a), ""]], head)
    case("--market other only warns", script, [f2, "--market", "other"], 0, has=["WARN"], lacks=["FAIL"])

    u = vin("2KTMN90P0UD500115")
    f = write_csv(work / "year-u.csv", [["S1", u, ""]], head)
    case("year code U fails", script, [f], 1, has=["model year character U at position 10"])
    z = vin("2KTMN90P00D500115")
    f = write_csv(work / "year-0.csv", [["S1", z, ""]], head)
    case("year code 0 fails", script, [f], 1, has=["model year character 0"])
    f = write_csv(work / "year-mismatch.csv", [["S1", k, 2021]], head)
    case("year column mismatch fails", script, [f], 1, has=["says 2021 (code M)", "position 10 is K", "2019"])
    f = write_csv(work / "year-match.csv", [["S1", k, 2019]], head)
    case("year column matching the code passes", script, [f], 0)
    f = write_csv(work / "year-1989.csv", [["S1", k, 1989]], head)
    case("year 30 years earlier has the same code", script, [f], 0)

    f = write_csv(work / "dup.csv", [["S1", a, ""], ["S2", b, ""], ["S3", a, ""]], head)
    case("duplicate fails with rows", script, [f], 1, has=["duplicate " + a, "row 2, row 4"])
    case("--allow-duplicates warns", script, [f, "--allow-duplicates"], 0, has=["WARN duplicate"], lacks=["FAIL"])
    f = write_csv(work / "lower.csv", [["S1", a.lower(), ""], ["S2", a, ""]], head)
    case("lower case warns and still finds the duplicate", script, [f], 1, has=["not all capitals", "duplicate"])

    f = write_csv(work / "empty-cell.csv", [["S1", a, ""], ["S2", "", ""]], head)
    case("empty VIN cell fails", script, [f], 1, has=["row 3: empty VIN"])

    f = write_csv(work / "masked.csv", [["S1", a, ""], ["S2", b[:11] + "******", ""]], head)
    case("masked VIN is not verified", script, [f], 2, has=["NOT VERIFIED", "masked"])
    f = write_csv(work / "old.csv", [["S1", "4F02E123456", 1974]], head)
    case("pre-1981 vehicle is not verified", script, [f], 2, has=["before 1981"], lacks=["11 characters"])
    f = write_csv(work / "year-text.csv", [["S1", a, "twenty"]], head)
    case("unreadable model year is not verified", script, [f], 2, has=["cannot be read"])
    f = write_csv(work / "mixed.csv", [["S1", a[:16], ""], ["S2", b[:11] + "******", ""]], head)
    case("fail wins over not verified", script, [f], 1, has=["1 not verified"])

    t = work / "vins.txt"
    t.write_text(f"# fleet list\n{a}\n\n{b}\n{c}\n")
    case("text file passes", script, [t], 0, has=["3 VINs"])
    t2 = work / "vins-bad.txt"
    t2.write_text(f"{a}\n{wrong(b)}\n")
    case("text file names the line", script, [t2], 1, has=["line 2"])

    f = write_csv(work / "odd.csv", [["S1", a, "2020"]], ["Ref", "Chassis Code", "Built"])
    case("unknown VIN column is blocked", script, [f], 2, has=["columns seen: Ref", "--column"])
    case("--column names it", script, [f, "--column", "Chassis Code"], 0)
    case("--year-column names it", script, [f, "--column", "Chassis Code", "--year-column", "Built"], 0,
         has=["model year = 'Built'"])
    case("bad --year-column is blocked", script, [f, "--column", "Chassis Code", "--year-column", "Nope"], 2,
         has=["is not a column"])

    f = write_csv(work / "header-only.csv", [], head)
    case("no rows is blocked", script, [f], 2, has=["blocked: no VINs"])
    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])
    case("no input is blocked", script, [], 2, has=["blocked: no input"])
    case("file and --vin together is blocked", script, [work / "clean.csv", "--vin", a], 2, has=["not both"])

    src = work / "dup.csv"
    before = src.read_bytes()
    out = work / "findings.csv"
    case("--out writes a new findings file", script, [src, "--out", out], 1, has=["findings written"])
    case("--out refuses to overwrite", script, [src, "--out", out], 2, has=["never overwrites"])
    for label, good in (("input left unchanged", src.read_bytes() == before),
                        ("findings file holds the duplicate", out.exists() and "duplicate" in out.read_text())):
        RESULTS["run"] += 1
        if good:
            print(f"ok  {label}")
        else:
            RESULTS["wrong"] += 1
            print(f"BAD {label}")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
