#!/usr/bin/env python3
"""Run ticket-triage's script on small made-up ticket exports and compare each exit code with the expected one.

  ticket_triage_cases.py <path to packs/support> <parent folder>

A NEW folder <parent>/support-ticket-triage/ is made (the run refuses if it exists) and filled with CSV and JSON
ticket exports built here. Each check prints one line: ok or BAD, the label, the exit code. A check can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The script exits 1 when any check is wrong. All names and addresses are made up (example.com). No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["ticket_id", "created_at", "first_response_at", "resolved_at", "priority", "subject", "description",
        "requester", "status"]


def ticket(tid, created="2026-12-01 09:00", first="2026-12-01 10:00", resolved="2026-12-01 15:00",
           priority="normal", subject="How do I export my data", body="Where can I find the export",
           who="ann@example.com", status="solved"):
    return dict(ticket_id=tid, created_at=created, first_response_at=first, resolved_at=resolved,
                priority=priority, subject=subject, description=body, requester=who, status=status)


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
    script = (args.pack / "skills" / "ticket-triage" / "scripts" / "ticket_triage.py").resolve()
    work = args.parent / "support-ticket-triage"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "calendar hours"])

    clean = [ticket("C-1"),
             ticket("C-2", subject="Charged twice", body="I was charged twice", priority="high",
                    first="2026-12-01 11:00", resolved="2026-12-02 08:00", who="bo@example.com"),
             ticket("C-3", subject="Login fails", body="cannot log in", priority="urgent", first="2026-12-01 09:30",
                    resolved="2026-12-01 16:00", who="cy@example.com")]
    f = write_csv(work / "clean.csv", clean)
    case("clean export passes", script, [f], 0, has=["RESULT pass", "SLA measured on 3 of 3", "how-to 1"],
         lacks=["FAIL", "REPEAT "])
    case("types tagged from keywords", script, [f], 0, has=["billing 1", "access 1", "how-to 1"])
    case("example rules flagged unverified", script, [f], 0, has=["example values, not verified"])

    f = write_csv(work / "fr.csv", [ticket("F-1", priority="high", first="2026-12-01 15:00")])
    case("first-response breach fails", script, [f], 1, has=["F-1: first-response breach: 6h against 4h for high"])

    f = write_csv(work / "rs.csv", [ticket("R-1", resolved="2026-12-05 09:00")])
    case("resolution breach fails", script, [f], 1, has=["R-1: resolution breach: 96h against 72h for normal"])

    f = write_csv(work / "just-over.csv", [ticket("F-2", priority="high", first="2026-12-01 13:02")])
    case("two minutes over target is still a breach", script, [f], 1,
         has=["F-2: first-response breach: 4.03h against 4h for high"])
    f = work / "multiline.csv"
    f.write_text(",".join(HEAD) + "\n" + 'M-1,2026-12-01 09:00,2026-12-01 10:00,2026-12-01 15:00,normal,'
                 '"Charged twice","line one\nline\x1ctwo",ann@example.com,solved\n')
    case("quoted multi-line body stays one ticket", script, [f], 0, has=["read 1 tickets", "billing 1"])

    f = write_csv(work / "edge.csv", [ticket("E-1", priority="urgent", first="2026-12-01 10:00",
                                             resolved="2026-12-01 17:00")])
    case("exactly on target is not a breach", script, [f], 0, lacks=["breach:"])

    rows = [ticket("O-1", created="2026-12-01 09:00", first="", resolved="", status="open"),
            ticket("O-2", created="2026-12-04 09:00", first="2026-12-04 10:00", resolved="2026-12-04 11:00")]
    f = write_csv(work / "open.csv", rows)
    case("open ticket with no reply breaches to latest time", script, [f], 1,
         has=["O-1: first-response breach: no reply yet", "O-1: resolution breach: still open", "latest timestamp"])
    case("--as-of early keeps open ticket inside target", script, [f, "--as-of", "2026-12-01 12:00"], 0,
         has=["--as-of 2026-12-01 12:00"])
    case("bad --as-of is blocked", script, [f, "--as-of", "next tuesday"], 2, has=["blocked: --as-of"])

    f = write_csv(work / "under.csv", [ticket("U-1", priority="low", subject="Site unreachable",
                                              body="production is down for all users")])
    case("urgent words on low priority fail", script, [f], 1, has=["U-1: under-prioritised: priority low"])
    f = write_csv(work / "urgent-ok.csv", [ticket("U-2", priority="urgent", subject="Outage",
                                                  body="everything is down", first="2026-12-01 09:20",
                                                  resolved="2026-12-01 12:00")])
    case("urgent words on urgent priority pass", script, [f], 0, has=["urgent words: 1"], lacks=["FAIL"])

    rows = [ticket("P-1", priority="p9"), ticket("P-2", priority="")]
    f = write_csv(work / "prio.csv", rows)
    case("unknown and empty priority not verified", script, [f], 2,
         has=["P-1: SLA not measured: priority 'p9' has no SLA target", "P-2: SLA not measured: no priority"])

    f = write_csv(work / "time.csv", [ticket("T-1", first="yesterday-ish")])
    case("unreadable timestamp not verified", script, [f], 2, has=["unreadable first response time"])
    f = write_csv(work / "order.csv", [ticket("T-2", first="2026-11-30 09:00")])
    case("reply before created not verified", script, [f], 2, has=["is before created"])
    f = write_csv(work / "mixed.csv", [ticket("T-3", first="2026-11-30 09:00"),
                                       ticket("T-4", priority="high", first="2026-12-01 18:00")])
    case("fail wins over not verified", script, [f], 1, has=["RESULT fail: 1 problem(s), 1 not verified"])
    f = write_csv(work / "closed.csv", [ticket("T-5", resolved="", status="closed")])
    case("closed with no resolved time not verified", script, [f], 2, has=["status closed but no resolved time"])

    rows = [ticket("Q-1", subject="Refund please", body="please refund", who="acct@example.com"),
            ticket("Q-2", subject="Invoice wrong plan", body="invoice shows old plan", who="ACCT@example.com"),
            ticket("Q-3", subject="Password reset link expired #4411", body="reset link", who="a@example.org"),
            ticket("Q-4", subject="Re: Password reset link expired #9001", body="reset link", who="b@example.org"),
            ticket("Q-5", subject="Thanks", body="just thanks", who="c@example.org")]
    f = write_csv(work / "repeat.csv", rows)
    case("repeats counted, not a failure", script, [f], 0,
         has=["REPEAT acct@example.com / billing: 2 tickets (Q-1, Q-2)",
              "REPEAT subject \"password reset link expired #\": 2 tickets (Q-3, Q-4)",
              "untagged (no type keyword matched): 1: Q-5"])
    case("--repeat-min 3 hides pair of subjects", script, [f, "--repeat-min", "3"], 0,
         has=["0 repeated subject(s)"])

    jt = [{"id": "J-1", "created": "2026-12-01T09:00:00Z", "first_response": "2026-12-01T10:00:00+01:00",
           "resolved": "2026-12-01T12:00:00Z", "priority": "P2", "subject": "App crashes", "body": "crash on open",
           "customer": "dee@example.com", "tags": ["mobile", "ios"]}]
    jf = work / "tickets.json"
    jf.write_text(json.dumps({"tickets": jt}))
    case("json with offsets and alias priority passes", script, [jf], 0, has=["bug 1", "SLA measured on 1 of 1"])
    jl = work / "list.json"
    jl.write_text(json.dumps(jt))
    case("json bare list passes", script, [jl], 0)
    jb = work / "bad.json"
    jb.write_text("{not json")
    case("broken json is blocked", script, [jb], 2, has=["blocked:", "not readable JSON"])

    f = work / "empty.csv"
    f.write_text(",".join(HEAD) + "\n")
    case("no tickets is blocked", script, [f], 2, has=["blocked: no tickets"])
    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])

    head = ["Ref", "Opened On", "First Reply", "Closed On", "Priority", "Subject", "Body", "Who", "Status"]
    rows = [dict(zip(head, [r[h] for h in HEAD])) for r in clean]
    f = write_csv(work / "odd.csv", rows, head)
    case("unmapped id and created is blocked", script, [f], 2, has=["no column for id, created", "columns seen: Ref"])
    case("--map names the columns", script, [f, "--map", "id=Ref", "--map", "created=Opened On",
                                             "--map", "first_response=First Reply", "--map", "resolved=Closed On"], 0)
    case("bad --map name is blocked", script, [f, "--map", "ticket=Ref"], 2, has=["not a canonical name"])
    f2 = write_csv(work / "notext.csv", [{"ticket_id": "N-1", "created_at": "2026-12-01 09:00"}],
                   ["ticket_id", "created_at"])
    case("no text column is blocked", script, [f2], 2, has=["no subject or body column"])

    rf = work / "rules-bad.json"
    rf.write_text(json.dumps({"types": {"value": {}}}))
    case("bad rules file is blocked", script, [work / "clean.csv", "--rules", rf], 2, has=["expected shape"])
    rules = {"types": {"value": {"money": ["charged"]}, "verified": True},
             "urgent": {"value": {"keywords": [], "min_priority": ""}, "verified": True},
             "priorities": {"value": [{"name": "normal", "first_response_hours": "0.5", "resolution_hours": "100"},
                                      {"name": "high", "first_response_hours": "4", "resolution_hours": "24"},
                                      {"name": "urgent", "first_response_hours": "1", "resolution_hours": "8"}],
                            "verified": True}}
    rg = work / "rules-own.json"
    rg.write_text(json.dumps(rules))
    case("own rules change targets and types", script, [work / "clean.csv", "--rules", rg], 1,
         has=["C-1: first-response breach: 1h against 0.5h for normal", "money 1"],
         lacks=["example values, not verified"])

    out = work / "tagged.csv"
    case("--out writes a new file", script, [work / "clean.csv", "--out", out], 0, has=["(new file)"])
    ok = out.exists() and "C-2,billing" in out.read_text()
    RESULTS["run"] += 1
    if not ok:
        RESULTS["wrong"] += 1
        print("BAD --out file holds the tags")
    else:
        print("ok  --out file holds the tags")
    before = (work / "clean.csv").read_text()
    case("--out refuses to overwrite", script, [work / "clean.csv", "--out", work / "clean.csv"], 2,
         has=["already exists"])
    RESULTS["run"] += 1
    if (work / "clean.csv").read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD input left unchanged")
    else:
        print("ok  input left unchanged")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
