#!/usr/bin/env python3
"""Run fare-tax-check's script on small made-up booking files and compare each exit code with the expected one.

  fare_tax_check_cases.py <path to packs/travel> <parent folder>

A NEW folder <parent>/travel-fare-tax-check/ is made (the run refuses if it exists) and filled with CSV files
built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in
the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The last
line printed is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All names, references and
amounts are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys
from decimal import Decimal as D

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["booking_ref", "passenger", "currency", "base_fare", "tax_airport", "tax_yq", "fee_seat", "passenger_total",
        "booking_total", "fx_rate", "charged_currency", "charged_amount", "paid", "refund"]


def booking(ref, pax=("Alex Example", "Bea Sample"), base="200.00", airport="35.50", yq="60.00", seat="",
            currency="USD", **over):
    """Rows of one correct booking; keyword arguments override a column on every row."""
    each = D(base) + D(airport or "0") + D(yq or "0") + D(seat or "0")
    rows = []
    for name in pax:
        row = dict(booking_ref=ref, passenger=name, currency=currency, base_fare=base, tax_airport=airport,
                   tax_yq=yq, fee_seat=seat, passenger_total=str(each), booking_total=str(each * len(pax)))
        row.update(over)
        rows.append(row)
    return rows


def write_csv(path, rows, head=HEAD):
    path.parent.mkdir(parents=True, exist_ok=True)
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
        print("    " + "\n    ".join(text.strip().splitlines()[-12:]))
    else:
        print(f"ok  {label} (exit {out.returncode})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "fare-tax-check" / "scripts" / "fare_tax_check.py").resolve()
    if not script.exists():
        print(f"refusing: {script} not found; give the path to packs/travel")
        return 2
    work = args.parent / "travel-fare-tax-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "fx_rate"])

    f = write_csv(work / "clean.csv", booking("AA1111") + booking("BB2222", pax=("Cam Testcase",), seat="12.00"))
    case("clean bookings pass", script, [f], 0, has=["RESULT pass", "2 of 2", "tax_airport, tax_yq"])

    rows = booking("CC3333")
    rows[1]["fee_seat"] = "15.00"
    f = write_csv(work / "pax-off.csv", rows)
    case("passenger total off fails", script, [f], 1,
         has=["Bea Sample (row 3)", "= 310.50, but the passenger total says 295.50", "off by 15.00"],
         lacks=["Alex Example (row 2)"])

    f = write_csv(work / "booking-off.csv", booking("DD4444", booking_total="601.00"))
    case("booking total off fails", script, [f], 1, has=["booking total says 601.00", "add up to 591.00"])

    head = HEAD + ["taxes", "fees"]
    rows = booking("EE5555", seat="10.00")
    for r in rows:
        r["taxes"], r["fees"] = "95.50", "10.00"
    rows[0]["taxes"] = "90.50"
    f = write_csv(work / "tax-breakdown.csv", rows, head)
    case("tax columns vs taxes total fails", script, [f], 1, has=["tax columns add up to 95.50, but the taxes total says 90.50"])
    rows[0]["taxes"] = "95.50"
    rows[1]["fees"] = "12.00"
    f = write_csv(work / "fee-breakdown.csv", rows, head)
    case("fee columns vs fees total fails", script, [f], 1, has=["fee columns add up to 10.00, but the fees total says 12.00"])

    head = HEAD + ["discount"]
    f = write_csv(work / "discount.csv", booking("FF6666", pax=("Eli Fixture",), discount="20.00",
                                                 passenger_total="275.50", booking_total="275.50"), head)
    case("discount is subtracted", script, [f], 0, has=["RESULT pass"])

    f = write_csv(work / "cent.csv", booking("GG7777", pax=("Fay Dummy",), passenger_total="295.51", booking_total="295.51"))
    case("one-cent difference is rounding", script, [f], 0, has=["a rounding difference within 0.01"])
    case("zero tolerance fails the cent", script, [f, "--tolerance", "0"], 1, has=["off by 0.01"])

    rows = booking("HH8888")
    rows[1]["currency"] = "EUR"
    f = write_csv(work / "mixed-ccy.csv", rows)
    case("two fare currencies fail", script, [f], 1, has=["more than one fare currency: EUR, USD"])

    rows = booking("II9999")
    rows[1]["booking_total"] = "600.00"
    f = write_csv(work / "disagree.csv", rows)
    case("rows disagree on booking total fails", script, [f], 1, has=["rows disagree on booking_total"])

    fx = dict(currency="EUR", booking_total="591.00", fx_rate="1.0850", charged_currency="USD")
    f = write_csv(work / "fx-ok.csv", booking("JJ1010", charged_amount="641.24", **fx))
    case("conversion at the stated rate passes", script, [f], 0, has=["RESULT pass"])
    f = write_csv(work / "fx-off.csv", booking("KK1111", charged_amount="651.24", **fx))
    case("wrong conversion fails", script, [f], 1, has=["= 641.24 USD, but the charged amount says 651.24"],
         lacks=["the other way"])
    f = write_csv(work / "fx-inverse.csv", booking("LL1212", charged_amount="544.70", **fx))
    case("rate applied the other way is named", script, [f], 1, has=["applied the other way"])
    f = write_csv(work / "fx-norate.csv", booking("MM1313", charged_amount="641.24",
                                                  **dict(fx, fx_rate="")))
    case("other currency with no rate is not verified", script, [f], 2, has=["no fx_rate is given"])
    f = write_csv(work / "fx-jpy.csv", booking("NN1414", charged_amount="96061",
                                               **dict(fx, fx_rate="162.54", charged_currency="JPY")))
    case("JPY rounds to whole yen", script, [f], 0, has=["RESULT pass"])
    f = write_csv(work / "fx-rate-only.csv", booking("OO1515", fx_rate="1.0850"))
    case("rate without charged amount warns only", script, [f], 0, has=["WARN OO1515: fx_rate 1.0850 given but no charged amount"])

    rows = booking("PP1616", pax=("Gus Mockup",), paid="295.50", refund="300.00")
    f = write_csv(work / "refund-pax.csv", rows)
    case("refund above the passenger total fails", script, [f], 1,
         has=["refund 300.00 is more than the 295.50 this passenger paid", "refunds add up to 300.00 USD, more than paid 295.50"])
    rows = booking("QQ1717", paid="500.00")
    rows[0]["refund"], rows[1]["refund"] = "295.50", "295.50"
    f = write_csv(work / "refund-paid.csv", rows)
    case("refunds above paid fail", script, [f], 1, has=["refunds add up to 591.00 USD, more than paid 500.00"],
         lacks=["this passenger paid"])
    rows = booking("RR1818", paid="591.00")
    rows[0]["refund"] = "-295.50"
    f = write_csv(work / "refund-ok.csv", rows)
    case("refund within paid passes, negative read by size", script, [f], 0,
         has=["written as negative", "within paid 591.00", "RESULT pass"])
    head = HEAD + ["refund_currency"]
    f = write_csv(work / "refund-ccy.csv", booking("SS1919", pax=("Hal Sample",), refund="100.00",
                                                   refund_currency="CHF"), head)
    case("refund in another currency with nothing paid in it is not verified", script, [f], 2,
         has=["refunds of 100.00 CHF not checked"])

    f = write_csv(work / "unreadable.csv", booking("TT2020", pax=("Ivy Example",), tax_yq="sixty"))
    case("unreadable amount is not verified", script, [f], 2, has=["unreadable amount sixty"])
    f = write_csv(work / "nothing-stated.csv", booking("UU2121", pax=("Jo Sample",), base_fare="",
                                                       passenger_total="", booking_total=""))
    case("no base and no totals is not verified", script, [f], 2, has=["no base fare and no passenger total"])
    f = write_csv(work / "odd-ccy.csv", booking("VV2222", currency="XTS"))
    case("currency not in the list warns", script, [f], 0, has=["currency XTS is not in references"])

    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])
    case("folder is blocked", script, [work], 2, has=["is a folder"])
    f = write_csv(work / "empty.csv", [])
    case("header only is blocked", script, [f], 2, has=["blocked: no booking rows"])

    head = ["Ref No", "Traveller", "Currency", "Base Fare", "Tax Airport", "Tax YQ", "Fee Seat", "Ticket Total",
            "Booking Total"]
    rows = [dict(zip(head, [r[h] for h in HEAD[:9]])) for r in booking("WW2323")]
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("no booking column is blocked", script, [f], 2, has=["columns seen: Ref No", "--map booking="])
    case("--map names the column", script, [f, "--map", "booking=Ref No"], 0, has=["RESULT pass"])
    case("bad --map is blocked", script, [f, "--map", "pnr=Ref No"], 2, has=["not a canonical name"])
    head2 = ["booking_ref", "passenger", "currency", "amount"]
    f = write_csv(work / "no-base.csv", [dict(booking_ref="XX2424", passenger="Kim Test", currency="USD", amount="1")], head2)
    case("no base fare column is blocked", script, [f], 2, has=["no base fare column"])

    head = HEAD + ["Airport Charge"]
    rows = booking("YY2525", pax=("Lee Example",))
    rows[0]["Airport Charge"] = "5.00"
    f = write_csv(work / "component.csv", rows, head)
    case("extra column ignored without --component", script, [f], 0, has=["RESULT pass"])
    case("--component counts the column", script, [f, "--component", "Airport Charge"], 1, has=["fees 5.00", "off by 5.00"])
    case("--component that is not a column is blocked", script, [f, "--component", "Nope"], 2, has=["is not a column"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
