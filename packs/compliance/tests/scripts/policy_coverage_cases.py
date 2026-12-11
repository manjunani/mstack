#!/usr/bin/env python3
"""Run policy-coverage's script on small made-up policy folders and compare each exit code with the expected one.

  policy_coverage_cases.py <path to packs/compliance> <parent folder>

A NEW folder <parent>/compliance-policy-coverage/ is made (the run refuses if it exists) and filled with checklists,
policy documents (.md, .txt, .docx, a placeholder .pdf) and registers built here. Each case prints one line: ok or
BAD, the label, the exit code and the expected one. A case can also require text in the output, or forbid it, and
the last line must be a RESULT or blocked line that fits the exit code. The script exits 1 when any case is wrong.
All names are made up. No network.
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import sys
import zipfile

RESULTS = {"run": 0, "wrong": 0}
ASOF = ["--as-of", "2026-12-10"]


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
    record(label, problems, out.returncode, text)


def record(label, problems, code=None, text=""):
    RESULTS["run"] += 1
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: {'; '.join(problems)}")
        if text:
            print("    " + "\n    ".join(text.strip().splitlines()[-12:]))
    else:
        print(f"ok  {label}" + (f" (exit {code})" if code is not None else ""))


def policy_md(folder, stem, title=None, owner="Security Lead", version="1.0", approved="2026-03-01", reviewed=None,
              status=None):
    """A markdown policy with front matter; None leaves a key out."""
    folder.mkdir(parents=True, exist_ok=True)
    meta = [("title", title), ("owner", owner), ("version", version), ("approved", approved),
            ("last_reviewed", reviewed), ("status", status)]
    body = "---\n" + "".join(f"{k}: {v}\n" for k, v in meta if v is not None) + "---\n\n"
    body += f"# {title or stem}\n\nMade-up policy text for a test.\n"
    path = folder / f"{stem}.md"
    path.write_text(body)
    return path


def checklist(path, names, files=None):
    rows = ["policy,file"] + [f"{n},{(files or {}).get(n, '')}" for n in names]
    path.write_text("\n".join(rows) + "\n")
    return path


def make_docx(path, paragraphs):
    xml = ('<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
           'wordprocessingml/2006/main"><w:body>' +
           "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs) + "</w:body></w:document>")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types/>')
        z.writestr("word/document.xml", xml)
    return path


def digest(folder):
    return {str(f): hashlib.sha256(f.read_bytes()).hexdigest() for f in sorted(folder.rglob("*")) if f.is_file()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    skill = (args.pack / "skills" / "policy-coverage").resolve()
    script = skill / "scripts" / "policy_coverage.py"
    work = args.parent / "compliance-policy-coverage"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "--register"])

    # 1. clean set passes
    d = work / "clean"
    names = ["Information Security Policy", "Access Control Policy", "Incident Response Policy"]
    policy_md(d / "p", "information-security-policy", owner="Head of Security", version="3.0", approved="2026-03-02")
    policy_md(d / "p", "access-control-policy", approved="2025-01-10", reviewed="2026-01-15")
    policy_md(d / "p", "incident-response-policy", version="2.4", approved="2026-06-01")
    cl = checklist(d / "checklist.csv", names)
    before = digest(d)
    case("clean set passes", script, [cl, d / "p"] + ASOF, 0, has=["RESULT pass", "3 of 3"], lacks=["FAIL", "WARN"])
    record("input files unchanged after a run", [] if digest(d) == before else ["a file in the input changed"])

    # 2. each fail rule
    d = work / "fails"
    p = d / "p"
    policy_md(p, "access-control-policy")
    cl = checklist(d / "missing.csv", ["Access Control Policy", "Incident Response Policy"])
    case("missing policy fails", script, [cl, p] + ASOF, 1, has=["Incident Response Policy: missing"],
         lacks=["FAIL Access Control"])
    cl = checklist(d / "named-file.csv", ["Access Control Policy"], {"Access Control Policy": "acl-v9.md"})
    case("named file that does not exist fails", script, [cl, p] + ASOF, 1, has=["acl-v9.md, which does not exist"])

    for label, kw, text in [
        ("no owner fails", dict(owner=None), "no owner"),
        ("placeholder owner TBD fails", dict(owner="TBD"), "no owner (says 'TBD')"),
        ("no version fails", dict(version=None), "no version"),
        ("no approval date fails", dict(approved=None), "no approval date"),
        ("draft status fails", dict(status="draft"), "status is 'draft'"),
        ("approval date in the future fails", dict(approved="2027-01-05"), "after the as-of date"),
        ("stale review fails", dict(approved="2024-02-01", reviewed="2025-06-30"), "stale: last reviewed 2025-06-30"),
        ("stale by approval date when no review date", dict(approved="2025-11-30"), "approved (no review date)"),
        ("one day outside the window fails", dict(approved="2025-12-09"), "review was due 2026-12-09"),
    ]:
        dd = d / label.replace(" ", "-")
        policy_md(dd, "vendor-management-policy", **kw)
        cl = checklist(dd.parent / f"{dd.name}.csv", ["Vendor Management Policy"])
        case(label, script, [cl, dd] + ASOF, 1, has=[text])

    # 3. edges that pass, with or without a warning
    dd = d / "edge-cutoff"
    policy_md(dd, "vendor-management-policy", approved="2025-12-10")
    cl = checklist(d / "edge-cutoff.csv", ["Vendor Management Policy"])
    case("review exactly 12 months ago passes with a warning", script, [cl, dd] + ASOF, 0,
         has=["WARN", "next review due 2026-12-10"])
    dd = d / "due-soon"
    policy_md(dd, "vendor-management-policy", approved="2025-12-20")
    case("review due within 30 days warns, passes", script, [checklist(d / "due-soon.csv", ["Vendor Management Policy"]),
                                                             dd] + ASOF, 0, has=["within 30 days"])
    dd = d / "order"
    policy_md(dd, "vendor-management-policy", approved="2026-05-01", reviewed="2026-04-01")
    case("review before approval warns", script, [checklist(d / "order.csv", ["Vendor Management Policy"]), dd] + ASOF,
         0, has=["before the approval date"])
    dd = d / "window6"
    policy_md(dd, "vendor-management-policy", approved="2026-03-01")
    case("--window-months 6 makes March stale", script,
         [checklist(d / "w6.csv", ["Vendor Management Policy"]), dd, "--window-months", "6"] + ASOF, 1,
         has=["more than 6 months"])

    # 4. formats: .txt key lines, markdown table, bold, list, .docx, title match, date format, JSON checklist
    d = work / "formats"
    p = d / "p"
    p.mkdir(parents=True)
    (p / "acceptable-use.txt").write_text("ACCEPTABLE USE POLICY\nOwner: Office Manager\nVersion: 1.2\n"
                                          "Approval date: 2026-04-02\n\nText.\n")
    (p / "change-management.md").write_text("# Change Management Policy\n\n| Field | Value |\n|---|---|\n"
                                            "| Owner | Engineering Lead |\n| Version | 1.0 |\n"
                                            "| Approved on | 2026-02-11 |\n")
    (p / "backup-policy.md").write_text("# Backup Policy\n\n**Owner:** IT Manager\n**Version**: 5\n"
                                        "- Approved: 2026-07-07\n- Last reviewed: 2026-07-07\n")
    make_docx(p / "data-retention-policy.docx", ["Data Retention Policy", "Policy owner", "Records Lead",
                                                 "Version", "2.0", "Approved", "2026-08-19"])
    policy_md(p, "infosec-v4", title="Information Security Policy", approved="2026-02-01")
    names = ["Acceptable Use Policy", "Change Management Policy", "Backup Policy", "Data Retention Policy",
             "Information Security Policy"]
    cl = checklist(d / "checklist.csv", names, {"Acceptable Use Policy": "acceptable-use.txt"})
    case("txt, table, bold, list, docx and title match all read", script, [cl, p] + ASOF, 0,
         has=["5 of 5", "owner Records Lead", "infosec-v4.md"])
    jl = d / "checklist.json"
    jl.write_text(json.dumps({"policies": [{"value": n} for n in names[1:]] +
                              [{"policy": "Acceptable Use Policy", "file": "acceptable-use.txt"}]}))
    case("JSON checklist with value entries", script, [jl, p] + ASOF, 0, has=["RESULT pass"])
    case("example checklist from references reads", script,
         [skill / "references" / "example-checklist.json", p] + ASOF, 1,
         has=["Vendor Management Policy: missing", "8 required policies"])
    dfmt = d / "uk-dates"
    policy_md(dfmt, "vendor-management-policy", approved="11/05/2026")
    case("--date-format reads day/month/year", script,
         [checklist(d / "uk.csv", ["Vendor Management Policy"]), dfmt, "--date-format", "%d/%m/%Y"] + ASOF, 0,
         has=["approved 2026-05-11"])
    (p / "notes").mkdir()
    (p / "notes" / "travel.md").write_text("# Travel\n")
    case("files not on the checklist are listed as info", script, [cl, p] + ASOF, 0,
         has=["INFO files not on the checklist", "travel.md"])

    # 5. not verified
    d = work / "nv"
    p = d / "p"
    p.mkdir(parents=True)
    (p / "business-continuity-policy.pdf").write_bytes(b"%PDF-1.4\n% made-up placeholder\n%%EOF\n")
    cl = checklist(d / "checklist.csv", ["Business Continuity Policy"])
    case("pdf is not verified", script, [cl, p] + ASOF, 2, has=["cannot read", "RESULT not verified"],
         lacks=["RESULT pass"])
    reg = d / "register.csv"
    reg.write_text("policy,owner,version,approved,reviewed\nBusiness Continuity Policy,COO,1.1,2026-01-12,2026-09-01\n")
    case("pdf with a register row passes", script, [cl, p, "--register", reg] + ASOF, 0, has=["from register"])
    reg2 = d / "register-stale.csv"
    reg2.write_text("file,owner,version,approved\nbusiness-continuity-policy.pdf,COO,1.1,2024-01-12\n")
    case("register by file name, stale, fails", script, [cl, p, "--register", reg2] + ASOF, 1, has=["stale"])
    dd = d / "baddate"
    policy_md(dd, "vendor-management-policy", approved="last spring")
    case("unreadable date is not verified", script, [checklist(d / "bd.csv", ["Vendor Management Policy"]), dd] + ASOF,
         2, has=["is not a date"])
    dd = d / "two"
    policy_md(dd, "vendor-management-policy")
    policy_md(dd / "old", "vendor-management-policy", approved="2023-01-01")
    case("two matching files are not verified", script,
         [checklist(d / "two.csv", ["Vendor Management Policy"]), dd] + ASOF, 2, has=["2 files match"])
    dd = d / "mixed"
    policy_md(dd, "vendor-management-policy", owner=None)
    (dd / "business-continuity-policy.pdf").write_bytes(b"%PDF-1.4\n%%EOF\n")
    case("fail wins over not verified, both reported", script,
         [checklist(d / "mixed.csv", ["Vendor Management Policy", "Business Continuity Policy"]), dd] + ASOF, 1,
         has=["no owner", "NOT VERIFIED Business Continuity", "1 not verified"])

    # 6. blocked
    d = work / "blocked"
    p = d / "p"
    policy_md(p, "vendor-management-policy")
    cl = checklist(d / "checklist.csv", ["Vendor Management Policy"])
    case("missing checklist is blocked", script, [d / "nope.csv", p] + ASOF, 2, has=["blocked: checklist"])
    case("missing folder is blocked", script, [cl, d / "nofolder"] + ASOF, 2, has=["blocked: policy folder"])
    case("bad --as-of is blocked", script, [cl, p, "--as-of", "10/12/2026"], 2, has=["not YYYY-MM-DD"])
    wrong = d / "wrong-cols.csv"
    wrong.write_text("doc_ref,team\nP-1,Security\n")
    case("checklist without a policy column is blocked", script, [wrong, p] + ASOF, 2,
         has=["no policy column", "columns seen: doc_ref"])
    empty = d / "empty.csv"
    empty.write_text("policy\n")
    case("empty checklist is blocked", script, [empty, p] + ASOF, 2, has=["no policies listed"])

    # 7. --out is new and never overwritten
    out = work / "report" / "findings.csv"
    case("--out writes a new findings file", script, [cl, p, "--out", out] + ASOF, 0, has=["findings written"])
    record("findings file has a header and a row",
           [] if out.exists() and out.read_text().startswith("level,policy,file,finding") and
           "Vendor Management Policy" in out.read_text() else ["findings file missing or wrong"])
    case("--out refuses to overwrite", script, [cl, p, "--out", out] + ASOF, 2, has=["exists"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
