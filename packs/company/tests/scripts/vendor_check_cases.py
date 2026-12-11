#!/usr/bin/env python3
"""Run vendor-check's script on small made-up tool lists and compare each exit code with the expected one.

  vendor_check_cases.py <path to packs/company> <parent folder>

A NEW folder <parent>/company-vendor-check/ is made (the run refuses if it exists) and filled with CSV files
built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in
the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The last
line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All names are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["tool", "category", "price", "billing_period", "pricing", "seats", "renewal_date", "currency"]
ASOF = ["--as-of", "2026-12-10"]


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


CLEAN = [
    ["Quillmark Docs", "docs", "8.00", "month", "per seat", "5", "2027-03-01", "USD"],
    ["Ferncrest CRM", "crm", "1800.00", "year", "flat", "", "2027-09-30", "USD"],
    ["Cobalt Kanban", "project tracking", "90.00", "quarter", "flat", "", "2027-02-01", "USD"],
]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "vendor-check" / "scripts" / "vendor_check.py").resolve()
    work = args.parent / "company-vendor-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes"])

    usage_ok = write_csv(work / "usage-ok.csv", [["Quillmark Docs", "5"]], ["tool", "active_seats"])
    clean = write_csv(work / "clean.csv", CLEAN)
    # 8x5 = 40.00, 1800/12 = 150.00, 90/3 = 30.00 -> 220.00
    case("clean list passes", script, [clean, "--usage", usage_ok] + ASOF, 0,
         has=["total 220.00 USD a month", "2640.00 USD a year", "RESULT pass"], lacks=["FAIL"])
    case("per-seat annual normalised", script,
         [write_csv(work / "annual-seat.csv", [["Larkspur Meet", "video", "96.00", "annual", "per user", "10",
                                                "2027-06-01", "USD"]]), "--skip-seats"] + ASOF, 0,
         has=["= 80.00 USD a month"])
    case("half-year flat normalised", script,
         [write_csv(work / "half.csv", [["Mossgate Vault", "passwords", "300.00", "half-year", "flat", "",
                                         "2027-06-01", "EUR"]])] + ASOF, 0, has=["= 50.00 EUR a month"])

    rows = CLEAN + [["Brindle Chat", "chat", "1200.00", "year", "flat", "", "2026-12-20", "USD"]]
    case("renewal inside window fails", script, [write_csv(work / "renew.csv", rows), "--usage", usage_ok] + ASOF, 1,
         has=["FAIL Brindle Chat: renews 2026-12-20, in 10 days"])
    case("renewal outside a shorter window passes", script,
         [work / "renew.csv", "--usage", usage_ok, "--days", "5"] + ASOF, 0, lacks=["FAIL"])
    case("renewal on the window edge fails", script,
         [work / "renew.csv", "--usage", usage_ok, "--days", "10"] + ASOF, 1, has=["in 10 days (within 10)"])
    rows = CLEAN + [["Brindle Chat", "chat", "1200.00", "year", "flat", "", "2026-11-01", "USD"]]
    case("renewal date passed fails", script, [write_csv(work / "past.csv", rows), "--usage", usage_ok] + ASOF, 1,
         has=["passed 39 days before 2026-12-10"])

    usage_low = write_csv(work / "usage-low.csv", [["quillmark docs", "2"]], ["Tool", "Active users"])
    case("unused seats fail with cost", script, [clean, "--usage", usage_low] + ASOF, 1,
         has=["Quillmark Docs: 3 unused seats (2 active of 5), 24.00 USD a month"])
    case("unused below the minimum passes", script, [clean, "--usage", usage_low, "--unused-min", "4"] + ASOF, 0,
         has=["seats Quillmark Docs: 2 active of 5"])
    usage_hi = write_csv(work / "usage-hi.csv", [["Quillmark Docs", "7"], ["Ghost Tool", "3"]], ["tool", "used_seats"])
    case("more active than seats warns", script, [clean, "--usage", usage_hi] + ASOF, 0,
         has=["WARN Quillmark Docs: 7 active but 5 purchased", "WARN Ghost Tool: in the usage file"])

    rows = CLEAN + [["Hollowbeam Video", "video calls", "20.00", "month", "flat", "", "2027-05-01", "USD"],
                    ["Larkspur Meet", "Video Calls", "96.00", "year", "flat", "", "2027-06-01", "USD"]]
    over = write_csv(work / "overlap.csv", rows)
    case("two tools in one category fail", script, [over, "--usage", usage_ok] + ASOF, 1,
         has=["2 tools for one job", "Hollowbeam Video 20.00 USD", "Larkspur Meet 8.00 USD"])
    case("allowed overlap passes", script, [over, "--usage", usage_ok, "--allow-overlap", "video calls"] + ASOF, 0,
         has=["kept on purpose"], lacks=["FAIL"])
    rows = CLEAN + [["Ferncrest CRM", "crm", "1800.00", "year", "flat", "", "2027-09-30", "USD"]]
    case("tool listed twice fails", script, [write_csv(work / "twice.csv", rows), "--usage", usage_ok] + ASOF, 1,
         has=["Ferncrest CRM: listed twice"])

    rows = CLEAN + [["Tallyfern Books", "accounting", "540.00", "fortnight", "flat", "", "2027-08-01", "USD"]]
    case("unknown period is not verified", script, [write_csv(work / "period.csv", rows), "--usage", usage_ok] + ASOF,
         2, has=["NOT VERIFIED Tallyfern Books: billing period 'fortnight'"], lacks=["Tallyfern Books: 540"])
    rows = CLEAN + [["Tallyfern Books", "accounting", "five hundred", "year", "flat", "", "2027-08-01", "USD"]]
    case("unreadable price is not verified", script, [write_csv(work / "price.csv", rows), "--usage", usage_ok] + ASOF,
         2, has=["price 'five hundred' is unreadable"])
    rows = CLEAN + [["Tallyfern Books", "accounting", "-540.00", "year", "flat", "", "2027-08-01", "USD"]]
    case("negative price is not verified", script, [write_csv(work / "negprice.csv", rows), "--usage", usage_ok] + ASOF,
         2, has=["Tallyfern Books: price '-540.00' is negative"], lacks=["cost  Tallyfern Books"])
    rows = CLEAN + [["Tallyfern Books", "accounting", "540.00", "year", "flat", "", "", "USD"]]
    case("missing renewal is not verified", script, [write_csv(work / "norenew.csv", rows), "--usage", usage_ok] + ASOF,
         2, has=["Tallyfern Books: no renewal date"])
    rows = CLEAN + [["Pebblecast Design", "design", "15.00", "month", "per seat", "", "2027-05-15", "USD"]]
    case("per seat without seats is not verified", script,
         [write_csv(work / "noseats.csv", rows), "--usage", usage_ok] + ASOF, 2, has=["priced per seat but no seat count"])
    case("no usage file is not verified", script, [clean] + ASOF, 2, has=["no --usage file"])
    case("skip-seats passes and says so", script, [clean, "--skip-seats"] + ASOF, 0, has=["seats not checked"])
    usage_none = write_csv(work / "usage-none.csv", [["Other Tool", "1"]], ["tool", "active"])
    case("tool missing from usage is not verified", script, [clean, "--usage", usage_none] + ASOF, 2,
         has=["Quillmark Docs: not in the usage file"])
    case("fail outranks not verified", script, [work / "renew.csv"] + ASOF, 1, has=["NOT VERIFIED seats"])

    rows = [["Quillmark Docs", "docs", "8.00", "month", "per seat", "5", "2027-03-01", "USD"],
            ["Mossgate Vault", "passwords", "300.00", "half-year", "flat", "", "2027-06-01", "EUR"]]
    case("currencies kept apart", script, [write_csv(work / "mixed.csv", rows), "--usage", usage_ok] + ASOF, 0,
         has=["total 40.00 USD a month", "total 50.00 EUR a month", "nothing converted"])
    rows = CLEAN + [["Old Wiki", "docs", "50.00", "month", "flat", "", "2026-12-15", "USD", "cancelled"]]
    case("cancelled rows skipped", script,
         [write_csv(work / "cancelled.csv", rows, HEAD + ["status"]), "--usage", usage_ok] + ASOF, 0,
         has=["Old Wiki: status cancelled, skipped"], lacks=["FAIL"])

    odd = write_csv(work / "odd.csv", [["Quillmark Docs", "docs", "8.00", "month"]], ["App", "Kind", "Cost", "Charged every"])
    case("unmapped period column is blocked", script, [odd, "--skip-seats"] + ASOF, 2, has=["columns seen", "blocked"])
    case("--map fixes the columns", script, [odd, "--skip-seats", "--map", "period=Charged every"] + ASOF, 2,
         has=["= 8.00", "no renewal date"])
    case("missing file is blocked", script, [work / "nope.csv"] + ASOF, 2, has=["does not exist"])
    case("empty file is blocked", script, [write_csv(work / "empty.csv", [])] + ASOF, 2, has=["no tools found"])
    case("bad as-of is blocked", script, [clean, "--as-of", "10/12/2026"], 2, has=["not YYYY-MM-DD"])
    bad_usage = write_csv(work / "usage-bad.csv", [["Quillmark Docs", "x"]], ["tool", "notes"])
    case("usage without active column is blocked", script, [clean, "--usage", bad_usage] + ASOF, 2,
         has=["usage columns seen"])

    out = work / "costs.csv"
    case("out file written", script, [clean, "--usage", usage_ok, "--out", out] + ASOF, 0, has=["wrote"])
    before = out.read_text()
    case("out file never overwritten", script, [clean, "--usage", usage_ok, "--out", out] + ASOF, 2,
         has=["already exists"])
    RESULTS["run"] += 1
    if out.read_text() != before or "Quillmark Docs,USD,40.00" not in before:
        RESULTS["wrong"] += 1
        print("BAD out file content changed or wrong")
    else:
        print("ok  out file content kept")
    src_before = clean.read_text()
    RESULTS["run"] += 1
    if clean.read_text() != src_before:
        RESULTS["wrong"] += 1
        print("BAD input changed")
    else:
        print("ok  input file unchanged")

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
