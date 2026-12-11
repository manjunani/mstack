#!/usr/bin/env python3
"""Run donation-reconcile's script on small made-up exports and compare each exit code with the expected one.

  donation_reconcile_cases.py <path to packs/nonprofit> <parent folder>

A NEW folder <parent>/nonprofit-donation-reconcile/ is made (the run refuses if it exists) and filled with donor,
processor and bank CSV files built here. Each case prints one line: ok or BAD, the label, the exit code. A case
can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits
the exit code. The last line is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
All ids and amounts are made up. No network.
"""
import argparse
import csv
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
DHEAD = ["gift_id", "date", "donor_id", "amount", "method", "processor_ref", "deposit_ref", "receipt_id", "status",
         "currency"]
PHEAD = ["id", "created", "type", "amount", "fee", "net", "payout_id", "refund_of", "currency"]
BHEAD = ["date", "description", "amount"]


def gift(gid, amount, method="card", ref="", dep="", receipt="", status="completed", currency="USD"):
    return dict(gift_id=gid, date="2026-11-05", donor_id="D-" + gid[-3:], amount=amount, method=method,
                processor_ref=ref, deposit_ref=dep, receipt_id=receipt, status=status, currency=currency)


def charge(tid, gross, fee, net, payout="po_1", kind="charge", orig="", currency="usd"):
    return dict(id=tid, created="2026-11-05", type=kind, amount=gross, fee=fee, net=net, payout_id=payout,
                refund_of=orig, currency=currency)


def bank(ref, amount):
    return dict(date="2026-11-12", description=ref, amount=amount)


def write(path, rows, head):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def base():
    """A clean set: two card gifts in one payout, two cheques in one deposit."""
    d = [gift("G-001", "100.00", ref="ch_1"), gift("G-002", "300.00", ref="ch_2", receipt="R-1"),
         gift("G-003", "50.00", method="check", dep="DEP-1"), gift("G-004", "20.00", method="cash", dep="DEP-1")]
    p = [charge("ch_1", "100.00", "3.20", "96.80"), charge("ch_2", "300.00", "9.00", "291.00")]
    b = [bank("STRIPE PAYOUT po_1", "387.80"), bank("DEPOSIT DEP-1", "70.00"), bank("Rent", "-500.00")]
    return d, p, b


def make(work, name, d, p, b, dhead=DHEAD, phead=PHEAD, bhead=BHEAD):
    folder = work / name
    args = ["--donors", write(folder / "donors.csv", d, dhead)]
    if p is not None:
        args += ["--processor", write(folder / "processor.csv", p, phead)]
    if b is not None:
        args += ["--bank", write(folder / "bank.csv", b, bhead)]
    return args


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


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "donation-reconcile" / "scripts" / "donation_reconcile.py").resolve()
    work = args.parent / "nonprofit-donation-reconcile"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "Publication 1771"])

    d, p, b = base()
    case("clean set passes", script, make(work, "clean", d, p, b), 0,
         has=["RESULT pass", "payout po_1: net 387.80", "deposit DEP-1", "fees: 2 row(s), total 12.20",
              "withdrawal line(s) ignored"], lacks=["FAIL"])

    d, p, b = base()
    p.append(charge("ch_9", "40.00", "1.46", "38.54"))
    b[0]["amount"] = "426.34"
    case("processor charge with no gift fails", script, make(work, "orphan-charge", d, p, b), 1,
         has=["processor charge ch_9 (40.00): unmatched"])

    d, p, b = base()
    d.append(gift("G-005", "75.00", ref="ch_7"))
    case("gift whose charge is missing fails", script, make(work, "orphan-gift", d, p, b), 1,
         has=["gift G-005 (75.00): unmatched, processor ref ch_7"])

    d, p, b = base()
    d.append(gift("G-006", "15.00", method="", ref="", dep=""))
    case("gift with no ref and no deposit fails", script, make(work, "no-link", d, p, b), 1,
         has=["gift G-006 (15.00): unmatched gift, no processor ref and no deposit ref"])

    d, p, b = base()
    d[0]["amount"] = "110.00"
    case("gift amount differs from charge fails", script, make(work, "amount-diff", d, p, b), 1,
         has=["donor database says 110.00, processor charge ch_1 says 100.00"])

    d, p, b = base()
    p[0]["net"] = "97.00"
    b[0]["amount"] = "388.00"
    case("fee arithmetic wrong fails", script, make(work, "fee-maths", d, p, b), 1,
         has=["gross 100.00 - fee 3.20 = 96.80, but net says 97.00"])

    d, p, b = base()
    p.append(charge("re_1", "-100.00", "0.00", "-100.00", payout="po_1", kind="refund", orig="ch_1"))
    b[0]["amount"] = "287.80"
    case("refund not marked in donor database fails", script, make(work, "refund-unmarked", d, p, b), 1,
         has=["processor refund re_1 (-100.00) of ch_1: gift G-001 is not marked refunded"])
    d[0]["status"] = "refunded"
    case("refund marked in donor database passes", script, make(work, "refund-marked", d, p, b), 0,
         has=["refund re_1 of ch_1: -100.00"])

    d, p, b = base()
    d[1]["status"] = "refunded"
    case("gift marked refunded with no processor refund fails", script, make(work, "refund-missing", d, p, b), 1,
         has=["gift G-002: marked refunded in the donor database, but the processor export has no refund of ch_2"])

    d, p, b = base()
    p.append(charge("re_x", "-20.00", "0.00", "-20.00", kind="refund", orig="ch_404"))
    b[0]["amount"] = "367.80"
    case("refund linked to no gift fails", script, make(work, "refund-orphan", d, p, b), 1,
         has=["processor refund re_x (-20.00): not linked to any gift"])

    d, p, b = base()
    b[0]["amount"] = "390.00"
    case("payout not equal to bank deposit fails", script, make(work, "payout-diff", d, p, b), 1,
         has=["payout po_1: processor net 387.80, bank deposit 390.00", "off by 2.20"])

    d, p, b = base()
    b[0]["description"] = "STRIPE TRANSFER"
    case("payout with no bank line fails and the line is unexplained", script, make(work, "payout-missing", d, p, b), 1,
         has=["payout po_1 (387.80, 2 processor rows): no bank deposit names it", "deposit not explained"])

    d, p, b = base()
    b[0]["description"] = "STRIPE PAYOUT po_10"
    case("payout id matched as a whole word only", script, make(work, "payout-token", d, p, b), 1,
         has=["payout po_1 (387.80"])

    d, p, b = base()
    b[1]["amount"] = "60.00"
    case("cheque deposit total wrong fails", script, make(work, "deposit-diff", d, p, b), 1,
         has=["deposit DEP-1: gifts add up to 70.00, bank deposit 60.00"])

    d, p, b = base()
    b.append(bank("Interest", "1.25"))
    case("unexplained bank credit fails", script, make(work, "extra-credit", d, p, b), 1,
         has=["bank row 5 (1.25, 'Interest'): deposit not explained"])

    d, p, b = base()
    d[1]["receipt_id"] = ""
    case("gift over threshold with no receipt fails", script, make(work, "no-receipt", d, p, b), 1,
         has=["gift G-002 (300.00): at or above the threshold 250, no receipt issued"])
    case("higher threshold from --threshold passes", script,
         make(work, "no-receipt-500", d, p, b) + ["--threshold", "500"], 0, has=["receipt threshold: 500 from --threshold"])
    case("lower threshold catches smaller gifts", script,
         make(work, "receipt-50", *base()) + ["--threshold", "50"], 1,
         has=["gift G-001 (100.00)", "gift G-003 (50.00)"], lacks=["gift G-004 (20.00): at or above"])

    d, p, b = base()
    d[0]["receipt_id"] = "R-1"
    case("receipt id used twice fails", script, make(work, "dup-receipt", d, p, b), 1,
         has=["receipt R-1: used on 2 gifts"])

    d, p, b = base()
    d.append(gift("G-001", "5.00", method="cash", dep="DEP-1"))
    b[1]["amount"] = "75.00"
    case("gift id used twice fails", script, make(work, "dup-gift", d, p, b), 1, has=["gift G-001: id used twice"])

    d, p, b = base()
    d.append(gift("G-007", "999.00", ref="ch_void", status="void"))
    case("void gift is skipped", script, make(work, "void", d, p, b), 0, has=["status void, skipped"])

    d, p, b = base()
    p.append(charge("ch_3", "10.00", "0.59", "9.41", payout=""))
    d.append(gift("G-008", "10.00", ref="ch_3"))
    case("charge with no payout yet is in transit, not a fail", script, make(work, "transit", d, p, b), 0,
         has=["WARN processor ch_3 (9.41): no payout id yet, in transit"])

    d, p, b = base()
    case("no bank file is not verified", script, make(work, "no-bank", d, p, None), 2,
         has=["payout(s) not matched to the bank", "offline gift(s) not matched"])
    case("no processor file is not verified", script, make(work, "no-proc", d, None, None), 2,
         has=["online gift(s) not matched: no --processor file given"])

    d, p, b = base()
    d[0]["amount"] = "one hundred"
    case("unreadable gift amount is not verified", script, make(work, "unreadable", d, p, b), 2,
         has=["NOT VERIFIED gift G-001: unreadable amount", "NOT VERIFIED processor charge ch_1"],
         lacks=["FAIL processor charge ch_1"])

    d, p, b = base()
    d[2]["amount"] = "fifty"
    case("unreadable cheque amount leaves its deposit not verified", script, make(work, "unreadable-dep", d, p, b), 2,
         has=["NOT VERIFIED deposit DEP-1"], lacks=["FAIL deposit DEP-1"])

    d, p, b = base()
    d[2]["currency"] = "EUR"
    case("mixed currencies are not verified", script, make(work, "currency", d, p, b), 2,
         has=["more than one currency"])

    d, p, b = base()
    head = [h for h in DHEAD if h != "receipt_id"]
    case("no receipt column is not verified", script, make(work, "no-receipt-col", d, p, b, dhead=head), 2,
         has=["no receipt column in the donor file"])

    d, p, b = base()
    case("parentheses and currency symbols are read", script,
         make(work, "formats", d, p, [bank("STRIPE PAYOUT po_1", "$387.80"), bank("DEPOSIT DEP-1", "70.00 USD"),
                                      bank("Fee", "(12.00)")]), 0, has=["RESULT pass"])

    case("missing donors file is blocked", script, ["--donors", work / "nope.csv"], 2, has=["does not exist"])

    d, p, b = base()
    odd = ["Ref", "When", "Who", "Gift Amt", "Method", "Txn", "Deposit", "Receipt", "Status", "Currency"]
    rows = [dict(zip(odd, [r[h] for h in DHEAD])) for r in d]
    argv = make(work, "odd-headers", rows, p, b, dhead=odd)
    case("unmapped amount column is blocked", script, argv, 2,
         has=["columns seen in donors.csv: Ref", "--map donors.gift_id="])
    case("--map names the columns", script,
         argv + ["--map", "donors.gift_id=Ref", "--map", "donors.amount=Gift Amt",
                 "--map", "donors.processor_ref=Txn", "--map", "donors.deposit_ref=Deposit"], 0, has=["RESULT pass"])
    case("bad --map is blocked", script, argv + ["--map", "donor.amount=Gift Amt"], 2, has=["not a known FILE.CANON"])

    empty = write(work / "empty" / "donors.csv", [], DHEAD)
    case("empty donor file is blocked", script, ["--donors", empty], 2, has=["blocked: no gifts found"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
