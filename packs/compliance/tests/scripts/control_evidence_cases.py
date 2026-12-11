#!/usr/bin/env python3
"""Run control-evidence's script on small made-up control lists and evidence folders and compare each exit code.

  control_evidence_cases.py <path to packs/compliance> <parent folder>

A NEW folder <parent>/compliance-control-evidence/ is made (the run refuses if it exists) and filled with control
lists and evidence files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can
also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the
exit code. The last line printed is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All control owners and file contents are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["control_id", "framework", "title", "owner", "frequency", "evidence"]
ASOF = ["--as-of", "2026-12-10"]


def write_csv(path, rows, head=HEAD):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def evid(base, rel, text="made-up evidence content\n"):
    p = base / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return rel


def ctl(cid, freq, evidence, **over):
    row = dict(control_id=cid, framework="SOC 2", title="made-up control", owner="lead@example.com",
               frequency=freq, evidence=evidence)
    row.update(over)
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
    script = (args.pack / "skills" / "control-evidence" / "scripts" / "control_evidence.py").resolve()
    work = args.parent / "compliance-control-evidence"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "--as-of"])

    # --- pass ---
    d = work / "clean"
    rows = [ctl("CC6.1", "quarterly", evid(d, "ev/access-review-2026-10-15.txt")),
            ctl("A.8.13", "weekly", evid(d, "ev/backup-2026-12-08.txt"), framework="ISO 27001"),
            ctl("CC6.2", "annual", "ev/onboarding")]
    evid(d, "ev/onboarding/approvals-2026-03-01.txt")
    evid(d, "ev/onboarding/approvals-2024-03-01.txt")
    f = write_csv(d / "controls.csv", rows)
    case("current evidence passes", script, [f] + ASOF, 0, has=["RESULT pass", "3 current"], lacks=["FAIL", "warn"])
    case("folder counts by newest file", script, [f] + ASOF, 0, has=["approvals-2026-03-01.txt dated 2026-03-01"])

    d = work / "boundary"
    f = write_csv(d / "controls.csv", [ctl("CC7.2", "monthly", evid(d, "ev/siem-2026-11-09.txt"))])
    case("exactly at the limit passes", script, [f] + ASOF, 0, has=["31 of 31 days"])

    d = work / "days"
    f = write_csv(d / "controls.csv", [ctl("CC7.1", "45", evid(d, "ev/scan-20261101.txt"))])
    case("frequency in days and compact date", script, [f] + ASOF, 0, has=["39 of 45 days"])

    d = work / "evdate"
    f = write_csv(d / "controls.csv", [dict(ctl("CC9.2", "annual", evid(d, "ev/vendor-register.txt")),
                                            evidence_date="2026-06-30")], head=HEAD + ["evidence_date"])
    case("evidence_date column dates an undated file", script, [f] + ASOF, 0, has=["evidence_date column"])

    d = work / "json"
    evid(d, "ev/pentest-2026-08.txt")
    (d / "controls.json").write_text(json.dumps({"controls": [
        {"control_id": "CC4.1", "frequency": "annual", "evidence": ["ev/pentest-2026-08.txt"]}]}))
    case("JSON list and month-only date", script, [d / "controls.json"] + ASOF, 0,
         has=["month only, first day used", "RESULT pass"])

    d = work / "na"
    f = write_csv(d / "controls.csv", [ctl("P1.1", "annual", "", applicable="no"),
                                       ctl("CC6.1", "quarterly", evid(d, "ev/review-2026-11-01.txt"), applicable="yes")],
                  head=HEAD + ["applicable"])
    case("not applicable control is skipped, not failed", script, [f] + ASOF, 0,
         has=["skipped as not applicable: P1.1"], lacks=["FAIL"])

    d = work / "custom-id"
    f = write_csv(d / "controls.csv", [ctl("AC-01", "quarterly", evid(d, "ev/review-2026-11-01.txt"))])
    case("custom id is a warning only", script, [f] + ASOF, 0, has=["warn AC-01"])

    d = work / "mapped"
    f = write_csv(d / "controls.csv", [{"Ref": "CC6.1", "Cadence": "quarterly",
                                        "Proof": evid(d, "ev/review-2026-11-01.txt")}], head=["Ref", "Cadence", "Proof"])
    case("--map names odd columns", script, [f, "--map", "control_id=Ref", "--map", "evidence=Proof"] + ASOF, 0,
         has=["control_id=Ref", "evidence=Proof"])

    # --- fail ---
    d = work / "stale"
    f = write_csv(d / "controls.csv", [ctl("CC7.2", "monthly", evid(d, "ev/siem-2026-09-30.txt"))])
    case("stale evidence fails", script, [f] + ASOF, 1, has=["FAIL CC7.2: stale", "71 days old", "limit 31 days"])
    case("grace lets it through", script, [f, "--grace", "45"] + ASOF, 0, has=["71 of 76 days"])

    d = work / "none"
    f = write_csv(d / "controls.csv", [ctl("CC8.1", "quarterly", "")])
    case("no evidence linked fails", script, [f] + ASOF, 1, has=["FAIL CC8.1: no evidence linked"])

    d = work / "missing"
    f = write_csv(d / "controls.csv", [ctl("A.5.15", "quarterly", "ev/signoff-2026-11-02.txt")])
    d.joinpath("ev").mkdir()
    case("missing file fails", script, [f] + ASOF, 1, has=["missing evidence file ev/signoff-2026-11-02.txt"])

    d = work / "empty"
    (d / "ev").mkdir(parents=True)
    (d / "ev" / "log-2026-12-01.txt").write_text("")
    (d / "ev" / "folder").mkdir()
    f = write_csv(d / "controls.csv", [ctl("CC7.3", "monthly", "ev/log-2026-12-01.txt"),
                                       ctl("CC7.4", "monthly", "ev/folder")])
    case("empty file and empty folder fail", script, [f] + ASOF, 1,
         has=["empty evidence file ev/log-2026-12-01.txt", "evidence folder ev/folder is empty"])

    d = work / "future"
    f = write_csv(d / "controls.csv", [ctl("CC6.3", "quarterly", evid(d, "ev/review-2027-01-15.txt"))])
    case("future-dated evidence fails", script, [f] + ASOF, 1, has=["dated 2027-01-15, after 2026-12-10"])

    d = work / "dup"
    e = evid(d, "ev/review-2026-11-01.txt")
    f = write_csv(d / "controls.csv", [ctl("CC6.1", "quarterly", e), ctl("CC6.1", "quarterly", e)])
    case("duplicate control id fails", script, [f] + ASOF, 1, has=["CC6.1: duplicate control id"])

    d = work / "two-paths"
    f = write_csv(d / "controls.csv", [ctl("CC6.6", "quarterly", evid(d, "ev/fw-2026-11-20.txt") + ";" +
                                           evid(d, "ev/vpn-2026-05-01.txt"))])
    case("each linked path must be current", script, [f] + ASOF, 1,
         has=["stale: ev/vpn-2026-05-01.txt"], lacks=["stale: ev/fw-2026-11-20.txt"])

    d = work / "nested"
    evid(d, "ev/changes/2026/q4/tickets-2026-11-15.txt")
    evid(d, "ev/changes/README.txt")
    f = write_csv(d / "controls.csv", [ctl("CC8.1", "quarterly", "ev/changes")])
    case("nested folder is read; undated extra file ignored when current", script, [f] + ASOF, 0,
         has=["tickets-2026-11-15.txt dated 2026-11-15", "undated file(s) in ev/changes ignored"], lacks=["NOT VERIFIED"])

    d = work / "nested-stale"
    evid(d, "ev/changes/tickets-2026-01-15.txt")
    evid(d, "ev/changes/README.txt")
    f = write_csv(d / "controls.csv", [ctl("CC8.1", "quarterly", "ev/changes")])
    case("stale folder with an undated file still fails and names it", script, [f] + ASOF, 1,
         has=["FAIL CC8.1: stale", "NOT VERIFIED CC8.1: ev/changes/README.txt has no date"])

    # --- not verified ---
    d = work / "undated"
    f = write_csv(d / "controls.csv", [ctl("CC9.2", "annual", evid(d, "ev/vendor-register.txt"))])
    case("undated file is not verified", script, [f] + ASOF, 2, has=["NOT VERIFIED CC9.2", "has no date"])
    case("--use-mtime dates it (weak)", script, [f, "--use-mtime", "--as-of", "2099-01-01", "--grace", "40000"], 0,
         has=["modified time (weak)"])

    d = work / "freq"
    f = write_csv(d / "controls.csv", [ctl("A.5.24", "as needed", evid(d, "ev/plan-2026-06-01.txt"))])
    case("unknown frequency is not verified", script, [f] + ASOF, 2, has=["frequency 'as needed' is not known"])

    d = work / "outside"
    (d / "root").mkdir(parents=True)
    evid(d, "secret-2026-11-01.txt")
    f = write_csv(d / "root" / "controls.csv", [ctl("CC6.1", "quarterly", "../secret-2026-11-01.txt")])
    case("path outside the root is not read", script, [f] + ASOF, 2, has=["points outside the evidence root"])

    d = work / "fail-beats-nv"
    f = write_csv(d / "controls.csv", [ctl("CC8.1", "quarterly", ""),
                                       ctl("CC9.2", "annual", evid(d, "ev/vendor-register.txt"))])
    case("a fail with a not verified ends as fail", script, [f] + ASOF, 1, has=["NOT VERIFIED CC9.2", "RESULT fail"])

    # --- blocked ---
    case("no control list", script, [work / "nope.csv"] + ASOF, 2, has=["blocked:"])
    case("folder instead of file", script, [work / "clean"] + ASOF, 2, has=["blocked: no control list file"])
    d = work / "nocol"
    f = write_csv(d / "controls.csv", [{"Name": "x", "Files": "y"}], head=["Name", "Files"])
    case("no control id column", script, [f] + ASOF, 2, has=["columns seen: Name, Files", "blocked: no control id column"])
    d = work / "empty-list"
    f = write_csv(d / "controls.csv", [])
    case("no controls", script, [f] + ASOF, 2, has=["blocked: no controls found"])
    case("bad --as-of", script, [work / "clean" / "controls.csv", "--as-of", "10/12/2026"], 2, has=["blocked:"])
    case("bad --map", script, [work / "clean" / "controls.csv", "--map", "colour=Ref"] + ASOF, 2,
         has=["blocked: fix the --map argument"])
    case("bad --root", script, [work / "clean" / "controls.csv", "--root", work / "no-such-root"] + ASOF, 2,
         has=["blocked:"])
    (work / "bad.json").write_text("{not json")
    case("unreadable JSON", script, [work / "bad.json"] + ASOF, 2, has=["blocked: the control list cannot be read"])

    # --- output file ---
    src = work / "clean" / "controls.csv"
    before = src.read_bytes()
    out = work / "report.csv"
    case("--out writes a new report", script, [src, "--out", out] + ASOF, 0, has=["report written to"])
    case("--out refuses to overwrite", script, [src, "--out", out] + ASOF, 2, has=["never overwrites"])
    case("input left unchanged", script, [src] + ASOF, 0 if src.read_bytes() == before else 99)

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
