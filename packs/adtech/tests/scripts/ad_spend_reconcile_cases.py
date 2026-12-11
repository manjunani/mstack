#!/usr/bin/env python3
"""Run ad-spend-reconcile's script on small made-up spend, invoice and budget files and compare each result.

  ad_spend_reconcile_cases.py <path to packs/adtech> <parent folder>

A NEW folder <parent>/adtech-ad-spend-reconcile/ is made (the run refuses if it exists) and filled with CSV files
built here. Each check prints one line: ok or BAD, the label and the exit code. A check can require text in the
output or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The script exits
1 when any check is wrong. All platforms, campaigns, invoice numbers and amounts are made up. No network.
"""
import argparse
import csv
import hashlib
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
SPEND_HEAD = ["platform", "campaign", "date", "spend", "currency"]
INV_HEAD = ["invoice_number", "platform", "campaign", "month", "amount", "currency"]
BUD_HEAD = ["platform", "campaign", "month", "budget", "currency"]


def write_csv(path, head, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)
    return path


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def check(label, script, argv, want, has=(), lacks=()):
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
    record(label, problems, text, out.returncode)


def record(label, problems, text="", code=None):
    RESULTS["run"] += 1
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: {'; '.join(problems)}")
        if text:
            print("    " + "\n    ".join(text.strip().splitlines()[-12:]))
    else:
        print(f"ok  {label}" + (f" (exit {code})" if code is not None else ""))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "ad-spend-reconcile" / "scripts" / "ad_spend_reconcile.py").resolve()
    work = args.parent / "adtech-ad-spend-reconcile"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    spend = write_csv(work / "spend.csv", SPEND_HEAD, [
        ["Google Ads", "Generic Search", "2026-10-07", "900.00", "USD"],
        ["Google Ads", "Generic Search", "2026-10-21", "900.00", "USD"],
        ["Meta", "Spring Sale", "2026-10-05", "2000.00", "USD"],
        ["Meta", "Spring Sale", "2026-10-19", "2000.00", "USD"],
    ])
    inv = write_csv(work / "inv.csv", INV_HEAD, [
        ["INV-1", "Google Ads", "Generic Search", "2026-10", "1800.00", "USD"],
        ["INV-2", "Meta", "Spring Sale", "2026-10", "4000.00", "USD"],
    ])
    bud = write_csv(work / "bud.csv", BUD_HEAD, [
        ["Google Ads", "Generic Search", "2026-10", "2000.00", "USD"],
        ["Meta", "Spring Sale", "2026-10", "4000.00", "USD"],
    ])
    full = ["--spend", spend, "--invoices", inv, "--budget", bud]
    before = {p: digest(p) for p in (spend, inv, bud)}

    check("help", script, ["--help"], 0, has=["Exit codes", "not billed"])
    check("everything reconciles", script, full, 0, has=["RESULT pass", "matching: 2", "over budget: 0"],
          lacks=["FAIL"])
    record("inputs are not changed", [f"{p.name} changed" for p in before if digest(p) != before[p]])

    mis = write_csv(work / "inv-mismatch.csv", INV_HEAD, [
        ["INV-1", "Google Ads", "Generic Search", "2026-10", "2000.00", "USD"],
        ["INV-2", "Meta", "Spring Sale", "2026-10", "4000.00", "USD"],
    ])
    check("invoice above export fails", script, ["--spend", spend, "--invoices", mis, "--budget", bud], 1,
          has=["mismatch: Google Ads / Generic Search / 2026-10", "200.00 more"])

    near = write_csv(work / "inv-near.csv", INV_HEAD, [
        ["INV-1", "Google Ads", "Generic Search", "2026-10", "1804.50", "USD"],
        ["INV-2", "Meta", "Spring Sale", "2026-10", "3999.40", "USD"],
    ])
    check("difference within tolerance passes", script, ["--spend", spend, "--invoices", near, "--budget", bud], 0,
          has=["difference 4.50 within 9.00", "difference -0.60 within"])
    check("zero tolerance fails the small gap", script,
          ["--spend", spend, "--invoices", near, "--budget", bud, "--tolerance", "0", "--tolerance-pct", "0"], 1,
          has=["invoiced 4.50 more", "invoiced 0.60 less"])

    extra = write_csv(work / "inv-extra.csv", INV_HEAD, [
        ["INV-1", "Google Ads", "Generic Search", "2026-10", "1800.00", "USD"],
        ["INV-2", "Meta", "Spring Sale", "2026-10", "4000.00", "USD"],
        ["INV-3", "Google Ads", "Brand Search", "2026-10", "640.00", "USD"],
    ])
    check("invoice line with no spend fails", script, ["--spend", spend, "--invoices", extra, "--budget", bud], 1,
          has=["unmatched invoice line: INV-3 Google Ads / Brand Search / 2026-10 640.00"])

    short = write_csv(work / "inv-short.csv", INV_HEAD, [["INV-1", "Google Ads", "Generic Search", "2026-10",
                                                          "1800.00", "USD"]])
    check("spend with no invoice fails", script, ["--spend", spend, "--invoices", short, "--budget", bud], 1,
          has=["not billed: Meta / Spring Sale / 2026-10 export spend 4000.00"])

    dup = write_csv(work / "inv-dup.csv", INV_HEAD, [
        ["INV-1", "Google Ads", "Generic Search", "2026-10", "1800.00", "USD"],
        ["INV-2", "Meta", "Spring Sale", "2026-10", "4000.00", "USD"],
        ["INV-2", "Meta", "Spring Sale", "2026-10", "4000.00", "USD"],
    ])
    check("duplicate invoice line fails and is counted once", script,
          ["--spend", spend, "--invoices", dup, "--budget", bud], 1,
          has=["duplicate invoice line: INV-2", "counted once", "RESULT fail: 1 problem"], lacks=["mismatch:"])

    tight = write_csv(work / "bud-tight.csv", BUD_HEAD, [
        ["Google Ads", "Generic Search", "2026-10", "2000.00", "USD"],
        ["Meta", "Spring Sale", "2026-10", "3700.00", "USD"],
    ])
    check("campaign over budget fails", script, ["--spend", spend, "--invoices", inv, "--budget", tight], 1,
          has=["over budget: Meta / Spring Sale / 2026-10 spend 4000.00 (export) vs budget 3700.00: 300.00 over (8.11%)"])
    check("--over-pct margin accepts it", script,
          ["--spend", spend, "--invoices", inv, "--budget", tight, "--over-pct", "10"], 0, has=["RESULT pass"])

    nob = write_csv(work / "bud-missing.csv", BUD_HEAD, [["Google Ads", "Generic Search", "2026-10", "2000.00", "USD"]])
    check("spend with no budget line is not verified", script,
          ["--spend", spend, "--invoices", inv, "--budget", nob], 2,
          has=["no budget line: Meta / Spring Sale / 2026-10", "RESULT not verified"])
    check("no --budget is not verified", script, ["--spend", spend, "--invoices", inv], 2,
          has=["no --budget given"])
    check("no --invoices is not verified", script, ["--spend", spend, "--budget", bud], 2,
          has=["no --invoices given"])
    check("budget only from invoiced amount when no export", script,
          ["--spend", spend, "--invoices", extra, "--budget", bud], 1, has=["no budget line: Google Ads / Brand Search / 2026-10 spend 640.00 (invoiced)"])

    eur = write_csv(work / "inv-eur.csv", INV_HEAD, [
        ["INV-1", "Google Ads", "Generic Search", "2026-10", "1650.00", "EUR"],
        ["INV-2", "Meta", "Spring Sale", "2026-10", "4000.00", "USD"],
    ])
    check("two currencies on one key is not verified", script,
          ["--spend", spend, "--invoices", eur, "--budget", bud], 2, has=["EUR and USD; no conversion"])

    bad_amt = write_csv(work / "spend-bad-amount.csv", SPEND_HEAD, [
        ["Google Ads", "Generic Search", "2026-10-07", "nine hundred", "USD"],
        ["Google Ads", "Generic Search", "2026-10-21", "1800.00", "USD"],
        ["Meta", "Spring Sale", "2026-10-05", "4000.00", "USD"],
    ])
    check("unreadable amount is not verified", script, ["--spend", bad_amt, "--invoices", inv, "--budget", bud], 2,
          has=["unreadable amount 'nine hundred'"])
    bad_month = write_csv(work / "inv-bad-month.csv", INV_HEAD, [
        ["INV-1", "Google Ads", "Generic Search", "2026-10", "1800.00", "USD"],
        ["INV-2", "Meta", "Spring Sale", "Oct 2026", "4000.00", "USD"],
    ])
    check("unreadable month fails as not billed and lists the row", script,
          ["--spend", spend, "--invoices", bad_month, "--budget", bud], 1,
          has=["unreadable month or date 'Oct 2026'", "not billed: Meta / Spring Sale"])

    alias = write_csv(work / "inv-alias.csv", INV_HEAD, [
        ["INV-1", "google", "generic  search", "2026-10", "$1,800.00", "USD"],
        ["INV-2", "facebook", "Spring Sale", "2026-10", "4000.00", "USD"],
    ])
    check("platform aliases and campaign case match with a warning", script,
          ["--spend", spend, "--invoices", alias, "--budget", bud], 0,
          has=["WARN platform spelled more than one way", "Google Ads / google", "WARN campaign spelled"])

    one = write_csv(work / "meta-only.csv", ["campaign", "date", "spend"], [["Spring Sale", "2026-10-05", "4000.00"]])
    gads = write_csv(work / "gads-only.csv", ["campaign", "date", "cost"], [["Generic Search", "2026-10-07", "1800.00"]])
    check("PLATFORM=file sets the platform", script,
          ["--spend", f"Meta={one}", "--spend", f"Google Ads={gads}", "--invoices", inv, "--budget", bud], 0,
          has=["RESULT pass"])
    check("no platform column is blocked", script, ["--spend", one, "--invoices", inv], 2,
          has=["blocked: no platform column", "PLATFORM="])

    acct = write_csv(work / "inv-account.csv", INV_HEAD, [
        ["INV-1", "Google Ads", "Generic Search", "2026-10", "1800.00", "USD"],
        ["INV-9", "Meta", "", "2026-10", "4000.00", "USD"],
    ])
    check("account-level invoice line reconciles the platform-month", script,
          ["--spend", spend, "--invoices", acct, "--budget", bud], 0, has=["reconciled as a whole"])

    two = write_csv(work / "spend-two-months.csv", SPEND_HEAD, [
        ["Google Ads", "Generic Search", "2026-10-07", "1800.00", "USD"],
        ["Meta", "Spring Sale", "2026-10-05", "4000.00", "USD"],
        ["Meta", "Spring Sale", "2026-11-05", "999.00", "USD"],
    ])
    check("months outside --from/--to are left out", script,
          ["--spend", two, "--invoices", inv, "--budget", bud, "--from", "2026-10", "--to", "2026-10"], 0)
    check("without the range the unbilled month fails", script,
          ["--spend", two, "--invoices", inv, "--budget", bud], 1, has=["not billed: Meta / Spring Sale / 2026-11"])

    meta = write_csv(work / "spend-meta.csv", ["Platform", "Campaign", "Day", "Amount spent (USD)", "Budget"], [
        ["Google Ads", "Generic Search", "2026-10-07", "1800.00", "2000.00"],
        ["Meta", "Spring Sale", "2026-10-05", "4000.00", "9000.00"]])
    check("spend export's Budget column is not read as spend", script,
          ["--spend", meta, "--invoices", inv, "--budget", bud], 0, has=["matching: 2"], lacks=["FAIL"])

    odd = write_csv(work / "spend-odd.csv", ["Network", "Campaign", "Day", "Charged (USD)"], [
        ["Google Ads", "Generic Search", "2026-10-07", "1800.00"], ["Meta", "Spring Sale", "2026-10-05", "4000.00"]])
    check("unknown amount header is blocked", script, ["--spend", odd, "--invoices", inv], 2,
          has=["columns seen in spend-odd.csv", "--map"])
    check("--map names the column", script, ["--spend", odd, "--invoices", inv, "--budget", bud,
                                              "--map", "amount=Charged (USD)"], 0)
    check("bad --map is blocked", script, ["--spend", odd, "--invoices", inv, "--map", "cost=Charged (USD)"], 2,
          has=["not a canonical name"])

    out = work / "recon.csv"
    check("--out writes a new table", script, full + ["--out", out], 0, has=[f"wrote {out}"])
    record("--out file has one row per key", [] if out.exists() and len(out.read_text().splitlines()) == 3
           else ["recon.csv missing or wrong size"])
    stamp = digest(out)
    check("--out refuses to overwrite", script, full + ["--out", out], 2, has=["exists"])
    record("--out file kept as it was", [] if digest(out) == stamp else ["recon.csv was changed"])

    check("missing file is blocked", script, ["--spend", work / "nope.csv", "--invoices", inv], 2,
          has=["does not exist"])
    check("no --spend is blocked", script, ["--invoices", inv], 2, has=["blocked: no --spend"])
    check("nothing to reconcile against is blocked", script, ["--spend", spend], 2, has=["blocked: give --invoices"])
    check("bad --from is blocked", script, full + ["--from", "Oct"], 2, has=["not YYYY-MM"])
    empty = write_csv(work / "empty.csv", SPEND_HEAD, [])
    check("empty export is blocked", script, ["--spend", empty, "--invoices", inv], 2, has=["no rows"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
