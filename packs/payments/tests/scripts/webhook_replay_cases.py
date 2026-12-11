#!/usr/bin/env python3
"""Run webhook-replay's script against small local webhook handlers started here, and compare each exit code.

  webhook_replay_cases.py <path to packs/payments> <parent folder>

A NEW folder <parent>/payments-webhook-replay/ is made (the run refuses if it exists). Handlers with known faults
(no signature check, no timestamp check, no de-duplication, applying events in arrival order, 5xx answers) run on
127.0.0.1 in threads of this process and write their state files into that folder. Each case prints ok or BAD,
the label and the exit code; a case can also require text in the output or forbid it, and the last line has to be
a RESULT or blocked line that fits the exit code. The last line is "<n> checks, <w> wrong"; exit 1 if any is wrong.
The secret is a made-up test value. No network beyond 127.0.0.1.
"""
import argparse
import base64
import hashlib
import hmac
import http.server
import json
import os
import pathlib
import socket
import subprocess
import sys
import threading
import time

RESULTS = {"run": 0, "wrong": 0}
SECRET = "whsec_test_made_up_for_cases"


def make_handler(state_path, scheme="t-v1", header="Webhook-Signature", verify=True, verify_missing=True,
                 verify_ts=True, dedupe=True, ordered=True, bad_code=401, dup_code=200, reject_all=False,
                 write_state=True, processed_field=True, tolerance=300):
    lock = threading.Lock()
    state = {"objects": {}, "processed": {}}

    def good_sig(body, value):
        key = SECRET.encode()
        if scheme == "t-v1":
            parts = dict(p.split("=", 1) for p in value.split(",") if "=" in p)
            mac = hmac.new(key, f"{parts.get('t', '')}.".encode() + body, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(mac, parts.get("v1", "")):
                return False, None
            return True, int(parts["t"])
        raw = hmac.new(key, body, hashlib.sha256)
        want = raw.hexdigest() if scheme == "hex-body" else base64.b64encode(raw.digest()).decode()
        return hmac.compare_digest(want, value), None

    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def answer(self, code):
            self.send_response(code)
            self.end_headers()
            self.wfile.write(b"{}")

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            if reject_all:
                return self.answer(400)
            value = self.headers.get(header)
            if verify:
                if value is None:
                    if verify_missing:
                        return self.answer(bad_code)
                else:
                    ok, ts = good_sig(body, value)
                    if not ok:
                        return self.answer(bad_code)
                    if verify_ts and ts is not None and abs(time.time() - ts) > tolerance:
                        return self.answer(bad_code)
            ev = json.loads(body)
            obj = ev["data"]["object"]
            with lock:
                if dedupe and ev["id"] in state["processed"]:
                    return self.answer(dup_code)
                state["processed"][ev["id"]] = state["processed"].get(ev["id"], 0) + 1
                cur = state["objects"].get(obj["id"])
                if not ordered or cur is None or ev["sequence"] > cur["sequence"]:
                    state["objects"][obj["id"]] = {"status": obj["status"], "sequence": ev["sequence"]}
                if write_state:
                    out = dict(state) if processed_field else {"objects": state["objects"]}
                    pathlib.Path(state_path).write_text(json.dumps(out))
            if not dedupe and dup_code != 200 and state["processed"][ev["id"]] > 1:
                return self.answer(dup_code)
            return self.answer(200)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}/webhook"


def case(label, script, argv, want, has=(), lacks=(), env=None):
    out = subprocess.run([sys.executable, str(script)] + [str(a) for a in argv], capture_output=True, text=True,
                         env=env if env is not None else dict(os.environ, WEBHOOK_SECRET=""))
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
    script = (args.pack / "skills" / "webhook-replay" / "scripts" / "webhook_replay.py").resolve()
    work = args.parent / "payments-webhook-replay"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    secret_file = work / "test-secret.txt"
    secret_file.write_text(SECRET + "\n")
    n = [0]

    def run(label, want, has=(), lacks=(), extra=(), scheme="t-v1", state=True, **kw):
        n[0] += 1
        sp = work / f"state-{n[0]}.json"
        hdr = kw.pop("header", {"t-v1": "Webhook-Signature"}.get(scheme, "X-Signature"))
        srv, url = make_handler(sp, scheme=scheme, header=hdr, **kw)
        argv = ["--url", url, "--secret-file", secret_file, "--scheme", scheme, "--run-tag", f"c{n[0]}"]
        if state:
            argv += ["--state", sp]
        try:
            case(label, script, argv + list(extra), want, has, lacks)
        finally:
            srv.shutdown()

    case("help", script, ["--help"], 0, has=["Exit codes", "old timestamp"])

    run("correct handler passes", 0, has=["RESULT pass", "0 failed", "processed 1 time"])
    run("no signature check fails", 1, verify=False,
        has=["wrong signature on evt_c2_3 accepted", "missing signature", "the forged refund was applied",
             "the stale refund was applied"])
    run("missing header accepted fails", 1, verify_missing=False,
        has=["missing signature on evt_c3_3 accepted"], lacks=["wrong signature on"])
    run("no timestamp check fails", 1, verify_ts=False,
        has=["old timestamp: evt_c4_6", "the stale refund was applied"], lacks=["FAIL          bad signature"])
    run("duplicate applied twice fails", 1, dedupe=False, has=["evt_c5_2 processed 2 time(s)"])
    run("arrival order applied fails", 1, ordered=False, has=["pay_c6_3 is 'created'"])
    run("5xx on bad signature fails", 1, bad_code=500, has=["a 5xx makes the provider retry"])
    run("5xx on duplicate fails", 1, dup_code=500, has=["so the provider keeps retrying"])
    run("409 on duplicate passes", 0, dup_code=409, has=["acknowledged (409)", "RESULT pass"])
    run("no state file argument not verified", 2, state=False, has=["no --state file given"])
    run("hex-body correct handler not verified on timestamp", 2, scheme="hex-body",
        has=["signs no timestamp"], lacks=["FAIL "])
    run("hex-body no signature check fails", 1, scheme="hex-body", verify=False,
        has=["wrong signature on evt_c12_3 accepted"])
    run("base64-body correct handler not verified", 2, scheme="base64-body", has=["signs no timestamp"])
    run("base64-body arrival order fails", 1, scheme="base64-body", ordered=False, has=["pay_c14_3 is 'created'"])
    run("handler refusing valid events not verified", 2, reject_all=True,
        has=["refused the valid signed event", "nothing else can be judged"])
    run("state never written not verified", 2, write_state=False, has=["not found after the replay"])
    run("state without processed not verified", 2, processed_field=False, has=["no 'processed' list or map"])
    run("custom header name passes", 0, header="X-Hook-Sig", extra=["--header", "X-Hook-Sig"],
        has=["header X-Hook-Sig", "RESULT pass"])
    run("tighter tolerance passes with matching handler", 0, tolerance=60, extra=["--tolerance", "60"],
        has=["tolerance 60 s"])
    run("report written to new file", 0, extra=["--out", work / "report-new.json"], has=["report written to"])

    sp = work / "state-bad.json"
    sp.write_text("{not json")
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), type("Q", (http.server.BaseHTTPRequestHandler,), {
        "log_message": lambda *a: None,
        "do_POST": lambda s: (s.rfile.read(int(s.headers.get("Content-Length", 0))), s.send_response(200),
                              s.end_headers())}))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/webhook"
    case("malformed state not verified, accepting everything fails", script,
         ["--url", url, "--secret-file", secret_file, "--state", sp, "--run-tag", "m"], 1,
         has=["is not valid JSON", "accepted with 200"])
    srv.shutdown()
    report_existing = work / "exists.json"
    report_existing.write_text("{}")
    base = ["--url", "http://127.0.0.1:9/webhook", "--secret-file", secret_file]
    case("existing --out refused", script, base + ["--out", report_existing], 2, has=["refusing to overwrite"])
    case("no secret blocked", script, ["--url", "http://127.0.0.1:9/webhook"], 2, has=["blocked: no secret"])
    case("secret file missing blocked", script, ["--url", "http://127.0.0.1:9/x", "--secret-file", work / "nope.txt"],
         2, has=["not found"])
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    closed = s.getsockname()[1]
    s.close()
    case("no handler answering blocked", script, ["--url", f"http://127.0.0.1:{closed}/w", "--secret-file",
                                                   secret_file], 2, has=["no handler answering"])
    case("remote host blocked without flag", script, ["--url", "https://payments.example.com/webhook",
                                                      "--secret-file", secret_file], 2,
         has=["not a local host; nothing was sent"], lacks=["sent evt_"])
    case("unknown scheme blocked", script, base + ["--scheme", "rsa"], 2, has=["unknown scheme"])
    case("negative tolerance blocked", script, base + ["--tolerance", "-5"], 2, has=["positive number"])
    case("no url blocked", script, ["--secret-file", secret_file], 2, has=["no --url"])
    case("secret from environment used", script, ["--url", f"http://127.0.0.1:{closed}/w"], 2,
         has=["no handler answering"], lacks=[SECRET], env=dict(os.environ, WEBHOOK_SECRET=SECRET))

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
