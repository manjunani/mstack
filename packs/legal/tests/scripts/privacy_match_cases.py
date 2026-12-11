#!/usr/bin/env python3
"""Run privacy-match's script on small made-up apps and policies and compare each exit code with the expected one.

  privacy_match_cases.py <path to packs/legal> <parent folder>

A NEW folder <parent>/legal-privacy-match/ is made (the run refuses if it exists) and filled with one small app
and policy per case, built here. Each case prints one line: ok or BAD, the label and the exit code. A case can
also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the
exit code. The script exits 1 when any case is wrong. All names, hosts and keys are made up. No network.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
FILLER = "This policy explains what Example App Ltd does with information when you use the app at app.example.com."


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


def app(work, name, policy, files, policy_name="PRIVACY.md"):
    """Make <work>/<name>/ with a policy file and source files; return (policy path, app folder)."""
    root = work / name
    (root / "src").mkdir(parents=True)
    pol = root / policy_name
    if isinstance(policy, bytes):
        pol.write_bytes(policy)
    else:
        pol.write_text(policy if policy_name.endswith((".html", ".pdf")) else FILLER + "\n\n" + policy)
    for rel, body in files.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(body)
    return pol, root


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "privacy-match" / "scripts" / "privacy_match.py").resolve()
    work = args.parent / "legal-privacy-match"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes"])

    email_form = '<form><input type="email" name="email"></form>\n'
    ph = "import posthog from 'posthog-js'\nposthog.capture('opened')\n"

    pol, root = app(work, "clean", "We collect your email address to log you in. We use PostHog for product analytics.",
                    {"src/main.js": ph, "src/signup.html": email_form})
    case("everything named passes", script, [pol, root], 0,
         has=["RESULT pass", "vendor PostHog (analytics): named", "data email address: named"])

    pol, root = app(work, "nothing", "We keep the notes you write on our servers.",
                    {"src/util.js": "export const add = (a, b) => a + b\n"})
    case("nothing found is a pass with the reason", script, [pol, root], 0, has=["nothing in the reference lists"])

    pol, root = app(work, "sentry", "We collect your email address to log you in.",
                    {"src/app.ts": "import * as Sentry from '@sentry/browser'\nSentry.init({})\n"})
    case("vendor not named fails", script, [pol, root], 1, has=["not named: vendor Sentry"])

    pol, root = app(work, "ga-key", "We collect your email address to log you in.",
                    {"src/a.js": "const GA_ID = 'G-AB12CD34EF'\n"})
    case("analytics id alone finds the vendor", script, [pol, root], 1, has=["vendor Google Analytics"])

    pol, root = app(work, "ga-host", "We collect your email address to log you in.",
                    {"src/index.html": '<script async src="https://www.googletagmanager.com/gtag/js"></script>\n'})
    case("vendor host in script src finds the vendor", script, [pol, root], 1, has=["vendor Google Analytics"],
         lacks=["third-party host www.googletagmanager.com"])

    pol, root = app(work, "manifest", "We collect your email address to log you in.",
                    {"package.json": json.dumps({"dependencies": {"mixpanel-browser": "^2.0.0"}}, indent=2)})
    case("dependency in package.json counts", script, [pol, root], 1, has=["vendor Mixpanel", "package.json:3"])

    pol, root = app(work, "bare-word", "We collect your email address to log you in.",
                    {"src/a.js": "const look = 'stripe'\nconst stripes = 3\n"})
    case("bare vendor word outside an import is not a vendor", script, [pol, root], 0, lacks=["Stripe"])

    pol, root = app(work, "host", "We collect your email address to log you in.",
                    {"src/w.js": "fetch('https://api.tidecharts.example/v2/today')\n"})
    case("third-party host not named fails", script, [pol, root], 1,
         has=["third-party host api.tidecharts.example", "--first-party tidecharts.example"])

    pol, root = app(work, "host-named", "Tide times come from tidecharts.example, which sees your IP when we ask.",
                    {"src/w.js": "fetch('https://api.tidecharts.example/v2/today')\n"})
    case("host named by its domain passes", script, [pol, root], 0, has=["host api.tidecharts.example: named"])

    pol, root = app(work, "first-party", "We store your notes.",
                    {"src/w.js": "fetch('https://api.mynotes.example/notes')\n"})
    case("--first-party host is not checked", script, [pol, root, "--first-party", "mynotes.example"], 0,
         lacks=["api.mynotes.example"])

    pol, root = app(work, "href", "We store your notes.",
                    {"src/a.html": '<a href="https://docs.helpdesk.example/faq">Help</a>\n'})
    case("plain links in href are not data flows", script, [pol, root], 0, lacks=["helpdesk"])

    pol, root = app(work, "comment", "We store your notes.",
                    {"src/a.js": "// import * as Sentry from '@sentry/browser'\n# fetch('https://x.tracker.example')\n"})
    case("commented-out code is ignored", script, [pol, root], 0, lacks=["Sentry", "tracker"])

    pol, root = app(work, "phone", "We collect your email address to log you in.",
                    {"src/p.jsx": '<input\n  name="mobile"\n  type="tel"\n/>\n' + email_form})
    case("form field not named fails", script, [pol, root], 1, has=["not named: phone number", "src/p.jsx:1"],
         lacks=["not named: email"])

    geo = "navigator.geolocation.getCurrentPosition(show)\n"
    pol, root = app(work, "geo", "We collect your email address to log you in.", {"src/g.js": geo})
    case("device API not named fails", script, [pol, root], 1, has=["not named: precise location"])

    pol, root = app(work, "geo-denied", "We collect your email address. We do not collect your location.",
                    {"src/g.js": geo})
    case("denied category contradicted", script, [pol, root], 1,
         has=['contradicted: the policy says "We do not collect your location."', "precise location"],
         lacks=["not named: precise location"])

    pol, root = app(work, "any-denied", "We do not collect any personal data.", {"src/s.html": email_form})
    case("'no personal data' contradicted by an email field", script, [pol, root], 1,
         has=["contradicted", "email address"])

    pol, root = app(work, "analytics-denied", "We do not use analytics or tracking tools. We use PostHog.",
                    {"src/main.js": ph})
    case("'no analytics' contradicted by an analytics SDK", script, [pol, root], 1,
         has=["contradicted", "PostHog (analytics)"])

    pol, root = app(work, "third-denied",
                    "We collect your email address. We do not share your data with third parties.",
                    {"src/app.ts": "import * as Sentry from '@sentry/browser'\n"})
    case("'no third parties' contradicted by a vendor", script, [pol, root], 1, has=["contradicted", "Sentry"])

    pol, root = app(work, "never-sell", "We collect your email address. We never sell your email address.",
                    {"src/s.html": email_form})
    case("a 'never sell' sentence is not a contradiction", script, [pol, root], 0, lacks=["contradicted:"])

    pol, root = app(work, "children", "We collect your email address to log you in. We do not knowingly collect "
                    "personal information from children under 13. If you do not want us to collect your location, "
                    "turn it off; we use your location to show nearby shops.", {"src/s.html": email_form, "src/g.js": geo})
    case("children and 'if you do not want' sentences are not contradictions", script, [pol, root], 0,
         has=["data precise location: named"], lacks=["contradicted:"])

    minified = "var a=1;" * 200
    pol, root = app(work, "minified", "We store your notes.", {"public/lib.min.js": minified, "src/a.js": "let x = 1\n"})
    case("minified file is not verified", script, [pol, root], 2, has=["NOT VERIFIED public/lib.min.js", "not verified"])
    case("--exclude drops the minified file", script, [pol, root, "--exclude", "public/*"], 0)

    pol, root = app(work, "minified-fail", "We store your notes.",
                    {"public/lib.min.js": minified, "src/a.ts": "import * as Sentry from '@sentry/browser'\n"})
    case("fail outranks not verified", script, [pol, root], 1, has=["1 file(s) not verified"])

    pol, root = app(work, "node-modules", "We store your notes.",
                    {"node_modules/x/index.js": "import * as Sentry from '@sentry/browser'\n", "src/a.js": "let x\n"})
    case("node_modules is skipped", script, [pol, root], 0, lacks=["Sentry"])

    html_pol = ("<html><head><script>var hidden = 'PostHog';</script></head><body><h1>Privacy</h1>"
                "<p>We collect your email address to log you in and to send receipts.</p>"
                "<p>We use PostHog to count which screens are opened, with no advertising.</p></body></html>")
    pol, root = app(work, "html-policy", html_pol, {"src/main.js": ph}, policy_name="privacy.html")
    case("html policy is read as text", script, [pol, root], 0, has=["vendor PostHog (analytics): named"])

    pol, root = app(work, "html-script-only", html_pol.replace("We use PostHog", "We use a tool"),
                    {"src/main.js": ph}, policy_name="privacy.html")
    case("a name inside the policy's script tag does not count", script, [pol, root], 1,
         has=["not named: vendor PostHog"])

    pol, root = app(work, "extra-vendor", "We collect your email address to log you in.",
                    {"src/a.js": "import { track } from 'acme-metrics-sdk'\n"})
    extra = work / "extra-vendors.json"
    extra.write_text(json.dumps({"vendors": {"Acme Metrics": {"value": {"kind": "analytics", "names": ["Acme Metrics"],
                                                                         "imports": ["acme-metrics-sdk"], "hosts": [],
                                                                         "keys": []}}}}))
    case("--vendors adds a vendor", script, [pol, root, "--vendors", extra], 1, has=["vendor Acme Metrics"])

    pol, root = app(work, "inside", "We use PostHog for analytics.", {"src/main.js": ph})
    inner = root / "src" / "privacy.html"
    inner.write_text("<p>" + FILLER + " We use PostHog for analytics. See https://trk.unnamed.example.</p>")
    case("a policy inside the source folder is not scanned as code", script, [inner, root], 0, lacks=["unnamed"])

    out = work / "report" / "privacy.json"
    pol, root = app(work, "out", "We use PostHog for analytics.", {"src/main.js": ph})
    case("--out writes a new report", script, [pol, root, "--out", out], 0, has=["wrote"])
    case("--out refuses to overwrite", script, [pol, root, "--out", out], 2, has=["blocked: --out"])

    case("missing policy is blocked", script, [work / "nope.md", root], 2, has=["blocked: policy"])
    case("missing source is blocked", script, [pol, work / "nope"], 2, has=["blocked: source folder"])
    pol2, root2 = app(work, "pdf", b"%PDF-1.4 made up", {"src/a.js": "let x\n"}, policy_name="privacy.pdf")
    case("pdf policy is blocked", script, [pol2, root2], 2, has=["export the policy"])
    short = work / "short.md"
    short.write_text("Privacy: we care.\n")
    case("near-empty policy is blocked", script, [short, root], 2, has=["words"])
    empty_src = work / "empty-src"
    (empty_src / "docs").mkdir(parents=True)
    (empty_src / "docs" / "readme.md").write_text("hello\n")
    case("no code files is blocked", script, [pol, empty_src], 2, has=["no code or dependency files"])

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
