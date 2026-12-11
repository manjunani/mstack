#!/usr/bin/env python3
"""Run claim-completeness's script on small made-up claims files and compare each exit code with the expected one.

  claim_completeness_cases.py <path to packs/insurance> <parent folder>

A NEW folder <parent>/insurance-claim-completeness/ is made (the run refuses if it exists) and filled with CSV and
JSON claims built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require
text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code.
The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All ids, names and dates are
made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["claim_id", "claim_type", "policy_number", "policy_start", "policy_end", "loss_date", "report_date",
        "payment_date", "claimed_amount", "paid_amount", "vehicle_reg", "property_address", "country_of_loss",
        "documents"]
DOCS = {"motor-accident": "claim form; police report; repair estimate",
        "property-water": "claim form; photos; repair quote",
        "travel-medical": "claim form; medical report; receipts"}


def claim(cid, ctype="motor-accident", **over):
    """One complete claim under the example checklist; keyword arguments override a column."""
    row = dict(claim_id=cid, claim_type=ctype, policy_number=f"POL-{cid}", policy_start="2026-01-01",
               policy_end="2026-12-31", loss_date="2026-03-01", report_date="2026-03-03",
               payment_date="2026-04-01", claimed_amount="1000.00", paid_amount="900.00",
               vehicle_reg="TEST-1" if ctype == "motor-accident" else "",
               property_address="1 Sample Street" if ctype == "property-water" else "",
               country_of_loss="Exampleland" if ctype == "travel-medical" else "",
               documents=DOCS.get(ctype, "claim form"))
    row.update(over)
    return row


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
    script = (args.pack / "skills" / "claim-completeness" / "scripts" / "claim_completeness.py").resolve()
    work = args.parent / "insurance-claim-completeness"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    asof = ["--as-of", "2026-12-10"]

    case("help", script, ["--help"], 0, has=["Exit codes", "Not legal or claims-handling advice"])

    good = [claim("C-1"), claim("C-2", "property-water"), claim("C-3", "travel-medical")]
    f = write_csv(work / "clean.csv", good)
    case("complete claims pass", script, [f] + asof, 0,
         has=["RESULT pass", "3 of 3", "made-up example checklist", "mstack-example-2026-12-10"])

    f = write_csv(work / "no-payment.csv", [claim("C-4", payment_date="", paid_amount="")])
    case("open claim with no payment passes", script, [f] + asof, 0, lacks=["WARN"])

    f = write_csv(work / "missing-doc.csv", [claim("C-10", documents="claim form; repair estimate"), claim("C-11")])
    case("missing document fails", script, [f] + asof, 1,
         has=["C-10: missing document(s) for motor-accident: police report", "1 of 2"], lacks=["FAIL C-11"])

    f = write_csv(work / "missing-field.csv", [claim("C-12", "property-water", property_address="")])
    case("missing type field fails", script, [f] + asof, 1, has=["missing field(s): property_address"])

    f = write_csv(work / "missing-common.csv", [claim("C-13", policy_number="")])
    case("missing common field fails", script, [f] + asof, 1, has=["missing field(s): policy_number"])

    f = write_csv(work / "no-type.csv", [claim("C-14", claim_type="")])
    case("empty claim type fails", script, [f] + asof, 1, has=["no claim type"])

    f = write_csv(work / "loss-after-end.csv", [claim("C-20", policy_end="2026-02-28")])
    case("loss after policy end fails", script, [f] + asof, 1, has=["after the policy end", "outside cover"])

    f = write_csv(work / "loss-before-start.csv",
                  [claim("C-21", policy_start="2026-03-05", policy_end="2027-03-04")])
    case("loss before policy start fails", script, [f] + asof, 1,
         has=["loss date 2026-03-01 is before the policy start"])

    f = write_csv(work / "report-before-loss.csv", [claim("C-22", report_date="2026-02-27")])
    case("report before loss fails", script, [f] + asof, 1, has=["report date 2026-02-27 is before the loss date"])

    f = write_csv(work / "paid-before-report.csv", [claim("C-23", payment_date="2026-03-02")])
    case("payment before report fails", script, [f] + asof, 1, has=["payment date 2026-03-02 is before the report date"])

    f = write_csv(work / "end-before-start.csv", [claim("C-24", policy_end="2025-12-01")])
    case("policy end before start fails", script, [f] + asof, 1, has=["policy end 2025-12-01 is before the policy start"])

    f = write_csv(work / "future.csv", [claim("C-25", policy_end="2027-12-31", loss_date="2026-12-01",
                                              report_date="2026-12-20", payment_date="")])
    case("report date after as-of fails", script, [f] + asof, 1, has=["report date 2026-12-20 is after 2026-12-10"])

    f = write_csv(work / "dup.csv", [claim("C-30"), claim("C-30")])
    case("duplicate claim id fails", script, [f] + asof, 1, has=["C-30: duplicate claim id, 2 rows"])

    f = write_csv(work / "negative.csv", [claim("C-31", paid_amount="-50.00")])
    case("negative paid amount fails", script, [f] + asof, 1, has=["paid amount -50.00 is negative"])

    f = write_csv(work / "unknown-type.csv", [claim("C-40", "pet-vet")])
    case("unknown claim type is not verified", script, [f] + asof, 2, has=["'pet-vet' is not in the checklist"])

    f = write_csv(work / "bad-date.csv", [claim("C-41", loss_date="soon")])
    case("unreadable date is not verified", script, [f] + asof, 2, has=["unreadable loss date 'soon'"])

    f = write_csv(work / "no-end.csv", [claim("C-42", policy_end="")])
    case("no policy end: missing field fails", script, [f] + asof, 1,
         has=["missing field(s): policy_end", "not checked"])

    f = write_csv(work / "bad-amount.csv", [claim("C-43", claimed_amount="lots")])
    case("unreadable amount is not verified", script, [f] + asof, 2, has=["unreadable claimed amount"])

    f = write_csv(work / "warn.csv", [claim("C-44", paid_amount="")])
    case("payment date without amount warns but passes", script, [f] + asof, 0, has=["WARN C-44"])

    # own checklist, with a version, simple (unwrapped) form
    cl = work / "own-checklist.json"
    cl.write_text(json.dumps({"version": "claims-manual-v3", "common_fields": ["claim_id", "loss_date"],
                              "types": {"Pet Vet": {"fields": [], "documents": ["claim form", "vet invoice"]}}}))
    f = write_csv(work / "pet.csv", [claim("C-50", "pet-vet", documents="Claim Form | Vet Invoice")])
    case("own checklist and | separator pass", script, [f, "--checklist", cl] + asof, 0, has=["claims-manual-v3"],
         lacks=["made-up example checklist"])

    cl2 = work / "no-start-checklist.json"
    cl2.write_text(json.dumps({"version": "v1", "common_fields": ["claim_id", "loss_date"],
                               "types": {"motor-accident": {"fields": [], "documents": []}}}))
    f = write_csv(work / "no-start.csv", [claim("C-52", policy_start="")])
    case("no policy start with a checklist that does not need it is not verified", script,
         [f, "--checklist", cl2] + asof, 2, has=["no policy start date"], lacks=["RESULT pass"])

    docs = write_csv(work / "docs.csv", [{"claim_id": "C-51", "document": "claim form"},
                                         {"claim_id": "C-51", "document": "police report"},
                                         {"claim_id": "C-51", "document": "repair estimate"}],
                     ["claim_id", "document"])
    f = write_csv(work / "docs-elsewhere.csv", [claim("C-51", documents="")])
    case("documents only in the documents file fail without it", script, [f] + asof, 1, has=["missing document(s)"])
    case("documents file supplies them", script, [f, "--documents", docs] + asof, 0)

    j = work / "claims.json"
    j.write_text(json.dumps({"claims": [dict(claim("J-1"), documents=["claim form", "police report", "repair estimate"]),
                                        claim("J-2", "travel-medical", loss_date="2026-01-05", report_date="2026-01-04",
                                              payment_date="")]}))
    case("json claims read; report before loss fails", script, [j] + asof, 1,
         has=["2 claims", "J-2: report date"], lacks=["FAIL J-1"])

    case("missing file is blocked", script, [work / "nope.csv"] + asof, 2, has=["does not exist"])
    f = write_csv(work / "empty.csv", [])
    case("no claims is blocked", script, [f] + asof, 2, has=["blocked: no claims"])
    head = ["Ref"] + HEAD[1:]
    f = write_csv(work / "odd.csv", [dict(claim("O-1"), Ref="O-1")], head)
    case("no claim id column is blocked", script, [f] + asof, 2, has=["columns seen: Ref", "--map claim_id="])
    case("--map names the column", script, [f, "--map", "claim_id=Ref"] + asof, 0)
    case("bad --map is blocked", script, [f, "--map", "claim=Ref"] + asof, 2, has=["not a canonical name"])
    badcl = work / "bad-checklist.json"
    badcl.write_text(json.dumps({"version": "x"}))
    case("checklist with no types is blocked", script, [work / "clean.csv", "--checklist", badcl] + asof, 2,
         has=["cannot use the checklist"])
    case("bad --as-of is blocked", script, [work / "clean.csv", "--as-of", "tomorrow"], 2, has=["not YYYY-MM-DD"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
