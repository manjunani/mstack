#!/usr/bin/env python3
"""Run the lead-list-check script on small made-up lead lists and compare each exit code with the expected one.

  lead_check_cases.py <path to packs/sales> <parent folder>

A NEW folder <parent>/sales-lead-list-check/ is made (the run refuses if it exists) and filled with CSV fixtures
built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The script exits 1 when any case is wrong. Nothing outside <parent> is written. No network.
Every person, company and address here is made up.
"""
import argparse
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEADER = "email,name,company,source,consent,country"


def case(label, script, argv, want, has=(), lacks=()):
    RESULTS["run"] += 1
    proc = subprocess.run([sys.executable, str(script), *argv], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    last = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    problems = []
    if proc.returncode != want:
        problems.append(f"exit {proc.returncode}, expected {want}")
    if want == 0 and not last.startswith("RESULT pass"):
        problems.append(f"last line '{last}'")
    if want == 1 and not last.startswith("RESULT fail"):
        problems.append(f"last line '{last}'")
    if want == 2 and not (last.startswith("RESULT not verified") or last.startswith("blocked:")):
        problems.append(f"last line '{last}'")
    for text in has:
        if text not in out:
            problems.append(f"missing '{text}'")
    for text in lacks:
        if text in out:
            problems.append(f"should not contain '{text}'")
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: " + "; ".join(problems))
        print("    " + "\n    ".join(out.splitlines()[-12:]))
    else:
        print(f"ok  {label}: exit {proc.returncode}")


def write(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", type=pathlib.Path)
    parser.add_argument("parent", type=pathlib.Path)
    args = parser.parse_args()
    script = args.pack.resolve() / "skills" / "lead-list-check" / "scripts" / "lead_check.py"
    root = args.parent / "sales-lead-list-check"
    if root.exists():
        print(f"refusing: {root} exists; give a new parent folder")
        return 2
    root.mkdir(parents=True)

    clean = write(root / "clean.csv", [
        HEADER,
        "amara.obi@delta.example.com,Amara Obi,Delta Freight,webinar,consent,NG",
        "ben.cole@delta.example.com,Ben Cole,Delta Freight,webinar,consent,US",
        "chen.liu@vista.example.org,Chen Liu,Vista Clinics,referral,existing-customer,SG",
        "diya.shah@kite.example.com,Diya Shah,Kite Payments,website form,contract,IN",
    ])
    case("clean list, no dnc source: not verified", script, [clean], 2,
         has=["do-not-contact not checked", "unique valid emails: 4"])
    case("clean list with --no-suppress: pass", script, [clean, "--no-suppress"], 0,
         has=["RESULT pass: 4 leads", "none (stated with --no-suppress)", "not legal advice"])

    dupes = write(root / "dupes.csv", [
        HEADER,
        "priya.nair@northwind.example.com,Priya Nair,Northwind,webinar,consent,IN",
        " Priya.Nair@Northwind.Example.com ,Priya Nair,Northwind,linkedin,consent,IN",
        "p.nair@northwind.example.com,Priya Nair,Northwind,referral,consent,IN",
    ])
    case("case and space duplicate fails", script, [dupes, "--no-suppress"], 1,
         has=["FAIL duplicate email: 1", "line 3: priya.nair@northwind.example.com (first on line 2)"])
    case("same name same company other email warns", script, [dupes, "--no-suppress"], 1,
         has=["WARN same name at same company: 1", "line 4: Priya Nair at Northwind"])

    bad = write(root / "bad-email.csv", [
        HEADER,
        "kate.hughes@ridge,Kate Hughes,Ridge,referral,consent,GB",
        "no-at-sign.example.com,No At,Ridge,referral,consent,GB",
        "two..dots@ridge.example.com,Two Dots,Ridge,referral,consent,GB",
        "ok.person@ridge.example.com,Ok Person,Ridge,referral,consent,GB",
    ])
    case("malformed emails fail", script, [bad, "--no-suppress"], 1,
         has=["FAIL bad email: 3", "'kate.hughes@ridge'", "'no-at-sign.example.com'", "'two..dots@ridge.example.com'"],
         lacks=["ok.person@ridge.example.com'"])

    basis = write(root / "basis.csv", [
        HEADER,
        "a.one@alpha.example.com,A One,Alpha,,consent,US",
        "b.two@alpha.example.com,B Two,Alpha,fair,,US",
        "c.three@alpha.example.com,C Three,Alpha,fair,cold,US",
        "d.four@alpha.example.com,D Four,Alpha,fair,Legitimate Interest,US",
        "e.five@alpha.example.com,E Five,Alpha,fair,opt-in,US",
    ])
    case("missing source, missing and unknown basis fail", script, [basis, "--no-suppress"], 1,
         has=["FAIL no source: 1", "FAIL no lawful basis: 1", "FAIL unknown lawful basis: 1", "has 'cold'"],
         lacks=["d.four@alpha.example.com has", "e.five@alpha.example.com has"])
    case("--allowed replaces the list", script, [basis, "--no-suppress", "--allowed", "consent,cold"], 1,
         has=["lawful bases accepted: cold, consent (from --allowed)", "d.four@alpha.example.com has 'Legitimate Interest'"])

    dnc = write(root / "dnc.csv", ["email", "sam.reed@quarry.example.org", "@birch.example.org", "# a comment", "fjord.example.com"])
    sup = write(root / "suppress-me.csv", [
        HEADER,
        "sam.reed@quarry.example.org,Sam Reed,Quarry,webinar,consent,US",
        "SAM.REED@quarry.example.org,Sam Reed,Quarry,linkedin,consent,US",
        "eva.lind@birch.example.org,Eva Lind,Birch,referral,contract,SE",
        "mark.olsen@fjord.example.com,Mark Olsen,Fjord,referral,consent,NO",
        "dana.fox@quarry.example.org,Dana Fox,Quarry,webinar,consent,US",
    ])
    case("do-not-contact by email and domain fails", script, [sup, "--suppress", dnc], 1,
         has=["FAIL do not contact: 4", "eva.lind@birch.example.org on the do-not-contact list",
              "mark.olsen@fjord.example.com on the do-not-contact list", "dnc.csv: 1 emails, 2 domains"],
         lacks=["dana.fox@quarry.example.org on the"])

    opt = write(root / "optout.csv", [
        "email,name,company,source,consent,unsubscribed",
        "a.one@alpha.example.com,A One,Alpha,fair,consent,no",
        "b.two@alpha.example.com,B Two,Alpha,fair,consent,yes",
    ])
    case("opt-out column counts as a dnc source and fails opted out", script, [opt], 1,
         has=["opt-out column: unsubscribed", "b.two@alpha.example.com marked opted out"],
         lacks=["do-not-contact not checked"])
    opt_ok = write(root / "optout-ok.csv", [
        "email,name,company,source,consent,opt_out",
        "a.one@alpha.example.com,A One,Alpha,fair,consent,",
        "b.two@alpha.example.com,B Two,Alpha,fair,consent,false",
    ])
    case("opt-out column, none opted out: pass", script, [opt_ok], 0, has=["RESULT pass: 2 leads"])

    warn = write(root / "warn.csv", [
        HEADER,
        "info@greenleaf.example.com,,Greenleaf,form,consent,GB",
        "fixture.raj@gmx.com,Raj Mehta,Mehta Consulting,form,consent,IN",
        "tom.becker@harbor.example.org,Tom Becker,Harbor,fair,legitimate-interest,DE",
        "lena.vogel@harbor.example.org,Lena Vogel,Harbor,fair,legitimate-interest,Germany",
        "joe.ames@harbor.example.org,Joe Ames,Harbor,fair,legitimate-interest,US",
    ])
    case("role and free-mail warn but pass", script, [warn, "--no-suppress"], 0,
         has=["WARN role address: 1", "WARN free-mail address: 1", "warnings to review"],
         lacks=["legitimate-interest in a consent country"])
    case("consent countries flag DE by code and name, not US", script,
         [warn, "--no-suppress", "--countries-need-consent", "default"], 0,
         has=["WARN legitimate-interest in a consent country: 2", "tom.becker@harbor.example.org (DE)",
              "lena.vogel@harbor.example.org (Germany)"],
         lacks=["joe.ames@harbor.example.org (US)"])
    case("consent countries custom list", script,
         [warn, "--no-suppress", "--countries-need-consent", "US"], 0,
         has=["WARN legitimate-interest in a consent country: 1", "joe.ames@harbor.example.org (US)"])
    nocountry = write(root / "nocountry.csv", ["email,name,company,source,consent",
                                               "a.one@alpha.example.com,A One,Alpha,fair,legitimate-interest"])
    case("consent countries without country column: not verified", script,
         [nocountry, "--no-suppress", "--countries-need-consent", "default"], 2,
         has=["no country column"])

    ragged = write(root / "ragged.csv", [HEADER, "a.one@alpha.example.com,A One,Alpha,fair,consent,US,extra",
                                         "b.two@alpha.example.com,B Two,Alpha,fair,consent,US"])
    case("ragged row: not verified", script, [ragged, "--no-suppress"], 2,
         has=["NOT VERIFIED rows with the wrong number of cells: 1", "line 2: 7 cells, header has 6"])

    mapped = write(root / "mapped.csv", ["E-mail address,Full Name,Org,Lead Source,Lawful basis",
                                         "a.one@alpha.example.com,A One,Alpha,fair,consent"])
    case("header names found without map", script, [mapped, "--no-suppress"], 0,
         has=["email=E-mail address", "consent=Lawful basis", "source=Lead Source"])
    odd = write(root / "odd.csv", ["Contact Mail,Who,Where From,Basis Code",
                                   "a.one@alpha.example.com,A One,fair,consent"])
    case("no email column: blocked", script, [odd, "--no-suppress"], 2,
         has=["no email column found", "Contact Mail"])
    case("--map makes it work", script,
         [odd, "--no-suppress", "--map", "email=Contact Mail", "--map", "source=Where From", "--map", "consent=Basis Code"], 0,
         has=["email=Contact Mail"])
    case("--map to a missing header: blocked", script, [odd, "--map", "email=Nope"], 2,
         has=["no such column"])
    case("--map bad key: blocked", script, [odd, "--map", "phone=Who"], 2, has=["use KEY="])

    header_only = write(root / "empty.csv", [HEADER])
    case("header only: blocked", script, [header_only, "--no-suppress"], 2, has=["no leads"])
    case("missing file: blocked", script, [str(root / "nope.csv")], 2, has=["no file at"])
    xlsx = root / "leads.xlsx"
    xlsx.write_bytes(b"PK\x03\x04")
    case("xlsx: blocked", script, [str(xlsx)], 2, has=["export the sheet to CSV"])
    case("missing suppress file: blocked", script, [clean, "--suppress", str(root / "none.csv")], 2,
         has=["--suppress file"])

    out = root / "cleaned.csv"
    case("--clean writes a new file without failing rows", script, [sup, "--suppress", dnc, "--clean", str(out)], 1,
         has=["clean copy:", "(1 of 5 leads"])
    text = out.read_text(encoding="utf-8") if out.exists() else ""
    RESULTS["run"] += 1
    if text.count("\n") == 2 and "dana.fox@quarry.example.org" in text and "sam.reed" not in text:
        print("ok  cleaned file holds the header and the one good lead")
    else:
        RESULTS["wrong"] += 1
        print(f"BAD cleaned file content: {text!r}")
    case("--clean refuses an existing file", script, [sup, "--suppress", dnc, "--clean", str(out)], 2,
         has=["already exists"])
    case("--clean refuses the input path", script, [clean, "--no-suppress", "--clean", clean], 2,
         has=["already exists"])
    before = pathlib.Path(sup).read_text(encoding="utf-8")
    RESULTS["run"] += 1
    if before.startswith(HEADER) and "SAM.REED" in before:
        print("ok  input file unchanged")
    else:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
