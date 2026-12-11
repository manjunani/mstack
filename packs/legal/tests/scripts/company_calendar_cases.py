#!/usr/bin/env python3
"""Run company-calendar's script on small made-up deadline lists and compare each exit code with the expected one.

  company_calendar_cases.py <path to packs/legal> <parent folder>

A NEW folder <parent>/legal-company-calendar/ is made (the run refuses if it exists) and filled with CSV files built
here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case can also require
text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. Some
checks also read a written calendar file or confirm an input file was left unchanged. The script exits 1 when any
check is wrong. All items, authorities and addresses are made up. No network.
"""
import argparse
import csv
import hashlib
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["item", "authority", "due_date", "owner", "status", "done_through"]
ASOF = ["--as-of", "2026-12-10"]


def row(item, due, owner="ops@example.com", authority="Registry (example)", status="", done=""):
    return dict(item=item, authority=authority, due_date=due, owner=owner, status=status, done_through=done)


def write_csv(path, rows, head=HEAD):
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def record(label, problems, text=""):
    RESULTS["run"] += 1
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: {'; '.join(problems)}")
        if text:
            print("    " + "\n    ".join(text.strip().splitlines()[-12:]))
    else:
        print(f"ok  {label}")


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
    record(f"{label} (exit {out.returncode})", problems, text)
    return text


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "company-calendar" / "scripts" / "company_calendar.py").resolve()
    work = args.parent / "legal-company-calendar"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "every 12 months from"])

    clean = [row("Annual return", "yearly 06-30", done="2026-06-30"),
             row("Sales tax return", "quarterly 1/20", owner="finance lead", done="2026-10-20"),
             row("Payroll filing", "monthly 15", done="2026-11-15"),
             row("Licence renewal", "every 24 months from 2025-03-01", done="2025-03-01"),
             row("Trademark renewal", "2027-08-14", status="open")]
    f = write_csv(work / "clean.csv", clean)
    before = digest(f)
    case("clean list passes", script, [f] + ASOF, 0, has=["RESULT pass: 5 items", "DUE SOON 2026-12-15"])

    f = write_csv(work / "overdue-once.csv", [row("Licence renewal", "2026-11-30", status="open")])
    case("overdue one-off fails", script, [f] + ASOF, 1, has=["overdue: due 2026-11-30, 10 days ago"])
    f = write_csv(work / "done-once.csv", [row("Licence renewal", "2026-11-30", status="Renewed")])
    case("one-off marked renewed passes", script, [f] + ASOF, 0, lacks=["FAIL", "overdue:"])
    f = write_csv(work / "old-once.csv", [row("Old filing", "2015-03-31")])
    case("one-off from years ago still overdue", script, [f] + ASOF, 1, has=["overdue: due 2015-03-31"])

    f = write_csv(work / "overdue-rec.csv", [row("Sales tax return", "quarterly 1/20", done="2026-07-20")])
    case("recurring past done_through fails", script, [f] + ASOF, 1, has=["due 2026-10-20 (done through 2026-07-20)"])
    f = write_csv(work / "overdue-every.csv", [row("Certificate", "every 6 months from 2025-01-15", done="2025-07-15")])
    case("every-N-months lists each missed date", script, [f] + ASOF, 1, has=["due 2026-01-15, due 2026-07-15"])

    f = write_csv(work / "no-owner.csv", [row("Annual return", "yearly 06-30", owner="", done="2026-06-30")])
    case("missing owner fails", script, [f] + ASOF, 1, has=["no owner"])
    f = write_csv(work / "no-owner-col.csv", [row("Annual return", "yearly 06-30", done="2026-06-30")],
                  ["item", "authority", "due_date", "done_through"])
    case("no owner column fails every row", script, [f] + ASOF, 1, has=["no owner column", "no owner"])
    f = write_csv(work / "no-date.csv", [row("Annual return", "")])
    case("row with no date or rule fails", script, [f] + ASOF, 1, has=["no due date and no rule"])
    f = write_csv(work / "bad-date.csv", [row("Annual return", "2026-02-30")])
    case("impossible date fails", script, [f] + ASOF, 1, has=["impossible date 2026-02-30"])
    f = write_csv(work / "bad-yearly.csv", [row("Annual return", "yearly 02-30", done="2026-02-28")])
    case("impossible yearly rule fails", script, [f] + ASOF, 1, has=["impossible date in rule"])

    f = write_csv(work / "odd-rule.csv", [row("Data fee", "every year on renewal day")])
    case("unreadable rule is not verified", script, [f] + ASOF, 2, has=["is not one the script reads"])
    f = write_csv(work / "no-done.csv", [row("Annual accounts", "yearly 09-30")])
    case("recurring row without done_through is not verified", script, [f] + ASOF, 2,
         has=["occurrence due 2026-09-30 cannot be judged"])
    f = write_csv(work / "mixed.csv", [row("Annual accounts", "yearly 09-30"), row("Filing", "2026-11-01")])
    case("fail outranks not verified", script, [f] + ASOF, 1, has=["1 not verified"])

    f = write_csv(work / "soon.csv", [row("Insurance renewal", "2026-12-20", status="open")])
    case("due soon is listed and passes", script, [f] + ASOF, 0, has=["DUE SOON 2026-12-20 (in 10 days)"])
    case("--within 5 leaves it out", script, [f, "--within", "5"] + ASOF, 0, lacks=["DUE SOON"])
    f = write_csv(work / "weekend.csv", [row("Return", "2026-12-12", status="open")])
    case("--weekend next moves Saturday to Monday", script, [f, "--weekend", "next"] + ASOF, 0,
         has=["DUE SOON 2026-12-14", "moved to Monday"])
    f = write_csv(work / "leap.csv", [row("Leap filing", "yearly 02-29", done="2026-02-28")])
    case("yearly 02-29 falls on 02-28", script, [f] + ASOF, 0, has=["falls on 02-28"])

    f = write_csv(work / "dropped.csv", [row("Old licence", "2026-01-01", status="n/a"),
                                         row("Annual return", "yearly 06-30", done="2026-06-30")])
    case("dropped row is skipped", script, [f] + ASOF, 0, has=["skipped"], lacks=["FAIL"])
    f = write_csv(work / "all-dropped.csv", [row("Old licence", "2026-01-01", status="dropped")])
    case("all rows dropped is a pass with reason", script, [f] + ASOF, 0, has=["nothing to check"])
    f = write_csv(work / "dup.csv", [row("Annual return", "yearly 06-30", done="2026-06-30"),
                                     row("Annual return", "yearly 06-30", done="2026-06-30"),
                                     row("Payroll", "monthly 15", authority="", done="2026-11-15")])
    case("duplicates and missing authority warn", script, [f] + ASOF, 0, has=["same item and authority as row 2",
                                                                            "no authority named"])
    f = write_csv(work / "rule-col.csv", [dict(item="VAT", agency="Tax office (example)", rule="quarterly 1/last",
                                               who="finance lead", last_done="2026-10-31")],
                  ["item", "agency", "rule", "who", "last_done"])
    case("separate rule column and aliases", script, [f] + ASOF, 0, has=["rule='rule'", "owner='who'"])

    f = write_csv(work / "q-last.csv", [row("VAT", "quarterly 3/last", done="2026-09-30")])
    out_csv = work / "q-last-calendar.csv"
    case("--out writes a new csv", script, [f, "--out", out_csv, "--horizon", "120"] + ASOF, 0, has=["wrote 2 dates"])
    text = out_csv.read_text() if out_csv.exists() else ""
    record("calendar csv holds 2026-12-31", [] if "2026-12-31,VAT" in text else ["2026-12-31 not in file"], text)
    out_ics = work / "cal.ics"
    case("--out writes a new ics", script, [work / "clean.csv", "--out", out_ics] + ASOF, 0, has=["(new file)"])
    text = out_ics.read_text() if out_ics.exists() else ""
    record("ics has events", [] if text.count("BEGIN:VEVENT") >= 5 and "DTSTART;VALUE=DATE:20261215" in text
           else ["ics events missing"], text)
    keep = digest(out_ics) if out_ics.exists() else ""
    case("existing --out is blocked", script, [work / "clean.csv", "--out", out_ics] + ASOF, 2, has=["exists"])
    record("existing --out left unchanged", [] if out_ics.exists() and digest(out_ics) == keep else ["file changed"])
    case("--out with other suffix is blocked", script, [work / "clean.csv", "--out", work / "cal.txt"] + ASOF, 2,
         has=["must end in .csv or .ics"])

    case("missing file is blocked", script, [work / "nope.csv"] + ASOF, 2, has=["does not exist"])
    f = write_csv(work / "empty.csv", [])
    case("header only is blocked", script, [f] + ASOF, 2, has=["no deadline rows"])
    case("bad --as-of is blocked", script, [work / "clean.csv", "--as-of", "10/12/2026"], 2, has=["not a date"])
    f = write_csv(work / "odd-head.csv", [{"Obligation": "Annual return", "Body": "Registry (example)",
                                           "When": "yearly 06-30", "Who": "ops@example.com",
                                           "Through": "2026-06-30"}],
                  ["Obligation", "Body", "When", "Who", "Through"])
    case("unknown columns are blocked", script, [f] + ASOF, 2, has=["columns seen: Obligation", "--map item="])
    case("--map names the columns", script, [f, "--map", "item=Obligation", "--map", "due_date=When",
                                             "--map", "done_through=Through"] + ASOF, 0)
    case("bad --map is blocked", script, [f, "--map", "thing=Obligation"] + ASOF, 2, has=["not a canonical name"])

    record("input csv never changed", [] if digest(work / "clean.csv") == before else ["clean.csv changed"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
