#!/usr/bin/env python3
"""Run cdisc-check's script on small made-up SDTM domain files and compare each exit code with the expected one.

  cdisc_check_cases.py <path to packs/pharma> <parent folder>

A NEW folder <parent>/pharma-cdisc-check/ is made (the run refuses if it exists) and filled with CSV domain
files built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The script exits 1 when any case is wrong. All studies and subjects are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
DM_HEAD = ["STUDYID", "DOMAIN", "USUBJID", "SUBJID", "SITEID", "SEX", "COUNTRY", "RFSTDTC"]
AE_HEAD = ["STUDYID", "DOMAIN", "USUBJID", "AESEQ", "AETERM", "AEDECOD", "AESEV", "AESER", "AESTDTC"]


def dm_rows(n=3, study="TST-1", **over):
    rows = []
    for i in range(1, n + 1):
        r = dict(STUDYID=study, DOMAIN="DM", USUBJID=f"{study}-{i:03d}", SUBJID=f"{i:03d}", SITEID="S01",
                 SEX="F" if i % 2 else "M", COUNTRY="USA", RFSTDTC=f"2026-01-{i:02d}")
        rows.append(r)
    return rows


def ae_rows(study="TST-1", subjects=(1, 2, 3)):
    rows = []
    for i in subjects:
        for s in (1, 2):
            rows.append(dict(STUDYID=study, DOMAIN="AE", USUBJID=f"{study}-{i:03d}", AESEQ=str(s),
                             AETERM="HEADACHE", AEDECOD="Headache", AESEV="MILD", AESER="N",
                             AESTDTC=f"2026-02-{i:02d}T0{s}:30"))
    return rows


def write_csv(path, rows, head):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def study(folder, dm=None, ae=None, dm_head=DM_HEAD, ae_head=AE_HEAD):
    folder.mkdir(parents=True)
    write_csv(folder / "dm.csv", dm if dm is not None else dm_rows(), dm_head)
    if ae is not False:
        write_csv(folder / "ae.csv", ae if ae is not None else ae_rows(), ae_head)
    return folder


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
    script = (args.pack / "skills" / "cdisc-check" / "scripts" / "cdisc_check.py").resolve()
    work = args.parent / "pharma-cdisc-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "ISO 8601"])

    f = study(work / "clean")
    case("clean study passes", script, [f], 0, has=["RESULT pass", "keys checked: STUDYID+USUBJID+AESEQ",
                                                    "unverified", "SDTMIG 3.4"], lacks=["FAIL"])
    case("named files pass", script, [f / "dm.csv", f / "ae.csv"], 0, has=["RESULT pass"])

    head = [h for h in DM_HEAD if h != "SITEID"]
    f = study(work / "missing-var", dm_head=head)
    case("missing required column fails", script, [f], 1, has=["DM: required variable SITEID is not a column"])

    dm = dm_rows()
    dm[1]["COUNTRY"] = ""
    f = study(work / "empty-req", dm=dm)
    case("empty required value fails", script, [f], 1, has=["required variable COUNTRY empty on 1 row(s) (line 3)"])

    ae = ae_rows()
    ae[0]["DOMAIN"] = "AX"
    f = study(work / "domain-value", ae=ae)
    case("wrong DOMAIN value fails", script, [f], 1, has=["line 2 DOMAIN is 'AX', expected 'AE'"])

    dm = dm_rows()
    dm[1]["SEX"] = "Male"
    f = study(work / "sex-term", dm=dm)
    case("unlisted SEX term fails", script, [f], 1, has=["line 3 SEX = 'Male' is not in the term list"])

    dm = dm_rows()
    dm[0]["SEX"] = "f"
    f = study(work / "sex-case", dm=dm)
    case("lower-case term fails", script, [f], 1, has=["SEX = 'f'"])

    ae = ae_rows()
    ae[2]["AESEV"] = "SEVERE"
    ae[3]["AESER"] = "YES"
    f = study(work / "ae-terms", ae=ae)
    case("AESER YES fails, SEVERE passes", script, [f], 1, has=["AESER = 'YES'"], lacks=["AESEV = 'SEVERE'"])

    ae = ae_rows()
    ae[1]["AESTDTC"] = "03/02/2026"
    f = study(work / "date-us", ae=ae)
    case("US-style date fails", script, [f], 1, has=["AESTDTC = '03/02/2026' (not ISO 8601)"])

    dm = dm_rows()
    dm[2]["RFSTDTC"] = "2026-02-30"
    f = study(work / "date-day", dm=dm)
    case("impossible day fails", script, [f], 1, has=["'2026-02-30' (day out of range)"])

    ae = ae_rows()
    ae[0]["AESTDTC"] = "2026-03-04T25:00"
    f = study(work / "date-hour", ae=ae)
    case("hour 25 fails", script, [f], 1, has=["hour out of range"])

    ae = ae_rows()
    ae[0]["AESTDTC"] = "2026"
    ae[1]["AESTDTC"] = "2026-03"
    ae[2]["AESTDTC"] = "2026-03-04T10:15:30.5+05:30"
    ae[3]["AESTDTC"] = "2026-03-04T10:15Z"
    ae[4]["AESTDTC"] = ""
    f = study(work / "date-partial", ae=ae)
    case("partial and zoned dates pass", script, [f], 0, has=["RESULT pass"], lacks=["not ISO"])

    ae = ae_rows()
    ae[0]["AESTDTC"] = "2026---15"
    ae[1]["AESTDTC"] = "2026-03-12T-:30"
    f = study(work / "date-dashed", ae=ae)
    case("dashed unknown parts are not verified", script, [f], 2,
         has=["'2026---15' uses dashes for unknown parts", "RESULT not verified"], lacks=["FAIL"])
    ae = ae_rows()
    ae[0]["AESTDTC"] = "2026-13-01"
    f = study(work / "date-month", ae=ae)
    case("month 13 fails", script, [f], 1, has=["'2026-13-01' (month out of range)"])

    f = study(work / "blank-line")
    text = (f / "dm.csv").read_text().splitlines()
    text.insert(2, "")
    text[3] = text[3].replace(",M,", ",Male,")
    (f / "dm.csv").write_text("\n".join(text) + "\n")
    case("line numbers count blank lines", script, [f], 1, has=["DM: line 4 SEX = 'Male'"])

    f = study(work / "dup-header")
    (f / "dm.csv").write_text((f / "dm.csv").read_text().replace("COUNTRY,RFSTDTC", "SEX,RFSTDTC", 1))
    case("variable named twice is blocked", script, [f], 2, has=["blocked: cannot read dm.csv", "named twice"])

    ae = ae_rows()
    ae[1]["AESEQ"] = "1"
    f = study(work / "dup-seq", ae=ae)
    case("duplicate AESEQ fails", script, [f], 1, has=["duplicate key STUDYID+USUBJID+AESEQ = TST-1/TST-1-001/1 on lines 2 and 3"])

    dm = dm_rows() + dm_rows(n=1)
    f = study(work / "dup-dm", dm=dm)
    case("subject twice in DM fails", script, [f], 1, has=["duplicate key STUDYID+USUBJID = TST-1/TST-1-001"])

    ae = ae_rows()
    ae[0]["AESEQ"] = "1a"
    f = study(work / "seq-text", ae=ae)
    case("non-numeric AESEQ fails", script, [f], 1, has=["AESEQ = '1a' is not a whole number"])

    ae = ae_rows(subjects=(1, 2, 7))
    f = study(work / "orphan", ae=ae)
    case("subject not in DM fails", script, [f], 1, has=["USUBJID TST-1-007 is not in DM"])

    f = work / "ae-only"
    write_csv(f / "ae.csv", ae_rows(), AE_HEAD)
    case("AE without DM is not verified", script, [f], 2, has=["subjects not checked against DM", "RESULT not verified"])

    f = study(work / "unknown-domain")
    write_csv(f / "xx.csv", [dict(STUDYID="TST-1", DOMAIN="XX", USUBJID="TST-1-001", XXSEQ="1")],
              ["STUDYID", "DOMAIN", "USUBJID", "XXSEQ"])
    case("unknown domain is not verified", script, [f], 2, has=["XX: no rules for this domain"])

    f = study(work / "vs-partial")
    write_csv(f / "vs.csv", [dict(STUDYID="TST-1", DOMAIN="VS", USUBJID="TST-1-001", VSSEQ="1", VSTESTCD="BMI",
                                  VSTEST="Body Mass Index", VSDTC="2026-02-01")],
              ["STUDYID", "DOMAIN", "USUBJID", "VSSEQ", "VSTESTCD", "VSTEST", "VSDTC"])
    case("code outside partial list is not verified", script, [f], 2, has=["VSTESTCD = 'BMI'", "(partial list)"],
         lacks=["FAIL"])

    f = study(work / "renamed", ae=False)
    write_csv(f / "adverse_events.csv", ae_rows(), AE_HEAD)
    case("domain taken from DOMAIN column", script, [f], 0, has=["domain AE taken from the DOMAIN column", "RESULT pass"])
    write_csv(f / "mystery.csv", [dict(STUDYID="TST-1", USUBJID="TST-1-001")], ["STUDYID", "USUBJID"])
    case("file with no code is not verified", script, [f], 2, has=["'MYSTERY' is not a two-letter domain code"],
         lacks=["DOMAIN is"])
    (f / "mystery.csv").unlink()
    case("--domain names it and passes", script, [f, "--domain", f"AE={f / 'adverse_events.csv'}"], 0,
         has=["AE (adverse_events.csv)", "RESULT pass"])

    f = study(work / "with-xpt")
    (f / "lb.xpt").write_bytes(b"HEADER RECORD*******LIBRARY")
    case("xpt beside csv is not verified", script, [f], 2, has=["lb.xpt: .xpt not read"])

    f = work / "xpt-only"
    f.mkdir()
    (f / "dm.xpt").write_bytes(b"HEADER RECORD*******LIBRARY")
    case("only xpt is blocked", script, [f], 2, has=["blocked: only .xpt files found"])

    f = work / "empty-folder"
    f.mkdir()
    case("no csv is blocked", script, [f], 2, has=["blocked: no CSV files found"])
    case("missing path is blocked", script, [work / "nope"], 2, has=["blocked:", "not found"])

    f = work / "empty-file"
    f.mkdir()
    (f / "dm.csv").write_text("")
    case("empty file is blocked", script, [f], 2, has=["blocked: cannot read dm.csv"])

    bad_rules = work / "bad-rules.json"
    bad_rules.write_text("{not json")
    case("unreadable rule file is blocked", script, [work / "clean", "--rules", bad_rules], 2,
         has=["blocked: cannot read rule file"])

    own = work / "own-rules.json"
    own.write_text(json.dumps({"standard": {"value": "SDTMIG 3.3 study copy", "verified": True},
                               "ct_package": {"value": "CT 2026-09-26 study copy", "verified": True},
                               "domains": {"DM": {"required": {"value": ["STUDYID", "USUBJID", "ARMCD"], "verified": True},
                                                  "keys": {"value": ["STUDYID", "USUBJID"], "verified": True}},
                                           "AE": {"required": {"value": ["STUDYID", "USUBJID", "AESEQ"], "verified": True},
                                                  "keys": {"value": ["STUDYID", "USUBJID", "AESEQ"], "verified": True}}},
                               "terms": {"SEX": {"value": ["M", "F"], "verified": True, "complete": True}}}))
    case("own rules: ARMCD missing fails", script, [work / "clean", "--rules", own], 1,
         has=["SDTMIG 3.3 study copy", "required variable ARMCD is not a column"], lacks=["unverified"])

    before = (work / "clean" / "dm.csv").read_bytes()
    case("bad --domain spec is blocked", script, [work / "clean", "--domain", "AE"], 2, has=["blocked: --domain needs"])
    if (work / "clean" / "dm.csv").read_bytes() != before:
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD input file changed")
    else:
        RESULTS["run"] += 1
        print("ok  input files unchanged")

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
