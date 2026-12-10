#!/usr/bin/env python3
"""Run the cap-table-check script on small made-up cap tables and compare each exit code with the expected one.

  cap_table_cases.py <path to packs/money> <parent folder>

A NEW folder <parent>/money-cap-table/ is made (the run refuses if it exists) and filled with CSV and JSON
fixtures built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The script exits 1 when any case is wrong. Nothing outside <parent> is written. No network.
All holders and figures are made up.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
AS_OF = ["--as-of", "2026-12-31"]


def case(label, script, argv, want, has=(), lacks=()):
    RESULTS["run"] += 1
    proc = subprocess.run([sys.executable, str(script), *argv], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    last = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    problems = []
    if proc.returncode != want:
        problems.append(f"exit {proc.returncode}, expected {want}")
    if want == 0 and not last.startswith("RESULT pass"):
        problems.append(f"last line '{last}'")
    if want == 1 and not last.startswith("RESULT fail"):
        problems.append(f"last line '{last}'")
    if want == 2 and not (last.startswith("RESULT not verified") or last.startswith("blocked:")):
        problems.append(f"last line '{last}'")
    for text in has:
        if text not in out:
            problems.append(f"missing '{text}'")
    for text in lacks:
        if text in out:
            problems.append(f"should not contain '{text}'")
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: " + "; ".join(problems))
        print("    " + "\n    ".join(out.splitlines()[-14:]))
    else:
        print(f"ok  {label}: exit {proc.returncode}")


HEAD = "holder,class,shares,exercised,vesting_start,cliff_months,vesting_months,vested"
CLEAN_ROWS = [
    "Founder A,common,4000000,,2024-01-01,12,48,2916666",
    "Founder B,common,3000000,,2024-01-01,12,48,2187500",
    "Angel One,Seed Preferred,1000000,,,,,",
    "Employee 1,option,400000,50000,2025-06-15,12,48,150000",
]
SUMMARY = {
    "authorised": {"common": 10000000, "Seed Preferred": 2000000},
    "issued": {"common": 7000000, "Seed Preferred": 1000000},
    "option_pool": 1000000,
    "fully_diluted": 9000000,
    "ownership": {"Founder A": 44.44, "Founder B": 33.33, "Angel One": 11.11, "Employee 1": 4.44,
                  "Unallocated pool": 6.67},
}


def write(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def summary(root, name, **changes):
    data = json.loads(json.dumps(SUMMARY))
    for k, v in changes.items():
        if v is None:
            data.pop(k, None)
        else:
            data[k] = v
    p = root / name
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return str(p)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", type=pathlib.Path)
    parser.add_argument("parent", type=pathlib.Path)
    args = parser.parse_args()
    script = args.pack / "skills" / "cap-table-check" / "scripts" / "cap_table.py"
    root = args.parent / "money-cap-table"
    if root.exists():
        print(f"{root} exists; give a new parent folder or move it aside")
        return 2
    root.mkdir(parents=True)

    clean = write(root / "clean.csv", [HEAD, *CLEAN_ROWS])
    s_ok = summary(root, "summary.json")

    case("clean table with summary passes", script, [clean, "--summary", s_ok, *AS_OF], 0,
         has=["Fully diluted shares: 9,000,000", "Founder A: 4,000,000 = 44.4444%", "Unallocated pool: 600,000",
              "vested 2,916,666 of 4,000,000", "vested 150,000 of 400,000"])
    case("no summary passes and says so", script, [clean, *AS_OF], 0, has=["no option_pool in the summary"])

    bad_vest = write(root / "bad-vest.csv", [HEAD, *CLEAN_ROWS[:1],
                                             "Founder B,common,3000000,,2024-01-01,12,48,2250000", *CLEAN_ROWS[2:]])
    case("stated vested wrong fails", script, [bad_vest, "--summary", s_ok, *AS_OF], 1,
         has=["Founder B (common): table says 2,250,000 vested, computed 2,187,500"])

    before_cliff = write(root / "cliff.csv", [HEAD, "Employee 2,option,480000,,2026-06-01,12,48,0"])
    case("before the cliff nothing vests", script, [before_cliff, *AS_OF], 0, has=["vested 0 of 480,000"])
    before_cliff_wrong = write(root / "cliff-wrong.csv", [HEAD, "Employee 2,option,480000,,2026-06-01,12,48,60000"])
    case("vesting stated before the cliff fails", script, [before_cliff_wrong, *AS_OF], 1,
         has=["table says 60,000 vested, computed 0"])
    no_start = write(root / "no-start.csv", [HEAD, "Employee 3,option,100000,,,12,48,"])
    case("vesting with no start date is not verified", script, [no_start, *AS_OF], 2,
         has=["no start date; vesting not checked"])

    over_ex = write(root / "over-ex.csv", [HEAD, "Employee 4,option,100000,120000,,,,"])
    case("exercised above granted fails", script, [over_ex, *AS_OF], 1, has=["exercised 120,000 is more than granted 100,000"])
    case("options above the pool fail", script,
         [clean, "--summary", summary(root, "small-pool.json", option_pool=300000, fully_diluted=None, ownership=None), *AS_OF],
         1, has=["options granted 400,000 are more than the option pool 300,000"])
    case("issued above authorised fails", script,
         [clean, "--summary", summary(root, "auth.json", authorised={"common": 6000000}), *AS_OF], 1,
         has=["'common': 7,000,000 issued is more than 6,000,000 authorised"])
    case("stated issued mismatch fails", script,
         [clean, "--summary", summary(root, "issued.json", issued={"common": 7100000}), *AS_OF], 1,
         has=["'common': table adds up to 7,000,000, summary states 7,100,000 issued"])
    case("stated fully diluted mismatch fails", script,
         [clean, "--summary", summary(root, "fd.json", fully_diluted=8400000), *AS_OF], 1,
         has=["fully diluted: computed 9,000,000, summary states 8,400,000"])
    case("stated percentage mismatch fails", script,
         [clean, "--summary", summary(root, "pct.json", ownership={"Founder A": 50.0}), *AS_OF], 1,
         has=["Founder A: stated 50.0% but 4,000,000 / 9,000,000 = 44.4444%"])
    case("percentage within tolerance passes", script,
         [clean, "--summary", summary(root, "pct-ok.json", ownership={"Founder A": 44.44, "Founder B": 33.33}), *AS_OF], 0)
    case("holder in summary missing from table fails", script,
         [clean, "--summary", summary(root, "ghost.json", ownership={"Ghost": 1.0}), *AS_OF], 1,
         has=["'Ghost', who is not in the table"])

    safe_no = write(root / "safe-no.csv", [HEAD + ",investment,conversion_price", *[r + ",," for r in CLEAN_ROWS],
                                           "Seed Fund,SAFE,,,,,,,500000,"])
    case("SAFE without conversion terms is not verified", script, [safe_no, *AS_OF], 2,
         has=["Seed Fund (SAFE): no investment and conversion price; not converted"])
    safe_yes = write(root / "safe-yes.csv", [HEAD + ",investment,conversion_price", *[r + ",," for r in CLEAN_ROWS],
                                             "Seed Fund,SAFE,,,,,,,500000,0.50"])
    case("SAFE with conversion terms is counted", script, [safe_yes, *AS_OF], 0,
         has=["500,000 / 0.50 = 1,000,000 shares", "Fully diluted shares: 9,400,000"])

    rounds_ok = write(root / "rounds-ok.csv", ["round,pre_money,investment,price_per_share,new_shares,post_money",
                                               "Series A,18000000,6000000,2.00,3000000,24000000"])
    case("round maths that matches passes", script, [clean, "--summary", s_ok, "--rounds", rounds_ok, *AS_OF], 0,
         has=["new shares = 6,000,000 / price = 3,000,000", "Founder A: 44.4444% -> 33.3333%", "Series A investors: new -> 25.0000%"])
    rounds_bad_price = write(root / "rounds-price.csv", ["round,pre_money,investment,price_per_share,new_shares,post_money",
                                                         "Series A,18000000,6000000,2.10,3000000,24000000"])
    case("wrong round price fails", script, [clean, "--summary", s_ok, "--rounds", rounds_bad_price, *AS_OF], 1,
         has=["Series A: stated price 2.10 but 18,000,000 / 9,000,000 = 2.000000"])
    rounds_bad_new = write(root / "rounds-new.csv", ["round,pre_money,investment,price_per_share,new_shares,post_money",
                                                     "Series A,18000000,6000000,2.00,2857142,25000000"])
    case("wrong new shares and post-money fail", script, [clean, "--summary", s_ok, "--rounds", rounds_bad_new, *AS_OF], 1,
         has=["stated 2,857,142 new shares", "stated post-money 25,000,000 but 18,000,000 + 6,000,000 = 24,000,000"])
    rounds_pool = write(root / "rounds-pool.csv", ["round,pre_money,investment,pool_topup",
                                                   "Series A,19000000,6000000,500000"])
    case("pool top-up in the pre-money share count", script,
         [clean, "--summary", s_ok, "--rounds", rounds_pool, "--pool-in-pre", *AS_OF], 0,
         has=["price = 19,000,000 / 9,500,000 = 2.000000"])
    case("pool top-up after the round", script, [clean, "--summary", s_ok, "--rounds", rounds_pool, *AS_OF], 0,
         has=["price = 19,000,000 / 9,000,000 = 2.111111"])
    rounds_two = write(root / "rounds-two.csv", ["round,pre_money,investment,new_shares",
                                                 "Seed,9000000,1000000,1000000", "Series A,30000000,10000000,3333333"])
    case("two rounds modelled in order", script, [clean, "--summary", s_ok, "--rounds", rounds_two, *AS_OF], 0,
         has=["price = 30,000,000 / 10,000,000 = 3.000000"])

    no_shares = write(root / "no-shares.csv", ["holder,class,units", "Founder A,common,100"])
    case("no shares column is blocked", script, [no_shares], 2, has=["no shares column found", "--map shares=<Header>"])
    case("--map names the shares column", script, [no_shares, "--map", "shares=units"], 0)
    no_holder = write(root / "no-holder.csv", ["who,shares", "x,100"])
    case("no holder column is blocked", script, [no_holder], 2, has=["no holder column found"])
    xlsx = root / "table.xlsx"
    xlsx.write_bytes(b"PK\x03\x04 not really a workbook")
    case("a workbook is blocked", script, [str(xlsx)], 2, has=["export the cap table sheet to CSV"])
    bad_json = root / "bad.json"
    bad_json.write_text("{not json", encoding="utf-8")
    case("bad summary JSON is blocked", script, [clean, "--summary", str(bad_json)], 2, has=["blocked: summary"])
    case("missing file is blocked", script, [str(root / "nope.csv")], 2)
    fractional = write(root / "fraction.csv", [HEAD, "Founder A,common,1000.5,,,,,"])
    case("a fraction of a share fails", script, [fractional, *AS_OF], 1, has=["is not a whole number of shares"])
    unreadable = write(root / "unreadable.csv", [HEAD, *CLEAN_ROWS, "Founder C,common,lots,,,,,"])
    case("an unreadable share count is not verified", script, [unreadable, *AS_OF], 2, has=["'lots' is not a number"])

    out = root / "out.json"
    case("--json writes a new file", script, [clean, "--summary", s_ok, "--json", str(out), *AS_OF], 0, has=["wrote"])
    case("--json refuses to overwrite", script, [clean, "--json", str(out), *AS_OF], 2, has=["exists"])
    if out.exists():
        data = json.loads(out.read_text(encoding="utf-8"))
        RESULTS["run"] += 1
        if data.get("fully_diluted") != "9000000":
            RESULTS["wrong"] += 1
            print(f"BAD json content: fully_diluted {data.get('fully_diluted')}")
        else:
            print("ok  json content: fully diluted 9000000")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
