#!/usr/bin/env python3
"""Run batch-record-check's script on small made-up batch records and compare each exit code with the expected one.

  batch_record_check_cases.py <path to packs/pharma> <parent folder>

A NEW folder <parent>/pharma-batch-record-check/ is made (the run refuses if it exists) and filled with CSV batch
records built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require
text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code.
The script exits 1 when any case is wrong. All steps, initials and values are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["step", "description", "status", "performed_by", "performed_at", "verification_required", "verified_by",
        "verified_at", "value", "unit", "lower_limit", "upper_limit", "deviation", "comment"]


def step(n, minute, value="", lo="", hi="", req="N", by="AK", vby="", vat="", status="done", **over):
    """One correct step performed at 08:<minute>; keyword arguments override a column."""
    row = dict(step=str(n), description=f"Example step {n}", status=status, performed_by=by,
               performed_at=f"2026-11-03 08:{minute:02d}", verification_required=req, verified_by=vby,
               verified_at=vat, value=value, unit="kg" if value else "", lower_limit=lo, upper_limit=hi,
               deviation="", comment="")
    if req == "Y" and not vby and "verified_by" not in over:
        row["verified_by"] = "BT"
        row["verified_at"] = f"2026-11-03 08:{minute + 1:02d}"
    row.update(over)
    return row


def clean():
    return [step(1, 0, req="Y"), step(2, 10, value="25.00", lo="24.75", hi="25.25", req="Y"),
            step(3, 20), step(4, 30, value="14.8", lo="12.0", hi="16.0")]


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
        fits = {0: last == "RESULT pass", 1: last.startswith("RESULT fail"),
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
    script = (args.pack / "skills" / "batch-record-check" / "scripts" / "batch_record_check.py").resolve()
    work = args.parent / "pharma-batch-record-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "21 CFR 211.188"])

    f = write_csv(work / "clean.csv", clean())
    case("clean record passes", script, [f], 0, has=["RESULT pass", "Qualified Person", "verified=False"],
         lacks=["FAIL"])
    before = f.read_bytes()
    case("input left unchanged", script, [f], 0)
    if f.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    rows = clean()
    rows[2]["performed_by"] = ""
    case("unsigned step fails", script, [write_csv(work / "unsigned.csv", rows)], 1,
         has=["step 3 (row 4): not signed"])

    rows = clean()
    rows[2]["status"] = "pending"
    case("pending step is not performed", script, [write_csv(work / "pending.csv", rows)], 1,
         has=["step 3 (row 4): not performed (status 'pending')"])

    rows = clean()
    rows[2]["status"] = ""
    case("blank status with performer and time counts as performed", script,
         [write_csv(work / "blank-status.csv", rows)], 0, lacks=["FAIL"])
    rows[2]["performed_by"] = ""
    rows[2]["performed_at"] = ""
    case("blank status, no performer, no time is not performed", script,
         [write_csv(work / "blank-row.csv", rows)], 1, has=["step 3 (row 4): not performed (no status"])

    rows = clean()
    rows[1]["verified_by"] = ""
    rows[1]["verified_at"] = ""
    case("missing second person fails", script, [write_csv(work / "noverify.csv", rows)], 1,
         has=["step 2 (row 3): second-person verification required"])

    rows = clean()
    rows[0]["verified_by"] = "ak"
    case("same person verifying fails", script, [write_csv(work / "same.csv", rows)], 1,
         has=["verified by the same person who performed it"])

    rows = clean()
    rows[0]["verified_at"] = "2026-11-03 07:55"
    case("verified before performed fails", script, [write_csv(work / "vbefore.csv", rows)], 1,
         has=["verified_at 2026-11-03 07:55 is before performed_at"])

    rows = clean()
    rows[3]["value"] = "16.5"
    case("out of limit without deviation fails", script, [write_csv(work / "oos.csv", rows)], 1,
         has=["value 16.5 outside 12.0..16.0 kg with no deviation reference"])

    rows = clean()
    rows[3]["value"] = "16.5"
    rows[3]["deviation"] = "DEV-0217"
    case("out of limit with deviation is review, pass", script, [write_csv(work / "oos-dev.csv", rows)], 0,
         has=["REVIEW step 4", "DEV-0217"], lacks=["FAIL"])

    rows = clean()
    rows[3]["value"] = "16.0"
    case("value on the limit is inside", script, [write_csv(work / "edge.csv", rows)], 0, lacks=["FAIL"])

    rows = clean()
    rows[3]["value"] = "11.9"
    rows[3]["deviation"] = "see note"
    case("odd deviation reference warns", script, [write_csv(work / "oddref.csv", rows)], 0,
         has=["does not match the example pattern"])

    rows = clean()
    rows[1]["value"] = ""
    case("limit with no value fails", script, [write_csv(work / "novalue.csv", rows)], 1,
         has=["step 2 (row 3): limits 24.75..25.25 set but no value recorded"])

    rows = clean()
    rows[3]["performed_at"] = "2026-11-03 08:15"
    case("time out of order fails", script, [write_csv(work / "order.csv", rows)], 1,
         has=["step 4 (row 5): performed_at 2026-11-03 08:15 is before step 3"])

    rows = clean() + [step(3, 40)]
    case("duplicate step fails", script, [write_csv(work / "dup.csv", rows)], 1,
         has=["duplicate step id, also on row 4"])

    rows = clean() + [step(5, 40, status="n/a", by="", performed_at="")]
    case("N/A without reason fails", script, [write_csv(work / "na.csv", rows)], 1,
         has=["step 5 (row 6): marked N/A with no comment or deviation reference"])
    rows[-1]["comment"] = "Product code has no coating step"
    case("N/A with comment passes", script, [write_csv(work / "na-ok.csv", rows)], 0)

    rows = clean()
    rows[3]["value"] = "about 15"
    case("unreadable value is not verified", script, [write_csv(work / "badvalue.csv", rows)], 2,
         has=["value 'about 15' is not a number"])

    rows = clean()
    rows[2]["performed_at"] = "third of Nov"
    case("unreadable time is not verified", script, [write_csv(work / "badtime.csv", rows)], 2,
         has=["'third of Nov' is not a readable time"])

    head = [h for h in HEAD if h != "verification_required"]
    f = write_csv(work / "noreq.csv", clean(), head)
    case("no requirement column is not verified", script, [f], 2,
         has=["second-person requirement", "RESULT not verified"])
    case("--verify-all needs a verifier on every step", script, [f, "--verify-all"], 1,
         has=["step 3 (row 4): second-person verification required"])
    case("--verify-steps names the steps", script, [f, "--verify-steps", "1,2"], 0)

    rows = clean()
    rows[2]["status"] = "pending"
    rows[3]["value"] = "x"
    case("fail outranks not verified", script, [write_csv(work / "mixed.csv", rows)], 1,
         has=["NOT VERIFIED step 4", "FAIL step 3"])

    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])
    empty = work / "empty.csv"
    empty.write_text(",".join(HEAD) + "\n")
    case("no steps is blocked", script, [empty], 2, has=["blocked: no steps"])
    case("folder is blocked", script, [work], 2, has=["is a folder"])

    head = ["Step #", "Done By", "When", "Status"]
    rows = [{"Step #": "1", "Done By": "AK", "When": "2026-11-03 08:00", "Status": "done"},
            {"Step #": "2", "Done By": "AK", "When": "2026-11-03 08:10", "Status": "done"}]
    f = write_csv(work / "odd-headers.csv", rows, head)
    case("unknown headers are blocked", script, [f], 2, has=["columns seen: Step #", "--map performed_at="])
    case("--map names the columns", script,
         [f, "--map", "step=Step #", "--map", "performed_by=Done By", "--map", "performed_at=When", "--verify-all"],
         2, has=["second person required but the file has no verified_by column"])
    case("bad --map is blocked", script, [f, "--map", "who=Done By"], 2, has=["not a canonical name"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
