#!/usr/bin/env python3
"""Run contract-check's script on small made-up contracts and compare each exit code with the expected one.

  contract_check_cases.py <path to packs/legal> <parent folder>

A NEW folder <parent>/legal-contract-check/ is made (the run refuses if it exists) and filled with Markdown
contracts and playbooks built here. Each case prints one line: ok or BAD, the label and the exit code. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The last line printed is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All parties, names and addresses are made up (example.com). No network.
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

BASE = """# Services Agreement

This Services Agreement is made between Northwind Example Ltd, a company registered in England ("Supplier") and Bluefield Sample Inc ("Customer").

The agreement is effective on 1 March 2026 (the "Effective Date") and has an initial term of twelve (12) months. It expires on 28 February 2027.

## 1. Services

The Supplier provides the services described in Schedule 1. The Customer receives them from the Effective Date.

## 2. Fees and Payment

The Customer shall pay the fees within thirty (30) days of invoice.

## 3. Confidentiality

Each party keeps the other's Confidential Information secret. "Confidential Information" means non-public information disclosed by a party.

## 4. Limitation of Liability

Each party's aggregate liability shall not exceed the fees paid in the prior twelve (12) months.

## 5. Termination

Either party may terminate this agreement on sixty (60) days' written notice. A party may also terminate on notice if the other fails to remedy a material breach within thirty (30) days.

## 6. Notices

Notices under this agreement go to the addresses above, with a copy to legal@example.com. A termination notice under clause 5 gives sixty (60) days' notice.

## 7. Governing Law

This agreement is governed by the laws of England and Wales.
"""


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def variant(work, name, *pairs, append=""):
    text = BASE
    for old, new in pairs:
        if old not in text:
            raise SystemExit(f"test bug: {old!r} not in the base contract")
        text = text.replace(old, new)
    return write(work / f"{name}.md", text + append)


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
        print("    " + "\n    ".join(text.strip().splitlines()[-14:]))
    else:
        print(f"ok  {label} (exit {out.returncode})")


def check(label, ok, detail=""):
    RESULTS["run"] += 1
    if ok:
        print(f"ok  {label}")
    else:
        RESULTS["wrong"] += 1
        print(f"BAD {label} {detail}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "contract-check" / "scripts" / "contract_check.py").resolve()
    work = args.parent / "legal-contract-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "not legal advice"])

    good = write(work / "good.md", BASE)
    before = hashlib.sha256(good.read_bytes()).hexdigest()
    case("clean contract passes", script, [good], 0,
         has=["RESULT pass", "ok   governing-law", "ok   termination notice", "matches 2026-03-01 to 2027-02-28"],
         lacks=["FAIL"])
    check("input file unchanged", hashlib.sha256(good.read_bytes()).hexdigest() == before)

    f = variant(work, "no-law", ("## 7. Governing Law\n\nThis agreement is governed by the laws of England and Wales.\n", ""))
    case("missing required clause fails", script, [f], 1, has=["FAIL governing-law: missing", "required clause missing: governing-law"])

    f = variant(work, "law-by-phrase", ("## 7. Governing Law", "## 7. Miscellaneous"))
    case("clause found by phrase passes", script, [f], 0, has=["governing-law: found by phrase 'governed by the laws of'"])

    f = variant(work, "unlimited", ("Each party's aggregate liability shall not exceed the fees paid in the prior twelve (12) months.",
                                    "The Supplier accepts unlimited liability for any loss."))
    case("unlimited liability fails", script, [f], 1, has=["FAIL unlimited-liability at line 21"])

    f = variant(work, "no-unlimited", ("Each party's aggregate liability shall not exceed the fees paid in the prior twelve (12) months.",
                                       "Each party's aggregate liability shall not exceed the fees paid in the prior twelve (12) months. No party has unlimited liability."))
    case("exception phrase is not flagged", script, [f], 0, lacks=["FAIL unlimited-liability"])

    f = variant(work, "renew", ("It expires on 28 February 2027.",
                                "It expires on 28 February 2027 and then will automatically renew for one year unless either party gives notice."))
    case("auto-renewal warns but passes", script, [f], 0, has=["WARN auto-renewal at line 5", "warning: risky clause auto-renewal"])

    f = variant(work, "exclusive", ("The Customer receives them from the Effective Date.",
                                    "The Supplier is the exclusive supplier of these services to the Customer."))
    case("exclusivity fails", script, [f], 1, has=["FAIL exclusivity at line 9"])

    f = variant(work, "nonexclusive", ("The Customer receives them from the Effective Date.",
                                       "The Customer receives them on a non-exclusive basis from the Effective Date."))
    case("non-exclusive passes", script, [f], 0, lacks=["FAIL exclusivity"])

    f = variant(work, "noncompete", ("The Customer receives them from the Effective Date.",
                                     "The Customer receives them from the Effective Date. During the term the Customer shall not, directly or indirectly, compete with the Supplier."))
    case("non-compete fails", script, [f], 1, has=["FAIL non-compete at line 9"])

    pb = json.loads((args.pack / "skills" / "contract-check" / "references" / "playbook-example.json").read_text())
    for r in pb["risky_clauses"]:
        if r["id"] == "non-compete":
            r["value"]["severity"] = "warn"
    softer = write(work / "softer-playbook.json", json.dumps(pb))
    case("own playbook can make non-compete a warning", script, [f, "--playbook", softer], 0, has=["WARN non-compete"])

    f = variant(work, "client", ("The Customer shall pay the fees", "The Client shall pay the fees"))
    case("undefined party role fails", script, [f], 1, has=["line 13 says 'The Client'", "parties are defined as Customer, Supplier"])

    f = variant(work, "suffix", ("Notices under this agreement go to the addresses above",
                                 "Notices under this agreement go to Northwind Example Limited at the addresses above"))
    case("party suffix variant fails", script, [f], 1, has=["'Northwind Example Ltd' in the preamble but 'Northwind Example Limited'"])

    f = variant(work, "twice", append='\n## 8. Definitions\n\n"Confidential Information" means any information marked secret.\n')
    case("term defined twice fails", script, [f], 1, has=["\"Confidential Information\" is defined 2 times (lines 17, 37)"])

    f = variant(work, "unused", ("The Customer receives them from the Effective Date.", "The Customer receives them."))
    case("defined but unused term only warns", script, [f], 0, has=["WARN \"Effective Date\" is defined at line 5 and never used"])

    f = variant(work, "words-digits", ("on sixty (60) days' written notice", "on sixty (90) days' written notice"))
    case("words and digits disagree fails", script, [f], 1, has=["words say 60, digits say 90"])

    f = variant(work, "notice-differs", ("A termination notice under clause 5 gives sixty (60) days' notice.",
                                         "A termination notice under clause 5 gives ninety (90) days' notice."))
    case("termination notice stated differently fails", script, [f], 1,
         has=["FAIL termination notice differs", "line 23", "line 27"])

    f = variant(work, "short-notice", ("sixty (60) days' written notice", "fourteen (14) days' written notice"),
                ("gives sixty (60) days' notice", "gives fourteen (14) days' notice"))
    case("notice outside playbook range fails", script, [f], 1, has=["is outside 30 to 90 days"], lacks=["notice differs"])

    f = variant(work, "bad-date", ("It expires on 28 February 2027.", "It expires on 30 February 2027."))
    case("impossible date fails", script, [f], 1, has=["'30 February 2027' is not a real date"])

    f = variant(work, "two-starts", ("The Customer receives them from the Effective Date.",
                                     "The Customer receives them from the Effective Date, which starts on 2026-04-01."))
    case("start date stated twice differently fails", script, [f], 1, has=["FAIL start date stated as 2026-03-01", "2026-04-01"])

    f = variant(work, "end-before", ("It expires on 28 February 2027.", "It expires on 28 February 2026."),
                ("has an initial term of twelve (12) months. ", "has an initial term. "))
    case("end before start fails", script, [f], 1, has=["end date 2026-02-28 is not after start date 2026-03-01"])

    f = variant(work, "term-mismatch", ("It expires on 28 February 2027.", "It expires on 31 August 2027."))
    case("term length that does not match the dates fails", script, [f], 1,
         has=["'term of twelve (12) months' (line 5) from 2026-03-01 ends on 2027-02-28, not 2027-08-31"])

    f = variant(work, "one-sentence", ("has an initial term of twelve (12) months. It expires on 28 February 2027.",
                                       "has an initial term of twelve (12) months, starting on 1 March 2026 and ending on 28 February 2027."))
    case("start and end in one sentence are told apart", script, [f], 0,
         has=["ok   start date 2026-03-01", "ok   end date 2027-02-28"], lacks=["stated as"])

    f = variant(work, "renew-term", ("It expires on 28 February 2027.",
                                     "It expires on 28 February 2027 and renews for successive twelve (12) month periods unless a party gives sixty (60) days' notice."))
    case("a renewal term length is not read as a notice period", script, [f], 0,
         has=["ok   renewal notice", "WARN auto-renewal"], lacks=["outside 30 to 90"])

    f = variant(work, "ambiguous", ("It expires on 28 February 2027.", "It expires on 28 February 2027. Schedule 1 was agreed on 03/04/2026."))
    case("ambiguous numeric date is not verified", script, [f], 2, has=["NOT VERIFIED line 5: '03/04/2026'", "RESULT not verified"])

    f = variant(work, "no-preamble", ("This Services Agreement is made between Northwind Example Ltd, a company registered in England (\"Supplier\") and Bluefield Sample Inc (\"Customer\").",
                                      "This Services Agreement sets out how the services are provided."))
    case("no parties preamble is not verified", script, [f], 2, has=["no preamble naming two parties"])

    f = variant(work, "fail-wins", ("It expires on 28 February 2027.", "It expires on 30 February 2027. Schedule 1 was agreed on 03/04/2026."))
    case("a failure with an ambiguous date reports fail and counts not verified", script, [f], 1, has=["1 not verified"])

    case("missing file is blocked", script, [work / "nope.md"], 2, has=["blocked: contract file"])
    docx = work / "contract.docx"
    docx.write_bytes(b"PK\x03\x04 not really a docx")
    case("docx is blocked", script, [docx], 2, has=["export it to .md or .txt"])
    case("tiny file is blocked", script, [write(work / "tiny.md", "Agreement between us.\n")], 2, has=["not a contract to check"])
    case("broken playbook is blocked", script, [good, "--playbook", write(work / "bad.json", "{not json")], 2,
         has=["blocked: cannot read playbook"])
    badre = write(work / "badre.json", json.dumps({"risky_clauses": [{"id": "x", "patterns": ["(unclosed"]}]}))
    case("invalid playbook regex is blocked", script, [good, "--playbook", badre], 2, has=["not a valid regular expression"])
    empty_clause = write(work / "noclue.json", json.dumps({"required_clauses": [{"id": "insurance"}]}))
    case("required clause with nothing to look for is not verified", script, [good, "--playbook", empty_clause], 2,
         has=["NOT VERIFIED insurance"])
    for name, pb in (("clause as a bare string", {"required_clauses": ["governing-law"]}),
                     ("notice_days as a list", {"required_clauses": [{"id": "a", "phrases": ["x"]}], "notice_days": [30, 90]}),
                     ("patterns as one string", {"risky_clauses": [{"id": "x", "patterns": "unlimited"}]}),
                     ("party_roles as one string", {"required_clauses": [{"id": "a", "phrases": ["x"]}], "party_roles": "Client"})):
        p = write(work / ("shape-" + name.replace(" ", "-") + ".json"), json.dumps(pb))
        case(f"playbook with {name} is blocked", script, [good, "--playbook", p], 2, has=["has the wrong shape"],
             lacks=["Traceback"])
    case("playbook with nothing to check is blocked", script, [good, "--playbook", write(work / "empty.json", "{}")], 2,
         has=["nothing to check against"])

    out = work / "out" / "findings.json"
    case("json-out writes a new file", script, [good, "--json-out", out], 0, has=["findings written to"])
    check("json-out content", out.exists() and json.loads(out.read_text()).get("fail") == [])
    case("json-out refuses to overwrite", script, [good, "--json-out", out], 2, has=["exists; give a new file name"])

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
