#!/usr/bin/env python3
"""Run consent-tracking-check's script on small made-up HAR captures and compare each exit code with the expected one.

  consent_check_cases.py <path to packs/adtech> <parent folder>

A NEW folder <parent>/adtech-consent-tracking-check/ is made (the run refuses if it exists) and filled with HAR
files built here. Each case prints one line: ok or BAD, the label, the exit code and the expected one. A case can
also require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the
exit code. The script exits 1 when any case is wrong. All hosts are example.com or the listed tracker hosts; no
request is made. No network.
"""
import argparse
import datetime
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
T0 = datetime.datetime(2026, 12, 10, 10, 0, 0, tzinfo=datetime.timezone.utc)


def req(sec, url, method="GET", cookies=None, set_cookies=None, body=None, time_ms=50, when=None):
    """One HAR entry starting sec seconds after T0."""
    start = when if when is not None else (T0 + datetime.timedelta(seconds=sec)).isoformat().replace("+00:00", "Z")
    request = {"method": method, "url": url, "headers": [], "cookies": []}
    if cookies:
        request["headers"].append({"name": "Cookie", "value": "; ".join(f"{k}={v}" for k, v in cookies.items())})
    if body is not None:
        request["postData"] = {"mimeType": "application/json", "text": body}
    response = {"status": 200, "headers": [], "cookies": []}
    for k, v in (set_cookies or {}).items():
        response["headers"].append({"name": "Set-Cookie", "value": f"{k}={v}; Path=/"})
    return {"startedDateTime": start, "time": time_ms, "request": request, "response": response}


def har(path, entries):
    path.write_text(json.dumps({"log": {"version": "1.2", "creator": {"name": "test"}, "entries": entries}}))
    return path


PAGE = "https://www.example.com/"
GTAG = "https://www.googletagmanager.com/gtag/js?id=G-TEST1"
CONSENT = "https://www.example.com/api/consent"


def ga(sec, gcs="G111"):
    return req(sec, f"https://region1.google-analytics.com/g/collect?v=2&tid=G-TEST1&en=page_view&gcs={gcs}", "POST")


def pixel(sec):
    return req(sec, "https://www.facebook.com/tr?id=000111&ev=PageView")


def click(sec, choice):
    value = {"accept": "accepted", "reject": "rejected"}[choice]
    return req(sec, CONSENT, "POST", body=json.dumps({"choice": choice}), set_cookies={"site_consent": value})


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
    script = (args.pack / "skills" / "consent-tracking-check" / "scripts" / "consent_check.py").resolve()
    work = args.parent / "adtech-consent-tracking-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    w = work

    case("help", script, ["--help"], 0, has=["Exit codes", "not legal advice"])

    # pass: nothing before accept, trackers after with granted consent mode
    f = har(w / "clean-accept.har", [req(0, PAGE), click(3, "accept"), req(3.5, GTAG), ga(4), pixel(4.2)])
    case("clean accept passes", script, [f, "--choice", "accept"], 0,
         has=["RESULT pass", "recorded accept", "0 tracker requests before consent, 3 after"])

    f = har(w / "clean-reject.har", [req(0, PAGE), click(3, "reject"), req(3.5, PAGE + "about")])
    case("clean reject passes", script, [f, "--choice", "reject"], 0, has=["recorded reject"])

    f = har(w / "no-trackers.har", [req(0, PAGE), req(0.2, PAGE + "app.js")])
    case("no click, no trackers passes", script, [f, "--choice", "none"], 0, has=["none expected"])

    # fail: before consent
    f = har(w / "early-ga.har", [req(0, PAGE), ga(0.6), click(3, "reject")])
    case("analytics before consent fails", script, [f, "--choice", "reject"], 1,
         has=["FAIL before consent", "region1.google-analytics.com/g/collect", "before-consent"])

    f = har(w / "no-click-pixel.har", [req(0, PAGE), pixel(1)])
    case("no click, pixel fails", script, [f, "--choice", "none"], 1, has=["FAIL before consent", "facebook.com/tr"])

    f = har(w / "gtm-early.har", [req(0, PAGE), req(0.3, GTAG), click(3, "accept"), ga(4)])
    case("tag manager before consent only warns", script, [f, "--choice", "accept"], 0,
         has=["WARN before consent", "tag-manager"], lacks=["FAIL"])

    # fail: after reject
    f = har(w / "pixel-after-reject.har", [req(0, PAGE), click(3, "reject"), pixel(4)])
    case("pixel after reject fails", script, [f, "--choice", "reject"], 1, has=["FAIL after reject", "after-reject"])

    f = har(w / "gtm-after-reject.har", [req(0, PAGE), click(3, "reject"), req(3.2, GTAG)])
    case("tag manager after reject is not a failure", script, [f, "--choice", "reject"], 0, lacks=["FAIL"])

    # fail: recorded state does not match the click
    f = har(w / "state-mismatch.har", [req(0, PAGE), click(3, "accept")])
    case("clicked reject, recorded accept fails", script, [f, "--choice", "reject"], 1,
         has=["recorded state is accept", "recorded-state"])

    f = har(w / "state-flip.har", [req(0, PAGE), click(3, "reject"),
                                     req(5, PAGE + "x", set_cookies={"site_consent": "accepted"})])
    case("state changed after the click fails", script, [f, "--choice", "reject"], 1, has=["changed to accept"])

    # fail: consent mode
    f = har(w / "gcs-denied-after-accept.har", [req(0, PAGE), click(3, "accept"), ga(4, "G100")])
    case("consent mode denied after accept fails", script, [f, "--choice", "accept"], 1,
         has=["still says denied after accept", "consent-mode"])

    f = har(w / "gcs-partial.har", [req(0, PAGE), click(3, "accept"), ga(4, "G101")])
    case("consent mode partly denied warns", script, [f, "--choice", "accept"], 0, has=["partly denied"])

    f = har(w / "denied-ping.har", [req(0, PAGE), ga(0.5, "G100"), click(3, "reject"), ga(4, "G100")])
    case("denied pings fail by default", script, [f, "--choice", "reject"], 1, has=["gcs=G100"])
    case("--allow-denied-pings turns them into warnings", script, [f, "--choice", "reject", "--allow-denied-pings"], 0,
         has=["WARN", "denied consent mode ping"], lacks=["FAIL"])

    # fail: tracking cookies
    f = har(w / "cookie-early.har", [req(0, PAGE, cookies={"_ga": "GA1.1.123.456"}), click(3, "accept")])
    case("tracking cookie sent before consent fails", script, [f, "--choice", "accept"], 1,
         has=["tracking cookie _ga sent", "fresh profile"])
    f = har(w / "cookie-set-after-reject.har", [req(0, PAGE), click(3, "reject"),
                                               req(4, PAGE + "p", set_cookies={"_fbp": "fb.1.1.2"})])
    case("tracking cookie set after reject fails", script, [f, "--choice", "reject"], 1, has=["_fbp set", "after reject"])

    # not verified
    f = har(w / "no-signal.har", [req(0, PAGE), ga(5)])
    case("no consent signal is not verified", script, [f, "--choice", "accept"], 2,
         has=["no consent signal found", "1 not placed"])
    case("--signal-time places the click", script, [f, "--choice", "accept", "--signal-time", "2026-12-10T10:00:03Z"],
         0, has=["--signal-time"])

    f = har(w / "tcf.har", [req(0, PAGE), req(3, PAGE + "c", set_cookies={"euconsent-v2": "CPxyzAAA"}), ga(4)])
    case("state that cannot be read is not verified", script, [f, "--choice", "accept"], 2,
         has=["does not show which choice"])

    # consent cookie only seen in a later request: requests in between cannot be placed
    f = har(w / "js-cookie.har", [req(0, PAGE), req(1, PAGE + "a.js"), ga(2),
                                  req(3, PAGE + "next", cookies={"site_consent": "accepted"})])
    case("request between last-without and first-with cookie is not verified", script,
         [f, "--choice", "accept"], 2, has=["cannot tell which side of the click"])

    f = har(w / "custom-signal.har", [req(0, PAGE), req(3, PAGE + "c", set_cookies={"cmp_state": "x"}), pixel(4)])
    case("--signal cookie without patterns is not verified", script,
         [f, "--choice", "accept", "--signal", "cookie:cmp_state"], 2, has=["cookie cmp_state"])

    f = har(w / "untimed.har", [req(0, PAGE), req(0, PAGE + "y", when="not a time"), click(3, "accept")])
    case("entry without a time is not verified", script, [f, "--choice", "accept"], 2, has=["no readable start time"])

    f = har(w / "unlisted.har", [req(0, PAGE), req(0.4, "https://cdn.tracker.example.org/t.js"), click(3, "accept")])
    case("unlisted third-party host is listed, not judged", script, [f, "--choice", "accept"], 0,
         has=["cdn.tracker.example.org (1)"])

    hosts = w / "my-hosts.json"
    hosts.write_text(json.dumps({"categories": {"analytics": "fail"},
                                 "hosts": [{"value": "tracker.example.org", "category": "analytics"}]}))
    case("own tracker list catches the host", script, [f, "--choice", "accept", "--hosts", hosts], 1,
         has=["cdn.tracker.example.org/t.js"])

    # blocked
    f = w / "clean-accept.har"
    case("no --choice is blocked", script, [f], 2, has=["blocked: say which button"])
    case("missing file is blocked", script, [w / "nope.har", "--choice", "accept"], 2, has=["does not exist"])
    (w / "not-har.json").write_text(json.dumps({"hello": 1}))
    case("not a HAR is blocked", script, [w / "not-har.json", "--choice", "accept"], 2, has=["no log.entries"])
    (w / "broken.har").write_text("{not json")
    case("broken JSON is blocked", script, [w / "broken.har", "--choice", "accept"], 2, has=["not readable JSON"])
    f = har(w / "empty.har", [])
    case("empty capture is blocked", script, [f, "--choice", "none"], 2, has=["no requests"])
    (w / "junk-entries.har").write_text('{"log": {"entries": ["x"]}}')
    case("entries that are not HAR entries are blocked", script, [w / "junk-entries.har", "--choice", "accept"], 2,
         has=["not HAR entries"], lacks=["Traceback"])
    case("bad --signal is blocked", script, [w / "clean-accept.har", "--choice", "accept", "--signal", "header:x"], 2,
         has=["cookie:NAME or url:REGEX"])

    # output file
    out = w / "findings.json"
    case("--out writes a new file", script, [w / "early-ga.har", "--choice", "reject", "--out", out], 1,
         has=["findings written"])
    case("--out refuses to overwrite", script, [w / "early-ga.har", "--choice", "reject", "--out", out], 2,
         has=["never overwrites"])
    before = (w / "early-ga.har").read_bytes()
    case("input is not changed", script, [w / "early-ga.har", "--choice", "reject"], 1)
    if (w / "early-ga.har").read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
