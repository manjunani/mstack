#!/usr/bin/env python3
"""Run phi-scan's script on small made-up data files and logs and compare each exit code with the expected one.

  phi_scan_cases.py <path to packs/health> <parent folder>

A NEW folder <parent>/health-phi-scan/ is made (the run refuses if it exists) and filled with CSV, JSON, JSONL and
log files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require
text in the output, or forbid it (the full values planted in the files are forbidden everywhere: the script prints
shapes only), and the last line must be a RESULT or blocked line that fits the exit code. The script exits 1 when
any case is wrong. All names, numbers and addresses are made up (example.com / example.org, 555 phone numbers,
192.0.2.x test addresses). No network.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
SECRETS = ["Alex Example", "Sam Sample", "1991-04-12", "30301", "555-0142", "riley.example@example.org",
           "123-45-6789", "A1234567", "192.0.2.44", "742 Maple Street", "MBR-778812", "1931"]


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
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
        for s in SECRETS:
            if s in out.stdout:
                problems.append(f"printed a full value {s!r}")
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
    script = (args.pack / "skills" / "phi-scan" / "scripts" / "phi_scan.py").resolve()
    work = args.parent / "health-phi-scan"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    asof = ["--as-of", "2026-12-10"]

    case("help", script, ["--help"], 0, has=["Exit codes", "Safe Harbor"])

    clean = write(work / "clean/visits.csv", "study_id,visit_year,age,diagnosis_code,zip,length_of_stay\n"
                  "S-101,2025,44,E11.9,303,2\nS-102,2025,90+,I10,303,5\nS-103,2024,61,J45.909,941,1\n")
    case("de-identified CSV passes", script, [clean] + asof, 0, has=["RESULT pass", "read 1 of 1"])

    f = write(work / "name/a.csv", "study_id,patient_name\nS-1,Alex Example\nS-2,Sam Sample\n")
    case("name column fails", script, [f] + asof, 1, has=['column "patient_name"', "(A) names", "Xxxx Xxxxxxx"])

    f = write(work / "emptyname/a.csv", "study_id,first_name\nS-1,\nS-2,\n")
    case("empty name column passes", script, [f] + asof, 0)

    f = write(work / "drug/a.csv", "drug_name,test_name\nmetformin,HbA1c\n")
    case("drug_name and test_name are not names", script, [f] + asof, 0)

    f = write(work / "dob/a.csv", "id,dob\n1,1991-04-12\n")
    case("full birth date fails", script, [f] + asof, 1, has=['column "dob"', "9999-99-99"])

    f = write(work / "year/a.csv", "id,birth_year\n1,1975\n")
    case("birth year alone passes", script, [f] + asof, 0)

    f = write(work / "oldyear/a.csv", "id,birth_year\n1,1931\n")
    case("birth year over 89 fails", script, [f] + asof, 1, has=["over 89"])

    f = write(work / "age/a.csv", "id,age\n1,92\n2,40\n")
    case("age over 89 fails at its row", script, [f] + asof, 1, has=["age over the limit", "row 2"], lacks=["row 3"])

    f = write(work / "zip5/a.csv", "id,zip\n1,30301\n")
    case("five-digit ZIP fails", script, [f] + asof, 1, has=["ZIP code"])

    f = write(work / "zip3r/a.csv", "id,zip\n1,036\n")
    case("restricted 3-digit ZIP fails", script, [f] + asof, 1, has=["restricted 3-digit"])

    f = write(work / "addr/a.csv", "id,comment\n1,lives at 742 Maple Street near the park\n")
    case("street address in a value fails", script, [f] + asof, 1, has=["street address", "by value"])

    f = write(work / "phone/a.csv", "id,contact\n1,(404) 555-0142\n")
    case("phone by value fails", script, [f] + asof, 1, has=["telephone", "by value"])

    f = write(work / "email/a.csv", "id,contact_info\n1,riley.example@example.org\n")
    case("email by value fails", script, [f] + asof, 1, has=["email address"])

    f = write(work / "visit/a.csv", "id,created\n1,2025-03-04\n")
    case("full date in any column fails", script, [f] + asof, 1, has=["date more exact than the year", "by value"])

    f = write(work / "allow/a.csv", "study_id,member_id\nS-1,MBR-778812\n")
    case("member id fails", script, [f] + asof, 1, has=["health plan beneficiary"])
    case("allowed column passes and is listed", script, [f, "--allow-column", "member_id"] + asof, 0,
         has=['ALLOWED column "member_id"'])

    log = write(work / "logs/app.log",
                "2026-12-01T09:00:01Z INFO server started on port 8080\n"
                "2026-12-01T09:01:12Z ERROR lookup failed for mrn=A1234567\n"
                "2026-12-01T09:01:13Z WARN retry from client 192.0.2.44\n"
                "2026-12-01T09:02:40Z INFO sent reminder to riley.example@example.org\n"
                "2026-12-01T09:03:00Z ERROR payload rejected: ssn 123-45-6789\n")
    case("log: mrn label, ip, email, ssn by line", script, [log] + asof, 1,
         has=["medical record number by label", "line 2", "IP address", "line 3", "email address", "line 4",
              "social security number", "line 5"])

    quiet = write(work / "quietlog/app.log", "2026-12-01T09:00:01Z INFO started\n2026-12-01T09:00:05Z GET /health 200\n")
    case("log timestamps are not dates of a person", script, [quiet] + asof, 0)

    dlog = write(work / "doblog/app.log", "2026-12-01T09:00:01Z DEBUG intake dob=1991-04-12 ok\n")
    case("labelled dob in a log fails", script, [dlog] + asof, 1, has=["date more exact than the year by label"])

    js = write(work / "json/p.json", json.dumps([{"id": "S-1", "contact": {"email": "riley.example@example.org"}},
                                                 {"id": "S-2", "visit_year": 2025}]))
    case("JSON nested key fails", script, [js] + asof, 1, has=['column "email"', "item 1"], lacks=["item 2"])

    jl = write(work / "jsonl/p.jsonl", '{"id": "S-1", "first_name": "Alex Example"}\n{"id": "S-2"}\n')
    case("JSONL key fails at its line", script, [jl] + asof, 1, has=['column "first_name"', "line 1"])

    badjson = write(work / "badjson/p.json", "{not json")
    case("broken JSON is not verified", script, [badjson] + asof, 2, has=["NOT VERIFIED", "not valid JSON"])

    mixed = work / "mixed"
    write(mixed / "visits.csv", "study_id,visit_year\nS-1,2025\n")
    (mixed / "scan.pdf").write_bytes(b"%PDF-1.4 made-up")
    case("unread pdf beside a clean file is not verified", script, [mixed] + asof, 2,
         has=["NOT VERIFIED", "scan.pdf", "RESULT not verified"])

    both = work / "both"
    write(both / "a.csv", "id,dob\n1,1991-04-12\n")
    (both / "b.xlsx").write_bytes(b"PK made-up")
    case("finding plus unread file is a fail that lists the unread", script, [both] + asof, 1,
         has=["NOT VERIFIED", "b.xlsx", "RESULT fail"])

    binary = write(work / "bin/x.log", "")
    binary.write_bytes(b"\xff\xfe\x00bad")
    case("non-UTF-8 log is not verified", script, [binary] + asof, 2, has=["not UTF-8"])

    free = write(work / "free/a.csv", "id,notes\n1,patient reported feeling better after the second visit this week\n")
    case("free-text column warns but passes", script, [free] + asof, 0, has=["WARN", "free text"])

    case("missing path is blocked", script, [work / "nope.csv"], 2, has=["blocked: not found"])
    (work / "emptydir").mkdir()
    case("empty folder is blocked", script, [work / "emptydir"], 2, has=["blocked: no files"])
    badrules = write(work / "rules/bad.json", "{")
    case("unreadable rules are blocked", script, [clean, "--rules", badrules], 2, has=["blocked: rules"])

    rep = work / "out/report.json"
    rep.parent.mkdir()
    case("report written with shapes only", script, [f"{work}/name/a.csv", "--report", rep] + asof, 1,
         has=["report written"])
    ok = rep.exists() and "Alex Example" not in rep.read_text() and "Xxxx Xxxxxxx" in rep.read_text()
    RESULTS["run"] += 1
    if ok:
        print("ok  report file holds shapes, no values")
    else:
        RESULTS["wrong"] += 1
        print("BAD report file missing or holds a value")
    case("existing report file is refused", script, [clean, "--report", rep] + asof, 2, has=["blocked:", "exists"])

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
