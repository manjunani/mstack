#!/usr/bin/env python3
"""Run stability-trend's script on small made-up stability files and compare each exit code with the expected one.

  stability_trend_cases.py <path to packs/pharma> <parent folder>

A NEW folder <parent>/pharma-stability-trend/ is made (the run refuses if it exists) and filled with CSV and JSON
files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text
in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The
script exits 1 when any case is wrong. All batches, products and values are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["batch", "condition", "month", "attribute", "result"]
LT, ACC = "25C/60%RH", "40C/75%RH"
SPEC = {"attributes": {"Assay": {"lower": "95.0", "upper": "105.0"}, "Impurity D1": {"lower": "", "upper": "0.50"}}}
PROTO = {"conditions": {LT: {"months": [0, 3, 6, 9, 12, 18, 24], "long_term": True}, ACC: {"months": [0, 3, 6]}}}


def good_rows(batch="B01"):
    rows = []
    for m, a, d in ((0, "100.1", "0.10"), (3, "100.0", "0.11"), (6, "99.9", "0.12"), (9, "99.9", "0.12"),
                    (12, "99.8", "0.13")):
        rows += [dict(batch=batch, condition=LT, month=m, attribute="Assay", result=a),
                 dict(batch=batch, condition=LT, month=m, attribute="Impurity D1", result=d)]
    for m, a, d in ((0, "100.1", "0.10"), (3, "99.5", "0.15"), (6, "99.0", "0.20")):
        rows += [dict(batch=batch, condition=ACC, month=m, attribute="Assay", result=a),
                 dict(batch=batch, condition=ACC, month=m, attribute="Impurity D1", result=d)]
    return rows


def write_csv(path, rows, head=HEAD):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def write_json(path, data):
    path.write_text(json.dumps(data))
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
    script = (args.pack / "skills" / "stability-trend" / "scripts" / "stability_trend.py").resolve()
    work = args.parent / "pharma-stability-trend"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    spec = write_json(work / "spec.json", SPEC)
    proto = write_json(work / "protocol.json", PROTO)
    std = ["--spec", spec, "--protocol", proto, "--shelf-life", "24"]

    case("help", script, ["--help"], 0, has=["Exit codes", "ICH Q1E"])

    f = write_csv(work / "clean.csv", good_rows())
    case("clean data passes", script, [f] + std, 0, has=["RESULT pass", "0 out of specification", "trend ok"],
         lacks=["FAIL"])
    before = f.read_bytes()
    case("input file is not changed", script, [f] + std, 0)
    if f.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    rows = good_rows()
    rows[-2]["result"] = "94.1"  # accelerated 6-month assay
    f = write_csv(work / "oos-low.csv", rows)
    case("result below lower limit fails", script, [f] + std, 1,
         has=["OOS Assay batch B01 40C/75%RH month 6: 94.1 is below the lower limit 95"])

    rows = good_rows()
    rows[1]["result"] = "0.62"  # month 0 impurity
    f = write_csv(work / "oos-high.csv", rows)
    case("result above upper limit fails", script, [f] + std, 1, has=["above the upper limit 0.5"])

    rows = good_rows()
    for r, v in zip([r for r in rows if r["condition"] == LT and r["attribute"] == "Impurity D1"],
                    ["0.10", "0.16", "0.22", "0.27", "0.33"]):
        r["result"] = v
    f = write_csv(work / "trend.csv", rows)
    case("trend crosses upper limit before shelf life", script, [f] + std, 1,
         has=["TREND Impurity D1 batch B01 25C/60%RH", "month 20.9"], lacks=["OOS"])
    case("same trend inside a 18-month shelf life", script, [f, "--spec", spec, "--protocol", proto,
                                                             "--shelf-life", "18"], 0, lacks=["TREND"])

    rows = good_rows()
    for r, v in zip([r for r in rows if r["condition"] == LT and r["attribute"] == "Assay"],
                    ["100.2", "99.4", "98.6", "97.8", "97.0"]):
        r["result"] = v
    f = write_csv(work / "trend-low.csv", rows)
    case("falling assay crosses lower limit", script, [f] + std, 1, has=["reaches the lower limit 95"])

    rows = [r for r in good_rows() if not (r["condition"] == LT and r["month"] == 9)]
    f = write_csv(work / "missed.csv", rows)
    case("missed protocol pull fails", script, [f] + std, 1,
         has=["MISSING batch B01 25C/60%RH month 9: no results"])

    rows = [r for r in good_rows() if not (r["condition"] == LT and r["month"] == 6 and r["attribute"] == "Assay")]
    f = write_csv(work / "missed-attr.csv", rows)
    case("missing one attribute at a pull fails", script, [f] + std, 1, has=["month 6: no result for Assay"])

    f = write_csv(work / "clean2.csv", good_rows())
    case("future pulls are not missing", script, [f] + std, 0, lacks=["month 18", "month 24:"])

    rows = good_rows() + [dict(batch="B01", condition=LT, month=7, attribute="Assay", result="99.9")]
    f = write_csv(work / "extra.csv", rows)
    case("time point outside protocol is a warning", script, [f] + std, 0, has=["WARN", "month 7 is not a protocol"])

    case("no protocol is not verified", script, [work / "clean.csv", "--spec", spec, "--shelf-life", "24"], 2,
         has=["no --protocol file given"])

    rows = good_rows()
    rows[2]["result"] = "NT"
    f = write_csv(work / "text.csv", rows)
    case("non-numeric result is not verified", script, [f] + std, 2, has=["'NT'", "not a number"])

    rows = good_rows() + [dict(batch="B01", condition=LT, month=m, attribute="pH", result="6.1") for m in (0, 3, 6, 9, 12)]
    f = write_csv(work / "nospec.csv", rows)
    case("attribute without a limit is not verified", script, [f] + std, 2, has=["no specification limit for pH"], lacks=["FAIL"])

    rows = [r for r in good_rows() if r["condition"] == ACC or r["month"] in (0, 3)]
    p2 = write_json(work / "proto2.json", {"conditions": {LT: {"months": [0, 3], "long_term": True},
                                                          ACC: {"months": [0, 3, 6]}}})
    f = write_csv(work / "short.csv", rows)
    case("series too short to trend is not verified", script, [f, "--spec", spec, "--protocol", p2,
                                                             "--shelf-life", "24"], 2, has=["2 time point(s), 3 needed"])

    rows = good_rows()
    for r in rows:
        if r["attribute"] == "Impurity D1" and r["condition"] == ACC:
            r["result"] = "<0.05"
    f = write_csv(work / "censored.csv", rows)
    case("'<' result inside an upper limit passes", script, [f] + std, 0, lacks=["OOS"])

    rows = good_rows()
    rows[-2]["result"] = "<99"  # accelerated 6-month assay: could be below the 95 lower limit
    f = write_csv(work / "censored-lower.csv", rows)
    case("'<' result against a lower limit is not verified", script, [f] + std, 2,
         has=["result <99 cannot be compared with lower limit 95"], lacks=["RESULT pass", "OOS"])

    head = ["Lot", "Storage", "Pull (M)", "Test", "Value"]
    rows = [{"Lot": r["batch"], "Storage": r["condition"], "Pull (M)": f"{r['month']}M", "Test": r["attribute"],
             "Value": r["result"]} for r in good_rows()]
    f = write_csv(work / "odd.csv", rows, head)
    case("unmapped column is blocked", script, [f] + std, 2, has=["columns seen", "--map month"])
    case("--map fixes the column", script, [f, "--map", "month=Pull (M)"] + std, 0)

    head = HEAD + ["lower", "upper"]
    rows = [dict(r, lower="95.0" if r["attribute"] == "Assay" else "", upper="105.0" if r["attribute"] == "Assay"
                 else "0.50") for r in good_rows()]
    rows[-2]["result"] = "94.0"
    f = write_csv(work / "rowlimits.csv", rows, head)
    case("limits from row columns", script, [f, "--protocol", proto, "--shelf-life", "24"], 1,
         has=["94 is below the lower limit 95"])

    case("missing shelf life is blocked", script, [work / "clean.csv", "--spec", spec], 2, has=["--shelf-life"])
    case("missing file is blocked", script, [work / "nope.csv"] + std, 2, has=["not found"])
    f = write_csv(work / "empty.csv", [])
    case("empty file is blocked", script, [f] + std, 2, has=["no data rows"])
    case("no limits at all is blocked", script, [work / "clean.csv", "--shelf-life", "24"], 2,
         has=["no specification limits"])
    bad = work / "bad-proto.json"
    bad.write_text("{not json")
    case("unreadable protocol is blocked", script, [work / "clean.csv", "--spec", spec, "--protocol", bad,
                                                    "--shelf-life", "24"], 2, has=["cannot read protocol"])

    rows = good_rows("B01") + good_rows("B02")
    rows = [r for r in rows if not (r["batch"] == "B02" and r["condition"] == ACC and r["month"] == 3)]
    f = write_csv(work / "two-batches.csv", rows)
    case("missed pull named per batch", script, [f] + std, 1, has=["MISSING batch B02 40C/75%RH month 3"],
         lacks=["MISSING batch B01"])

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
