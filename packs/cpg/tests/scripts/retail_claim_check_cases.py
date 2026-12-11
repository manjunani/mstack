#!/usr/bin/env python3
"""Run retail-claim-check's script on small made-up product files and compare each exit code with the expected one.

  retail_claim_check_cases.py <path to packs/cpg> <parent folder>

A NEW folder <parent>/cpg-retail-claim-check/ is made (the run refuses if it exists) and filled with product CSV and
JSON files and rule tables built here. Each case prints one line: ok or BAD, the label and the exit code. A case can
also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The script exits 1 when any case is wrong. All products are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["sku", "market", "form", "claims", "fat_g", "sugars_g", "organic_pct", "artificial_additives",
        "added_sugar", "materials"]


def write_csv(path, rows, head=HEAD):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def p(sku, claims, market="EU-EXAMPLE", form="solid", **fields):
    row = dict(sku=sku, market=market, form=form, claims=claims)
    row.update(fields)
    return row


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
    script = (args.pack / "skills" / "retail-claim-check" / "scripts" / "retail_claim_check.py").resolve()
    work = args.parent / "cpg-retail-claim-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "not legal or regulatory advice"])

    f = write_csv(work / "clean.csv", [
        p("A1", "low fat;sugar free", fat_g="2.5", sugars_g="0.2"),
        p("A2", "low fat", form="liquid", fat_g="1.2"),
        p("A3", "organic|natural", organic_pct="97", artificial_additives="No"),
        p("A4", "recyclable", materials="bottle=PET;cap=PP;label=paper"),
        p("A5", "Fat-Free", fat_g="0.4")])
    case("all claims supported pass", script, [f], 0,
         has=["RESULT pass: 7 claim(s)", "verified false", "qualified reviewer"], lacks=["FAIL", "NOT VERIFIED"])

    f = write_csv(work / "lowfat-solid.csv", [p("B1", "low fat", fat_g="4.1")])
    case("low fat solid over limit fails", script, [f], 1, has=["FAIL B1", "EU-EX-LOWFAT", "fat_g 4.1 (rule <= 3)"])

    f = write_csv(work / "lowfat-liquid.csv", [p("B2", "low fat", form="liquid", fat_g="2.0")])
    case("low fat liquid uses the liquid limit", script, [f], 1, has=["fat_g 2.0 (rule <= 1.5)"])

    f = write_csv(work / "lowfat-edge.csv", [p("B3", "low fat", fat_g="3.0")])
    case("value equal to the limit passes", script, [f], 0, has=["PASS B3"])

    f = write_csv(work / "sugarfree.csv", [p("B4", "sugar free", sugars_g="0.6")])
    case("sugar free over 0.5 fails", script, [f], 1, has=["EU-EX-SUGARFREE", "sugars_g 0.6"])

    f = write_csv(work / "lowsugar-liquid.csv", [p("B5", "low sugar", form="liquid", sugars_g="3.1")])
    case("low sugar liquid fails", script, [f], 1, has=["sugars_g 3.1 (rule <= 2.5)"])

    f = write_csv(work / "organic.csv", [p("B6", "organic", organic_pct="90%")])
    case("organic under 95 fails", script, [f], 1, has=["organic_pct 90% (rule >= 95)"])

    f = write_csv(work / "natural.csv", [p("B7", "natural", artificial_additives="yes")])
    case("natural with artificial additives fails", script, [f], 1, has=["EU-EX-NATURAL", "artificial_additives yes"])

    f = write_csv(work / "recyclable.csv", [p("B8", "recyclable", materials="bottle=PET;sleeve=PVC")])
    case("recyclable with PVC sleeve fails", script, [f], 1, has=["sleeve=PVC not in the list"], lacks=["bottle=PET not"])

    f = write_csv(work / "nomaterials.csv", [p("C1", "recyclable")])
    case("recyclable without materials is not verified", script, [f], 2, has=["materials missing"])

    f = write_csv(work / "missing-field.csv", [p("C2", "organic")])
    case("missing field is not verified", script, [f], 2, has=["NOT VERIFIED C2", "organic_pct missing"])

    f = write_csv(work / "unknown-claim.csv", [p("C3", "keto friendly")])
    case("claim with no rule is not verified", script, [f], 2, has=["no rule for 'keto friendly'"])

    f = write_csv(work / "unknown-market.csv", [p("C4", "low fat", market="XX", fat_g="1")])
    case("market not in table is not verified", script, [f], 2, has=["market XX is not in the rule table"])

    f = write_csv(work / "no-form.csv", [p("C5", "low fat", form="", fat_g="1")])
    case("form missing where rule needs it", script, [f], 2, has=["form missing"])

    f = write_csv(work / "bad-number.csv", [p("C6", "low fat", fat_g="about two")])
    case("unreadable number is not verified", script, [f], 2, has=["is not a number"])

    f = write_csv(work / "nan-number.csv", [p("C6b", "low fat", fat_g="NaN"), p("C6c", "low fat", fat_g="inf")])
    case("NaN or inf value is not verified, no crash", script, [f], 2, has=["NOT VERIFIED C6b", "NOT VERIFIED C6c"],
         lacks=["Traceback", "PASS"])

    f = write_csv(work / "no-market.csv", [p("C7", "low fat", market="", fat_g="1")])
    case("no market and no --market", script, [f], 2, has=["no market on the row"])
    case("--market fills the market", script, [f, "--market", "EU-EXAMPLE"], 0, has=["PASS C7"])

    f = write_csv(work / "mixed.csv", [p("D1", "low fat", fat_g="5"), p("D2", "organic")])
    case("fail beats not verified", script, [f], 1, has=["RESULT fail: 1 claim(s)", "1 not verified"])

    f = write_csv(work / "demo.csv", [p("D3", "natural", market="DEMO", artificial_additives="no", added_sugar="yes"),
                                      p("D4", "low fat", market="DEMO", fat_g="2.5")])
    case("second market applies its own rules", script, [f], 1, has=["DEMO-NATURAL", "added_sugar yes", "DEMO-LOWFAT"])

    f = write_csv(work / "noclaims.csv", [p("E1", "", fat_g="1")])
    case("no claims is a pass with reason", script, [f], 0, has=["RESULT pass: no claims to check"])

    j = work / "products.json"
    j.write_text(json.dumps({"products": [
        {"sku": "J1", "market": "EU-EXAMPLE", "form": "solid", "claims": ["low fat", "recyclable"], "fat_g": 1.5,
         "materials": {"tray": "PET", "film": "PVC"}}]}))
    case("JSON input with dict materials", script, [j], 1, has=["PASS J1", "film=PVC not in the list"])

    rules = work / "my-rules.json"
    rules.write_text(json.dumps({"markets": {"MINE": {"claims": {"low salt": {"id": "MINE-SALT", "conditions": [
        {"field": "salt_g", "op": "<=", "value": "0.3", "source": "user", "checked": "2026-12-10", "verified": True}]}}}}}))
    f = write_csv(work / "salt.csv", [{"sku": "F1", "market": "MINE", "claims": "low salt", "salt_g": "0.25"}],
                  head=["sku", "market", "claims", "salt_g"])
    case("user rule table, verified rules", script, [f, "--rules", rules], 0, has=["MINE-SALT"], lacks=["verified false"])

    case("missing products file is blocked", script, [work / "nope.csv"], 2, has=["blocked: no products file"])
    f = write_csv(work / "empty.csv", [])
    case("empty file is blocked", script, [f], 2, has=["blocked: no products"])
    f = write_csv(work / "noclaimcol.csv", [{"sku": "G1", "fat_g": "1"}], head=["sku", "fat_g"])
    case("no claims column is blocked", script, [f], 2, has=["blocked: no claims column", "fat_g"])
    bad = work / "bad-rules.json"
    bad.write_text("{not json")
    case("bad rule table is blocked", script, [work / "clean.csv", "--rules", bad], 2, has=["blocked: cannot read the rule table"])

    out = work / "report.json"
    case("--out writes a new report", script, [work / "lowfat-solid.csv", "--out", out], 1, has=["report written"])
    ok = out.exists() and json.loads(out.read_text())["claims"][0]["state"] == "fail"
    RESULTS["run"] += 1
    if not ok:
        RESULTS["wrong"] += 1
    print(f"{'ok ' if ok else 'BAD'} report file holds the fail state")
    case("--out refuses to overwrite", script, [work / "lowfat-solid.csv", "--out", out], 2, has=["exists"])

    before = (work / "clean.csv").read_bytes()
    case("input untouched after run", script, [work / "clean.csv"], 0)
    same = (work / "clean.csv").read_bytes() == before
    RESULTS["run"] += 1
    if not same:
        RESULTS["wrong"] += 1
    print(f"{'ok ' if same else 'BAD'} input file unchanged")

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
