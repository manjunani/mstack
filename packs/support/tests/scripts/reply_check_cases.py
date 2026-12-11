#!/usr/bin/env python3
"""Run reply-check's script on small made-up saved replies and compare each exit code with the expected one.

  reply_check_cases.py <path to packs/support> <parent folder>

A NEW folder <parent>/support-reply-check/ is made (the run refuses if it exists) and filled with reply files,
CSV and JSON exports and policy files built here. Each case prints one line: ok or BAD, the label and the exit
code. A case can also require text in the output, or forbid it, and the last line must be a RESULT or blocked
line that fits the exit code. The script exits 1 when any case is wrong. All text is made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
POLICY = {"refund_days_max": 30, "delivery_days_min": 3, "discount_percent_max": 15, "compensation_max": "25.00",
          "compensation_currency": "USD", "banned_phrases": ["guarantee", "never happen again"],
          "allowed_fields": ["ticket.requester.first_name"]}
HI = "Hi {{ticket.requester.first_name}},\n\n"
BYE = "\n\nBest,\nThe Support Team\n"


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


def reply(folder, name, middle):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_text(HI + middle + BYE, encoding="utf-8")
    return path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "reply-check" / "scripts" / "reply_check.py").resolve()
    work = args.parent / "support-reply-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    pol = work / "policy.json"
    pol.write_text(json.dumps(POLICY))
    P = ["--policy", pol]

    case("help", script, ["--help"], 0, has=["Exit codes"])

    clean = work / "clean"
    reply(clean, "a.txt", "You can return any item for a refund within 30 days of delivery.")
    reply(clean, "b.md", "Orders ship and arrive within 3 to 5 business days.")
    reply(clean, "c.txt", "Here is a code for 15% off your next order.")
    reply(clean, "d.txt", "We have added a store credit of $25.00 to your account.")
    case("clean replies pass", script, [clean] + P, 0, has=["4 of 4 replies clean", "RESULT pass"])

    f = reply(work / "ph1", "r.txt", "Dear [CUSTOMER NAME], your order is on its way.")
    case("bracket placeholder fails", script, [f] + P, 1, has=["[CUSTOMER NAME]"])
    f = reply(work / "ph2", "r.txt", "Your order {{order_id}} is packed.")
    case("unknown double-brace field fails", script, [f] + P, 1, has=["{{order_id}}"],
         lacks=["{{ticket.requester.first_name}}"])
    f = reply(work / "ph3", "r.txt", "Your order {order_id} is packed.")
    case("single-brace field fails", script, [f] + P, 1, has=["{order_id}"])
    f = reply(work / "ph4", "r.txt", "Your refund of XXX is approved.")
    case("XXX marker fails", script, [f] + P, 1, has=["XXX"])
    f = reply(work / "ph5", "r.txt", "Hello %FIRST_NAME%, thanks for writing.")
    case("percent field fails", script, [f] + P, 1, has=["%FIRST_NAME%"])
    f = reply(work / "ph6", "r.txt", "Please click <insert link here> to continue.")
    case("angle fill-in fails", script, [f] + P, 1, has=["<insert link here>"])
    f = reply(work / "ok-link", "r.txt", "See [our help page](https://help.example.com/returns) for details.")
    case("markdown link is not a placeholder", script, [f] + P, 0)
    f = reply(work / "allow", "r.txt", "Your order {{order_id}} is packed.")
    case("--allow accepts a merge field", script, [f] + P + ["--allow", "order_id"], 0)

    f = reply(work / "refund", "r.txt", "You can get a full refund within 60 days of purchase.")
    case("refund window over policy fails", script, [f] + P, 1, has=["refund: 60 days", "at most 30"])
    f = reply(work / "refund-weeks", "r.txt", "Returns are accepted for 6 weeks after delivery.")
    case("refund window in weeks converts", script, [f] + P, 1, has=["refund: 42 days"])
    f = reply(work / "deliv", "r.txt", "Your parcel will be delivered tomorrow.")
    case("delivery tomorrow under minimum fails", script, [f] + P, 1, has=["delivery: promises 1 days"])
    f = reply(work / "deliv2", "r.txt", "It ships today and arrives within 24 hours.")
    case("delivery in hours fails", script, [f] + P, 1, has=["delivery: promises 1 days"])
    f = reply(work / "deliv3", "r.txt", "You can collect it with same-day delivery.")
    case("same-day delivery fails", script, [f] + P, 1, has=["delivery: promises 0 days"])
    f = reply(work / "deliv4", "r.txt", "We dispatched your order today and it arrives in 3 to 5 business days.")
    case("dispatched today with a 3-5 day span passes", script, [f] + P, 0)
    f = reply(work / "disc", "r.txt", "As a thank you, take 25% off your next order.")
    case("discount over policy fails", script, [f] + P, 1, has=["discount: 25%"])
    f = reply(work / "comp", "r.txt", "We have added a goodwill credit of $50.00 to your account.")
    case("compensation over limit fails", script, [f] + P, 1, has=["compensation: $50.00"])
    f = reply(work / "comp-code", "r.txt", "Please accept a voucher worth 30.00 USD.")
    case("compensation with currency code fails", script, [f] + P, 1, has=["30.00 USD"])
    f = reply(work / "comp-eur", "r.txt", "We have sent you a gift card of €20.00.")
    case("compensation in another currency is not verified", script, [f] + P, 2,
         has=["is in EUR", "RESULT not verified"])
    f = reply(work / "ban", "r.txt", "This will never happen again, we promise.")
    case("banned phrase fails", script, [f] + P, 1, has=["banned phrase", "never happen again"])
    f = reply(work / "ban-case", "r.txt", "We GUARANTEE a reply within one business day.")
    case("banned phrase any case", script, [f] + P, 1, has=["GUARANTEE"])

    f = reply(work / "nopol", "r.txt", "You can get a full refund within 60 days of purchase.")
    case("promise with no policy is not verified", script, [f] + ["--allow", "ticket.requester.first_name"], 2, has=["No --policy given", "refund days with no"])
    f = reply(work / "nopol-ph", "r.txt", "Hello [NAME], thanks.")
    case("placeholder fails even with no policy", script, [f], 1, has=["[NAME]"])
    f = reply(work / "nopol-plain", "r.txt", "Thanks for writing in, we will reply soon.")
    case("no policy and no promise passes", script, [f] + ["--allow", "ticket.requester.first_name"], 0)
    case("help-desk field fails when not allowed", script, [f], 1, has=["{{ticket.requester.first_name}}"])
    part = work / "partial.json"
    part.write_text(json.dumps({"refund_days_max": {"value": 30}}))
    f = reply(work / "partial", "r.txt", "Take 20% off your next order.")
    case("rule missing from policy is not verified", script, [f, "--policy", part] + ["--allow", "ticket.requester.first_name"], 2,
         has=["not in the policy", "discount with no discount_percent_max"])

    mixed = work / "mixed"
    reply(mixed, "a.txt", "Thanks for writing in, we will reply soon.")
    (mixed / "policy.json").write_text(json.dumps(POLICY))
    case("policy file inside the replies folder is not read as a reply", script,
         [mixed, "--policy", mixed / "policy.json"], 0, has=["Checked 1 replies"])

    csvf = work / "macros.csv"
    with open(csvf, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["Title", "Body"])
        w.writerow(["Welcome", HI + "Welcome aboard." + BYE])
        w.writerow(["Refund", HI + "Refunds are accepted within 90 days." + BYE])
    case("CSV export with a failing row", script, [csvf] + P, 1, has=["FAIL Refund:", "1 of 2 replies clean"])
    jf = work / "macros.json"
    jf.write_text(json.dumps([{"name": "Ship", "body": "Orders arrive within 2 days."},
                              {"name": "Hello", "body": "Thanks for writing in."}]))
    case("JSON list export", script, [jf] + P, 1, has=["FAIL Ship:"])
    hf = reply(work / "html", "r.html", "<p>Hi <b>there</b>, your order <br>ships in 5 days.</p>")
    case("HTML tags are not placeholders", script, [hf] + P, 0)

    badcsv = work / "nobody.csv"
    badcsv.write_text("id,owner\n1,team\n")
    case("CSV with no text column is blocked", script, [badcsv] + P, 2, has=["columns seen: id, owner"])
    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty] + P, 2, has=["blocked: no replies"])
    case("missing path is blocked", script, [work / "nope"] + P, 2, has=["does not exist"])
    badpol = work / "badpol.json"
    badpol.write_text("{not json")
    case("unreadable policy is blocked", script, [clean, "--policy", badpol], 2, has=["could not be read"])
    numpol = work / "numpol.json"
    numpol.write_text(json.dumps({"refund_days_max": "thirty"}))
    case("non-number policy value is blocked", script, [clean, "--policy", numpol], 2, has=["not a number"])

    out = work / "report.json"
    case("report written to a new file", script, [clean] + P + ["--out", out], 0, has=["Report written"])
    before = out.read_text()
    case("existing report is not overwritten", script, [clean] + P + ["--out", out], 2, has=["never overwrites"])
    if out.read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD report file changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
