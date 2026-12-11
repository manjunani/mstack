#!/usr/bin/env python3
"""Run nutrition-label-check's script on small made-up nutrition labels and compare each exit code with the expected one.

  nutrition_label_check_cases.py <path to packs/cpg> <parent folder>

A NEW folder <parent>/cpg-nutrition-label-check/ is made (the run refuses if it exists) and filled with label
files built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case can
also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the
exit code. The script exits 1 when any case is wrong. All products and numbers are made up. No network.
"""
import argparse
import copy
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

GOOD = {
    "name": "Test Oat Bar",
    "declared": {"calories": 180, "total_fat": 7, "saturated_fat": 1, "trans_fat": 0, "cholesterol": 0,
                 "sodium": 95, "total_carbohydrate": 26, "dietary_fiber": 3, "total_sugars": 10,
                 "added_sugars": 8, "protein": 4},
    "percent_dv": {"total_fat": 9, "saturated_fat": 5, "sodium": 4, "total_carbohydrate": 9,
                   "dietary_fiber": 11, "added_sugars": 16},
    "ingredients": "Whole grain oats, honey, sunflower oil, almonds, salt",
    "contains": ["tree nuts"],
}


def label(**over):
    lab = copy.deepcopy(GOOD)
    for k, v in over.items():
        if k in ("declared", "percent_dv", "analysed") and isinstance(v, dict):
            lab.setdefault(k, {}).update(v)
        elif v is None:
            lab.pop(k, None)
        else:
            lab[k] = v
    return lab


def write(path, data):
    path.write_text(json.dumps(data, indent=2))
    return path


def case(label_, script, argv, want, has=(), lacks=()):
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
        print(f"BAD {label_}: {'; '.join(problems)}")
        print("    " + "\n    ".join(text.strip().splitlines()[-12:]))
    else:
        print(f"ok  {label_} (exit {out.returncode})")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "nutrition-label-check" / "scripts" / "nutrition_label_check.py").resolve()
    work = args.parent / "cpg-nutrition-label-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    w = lambda name, data: write(work / name, data)  # noqa: E731

    case("help", script, ["--help"], 0, has=["Exit codes", "4 x carbohydrate"])

    f = w("good.json", {"labels": [label()]})
    case("correct label passes", script, [f], 0, has=["RESULT pass", "1 of 1", "unverified reference values",
                                                      "not regulatory advice"])
    case("single label object accepted", script, [w("single.json", label())], 0)
    case("plain list accepted", script, [w("list.json", [label(), label(name="Second Bar")])], 0, has=["2 of 2"])

    f = w("kcal.json", label(declared={"calories": 150}))
    case("calories far off fail", script, [f], 1, has=["calories declared 150", "= 183", "off by -33"])
    case("wide tolerance accepts it", script, [f, "--kcal-tolerance-pct", "20", "--kcal-tolerance", "40"], 0)

    f = w("kcal-analysed.json", label(declared={"calories": 190},
                                      analysed={"total_fat": "7.2", "total_carbohydrate": "26.4", "protein": "4.3"}))
    case("calories from analysed values", script, [f], 0, has=["from analysed values", "7.2", "26.4"])

    f = w("dv.json", label(percent_dv={"sodium": 6}))
    case("wrong percent DV fails", script, [f], 1, has=["sodium percent DV declared 6%", "expected 4%"])

    f = w("dv-unknown.json", label(declared={"vitamin_k": 12}, percent_dv={"vitamin_k": 10}))
    case("percent DV with no daily value is not verified", script, [f], 2,
         has=["vitamin_k: no daily value", "RESULT not verified", "no rounding rule"])

    f = w("dv-noamount.json", label(percent_dv={"iron": 10}))
    case("percent DV with no amount is not verified", script, [f], 2, has=["no amount declared"])

    f = w("round-fat.json", label(declared={"total_fat": 2.3, "calories": 140}, percent_dv={"total_fat": 3}))
    case("fat 2.3 g is not a rounded value", script, [f], 1, has=["total_fat declared 2.3", "round to 2.5"])

    f = w("round-kcal.json", label(declared={"calories": 185}))
    case("calories 185 is not a rounded value", script, [f], 1, has=["calories declared 185", "round to 190"])

    f = w("round-sodium.json", label(declared={"sodium": 145}, percent_dv={"sodium": 6}))
    case("sodium 145 mg is not a rounded value", script, [f], 1, has=["round to 150"])

    f = w("round-analysed.json", label(analysed={"sodium": "93"}))
    case("analysed sodium 93 rounds to 95", script, [f], 0, has=["analysed 93 rounded"])
    f = w("round-analysed-bad.json", label(analysed={"total_fat": "7.6"}))
    case("analysed fat 7.6 should be 8, not 7", script, [f], 1, has=["analysed 7.6 rounds to 8"])

    f = w("lt.json", label(declared={"cholesterol": "<5", "dietary_fiber": "<1"}, percent_dv={"dietary_fiber": 3}))
    case("<5 cholesterol and <1 fibre are allowed forms", script, [f], 0, has=["cholesterol <5 is a form"])
    f = w("lt-bad.json", label(declared={"protein": "<5"}))
    case("<5 g protein is not an allowed form", script, [f], 1, has=["protein declared <5 is not a form"])

    f = w("allergen.json", label(ingredients="Oats, whey powder, almonds, salt"))
    case("undeclared milk fails", script, [f], 1, has=["allergen milk in the ingredients (whey)"])

    f = w("cocoa.json", label(ingredients="Oats, cocoa butter, almonds, buckwheat flour, eggplant", contains=["almonds"]))
    case("cocoa butter, buckwheat and eggplant are not allergens", script, [f], 0,
         lacks=["allergen milk", "allergen wheat", "allergen egg"])

    f = w("over-declared.json", label(contains=["tree nuts", "soy"]))
    case("declared but absent allergen warns only", script, [f], 0, has=["WARN", "soy declared but not found"])
    f = w("unknown-allergen.json", label(contains=["tree nuts", "celery"]))
    case("unknown declared allergen warns", script, [f], 0, has=["'celery' is not a group"])

    f = w("no-ingredients.json", label(ingredients=""))
    case("no ingredient list is not verified", script, [f], 2, has=["allergens: no ingredient list"])
    f = w("no-contains.json", label(contains=None))
    case("no allergen statement is not verified", script, [f], 2, has=["no 'contains' list"])

    f = w("no-protein.json", label(declared={"protein": None}))
    lab = json.loads(f.read_text())
    lab["declared"].pop("protein")
    lab["percent_dv"].pop("protein", None)
    write(f, lab)
    case("missing protein: calories not verified", script, [f], 2, has=["calories: missing protein"])

    f = w("unreadable.json", label(declared={"sodium": "lots"}))
    case("unreadable value is not verified", script, [f], 2, has=["unreadable declared value sodium"])

    f = w("bad-shape.json", [label(), label(name="List Bar", declared=[180, 7])])
    case("declared as a list is not verified, no crash", script, [f], 2,
         has=["List Bar: declared is not an object", "RESULT not verified"], lacks=["Traceback"])
    f = w("bad-dv-shape.json", label(percent_dv=[9, 5]))
    case("percent_dv as a list is not verified, no crash", script, [f], 2,
         has=["percent_dv is not an object"], lacks=["Traceback"])

    f = w("mixed.json",[label(), label(name="Bad Bar", declared={"calories": 300})])
    case("one bad label in two fails and names it", script, [f], 1, has=["Bad Bar: calories", "1 of 2"],
         lacks=["Test Oat Bar: calories"])

    case("missing file is blocked", script, [work / "nope.json"], 2, has=["blocked:", "does not exist"])
    bad = work / "broken.json"
    bad.write_text("{not json")
    case("broken JSON is blocked", script, [bad], 2, has=["not readable JSON"])
    case("no labels is blocked", script, [w("empty.json", {"labels": []})], 2, has=["blocked: no labels"])
    case("unknown table is blocked", script, [w("good2.json", label()), "--table", "XX-1999"], 2,
         has=["daily value table 'XX-1999'"])
    case("unknown rule set is blocked", script, [work / "good.json", "--rules", "EU-0000"], 2,
         has=["rounding rule set 'EU-0000'"])

    before = (work / "good.json").read_text()
    case("input file left unchanged", script, [work / "good.json"], 0)
    if (work / "good.json").read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
