#!/usr/bin/env python3
"""Run audit-trail-check's script on small made-up audit trail exports and compare each exit code with the expected one.

  audit_trail_check_cases.py <path to packs/pharma> <parent folder>

A NEW folder <parent>/pharma-audit-trail-check/ is made (the run refuses if it exists) and filled with CSV and JSON
trails built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text
in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The last
line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All users, records and values are made
up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["seq", "timestamp", "user", "record_id", "field", "action", "old_value", "new_value", "reason"]


def entry(seq, ts, user, rec, field, action, old, new, reason=""):
    return dict(zip(HEAD, [str(seq), ts, user, rec, field, action, old, new, reason]))


def clean_rows():
    return [
        entry(1, "2026-11-02T09:00:00Z", "r.iyer", "SMP-1", "assay", "create", "", "98.7"),
        entry(2, "2026-11-02T09:30:00Z", "t.okafor", "SMP-1", "assay", "modify", "98.7", "99.1", "transcription error"),
        entry(3, "2026-11-02T10:00:00Z", "r.iyer", "SMP-1", "status", "create", "", "pending"),
        entry(4, "2026-11-02T11:00:00Z", "t.okafor", "SMP-1", "status", "modify", "pending", "approved", "QA review"),
        entry(5, "2026-11-02T12:00:00Z", "r.iyer", "SMP-2", "assay", "create", "", "101.0"),
        entry(6, "2026-11-02T12:30:00Z", "r.iyer", "SMP-2", "assay", "delete", "101.0", "", "sample spilled, retest"),
    ]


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
    script = (args.pack / "skills" / "audit-trail-check" / "scripts" / "audit_trail_check.py").resolve()
    work = args.parent / "pharma-audit-trail-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "21 CFR Part 11"])

    f = write_csv(work / "clean.csv", clean_rows())
    case("clean trail passes", script, [f], 0, has=["RESULT pass", "checked 6 entries", "not verified against"],
         lacks=["FAIL"])
    before = f.read_bytes()
    case("input is not changed", script, [f], 0)
    if f.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file was changed")

    rows = clean_rows()
    rows[1]["user"] = ""
    case("missing user fails", script, [write_csv(work / "no-user.csv", rows)], 1, has=["no user (who)"])

    rows = clean_rows()
    rows[2]["timestamp"] = ""
    case("missing timestamp fails", script, [write_csv(work / "no-time.csv", rows)], 1, has=["no timestamp (when)"])

    rows = clean_rows()
    rows[3]["reason"] = ""
    case("modify without reason fails", script, [write_csv(work / "no-reason.csv", rows)], 1,
         has=["row 5 (seq 4): modify of SMP-1.status has no reason (why)"])

    rows = clean_rows()
    rows[5]["old_value"] = ""
    case("delete without old value fails", script, [write_csv(work / "del-no-old.csv", rows)], 1,
         has=["delete without the old value"])

    rows = clean_rows()
    rows[1]["old_value"] = rows[1]["new_value"] = ""
    case("modify with no values fails", script, [write_csv(work / "mod-empty.csv", rows)], 1,
         has=["no old and no new value"])

    rows = clean_rows()
    rows[3]["user"] = "Admin"
    case("generic user fails", script, [write_csv(work / "generic.csv", rows)], 1,
         has=["'Admin' is a generic or shared ID"])
    case("--allow-user keeps a named account", script, [work / "generic.csv", "--allow-user", "admin"], 0)

    rows = clean_rows()
    del rows[2]
    case("sequence gap fails", script, [write_csv(work / "gap.csv", rows)], 1, has=["sequence gap: entry 3 missing"])

    rows = clean_rows()
    rows[3]["seq"] = "3"
    case("duplicate sequence fails", script, [write_csv(work / "dup.csv", rows)], 1,
         has=["sequence number 3 is used more than once"])

    rows = clean_rows()
    rows[4]["timestamp"] = "2026-11-02T08:00:00Z"
    case("out of order fails", script, [write_csv(work / "order.csv", rows)], 1, has=["out of order: row 6 (seq 5)"])

    rows = clean_rows()
    rows[3]["old_value"] = "on hold"
    case("change outside the trail fails", script, [write_csv(work / "outside.csv", rows)], 1,
         has=["outside the trail: SMP-1.status was 'pending'"])

    rows = clean_rows()
    rows[4]["timestamp"] = "2026-11-05T12:00:00Z"
    rows[5]["timestamp"] = "2026-11-05T12:30:00Z"
    f = write_csv(work / "long-gap.csv", rows)
    case("long gap warns by default", script, [f], 0, has=["WARN time gap of 73.0 h"])
    case("long gap fails with --max-gap-hours", script, [f, "--max-gap-hours", "24"], 1, has=["limit 24 h"])

    rec = work / "current-ok.csv"
    write_csv(rec, [{"record_id": "SMP-1", "field": "assay", "value": "99.1"},
                    {"record_id": "SMP-1", "field": "status", "value": "approved", "last_modified": "2026-11-02T11:00:00Z"}],
              ["record_id", "field", "value", "last_modified"])
    case("matching records pass", script, [work / "clean.csv", "--records", rec], 0, has=["compared 2 current values"])

    rec = work / "current-format.csv"
    write_csv(rec, [{"record_id": "SMP-1", "field": "assay", "value": "99.10"}], ["record_id", "field", "value"])
    case("same number written differently passes", script, [work / "clean.csv", "--records", rec], 0,
         lacks=["outside the trail"])

    rec = work / "current-bad.csv"
    write_csv(rec, [{"record_id": "SMP-1", "field": "assay", "value": "97.0"}], ["record_id", "field", "value"])
    case("current value not in trail fails", script, [work / "clean.csv", "--records", rec], 1,
         has=["SMP-1.assay is '97.0' now"])

    rec = work / "current-late.csv"
    write_csv(rec, [{"record_id": "SMP-1", "field": "status", "value": "approved", "last_modified": "2026-11-03T08:00:00Z"}],
              ["record_id", "field", "value", "last_modified"])
    case("record modified after trail fails", script, [work / "clean.csv", "--records", rec], 1,
         has=["after its last trail entry"])

    rec = work / "current-unknown.csv"
    write_csv(rec, [{"record_id": "SMP-9", "field": "assay", "value": "88.0"}], ["record_id", "field", "value"])
    case("record with no trail is not verified", script, [work / "clean.csv", "--records", rec], 2,
         has=["SMP-9.assay has no entry in the trail"])

    rows = clean_rows()
    f = write_csv(work / "no-reason-col.csv", rows, [h for h in HEAD if h != "reason"])
    case("no reason column is not verified", script, [f], 2, has=["no reason column"])

    rows = clean_rows()
    rows[2]["timestamp"] = "yesterday"
    case("unreadable timestamp is not verified", script, [write_csv(work / "bad-time.csv", rows)], 2,
         has=["unreadable timestamp yesterday"])

    rows = clean_rows()
    f = write_csv(work / "no-seq.csv", rows, [h for h in HEAD if h != "seq"])
    case("no sequence column warns and passes", script, [f], 0, has=["no sequence column"])

    j = work / "trail.json"
    j.write_text(json.dumps({"entries": [{k: v for k, v in r.items()} for r in clean_rows()]}))
    case("json trail passes", script, [j], 0, has=["checked 6 entries"])

    head = ["Audit No", "When", "Changed By", "Object", "Field", "Action", "Old", "New", "Comment"]
    rows = [dict(zip(head, [r[h] for h in HEAD])) for r in clean_rows()]
    f = write_csv(work / "odd.csv", rows, head)
    case("unmapped columns are blocked", script, [f], 2, has=["columns seen: Audit No", "blocked: cannot find"])
    case("--map names the columns", script,
         [f, "--map", "timestamp=When", "--map", "record_id=Object", "--map", "seq=Audit No"], 0)
    case("bad --map is blocked", script, [f, "--map", "who=Changed By"], 2, has=["not a canonical name"])

    empty = write_csv(work / "empty.csv", [])
    case("empty export is blocked", script, [empty], 2, has=["blocked: no entries"])
    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
