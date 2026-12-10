#!/usr/bin/env python3
"""Run the pricing-check skill's script on small made-up price lists and compare each exit code with the expected one.

  pricing_check_cases.py <path to packs/money> <parent folder>

A NEW folder <parent>/money-pricing-check/ is made (the run refuses if it exists) and filled with CSV and JSON
fixtures built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The script exits 1 when any case is wrong. Nothing outside <parent> is written. No network.
All prices are made up.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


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
        print("    " + "\n    ".join(out.splitlines()[-12:]))
    else:
        print(f"ok  {label}: exit {proc.returncode}")


def write(folder, name, text):
    path = folder / name
    path.write_text(text, encoding="utf-8")
    return str(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", type=pathlib.Path)
    parser.add_argument("parent", type=pathlib.Path)
    args = parser.parse_args()
    script = args.pack / "skills" / "pricing-check" / "scripts" / "pricing_check.py"
    root = args.parent / "money-pricing-check"
    if root.exists():
        print(f"refusing: {root} exists; give a new parent folder")
        return 2
    root.mkdir(parents=True)

    clean = write(root, "clean.csv",
                  "name,currency,monthly price,annual price,annual discount %,limit_seats,features,unit cost\n"
                  "Solo,USD,15,144,20,1,Invoices;Reports,3.00\n"
                  "Team,USD,45,432,20,5,Invoices;Reports;Roles,9.00\n"
                  "Scale,USD,120,1152,20,20,Invoices;Reports;Roles;API,24.00\n")
    case("clean ladder passes", script, [clean], 0, has=["RESULT pass", "real discount 20.00%", "80.00%"])
    case("per seat listed", script, [clean, "--per", "limit_seats"], 0, has=["120.00 / 20 = 6.0000", "15.0000"])
    case("margin floor met", script, [clean, "--margin-floor", "75"], 0)
    case("margin floor missed", script, [clean, "--margin-floor", "85"], 1, has=["below the floor 85.00%"])
    case("benchmark is info only", script, [clean], 0, has=["never fails the run", "verified false"])

    clash = write(root, "clash.csv",
                  "name,currency,monthly price,annual price,annual discount %,limit_seats,limit_projects,features,unit cost\n"
                  "Free,USD,0,0,,1,3,Boards;Export CSV,0.40\n"
                  "Starter,USD,12,120,20,3,10,Boards;Export CSV;Comments,2.10\n"
                  "Team,USD,49,470,20,10,8,Boards;Export CSV;Comments;SSO,9.00\n"
                  "Business,USD,39,390,17,25,unlimited,Boards;Comments;SSO;Audit log,8.00\n")
    case("clash fails on all four", script, [clash], 1,
         has=["Business (39.00) costs less than lower tier Team (49.00)",
              "limit_projects shrinks from Starter (10) to Team (8)",
              "Business drops Export CSV", "Starter states 20.00% off but the real discount is 16.67%",
              "RESULT fail: 4 problem(s)"],
         lacks=["Team states"])
    case("allow dropped turns feature into a note", script, [clash, "--allow-dropped"], 1,
         has=["allowed by --allow-dropped", "RESULT fail: 3 problem(s)"])
    case("wider tolerance hides small discount gap", script, [clash, "--tolerance", "5"], 1,
         lacks=["Starter states"])

    ranked = write(root, "ranked.csv",
                   "plan,rank,price,limit_seats\nPro,2,30,5\nBasic,1,10,1\nMax,3,80,unlimited\n")
    case("rank column orders plans", script, [ranked], 0, has=["order: by column 'rank'", "Max: 80.00"])
    unl = write(root, "unl.csv", "plan,price,limit_seats\nBasic,10,unlimited\nPro,30,5\n")
    case("unlimited then a cap is a shrink", script, [unl], 1, has=["shrinks from Basic (unlimited) to Pro (5)"])

    perinv = write(root, "perinv.csv", "plan,price,seats\nA,10,5\nB,40,10\nC,90,30\n")
    case("per-unit rise listed only", script, [perinv, "--per", "seats"], 0,
         has=["costs 4.0000 per seats, more than A (2.0000)", "--per-unit-must-fall makes this a failure"])
    case("per-unit rise fails on flag", script, [perinv, "--per", "seats", "--per-unit-must-fall"], 1,
         has=["per unit: B costs 4.0000"])
    case("limit-col adds a column", script, [perinv, "--limit-col", "seats"], 0, has=["seats: ok"])

    annual_high = write(root, "annual.csv", "plan,monthly,annual\nPro,20,250\n")
    case("annual above 12x monthly fails", script, [annual_high], 1, has=["not below 12 x monthly (240.00)"])

    bad = write(root, "bad.csv", "plan,price,limit_seats\nBasic,ten,1\nPro,30,many\n")
    case("unreadable price and limit not verified", script, [bad], 2,
         has=["Basic: monthly price 'ten'", "Pro: limit limit_seats 'many'", "RESULT not verified"])

    symbols = write(root, "symbols.csv", "plan,price\nBasic,$9.00\nPro,\"$1,200.00\"\n")
    case("currency symbols and commas read", script, [symbols], 0, has=["Pro: 1,200.00"])

    mixed = write(root, "mixed.csv", "plan,currency,price\nBasic,USD,10\nPro,EUR,30\nPro US,USD,35\n")
    case("mixed currencies blocked", script, [mixed], 2, has=["blocked: plans are in more than one currency"])
    case("currency flag picks one", script, [mixed, "--currency", "USD"], 0,
         has=["1 plan(s) in other currencies left out"])
    case("currency flag with no match blocked", script, [mixed, "--currency", "GBP"], 2, has=["no plan is in GBP"])

    noprice = write(root, "noprice.csv", "plan,seats\nBasic,1\n")
    case("no price column blocked", script, [noprice], 2, has=["no monthly column found"])
    case("map fixes a column", script, [write(root, "odd.csv", "Tier,Cost per month\nA,5\nB,9\n"),
                                        "--map", "name=Tier", "--map", "monthly=Cost per month"], 0)
    case("map to missing column blocked", script, [noprice, "--map", "monthly=Nope"], 2, has=["no such column"])
    case("missing file blocked", script, [str(root / "nope.csv")], 2, has=["blocked: no file"])
    case("xlsx blocked", script, [write(root, "plans.xlsx", "x")], 2, has=["export the plans sheet to CSV"])
    case("empty file blocked", script, [write(root, "empty.csv", "plan,price\n")], 2, has=["no plan rows"])

    js = root / "plans.json"
    js.write_text(json.dumps({"plans": [
        {"name": "Lite", "monthly_price": 8, "features": ["A", "B"], "limit_users": 2},
        {"name": "Plus", "monthly_price": 20, "features": ["A"], "limit_users": 5}]}), encoding="utf-8")
    case("json with feature lists", script, [str(js)], 1, has=["Plus drops B"])
    case("per unknown column blocked", script, [str(js), "--per", "seats"], 2, has=["--per seats: no such column"])

    print(f"\n{RESULTS['run']} cases, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
