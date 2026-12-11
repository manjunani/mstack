#!/usr/bin/env python3
"""Run settlement-reconcile's script on small made-up captures, settlement reports and bank statements and
compare each exit code with the expected one.

  settlement_reconcile_cases.py <path to packs/payments> <parent folder>

A NEW folder <parent>/payments-settlement-reconcile/ is made (the run refuses if it exists) and filled with CSV
files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text
in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The
script exits 1 when any case is wrong. All ids and amounts are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
CAP_HEAD = ["payment_id", "amount", "currency", "captured_at", "status"]
SET_HEAD = ["type", "payment_id", "gross", "fee", "net", "currency", "payout_id"]
BANK_HEAD = ["date", "description", "amount"]

CAPS = [["p1", "100.00", "USD", "2026-11-20", "captured"],
        ["p2", "50.00", "USD", "2026-11-21", "captured"],
        ["p3", "20.00", "USD", "2026-11-22", "captured"]]
SETS = [["charge", "p1", "100.00", "3.20", "96.80", "USD", "po_1"],
        ["charge", "p2", "50.00", "1.75", "48.25", "USD", "po_1"],
        ["charge", "p3", "20.00", "0.88", "19.12", "USD", "po_1"],
        ["refund", "p2", "-10.00", "0.00", "-10.00", "USD", "po_1"]]
PAYOUT = "154.17"  # 96.80 + 48.25 + 19.12 - 10.00
BANK = [["2026-11-24", "PAYOUT po_1 EXAMPLE PSP", PAYOUT], ["2026-11-24", "RENT", "-900.00"]]


def write(path, head, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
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
    ap.add_argument("pack", help="path to packs/payments")
    ap.add_argument("parent", help="folder in which a new test folder is made")
    a = ap.parse_args()
    script = pathlib.Path(a.pack).resolve() / "skills" / "settlement-reconcile" / "scripts" / "settlement_reconcile.py"
    if not script.is_file():
        print(f"blocked: {script} not found")
        return 2
    work = pathlib.Path(a.parent).resolve() / "payments-settlement-reconcile"
    if work.exists():
        print(f"blocked: {work} already exists; give a new parent folder")
        return 2
    work.mkdir(parents=True)

    def setup(name, caps=CAPS, sets=SETS, bank=BANK):
        d = work / name
        c = write(d / "captures.csv", CAP_HEAD, caps)
        s = write(d / "settlement.csv", SET_HEAD, sets)
        b = write(d / "bank.csv", BANK_HEAD, bank) if bank is not None else None
        return c, s, b

    case("--help prints the docstring", script, ["--help"], 0, has=["net = gross - fee"])

    c, s, b = setup("clean")
    case("clean set passes", script, [c, s, "--bank", b], 0, has=["recomputed net 154.17", "deposit 154.17"])
    case("--deposit equal passes", script, [c, s, "--deposit", PAYOUT], 0)
    case("--deposit short fails", script, [c, s, "--deposit", "150.00"], 1, has=["by -4.17 (short)"])
    case("no deposit is not verified", script, [c, s], 2, has=["no bank deposit given"])
    out = work / "clean" / "report.json"
    case("--out writes a new report", script, [c, s, "--bank", b, "--out", out], 0, has=["report written"])
    case("--out refuses to overwrite", script, [c, s, "--bank", b, "--out", out], 2, has=["already exists"])
    case("--bank and --deposit together are blocked", script, [c, s, "--bank", b, "--deposit", "1"], 2,
         has=["not both"])

    bank = [["2026-11-24", "PAYOUT po_1", "57.37"]]
    c, s, b = setup("cap-missing", sets=SETS[1:], bank=bank)
    case("capture not settled fails", script, [c, s, "--bank", b], 1, has=["captured but not settled: p1"])
    late = [r[:] for r in CAPS]
    late[0][3] = "2026-12-01"
    c, s, b = setup("cutoff", caps=late, sets=SETS[1:], bank=bank)
    case("--cutoff puts a later capture in transit", script,
         [c, s, "--bank", b, "--cutoff", "2026-11-30"], 0, has=["IN TRANSIT p1"], lacks=["captured but not settled"])
    case("bad --cutoff is blocked", script, [c, s, "--bank", b, "--cutoff", "30/11/2026"], 2, has=["not YYYY-MM-DD"])

    c, s, b = setup("extra-settle", sets=SETS + [["charge", "p9", "40.00", "1.46", "38.54", "USD", "po_1"]],
                    bank=[["2026-11-24", "PAYOUT po_1", "192.71"]])
    case("settlement with no capture fails", script, [c, s, "--bank", b], 1, has=["settled but no capture: p9"])

    sets = [r[:] for r in SETS]
    sets[0][2], sets[0][4] = "110.00", "106.80"
    c, s, b = setup("amount", sets=sets, bank=[["2026-11-24", "PAYOUT po_1", "164.17"]])
    case("amount differs fails", script, [c, s, "--bank", b], 1, has=["amount differs for p1"])

    sets = [r[:] for r in SETS]
    sets[1][4] = "48.75"
    c, s, b = setup("bad-net", sets=sets)
    case("net not gross minus fee fails", script, [c, s, "--bank", b], 1, has=["off by 0.50"])

    sets = [r[:] for r in SETS]
    sets[2][5] = "EUR"
    c, s, b = setup("currency", sets=sets)
    case("currency differs fails", script, [c, s, "--bank", b], 1, has=["currency differs for p3"])

    c, s, b = setup("dup-capture", caps=CAPS + [["p1", "100.00", "USD", "2026-11-20", "captured"]])
    case("capture id twice fails", script, [c, s, "--bank", b], 1, has=["p1 is captured twice"])

    c, s, b = setup("dup-settle", sets=SETS + [SETS[0]], bank=[["2026-11-24", "PAYOUT po_1", "250.97"]])
    case("settled id twice fails", script, [c, s, "--bank", b], 1, has=["p1 is settled twice"])

    c, s, b = setup("over-refund", sets=SETS + [["chargeback", "p3", "-20.00", "15.00", "-35.00", "USD", "po_1"],
                                                ["refund", "p3", "-5.00", "0", "-5.00", "USD", "po_1"]],
                    bank=[["2026-11-24", "PAYOUT po_1", "114.17"]])
    case("refunds over the capture fail", script, [c, s, "--bank", b], 1, has=["more than the 20.00 captured"])

    c, s, b = setup("chargeback-ok", sets=SETS + [["chargeback", "p1", "-100.00", "15.00", "-115.00", "USD", "po_1"],
                                                  ["fee", "", "5.00", "", "-5.00", "USD", "po_1"]],
                    bank=[["2026-11-24", "PAYOUT po_1", "34.17"]])
    case("chargeback with fee and fee row pass", script, [c, s, "--bank", b], 0, has=["recomputed net 34.17"])

    c, s, b = setup("stated", sets=SETS + [["payout", "", "", "", "160.00", "USD", "po_1"]])
    case("stated payout differs fails", script, [c, s, "--bank", b], 1, has=["report states 160.00, rows add up to 154.17"])

    c, s, b = setup("short", bank=[["2026-11-24", "PAYOUT po_1", "144.17"]])
    case("deposit short fails", script, [c, s, "--bank", b], 1, has=["10.00 short"])
    c, s, b = setup("no-deposit-row", bank=[["2026-11-24", "RENT", "-900.00"]])
    case("no bank row for payout fails", script, [c, s, "--bank", b], 1, has=["no bank deposit found for payout po_1"])
    c, s, b = setup("two-rows", bank=BANK + [["2026-11-25", "po_1 correction", "1.00"]])
    case("two bank rows for payout not verified", script, [c, s, "--bank", b], 2, has=["2 bank rows mention it"])

    c, s, b = setup("id-prefix", bank=[["2026-11-24", "PAYOUT po_12", PAYOUT]])
    case("payout id is matched as a whole word", script, [c, s, "--bank", b], 1,
         has=["no bank deposit found for payout po_1"])

    c, s, b = setup("earlier-refund", sets=SETS + [["refund", "p0", "-30.00", "0", "-30.00", "USD", "po_1"]],
                    bank=[["2026-11-24", "PAYOUT po_1", "124.17"]])
    case("refund of an earlier payment is info", script, [c, s, "--bank", b], 0, has=["INFO refund of 30.00 for p0"])

    c, s, b = setup("unknown-type", sets=SETS + [["mystery", "", "3.00", "", "3.00", "USD", "po_1"]])
    case("unknown row type is not verified", script, [c, s, "--bank", b], 2, has=["unknown type 'mystery'"])
    case("--type sorts the row", script, [c, s, "--bank", b, "--type", "mystery=adjustment"], 1, has=["3.00 short"])

    sets = [r[:] for r in SETS]
    sets[1][2] = "fifty"
    c, s, b = setup("unreadable", sets=sets)
    case("unreadable amount is not verified", script, [c, s, "--bank", b], 2, has=["unreadable amount 'fifty'"])

    c, s, b = setup("failed-status", caps=CAPS + [["p7", "60.00", "USD", "2026-11-22", "failed"]])
    case("failed capture is skipped", script, [c, s, "--bank", b], 0, has=["1 capture rows skipped"])

    two = SETS + [["charge", "p4", "10.00", "0.59", "9.41", "USD", "po_2"]]
    c, s, b = setup("two-payouts", caps=CAPS + [["p4", "10.00", "USD", "2026-11-23", "captured"]], sets=two)
    case("--deposit with two payouts is blocked", script, [c, s, "--deposit", PAYOUT], 2, has=["give --payout"])
    case("--payout picks one", script, [c, s, "--deposit", PAYOUT, "--payout", "po_1"], 0)
    case("--payout not in report is blocked", script, [c, s, "--deposit", PAYOUT, "--payout", "po_9"], 2,
         has=["not in the settlement report"])

    c, s, b = setup("multi-ccy", sets=SETS + [["charge", "p8", "10.00", "0.50", "9.50", "EUR", "po_1"]],
                    caps=CAPS + [["p8", "10.00", "EUR", "2026-11-23", "captured"]])
    case("two currencies not verified", script, [c, s, "--bank", b], 2, has=["more than one currency"])

    d = work / "odd"
    c = write(d / "captures.csv", ["Ref", "Captured", "Currency"], [["p1", "100.00", "USD"]])
    s = write(d / "settlement.csv", SET_HEAD, [SETS[0]])
    case("unmapped capture columns are blocked", script, [c, s, "--deposit", "96.80"], 2,
         has=["columns seen in captures: Ref", "--map-captures payment_id="])
    case("--map-captures names the columns", script,
         [c, s, "--deposit", "96.80", "--map-captures", "payment_id=Ref", "--map-captures", "amount=Captured"], 0)
    case("bad --map is blocked", script, [c, s, "--map-captures", "invoice=Ref"], 2, has=["not a canonical name"])

    empty = write(work / "empty" / "captures.csv", CAP_HEAD, [])
    case("empty captures are blocked", script, [empty, s], 2, has=["no rows in the captures file"])
    case("missing file is blocked", script, [work / "nope.csv", s], 2, has=["does not exist"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
