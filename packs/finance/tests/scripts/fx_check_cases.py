#!/usr/bin/env python3
"""Run fx-check's script on small made-up conversion and rate files and compare each exit code with the expected one.

  fx_check_cases.py <path to packs/finance> <parent folder>

A NEW folder <parent>/finance-fx-check/ is made (the run refuses if it exists) and filled with CSV and JSON files
built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in the
output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The last line is
"<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All ids and amounts are made up. No network.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
RATES = """date,from,to,rate
2026-11-02,EUR,USD,1.0850
2026-11-03,EUR,USD,1.0870
2026-11-03,GBP,USD,1.2580
2026-11-03,USD,JPY,150.80
2026-11-06,EUR,USD,1.0800
2026-10-20,GBP,EUR,1.1500
"""
HEAD = "id,date,from_currency,to_currency,amount,rate,converted\n"


def write(path, text):
    path.write_text(text, encoding="utf-8")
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
    script = (args.pack / "skills" / "fx-check" / "scripts" / "fx_check.py").resolve()
    work = args.parent / "finance-fx-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    rates = write(work / "rates.csv", RATES)

    case("help", script, ["--help"], 0, has=["Exit codes", "--max-age"])

    good = write(work / "good.csv", HEAD +
                 "A-1,2026-11-02,EUR,USD,1000.00,1.0850,1085.00\n"
                 "A-2,2026-11-03,GBP,USD,250.50,1.2580,315.13\n"
                 "A-3,2026-11-03,USD,JPY,99.99,150.80,15078\n"
                 "A-4,2026-11-03,USD,USD,40.00,1,40.00\n")
    case("all correct passes", script, [good, "--rates", rates], 0, has=["RESULT pass", "4 of 4", "15078 JPY"])
    before = good.read_bytes()
    case("input untouched after run", script, [good, "--rates", rates], 0)
    if good.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file was changed by the run")

    f = write(work / "wrong-rate.csv", HEAD + "B-1,2026-11-03,EUR,USD,1200.00,1.0850,1304.40\n")
    case("stated rate from another date fails", script, [f, "--rates", rates], 1,
         has=["B-1: stated rate 1.0850", "gives 1.0870"], lacks=["converted 1304.40"])

    f = write(work / "wrong-amount.csv", HEAD + "C-1,2026-11-03,GBP,USD,80.25,1.2580,100.96\n")
    case("converted amount off by a cent fails", script, [f, "--rates", rates], 1, has=["= 100.95", "off by 0.01"])
    case("tolerance of a cent accepts it", script, [f, "--rates", rates, "--tolerance", "0.01"], 0)

    # a tie that rounds apart: 15.00 x 1.0870 = 16.305 -> half-up 16.31, half-even 16.30, down 16.30
    f = write(work / "tie.csv", HEAD + "D-1,2026-11-03,EUR,USD,15.00,1.0870,16.30\n")
    case("half-even amount fails under half-up", script, [f, "--rates", rates], 1, has=["= 16.31"])
    case("half-even amount passes under half-even", script, [f, "--rates", rates, "--rounding", "half-even"], 0)
    case("down rounding gives 16.30", script, [f, "--rates", rates, "--rounding", "down"], 0)

    f = write(work / "no-rate-col.csv", "id,date,from,to,amount,converted\nE-1,2026-11-02,EUR,USD,10.00,10.85\n")
    case("rate column optional", script, [f, "--rates", rates], 0)

    f = write(work / "weekend.csv", HEAD + "F-1,2026-11-08,EUR,USD,500.00,1.0800,540.00\n")
    case("weekend date is stale at max-age 0", script, [f, "--rates", rates], 2,
         has=["STALE rate for EUR/USD", "2 days before"])
    case("max-age 3 carries Friday forward", script, [f, "--rates", rates, "--max-age", "3"], 0,
         has=["carried forward", "WARN F-1"])

    f = write(work / "old.csv", HEAD + "G-1,2026-11-09,GBP,USD,400.00,1.2580,503.20\n")
    case("rate too old is stale", script, [f, "--rates", rates, "--max-age", "3"], 2,
         has=["G-1: STALE", "6 days"], lacks=["RESULT pass"])

    f = write(work / "missing.csv", HEAD + "H-1,2026-11-03,USD,CHF,1000.00,0.8800,880.00\n"
              "H-2,2026-11-01,EUR,USD,10.00,1.0850,10.85\n")
    case("pair absent and date before any rate are missing", script, [f, "--rates", rates], 2,
         has=["H-1: MISSING rate for USD/CHF", "H-2: MISSING rate for EUR/USD"])

    f = write(work / "inverse.csv", HEAD + "I-1,2026-11-03,USD,EUR,1087.00,0.9200,1000.00\n")
    case("inverse not used without the flag", script, [f, "--rates", rates], 2, has=["MISSING rate for USD/EUR"])
    case("inverse used with the flag", script, [f, "--rates", rates, "--allow-inverse"], 0, has=["1 / the EUR/USD"])

    f = write(work / "mixed.csv", HEAD + "J-1,2026-11-03,GBP,USD,80.25,1.2580,100.96\n"
              "J-2,2026-11-03,USD,CHF,5.00,0.88,4.40\n")
    case("fail wins over not verified", script, [f, "--rates", rates], 1, has=["FAIL J-1", "NOT VERIFIED J-2"])

    conflict = write(work / "conflict-rates.csv", RATES + "2026-11-02,EUR,USD,1.0900\n")
    case("two rates for one pair and date fail", script, [good, "--rates", conflict], 1,
         has=["two rates for EUR/USD on 2026-11-02"])

    jrates = work / "rates.json"
    jrates.write_text(json.dumps({"rates": [{"date": "2026-11-02", "base": "EUR", "quote": "USD", "rate": "1.0850"}]}))
    f = write(work / "json.csv", HEAD + "K-1,2026-11-02,EUR,USD,1000.00,1.0850,1085.00\n")
    case("JSON rates file with base/quote", script, [f, "--rates", jrates], 0)

    f = write(work / "bad-amount.csv", HEAD + "L-1,2026-11-02,EUR,USD,ten,1.0850,10.85\n")
    case("unreadable amount is not verified", script, [f, "--rates", rates], 2, has=["L-1: unreadable number"])

    f = write(work / "odd-ccy.csv", HEAD + "M-1,2026-11-03,USD,XQQ,10.00,2,20.00\n")
    xr = write(work / "xqq-rates.csv", "date,from,to,rate\n2026-11-03,USD,XQQ,2\n")
    case("currency with no decimals is not verified", script, [f, "--rates", xr], 2, has=["no decimals known for XQQ"])
    case("--decimals covers it", script, [f, "--rates", xr, "--decimals", "2"], 0)

    case("no rates file is blocked", script, [good], 2, has=["blocked: give the rates file"])
    case("missing conversions file is blocked", script, [work / "nope.csv", "--rates", rates], 2, has=["does not exist"])
    f = write(work / "empty.csv", HEAD)
    case("header only is blocked", script, [f, "--rates", rates], 2, has=["blocked: no conversions"])
    badr = write(work / "bad-rates.csv", "day,pair,value\n2026-11-02,EURUSD,1.08\n")
    case("rates file without columns is blocked", script, [good, "--rates", badr], 2, has=["no date, from, to column"])

    odd = write(work / "odd-headers.csv", "Ref,Dated,Src,Dst,Amt (src),Amt (dst)\nN-1,2026-11-02,EUR,USD,10.00,10.85\n")
    case("unmapped columns are blocked", script, [odd, "--rates", rates], 2, has=["columns seen: Ref", "--map"])
    case("--map names the columns", script, [odd, "--rates", rates, "--map", "date=Dated", "--map", "from=Src",
                                             "--map", "to=Dst", "--map", "amount=Amt (src)",
                                             "--map", "converted=Amt (dst)"], 0)
    case("bad --map is blocked", script, [odd, "--rates", rates, "--map", "source=Src"], 2,
         has=["not a canonical name"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
