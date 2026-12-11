#!/usr/bin/env python3
"""Run hl7-check's script on small made-up HL7 v2 messages and compare each exit code with the expected one.

  hl7_check_cases.py <path to packs/health> <parent folder>

A NEW folder <parent>/health-hl7-check/ is made (the run refuses if it exists) and filled with .hl7 files
built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text
in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code.
The script exits 1 when any case is wrong. Every name, id and date is made up. No network.
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


def msh(ctrl, mtype="ADT^A01^ADT_A01", ts="20261201093000", version="2.5.1", sep="|", enc="^~\\&"):
    f = [f"MSH{sep}{enc}", "TESTAPP", "TESTFAC", "RECVAPP", "RECVFAC", ts, "", mtype, ctrl, "P", version]
    return sep.join(f)


def adt(ctrl, pid3="MRN10001^^^TESTHOSP^MR", dob="19800101", evn=True, pv1=True, extra=(), sep="|", **kw):
    segs = [msh(ctrl, sep=sep, **kw)]
    if evn:
        segs.append(sep.join(["EVN", "A01", "20261201093000"]))
    segs.append(sep.join(["PID", "1", "", pid3, "", "TESTPATIENT^ALPHA", "", dob, "U"]))
    if pv1:
        segs.append(sep.join(["PV1", "1", "I", "WARD1^101^A"]))
    segs += list(extra)
    return "\r".join(segs) + "\r"


def oru(ctrl, obx14="20261201080000", obx11="F", groups=1):
    segs = [msh(ctrl, mtype="ORU^R01^ORU_R01"), "PID|1||MRN20002^^^TESTLAB^MR||TESTPATIENT^BETA||19900215|U"]
    for g in range(1, groups + 1):
        segs.append(f"OBR|{g}|ORD{g}||TESTPANEL^Test panel^L|||20261201070000")
        segs.append(f"OBX|1|NM|TEST1^Test one^L||5.0|mmol/L|||||{obx11}|||{obx14}")
        segs.append(f"OBX|2|NM|TEST2^Test two^L||1.2|mg/dL|||||F|||{obx14}")
    return "\r".join(segs) + "\r"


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
    ap.add_argument("pack", type=pathlib.Path, help="path to packs/health")
    ap.add_argument("parent", type=pathlib.Path, help="folder in which a new test folder is made")
    a = ap.parse_args()
    script = a.pack / "skills" / "hl7-check" / "scripts" / "hl7_check.py"
    if not script.exists():
        print(f"blocked: {script} not found")
        return 2
    work = a.parent / "health-hl7-check"
    if work.exists():
        print(f"blocked: {work} already exists; give a new parent folder")
        return 2
    work.mkdir(parents=True)

    def w(name, text, binary=False):
        path = work / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if binary else text.encode("utf-8"))
        return path

    case("--help works", script, ["--help"], 0, has=["HL7 v2", "Exit codes"])

    good = w("good-adt.hl7", adt("CTRL0001"))
    case("good ADT^A01 passes", script, [good], 0, has=["RESULT pass", "1 of 1"])
    case("ORU^R01 with two OBR groups passes", script, [w("oru2.hl7", oru("LAB0001", groups=2))], 0)
    folder = work / "mixed-ok"
    w("mixed-ok/a.hl7", adt("CTRL0101") + adt("CTRL0102", mtype="ADT^A08^ADT_A01"))
    w("mixed-ok/ack.hl7", "\r".join([msh("ACK0001", mtype="ACK"), "MSA|AA|CTRL0101"]) + "\r")
    w("mixed-ok/orm.txt", "\r".join([msh("ORM0001", mtype="ORM^O01"), "PID|1||MRN3^^^T^MR||TESTPATIENT^GAMMA",
                                     "ORC|NW|ORD9", "OBR|1|ORD9||TESTPANEL^Test panel^L"]) + "\r")
    w("mixed-ok/siu.hl7", "\r".join([msh("SIU0001", mtype="SIU^S12"), "SCH|APT1", "RGS|1"]) + "\r")
    w("mixed-ok/readme.md", "not a message")
    case("folder of ADT, ACK, ORM, SIU passes", script, [folder], 0, has=["5 of 5", "checking 4 file(s)"])
    case("MLLP framing and \\n line ends pass", script,
         [w("mllp.hl7", b"\x0b" + adt("CTRL0201").replace("\r", "\n").encode() + b"\x1c\r", binary=True)], 0)
    case("UTF-8 byte order mark passes", script,
         [w("bom.hl7", b"\xef\xbb\xbf" + adt("CTRL0251").encode(), binary=True)], 0)
    case("other field separator passes", script, [w("bang.hl7", adt("CTRL0301", sep="!"))], 0)
    case("precision and time zone forms pass", script,
         [w("ts.hl7", adt("CTRL0401", ts="20261201093000.1234+0530", dob="198001"))], 0)

    case("file with no MSH at all is blocked", script,
         [w("nomsh/x.hl7", "PID|1||MRN1||TESTPATIENT^DELTA\r"), ], 2, has=["blocked: no HL7 v2 messages"])
    w("half/good.hl7", adt("CTRL0501"))
    w("half/bad.hl7", "PID|1||MRN1||TESTPATIENT^DELTA\r")
    case("text without MSH beside a good file fails", script, [work / "half"], 1, has=["does not start with MSH"])
    case("alphanumeric field separator fails", script, [w("sepA.hl7", "MSHA^~\\&ATESTAPP\r")], 1,
         has=["MSH-1 field separator 'A'"])
    case("repeated encoding characters fail", script, [w("enc.hl7", adt("CTRL0601", enc="^^\\&"))], 1,
         has=["MSH-2 encoding characters"])
    case("lower-case segment id fails", script, [w("lc.hl7", adt("CTRL0701").replace("\rPV1", "\rpv1"))], 1,
         has=["is not three capitals or digits"])
    swapped = "\r".join([msh("CTRL0801"), "PID|1||MRN1^^^T^MR||TESTPATIENT^ECHO", "EVN|A01|20261201093000",
                         "PV1|1|I"]) + "\r"
    case("PID before EVN is out of order", script, [w("order.hl7", swapped)], 1,
         has=["segments out of order: got MSH PID EVN PV1"])
    case("missing PV1 fails", script, [w("nopv1.hl7", adt("CTRL0901", pv1=False))], 1,
         has=["missing required segment(s) PV1"])
    case("segment not in structure fails", script,
         [w("obr.hl7", adt("CTRL1001", extra=["OBR|1|X||TESTPANEL^Test^L"]))], 1, has=["OBR not in the ADT_A01 structure"])
    case("empty PID-3 fails", script, [w("pid3.hl7", adt("CTRL1101", pid3=""))], 1,
         has=["required field PID-3 is empty"])
    case("HL7 null in PID-3 fails", script, [w("pid3null.hl7", adt("CTRL1201", pid3='""'))], 1,
         has=["required field PID-3 is empty"])
    case("empty MSH-10 fails", script, [w("ctrl.hl7", adt(""))], 1, has=["required field MSH-10 is empty"])
    case("ISO-style MSH-7 fails", script, [w("ts-iso.hl7", adt("CTRL1301", ts="2026-12-01 09:30"))], 1,
         has=["MSH-7 '2026-12-01 09:30': not an HL7 timestamp"])
    case("impossible PID-7 fails without printing it", script, [w("dob.hl7", adt("CTRL1401", dob="19801332"))], 1,
         has=["PID-7 shape '99999999': month out of range"], lacks=["19801332"])
    case("31 February fails", script, [w("feb.hl7", adt("CTRL1501", dob="20260231"))], 1,
         has=["day does not exist"])
    case("bad OBX-14 and missing OBX-11 in ORU fail", script, [w("oru-bad.hl7", oru("LAB0002", obx14="12/01/2026", obx11=""))], 1,
         has=["required field OBX-11 is empty in OBX[1]", "OBX-14 in OBX[1] shape '99/99/9999'"])

    mfn = "\r".join([msh("MFN0001", mtype="MFN^M02"), "MFI|PRA"]) + "\r"
    mfn_file = w("mfn.hl7", mfn)
    case("unknown message type is not verified", script, [mfn_file], 2,
         has=["MFN^M02 has no structure in the table", "RESULT not verified"])
    w("nv-and-fail/mfn.hl7", mfn)
    w("nv-and-fail/bad.hl7", adt("CTRL1601", pid3=""))
    case("fail wins over not verified", script, [work / "nv-and-fail"], 1, has=["1 not verified"])
    custom = w("custom-structures.json", json.dumps({"structures": {"MFN^M02": {"value": "MSH MFI [{MFE}]"}}}))
    case("--structures adds a type", script, [mfn_file, "--structures", custom], 0)

    case("Z-segment is a warning", script, [w("z.hl7", adt("CTRL1701", extra=["ZPI|1|TEST"]))], 0,
         has=["WARN", "Z-segment(s) ZPI"])
    case("duplicate control id is a warning", script, [w("dup.hl7", adt("CTRL1801") + adt("CTRL1801"))], 0,
         has=["MSH-10 control id CTRL1801 is used by 2 messages"])
    case("other version is a warning", script, [w("v23.hl7", adt("CTRL1901", version="2.3"))], 0,
         has=["say version 2.3 in MSH-12"])

    case("missing path is blocked", script, [work / "nope.hl7"], 2, has=["blocked:", "does not exist"])
    (work / "empty").mkdir()
    case("empty folder is blocked", script, [work / "empty"], 2, has=["blocked: no HL7 v2 messages"])
    case("broken structures file is blocked", script, [good, "--structures", w("broken.json", "{not json")], 2,
         has=["blocked: cannot read the structures file"])
    case("bad fields file is blocked", script, [good, "--fields", w("f.json", json.dumps({"required": ["PID3"]}))], 2,
         has=["blocked: cannot read the fields file"])

    before = hashlib.sha256(good.read_bytes()).hexdigest()
    subprocess.run([sys.executable, str(script), str(good)], capture_output=True)
    RESULTS["run"] += 1
    if hashlib.sha256(good.read_bytes()).hexdigest() != before or sorted(p.name for p in work.iterdir() if p.name.endswith(".out")):
        RESULTS["wrong"] += 1
        print("BAD input changed or output written")
    else:
        print("ok  input file unchanged after a run")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
