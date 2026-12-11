#!/usr/bin/env python3
"""Run acr-check's script on small made-up conformance reports and compare each exit code with the expected one.

  acr_check_cases.py <path to packs/public> <parent folder>

A NEW folder <parent>/public-acr-check/ is made (the run refuses if it exists) and filled with CSV and Markdown
reports built here from the skill's own criteria list. Each case prints one line: ok or BAD, the label and the
exit code. A case can also require text in the output, or forbid it, and the last line must be a RESULT or
blocked line that fits the exit code. The last line printed is "<n> checks, <w> wrong"; the script exits 1 when
any case is wrong. All product names are made up. No network.
"""
import argparse
import csv
import hashlib
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
SCOPE = {"A": {"A"}, "AA": {"A", "AA"}, "AAA": {"A", "AA", "AAA"}}


def rows_for(criteria, version, level, status="Supports", remarks=""):
    return [{"Criteria": f"{e['id']} {e['name']} (Level {e['level']})", "Conformance Level": status,
             "Remarks and Explanations": remarks}
            for e in criteria[version] if e["level"] in SCOPE[level]]


def write_csv(path, rows, head=("Criteria", "Conformance Level", "Remarks and Explanations")):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(head), extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def write_md(path, rows, title="Accessibility Conformance Report for Example Portal (WCAG 2.2 Level AA)"):
    out = [f"# {title}", "", "Product: Example Portal 3.1 (made up)", "",
           "| Criteria | Conformance Level | Remarks and Explanations |", "|---|---|---|"]
    for r in rows:
        out.append(f"| {r['Criteria']} | {r['Conformance Level']} | {r['Remarks and Explanations']} |")
    path.write_text("\n".join(out) + "\n")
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
    skill = (args.pack / "skills" / "acr-check").resolve()
    script = skill / "scripts" / "acr_check.py"
    data = json.loads((skill / "references" / "wcag-criteria.json").read_text())
    crit = {v: d["value"] for v, d in data["versions"].items()}
    work = args.parent / "public-acr-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    v21aa = ["--wcag", "2.1", "--level", "AA"]
    v22aa = ["--wcag", "2.2", "--level", "AA"]

    case("help", script, ["--help"], 0, has=["Exit codes"])

    f = write_csv(work / "clean-21.csv", rows_for(crit, "2.1", "AA"))
    case("complete 2.1 AA csv passes", script, [f] + v21aa, 0, has=["50 of 50", "RESULT pass"])
    f = write_md(work / "clean-22.md", rows_for(crit, "2.2", "AA"))
    case("complete 2.2 AA markdown passes, version and level read from the title", script, [f], 0,
         has=["WCAG 2.2 Level AA", "55 of 55"])
    f = write_csv(work / "clean-22-a.csv", rows_for(crit, "2.2", "A"))
    case("complete 2.2 Level A passes", script, [f, "--wcag", "2.2", "--level", "A"], 0, has=["31 of 31"])

    rows = [r for r in rows_for(crit, "2.1", "AA") if not r["Criteria"].startswith("1.4.11 ")]
    f = write_csv(work / "missing.csv", rows)
    case("missing criterion fails", script, [f] + v21aa, 1, has=["missing 1.4.11 Non-text Contrast", "49 of 50"])

    rows = rows_for(crit, "2.1", "AA")
    rows.append(dict(next(r for r in rows if r["Criteria"].startswith("1.3.1 "))))
    f = write_csv(work / "dup.csv", rows)
    case("duplicate criterion fails", script, [f] + v21aa, 1, has=["1.3.1: listed 2 times"])

    rows = rows_for(crit, "2.2", "AA")
    rows[0]["Conformance Level"] = "Mostly"
    rows[0]["Remarks and Explanations"] = "Some images lack text."
    f = write_csv(work / "bad-status.csv", rows)
    case("status outside the allowed set fails", script, [f] + v22aa, 1, has=["status 'Mostly' is not one of"])

    rows = rows_for(crit, "2.2", "AA")
    rows[3]["Conformance Level"] = ""
    f = write_csv(work / "empty-status.csv", rows)
    case("empty status fails", script, [f] + v22aa, 1, has=["no conformance status"])

    rows = rows_for(crit, "2.2", "AA")
    rows[5]["Conformance Level"] = "Partially Supports"
    f = write_csv(work / "no-remark.csv", rows)
    case("Partially Supports without a remark fails", script, [f] + v22aa, 1, has=["has no remark"])

    rows = rows_for(crit, "2.2", "AA")
    rows[1]["Conformance Level"] = "Not Applicable"
    rows[1]["Remarks and Explanations"] = "-"
    f = write_csv(work / "na-dash.csv", rows)
    case("Not Applicable with a dash as remark fails", script, [f] + v22aa, 1, has=["has no remark"])
    rows[1]["Remarks and Explanations"] = "The portal has no audio or video."
    f = write_csv(work / "na-ok.csv", rows)
    case("Not Applicable with a remark passes", script, [f] + v22aa, 0)

    rows = rows_for(crit, "2.2", "AA")
    rows[0]["Conformance Level"] = "Not Evaluated"
    rows[0]["Remarks and Explanations"] = "Not tested yet."
    f = write_csv(work / "ne-aa.csv", rows)
    case("Not Evaluated on a Level A criterion fails", script, [f] + v22aa, 1, has=["'Not Evaluated' on a Level A"])

    rows = rows_for(crit, "2.2", "AAA")
    for r in rows:
        if r["Criteria"].startswith("2.2.3 "):
            r["Conformance Level"] = "Not Evaluated"
            r["Remarks and Explanations"] = "Out of the test window."
    f = write_csv(work / "ne-aaa.csv", rows)
    case("Not Evaluated on an in-scope AAA criterion is not verified", script,
         [f, "--wcag", "2.2", "--level", "AAA"], 2, has=["NOT VERIFIED 2.2.3", "86 of 86"])
    rows_aa = rows_for(crit, "2.2", "AA") + [r for r in rows if "(Level AAA)" in r["Criteria"]]
    f = write_csv(work / "aaa-beyond.csv", rows_aa)
    case("AAA rows in an AA report are counted, Not Evaluated allowed", script, [f] + v22aa, 0,
         has=["31 criteria listed beyond Level AA"], lacks=["NOT VERIFIED"])

    rows = rows_for(crit, "2.2", "AA")
    rows[2]["Conformance Level"] = "Web: Supports; Software: Partially Supports"
    f = write_csv(work / "multi.csv", rows)
    case("multi-part status needs a remark", script, [f] + v22aa, 1, has=["has no remark"])
    rows[2]["Remarks and Explanations"] = "Desktop app lacks captions on one tutorial."
    f = write_csv(work / "multi-ok.csv", rows)
    case("multi-part status with a remark passes", script, [f] + v22aa, 0)

    rows = rows_for(crit, "2.2", "AA") + [{"Criteria": "4.1.1 Parsing (Level A)", "Conformance Level": "Supports",
                                           "Remarks and Explanations": ""}]
    f = write_csv(work / "parsing.csv", rows)
    case("4.1.1 in a 2.2 report warns", script, [f] + v22aa, 0, has=["WARN 4.1.1", "it is in WCAG 2.1"])

    rows = rows_for(crit, "2.1", "AA")
    rows[0]["Criteria"] = "1.1.1 Non-text Content (Level AA)"
    f = write_csv(work / "level-mismatch.csv", rows)
    case("level that disagrees with the list warns", script, [f] + v21aa, 0, has=["the report says Level AA"])

    rows = [r for r in rows_for(crit, "2.1", "AA") if not r["Criteria"].startswith("1.1.1 ")]
    rows.append({"Criteria": "9.1.1.1 Non-text content (EN 301 549)", "Conformance Level": "Supports",
                 "Remarks and Explanations": ""})
    rows.append({"Criteria": "302.1 Without Vision", "Conformance Level": "Supports", "Remarks and Explanations": ""})
    f = write_csv(work / "en-rows.csv", rows)
    case("EN 9.1.1.1 does not count as 1.1.1", script, [f] + v21aa, 1,
         has=["missing 1.1.1", "2 rows without a WCAG criterion number"])

    f = write_csv(work / "no-version.csv", rows_for(crit, "2.1", "AA"))
    case("no version stated is blocked", script, [f], 2, has=["blocked:", "--wcag"])
    f = write_md(work / "two-versions.md", rows_for(crit, "2.2", "AA"),
                 title="Report against WCAG 2.1 and 2.2, conformance level: AA")
    case("two versions named is blocked", script, [f], 2, has=["WCAG 2.1, 2.2"])
    case("two versions with --wcag passes", script, [f, "--wcag", "2.2"], 0)
    f = write_md(work / "no-level.md", rows_for(crit, "2.2", "AA"), title="Report against WCAG 2.2")
    case("no level stated is blocked", script, [f], 2, has=["--level"])
    case("WCAG 2.0 is blocked", script, [f, "--wcag", "2.0", "--level", "AA"], 2, has=["WCAG 2.0 is not in"])
    case("missing file is blocked", script, [work / "nope.csv"] + v21aa, 2, has=["does not exist"])
    (work / "empty.md").write_text("")
    case("empty file is blocked", script, [work / "empty.md"] + v21aa, 2, has=["blocked:"])
    (work / "prose.md").write_text("# Our ACR\n\nEverything supports WCAG 2.2 Level AA.\n")
    case("no table is blocked", script, [work / "prose.md"], 2, has=["no table found"])

    head = ("WCAG SC", "Result", "Notes")
    odd = [{"WCAG SC": r["Criteria"], "Result": r["Conformance Level"], "Notes": ""}
           for r in rows_for(crit, "2.1", "AA")]
    f = write_csv(work / "odd.csv", odd, head)
    case("other common header names are found", script, [f] + v21aa, 0, has=["50 of 50"])
    head2 = ("SC number", "Outcome", "Notes")
    odd2 = [{"SC number": r["Criteria"], "Outcome": r["Conformance Level"], "Notes": ""}
            for r in rows_for(crit, "2.1", "AA")]
    f2 = write_csv(work / "odd2.csv", odd2, head2)
    case("columns it cannot find are blocked and listed", script, [f2] + v21aa, 2,
         has=["columns seen: SC number | Outcome | Notes", "--map"])
    case("--map names the columns", script, [f2, "--map", "criterion=SC number", "--map", "status=Outcome"] + v21aa, 0)
    case("bad --map is blocked", script, [f2, "--map", "sc=SC number"] + v21aa, 2, has=["not a canonical name"])

    terms = json.loads((skill / "references" / "acr-statuses.json").read_text())
    terms["statuses"]["value"] = ["Supported", "Partially Supported", "Not Supported", "Not Applicable"]
    terms["no_remarks_needed"]["value"] = ["Supported"]
    tf = work / "agency-terms.json"
    tf.write_text(json.dumps(terms))
    f = write_csv(work / "agency.csv", rows_for(crit, "2.1", "AA", status="Supported"))
    case("own status terms via --statuses pass", script, [f, "--statuses", tf] + v21aa, 0)
    case("default terms reject 'Supported'", script, [f] + v21aa, 1, has=["status 'Supported' is not one of"])

    f = write_csv(work / "untouched.csv", rows_for(crit, "2.1", "AA", status="Partially Supports"))
    before = hashlib.sha256(f.read_bytes()).hexdigest()
    listing = sorted(p.name for p in work.iterdir())
    case("input with many failures", script, [f] + v21aa, 1, has=["50 problem(s)"])
    after = hashlib.sha256(f.read_bytes()).hexdigest()
    RESULTS["run"] += 1
    if before != after:
        RESULTS["wrong"] += 1
        print("BAD input file changed by the script")
    else:
        print("ok  input file unchanged")
    RESULTS["run"] += 1
    if sorted(p.name for p in work.iterdir()) != listing:
        RESULTS["wrong"] += 1
        print("BAD the script wrote a file")
    else:
        print("ok  no output file written")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
