#!/usr/bin/env python3
"""Run proposal-check's script on small made-up quotes and compare each exit code with the expected one.

  proposal_check_cases.py <path to packs/sales> <parent folder>

A NEW folder <parent>/sales-proposal-check/ is made (the run refuses if it exists) and filled with a price list and
CSV, JSON and Markdown quotes built here. Each case prints one line: ok or BAD, the label, the exit code and the
expected one. A case can also require text in the output, or forbid it, and the last line must be a RESULT or blocked
line that fits the exit code. The script exits 1 when any case is wrong. All products, customers and amounts are made
up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys
from decimal import Decimal as D, ROUND_HALF_UP

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["quote_number", "customer", "issue_date", "valid_until", "currency", "payment_terms", "sku", "qty",
        "unit_price", "discount_percent", "line_total", "subtotal", "discount_total", "tax_rate", "tax_total", "total"]
PRICES = [
    {"sku": "BASIC-SEAT", "name": "Basic seat (year)", "list_price": "120.00", "currency": "USD",
     "floor_price": "", "max_discount_percent": "15"},
    {"sku": "PRO-SEAT", "name": "Pro seat (year)", "list_price": "300.00", "currency": "USD",
     "floor_price": "240.00", "max_discount_percent": ""},
    {"sku": "ONBOARD", "name": "Onboarding package", "list_price": "1500.00", "currency": "USD",
     "floor_price": "", "max_discount_percent": ""},
    {"sku": "SUPPORT-PLUS", "name": "Priority support (year)", "list_price": "2000.00", "currency": "USD",
     "floor_price": "", "max_discount_percent": "10"},
]


def q(d):
    return d.quantize(D("0.01"), ROUND_HALF_UP)


def quote(number="Q-1001", lines=(("BASIC-SEAT", "10", "120.00", "0"), ("ONBOARD", "1", "1500.00", "0")),
          rate="10", qdisc="0", customer="Lantern Bay Bakery", issue="2026-12-01", until="2027-01-15",
          terms="Net 30", currency="USD", **over):
    sub = sum(q(D(n) * D(p) * (1 - D(d) / 100)) for _, n, p, d in lines)
    base = sub - D(qdisc)
    tax = q(base * D(rate) / 100)
    rows = []
    for sku, n, p, d in lines:
        row = dict(quote_number=number, customer=customer, issue_date=issue, valid_until=until, currency=currency,
                   payment_terms=terms, sku=sku, qty=n, unit_price=p, discount_percent=d,
                   line_total=str(q(D(n) * D(p) * (1 - D(d) / 100))), subtotal=str(sub), discount_total=qdisc,
                   tax_rate=rate, tax_total=str(tax), total=str(base + tax))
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
    script = (args.pack / "skills" / "proposal-check" / "scripts" / "proposal_check.py").resolve()
    work = args.parent / "sales-proposal-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    asof = ["--as-of", "2026-12-10"]
    prices = write_csv(work / "prices.csv", PRICES, list(PRICES[0]))
    pl = ["--price-list", prices]

    case("help", script, ["--help"], 0, has=["Exit codes"])

    f = write_csv(work / "clean.csv", quote())
    case("clean quote passes", script, [f] + pl + asof, 0, has=["RESULT pass", "valid until 2027-01-15"])

    f = write_csv(work / "unknown-sku.csv", quote(lines=(("BASIC-SEAT", "10", "120.00", "0"), ("GOLD-SEAT", "2", "500.00", "0"))))
    case("SKU not on price list fails", script, [f] + pl + asof, 1, has=["GOLD-SEAT is not on the price list"])

    f = write_csv(work / "disc-ok.csv", quote(lines=(("BASIC-SEAT", "10", "120.00", "15"),)))
    case("discount at the max passes", script, [f] + pl + asof, 0, has=["within its limit"])

    f = write_csv(work / "disc-over.csv", quote(lines=(("BASIC-SEAT", "10", "120.00", "25"),)))
    case("discount over max fails", script, [f] + pl + asof, 1, has=["discount 25.00% is over the 15% limit"])
    case("approved discount accepts it", script, [f] + pl + asof + ["--approved-discount", "25"], 0,
         has=["accepted as approved up to 25%"])

    f = write_csv(work / "below-floor.csv", quote(lines=(("PRO-SEAT", "5", "220.00", "0"),)))
    case("price below floor fails", script, [f] + pl + asof, 1, has=["below its floor price 240.00"])

    f = write_csv(work / "no-limit.csv", quote(lines=(("ONBOARD", "1", "1500.00", "20"),)))
    case("discount with no known limit is not verified", script, [f] + pl + asof, 2, has=["has no known limit"])
    case("--max-discount gives a limit", script, [f] + pl + asof + ["--max-discount", "20"], 0)
    case("--max-discount lower fails", script, [f] + pl + asof + ["--max-discount", "10"], 1, has=["over the 10% limit"])

    f = write_csv(work / "above-list.csv", quote(lines=(("BASIC-SEAT", "10", "130.00", "0"),)))
    case("price above list warns only", script, [f] + pl + asof, 0, has=["WARN", "above its list price"])

    rows = quote(lines=(("BASIC-SEAT", "10", "120.00", "0"), ("ONBOARD", "1", "1500.00", "0")))
    rows[1]["line_total"] = "1600.00"
    f = write_csv(work / "bad-line.csv", rows)
    case("wrong line total fails", script, [f] + pl + asof, 1, has=["line total says 1600.00, expected 1500.00"])

    f = write_csv(work / "bad-total.csv", quote(total="3100.00"))
    case("wrong total fails", script, [f] + pl + asof, 1, has=["total says 3100.00, expected 2970.00"])

    f = write_csv(work / "bad-tax.csv", quote(tax_total="300.00"))
    case("wrong tax fails", script, [f] + pl + asof, 1, has=["tax says 300.00, expected 270.00"])

    f = write_csv(work / "quote-disc.csv", quote(qdisc="200.00"))
    case("quote-level discount before tax passes", script, [f] + pl + asof, 0)

    f = write_csv(work / "expired.csv", quote(until="2026-12-05"))
    case("expired quote fails", script, [f] + pl + asof, 1, has=["expired on 2026-12-05"])
    f = write_csv(work / "no-expiry.csv", quote(until=""))
    case("missing expiry fails", script, [f] + pl + asof, 1, has=["no expiry"])
    f = write_csv(work / "expiry-before-issue.csv", quote(until="2026-11-20", issue="2026-12-01"))
    case("expiry before issue fails", script, [f] + pl + ["--as-of", "2026-11-10"], 1, has=["is not after the issue date"])
    f = write_csv(work / "no-terms.csv", quote(terms=""))
    case("missing payment terms fails", script, [f] + pl + asof, 1, has=["no payment terms"])

    f = write_csv(work / "eur.csv", quote(currency="EUR"))
    case("currency mismatch fails", script, [f] + pl + asof, 1, has=["quote is in EUR but BASIC-SEAT is listed in USD"])

    mixed = write_csv(work / "prices-mixed.csv", PRICES + [dict(PRICES[0], sku="BASIC-SEAT-EU", currency="EUR")],
                      list(PRICES[0]))
    f = write_csv(work / "no-ccy.csv", quote(currency=""))
    case("no currency with mixed price list is blocked", script, [f, "--price-list", mixed] + asof, 2,
         has=["pass --currency"])
    case("--currency resolves it", script, [f, "--price-list", mixed, "--currency", "USD"] + asof, 0)

    f = write_csv(work / "bad-qty.csv", quote(lines=(("BASIC-SEAT", "10", "120.00", "0"),), qty="ten"))
    case("unreadable quantity is not verified", script, [f] + pl + asof, 2, has=["cannot read the value"])

    obj = {"quote_number": "Q-2001", "customer": "Fernhill Clinic", "issue_date": "2026-12-02",
           "valid_until": "2027-01-31", "currency": "USD", "payment_terms": "50% upfront, 50% on go-live",
           "lines": [{"sku": "SUPPORT-PLUS", "qty": 1, "unit_price": "2000.00", "discount_percent": "5",
                      "line_total": "1900.00"}],
           "subtotal": "1900.00", "tax_rate": "0", "tax_total": "0.00", "total": "1900.00"}
    f = work / "quote.json"
    f.write_text(json.dumps(obj))
    case("JSON quote passes", script, [f] + pl + asof, 0, has=["Q-2001"])
    obj2 = dict(obj, total="2000.00")
    f2 = work / "quote-bad.json"
    f2.write_text(json.dumps([obj, dict(obj2, quote_number="Q-2002")]))
    case("JSON list catches the bad one", script, [f2] + pl + asof, 1, has=["Q-2002: total says 2000.00"],
         lacks=["Q-2001: total"])

    md = work / "proposal.md"
    md.write_text("""# Proposal for Lantern Bay Bakery

Quote number: Q-3001
Customer: Lantern Bay Bakery
Issue date: 2026-12-01
**Valid until:** 2027-01-15
Payment terms: Net 30
Currency: USD

| SKU | Item | Qty | Unit price | Discount % | Line total |
|---|---|---|---|---|---|
| BASIC-SEAT | Basic seat (year) | 10 | 120.00 | 10 | 1,080.00 |
| ONBOARD | Onboarding package | 1 | 1,500.00 | 0 | 1,500.00 |

Subtotal: 2,580.00
Tax rate: 10%
Tax: 258.00
Total: 2,838.00
""")
    case("Markdown proposal passes", script, [md] + pl + asof, 0, has=["Q-3001"])
    md2 = work / "proposal-bad.md"
    md2.write_text(md.read_text().replace("Total: 2,838.00", "Total: 2,938.00").replace("Payment terms: Net 30\n", ""))
    case("Markdown with wrong total and no terms fails", script, [md2] + pl + asof, 1,
         has=["total says 2938.00", "no payment terms"])

    nolines = write_csv(work / "nolines.csv", [{"note": "hello"}], ["note"])
    case("no lines is blocked", script, [nolines] + pl + asof, 2, has=["no quote lines found"])
    f = write_csv(work / "clean2.csv", quote())
    case("no price list is blocked", script, [f] + asof, 2, has=["no price list"])
    badpl = write_csv(work / "badpl.csv", [{"code": "X", "cost": "1"}], ["code", "cost"])
    case("price list without columns is blocked", script, [f, "--price-list", badpl] + asof, 2,
         has=["needs sku and list_price"])
    case("missing file is blocked", script, [work / "nope.csv"] + pl, 2, has=["does not exist"])
    x = work / "quote.xlsx"
    x.write_bytes(b"PK\x03\x04")
    case("xlsx is blocked", script, [x] + pl, 2, has=["export the quote"])

    print(f"{RESULTS['run']} cases, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
