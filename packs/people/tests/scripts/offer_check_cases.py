#!/usr/bin/env python3
"""Run offer-check's script on small made-up offer letters and compare each exit code with the expected one.

  offer_check_cases.py <path to packs/people> <parent folder>

A NEW folder <parent>/people-offer-check/ is made (the run refuses if it exists) and filled with Markdown and JSON
offers and a bands file built here. Each case prints one line: ok or BAD, the label, the exit code. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The script exits 1 when any case is wrong. All names, places and amounts are made up. No network.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
ASOF = ["--as-of", "2026-12-10"]

BANDS = {
    "version": "test-1",
    "bands": [
        {"level": "L2", "location": "Example City A", "value": {"currency": "USD", "min": "90000", "max": "125000"},
         "source": "test", "checked": "2026-12-10", "verified": False},
        {"level": "L3", "location": "Example City A", "value": {"currency": "USD", "min": "110000", "max": "130000"},
         "source": "test", "checked": "2026-12-10", "verified": False},
        {"level": "L4", "location": "*", "value": {"currency": "USD", "min": "130000", "max": "165000"},
         "source": "test", "checked": "2026-12-10", "verified": False},
        {"level": "L5", "location": "Example Town C", "value": {"currency": "INR", "min": "3000000",
                                                                 "max": "4500000"},
         "source": "test", "checked": "2026-12-10", "verified": False},
    ],
    "equity": [
        {"level": "L2", "value": {"unit": "options", "min": "0", "max": "2000"}, "source": "test",
         "checked": "2026-12-10", "verified": False},
        {"level": "L3", "value": {"unit": "options", "min": "0", "max": "4000"}, "source": "test",
         "checked": "2026-12-10", "verified": False},
    ],
}


def md(name="Jordan Sample", level="L3", location="Example City A", salary="USD 120,000 (one hundred twenty "
       "thousand US dollars)", equity="3,000 stock options", start="2027-03-01", sign="2027-02-01",
       title="Backend Engineer", extra=""):
    rows = [("Candidate", name), ("Title", title), ("Level", level), ("Location", location),
            ("Base salary", salary), ("Equity", equity), ("Start date", start), ("Signing date", sign)]
    body = "\n".join(f"- **{k}:** {v}" for k, v in rows if v is not None)
    return f"# Offer letter\n\nDear {name},\n\n{body}\n\n{extra}\nQuestions: people@example.com\n"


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
    script = (args.pack / "skills" / "offer-check" / "scripts" / "offer_check.py").resolve()
    work = args.parent / "people-offer-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    bands = work / "bands.json"
    bands.write_text(json.dumps(BANDS))
    B = ["--bands", bands]

    def write(name, text):
        p = work / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text if isinstance(text, str) else json.dumps(text))
        return p

    case("help", script, ["--help"], 0, has=["Exit codes", "Not legal"])

    f = write("good.md", md())
    case("clean offer passes", script, [f] + B + ASOF, 0,
         has=["RESULT pass", "inside 110,000-130,000", "120,000 matches its words", "version test-1"],
         lacks=["FAIL"])
    before = f.read_bytes()
    case("input is not changed", script, [f] + B + ASOF, 0)
    if f.read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    f = write("over.md", md(salary="USD 142,000 (one hundred forty-two thousand US dollars)"))
    case("salary above band fails", script, [f] + B + ASOF, 1, has=["above the band max 130,000"])
    f = write("under.md", md(salary="USD 100,000 (one hundred thousand US dollars)"))
    case("salary below band fails", script, [f] + B + ASOF, 1, has=["below the band min 110,000"])
    f = write("ccy.md", md(salary="EUR 120,000"))
    case("wrong currency fails", script, [f] + B + ASOF, 1, has=["does not match the band currency USD"])
    f = write("fallback.md", md(level="L4", location="Example Port Z", salary="USD 150,000", equity=None))
    case("* band covers any location", script, [f] + B + ASOF, 0, has=["L4 / *"])
    f = write("noband.md", md(level="L2", location="Example Port Z", salary="USD 100,000", equity=None))
    case("no band for level and place is not verified", script, [f] + B + ASOF, 2,
         has=["no band for level L2 in Example Port Z"])
    case("no bands file is not verified", script, [write("good2.md", md())] + ASOF, 2,
         has=["no --bands file given"])

    f = write("equity.md", md(equity="5,000 stock options"))
    case("equity over guideline fails", script, [f] + B + ASOF, 1, has=["equity 5,000 options is above the guideline"])
    f = write("eqpct.md", md(equity="0.5% of shares"))
    case("percent equity vs options guideline not verified", script, [f] + B + ASOF, 2, has=["is a percent"])

    f = write("order.md", md(start="2027-02-01", sign="2027-02-15"))
    case("start before signing fails", script, [f] + B + ASOF, 1, has=["is not after the signing date 2027-02-15"])
    f = write("past.md", md(start="2026-11-02", sign="2026-10-20"))
    case("start in the past fails", script, [f] + B + ASOF, 1, has=["is not in the future on 2026-12-10"])
    f = write("longdate.md", md(start="March 1, 2027", sign="1 February 2027"))
    case("written-out dates are read", script, [f] + B + ASOF, 0)
    f = write("baddate.md", md(start="early spring"))
    case("unreadable date is not verified", script, [f] + B + ASOF, 2, has=["unreadable start date"])

    f = write("missing.md", md(title=None))
    case("missing title fails", script, [f] + B + ASOF, 1, has=["missing title"])
    req = write("req.json", {"fields": {"value": ["candidate", "level"], "source": "test", "checked": "2026-12-10",
                                        "verified": False}})
    case("--required narrows the list", script, [f, "--required", req] + B + ASOF, 0, lacks=["missing title"])
    badreq = write("badreq.json", {"fields": ["candidate", "shoe_size"]})
    case("unknown required field is blocked", script, [f, "--required", badreq] + B + ASOF, 2,
         has=["blocked:", "shoe_size"])

    f = write("words.md", md(salary="USD 121,000 (one hundred twelve thousand US dollars)"))
    case("words and figure disagree fails", script, [f] + B + ASOF, 1, has=["the words say 112,000"])
    f = write("wordsfirst.md", md(equity="Three thousand (3,000) stock options"))
    case("words before figure checked", script, [f] + B + ASOF, 0, has=["3,000 matches its words"])
    f = write("wordsbad.md", md(equity="Two thousand (3,000) stock options"))
    case("words before figure disagree fails", script, [f] + B + ASOF, 1, has=["the words say 2,000"])
    f = write("lakh.md", md(level="L5", location="Example Town C", salary="INR 40,00,000 (forty lakh rupees)",
                            equity=None))
    case("lakh words read", script, [f] + B + ASOF, 0, has=["matches its words"])

    js = {"candidate": "Alex Test", "title": "Staff Engineer", "level": "L4", "location": "Example Town B",
          "currency": "USD", "base_salary": "150000", "base_salary_words": "one hundred fifty thousand",
          "start_date": "2027-04-05", "signing_date": "2027-03-01"}
    case("json offer passes", script, [write("j/ok.json", js)] + B + ASOF, 0)
    case("json _words mismatch fails", script,
         [write("j2/bad.json", dict(js, base_salary_words="one hundred five thousand"))] + B + ASOF, 1,
         has=["the words say 105,000"])

    folder = work / "mixed"
    write("mixed/a.md", md())
    write("mixed/b.md", md(name="Sam Placeholder", salary="USD 142,000"))
    write("mixed/c.json", [js, dict(js, candidate="Casey Demo", equity="9000 options")])
    case("folder with list json counts each offer", script, [folder] + B + ASOF, 1,
         has=["4 offers checked", "2 of 4 pass", "no equity guideline for level L4"])

    write("broken/x.json", "{not json")
    case("unreadable json only is blocked", script, [work / "broken"] + B + ASOF, 2, has=["blocked: no offers"])
    (work / "empty").mkdir()
    case("empty folder is blocked", script, [work / "empty"] + B + ASOF, 2, has=["blocked: no offers"])
    case("missing path is blocked", script, [work / "nope.md"] + B + ASOF, 2, has=["does not exist"])
    case("unreadable bands file is blocked", script, [write("good3.md", md()), "--bands", write("bad.json", "[]")]
         + ASOF, 2, has=["blocked: give a readable bands file"])
    nomax = {"bands": [{"level": "L3", "location": "Example City A", "value": {"currency": "USD", "min": "1"}}]}
    case("band with no max is blocked, not a crash", script, [work / "good.md", "--bands", write("nomax.json", nomax)]
         + ASOF, 2, has=["max None is not a number", "blocked: give a readable bands file"], lacks=["Traceback"])
    case("equity not a list is blocked", script,
         [work / "good.md", "--bands", write("eqstr.json", dict(BANDS, equity="x"))] + ASOF, 2,
         has=["must be a list"], lacks=["Traceback"])
    case("bad --as-of is blocked", script, [work / "good.md"] + B + ["--as-of", "soon"], 2, has=["blocked:"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
