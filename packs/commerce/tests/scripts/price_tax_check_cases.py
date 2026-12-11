#!/usr/bin/env python3
"""Run price-tax-check's script on small made-up order exports and compare each exit code with the expected one.

  price_tax_check_cases.py <path to packs/commerce> <parent folder>

A NEW folder <parent>/commerce-price-tax-check/ is made (the run refuses if it exists) and filled with CSV and
JSON orders and rules files built here. Each case prints one line: ok or BAD, the label and the exit code. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The last line printed is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All shops, SKUs, codes, rates and amounts are made up. No network.
"""
import argparse
import csv
import hashlib
import json
import pathlib
import subprocess
import sys
from decimal import Decimal as D, ROUND_HALF_UP

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["order_id", "currency", "region", "sku", "qty", "unit_price", "line_discount", "line_total", "tax_class",
        "subtotal", "discount_code", "order_discount", "shipping_method", "shipping", "tax_total", "total"]
RATES = {"standard": D("10"), "reduced": D("5"), "zero": D("0")}
RULES = {
    "prices_include_tax": {"value": False, "source": "made-up", "checked": "2026-12-10", "verified": False},
    "tax_rounding": {"value": "line", "source": "made-up", "checked": "2026-12-10", "verified": False},
    "discount_before_tax": {"value": True, "source": "made-up", "checked": "2026-12-10", "verified": False},
    "tax_on_shipping": {"value": False, "source": "made-up", "checked": "2026-12-10", "verified": False},
    "tax_rates": {"value": {"standard": "10", "reduced": "5", "zero": "0"}, "source": "made-up"},
    "region_tax_rates": {"value": {"REGION-B": {"standard": "8"}}, "source": "made-up"},
    "shipping": {"value": {"STANDARD": {"price": "5.00", "free_over": "50.00"}, "EXPRESS": {"price": "15.00"}}},
    "discount_codes": {"value": {"SAVE10": {"percent": "10", "min_subtotal": "40.00"}, "FIVEOFF": {"amount": "5.00"}}},
}


def q(d):
    return d.quantize(D("0.01"), ROUND_HALF_UP)


def order(oid, lines=(("MUG", "2", "10.00", "0", "standard"),), code="", disc="0.00", method="STANDARD", ship=None,
          currency="USD", region="", **over):
    """Rows of one correct order under RULES (prices before tax, tax per line, discount before tax, shipping untaxed).
    Each line is (sku, qty, unit_price, line_discount, tax_class). Keyword arguments override a column on every row."""
    totals = [q(D(qt) * D(p)) - D(ld) for _, qt, p, ld, _ in lines]
    sub = sum(totals)
    disc = D(disc)
    if ship is None:
        ship = D("0.00") if sub - disc >= D("50") else D("5.00")
    ship = D(ship)
    tax = sum(q((t - (disc * t / sub if sub else 0)) * RATES.get(c, D(0)) / 100) for t, (_, _, _, _, c) in zip(totals, lines))
    rows = []
    for t, (sku, qt, p, ld, c) in zip(totals, lines):
        row = dict(order_id=oid, currency=currency, region=region, sku=sku, qty=qt, unit_price=p, line_discount=ld,
                   line_total=str(t), tax_class=c, subtotal=str(sub), discount_code=code, order_discount=str(disc),
                   shipping_method=method, shipping=str(ship), tax_total=str(tax), total=str(sub - disc + ship + tax))
        row.update(over)
        rows.append(row)
    return rows


def write_csv(path, rows, head=HEAD):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def write_rules(path, **changes):
    data = json.loads(json.dumps(RULES))
    for k, v in changes.items():
        if v is None:
            data.pop(k, None)
        else:
            data[k] = {"value": v, "source": "made-up"}
    path.write_text(json.dumps(data, indent=1))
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
    script = (args.pack / "skills" / "price-tax-check" / "scripts" / "price_tax_check.py").resolve()
    work = args.parent / "commerce-price-tax-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    rules = write_rules(work / "rules.json")
    R = ["--rules", rules]

    case("help", script, ["--help"], 0, has=["Exit codes", "tax_rounding"])

    clean = (order("ORD-1", lines=(("MUG", "2", "20.00", "0", "standard"),)) +
             order("ORD-2", lines=(("TEA", "1", "30.00", "0", "standard"), ("COASTER", "1", "15.00", "5.00", "reduced")),
                   code="FIVEOFF", disc="5.00") +
             order("ORD-3", lines=(("MUG", "4", "20.00", "0", "standard"),), code="SAVE10", disc="8.00") +
             order("ORD-4", lines=(("BOOK", "1", "12.00", "0", "zero"),), method="EXPRESS", ship="15.00") +
             order("ORD-5", lines=(("MUG", "1", "20.00", "0", "standard"),), region="REGION-B", tax_total="1.60",
                   total="26.60"))
    f = write_csv(work / "clean.csv", clean)
    before = hashlib.sha256(f.read_bytes()).hexdigest()
    case("clean orders pass", script, [f] + R, 0, has=["5 of 5", "RESULT pass"], lacks=["FAIL"])
    case("input file unchanged after a run", script, [f] + R, 0)
    if hashlib.sha256(f.read_bytes()).hexdigest() != before:
        RESULTS["wrong"] += 1
        print("BAD the script changed its input file")

    f = write_csv(work / "line.csv", order("ORD-10", line_total="30.00", subtotal="30.00", tax_total="3.00",
                                           total="38.00"))
    case("wrong line maths fails", script, [f] + R, 1, has=["2 x 10.00 = 20.00, but the line says 30.00"])

    f = write_csv(work / "ldisc.csv", order("ORD-11", line_discount="25.00"))
    case("line discount above the line fails", script, [f] + R, 1, has=["is more than the line 20.00"])
    f = write_csv(work / "ldisc-neg.csv", order("ORD-12", lines=(("MUG", "2", "10.00", "-2.00", "standard"),)))
    case("negative line discount fails", script, [f] + R, 1, has=["is negative"])

    f = write_csv(work / "sub.csv", order("ORD-13", subtotal="25.00", total="32.00"))
    case("wrong subtotal fails", script, [f] + R, 1, has=["subtotal says 25.00, the lines add up to 20.00"])

    f = write_csv(work / "code.csv", order("ORD-14", lines=(("MUG", "4", "20.00", "0", "standard"),), code="SAVE10",
                                           disc="10.00"))
    case("wrong coupon amount fails", script, [f] + R, 1, has=["SAVE10 gives 8.00", "took off 10.00"])
    f = write_csv(work / "min.csv", order("ORD-15", lines=(("MUG", "1", "30.00", "0", "standard"),), code="SAVE10",
                                          disc="3.00"))
    case("coupon below its minimum fails", script, [f] + R, 1, has=["needs a subtotal of 40.00"])
    f = write_csv(work / "over.csv", order("ORD-16", lines=(("MUG", "1", "4.00", "0", "zero"),), code="FIVEOFF",
                                           disc="5.00"))
    case("order discount above subtotal fails", script, [f] + R, 1, has=["more than the subtotal 4.00"])

    f = write_csv(work / "ship-free.csv", order("ORD-17", lines=(("MUG", "3", "20.00", "0", "standard"),), ship="5.00"))
    case("shipping charged above free amount fails", script, [f] + R, 1, has=["shipping charged 5.00, expected 0"])
    f = write_csv(work / "ship-price.csv", order("ORD-18", ship="7.00"))
    case("wrong shipping price fails", script, [f] + R, 1, has=["shipping charged 7.00, expected 5.00"])
    # 52.00 - 5.00 = 47.00: charged after the discount, free before it
    rows = order("ORD-19", lines=(("MUG", "1", "52.00", "0", "standard"),), code="FIVEOFF", disc="5.00", ship="5.00")
    f = write_csv(work / "basis.csv", rows)
    case("free shipping judged after the discount", script, [f] + R, 0)
    r2 = write_rules(work / "rules-before.json", free_shipping_basis="before_order_discount")
    case("free shipping judged before the discount", script, [f, "--rules", r2], 1, has=["expected 0"])

    f = write_csv(work / "tax.csv", order("ORD-20", tax_total="3.00", total="28.00"))
    case("wrong tax fails", script, [f] + R, 1, has=["tax says 3.00, rounding each line gives 2.00"])

    seeds = tuple((f"SEED-{c}", "1", "1.05", "0", "reduced") for c in "ABC")
    f = write_csv(work / "round.csv", order("ORD-21", lines=seeds, method="STANDARD", tax_total="0.16", total="8.31"))
    case("tax rounded on the order when rules say per line fails", script, [f] + R, 1,
         has=["rounded once on the order; the rules say per line"])
    r3 = write_rules(work / "rules-either.json", tax_rounding="either")
    case("rounding either accepts the order rounding", script, [f, "--rules", r3], 0, has=["matches rounding once on the order"])
    r4 = write_rules(work / "rules-order.json", tax_rounding="order")
    f2 = write_csv(work / "round-line.csv", order("ORD-22", lines=seeds))
    case("per-line tax when rules say per order fails", script, [f2, "--rules", r4], 1,
         has=["the rules say once on the order"])

    f = write_csv(work / "total.csv", order("ORD-23", total="99.00"))
    case("wrong total fails", script, [f] + R, 1, has=["total says 99.00"])
    f = write_csv(work / "neg.csv", order("ORD-24", lines=(("MUG", "1", "4.00", "0", "zero"),), code="FIVEOFF",
                                          disc="5.00", ship="0.00", total="-1.00"))
    case("negative total fails", script, [f] + R, 1, has=["total -1.00 is negative"])

    f = write_csv(work / "decimals.csv", order("ORD-25", lines=(("MUG", "1", "10.005", "0", "zero"),),
                                               line_total="10.005"))
    case("too many decimals fails", script, [f] + R, 1, has=["has more decimals than USD uses (2)"])
    rows = order("ORD-26", lines=(("FAN", "1", "1000", "0", "zero"),), currency="JPY", ship="0", subtotal="1000",
                 line_total="1000", tax_total="0", total="1000.5")
    f = write_csv(work / "jpy.csv", rows)
    case("JPY amount with decimals fails", script, [f] + R, 1, has=["JPY uses (0)"])
    rows = order("ORD-27", lines=(("MUG", "1", "20.00", "0", "standard"), ("TEA", "1", "20.00", "0", "standard")))
    rows[1]["currency"] = "EUR"
    f = write_csv(work / "mixed.csv", rows)
    case("two currencies in one order fails", script, [f] + R, 1, has=["more than one currency: EUR, USD"])

    r5 = write_rules(work / "rules-incl.json", prices_include_tax=True)
    rows = order("ORD-28", lines=(("MUG", "1", "55.00", "0", "standard"),), tax_total="5.00", total="55.00")
    f = write_csv(work / "incl.csv", rows)
    case("tax-inclusive prices pass", script, [f, "--rules", r5], 0)
    case("tax-inclusive read as exclusive fails", script, [f] + R, 1, has=["tax says 5.00"])

    r6 = write_rules(work / "rules-shiptax.json", tax_on_shipping=True, shipping_tax_class="standard")
    rows = order("ORD-29", tax_total="2.50", total="27.50")
    f = write_csv(work / "shiptax.csv", rows)
    case("tax on shipping counted", script, [f, "--rules", r6], 0)
    case("shipping tax missing fails", script, [f] + R, 1, has=["tax says 2.50"])

    f = write_csv(work / "region.csv", order("ORD-30", region="REGION-B"))
    case("region rate overrides the class rate", script, [f] + R, 1, has=["rounding each line gives 1.60"])

    f = write_csv(work / "class.csv", order("ORD-31", lines=(("WATCH", "1", "25.00", "0", "luxury"),),
                                            tax_total="2.50", total="32.50"))
    case("unknown tax class is not verified", script, [f] + R, 2, has=["tax class 'luxury' has no rate"])
    f = write_csv(work / "unknown-code.csv", order("ORD-32", lines=(("MUG", "3", "20.00", "0", "standard"),),
                                                   code="VIP50", disc="6.00"))
    case("unknown discount code is not verified", script, [f] + R, 2, has=["VIP50 is not in"])
    f = write_csv(work / "nocode.csv", order("ORD-33", lines=(("MUG", "3", "20.00", "0", "standard"),), disc="6.00"))
    case("discount without a code is not verified", script, [f] + R, 2, has=["has no discount code"])
    f = write_csv(work / "method.csv", order("ORD-34", method="DRONE", ship="9.00"))
    case("unknown shipping method is not verified", script, [f] + R, 2, has=["DRONE is not in the rules"])
    r7 = write_rules(work / "rules-noship.json", shipping=None)
    f = write_csv(work / "noshiprule.csv", order("ORD-35"))
    case("shipping without rules is not verified", script, [f, "--rules", r7], 2, has=["no shipping rules given"])
    f = write_csv(work / "unreadable.csv", order("ORD-36", unit_price="ten"))
    case("unreadable amount is not verified", script, [f] + R, 2, has=["unreadable amount ten"])

    head = ["order_id", "currency", "qty", "unit_price", "line_total", "tax_rate", "subtotal", "tax_total", "total"]
    rows = [dict(order_id="ORD-40", currency="USD", qty="2", unit_price="10.00", line_total="20.00", tax_rate="10%",
                 subtotal="20.00", tax_total="2.00", total="22.00")]
    f = write_csv(work / "norules.csv", rows, head)
    case("no rules file, rate on each line, passes", script, [f], 0, has=["only the rate written on each line"])

    jfile = work / "orders.json"
    base = {"currency": "USD", "subtotal": "20.00", "shipping_method": "STANDARD", "shipping": "5.00",
            "tax_total": "2.00", "total": "27.00",
            "lines": [{"sku": "MUG", "qty": 2, "unit_price": "10.00", "line_total": "20.00", "tax_class": "standard"}]}
    jfile.write_text(json.dumps({"orders": [dict(base, order_id="J-1"), dict(base, order_id="J-2")]}))
    case("json file of orders passes", script, [jfile] + R, 0, has=["2 orders"])
    jdir = work / "json-folder"
    jdir.mkdir()
    (jdir / "a.json").write_text(json.dumps(dict(base, order_id="J-3", total="30.00")))
    case("json folder with a wrong total fails", script, [jdir] + R, 1, has=["J-3: total says 30.00"])

    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty] + R, 2, has=["blocked: no orders"])
    case("missing path is blocked", script, [work / "nope.csv"] + R, 2, has=["does not exist"])
    rows = [{("Ref" if k == "order_id" else k): v for k, v in r.items()} for r in order("ORD-50")]
    f = write_csv(work / "odd.csv", rows, ["Ref"] + HEAD[1:])
    case("no order id column is blocked", script, [f] + R, 2, has=["columns seen: Ref", "--map order_id="])
    case("--map names the column", script, [f, "--map", "order_id=Ref"] + R, 0)
    case("bad --map is blocked", script, [f, "--map", "order=Ref"] + R, 2, has=["not a canonical name"])
    bad_rules = work / "bad-rules.json"
    bad_rules.write_text("{not json")
    case("unreadable rules file is blocked", script, [f, "--rules", bad_rules], 2, has=["cannot read the rules file"])
    r8 = write_rules(work / "rules-badround.json", tax_rounding="sometimes")
    case("unknown tax_rounding is blocked", script, [f, "--rules", r8], 2, has=["tax_rounding is 'sometimes'"])
    f = write_csv(work / "flagwords.csv", order("ORD-60"))
    r9 = write_rules(work / "rules-flagwords.json", prices_include_tax="false", discount_before_tax="yes")
    case("yes/no rules written as words are read as words", script, [f, "--rules", r9], 0,
         has=["prices exclude tax"])
    r10 = write_rules(work / "rules-badflag.json", tax_on_shipping="sometimes")
    case("unclear yes/no rule is blocked", script, [f, "--rules", r10], 2, has=["tax_on_shipping is 'sometimes'"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
