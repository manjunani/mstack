#!/usr/bin/env python3
"""Run access-review's script on small made-up access lists, rosters and role matrices, and compare each exit code
with the expected one.

  access_review_cases.py <path to packs/compliance> <parent folder>

A NEW folder <parent>/compliance-access-review/ is made (the run refuses if it exists) and filled with CSV files
built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in the
output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The last line
of this script is "<n> checks, <w> wrong"; it exits 1 when any case is wrong. All names are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
ASOF = ["--as-of", "2026-12-10"]

ROSTER = [
    dict(email="a.field@example.com", name="Ana Field", job_role="Engineer", status="active", end_date=""),
    dict(email="b.moss@example.com", name="Ben Moss", job_role="Engineer", status="active", end_date=""),
    dict(email="c.reyes@example.com", name="Cara Reyes", job_role="Sales", status="active", end_date=""),
    dict(email="d.lund@example.com", name="Dev Lund", job_role="Engineer", status="leaver", end_date="2026-11-14"),
    dict(email="e.park@example.com", name="Eli Park", job_role="IT Admin", status="active", end_date=""),
]
ROLES = [
    dict(job_role="Engineer", system="github", entitlement="write"),
    dict(job_role="Engineer", system="aws", entitlement="ReadOnlyAccess;DeveloperAccess"),
    dict(job_role="Sales", system="crm", entitlement="user"),
    dict(job_role="IT Admin", system="github", entitlement="admin"),
    dict(job_role="IT Admin", system="aws", entitlement="*"),
    dict(job_role="IT Admin", system="crm", entitlement="admin"),
]
CLEAN = [
    dict(system="github", user="a.field@example.com", entitlement="write", status="enabled", approved_by=""),
    dict(system="github", user="b.moss@example.com", entitlement="write", status="enabled", approved_by=""),
    dict(system="aws", user="a.field@example.com", entitlement="DeveloperAccess", status="enabled", approved_by=""),
    dict(system="aws", user="e.park@example.com", entitlement="AdministratorAccess", status="enabled",
         approved_by="Security lead"),
    dict(system="crm", user="c.reyes@example.com", entitlement="user", status="enabled", approved_by=""),
]


def write(path, rows, head=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    head = head or list(rows[0].keys())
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
    script = (args.pack / "skills" / "access-review" / "scripts" / "access_review.py").resolve()
    work = args.parent / "compliance-access-review"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    roster = write(work / "roster.csv", ROSTER)
    roles = write(work / "roles.csv", ROLES)
    base = ["--roster", roster, "--roles", roles] + ASOF

    def run(label, rows, want, has=(), lacks=(), extra=(), head=None):
        f = write(work / f"{label.replace(' ', '-')}.csv", rows, head)
        case(label, script, ["--access", f] + base + list(extra), want, has, lacks)

    case("help", script, ["--help"], 0, has=["Exit codes", "beyond role"])

    run("clean lists pass", CLEAN, 0, has=["RESULT pass", "5 enabled", "approved by Security lead"],
        lacks=["FAIL"])

    rows = CLEAN + [dict(system="github", user="d.lund@example.com", entitlement="write", status="enabled")]
    run("leaver with enabled account fails", rows, 1, has=["FAIL LEAVER github d.lund@example.com", "1 leaver"])

    rows = CLEAN + [dict(system="github", user="d.lund@example.com", entitlement="write", status="disabled")]
    run("leaver with disabled account passes", rows, 0, has=["1 disabled skipped"], lacks=["LEAVER"])

    r2 = [dict(p) for p in ROSTER]
    r2[1]["end_date"] = "2026-12-01"
    roster2 = write(work / "roster-enddate.csv", r2)
    f = write(work / "end-date.csv", CLEAN)
    case("end date before as-of counts as leaver", script,
         ["--access", f, "--roster", roster2, "--roles", roles] + ASOF, 1,
         has=["LEAVER github b.moss@example.com", "status still says active"])
    r3 = [dict(p) for p in ROSTER]
    r3[1]["end_date"] = "2026-12-20"
    roster3 = write(work / "roster-soon.csv", r3)
    case("end date after as-of is info only", script,
         ["--access", f, "--roster", roster3, "--roles", roles] + ASOF, 0, has=["leaves on 2026-12-20"])

    rows = CLEAN + [dict(system="github", user="c.reyes@example.com", entitlement="write", status="enabled")]
    run("entitlement beyond role fails", rows, 1, has=["BEYOND ROLE github c.reyes@example.com", "nothing"])

    rows = CLEAN + [dict(system="aws", user="b.moss@example.com", entitlement="ReadOnlyAccess; PowerUserAccess",
                         status="enabled")]
    run("one of two split entitlements beyond role", rows, 1, has=["PowerUserAccess is not allowed"],
        lacks=["ReadOnlyAccess is not allowed"])

    rows = [dict(r) for r in CLEAN]
    rows[3]["approved_by"] = ""
    run("admin without approval fails", rows, 1, has=["ADMIN NO APPROVAL aws e.park@example.com"],
        lacks=["BEYOND ROLE"])

    appr = write(work / "approvals.csv", [
        dict(system="aws", user="e.park@example.com", entitlement="AdministratorAccess", approved_by="CISO",
             expires="2027-01-31"),
        dict(system="aws", user="ops-shared@example.com", entitlement="", approved_by="Ops lead", expires=""),
    ])
    run("admin approved in approvals file passes", rows, 0, extra=["--approvals", appr], has=["approved by CISO"])

    old = write(work / "approvals-expired.csv", [
        dict(system="aws", user="e.park@example.com", entitlement="AdministratorAccess", approved_by="CISO",
             expires="2026-10-31")])
    run("expired approval counts as none", rows, 1, extra=["--approvals", old], has=["expired 2026-10-31"])

    rows2 = CLEAN + [dict(system="github", user="b.moss@example.com", entitlement="org-owner", status="enabled")]
    run("admin word in entitlement beyond role gives both", rows2, 1,
        has=["BEYOND ROLE github b.moss", "ADMIN NO APPROVAL github b.moss"])

    rows = CLEAN + [dict(system="aws", user="ops-shared@example.com", entitlement="PowerUserAccess", status="enabled")]
    run("shared account by name fails", rows, 1, has=["FAIL SHARED aws ops-shared@example.com"])
    run("shared account with approval passes", rows, 0, extra=["--approvals", appr],
        has=["shared account with PowerUserAccess, approved by Ops lead"])

    head = ["system", "user", "entitlement", "status", "approved_by", "account_type"]
    rows = CLEAN + [dict(system="aws", user="x.k9@example.com", entitlement="ReadOnlyAccess", status="enabled",
                         account_type="shared")]
    run("shared by account_type fails", rows, 1, head=head, has=["FAIL SHARED aws x.k9"])

    rows = CLEAN + [dict(system="aws", user="deploy-bot", entitlement="DeveloperAccess", status="enabled")]
    run("service account without approval fails", rows, 1, has=["FAIL SERVICE aws deploy-bot"])
    rows3 = [dict(r) for r in rows]
    rows3[-1]["approved_by"] = "Platform lead"
    run("service account with approval column passes", rows3, 0, has=["service account with DeveloperAccess"])

    rows = CLEAN + [dict(system="crm", user="z.quinn@example.com", entitlement="user", status="enabled")]
    run("account on nobody's roster fails", rows, 1, has=["FAIL NOT ON ROSTER crm z.quinn@example.com"])

    rows = CLEAN + [dict(system="github", user="a.field", entitlement="write", status="enabled")]
    run("login matched by email local part", rows, 0, has=["matched to Ana Field by email before @"])

    r4 = ROSTER + [dict(email="a.field@example.org", name="Ari Field", job_role="Sales", status="active",
                        end_date="")]
    roster4 = write(work / "roster-dup.csv", r4)
    f = write(work / "ambiguous.csv", CLEAN + [dict(system="github", user="a.field", entitlement="write",
                                                    status="enabled")])
    case("ambiguous match is not verified", script, ["--access", f, "--roster", roster4, "--roles", roles] + ASOF, 2,
         has=["AMBIGUOUS", "Ari Field"])

    r5 = ROSTER + [dict(email="f.vale@example.com", name="Fen Vale", job_role="Designer", status="active", end_date="")]
    roster5 = write(work / "roster-role.csv", r5)
    f = write(work / "unknown-role.csv", CLEAN + [dict(system="github", user="f.vale@example.com",
                                                       entitlement="write", status="enabled")])
    case("job role not in matrix is not verified", script,
         ["--access", f, "--roster", roster5, "--roles", roles] + ASOF, 2, has=["UNKNOWN ROLE", "'Designer'"])

    rows = CLEAN + [dict(system="jira", user="a.field@example.com", entitlement="user", status="enabled")]
    run("system no role covers is not verified", rows, 2, has=["UNKNOWN SYSTEM jira"])

    f = write(work / "no-roles.csv", CLEAN)
    case("no role matrix is not verified", script, ["--access", f, "--roster", roster] + ASOF, 2,
         has=["rights beyond role were not checked"])

    rows = [dict(r) for r in CLEAN]
    for r in rows:
        r["last_login"] = "2026-12-01"
    rows[0]["last_login"] = "2026-06-01"
    run("dormant account warns but passes", rows, 0, head=["system", "user", "entitlement", "status", "approved_by",
                                                           "last_login"], has=["WARN DORMANT github a.field"])

    folder = work / "per-system"
    write(folder / "github.csv", [dict(user="a.field@example.com", entitlement="write"),
                                  dict(user="d.lund@example.com", entitlement="write")])
    write(folder / "crm.csv", [dict(user="c.reyes@example.com", entitlement="user")])
    case("folder of lists, system from file name", script, ["--access", folder] + base, 1,
         has=["LEAVER github d.lund", "3 with no status counted as enabled", "on 2 system(s)"])

    head = ["App", "Login", "Rights", "State"]
    rows = [dict(App=r["system"], Login=r["user"], Rights=r["entitlement"], State=r["status"]) for r in CLEAN[:3]]
    f = write(work / "odd-headers.csv", rows, head)
    case("unmapped columns are blocked", script, ["--access", f] + base, 2, has=["columns seen: App, Login, Rights"])
    case("--map names the columns", script, ["--access", f, "--map", "access.user=Login",
                                             "--map", "access.entitlement=Rights", "--map", "access.system=App"]
         + base, 0)
    case("bad --map is blocked", script, ["--access", f, "--map", "user=Login"] + base, 2, has=["kind.canonical"])

    case("missing access file is blocked", script, ["--access", work / "nope.csv"] + base, 2,
         has=["does not exist"])
    f = write(work / "roster-check.csv", CLEAN)
    case("no roster is blocked", script, ["--access", f, "--roles", roles] + ASOF, 2, has=["blocked: no HR roster"])
    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, ["--access", empty] + base, 2, has=["no .csv files"])
    case("bad as-of is blocked", script, ["--access", f, "--roster", roster, "--roles", roles, "--as-of", "10/12/26"],
         2, has=["is not a date"])

    out = work / "findings.csv"
    rows = CLEAN + [dict(system="github", user="d.lund@example.com", entitlement="write", status="enabled")]
    f = write(work / "for-out.csv", rows)
    case("--out writes a new findings file", script, ["--access", f, "--out", out] + base, 1, has=["wrote"])
    if not out.exists() or "LEAVER" not in out.read_text():
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD --out file missing or without the leaver row")
    case("--out refuses to overwrite", script, ["--access", f, "--out", out] + base, 2, has=["not overwritten"])
    before = f.read_text()
    case("input is not changed", script, ["--access", f] + base, 1)
    if f.read_text() != before:
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD the access list was changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
