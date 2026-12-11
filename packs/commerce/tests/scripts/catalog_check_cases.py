#!/usr/bin/env python3
"""Run catalog-check's script on small made-up catalogs and compare each exit code with the expected one.

  catalog_check_cases.py <path to packs/commerce> <parent folder>

A NEW folder <parent>/commerce-catalog-check/ is made (the run refuses if it exists) and filled with CSV and JSON
catalogs built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require
text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code.
The script exits 1 when any case is wrong. All products are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["sku", "parent_sku", "title", "price", "image_url", "stock", "category", "size", "color"]
IMG = "https://cdn.example.com/img/"


def product(sku, title=None, price="10.00", image=None, stock="5", category="Goods", parent="", size="", color=""):
    return dict(sku=sku, parent_sku=parent, title=title if title is not None else f"Item {sku}", price=price,
                image_url=image if image is not None else f"{IMG}{sku.lower()}.jpg", stock=stock,
                category=category, size=size, color=color)


def clean_rows():
    return [product("A-1"), product("A-2"), product("A-3", stock="0"),
            product("TEE", title="Tee", price="", stock=""),
            product("TEE-S", title="", image="", category="", parent="TEE", size="S", color="Red"),
            product("TEE-M", title="", image="", category="", parent="TEE", size="M", color="Red")]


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
    script = (args.pack / "skills" / "catalog-check" / "scripts" / "catalog_check.py").resolve()
    work = args.parent / "commerce-catalog-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes"])

    f = write_csv(work / "clean.csv", clean_rows())
    case("clean catalog passes", script, [f], 0,
         has=["RESULT pass", "variants: 2 under 1 parents", "out of stock: A-3", "not fetched"], lacks=["FAIL"])

    for field, col, kw in [("title", "title", {"title": ""}), ("price", "price", {"price": ""}),
                           ("image", "image", {"image": ""}), ("stock", "stock", {"stock": ""}),
                           ("category", "category", {"category": ""})]:
        rows = clean_rows() + [product("Z-9", **kw)]
        f = write_csv(work / f"no-{field}.csv", rows)
        case(f"empty {field} fails", script, [f], 1, has=[f"(Z-9): {col} is empty"])

    rows = clean_rows() + [product("A-2", title="Other thing")]
    f = write_csv(work / "dup-sku.csv", rows)
    case("duplicate SKU fails", script, [f], 1, has=["SKU A-2: duplicate"])

    rows = clean_rows() + [product("", title="Nameless")]
    f = write_csv(work / "no-sku.csv", rows)
    case("row without SKU fails", script, [f], 1, has=["no SKU"])

    rows = clean_rows() + [product("B-1", title="Item A-1")]
    f = write_csv(work / "dup-title.csv", rows)
    case("duplicate title fails", script, [f], 1, has=["title 'Item A-1': duplicate"])

    rows = clean_rows() + [product("B-2", title="  item   a-1 ")]
    f = write_csv(work / "dup-title-case.csv", rows)
    case("duplicate title ignores case and spaces", script, [f], 1, has=["duplicate across products"])

    for label, price, text in [("text price", "ten", "is not a plain number"), ("negative price", "-5.00", "below zero"),
                               ("zero price", "0.00", "price is 0"), ("three decimals", "9.999", "more than 2 decimals"),
                               ("comma price", "1,299.00", "is not a plain number"),
                               ("letters before price", "abc12", "is not a plain number"),
                               ("letters after price", "5abc", "is not a plain number")]:
        f = write_csv(work / f"price-{label.replace(' ', '-')}.csv", clean_rows() + [product("P-1", price=price)])
        case(f"{label} fails", script, [f], 1, has=[text])
    f = write_csv(work / "price-zero-ok.csv", clean_rows() + [product("P-2", price="0")])
    case("--allow-zero-price accepts 0", script, [f, "--allow-zero-price"], 0)
    f = write_csv(work / "price-symbol.csv", clean_rows() + [product("P-3", price="$19.99"), product("P-4", price="19.99 USD")])
    case("currency sign and code accepted", script, [f], 0)
    f = write_csv(work / "price-jpy.csv", clean_rows() + [product("P-5", price="1500.50")])
    case("--decimals 0 fails a cent value", script, [f, "--decimals", "0"], 1, has=["more than 0 decimals"])

    for label, stock, text in [("negative stock", "-2", "below zero"), ("fractional stock", "2.5", "not a whole number"),
                               ("text stock", "lots", "not a whole number")]:
        f = write_csv(work / f"stock-{label.replace(' ', '-')}.csv", clean_rows() + [product("S-1", stock=stock)])
        case(f"{label} fails", script, [f], 1, has=[text])

    rows = clean_rows() + [product("TEE-M2", title="", image="", category="", parent="TEE", size="M", color="red")]
    f = write_csv(work / "same-options.csv", rows)
    case("two variants with same options fail", script, [f], 1, has=["have the same options", "size=m"])

    rows = clean_rows() + [product("TEE-X", title="", image="", category="", parent="TEE")]
    f = write_csv(work / "no-options.csv", rows)
    case("variant without option values fails", script, [f], 1, has=["(TEE-X): variant of 'TEE' has no option values"])

    rows = clean_rows() + [product("SOCK-L", title="Socks", parent="SOCKS", size="L")]
    f = write_csv(work / "orphan.csv", rows)
    case("orphan variant fails", script, [f], 1, has=["parent 'SOCKS' is not a product"])

    rows = clean_rows() + [product("CAP-S", title="Cap", parent="CAP", size="S"),
                           product("CAP-L", title="Cap", parent="CAP", size="L")]
    f = write_csv(work / "group-id.csv", rows)
    case("variants sharing a group id pass", script, [f], 0, lacks=["FAIL"])

    head = ["sku", "parent_sku", "title", "price", "image_url", "stock", "category"]
    f = write_csv(work / "variants-no-options.csv", clean_rows(), head)
    case("variants with no option columns not verified", script, [f], 2,
         has=["RESULT not verified", "options were not compared"])
    rows = [dict(r, Shade=r["color"], Fit=r["size"]) for r in clean_rows()]
    f = write_csv(work / "named-options.csv", rows, head + ["Shade", "Fit"])
    case("--option names the option columns", script, [f, "--option", "Shade", "--option", "Fit"], 0)
    case("--option that is not a column is blocked", script, [f, "--option", "Gloss"], 2, has=["blocked: --option"])

    rows = clean_rows() + [product("W-1", image="see drive folder")]
    f = write_csv(work / "odd-image.csv", rows)
    case("odd image value is a warning only", script, [f], 0, has=["WARN", "neither an http(s) URL"])

    jf = work / "products.json"
    jf.write_text(json.dumps({"products": [
        {"sku": "J-1", "title": "Jar", "price": "4.00", "image": IMG + "jar.png", "stock": 3, "category": "Home"},
        {"sku": "J-2", "title": "Lid", "price": 1.5, "images": [{"src": IMG + "lid.png"}], "stock": 0, "category": "Home"},
        {"sku": "J-3", "parent": "J-1", "price": "4.00", "stock": 2, "options": {"size": "L"}}]}))
    case("json catalog passes", script, [jf], 0, has=["checked 3 items", "out of stock: J-2"])
    jb = work / "bad.json"
    jb.write_text(json.dumps([{"sku": "J-1", "title": "Jar", "price": "x", "image": IMG + "jar.png", "stock": 1,
                               "category": "Home"}]))
    case("json bad price fails", script, [jb], 1, has=["item 1 (J-1): price"])

    head = ["Item code", "Name", "Cost", "Picture", "Qty on hand", "Dept"]
    rows = [dict(zip(head, ["K-1", "Kettle", "30.00", IMG + "k.jpg", "4", "Kitchen"]))]
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("unmapped columns are blocked", script, [f], 2, has=["columns seen: Item code", '--map price="<header>"'])
    case("--map names the columns", script,
         [f, "--map", "sku=Item code", "--map", "price=Cost", "--map", "stock=Qty on hand", "--map", "category=Dept"], 0)
    case("bad --map is blocked", script, [f, "--map", "code=Item code"], 2, has=["not a canonical name"])

    f = write_csv(work / "empty.csv", [])
    case("empty catalog is blocked", script, [f], 2, has=["blocked: no products"])
    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])

    f = work / "clean.csv"
    rep = work / "report.json"
    case("--json-out writes a new report", script, [f, "--json-out", rep], 0, has=["report written"])
    case("--json-out refuses to overwrite", script, [f, "--json-out", rep], 2, has=["never written over"])
    src_before = (work / "dup-sku.csv").read_bytes()
    case("input left unchanged", script, [work / "dup-sku.csv"], 1)
    if (work / "dup-sku.csv").read_bytes() != src_before:
        RESULTS["wrong"] += 1
        print("BAD input file was changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
