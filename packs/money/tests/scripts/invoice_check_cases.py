#!/usr/bin/env python3
"""Run invoice-check's script on small made-up invoice files and compare each exit code with the expected one.

  invoice_check_cases.py <path to packs/money> <parent folder>

A NEW folder <parent>/money-invoice-check/ is made (the run refuses if it exists) and filled with CSV and JSON
invoices built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The script exits 1 when any case is wrong. All names and amounts are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys
from decimal import Decimal as D, ROUND_HALF_UP

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["invoice_number", "issue_date", "due_date", "seller", "buyer", "currency", "qty", "unit_price",
        "line_total", "tax_rate", "subtotal", "tax_total", "total", "status"]


def q(d):
    return d.quantize(D("0.01"), ROUND_HALF_UP)


def invoice(number, issue="2026-11-01", due="2026-12-01", lines=(("2", "50.00"),), rate="10", buyer="Acme Testing Co",
            seller="Example Studio Ltd", currency="USD", status="paid", **over):
    """Rows of one correct invoice; keyword arguments override a column on every row."""
    sub = sum(q(D(a) * D(b)) for a, b in lines)
    tax = sum(q(q(D(a) * D(b)) * D(rate or "0") / 100) for a, b in lines)
    rows = []
    for a, b in lines:
        row = dict(invoice_number=number, issue_date=issue, due_date=due, seller=seller, buyer=buyer, currency=currency,
                   qty=a, unit_price=b, line_total=str(q(D(a) * D(b))), tax_rate=rate, subtotal=str(sub),
                   tax_total=str(tax), total=str(sub + tax), status=status)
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
    script = (args.pack / "skills" / "invoice-check" / "scripts" / "invoice_check.py").resolve()
    work = args.parent / "money-invoice-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    asof = ["--as-of", "2026-12-10"]

    case("help", script, ["--help"], 0, has=["Exit codes"])

    clean = []
    for n in range(1, 5):
        clean += invoice(f"INV-{n:04d}", issue=f"2026-11-0{n}", due=f"2026-12-0{n}",
                         lines=(("10", "85.00"), ("1", "40.00")))
    f = write_csv(work / "clean.csv", clean)
    case("clean series passes", script, [f] + asof, 0, has=["RESULT pass", "no gaps", "4 of 4"])

    gap = invoice("INV-0001") + invoice("INV-0002") + invoice("INV-0003") + invoice("INV-0005") + \
        invoice("INV-0006") + invoice("INV-0007", buyer="Acme Testing Co") + \
        invoice("INV-0007", issue="2026-11-03", buyer="Hollow Oak Gym") + invoice("INV-0008")
    f = write_csv(work / "gap-and-dup.csv", gap)
    case("gap and duplicate fail", script, [f] + asof, 1, has=["INV-0004", "INV-0007: duplicate", "6 of 8"])

    bad = invoice("INV-0101") + invoice("INV-0102", line_total="110.00", subtotal="110.00", tax_total="11.00",
                                        total="121.00") + invoice("INV-0103", total="200.00")
    f = write_csv(work / "bad-total.csv", bad)
    case("wrong line and total fail", script, [f] + asof, 1,
         has=["INV-0102: row", "off by 10.00", "INV-0103: total says 200.00"], lacks=["FAIL INV-0101"])

    rounding = invoice("INV-0201", lines=(("3", "33.335"),), line_total="100.00", subtotal="100.00",
                       tax_total="10.00", total="110.00")
    f = write_csv(work / "rounding.csv", rounding)
    case("one-cent rounding is info, not fail", script, [f] + asof, 0, has=["rounding difference"])
    case("zero tolerance fails the cent", script, [f, "--tolerance", "0"] + asof, 1, has=["off by 0.01"])

    f = write_csv(work / "tax-wrong.csv", invoice("INV-0301", tax_total="12.00", total="112.00"))
    case("wrong tax fails", script, [f] + asof, 1, has=["tax says 12.00"])

    # three lines of 0.15 at 10%: per line 0.02 each = 0.06; on the total 0.045 -> 0.05
    rows = invoice("INV-0401", lines=(("1", "0.15"), ("1", "0.15"), ("1", "0.15")), tax_total="0.05", total="0.50")
    f = write_csv(work / "tax-on-total.csv", rows)
    case("tax rounded on the total accepted", script, [f] + asof, 0)

    head = HEAD + ["discount"]
    rows = invoice("INV-0501", discount="10.00", total="100.00")
    f = write_csv(work / "discount.csv", rows, head)
    case("discount taken off the total", script, [f] + asof, 0)

    head = [h for h in HEAD if h != "tax_rate"] + ["tax_code"]
    rows = invoice("INV-0601", tax_code="TAX-Q")
    f = write_csv(work / "code.csv", rows, head)
    case("unknown tax code is not verified", script, [f] + asof, 2, has=["TAX-Q", "not verified"])
    rates = work / "rates.json"
    rates.write_text(json.dumps({"rates": {"TAX-Q": {"percent": "10"}}}))
    case("tax code found in rates file", script, [f, "--rates", rates] + asof, 0)
    rates2 = work / "rates-flat.json"
    rates2.write_text(json.dumps({"TAX-Q": 5}))
    case("rates file rate differs from the invoice", script, [f, "--rates", rates2] + asof, 1, has=["tax says"])
    head = HEAD + ["tax_code"]
    f2 = write_csv(work / "code-and-rate.csv", invoice("INV-0602", tax_code="TAX-Q"), head)
    case("line rate contradicts rates file", script, [f2, "--rates", rates2] + asof, 1, has=["5% in the rates file"])

    f = write_csv(work / "no-due.csv", invoice("INV-0701", due=""))
    case("no due date and no terms fails", script, [f] + asof, 1, has=["no due date"])
    case("no due date with terms passes", script, [f, "--terms", "30"] + asof, 0, has=["issue + 30 days"])
    f = write_csv(work / "terms-mismatch.csv", invoice("INV-0702", issue="2026-11-01", due="2026-11-20"))
    case("due date not issue + terms warns", script, [f, "--terms", "30"] + asof, 0, has=["WARN"])

    f = write_csv(work / "missing-seller.csv", invoice("INV-0801", seller=""))
    case("missing seller fails", script, [f] + asof, 1, has=["missing seller"])

    rows = invoice("INV-0901", lines=(("1", "10.00"), ("1", "20.00")))
    rows[1]["currency"] = "EUR"
    f = write_csv(work / "mixed-currency.csv", rows)
    case("two currencies in one invoice fail", script, [f] + asof, 1, has=["more than one currency"])

    f = write_csv(work / "overdue.csv", invoice("INV-1001", due="2026-11-15", status="unpaid"))
    case("overdue is listed but passes", script, [f] + asof, 0, has=["overdue on 2026-12-10"])

    f = write_csv(work / "order.csv", invoice("INV-1101", issue="2026-11-10") + invoice("INV-1102", issue="2026-11-02",
                                                                                     due="2026-12-02"))
    case("numbers out of date order warn", script, [f] + asof, 0, has=["numbers do not follow the dates"])

    f = write_csv(work / "unreadable.csv", invoice("INV-1201", unit_price="fifty"))
    case("unreadable amount is not verified", script, [f] + asof, 2, has=["unreadable amount"])

    jdir = work / "json-ok"
    jdir.mkdir()
    lines = [{"qty": 2, "unit_price": "50.00", "line_total": "100.00", "tax_rate": "10%"}]
    base = {"seller": "Example Studio Ltd", "buyer": "North Pier Books", "currency": "USD", "lines": lines,
            "subtotal": "100.00", "tax": "10.00", "total": "110.00", "status": "paid"}
    (jdir / "inv-1.json").write_text(json.dumps(dict(base, invoice_number="B-1", issue_date="2026-11-01",
                                                     due_date="2026-12-01")))
    (jdir / "more.json").write_text(json.dumps([dict(base, invoice_number="B-2", issue_date="2026-11-05",
                                                     due_date="2026-12-05"),
                                                dict(base, invoice_number="B-3", issue_date="2026-11-09",
                                                     due_date="2026-12-09")]))
    case("json folder passes", script, [jdir] + asof, 0, has=["3 invoices", "B-1 to B-3"])

    jbad = work / "json-due"
    jbad.mkdir()
    (jbad / "x.json").write_text(json.dumps(dict(base, invoice_number="C-1", issue_date="2026-11-10",
                                                 due_date="2026-11-01")))
    case("due before issue fails", script, [jbad] + asof, 1, has=["before the issue date"])

    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty] + asof, 2, has=["blocked: no invoices"])
    case("missing path is blocked", script, [work / "nope.csv"] + asof, 2, has=["does not exist"])

    head = ["Ref", "Dated", "Due", "From", "To", "Currency", "Qty", "Price", "Line Total", "Tax Rate", "Subtotal",
            "Tax", "Total", "Status"]
    rows = []
    for r in invoice("Q-1"):
        rows.append(dict(zip(head, [r[h] for h in HEAD])))
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("no number column is blocked", script, [f] + asof, 2, has=["columns seen: Ref", "--map number="])
    case("--map names the column", script, [f, "--map", "number=Ref", "--map", "issue_date=Dated"] + asof, 0)
    case("bad --map is blocked", script, [f, "--map", "invoice=Ref"] + asof, 2, has=["not a canonical name"])

    print(f"\n{RESULTS['run']} cases, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
