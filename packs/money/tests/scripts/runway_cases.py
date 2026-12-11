#!/usr/bin/env python3
"""Run the runway skill's script on small made-up exports and compare each exit code with the expected one.

  runway_cases.py <path to packs/money> <parent folder>

A NEW folder <parent>/money-runway/ is made (the run refuses if it exists) and filled with CSV fixtures built
here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the
exit code. The script exits 1 when any case is wrong. Nothing outside <parent> is written. No network.
All money figures are made up.
"""
import argparse
import pathlib
import subprocess
import sys
from decimal import Decimal as D

RESULTS = {"run": 0, "wrong": 0}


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


def monthly(months, pattern, year=2026, skip=(), closing=None, extra=()):
    """Rows (date, description, amount) for each month; balance column chosen so the last balance is `closing`."""
    rows = []
    for m in months:
        if m in skip:
            continue
        for day, desc, amt in pattern:
            rows.append((f"{year}-{m:02d}-{day:02d}", desc, D(amt)))
    rows += list(extra)
    rows.sort(key=lambda r: r[0])
    return rows


def write_signed(path, rows, closing=None, balance=True):
    lines = ["date,description,amount" + (",balance" if balance else "")]
    bal = (closing if closing is not None else D(100000)) - sum(r[2] for r in rows)
    for d, desc, a in rows:
        bal += a
        lines.append(f"{d},{desc},{a:.2f}" + (f",{bal:.2f}" if balance else ""))
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


PATTERN = [(1, "Office rent", -10000), (5, "Customer payments", 20000), (25, "Payroll", -40000)]


def build(root):
    f = {}
    write_signed(root / "steady.csv", monthly(range(1, 13), PATTERN), closing=D(240000))
    f["steady"] = root / "steady.csv"
    write_signed(root / "profitable.csv", monthly(range(1, 7), [(1, "Rent", -5000), (10, "Sales", 25000)]), closing=D(50000))
    f["profitable"] = root / "profitable.csv"
    write_signed(root / "gap.csv", monthly(range(1, 13), PATTERN, skip=(10,)), closing=D(240000))
    f["gap"] = root / "gap.csv"
    write_signed(root / "short.csv", monthly(range(10, 13), PATTERN), closing=D(90000))
    f["short"] = root / "short.csv"
    write_signed(root / "nobalance.csv", monthly(range(1, 13), PATTERN), balance=False)
    f["nobalance"] = root / "nobalance.csv"
    # One-off: a big equipment purchase in November, tagged.
    oneoff = monthly(range(1, 13), PATTERN, extra=[("2026-11-12", "Laptops one-off", D(-60000))])
    write_signed(root / "oneoff.csv", oneoff, closing=D(240000))
    f["oneoff"] = root / "oneoff.csv"
    # Broken balance: one balance typed wrong.
    write_signed(root / "broken.csv", monthly(range(1, 13), PATTERN), closing=D(240000))
    text = (root / "broken.csv").read_text().splitlines()
    parts = text[10].split(",")
    parts[3] = f"{D(parts[3]) + D(500):.2f}"
    text[10] = ",".join(parts)
    (root / "broken-balance.csv").write_text("\n".join(text) + "\n")
    f["broken"] = root / "broken-balance.csv"
    # Debit/credit style, newest first, with a currency symbol and thousands separators.
    lines = ["Date,Narration,Debit,Credit,Balance"]
    rows = monthly(range(1, 13), PATTERN)
    bal = D(240000) - sum(r[2] for r in rows)
    built = []
    for d, desc, a in rows:
        bal += a
        dd = f"{d[8:10]}/{d[5:7]}/{d[0:4]}"
        built.append(f'{dd},{desc},"{"₹" + format(-a, ",.2f") if a < 0 else ""}","{format(a, ",.2f") if a > 0 else ""}","{format(bal, ",.2f")}"')
    lines += list(reversed(built))
    (root / "debit-credit.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    f["dc"] = root / "debit-credit.csv"
    # Unreadable rows.
    text = (root / "nobalance.csv").read_text().splitlines()
    text.insert(5, "13/45/2026,Bad date,-100.00")
    text.insert(9, "2026-03-03,Bad amount,abc")
    (root / "bad-rows.csv").write_text("\n".join(text) + "\n")
    f["bad"] = root / "bad-rows.csv"
    (root / "nodate.csv").write_text("when,amount\nyesterday,10\n")
    f["nodate"] = root / "nodate.csv"
    (root / "noamount.csv").write_text("date,description\n2026-01-01,Rent\n")
    f["noamount"] = root / "noamount.csv"
    (root / "empty.csv").write_text("")
    f["empty"] = root / "empty.csv"
    (root / "sheet.xlsx").write_bytes(b"PK\x03\x04")
    f["xlsx"] = root / "sheet.xlsx"
    # Cash already gone.
    write_signed(root / "overdrawn.csv", monthly(range(1, 7), PATTERN), closing=D(-2000))
    f["overdrawn"] = root / "overdrawn.csv"
    return f


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", type=pathlib.Path)
    parser.add_argument("parent", type=pathlib.Path)
    args = parser.parse_args()
    script = args.pack / "skills" / "runway" / "scripts" / "runway.py"
    root = args.parent / "money-runway"
    if root.exists():
        print(f"{root} exists; remove it or give another parent folder")
        return 2
    root.mkdir(parents=True)
    f = build(root)

    RESULTS["run"] += 1
    helped = subprocess.run([sys.executable, str(script), "--help"], capture_output=True, text=True)
    if helped.returncode != 0 or "Exit codes" not in helped.stdout:
        RESULTS["wrong"] += 1
        print("BAD help")
    else:
        print("ok  help: exit 0")

    case("steady burn: 8.0 months", script, [str(f["steady"])], 0,
         has=["runway: 8.0 months", "2027-08-25", "2026-09, 2026-10, 2026-11", "every row adds up", "partial month"])
    case("steady burn with floor 6: pass", script, [str(f["steady"]), "--floor", "6"], 0)
    case("steady burn with floor 9: fail", script, [str(f["steady"]), "--floor", "9"], 1, has=["below the floor"])
    case("six-month window", script, [str(f["steady"]), "--months", "6"], 0, has=["2026-06, 2026-07"])
    case("as-of month end counts that month", script, [str(f["steady"]), "--as-of", "2026-11-30", "--cash-now", "300000"], 0,
         has=["2026-09, 2026-10, 2026-11", "runway: 10.0 months", "after --as-of"])
    case("as-of earlier: cash is the balance on that date", script, [str(f["steady"]), "--as-of", "2026-11-30"], 0,
         has=["last balance on or before --as-of", "after --as-of"])
    case("profitable: no run-out date", script, [str(f["profitable"])], 0, has=["no run-out date"], lacks=["runway: "])
    case("gap month: not verified, figure shown", script, [str(f["gap"])], 2,
         has=["UNVERIFIED", "2026-10", "no rows inside the window"])
    case("too few months: not verified", script, [str(f["short"])], 2, has=["only 2 full month(s)"])
    case("too few months, lower minimum: pass", script, [str(f["short"]), "--min-months", "2"], 0, has=["only 2 full months available"])
    case("no balance, no cash: blocked", script, [str(f["nobalance"])], 2, has=["--cash-now"])
    case("no balance, cash given: pass", script, [str(f["nobalance"]), "--cash-now", "240000"], 0, has=["runway: 8.0 months"])
    case("one-off left out and listed", script, [str(f["oneoff"]), "--cash-now", "180000"], 0,
         has=["one-off rows left out", "-60,000.00", "runway: 6.0 months"])
    case("balance does not add up: fail", script, [str(f["broken"])], 1, has=["balance does not add up at line"])
    case("debit/credit, newest first, symbols", script, [str(f["dc"])], 0,
         has=["amounts: debit/credit", "runway: 8.0 months", "every row adds up"])
    case("unreadable rows: not verified", script, [str(f["bad"]), "--cash-now", "240000"], 2,
         has=["unreadable line 6", "unreadable line 10", "2 row(s) could not be read"])
    case("no date column: blocked", script, [str(f["nodate"])], 2, has=["no date column"])
    case("no amount column: blocked", script, [str(f["noamount"])], 2, has=["no amount column"])
    case("empty file: blocked", script, [str(f["empty"])], 2, has=["empty"])
    case("spreadsheet: blocked", script, [str(f["xlsx"])], 2, has=["export the sheet to CSV"])
    case("missing file: blocked", script, [str(root / "nope.csv")], 2, has=["not a file"])
    case("cash below zero: fail", script, [str(f["overdrawn"])], 1, has=["no runway left"])
    case("bad column override: blocked", script, [str(f["steady"]), "--amount-col", "nope"], 2, has=["is not a column"])
    out_json = root / "result.json"
    case("json written", script, [str(f["steady"]), "--json", str(out_json)], 0, has=["wrote"])
    RESULTS["run"] += 1
    if not out_json.exists() or '"runway_months": "8.0"' not in out_json.read_text():
        RESULTS["wrong"] += 1
        print("BAD json content")
    else:
        print("ok  json content")
    case("json refuses to overwrite", script, [str(f["steady"]), "--json", str(out_json)], 2, has=["exists"])
    original = f["steady"].read_bytes()
    RESULTS["run"] += 1
    if f["steady"].read_bytes() != original:
        RESULTS["wrong"] += 1
        print("BAD input changed")
    else:
        print("ok  input file unchanged")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
