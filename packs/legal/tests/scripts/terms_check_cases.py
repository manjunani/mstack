#!/usr/bin/env python3
"""Run terms-check's script on small made-up terms and pricing files and compare each exit code with the expected one.

  terms_check_cases.py <path to packs/legal> <parent folder>

A NEW folder <parent>/legal-terms-check/ is made (the run refuses if it exists) and filled with terms (.md, .txt,
.html) and pricing JSON built here. Each case prints one line: ok or BAD, the label, the exit code and the expected
one. A case can also require text in the output, or forbid it, and the last line must be a RESULT or blocked line
that fits the exit code. The script exits 1 when any case is wrong. All names and amounts are made up. No network.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

SECTIONS = {
    "acceptance": ("Acceptance of these terms", "By using Example App you agree to these terms."),
    "account": ("Your account", "You are responsible for activity in your account."),
    "payment": ("Fees and billing", "{prices}"),
    "refunds": ("Refunds", "{refund}"),
    "cancellation": ("Cancellation", "{cancel}"),
    "acceptable_use": ("Acceptable use", "Do not send spam or break the law with the service."),
    "liability": ("Limitation of liability", "Our liability is limited to the greater of $100 or the fees paid."),
    "changes": ("Changes to these terms", "We give notice before a change takes effect."),
    "governing_law": ("Governing law", "These terms are governed by the laws of the seller's home country."),
    "contact": ("Contact", "Email legal@example.com."),
}
PRICES = "The Basic plan costs $9 per month. The Plus plan costs $90 per year. Every account starts with a 7-day free trial."
REFUND = "You can ask for a refund within 14 days of purchase."
CANCEL = "You can cancel at any time. Your plan stays active until the end of the current billing period."
PRICING = {"currency": "USD", "refund_window_days": 14, "trial_days": 7, "cancellation": "end_of_period",
           "plans": [{"name": "Basic", "price": "9.00", "interval": "month"},
                     {"name": "Plus", "price": "90.00", "interval": "year"}]}


def terms(drop=(), prices=PRICES, refund=REFUND, cancel=CANCEL, heading="## ", extra=""):
    out = ["# Terms of Service", ""]
    for key, (head, body) in SECTIONS.items():
        if key in drop:
            continue
        out += [f"{heading}{head}", "", body.format(prices=prices, refund=refund, cancel=cancel), ""]
    return "\n".join(out) + extra


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def pricing(path, **over):
    data = json.loads(json.dumps(PRICING))
    for k, v in over.items():
        if v is None:
            data.pop(k, None)
        else:
            data[k] = v
    return write(path, json.dumps(data))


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
    script = (args.pack / "skills" / "terms-check" / "scripts" / "terms_check.py").resolve()
    work = args.parent / "legal-terms-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    w = work
    good = write(w / "good.md", terms())
    price = pricing(w / "pricing.json")

    case("help", script, ["--help"], 0, has=["Exit codes"])
    case("matching terms pass", script, [good, "--pricing", price], 0,
         has=["RESULT pass", "refund window: 14 days", "trial: 7 days", "matches plan Basic", "matches plan Plus",
              "end of period in terms"], lacks=["FAIL"])
    case("liability amount skipped", script, [good, "--pricing", price], 0, has=["penalty sentences skipped"])
    case("no pricing file is not verified", script, [good], 2, has=["no --pricing file"])
    case("sections only passes", script, [good, "--sections-only"], 0, has=["--sections-only"])

    f = write(w / "no-liability.md", terms(drop=("liability", "governing_law")))
    case("missing sections fail", script, [f, "--pricing", price], 1,
         has=["Limitation of liability (liability): not found", "Governing law (governing_law): not found"])

    f = write(w / "body-only.md", terms(drop=("contact",), extra="\nQuestions? Contact us at legal@example.com.\n"))
    case("section only in body warns", script, [f, "--pricing", price], 0, has=["WARN section Contact"])

    f = write(w / "refund30.md", terms(refund="Ask for a refund within 30 days of purchase."))
    case("refund window differs", script, [f, "--pricing", price], 1, has=["terms say 30 days, pricing says 14"])
    f = write(w / "refund-words.md", terms(refund="We offer a thirty (30) day money-back guarantee."))
    case("refund window in words differs", script, [f, "--pricing", price], 1, has=["terms say 30 days"])
    f = write(w / "norefund.md", terms(refund="All payments are non-refundable."))
    case("no refunds against a 14 day window", script, [f, "--pricing", price], 1, has=["terms say no refunds"])
    f = write(w / "refund-silent.md", terms(refund="Refunds are processed within 5 business days."))
    case("no refund window stated fails", script, [f, "--pricing", price], 1, has=["state no refund window"],
         lacks=["terms say 5 days"])
    p0 = pricing(w / "pricing-norefund.json", refund_window_days=0)
    case("refund promised when pricing has none", script, [good, "--pricing", p0], 1, has=["pricing says no refunds"])
    case("no refunds both sides passes", script,
         [write(w / "norefund2.md", terms(refund="All payments are non-refundable.")), "--pricing", p0], 0)

    f = write(w / "trial14.md", terms(prices=PRICES.replace("7-day", "14-day")))
    case("trial length differs", script, [f, "--pricing", price], 1, has=["trial: terms say 14 days, pricing says 7"])
    f = write(w / "trial-none.md", terms(prices="The Basic plan costs $9 per month. The Plus plan costs $90 per year."))
    case("trial missing from terms fails", script, [f, "--pricing", price], 1, has=["state no trial length"])
    pt = pricing(w / "pricing-notrial.json", trial_days=0)
    case("trial offered when pricing has none", script, [good, "--pricing", pt], 1, has=["pricing has no trial"])
    pn = pricing(w / "pricing-nokeys.json", trial_days=None, refund_window_days=None, cancellation=None)
    case("keys left out are not checked", script, [good, "--pricing", pn], 0,
         has=["trial: not in the pricing file", "refund window: not in the pricing file"])

    f = write(w / "cancel-now.md", terms(cancel="If you cancel, your plan ends immediately."))
    case("cancellation contradicts pricing", script, [f, "--pricing", price], 1, has=["terms say otherwise"])
    pi = pricing(w / "pricing-immediate.json", cancellation="immediate")
    case("immediate cancellation matches", script, [f, "--pricing", pi], 0, has=["immediate in terms and pricing"])
    f = write(w / "cancel-next-section.md", terms(cancel="You can cancel from the settings page.")
              .replace("Do not send spam or break the law with the service.",
                       "Accounts that send spam are suspended immediately."))
    case("cancel sentence not joined across headings", script, [f, "--pricing", price], 2,
         has=["NOT VERIFIED cancellation"], lacks=["terms say otherwise"])
    pf = pricing(w / "pricing-booltrial.json", trial_days=True)
    case("boolean trial days rejected", script, [good, "--pricing", pf], 1, has=["not a whole number of days"])
    f = write(w / "price-named-wrong.md", terms(prices=PRICES.replace("$9 per", "$12 per")))
    case("mispriced plan not also listed as unpriced", script, [f, "--pricing", price], 1,
         lacks=["plan Basic (9.00 USD) is not priced"])
    f = write(w / "cancel-vague.md", terms(cancel="You may cancel from the settings page."))
    case("cancellation wording not found", script, [f, "--pricing", price], 2, has=["NOT VERIFIED cancellation"])

    f = write(w / "price-wrong.md", terms(prices=PRICES.replace("$9 per", "$12 per")))
    case("plan price differs", script, [f, "--pricing", price], 1, has=["price 12 USD: not the pricing file's price"])
    f = write(w / "price-ccy.md", terms(prices=PRICES.replace("$9 per", "EUR 9 per")))
    case("currency differs", script, [f, "--pricing", price], 1, has=["terms state another currency"])
    f = write(w / "price-interval.md", terms(prices=PRICES.replace("$90 per year", "$90 per month")))
    case("billing interval differs", script, [f, "--pricing", price], 1, has=["billed per year in pricing"])
    f = write(w / "price-extra.md", terms(prices=PRICES + " Setup costs $49 once."))
    case("price not in pricing file", script, [f, "--pricing", price], 1, has=["not in the pricing file"])
    case("dollar read as AUD", script, [good, "--pricing", price, "--dollar", "AUD"], 1, has=["another currency"])
    pb = pricing(w / "pricing-badprice.json", plans=[{"name": "Basic", "price": "nine", "interval": "month"}])
    f = write(w / "no-prices.md", terms(prices="See our pricing page. Every account starts with a 7-day free trial."))
    case("unreadable plan price is not verified", script, [f, "--pricing", pb], 2, has=["unreadable price"])

    f = write(w / "terms.txt", terms(heading="1. "))
    case("numbered text headings pass", script, [f, "--pricing", price], 0)
    page = "<html><body>" + "".join(f"<h2>{h}</h2><p>{b.format(prices=PRICES, refund=REFUND, cancel=CANCEL)}</p>"
                                    for h, b in SECTIONS.values()) + "<script>var x='$5 per month';</script></body></html>"
    f = write(w / "terms.html", page)
    case("html terms pass and skip scripts", script, [f, "--pricing", price], 0, lacks=["5 USD"])

    custom = write(w / "checklist.json", json.dumps([{"id": "privacy", "label": "Privacy", "match": ["privacy"]}]))
    case("custom checklist used", script, [good, "--pricing", price, "--checklist", custom], 1,
         has=["section Privacy (privacy): not found"])
    badck = write(w / "bad-checklist.json", json.dumps([{"id": "x", "match": ["("]}]))
    case("bad checklist pattern is blocked", script, [good, "--checklist", badck], 2, has=["blocked:", "bad pattern"])

    case("missing terms file is blocked", script, [w / "nope.md", "--pricing", price], 2, has=["does not exist"])
    case("empty terms is blocked", script, [write(w / "empty.md", "  \n"), "--pricing", price], 2, has=["is empty"])
    case("pdf is blocked", script, [write(w / "terms.pdf", "x"), "--pricing", price], 2, has=["export it"])
    case("bad pricing json is blocked", script, [good, "--pricing", write(w / "bad.json", "{oops")], 2,
         has=["not readable JSON"])

    rep = w / "out" / "report.json"
    case("report written to a new file", script, [good, "--pricing", price, "--report", rep], 0, has=["report written"])
    case("report refuses to overwrite", script, [good, "--pricing", price, "--report", rep], 2,
         has=["already exists"])
    before = good.read_text()
    subprocess.run([sys.executable, str(script), str(good), "--pricing", str(price)], capture_output=True)
    RESULTS["run"] += 1
    if good.read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD terms file changed by the script")
    else:
        print("ok  terms file left unchanged")

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
