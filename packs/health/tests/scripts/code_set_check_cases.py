#!/usr/bin/env python3
"""Run code-set-check's script on small made-up datasets and code lists and compare each exit code with the expected one.

  code_set_check_cases.py <path to packs/health> <parent folder>

A NEW folder <parent>/health-code-set-check/ is made (the run refuses if it exists) and filled with CSV datasets and
code lists built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text
in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The script
exits 1 when any case is wrong. All code lists are tiny made-up subsets; no patients, no network.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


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


V_D = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 2, 3, 4, 0, 6, 7, 8, 9, 5], [2, 3, 4, 0, 1, 7, 8, 9, 5, 6],
       [3, 4, 0, 1, 2, 8, 9, 5, 6, 7], [4, 0, 1, 2, 3, 9, 5, 6, 7, 8], [5, 9, 8, 7, 6, 0, 4, 3, 2, 1],
       [6, 5, 9, 8, 7, 1, 0, 4, 3, 2], [7, 6, 5, 9, 8, 2, 1, 0, 4, 3], [8, 7, 6, 5, 9, 3, 2, 1, 0, 4],
       [9, 8, 7, 6, 5, 4, 3, 2, 1, 0]]
V_P = [[0, 1, 2, 3, 4, 5, 6, 7, 8, 9], [1, 5, 7, 6, 2, 8, 3, 0, 9, 4], [5, 8, 0, 3, 7, 9, 6, 1, 4, 2],
       [8, 9, 1, 6, 0, 4, 3, 5, 2, 7], [9, 4, 5, 3, 1, 2, 6, 8, 7, 0], [4, 2, 8, 6, 5, 7, 3, 9, 0, 1],
       [2, 7, 9, 3, 8, 0, 6, 4, 1, 5], [7, 0, 4, 6, 9, 1, 3, 2, 5, 8]]


def verhoeff_ok(digits):
    c = 0
    for i, ch in enumerate(reversed(digits)):
        c = V_D[c][V_P[i % 8][int(ch)]]
    return c == 0


ICD_LIST = "# system: icd10cm\n# version: 2026\nE11.9\nI10\nJ45.909\nZ00.00\nT36.0X1A\n"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "code-set-check" / "scripts" / "code_set_check.py").resolve()
    work = args.parent / "health-code-set-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "Verhoeff"])

    icd = write(work / "icd-2026.txt", ICD_LIST)
    ok = write(work / "ok.csv", "id,dx_code\n1,E11.9\n2,I10\n3,J45909\n4,T36.0X1A\n5,\n")
    case("icd clean passes", script, [ok, "--system", "icd10cm", "--codes", icd, "--version", "2026"], 0,
         has=["RESULT pass", "4 codes", "blank cells: 1"])
    case("icd column found without --system", script, [ok, "--codes", icd, "--version", "2026"], 2,
         has=["ICD-10-CM and ICD-10 look alike"])
    case("dot-less code matches dotted list", script, [ok, "--system", "icd10cm", "--codes", icd], 0,
         has=["no --version given", "version 2026"])

    bad = write(work / "bad.csv", "id,dx_code\n1,E1.19\n2,4019\n3,R51.9\n4,e11.9\n5,E11.9|I10\n6,A00.123456\n")
    case("icd malformed and unknown fail", script, [bad, "--system", "icd10cm", "--codes", icd, "--version", "2026"], 1,
         has=["line 2 dx_code: 'E1.19'", "looks like an ICD-9 code", "line 4 dx_code: 'R51.9' not in the code list",
              "2026", "lower case", "RESULT fail: 3 malformed, 1 unknown of 7 codes"])
    case("icd format only, malformed still fails", script, [bad, "--system", "icd10cm"], 1,
         has=["NOT VERIFIED existence", "3 malformed"], lacks=["unknown line"])
    case("icd format only, clean is not verified", script, [ok, "--system", "icd10cm"], 2,
         has=["RESULT not verified", "no code list given"])

    who = write(work / "who.csv", "id,icd10\n1,J45.9\n2,J45.909\n")
    case("WHO icd10 rejects 7-character code", script, [who, "--system", "icd10"], 1, has=["'J45.909' does not match"])

    inact = write(work / "inactive.csv", "code,version,active\nE11.9,2026,1\nE11.65,2026,0\n")
    ds = write(work / "inact-data.csv", "id,diagnosis_code\n1,E11.9\n2,E11.65\n")
    case("inactive code fails", script, [ds, "--system", "icd10cm", "--codes", inact, "--version", "2026"], 1,
         has=["FAIL inactive line 3", "1 inactive"])

    case("version mismatch is blocked", script, [ok, "--system", "icd10cm", "--codes", icd, "--version", "2025"], 2,
         has=["blocked: code list icd-2026.txt is version 2026, not the stated 2025"])
    nover = write(work / "nover.txt", "E11.9\nI10\nJ45.909\nT36.0X1A\n")
    case("undated list is not verified", script, [ok, "--system", "icd10cm", "--codes", nover, "--version", "2026"], 2,
         has=["states no version"])
    wrongsys = write(work / "loinc-list.txt", "# system: loinc\n# version: 2.80\n2345-7\n")
    case("list for another system is blocked", script, [ok, "--system", "icd10cm", "--codes", wrongsys], 2,
         has=["is for loinc, not icd10cm"])

    sct = write(work / "sct.json", json.dumps({"system": "snomed", "version": "2026-09-01",
                                               "codes": ["73211009", "38341003", {"value": "22298006", "active": True}]}))
    sgood = write(work / "sgood.csv", "id,snomed_code\n1,73211009\n2,38341003\n3,22298006\n")
    case("snomed clean passes", script, [sgood, "--codes", sct, "--version", "2026-09-01"], 0,
         has=["system snomed", "RESULT pass: 3 codes"])
    sbad = write(work / "sbad.csv", "id,sctid\n1,73211008\n2,195967001\n3,0123456\n4,12345\n5,73211009\n")
    case("snomed check digit, unknown, leading zero", script, [sbad, "--codes", sct, "--version", "2026-09-01"], 1,
         has=["'73211008' Verhoeff check digit is wrong", "'195967001' not in the code list", "'0123456' does not match",
              "'12345' does not match"])
    # a description id (partition 01) with a valid Verhoeff check digit, so only the partition rule can catch it
    from_v = next(c for c in ("100000" + "01" + d for d in "0123456789") if verhoeff_ok(c))
    sdesc = write(work / "sdesc.csv", f"id,snomed\n1,{from_v}\n")
    case("snomed description id is malformed", script, [sdesc, "--system", "snomed"], 1, has=["a description id"])

    lst = write(work / "loinc.csv", "code,version,active\n2345-7,2.80,1\n718-7,2.80,1\n4548-4,2.80,1\n")
    lgood = write(work / "labs.csv", "id,loinc_code,value\n1,2345-7,98\n2,718-7,13.9\n")
    case("loinc clean passes", script, [lgood, "--codes", lst, "--version", "2.80"], 0, has=["RESULT pass: 2 codes"])
    lbad = write(work / "labs-bad.csv", "id,loinc_code\n1,2345-6\n2,LP12345-6\n3,2160-0\n")
    case("loinc check digit, part code, unknown", script, [lbad, "--codes", lst, "--version", "2.80"], 1,
         has=["'2345-6' Mod 10 check digit is wrong", "'LP12345-6' does not match", "'2160-0' not in the code list"])
    case("loinc version mismatch blocked", script, [lgood, "--codes", lst, "--version", "2.81"], 2,
         has=["is version 2.80, not the stated 2.81"])
    fy = write(work / "icd-fy.txt", "# system: icd10cm\n# version: FY2026\nE11.9\nI10\nJ45.909\nT36.0X1A\n")
    case("list version FY2026 fits stated 2026", script, [ok, "--system", "icd10cm", "--codes", fy, "--version", "2026"], 0,
         has=["version FY2026"])
    case("stated 2.8 does not fit list 2.80", script, [lgood, "--codes", lst, "--version", "2.8"], 2,
         has=["is version 2.80, not the stated 2.8"])

    mixed = write(work / "mixed.csv", "id,dx_code,loinc\n1,I10,2345-7\n")
    case("two systems without --system is blocked", script, [mixed], 2, has=["give --system"])
    case("--column picks one", script, [mixed, "--system", "loinc", "--column", "loinc", "--codes", lst], 0)
    odd = write(work / "odd.csv", "id,Thing\n1,I10\n")
    case("no code column is blocked", script, [odd, "--system", "icd10cm"], 2, has=["columns seen: id, Thing", "--column"])
    case("missing --column name is blocked", script, [odd, "--system", "icd10cm", "--column", "dx"], 2,
         has=["column 'dx' is not in"])
    case("unknown system is blocked", script, [ok, "--system", "cpt"], 2, has=["unknown system 'cpt'"])
    case("missing dataset is blocked", script, [work / "nope.csv", "--system", "icd10cm"], 2, has=["does not exist"])
    case("xlsx is blocked", script, [write(work / "x.xlsx", "x"), "--system", "icd10cm"], 2, has=["export it to CSV"])
    case("missing code list is blocked", script, [ok, "--system", "icd10cm", "--codes", work / "none.txt"], 2,
         has=["code list"])
    empty_list = write(work / "empty.txt", "# system: icd10cm\n# version: 2026\n")
    case("empty code list is blocked", script, [ok, "--system", "icd10cm", "--codes", empty_list], 2, has=["holds no codes"])
    blank = write(work / "blank.csv", "id,dx_code\n1,\n2,\n")
    case("only blank cells is not verified", script, [blank, "--system", "icd10cm", "--codes", icd, "--version", "2026"],
         2, has=["no codes found in dx_code"])

    out = work / "findings.csv"
    case("--out writes a new file", script, [bad, "--system", "icd10cm", "--codes", icd, "--out", out], 1,
         has=["findings written to"])
    rows = out.read_text().splitlines() if out.exists() else []
    RESULTS["run"] += 1
    if len(rows) != 5 or rows[0] != "line,column,code,kind,problem":
        RESULTS["wrong"] += 1
        print(f"BAD --out content: {rows!r}")
    else:
        print("ok  --out content has header and 4 findings")
    before = out.read_text()
    case("--out refuses to overwrite", script, [bad, "--system", "icd10cm", "--codes", icd, "--out", out], 2,
         has=["already exists"])
    RESULTS["run"] += 1
    if out.read_text() != before or bad.read_text() != "id,dx_code\n1,E1.19\n2,4019\n3,R51.9\n4,e11.9\n5,E11.9|I10\n6,A00.123456\n":
        RESULTS["wrong"] += 1
        print("BAD input or existing output changed")
    else:
        print("ok  input and existing output unchanged")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
