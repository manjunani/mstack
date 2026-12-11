#!/usr/bin/env python3
"""Run number-format-check's script on small made-up phone lists and compare each exit code with the expected one.

  number_format_check_cases.py <path to packs/telecom> <parent folder>

A NEW folder <parent>/telecom-number-format-check/ is made (the run refuses if it exists) and filled with CSV and
text files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require
text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code.
The numbers come from ranges set aside for drama and examples (UK 020 7946 0xxx, 07700 900xxx, 01632 960xxx;
North American 555-01xx; Australian 0491 570 xxx). The script exits 1 when any check is wrong. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


def write_csv(path, rows, head=("id", "phone")):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return path


def phones(path, *values):
    return write_csv(path, [(f"R{n}", v) for n, v in enumerate(values, 1)])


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
    script = (args.pack / "skills" / "number-format-check" / "scripts" / "number_format_check.py").resolve()
    work = args.parent / "telecom-number-format-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "--default-country"])

    f = phones(work / "clean.csv", "+442079460018", "+14155550142", "+61491570156", "+447700900123")
    case("clean E.164 passes", script, [f], 0, has=["RESULT pass: 4", "E.164 as written: 4"], lacks=["WARN"])

    f = phones(work / "spaced.csv", "+44 20 7946 0018", "+1 (202) 555-0199")
    case("separators warn and pass", script, [f], 0, has=["-> +442079460018", "-> +12025550199", "need normalising"])
    case("separators fail with --strict", script, [f, "--strict"], 1, has=["not E.164 as written"])

    f = phones(work / "short.csv", "+4420794600")
    case("too few digits fails", script, [f], 1, has=["takes 9 to 10 digits", "this has 8"])

    f = phones(work / "long.csv", "+4412345678901234")
    case("more than 15 digits fails", script, [f], 1, has=["16 digits after the +"])

    f = phones(work / "letters.csv", "+1 800 FLOWERS")
    case("letters fail", script, [f], 1, has=["characters other than digits"])

    f = phones(work / "ext.csv", "+44 20 7946 0123 ext 12", "+1 202 555 0100 x7")
    case("extensions fail", script, [f], 1, has=["has an extension", "row 3 '+1 202 555 0100 x7'"])

    f = phones(work / "zero-cc.csv", "+0044 20 7946 0555")
    case("country code starting 0 fails", script, [f], 1, has=["cannot start with 0"])

    f = phones(work / "unknown-cc.csv", "+9991234567")
    case("code not in reference is not verified", script, [f], 2,
         has=["NOT VERIFIED", "not in the reference file"], lacks=["FAIL"])

    f = phones(work / "local.csv", "020 7946 0018", "07700 900456", "0044 20 7946 0777", "(01632) 960 001")
    case("local without default country is not verified", script, [f], 2, has=["no --default-country"])
    case("local with GB normalises", script, [f, "--default-country", "gb"], 0,
         has=["-> +442079460018", "-> +447700900456", "-> +442079460777", "-> +441632960001"])
    case("local too long for GB fails", script, [phones(work / "local-long.csv", "07700 9004567"),
                                                  "--default-country", "GB"], 1, has=["does not fit GB"])

    f = phones(work / "us-local.csv", "(415) 555-0142", "1 202 555 0199", "011 44 20 7946 0018")
    case("US local, trunk 1 and 011 prefix", script, [f, "--default-country", "US"], 0,
         has=["-> +14155550142", "-> +12025550199", "-> +442079460018"])

    f = phones(work / "it.csv", "06 1234 5678")
    case("IT keeps its leading 0", script, [f, "--default-country", "IT"], 0, has=["-> +390612345678"])

    f = phones(work / "dups.csv", "+442079460018", "+44 20 7946 0018", "020 7946 0018", "+447700900123")
    case("duplicates after normalising fail", script, [f, "--default-country", "GB"], 1,
         has=["duplicate +442079460018", "row 2", "row 3", "row 4"], lacks=["+447700900123:"])
    case("--allow-duplicates warns", script, [f, "--default-country", "GB", "--allow-duplicates"], 0,
         has=["WARN duplicate +442079460018"])

    f = phones(work / "empty.csv", "+442079460018", "")
    case("empty cell fails", script, [f], 1, has=["FAIL row 3: empty"])
    case("--allow-empty lists it", script, [f, "--allow-empty"], 0, has=["INFO row 3: empty"])

    f = work / "list.txt"
    f.write_text("+442079460018\n+61 491 570 156\n")
    case("text file, one per line", script, [f], 0, has=["RESULT pass: 2"])
    f = work / "list-blank.txt"
    f.write_text("+442079460018\n\n+61 491 570 156\n\n")
    case("blank lines in a text file are skipped", script, [f], 0, has=["RESULT pass: 2", "empty: 0"], lacks=["FAIL"])
    case("+44 (0) form fails with a hint", script, [phones(work / "trunk0.csv", "+44 (0) 20 7946 0018")], 1,
         has=["(0) trunk digit"])

    f = write_csv(work / "two-cols.csv", [("A1", "+447700900123", "+442079460018"), ("A2", "+447700900123", "")],
                  ("account", "mobile", "landline"))
    case("two columns with --id", script, [f, "--column", "mobile", "--column", "landline", "--id", "account",
                                            "--allow-empty"], 1, has=["duplicate +447700900123", "(A1) mobile"])

    out = work / "normalised.csv"
    f = phones(work / "for-out.csv", "020 7946 0018", "+44 7700 900123", "+9991234567")
    case("--out writes a new file", script, [f, "--default-country", "GB", "--out", out], 2,
         has=["wrote", "the input was not changed"])
    rows = list(csv.DictReader(open(out, newline=""))) if out.exists() else []
    RESULTS["run"] += 1
    want = [("+442079460018", "normalised"), ("+447700900123", "normalised"), ("", "not verified")]
    got = [(r.get("phone_e164"), r.get("phone_status")) for r in rows]
    if got == want and f.read_text().splitlines()[1] == "R1,020 7946 0018":
        print("ok  --out content and input unchanged")
    else:
        RESULTS["wrong"] += 1
        print(f"BAD --out content: {got}")
    case("--out refuses to overwrite", script, [f, "--default-country", "GB", "--out", out], 2,
         has=["blocked: --out", "exists"])
    case("--out same as input is blocked", script, [f, "--out", f], 2, has=["blocked:"])

    f = write_csv(work / "no-phone.csv", [("x", "y")], ("name", "city"))
    case("no phone column is blocked", script, [f], 2, has=["no phone column", "columns seen: name, city"])
    case("--column names it", script, [phones(work / "named.csv", "+442079460018"), "--column", "phone"], 0)
    case("missing --column is blocked", script, [f, "--column", "msisdn"], 2, has=["column 'msisdn' not found"])
    case("unknown default country is blocked", script, [phones(work / "x.csv", "0123"), "--default-country", "ZZ"],
         2, has=["blocked: --default-country ZZ"])
    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])
    case("header only is blocked", script, [write_csv(work / "head.csv", [])], 2, has=["has no rows"])

    bad_ref = work / "bad-ref.json"
    bad_ref.write_text(json.dumps({"countries": {}}))
    case("bad reference file is blocked", script, [phones(work / "y.csv", "+442079460018"), "--countries", bad_ref],
         2, has=["reference file"])
    own_ref = work / "own-ref.json"
    own_ref.write_text(json.dumps({"verified": True, "max_digits": 15, "countries": {
        "XA": {"value": {"code": "999", "nsn_min": 7, "nsn_max": 7, "trunk_prefix": "0",
                         "international_prefix": "00"}, "verified": True}}}))
    case("own reference file is used", script, [phones(work / "z.csv", "+9991234567"), "--countries", own_ref], 0,
         has=["own-ref.json, 1 countries", "RESULT pass: 1"], lacks=["values unverified"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
