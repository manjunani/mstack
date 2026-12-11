#!/usr/bin/env python3
"""Run reconcile's script on small made-up bank and books files and compare each exit code with the expected one.

  reconcile_cases.py <path to packs/finance> <parent folder>

A NEW folder <parent>/finance-reconcile/ is made (the run refuses if it exists) and filled with CSV files built
here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in the
output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The script
exits 1 when any case is wrong. All names, references and amounts are made up. No network.
"""
import argparse
import csv
import hashlib
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["date", "description", "reference", "amount"]


def write_csv(path, rows, head=HEAD):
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
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "reconcile" / "scripts" / "reconcile.py").resolve()
    work = args.parent / "finance-reconcile"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    w = lambda name, rows, head=HEAD: write_csv(work / name, rows, head)

    case("help", script, ["--help"], 0, has=["Exit codes", "many-to-one"])

    bank = w("bank-ok.csv", [["2026-11-03", "Payment INV-1", "INV-1", "100.00"],
                             ["2026-11-05", "Card", "CARD-9", "-20.50"]])
    books = w("books-ok.csv", [["2026-11-02", "Receipt", "INV-1", "100.00"],
                               ["2026-11-05", "Card", "CARD-9", "-20.50"]])
    case("all lines match passes", script, [bank, books], 0, has=["RESULT pass", "2 matches covering 4 of 4"])

    bank = w("bank-amt.csv", [["2026-11-03", "Payment", "", "75.00"]])
    books = w("books-amt.csv", [["2026-11-01", "Receipt", "R-1", "75.00"]])
    case("amount and date match without reference", script, [bank, books], 0, has=["M1 amount"], lacks=["FAIL"])

    bank = w("bank-diff.csv", [["2026-11-06", "Transfer", "INV-3305", "1520.00"]])
    books = w("books-diff.csv", [["2026-11-05", "Receipt", "INV-3305", "1250.00"]])
    case("same reference, amount differs fails", script, [bank, books], 1,
         has=["AMOUNT DIFFERS reference INV-3305", "difference 270.00"])

    bank = w("bank-un.csv", [["2026-11-03", "Payment", "INV-1", "100.00"], ["2026-11-28", "Fee", "FEE", "-15.00"]])
    books = w("books-un.csv", [["2026-11-02", "Receipt", "INV-1", "100.00"]])
    case("unmatched line without balances fails", script, [bank, books], 1,
         has=["UNMATCHED in bank, not in books: bank row 3", "UNMATCHED LINES 1 in bank only"])
    case("balances explain the fee: pass", script, [bank, books, "--bank-balance", "1085.00",
                                                    "--books-balance", "1100.00"], 0,
         has=["unexplained difference: 0.00", "1 reconciling item"])
    case("balances that do not explain: fail", script, [bank, books, "--bank-balance", "1085.00",
                                                       "--books-balance", "1112.00"], 1,
         has=["UNEXPLAINED DIFFERENCE -12.00"])

    bank = w("bank-batch.csv", [["2026-11-10", "Deposit batch", "DEP-1", "900.00"]])
    books = w("books-batch.csv", [["2026-11-09", "Sale", "R-31", "300.00"], ["2026-11-09", "Sale", "R-32", "250.00"],
                                  ["2026-11-10", "Sale", "R-33", "350.00"]])
    case("bank batch = three books lines", script, [bank, books], 0, has=["MANY-TO-ONE bank row 2", "books row 4"])
    case("--max-group 2 cannot find the batch", script, [bank, books, "--max-group", "2"], 1, has=["UNMATCHED"])

    bank = w("bank-split.csv", [["2026-11-11", "Settlement 1", "S1", "60.00"], ["2026-11-12", "Settlement 2", "S2", "40.00"]])
    books = w("books-split.csv", [["2026-11-11", "Card takings", "TAK-11", "100.00"]])
    case("one books line = two bank lines", script, [bank, books], 0, has=["MANY-TO-ONE books row 2"])

    bank = w("bank-amb.csv", [["2026-11-10", "Payment", "", "50.00"]])
    books = w("books-amb.csv", [["2026-11-09", "Receipt A", "A-1", "50.00"], ["2026-11-11", "Receipt B", "B-1", "50.00"]])
    case("two equally near candidates: not verified", script, [bank, books, "--bank-balance", "50",
                                                              "--books-balance", "100"], 2,
         has=["AMBIGUOUS bank row 2", "RESULT not verified"])

    bank = w("bank-amb3.csv", [["2026-11-10", "Deposit", "DEP-5", "30.00"]])
    books = w("books-amb3.csv", [["2026-11-10", "a", "a", "10.00"], ["2026-11-10", "b", "b", "20.00"],
                                 ["2026-11-10", "c", "c", "15.00"], ["2026-11-10", "d", "d", "15.00"]])
    case("two ways to make the sum: not verified", script, [bank, books, "--bank-balance", "30",
                                                           "--books-balance", "60"], 2,
         has=["more than one set of books lines"])

    bank = w("bank-far.csv", [["2026-11-20", "Payment", "INV-7", "80.00"]])
    books = w("books-far.csv", [["2026-11-02", "Receipt", "INV-7", "80.00"]])
    case("same reference far apart: note and fail", script, [bank, books], 1, has=["18 days apart (window 3)"])
    case("--window 20 matches it", script, [bank, books, "--window", "20"], 0, has=["M1 reference"])

    bank = w("bank-bad.csv", [["2026-11-03", "Payment", "INV-1", "one hundred"], ["2026-11-05", "Card", "C", "-5.00"]])
    books = w("books-bad.csv", [["2026-11-05", "Card", "C", "-5.00"]])
    case("unreadable amount: not verified", script, [bank, books], 2, has=["unreadable amount 'one hundred'"])
    bank = w("bank-bad-date.csv", [["03/11/2026", "Payment", "INV-1", "10.00"], ["2026-11-05", "Card", "C", "-5.00"]])
    case("unreadable date: not verified", script, [bank, books], 2, has=["unreadable date '03/11/2026'"])
    bank = w("bank-fmt.csv", [["05/11/2026", "Card", "C", "-5.00"]])
    books_fmt = w("books-fmt.csv", [["05/11/2026", "Card", "C", "-5.00"]])
    case("--date-format reads other dates", script, [bank, books_fmt, "--date-format", "%d/%m/%Y"], 0)

    case("missing file is blocked", script, [work / "nope.csv", books], 2, has=["does not exist"])
    case("one balance only is blocked", script, [bank, books_fmt, "--bank-balance", "10"], 2, has=["or neither"])
    empty = work / "empty.csv"
    empty.write_text("date,amount\n")
    case("empty file is blocked", script, [empty, books], 2, has=["has no rows"])

    odd = w("bank-odd.csv", [["2026-11-05", "Card", "C", "-5.00"]], ["Posted", "Text", "Ref", "Value (USD)"])
    case("no amount column is blocked", script, [odd, books], 2, has=["columns seen: Posted", "--bank-map amount="])
    case("--bank-map names the column", script, [odd, books, "--bank-map", "amount=Value (USD)"], 0)
    case("bad --bank-map is blocked", script, [odd, books, "--bank-map", "money=Value (USD)"], 2,
         has=["not a canonical name"])

    cur_bank = w("bank-cur.csv", [["2026-11-05", "Card", "C", "-5.00", "USD"]], HEAD + ["currency"])
    cur_books = w("books-cur.csv", [["2026-11-05", "Card", "C", "-5.00", "EUR"]], HEAD + ["currency"])
    case("mixed currencies are blocked", script, [cur_bank, cur_books], 2, has=["more than one currency", "fx-check"])

    io_bank = w("bank-io.csv", [["2026-11-02", "Card", "SUB-1", "", "49.00"], ["2026-11-06", "Transfer", "INV-2", "410.00", ""]],
                ["Date", "Details", "Ref", "Money In", "Money Out"])
    dc_books = w("books-dc.csv", [["2026-11-01", "Subscription", "SUB-1", "", "49.00"],
                                  ["2026-11-05", "Receipt", "INV-2", "410.00", ""]],
                 ["date", "memo", "reference", "debit", "credit"])
    case("money in/out bank vs debit/credit books", script, [io_bank, dc_books], 0, has=["2 matches"])
    neg_books = w("books-neg.csv", [["2026-11-01", "Subscription", "SUB-1", "49.00"],
                                    ["2026-11-05", "Receipt", "INV-2", "-410.00"]])
    case("reversed books sign fails", script, [io_bank, neg_books], 1, has=["UNMATCHED"])
    case("--negate-books fixes the sign", script, [io_bank, neg_books, "--negate-books"], 0)

    bank = w("bank-dec.csv", [["2026-11-10", "Deposit", "D", "0.30"]])
    books = w("books-dec.csv", [["2026-11-10", "a", "a", "0.10"], ["2026-11-10", "b", "b", "0.20"]])
    case("0.10 + 0.20 = 0.30 in Decimal", script, [bank, books], 0, has=["MANY-TO-ONE"])

    bank = w("bank-desc.csv", [["2026-11-03", "Faster payment ref INV-5501 thanks", "FP99812", "300.00"]])
    books = w("books-desc.csv", [["2026-11-03", "Receipt", "INV-5501", "300.00"]])
    case("books reference found in bank description", script, [bank, books], 0, has=["M1 reference"])

    bank = w("bank-prefix.csv", [["2026-11-03", "Pay", "INV-12", "250.00"], ["2026-11-03", "Pay", "INV-1", "100.00"]])
    books = w("books-prefix.csv", [["2026-11-03", "Receipt", "INV-1", "100.00"]])
    case("INV-1 is not read inside INV-12", script, [bank, books], 1,
         has=["M1 reference: bank row 3", "UNMATCHED in bank, not in books: bank row 2"], lacks=["AMOUNT DIFFERS"])

    bank = w("bank-stale.csv", [["2026-10-01", "Fee", "F-1", "-3.00"], ["2026-11-30", "Card", "C", "-5.00"]])
    books = w("books-stale.csv", [["2026-11-30", "Card", "C", "-5.00"]])
    case("old unmatched line warns", script, [bank, books, "--bank-balance", "-8", "--books-balance", "-5"], 0,
         has=["WARN bank row 2", "60 days older"])

    bank = w("bank-out.csv", [["2026-11-05", "Card", "C", "-5.00"]])
    before = hashlib.sha256(bank.read_bytes()).hexdigest()
    out = work / "rec.csv"
    case("--out writes a new file", script, [bank, w("books-out.csv", [["2026-11-05", "Card", "C", "-5.00"]]),
                                             "--out", out], 0, has=[f"wrote {out}"])
    RESULTS["run"] += 1
    if not out.is_file() or "matched" not in out.read_text() or hashlib.sha256(bank.read_bytes()).hexdigest() != before:
        RESULTS["wrong"] += 1
        print("BAD --out file content or input changed")
    else:
        print("ok  --out file lists statuses and the input is unchanged")
    case("--out refuses to overwrite", script, [bank, work / "books-out.csv", "--out", out], 2, has=["refuses to overwrite"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
