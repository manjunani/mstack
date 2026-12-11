#!/usr/bin/env python3
"""Run utm-check's script on small made-up link files and compare each exit code with the expected one.

  python3 packs/adtech/tests/scripts/utm_check_cases.py packs/adtech <parent folder>

A NEW folder <parent>/adtech-utm-check/ is made (the run refuses if it exists) and filled with CSV, Markdown,
HTML and rules files built here. Each case prints one line: ok or BAD, the label, the exit code and the
expected one. A case can also require text in the output, or forbid it, and the last line must be a RESULT or
blocked line that fits the exit code. The script exits 1 when any case is wrong. All hosts are example.com or
example.org; no network.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
BASE = "https://shop.example.com/sale"


def tag(source="google", medium="cpc", campaign="spring_sale", extra=""):
    parts = []
    if source is not None:
        parts.append(f"utm_source={source}")
    if medium is not None:
        parts.append(f"utm_medium={medium}")
    if campaign is not None:
        parts.append(f"utm_campaign={campaign}")
    q = "&".join(parts) + extra
    return f"{BASE}?{q}" if q else BASE


def write_csv(path, urls, head="name,url"):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [head] + [f"link {i},{u}" for i, u in enumerate(urls, start=1)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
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
    script = (args.pack / "skills" / "utm-check" / "scripts" / "utm_check.py").resolve()
    work = args.parent / "adtech-utm-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    rules = work / "rules.json"
    rules.write_text(json.dumps({"utm_source": ["google", "bing", "newsletter"],
                                 "utm_medium": ["cpc", "email", "display"]}))
    R = ["--rules", rules]

    case("help", script, ["--help"], 0, has=["Exit codes"])

    good = [tag(), tag("bing"), tag("newsletter", "email")]
    f = write_csv(work / "clean.csv", good)
    case("clean CSV with rules passes", script, [f] + R, 0, has=["RESULT pass", "3 of 3"])
    case("clean CSV without rules is not verified", script, [f], 2,
         has=["RESULT not verified", "no --rules file"])
    case("--skip-allowed passes and says so", script, [f, "--skip-allowed"], 0,
         has=["--skip-allowed was given"])
    original = f.read_bytes()

    f = write_csv(work / "missing.csv", [tag(), tag(medium=None)])
    case("missing utm_medium fails", script, [f] + R, 1, has=["line 3: missing utm_medium"], lacks=["line 2:"])
    f = write_csv(work / "empty.csv", [tag(campaign="")])
    case("empty utm_campaign fails", script, [f] + R, 1, has=["utm_campaign is empty"])
    f = write_csv(work / "untagged.csv", [tag(), BASE])
    case("untagged link in a CSV fails", script, [f] + R, 1, has=["no UTM parameters at all"])

    f = write_csv(work / "dup.csv", [tag(extra="&utm_source=bing")])
    case("duplicate utm_source fails", script, [f] + R, 1, has=["utm_source given 2 times"])
    f = write_csv(work / "dup-other.csv", [tag(extra="&color=red&color=blue")])
    case("repeated non-utm parameter warns only", script, [f] + R, 0, has=["WARN", "color appears 2 times"])

    f = write_csv(work / "case.csv", [tag(medium="CPC")])
    case("upper-case medium fails lower casing", script, [f] + R, 1, has=["'CPC' is not lower case"],
         lacks=["not in the allowed list"])
    case("--casing any accepts it", script, [f, "--casing", "any"] + R, 0)
    f = write_csv(work / "upper.csv", [tag("GOOGLE", "CPC", "SPRING_SALE")])
    case("--casing upper passes upper-case values", script, [f, "--casing", "upper"] + R, 0)

    f = write_csv(work / "allowed.csv", [tag(source="fb")])
    case("source not in allowed list fails", script, [f] + R, 1, has=["utm_source 'fb' is not in the allowed list"])
    nested = work / "rules-nested.json"
    nested.write_text(json.dumps({"allowed": {"utm_source": {"value": ["fb"]}, "utm_medium": {"value": ["cpc"]}},
                                  "casing": {"value": "lower"}}))
    case("nested rules format is read", script, [f, "--rules", nested], 0)
    camp = work / "rules-campaign.json"
    camp.write_text(json.dumps({"utm_source": ["google"], "utm_medium": ["cpc"], "utm_campaign": ["winter_sale"]}))
    f2 = write_csv(work / "campaign-list.csv", [tag()])
    case("campaign list in rules is checked", script, [f2, "--rules", camp], 1,
         has=["utm_campaign 'spring_sale' is not in the allowed list"])

    f = write_csv(work / "spelling.csv", [tag(campaign="spring_sale"), tag(campaign="spring-sale"),
                                         tag(campaign="spring%20sale")])
    case("campaign spelled three ways fails", script, [f] + R, 1, has=["utm_campaign spelled 3 ways"])
    case("spelling still fails with --casing any", script, [f, "--casing", "any"] + R, 1, has=["spelled 3 ways"])
    f = write_csv(work / "source-variants.csv", [tag("Google"), tag("google")])
    case("source spelled two ways fails", script, [f, "--casing", "any"] + R, 1, has=["utm_source spelled 2 ways"])

    f = write_csv(work / "frag.csv", [f"{BASE}#offer?utm_source=google&utm_medium=cpc&utm_campaign=spring_sale"])
    case("utm after # warns", script, [f] + R, 0, has=["after the #"])

    f = write_csv(work / "notlink.csv", [tag(), "shop.example.com/sale?utm_source=google"])
    case("cell that is not a link is not verified", script, [f] + R, 2, has=["is not an http(s) link"])

    f = write_csv(work / "odd.csv", [tag()], head="name,Final Destination")
    case("link column found by its values", script, [f] + R, 0)
    nolinks = work / "nolinks.csv"
    nolinks.write_text("name,notes\nhero,spring banner\n", encoding="utf-8")
    case("no link column is blocked", script, [nolinks] + R, 2, has=["columns seen: name, notes", "blocked:"])
    case("--column with an unknown name is blocked", script, [f, "--column", "Landing"] + R, 2,
         has=["no column named 'Landing'"])
    case("--column names the column", script, [f, "--column", "Final Destination"] + R, 0)

    doc = work / "docs" / "newsletter.md"
    doc.parent.mkdir()
    doc.write_text("# News\n\nRead [this](" + tag("newsletter", "email") + ").\n\n"
                   "Our [privacy page](https://www.example.org/privacy).\n", encoding="utf-8")
    case("document: untagged link is info only", script, [doc] + R, 0, has=["untagged link, not checked"])
    case("document with --all-links fails the untagged link", script, [doc, "--all-links"] + R, 1,
         has=["no UTM parameters at all"])
    page = work / "docs" / "landing.html"
    page.write_text('<a href="' + tag("newsletter", "Email").replace("&", "&amp;") + '">go</a>\n', encoding="utf-8")
    case("folder of docs, HTML &amp; decoded, casing fails", script, [doc.parent] + R, 1,
         has=["'Email' is not lower case", "2 file(s)"], lacks=["amp;utm"])

    plain = work / "plain"
    plain.mkdir()
    (plain / "about.md").write_text("See https://www.example.org/about for more.\n", encoding="utf-8")
    case("no tagged links at all is a pass with reason", script, [plain], 0, has=["nothing to check"])
    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty] + R, 2, has=["blocked: no links found"])
    case("missing path is blocked", script, [work / "nope.csv"] + R, 2, has=["does not exist"])
    badrules = work / "bad-rules.json"
    badrules.write_text("{not json", encoding="utf-8")
    case("unreadable rules file is blocked", script, [work / "clean.csv", "--rules", badrules], 2,
         has=["blocked: the rules file"])
    other = work / "deck.pdf"
    other.write_bytes(b"%PDF-1.4")
    case("unsupported file type is blocked", script, [other] + R, 2, has=["export it"])

    RESULTS["run"] += 1
    if (work / "clean.csv").read_bytes() != original:
        RESULTS["wrong"] += 1
        print("BAD input file changed by the script")
    else:
        print("ok  input file left unchanged")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
