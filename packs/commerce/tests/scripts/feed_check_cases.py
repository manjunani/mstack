#!/usr/bin/env python3
"""Run feed-check's script on small made-up product feeds and compare each exit code with the expected one.

  feed_check_cases.py <path to packs/commerce> <parent folder>

A NEW folder <parent>/commerce-feed-check/ is made (the run refuses if it exists) and filled with CSV, TSV and
XML feeds built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The script exits 1 when any case is wrong. All shops, products and numbers are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["id", "title", "description", "link", "image_link", "availability", "price", "brand", "gtin", "condition"]


def gtin(base):
    total = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(base)))
    return base + str((10 - total % 10) % 10)


def product(n, **over):
    row = dict(id=f"SKU-{n:03d}", title=f"Test Product {n}", description="A made-up product for tests.",
               link=f"https://shop.example.com/p/{n}", image_link=f"https://cdn.example.com/{n}.jpg",
               availability="in_stock", price="10.00 USD", brand="Example Brand",
               gtin=gtin(f"2000000{n:05d}"), condition="new")
    row.update(over)
    return row


def write_csv(path, rows, head=HEAD, delim=","):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore", delimiter=delim)
        w.writeheader()
        w.writerows(rows)
    return path


def write_xml(path, rows, atom=False):
    if atom:
        out = ['<?xml version="1.0"?>', '<feed xmlns="http://www.w3.org/2005/Atom" '
               'xmlns:g="http://base.google.com/ns/1.0">']
        for r in rows:
            out.append("<entry>")
            for k, v in r.items():
                out.append(f'<link href="{v}"/>' if k == "link" else f"<g:{k}>{v}</g:{k}>")
            out.append("</entry>")
        out.append("</feed>")
    else:
        out = ['<?xml version="1.0"?>', '<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>',
               "<title>Test shop</title>"]
        for r in rows:
            out.append("<item>" + "".join(f"<g:{k}>{v}</g:{k}>" for k, v in r.items()) + "</item>")
        out.append("</channel></rss>")
    path.write_text("\n".join(out))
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
    script = (args.pack / "skills" / "feed-check" / "scripts" / "feed_check.py").resolve()
    work = args.parent / "commerce-feed-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    g = ["--channel", "google"]

    case("help", script, ["--help"], 0, has=["Exit codes"])

    clean = [product(n) for n in range(1, 5)]
    f = write_csv(work / "clean.csv", clean)
    before = f.read_bytes()
    case("clean google csv passes", script, [f] + g, 0, has=["RESULT pass", "4 of 4", "NOT verified in the primary"])
    case("input file unchanged", script, [f] + g, 0, lacks=["FAIL"])
    if f.read_bytes() != before:
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD the feed file was changed")

    f = write_csv(work / "missing.csv", [product(1), product(2, description="")])
    case("empty required field fails", script, [f] + g, 1, has=["SKU-002", "description: required field"],
         lacks=["FAIL SKU-001"])

    head = [h for h in HEAD if h != "image_link"]
    f = write_csv(work / "no-image-col.csv", [product(1)], head)
    case("missing required column fails", script, [f] + g, 1, has=["columns missing for required fields: image_link"])

    f = write_csv(work / "price.csv", [product(1, price="19.99"), product(2, price="19,99 EUR"),
                                       product(3, price="0.00 USD")])
    case("price formats fail", script, [f] + g, 1,
         has=["'19.99' has no currency code", "'19,99 EUR' is not", "not above zero"])

    f = write_csv(work / "ccy.csv", [product(1), product(2, price="10.00 EUR")])
    case("--currency mismatch fails", script, [f] + g + ["--currency", "USD"], 1, has=["currency EUR, expected USD"])

    f = write_csv(work / "sale.csv", [product(1, sale_price="12.00 USD"), product(2, sale_price="8.00 EUR")],
                  HEAD + ["sale_price"])
    case("sale price not below / other currency fails", script, [f] + g, 1,
         has=["12.00 is not below the price 10.00", "currency EUR differs"])

    f = write_csv(work / "avail.csv", [product(1, availability="In Stock"), product(2, availability="IN_STOCK")])
    case("google availability value fails, case ignored", script, [f] + g, 1,
         has=["'In Stock' is not one of"], lacks=["'IN_STOCK'"])

    f = write_csv(work / "cond.csv", [product(1, condition="mint")])
    case("condition value fails", script, [f] + g, 1, has=["'mint' is not one of"])

    bad = gtin("200000000099")
    bad = bad[:-1] + str((int(bad[-1]) + 1) % 10)
    f = write_csv(work / "gtin.csv", [product(1, gtin=bad), product(2, gtin="12345"), product(3, gtin=gtin("1234567"))])
    case("gtin check digit and length fail", script, [f] + g, 1,
         has=["wrong check digit", "'12345': not 8, 12, 13 or 14 digits"], lacks=["SKU-003"])

    f = write_csv(work / "urls.csv", [product(1, image_link="images/a.jpg"), product(2, link="https://shop.example.com/a b"),
                                      product(3, link="ftp://shop.example.com/x")])
    case("relative, spaced and non-http URLs fail", script, [f] + g, 1,
         has=["SKU-001", "SKU-002", "SKU-003", "image_link", "link"])

    f = write_csv(work / "long.csv", [product(1, title="x" * 151), product(2, title="y" * 150)])
    case("title over 150 fails for google", script, [f] + g, 1, has=["151 characters, limit 150"], lacks=["SKU-002"])
    case("same title fits meta's limit", script, [write_csv(work / "long-meta.csv", [product(1, title="x" * 151,
         availability="in stock")])] + ["--channel", "meta"], 0)

    f = write_csv(work / "dup.csv", [product(1), product(2, id="SKU-001")])
    case("duplicate id fails", script, [f] + g, 1, has=["id 'SKU-001' is used 2 times"])

    f = write_csv(work / "nobrand.csv", [product(1, brand="")])
    case("missing recommended brand is a warning for google", script, [f] + g, 0, has=["WARN", "brand"])
    case("missing brand fails for meta", script, [f, "--channel", "meta"], 1, has=["brand: required field"])

    f = write_csv(work / "ccy-unknown.csv", [product(1, price="10.00 XQZ")])
    case("unknown currency code is not verified", script, [f] + g, 2, has=["RESULT not verified", "XQZ"])

    f = write_csv(work / "meta.tsv", [product(n, availability="in stock") for n in (1, 2)], delim="\t")
    case("tsv for meta passes", script, [f, "--channel", "meta"], 0, has=["2 items"])

    rows = [{k: v for k, v in product(n, availability="in stock").items()} for n in (1, 2)]
    f = write_xml(work / "rss.xml", rows)
    case("rss xml with g: namespace passes", script, [f, "--channel", "meta"], 0, has=["2 items"])
    rows[1]["title"] = "z" * 201
    f = write_xml(work / "rss-long.xml", rows)
    case("rss xml title over meta limit fails", script, [f, "--channel", "meta"], 1, has=["201 characters, limit 200"])
    f = write_xml(work / "atom.xml", [product(1)], atom=True)
    case("atom entry with link href passes", script, [f] + g, 0)

    f = write_csv(work / "mp.csv", [product(1, title="t" * 81), product(2, gtin="")])
    case("example marketplace set: title 80 and gtin required", script, [f, "--channel", "marketplace"], 1,
         has=["81 characters, limit 80", "gtin: required field"])

    rules = work / "my-rules.json"
    rules.write_text(json.dumps({"label": "test shop rules", "checked": "2026-12-10", "verified": False,
                                 "required": {"value": ["id", "price", "colour"]}, "max_length": {"value": {}},
                                 "availability": {"value": []}, "condition": {"value": []}}))
    f = write_csv(work / "custom.csv", [product(1)])
    case("custom rules file applies", script, [f, "--rules", rules], 1, has=["custom (test shop rules)", "colour"])

    bad_rules = work / "bad-rules.json"
    bad_rules.write_text("[1, 2]")
    case("rules file that is not an object is blocked", script, [f, "--rules", bad_rules], 2,
         has=["blocked:", "not a JSON object"])
    bad_rules.write_text(json.dumps({"required": "id"}))
    case("rules file with a non-list field is blocked", script, [f, "--rules", bad_rules], 2,
         has=["required must be a list"])

    head = ["ID", "Title", "Description", "Link", "Image URL", "Availability", "Price", "Brand", "GTIN", "Condition"]
    rows = [dict(zip(head, [product(1)[h] for h in HEAD]))]
    f = write_csv(work / "odd.csv", rows, head)
    case("unmapped image column fails as missing", script, [f] + g, 1, has=["image_link"])
    case("--map names the column", script, [f, "--map", "image_link=Image URL"] + g, 0)
    case("--map to a missing column is blocked", script, [f, "--map", "image_link=Picture"] + g, 2,
         has=["no column named 'Picture'"])

    case("no channel is blocked", script, [work / "clean.csv"], 2, has=["blocked: say which channel"])
    case("unknown channel is blocked", script, [work / "clean.csv", "--channel", "amazon"], 2, has=["unknown channel"])
    case("missing file is blocked", script, [work / "nope.csv"] + g, 2, has=["does not exist"])
    f = write_csv(work / "empty.csv", [])
    case("header only is blocked", script, [f] + g, 2, has=["blocked: no items"])
    (work / "broken.xml").write_text("<rss><channel><item><g:id>1</item></rss>")
    case("broken xml is blocked", script, [work / "broken.xml"] + g, 2, has=["does not parse"])
    (work / "entity.xml").write_text('<?xml version="1.0"?><!DOCTYPE r [<!ENTITY a "x">]><rss><item><id>&a;</id></item></rss>')
    case("xml with entities is blocked", script, [work / "entity.xml"] + g, 2, has=["DOCTYPE"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
