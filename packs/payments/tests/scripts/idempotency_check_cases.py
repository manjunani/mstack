#!/usr/bin/env python3
"""Run idempotency-check's script on made-up logs and a made-up local test server; compare exit codes and text.

  idempotency_check_cases.py <path to packs/payments> <parent folder>

A NEW folder <parent>/payments-idempotency-check/ is made (the run refuses if it exists) and filled with HAR and
JSON logs built here. For replay cases a tiny payment server runs in this process on 127.0.0.1 with a free port:
/good/ answers a repeated key with the saved answer and refuses a changed body with 422, /dupe/ makes a new charge
every time, /loose/ accepts a changed body, /slow/ answers late. Each case prints ok or BAD, the label and the exit
code; the last line is "<n> checks, <w> wrong" and the script exits 1 when any case is wrong. All ids, amounts and
hosts are made up; the only network traffic is to 127.0.0.1.
"""
import argparse
import hashlib
import http.server
import json
import pathlib
import subprocess
import sys
import threading
import time

RESULTS = {"run": 0, "wrong": 0}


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


def har_entry(key, body, status, resp, path="/v1/charges", header="Idempotency-Key"):
    headers = [{"name": "Content-Type", "value": "application/json"}]
    if key:
        headers.append({"name": header, "value": key})
    return {"request": {"method": "POST", "url": "http://localhost:4242" + path, "headers": headers,
                        "postData": {"mimeType": "application/json", "text": json.dumps(body)}},
            "response": {"status": status, "content": {"mimeType": "application/json",
                                                       "text": None if resp is None else json.dumps(resp)}}}


def write_har(path, entries):
    path.write_text(json.dumps({"log": {"version": "1.2", "entries": entries}}))
    return path


def charge(cid, amount="20.00", **extra):
    d = {"id": cid, "amount": amount, "status": "succeeded"}
    d.update(extra)
    return d


# ---------- the made-up local payment server ----------

class Handler(http.server.BaseHTTPRequestHandler):
    store = {}
    counter = [0]
    lock = threading.Lock()

    def log_message(self, *a):
        pass

    def reply(self, status, obj):
        data = json.dumps(obj).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = json.loads(raw or b"{}")
        key = self.headers.get("Idempotency-Key")
        digest = hashlib.sha256(raw).hexdigest()
        mode = self.path.strip("/").split("/")[0]
        with self.lock:
            self.counter[0] += 1
            new = charge(f"ch_test_{self.counter[0]:04d}", str(body.get("amount", "0")), request_id=f"req_{self.counter[0]}")
            if mode == "slow":
                time.sleep(2)
            if mode == "dupe" or not key:
                return self.reply(200, new)
            saved = self.store.get((mode, key))
            if saved is None:
                self.store[(mode, key)] = (digest, new)
                return self.reply(200, new)
            if saved[0] != digest and mode == "good":
                return self.reply(422, {"error": "key reused with a different request"})
            again = dict(saved[1], request_id=f"req_{self.counter[0]}")
            return self.reply(200, again)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack", type=pathlib.Path)
    ap.add_argument("parent", type=pathlib.Path)
    args = ap.parse_args()
    script = (args.pack / "skills" / "idempotency-check" / "scripts" / "idempotency_check.py").resolve()
    work = args.parent / "payments-idempotency-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "replay"])

    b = {"amount": "20.00", "currency": "usd"}
    f = write_har(work / "clean.har", [har_entry("k1", b, 200, charge("ch_test_1", request_id="a")),
                                       har_entry("k1", b, 200, charge("ch_test_1", request_id="b"))])
    case("same answer on repeat passes", script, ["log", f], 0, has=["RESULT pass", "k1: 2 requests"])

    f = write_har(work / "dupe.har", [har_entry("k2", b, 200, charge("ch_test_2a")),
                                      har_entry("k2", b, 200, charge("ch_test_2b"))])
    case("two charge ids for one key fail", script, ["log", f], 1,
         has=["k2: duplicate charge", "ch_test_2a", "ch_test_2b", "amount 20.00 and 20.00"])

    f = write_har(work / "diff.har", [har_entry("k3", b, 200, charge("ch_test_3")),
                                      har_entry("k3", b, 200, charge("ch_test_3", status="pending"))])
    case("same id but a different body fails", script, ["log", f], 1,
         has=["k3: different result", "status succeeded -> pending"], lacks=["duplicate charge"])

    f = write_har(work / "status.har", [har_entry("k4", b, 200, charge("ch_test_4")),
                                        har_entry("k4", b, 400, {"error": "bad"})])
    case("a later different status fails", script, ["log", f], 1, has=["status 200 -> 400"])

    f = write_har(work / "changed.har", [har_entry("k5", b, 200, charge("ch_test_5")),
                                         har_entry("k5", {"amount": "25.00", "currency": "usd"}, 200, charge("ch_test_5"))])
    case("changed body accepted fails", script, ["log", f], 1,
         has=["k5: reused with a different request", "amount 20.00 -> 25.00", "accepted with 200"])

    f = write_har(work / "refused.har", [har_entry("k6", b, 200, charge("ch_test_6")),
                                         har_entry("k6", {"amount": "25.00"}, 409, {"error": "reused"})])
    case("changed body refused passes", script, ["log", f], 0, has=["refused with 409 as expected"])

    f = write_har(work / "retry.har", [har_entry("k7", b, 503, {"error": "down"}),
                                       har_entry("k7", b, 200, charge("ch_test_7")),
                                       har_entry("k7", b, 200, charge("ch_test_7"))])
    case("retry after 503 is a warning", script, ["log", f], 0, has=["WARN k7: retried after 503"])

    nokey = [har_entry("k8", b, 200, charge("ch_test_8")), har_entry("k8", b, 200, charge("ch_test_8")),
             har_entry(None, b, 200, charge("ch_test_9"), path="/v1/refunds")]
    f = write_har(work / "nokey.har", nokey)
    case("payment POST without key warns", script, ["log", f], 0, has=["WARN POST /v1/refunds", "no idempotency key"])
    case("--require-key makes it fail", script, ["log", f, "--require-key"], 1, has=["FAIL POST /v1/refunds"])

    f = write_har(work / "single.har", [har_entry("k10", b, 200, charge("ch_test_10")),
                                        har_entry("k11", b, 200, charge("ch_test_11"))])
    case("no key sent twice is not verified", script, ["log", f], 2, has=["nothing to compare"])

    f = write_har(work / "nostatus.har", [har_entry("k12", b, 200, charge("ch_test_12")),
                                          har_entry("k12", b, 0, None)])
    case("missing response is not verified", script, ["log", f], 2, has=["k12: request 2 has no saved status"])

    f = write_har(work / "trace.har", [har_entry("k13", b, 200, charge("ch_test_13", trace="t1")),
                                       har_entry("k13", b, 200, charge("ch_test_13", trace="t2"))])
    case("unlisted changing field fails", script, ["log", f], 1, has=["trace t1 -> t2"])
    case("--ignore leaves the field out", script, ["log", f, "--ignore", "trace"], 0)

    f = write_har(work / "decimal.har", [har_entry("k14", b, 200, charge("ch_test_14", "49.99")),
                                         har_entry("k14", b, 200, charge("ch_test_14", "49.990"))])
    case("amounts compared as decimals", script, ["log", f], 0)

    f = write_har(work / "reqdecimal.har", [har_entry("k15", {"amount": "20.00"}, 200, charge("ch_test_15")),
                                            har_entry("k15", {"amount": "20.0"}, 200, charge("ch_test_15"))])
    case("request amounts compared as decimals", script, ["log", f], 0, has=["k15: 2 requests"],
         lacks=["reused with a different request"])

    f = write_har(work / "allretry.har", [har_entry("k16", b, 503, {"error": "down"}),
                                          har_entry("k16", b, 503, {"error": "down"})])
    case("only retry answers is not verified", script, ["log", f], 2, has=["k16: every answer was 503"],
         lacks=["RESULT pass"])

    nested = {"entries": [
        {"request": {"method": "POST", "url": "/pay", "headers": {"Idempotency-Key": "n1"}, "body": b},
         "response": {"status": 201, "body": charge("pay_test_1")}},
        {"request": {"method": "POST", "url": "/pay", "headers": {"Idempotency-Key": "n1"}, "body": b},
         "response": {"status": 201, "body": charge("pay_test_1")}}]}
    f = work / "nested.json"
    f.write_text(json.dumps(nested))
    case("nested JSON log passes", script, ["log", f], 0, has=["(JSON, 2 requests)"])

    f = write_har(work / "custom.har", [har_entry("c1", b, 200, charge("ch_test_c"), header="X-Idem"),
                                        har_entry("c1", b, 200, charge("ch_test_c"), header="X-Idem")])
    case("unknown key header gives nothing to compare", script, ["log", f], 2, has=["no idempotency key"])
    case("--key-header finds it", script, ["log", f, "--key-header", "X-Idem"], 0, has=["c1: 2 requests"])

    case("missing file is blocked", script, ["log", work / "nope.har"], 2, has=["blocked:", "does not exist"])
    bad = work / "bad.txt"
    bad.write_text("this is not a log\n")
    case("not JSON is blocked", script, ["log", bad], 2, has=["blocked: cannot read"])
    empty = work / "empty.json"
    empty.write_text("[]")
    case("empty log is blocked", script, ["log", empty], 2, has=["holds no requests"])
    case("--url in log mode is blocked", script, ["log", work / "clean.har", "--url", "http://localhost:1"], 2,
         has=["--url is for replay mode"])

    out = work / "report.json"
    case("--out writes a new report", script, ["log", work / "dupe.har", "--out", out], 1, has=["wrote"])
    ok = out.exists() and "duplicate charge" in out.read_text()
    RESULTS["run"] += 1
    RESULTS["wrong"] += 0 if ok else 1
    print(f"{'ok ' if ok else 'BAD'} report file holds the finding")
    case("--out refuses to overwrite", script, ["log", work / "dupe.har", "--out", out], 2, has=["exists"])

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_address[1]}"

    def pairs(name, items):
        p = work / name
        p.write_text(json.dumps({"requests": items}))
        return p

    p = pairs("good.json", [{"name": "charge", "method": "POST", "path": "/good/charges", "body": b},
                            {"name": "refund", "method": "POST", "path": "/good/refunds", "body": {"amount": 5}}])
    case("replay against a correct server passes", script, ["replay", p, "--url", url], 0,
         has=["6 requests sent", "refused with 422 as expected"])
    p = pairs("dupe.json", [{"name": "charge", "path": "/dupe/charges", "body": b}])
    case("replay finds a duplicate charge", script, ["replay", p, "--url", url, "--no-mismatch"], 1,
         has=["duplicate charge"])
    p = pairs("loose.json", [{"name": "charge", "path": "/loose/charges", "body": b}])
    case("replay finds an accepted changed body", script, ["replay", p, "--url", url], 1,
         has=["amount 20.00 -> 21.00", "accepted with 200"])
    p = pairs("noamount.json", [{"name": "order", "path": "/good/orders", "body": {"sku": "TEST-1"}}])
    case("replay with no amount is not verified", script, ["replay", p, "--url", url], 2,
         has=["was not tested"])
    case("--no-mismatch skips it", script, ["replay", p, "--url", url, "--no-mismatch"], 0)
    p2 = pairs("changed.json", [{"name": "order", "path": "/good/orders", "body": {"sku": "TEST-1"},
                                 "changed_body": {"sku": "TEST-2"}}])
    case("changed_body is used", script, ["replay", p2, "--url", url], 0, has=["sku TEST-1 -> TEST-2"])
    p = pairs("slow.json", [{"name": "charge", "path": "/slow/charges", "body": b}])
    case("replay timeout is not verified", script, ["replay", p, "--url", url, "--timeout", "0.5", "--no-mismatch"],
         2, has=["NOT VERIFIED"])
    case("non-local host is blocked", script, ["replay", p2, "--url", "https://api.example.com"], 2,
         has=["not a local test host"])
    case("replay without --url is blocked", script, ["replay", p2], 2, has=["replay needs --url"])
    server.shutdown()
    server.server_close()
    case("server down is blocked", script, ["replay", p2, "--url", url], 2, has=["not reachable"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
