#!/usr/bin/env python3
"""Run pv-case-check's script on small made-up case exports and compare each exit code with the expected one.

  pv_case_check_cases.py <path to packs/pharma> <parent folder>

A NEW folder <parent>/pharma-pv-case-check/ is made (the run refuses if it exists) and filled with CSV and JSON
case exports built here. Each case prints one line: ok or BAD, the label, the exit code. A case can also require
text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code.
The script exits 1 when any case is wrong. All case ids, initials and products are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["case_id", "patient_initials", "age", "sex", "reporter_type", "reporter_country", "suspect_product",
        "adverse_event", "exposure_date", "onset_date", "receipt_date", "submitted_date", "serious", "expected"]


def pvcase(cid, **over):
    """One valid, on-time, serious unexpected case; keyword arguments override a column."""
    row = dict(case_id=cid, patient_initials="AB", age="50", sex="F", reporter_type="Physician",
               reporter_country="US", suspect_product="Examplomab 10 mg", adverse_event="Headache",
               exposure_date="2026-10-01", onset_date="2026-10-05", receipt_date="2026-10-10",
               submitted_date="2026-10-20", serious="Y", expected="N")
    row.update(over)
    return row


def write_csv(path, rows, head=HEAD):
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
    script = (args.pack / "skills" / "pv-case-check" / "scripts" / "pv_case_check.py").resolve()
    work = args.parent / "pharma-pv-case-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    asof = ["--as-of", "2026-12-10"]

    case("help", script, ["--help"], 0, has=["Exit codes", "ich-e2d"])

    clean = [pvcase("PV-1"), pvcase("PV-2", serious="N", expected="Y", submitted_date="2026-12-01"),
             pvcase("PV-3", serious="Serious", expected="Unlisted", exposure_date="05-OCT-2026",
                    onset_date="2026-10-06")]
    f = write_csv(work / "clean.csv", clean)
    case("clean export passes", script, [f] + asof, 0,
         has=["RESULT pass", "minimum elements complete: 3 of 3", "unverified example values"])
    before = f.read_bytes()
    case("input is not changed", script, [f] + asof, 0)
    if f.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    f = write_csv(work / "no-patient.csv", [pvcase("PV-10", patient_initials="UNK", age="", sex="unknown")])
    case("no identifiable patient fails", script, [f] + asof, 1, has=["PV-10", "identifiable patient"])
    f = write_csv(work / "no-reporter.csv", [pvcase("PV-11", reporter_type="", reporter_country="N/A")])
    case("no identifiable reporter fails", script, [f] + asof, 1, has=["identifiable reporter"])
    f = write_csv(work / "no-product.csv", [pvcase("PV-12", suspect_product="")])
    case("no suspect product fails", script, [f] + asof, 1, has=["suspect product"])
    f = write_csv(work / "no-event.csv", [pvcase("PV-13", adverse_event="unknown")])
    case("no adverse event fails", script, [f] + asof, 1, has=["adverse event"])
    f = write_csv(work / "one-patient-field.csv", [pvcase("PV-14", patient_initials="", age="", sex="M")])
    case("one patient field is enough", script, [f] + asof, 0)

    f = write_csv(work / "onset-before.csv", [pvcase("PV-20", exposure_date="2026-10-05", onset_date="2026-10-01")])
    case("onset before exposure fails", script, [f] + asof, 1, has=["onset is before exposure"])
    f = write_csv(work / "receipt-before.csv", [pvcase("PV-21", onset_date="2026-10-12", receipt_date="2026-10-10",
                                                       submitted_date="2026-10-15")])
    case("receipt before onset fails", script, [f] + asof, 1, has=["receipt is before onset"])
    f = write_csv(work / "sub-before.csv", [pvcase("PV-22", submitted_date="2026-10-08")])
    case("submission before receipt fails", script, [f] + asof, 1, has=["submission is before receipt"])
    f = write_csv(work / "partial-ok.csv", [pvcase("PV-23", exposure_date="2026-09", onset_date="2026-10-05")])
    case("partial date that settles order passes", script, [f] + asof, 0)
    f = write_csv(work / "partial-overlap.csv", [pvcase("PV-24", exposure_date="2026-10", onset_date="2026-10-05")])
    case("partial date overlap is not verified", script, [f] + asof, 2, has=["overlap"])
    f = write_csv(work / "bad-date.csv", [pvcase("PV-25", onset_date="31/31/2026")])
    case("unreadable date is not verified", script, [f] + asof, 2, has=["not a date it can read"])
    f = write_csv(work / "no-exposure.csv", [pvcase("PV-26", exposure_date="")])
    case("empty exposure date is not verified", script, [f] + asof, 2, has=["exposure_date empty"])

    f = write_csv(work / "no-serious.csv", [pvcase("PV-30", serious="")])
    case("seriousness empty fails", script, [f] + asof, 1, has=["seriousness not filled"])
    f = write_csv(work / "no-expected.csv", [pvcase("PV-31", expected="")])
    case("expectedness empty fails", script, [f] + asof, 1, has=["expectedness not filled"])
    f = write_csv(work / "odd-serious.csv", [pvcase("PV-32", serious="maybe")])
    case("unreadable seriousness is not verified", script, [f] + asof, 2, has=["'maybe'"])

    f = write_csv(work / "late.csv", [pvcase("PV-40", receipt_date="2026-10-10", submitted_date="2026-10-26")])
    case("day 16 of 15 is late", script, [f] + asof, 1, has=["late", "day 16 of a 15-day clock"])
    f = write_csv(work / "day15.csv", [pvcase("PV-41", receipt_date="2026-10-10", submitted_date="2026-10-25")])
    case("day 15 is on time", script, [f] + asof, 0)
    f = write_csv(work / "overdue.csv", [pvcase("PV-42", receipt_date="2026-11-01", submitted_date="")])
    case("unsubmitted past due is overdue", script, [f] + asof, 1, has=["overdue", "due 2026-11-16"])
    f = write_csv(work / "open.csv", [pvcase("PV-43", receipt_date="2026-12-05", onset_date="2026-12-01",
                                             submitted_date="")])
    case("unsubmitted inside clock is open", script, [f] + asof, 0, has=["OPEN PV-43", "due 2026-12-20"])
    f = write_csv(work / "expected-late.csv", [pvcase("PV-44", expected="Y", submitted_date="2026-11-30")])
    case("serious expected has no ICH clock", script, [f] + asof, 0, lacks=["FAIL"])
    case("same case is late under EU GVP", script, [f, "--rules", "eu-gvp-vi"] + asof, 1, has=["15-day clock"])
    f = write_csv(work / "nonserious.csv", [pvcase("PV-45", serious="N", expected="Y", submitted_date="2027-02-01")])
    case("non-serious day 114 is late under EU GVP", script, [f, "--rules", "eu-gvp-vi"] + asof, 1,
         has=["90-day clock"])
    own = work / "sop.json"
    own.write_text(json.dumps({"rule_sets": {"sop": {"value": [{"when": {"serious": True}, "days": 7}]}}}))
    f = write_csv(work / "sop.csv", [pvcase("PV-46", submitted_date="2026-10-18")])
    case("own rules file applies", script, [f, "--rules-file", own, "--rules", "sop"] + asof, 1,
         has=["7-day clock"])

    f = write_csv(work / "partial-sub.csv", [pvcase("PV-47", receipt_date="2026-10-10", submitted_date="2026-10")])
    case("partial submission spanning the due date is not verified", script, [f] + asof, 2,
         has=["spans the due date"], lacks=["late:"])
    f = write_csv(work / "partial-sub-late.csv", [pvcase("PV-48", receipt_date="2026-10-10", submitted_date="2026-11")])
    case("partial submission wholly after due is late", script, [f] + asof, 1, has=["late:"])
    f = write_csv(work / "ns-no-exp.csv", [pvcase("PV-49", serious="N", expected="")])
    case("non-serious with blank expectedness has no ICH clock", script, [f] + asof, 1,
         has=["expectedness not filled"], lacks=["clock not verified"])
    f = write_csv(work / "dup.csv", [pvcase("PV-50"), pvcase("PV-50")])
    case("duplicate case id warns", script, [f] + asof, 0, has=["WARN PV-50: duplicate"])
    head = [h for h in HEAD if h != "submitted_date"]
    f = write_csv(work / "no-sub-col.csv", [pvcase("PV-51")], head)
    case("no submitted column is not verified", script, [f] + asof, 2, has=["no submitted_date column"])

    jf = work / "cases.json"
    jf.write_text(json.dumps([pvcase("PV-60"), pvcase("PV-61", suspect_product=None)]))
    case("json export is read", script, [jf] + asof, 1, has=["PV-61", "suspect product", "item 2"])

    case("missing file is blocked", script, [work / "nope.csv"] + asof, 2, has=["does not exist"])
    f = write_csv(work / "empty.csv", [])
    case("no cases is blocked", script, [f] + asof, 2, has=["blocked: no cases"])
    case("unknown rule set is blocked", script, [write_csv(work / "r.csv", [pvcase("PV-70")]),
                                                 "--rules", "nowhere"] + asof, 2, has=["not found"])
    odd = ["Case No", "Pt Init", "Rep Type", "Drug Name", "Reaction", "Exposure", "Onset", "Received", "Sent",
           "Serious", "Expected"]
    keys = ["case_id", "patient_initials", "reporter_type", "suspect_product", "adverse_event", "exposure_date",
            "onset_date", "receipt_date", "submitted_date", "serious", "expected"]
    r = pvcase("PV-80")
    f = write_csv(work / "odd-headers.csv", [{o: r[k] for o, k in zip(odd, keys)}], odd)
    case("unmapped columns are blocked", script, [f] + asof, 2, has=["columns seen: Case No", "--map"])
    maps = ["--map", "case_id=Case No", "--map", "patient=Pt Init", "--map", "reporter=Rep Type",
            "--map", "suspect_product=Drug Name", "--map", "adverse_event=Reaction", "--map", "exposure_date=Exposure",
            "--map", "onset_date=Onset", "--map", "receipt_date=Received", "--map", "submitted_date=Sent"]
    case("--map names the columns", script, [f] + maps + asof, 0)
    case("bad --map is blocked", script, [f, "--map", "patientname=Pt Init"] + asof, 2,
         has=["not a canonical name"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
