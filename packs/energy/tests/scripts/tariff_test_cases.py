#!/usr/bin/env python3
"""Run tariff-test's script on small made-up tariffs, usage profiles and bills, and compare each exit code with
the expected one.

  tariff_test_cases.py <path to packs/energy> <parent folder>

A NEW folder <parent>/energy-tariff-test/ is made (the run refuses if it exists) and filled with the files built
here. Each check prints one line: ok or BAD, the label and the exit code. A check can also require text in the
output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The script exits
1 when any check is wrong. All tariffs, rates and amounts are made up. No network.
"""
import argparse
import csv
import datetime
import json
import pathlib
import subprocess
import sys
from decimal import Decimal as D, ROUND_HALF_UP

RESULTS = {"run": 0, "wrong": 0}
COMP = ["fixed", "energy", "tou", "demand", "tax", "total"]


def q(d):
    return D(d).quantize(D("0.01"), ROUND_HALF_UP)


def bill(fixed="0", energy="0", tou="0", demand="0", tax_pct="0", tax_on=None):
    """A correct bill worked out here by hand rules: charges rounded, tax on the rounded charges."""
    b = {"fixed": q(fixed), "energy": q(energy), "tou": q(tou), "demand": q(demand)}
    on = tax_on or ["fixed", "energy", "tou", "demand"]
    b["tax"] = q(sum(b[c] for c in on) * D(tax_pct) / 100)
    b["total"] = sum(b[c] for c in ["fixed", "energy", "tou", "demand", "tax"])
    return {k: str(v) for k, v in b.items()}


TARIFFS = {"tariffs": {
    "FLAT": {"fixed": {"per_day": "0.50"}, "energy": {"rate": "0.12"},
             "taxes": [{"name": "sales tax", "percent": "5"}]},
    "TIERED": {"fixed": {"per_bill": "8.00"},
               "energy": {"blocks": [{"up_to": "300", "rate": "0.10"}, {"up_to": "600", "rate": "0.14"},
                                     {"rate": "0.20"}]},
               "taxes": [{"name": "levy", "percent": "2", "on": ["energy"]}]},
    "TOU": {"holidays": ["2026-12-25"], "fixed": {"per_day": "0.40"},
            "tou": {"periods": [{"name": "peak", "days": "weekday", "start": "16:00", "end": "21:00", "rate": "0.30"}],
                    "default_rate": "0.11"},
            "taxes": [{"name": "sales tax", "percent": "5"}]},
    "DEMAND": {"fixed": {"per_bill": "25.00"}, "energy": {"rate": "0.08"}, "demand": {"rate_per_kw": "12.00"},
               "taxes": [{"name": "sales tax", "percent": "5"}]},
    "PEAKDEMAND": {"tou": {"periods": [{"name": "peak", "days": "weekday", "start": "16:00", "end": "21:00",
                                        "rate": "0.30"}], "default_rate": "0.11"},
                   "demand": {"rate_per_kw": "10.00", "periods": ["peak"]}},
    "RATCHET": {"energy": {"rate": "0.10"}, "demand": {"rate_per_kw": "10", "ratchet_percent": "80"}},
    "NODEFAULT": {"tou": {"periods": [{"name": "peak", "days": "weekday", "start": "16:00", "end": "21:00",
                                       "rate": "0.30"}]}},
    "CAPPED": {"energy": {"blocks": [{"up_to": "100", "rate": "0.10"}]}},
}}

# Correct bills, worked out by hand:
# weekday profile (Mon 2026-12-07, hourly): 1 kWh an hour, 2 kWh an hour 16:00-20:00 -> 29 kWh, 10 peak, 19 off-peak
FLAT_WD = bill(fixed="0.50", energy=D("29") * D("0.12"), tax_pct="5")                       # 0.50 3.48 tax 0.20 = 4.18
TOU_WD = bill(fixed="0.40", tou=D("10") * D("0.30") + D("19") * D("0.11"), tax_pct="5")    # tou 5.09 tax 0.27 = 5.76
TOU_WE = bill(fixed="0.40", tou=D("29") * D("0.11"), tax_pct="5")                          # Saturday: all off-peak 3.19
TOU_HOL = TOU_WE                                                                           # Friday 2026-12-25 holiday
# 15-minute profile: 0.5 kWh each, one 3.0 kWh interval at 14:00 -> 50.5 kWh, peak 12 kW
DEMAND_OK = bill(fixed="25.00", energy=D("50.5") * D("0.08"), demand=D("12") * D("12.00"), tax_pct="5")  # 181.69
TIERED_700 = bill(fixed="8.00", energy=D("92.00"), tax_pct="2", tax_on=["energy"])         # 30 + 42 + 20; total 101.84
# weekday profile with 5 kWh at 03:00 -> peak-period demand 2 kW, off-peak 23 kWh
PEAKDEM = bill(tou=D("10") * D("0.30") + D("23") * D("0.11"), demand=D("2") * D("10.00"))  # tou 5.53 demand 20.00


def usage(path, start, n, minutes, fn):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["timestamp", "kwh"])
        for i in range(n):
            ts = start + datetime.timedelta(minutes=minutes * i)
            v = fn(ts)
            if v is not None:
                w.writerow([ts.strftime("%Y-%m-%d %H:%M"), v])
    return path.name


def day_shape(ts):
    return "2.0" if 16 <= ts.hour < 21 else "1.0"


def write_rows(path, head, rows):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def scenario(work, name, cases, bills, bill_head=None, tariffs=TARIFFS, profiles=()):
    """Write one folder with tariffs.json, cases.csv, bills.csv and usage files; return its argv."""
    d = work / name
    d.mkdir(parents=True)
    (d / "tariffs.json").write_text(json.dumps(tariffs, indent=1))
    for prof in profiles:
        prof(d)
    head = ["case", "tariff", "usage", "kwh", "days"] + COMP
    write_rows(d / "cases.csv", head, cases)
    bh = bill_head or ["case"] + COMP
    write_rows(d / "bills.csv", bh, bills)
    return ["--cases", d / "cases.csv", "--tariffs", d / "tariffs.json", "--bills", d / "bills.csv"]


def wd(d):
    usage(d / "wd.csv", datetime.datetime(2026, 12, 7), 24, 60, day_shape)


def we(d):
    usage(d / "we.csv", datetime.datetime(2026, 12, 5), 24, 60, day_shape)


def hol(d):
    usage(d / "hol.csv", datetime.datetime(2026, 12, 25), 24, 60, day_shape)


def q15(d):
    usage(d / "q15.csv", datetime.datetime(2026, 12, 7), 96, 15,
          lambda ts: "3.0" if (ts.hour, ts.minute) == (14, 0) else "0.5")


def spike3(d):
    usage(d / "spike.csv", datetime.datetime(2026, 12, 7), 24, 60, lambda ts: "5.0" if ts.hour == 3 else day_shape(ts))


def gap(d):
    usage(d / "gap.csv", datetime.datetime(2026, 12, 7), 24, 60, lambda ts: None if ts.hour == 10 else day_shape(ts))


def row(case, tariff, b, usage_file="", kwh="", days="", **over):
    r = dict(case=case, tariff=tariff, usage=usage_file, kwh=kwh, days=days, **b)
    r.update(over)
    return r


def brow(case, b, **over):
    r = dict(case=case, **b)
    r.update(over)
    return r


def check(label, script, argv, want, has=(), lacks=()):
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
        print("    " + "\n    ".join(text.strip().splitlines()[-15:]))
    else:
        print(f"ok  {label} (exit {out.returncode})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "tariff-test" / "scripts" / "tariff_test.py").resolve()
    work = args.parent / "energy-tariff-test"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    check("help", script, ["--help"], 0, has=["Exit codes", "rate_per_kw"])

    good_cases = [row("F1", "FLAT", FLAT_WD, "wd.csv"), row("T1", "TOU", TOU_WD, "wd.csv"),
                  row("T2", "TOU", TOU_WE, "we.csv"), row("D1", "DEMAND", DEMAND_OK, "q15.csv"),
                  row("B1", "TIERED", TIERED_700, kwh="700")]
    good_bills = [brow(c["case"], {k: c[k] for k in COMP}) for c in good_cases]
    argv = scenario(work, "clean", good_cases, good_bills, profiles=(wd, we, q15))
    check("all cases correct pass", script, argv, 0,
          has=["RESULT pass", "5 of 5", "peak 12 kW", "peak 10.0 kWh x 0.30"], lacks=["FAIL", "NOT VERIFIED"])

    argv = scenario(work, "energy-wrong", [row("F1", "FLAT", FLAT_WD, "wd.csv")],
                    [brow("F1", FLAT_WD, energy="3.84", tax="0.22", total="4.56")], profiles=(wd,))
    check("wrong energy charge fails", script, argv, 1, has=["F1 energy: billed 3.84, expected 3.48", "+0.36"])

    argv = scenario(work, "weekend-peak", [row("T2", "TOU", TOU_WE, "we.csv")],
                    [brow("T2", TOU_WD)], profiles=(we,))
    check("weekend billed at peak fails", script, argv, 1, has=["T2 tou: billed 5.09, expected 3.19"])

    argv = scenario(work, "demand-unscaled", [row("D1", "DEMAND", DEMAND_OK, "q15.csv")],
                    [brow("D1", bill(fixed="25.00", energy="4.04", demand="36.00", tax_pct="5"))], profiles=(q15,))
    check("demand from kWh not kW fails", script, argv, 1, has=["D1 demand: billed 36.00, expected 144.00"])

    wrong_exp = dict(TIERED_700, energy="140.00", tax="2.80", total="150.80")
    argv = scenario(work, "expected-wrong", [row("B1", "TIERED", wrong_exp, kwh="700")], [brow("B1", TIERED_700)])
    check("wrong expected table is reported", script, argv, 1,
          has=["the expected table says 140.00 but the tariff recomputes to 92.00", "agrees with the recomputation"])

    argv = scenario(work, "total-not-sum", [row("F1", "FLAT", FLAT_WD, "wd.csv", total="")],
                    [brow("F1", FLAT_WD, total="4.28")], profiles=(wd,))
    check("billed total not the sum of components fails", script, argv, 1,
          has=["not the sum of its own components 4.18"])

    argv = scenario(work, "rounding", [row("T1", "TOU", TOU_WD, "wd.csv")],
                    [brow("T1", TOU_WD, tax="0.28", total="5.77")], profiles=(wd,))
    check("one-cent difference is rounding", script, argv, 0, has=["rounding difference"])
    check("zero tolerance fails the cent", script, argv + ["--tolerance", "0"], 1, has=["+0.01"])

    argv = scenario(work, "no-tariff", [row("X1", "EV-NIGHT", FLAT_WD, "wd.csv")], [brow("X1", FLAT_WD)],
                    profiles=(wd,))
    check("tariff missing from file is not verified", script, argv, 2, has=["'EV-NIGHT' is not in"])

    argv = scenario(work, "ratchet", [row("R1", "RATCHET", bill(energy="2.90", demand="20.00"), "wd.csv")],
                    [brow("R1", bill(energy="2.90", demand="20.00"))], profiles=(wd,))
    check("unmodelled tariff key is not verified", script, argv, 2, has=["does not model: demand.ratchet_percent"])

    argv = scenario(work, "tou-no-profile", [row("T9", "TOU", TOU_WD, kwh="29", days="1")], [brow("T9", TOU_WD)])
    check("TOU without an interval file is not verified", script, argv, 2, has=["tou: needs an interval usage file"])

    argv = scenario(work, "no-bill", [row("F1", "FLAT", FLAT_WD, "wd.csv"), row("F2", "FLAT", FLAT_WD, "wd.csv")],
                    [brow("F1", FLAT_WD)], profiles=(wd,))
    check("case missing from billing output is not verified", script, argv, 2, has=["F2: no bill for this case"])

    argv = scenario(work, "no-tax-col", [row("F1", "FLAT", FLAT_WD, "wd.csv")], [brow("F1", FLAT_WD)],
                    bill_head=["case", "fixed", "energy", "total"], profiles=(wd,))
    check("billing output without tax is not verified", script, argv, 2, has=["has no tax amount (expected 0.20)"])

    long_rows = [dict(case="T1", component=c, amount=TOU_WD[c]) for c in COMP]
    argv = scenario(work, "long", [row("T1", "TOU", TOU_WD, "wd.csv")], long_rows,
                    bill_head=["case", "component", "amount"], profiles=(wd,))
    check("long-format billing output passes", script, argv, 0, has=["RESULT pass"])

    argv = scenario(work, "capped", [row("C1", "CAPPED", bill(energy="10.00"), kwh="150")],
                    [brow("C1", bill(energy="10.00"))])
    check("usage above the last block is not verified", script, argv, 2, has=["above the last block limit"])

    argv = scenario(work, "holiday", [row("H1", "TOU", TOU_HOL, "hol.csv")], [brow("H1", TOU_HOL)], profiles=(hol,))
    check("holiday billed off-peak passes", script, argv, 0, has=["default 29.0 kWh x 0.11"])

    argv = scenario(work, "peak-demand", [row("P1", "PEAKDEMAND", PEAKDEM, "spike.csv")], [brow("P1", PEAKDEM)],
                    profiles=(spike3,))
    check("demand only in peak periods passes", script, argv, 0, has=["peak 2 kW", "periods peak"])

    extra = {"tariffs": dict(TARIFFS["tariffs"], **{
        "BADPERIOD": {"tou": {"periods": [{"name": "peak", "days": "weekday", "start": "16:00", "end": "21:00",
                                           "rate": "0.30"}], "default_rate": "0.11"},
                      "demand": {"rate_per_kw": "10.00", "periods": ["on-peak"]}},
        "SEASON": {"tou": {"periods": [{"name": "peak", "days": "weekday", "start": "16:00", "end": "21:00",
                                        "rate": "0.30", "season": "summer"}], "default_rate": "0.11"}},
        "LISTDAYS": {"holidays": ["2026-12-25"], "fixed": {"per_day": "0.40"},
                     "tou": {"periods": [{"name": "peak", "days": ["mon", "tue", "wed", "thu", "fri"],
                                          "start": "16:00", "end": "21:00", "rate": "0.30"}], "default_rate": "0.11"},
                     "taxes": [{"name": "sales tax", "percent": "5"}]}})}
    argv = scenario(work, "demand-bad-period", [row("P2", "BADPERIOD", PEAKDEM, "spike.csv")], [brow("P2", PEAKDEM)],
                    tariffs=extra, profiles=(spike3,))
    check("demand period not in the TOU periods is not verified", script, argv, 2,
          has=["demand: periods on-peak are not TOU periods"])

    argv = scenario(work, "unknown-period-key", [row("S1", "SEASON", TOU_WD, "wd.csv")], [brow("S1", TOU_WD)],
                    tariffs=extra, profiles=(wd,))
    check("unmodelled key inside a TOU period is not verified", script, argv, 2,
          has=["does not model: tou.periods.season"])

    argv = scenario(work, "holiday-list-days", [row("H2", "LISTDAYS", TOU_HOL, "hol.csv")], [brow("H2", TOU_HOL)],
                    tariffs=extra, profiles=(hol,))
    check("holiday with a listed-days period billed off-peak passes", script, argv, 0,
          has=["default 29.0 kWh x 0.11"], lacks=["peak 10"])

    gap_bill = bill(fixed="0.40", tou=D("10") * D("0.30") + D("18") * D("0.11"), tax_pct="5")
    argv = scenario(work, "gap", [row("G1", "TOU", gap_bill, "gap.csv")], [brow("G1", gap_bill)], profiles=(gap,))
    check("gap in profile warns but passes", script, argv, 0, has=["WARN G1", "meter-data-check"])

    argv = scenario(work, "nodefault", [row("N1", "NODEFAULT", bill(tou="3.00"), "wd.csv")],
                    [brow("N1", bill(tou="3.00"))], profiles=(wd,))
    check("interval with no TOU period is not verified", script, argv, 2, has=["19 interval(s) match no period"])

    argv = scenario(work, "dup-bill", [row("F1", "FLAT", FLAT_WD, "wd.csv")], [brow("F1", FLAT_WD), brow("F1", FLAT_WD)],
                    profiles=(wd,))
    check("case billed twice fails", script, argv, 1, has=["more than one row"])

    argv = scenario(work, "unreadable", [row("F1", "FLAT", FLAT_WD, "wd.csv")], [brow("F1", FLAT_WD, energy="n/a")],
                    profiles=(wd,))
    check("unreadable billed amount is not verified", script, argv, 2, has=["unreadable billed amount"])

    argv = scenario(work, "extra-bill", [row("F1", "FLAT", FLAT_WD, "wd.csv")], [brow("F1", FLAT_WD), brow("Z9", FLAT_WD)],
                    profiles=(wd,))
    check("bill for an unknown case warns", script, argv, 0, has=["Z9: in the billing output but not in the cases file"])

    out = work / "clean" / "diffs.csv"
    clean_argv = ["--cases", work / "clean" / "cases.csv", "--tariffs", work / "clean" / "tariffs.json",
                  "--bills", work / "clean" / "bills.csv"]
    check("--out writes a new file", script, clean_argv + ["--out", out], 0, has=["wrote"])
    check("--out refuses to overwrite", script, clean_argv + ["--out", out], 2, has=["exists"])

    check("missing cases file is blocked", script, ["--cases", work / "nope.csv"] + clean_argv[2:], 2,
          has=["does not exist"])
    d = work / "bad-head"
    d.mkdir()
    write_rows(d / "cases.csv", ["id", "plan_name", "total"], [{"id": "A", "plan_name": "FLAT", "total": "1"}])
    check("cases without a tariff column are blocked", script,
          ["--cases", d / "cases.csv"] + clean_argv[2:], 2, has=["needs a case column and a tariff column"])
    write_rows(d / "bills.csv", ["ref", "total"], [{"ref": "A", "total": "1"}])
    check("bills without a case column are blocked", script,
          clean_argv[:4] + ["--bills", d / "bills.csv"], 2, has=["billing output needs a case column"])
    (d / "tariffs.json").write_text("{not json")
    check("unreadable tariffs file is blocked", script,
          [clean_argv[0], clean_argv[1], "--tariffs", d / "tariffs.json", clean_argv[4], clean_argv[5]], 2,
          has=["cannot read the tariffs file"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
