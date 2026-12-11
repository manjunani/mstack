#!/usr/bin/env python3
"""Run emissions-calc's script on small made-up activity and factor files and compare each exit code with the expected one.

  emissions_calc_cases.py <path to packs/esg> <parent folder>

A NEW folder <parent>/esg-emissions-calc/ is made (the run refuses if it exists) and filled with activity CSVs,
factor files and totals files built here. Each check prints one line: ok or BAD, the label, the exit code and the
expected one. A check can also require text in the output, or forbid it, and the last line must be a RESULT or
blocked line that fits the exit code. The script exits 1 when any check is wrong. All sites, factors and amounts
are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["id", "site", "period", "scope", "category", "activity", "quantity", "unit"]
FACTORS = {
    "factors": {
        "natural-gas": {"value": "0.20", "unit": "kgCO2e/kWh", "source": "made-up test factor"},
        "diesel": {"value": "2.70", "unit": "kgCO2e/L", "source": "made-up test factor"},
        "grid-electricity": {"value": "0.40", "unit": "kgCO2e/kWh", "source": "made-up test factor"},
        "business-travel-air": {"value": "0.15", "unit": "kgCO2e/pkm", "source": "made-up test factor"},
        "purchased-goods-spend": {"value": "0.50", "unit": "kgCO2e/USD", "source": "made-up test factor"},
        "steel": {"value": "1.9", "unit": "tCO2e/t", "source": "made-up test factor"},
    }
}


def row(rid, scope, category, activity, quantity, unit, site="Example Works", period="2025", **extra):
    r = dict(id=rid, site=site, period=period, scope=scope, category=category, activity=activity,
             quantity=quantity, unit=unit)
    r.update(extra)
    return r


CLEAN = [
    row("C1", "1", "Stationary combustion", "natural-gas", "25000", "kWh"),      # 5.000 t
    row("C2", "1", "Mobile combustion", "diesel", "2000", "L"),                   # 5.400 t
    row("C3", "2", "Purchased electricity", "grid-electricity", "50", "MWh"),     # 20.000 t
    row("C4", "3", "6", "business-travel-air", "10000", "pkm"),                   # 1.500 t
    row("C5", "3", "1", "purchased-goods-spend", "8000", "USD"),                  # 4.000 t
]


def write_csv(path, rows, head=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    head = head or list(dict.fromkeys(k for r in rows for k in r))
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
        print("    " + "\n    ".join(text.strip().splitlines()[-14:]))
    else:
        print(f"ok  {label} (exit {out.returncode})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "emissions-calc" / "scripts" / "emissions_calc.py").resolve()
    work = args.parent / "esg-emissions-calc"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    fac = work / "factors.json"
    fac.write_text(json.dumps(FACTORS))
    F = ["--factors", fac]

    case("help", script, ["--help"], 0, has=["Exit codes", "Not assurance"])

    # --- pass ---
    clean = write_csv(work / "clean.csv", CLEAN)
    case("clean rows pass with totals per scope", script, [clean] + F, 0,
         has=["scope 1: 10.400 tCO2e", "scope 2: 20.000 tCO2e", "scope 3: 5.500 tCO2e", "all scopes: 35.900 tCO2e",
              "6 Business travel: 1.500", "no stated figures to compare", "RESULT pass"], lacks=["incomplete"])
    case("report in kg", script, [clean, "--report-unit", "kg"] + F, 0, has=["scope 2: 20000.000 kgCO2e"])

    conv = write_csv(work / "convert.csv", [
        row("V1", "1", "Mobile combustion", "diesel", "1000", "gal_us"),   # 3785.411784 L x 2.70 = 10.221 t
        row("V2", "1", "Mobile combustion", "diesel", "100", "gal_uk"),    # 454.609 L x 2.70 = 1.227 t
        row("V3", "3", "6", "business-travel-air", "1000", "pmi"),         # 1609.344 pkm x 0.15 = 0.241 t
        row("V4", "1", "Stationary combustion", "natural-gas", "36", "GJ"),  # 10000 kWh x 0.2 = 2.000 t
        row("V5", "3", "1", "steel", "2000", "kg"),                       # 2 t x 1.9 t/t = 3.800 t
    ])
    case("units converted to the factor's unit", script, [conv] + F, 0,
         has=["3785.411784 L", "454.609 L", "1609.344 pkm", "scope 1: 13.448 tCO2e", "scope 3: 4.041 tCO2e"])

    fcsv = work / "factors.csv"
    write_csv(fcsv, [{"key": "natural-gas", "value": "200", "unit": "gCO2e per kWh", "source": "made-up"},
                     {"key": "diesel", "value": "0.0027", "unit": "tCO2e/L", "source": "made-up"}])
    two = write_csv(work / "two.csv", CLEAN[:2])
    case("CSV factor file with g and t units", script, [two, "--factors", fcsv], 0, has=["scope 1: 10.400 tCO2e"])

    stated = write_csv(work / "stated-ok.csv", [dict(r, stated_tco2e=v) for r, v in
                                                zip(CLEAN, ["5.0", "5.40", "20", "1.5", "4.000"])])
    case("stated figures that match pass", script, [stated] + F, 0, has=["matches"], lacks=["no stated figures"])
    kgst = write_csv(work / "stated-kg.csv", [dict(CLEAN[2], co2e_kg="20000")])
    case("stated column in kg read as kg", script, [kgst] + F, 0, has=["matches 20000.000"])

    # --- fail ---
    mism = write_csv(work / "mismatch.csv", CLEAN + [row("M1", "1", "Stationary combustion", "natural-gas", "800", "m3")])
    case("factor in a unit of another kind fails", script, [mism] + F, 1,
         has=["M1 (row 7)", "m3 (volume)", "(energy)", "incomplete: 1"])
    cur = write_csv(work / "currency.csv", [row("M2", "3", "1", "purchased-goods-spend", "5000", "EUR")])
    case("spend in another currency fails, no FX applied", script, [cur] + F, 1, has=["currency-EUR", "currency-USD"])

    wrong = write_csv(work / "stated-wrong.csv", [dict(CLEAN[2], stated_tco2e="0.020"),
                                                  dict(CLEAN[0], stated_tco2e="5.000")])
    case("stated figure that does not match fails", script, [wrong] + F, 1,
         has=["stated 0.020 tCO2e, recomputed 20.000", "50 MWh = 50000 kWh"], lacks=["FAIL C1"])
    near = write_csv(work / "stated-near.csv", [dict(CLEAN[0], stated_tco2e="5.02")])
    case("0.4% off is within the default tolerance", script, [near] + F, 0)
    case("0.4% off fails with --tolerance 0.1", script, [near, "--tolerance", "0.1"] + F, 1, has=["stated 5.02"])

    tot = work / "totals.csv"
    write_csv(tot, [{"scope": "1", "category": "", "co2e_t": "10.4"},
                    {"scope": "2", "category": "", "co2e_t": "0.02"},
                    {"scope": "3", "category": "6", "co2e_t": "1.5"},
                    {"scope": "total", "category": "", "co2e_t": "35.9"}])
    case("reported total that does not match fails", script, [clean, "--totals", tot] + F, 1,
         has=["reported 2 (totals row 3): reported 0.02 tCO2e, recomputed 20.000"],
         lacks=["FAIL reported 1 ", "FAIL reported total", "FAIL reported 3"])
    tot2 = work / "totals-cat.csv"
    write_csv(tot2, [{"scope": "3", "category": "Cat 9", "co2e_t": "1.0"}])
    case("reported category with no rows fails", script, [clean, "--totals", tot2] + F, 1, has=["no activity rows"])

    badscope = write_csv(work / "scope4.csv", CLEAN + [row("S1", "4", "Other", "diesel", "10", "L")])
    case("scope 4 fails", script, [badscope] + F, 1, has=["scope '4' is not 1, 2 or 3"])
    badcat = write_csv(work / "cat16.csv", [row("S2", "3", "16", "purchased-goods-spend", "10", "USD")])
    case("scope 3 category 16 fails", script, [badcat] + F, 1, has=["not one of 1 to 15"])
    dupid = write_csv(work / "dupid.csv", CLEAN + [dict(CLEAN[1], id="C1", quantity="10")])
    case("repeated row id fails", script, [dupid] + F, 1, has=["C1: row id used 2 times"])

    # --- not verified ---
    miss = write_csv(work / "missing-factor.csv", CLEAN + [row("N1", "1", "Fugitive emissions", "refrigerant-r410a", "12", "kg")])
    case("missing factor is not verified", script, [miss] + F, 2,
         has=["no factor for activity 'refrigerant-r410a'", "incomplete: 1"])
    unk = write_csv(work / "unknown-unit.csv", [row("N2", "1", "Mobile combustion", "diesel", "5", "hogshead")])
    case("unit not in the table is not verified", script, [unk] + F, 2, has=["'hogshead' is not in the units table"])
    extra = work / "units-extra.json"
    extra.write_text(json.dumps({"units": {"hogshead": {"dimension": "volume", "value": "238.48",
                                                         "source": "made-up test unit"}}}))
    case("--units adds a unit", script, [unk, "--units", extra] + F, 0, has=["5 hogshead = 1192.4 L"])
    unread = write_csv(work / "unreadable.csv", [row("N3", "1", "Mobile combustion", "diesel", "lots", "L")])
    case("unreadable quantity is not verified", script, [unread] + F, 2, has=["'lots' is unreadable"])
    fbad = work / "factors-badunit.json"
    fbad.write_text(json.dumps({"factors": {"diesel": {"value": "2.7", "unit": "per litre", "source": "x"}}}))
    case("factor unit without CO2e mass is not verified", script, [two, "--factors", fbad] + F[:0], 2,
         has=["is not gCO2e, kgCO2e or tCO2e per a unit"])
    write_csv(work / "totals-gap.csv", [{"scope": "1", "category": "", "co2e_t": "10.4"}])
    case("total over an incomplete scope is not compared", script, [miss, "--totals", work / "totals-gap.csv"] + F, 2,
         has=["reported 1: not compared, 1 row(s)"])

    # --- warnings stay a pass ---
    dbl = write_csv(work / "double.csv", [CLEAN[0], dict(CLEAN[0], id="C9")])
    case("same activity twice warns", script, [dbl] + F, 0, has=["possible double count"])
    meth = write_csv(work / "methods.csv", [dict(CLEAN[2], method="location"), dict(CLEAN[2], id="C3m", method="market",
                                                                                     quantity="51")])
    case("location and market scope 2 together warn", script, [meth] + F, 0, has=["counts the same electricity twice"])
    nosrc = work / "factors-nosource.json"
    nosrc.write_text(json.dumps({"factors": {"diesel": {"value": "2.7", "unit": "kgCO2e/L"}}}))
    case("factor with no source warns", script, [write_csv(work / "one.csv", [CLEAN[1]]), "--factors", nosrc], 0,
         has=["has no source"])

    # --- blocked ---
    case("missing activity file is blocked", script, [work / "nope.csv"] + F, 2, has=["does not exist"])
    case("no factor file is blocked", script, [clean], 2, has=["blocked: no factor file"])
    case("missing factor file is blocked", script, [clean, "--factors", work / "nope.json"], 2, has=["does not exist"])
    odd = write_csv(work / "odd.csv", [{"Ref": "X1", "GHG": "1", "Fuel type": "diesel", "Qty": "10", "UoM": "L"}])
    case("unmapped scope and activity columns are blocked", script, [odd] + F, 2, has=["columns seen: Ref", "--map scope="])
    case("--map names the columns", script, [odd, "--map", "activity=Fuel type", "--map", "scope=GHG"] + F, 0,
         has=["scope 1: 0.027 tCO2e"])
    case("bad --map is blocked", script, [odd, "--map", "fuel=Fuel type"] + F, 2, has=["is not CANON=HEADER"])
    empty = write_csv(work / "empty.csv", [], head=HEAD)
    case("no rows is blocked", script, [empty] + F, 2, has=["no activity rows"])
    out = work / "results.csv"
    case("--out writes a new file", script, [clean, "--out", out] + F, 0, has=["per-row results written"])
    before = out.read_text()
    case("--out refuses to overwrite", script, [clean, "--out", out] + F, 2, has=["blocked: --out"])
    RESULTS["run"] += 1
    if out.read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD --out file changed on the second run")
    else:
        print("ok  --out file unchanged after refusal")
    src_before = clean.read_text()
    RESULTS["run"] += 1
    if clean.read_text() != src_before or not src_before.startswith("id,site"):
        RESULTS["wrong"] += 1
        print("BAD activity input changed")
    else:
        print("ok  activity input unchanged")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
