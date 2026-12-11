#!/usr/bin/env python3
"""Run order-flow-test's script against small made-up test stores and compare each exit code with the expected one.

  order_flow_test_cases.py <path to packs/commerce> <parent folder>

A NEW folder <parent>/commerce-order-flow-test/ is made (the run refuses if it exists) and filled with flow files
built here. Test stores run in this process on 127.0.0.1 with a free port, one per kind of bug; nothing else is
contacted (hosts such as shop.example.com are only used where the script blocks or dry-runs before any call).
Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in the output,
or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The last line printed
is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All names and amounts are made up.
"""
import argparse
import json
import os
import pathlib
import re
import subprocess
import sys
import threading
from decimal import Decimal, ROUND_HALF_UP, ROUND_DOWN
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

RESULTS = {"run": 0, "wrong": 0}
CATALOG = {"TEE-1": Decimal("19.99"), "MUG-2": Decimal("8.50")}


def q(d, mode=ROUND_HALF_UP):
    return d.quantize(Decimal("0.01"), mode)


def make_store(bug=None):
    """Start a store in a thread; return its base URL. bug picks one fault."""
    carts, orders = {}, {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def reply(self, code, doc, raw=None):
            body = raw if raw is not None else json.dumps(doc).encode()
            self.send_response(code)
            self.send_header("Content-Type", "text/html" if raw is not None else "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            m = re.fullmatch(r"/orders/(\w+)", self.path)
            if m and m.group(1) in orders:
                if bug == "redirect":
                    self.send_response(302)
                    self.send_header("Location", "http://127.0.0.1:9/orders/" + m.group(1))
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if bug == "html":
                    return self.reply(200, None, b"<html>Order page</html>")
                return self.reply(200, orders[m.group(1)])
            self.reply(404, {"error": "not found"})

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            data = json.loads(self.rfile.read(n) or b"{}")
            if self.path == "/cart":
                cid = f"c{len(carts) + 1}"
                carts[cid] = []
                return self.reply(201, {"id" if bug == "rename" else "cart_id": cid})
            m = re.fullmatch(r"/cart/(\w+)/items", self.path)
            if m and m.group(1) in carts:
                sku, qty = data["sku"], int(data.get("qty", 1))
                carts[m.group(1)].append({"sku": sku, "qty": qty, "line_total": str(q(CATALOG[sku] * qty))})
                return self.reply(201, {"lines": carts[m.group(1)]})
            m = re.fullmatch(r"/cart/(\w+)/checkout", self.path)
            if m and m.group(1) in carts:
                lines = carts[m.group(1)]
                sub = sum((Decimal(x["line_total"]) for x in lines), Decimal("0"))
                tax = q(sub * Decimal("0.10"), ROUND_DOWN if bug == "tax" else ROUND_HALF_UP)
                ship = Decimal("5.00")
                total = sub + tax + (Decimal("0") if bug == "total" else ship)
                oid = f"o{len(orders) + 1}"
                orders[oid] = {"order_id": oid, "status": "paid", "lines": lines, "subtotal": str(sub),
                               "shipping": str(ship), "tax": str(tax), "total": str(total), "refunded_total": "0.00"}
                return self.reply(200 if bug == "status" else 201, orders[oid])
            m = re.fullmatch(r"/orders/(\w+)/refunds", self.path)
            if m and m.group(1) in orders:
                if bug == "drop":
                    self.close_connection = True
                    self.connection.shutdown(2)
                    return
                o = orders[m.group(1)]
                amount = Decimal(str(data.get("amount", o["total"])))
                if bug != "refund":
                    done = Decimal(o["refunded_total"]) + amount
                    o["refunded_total"] = str(q(done))
                    o["status"] = "refunded" if done == Decimal(o["total"]) else "partially_refunded"
                return self.reply(201, {"amount": str(q(amount))})
            self.reply(404, {"error": "not found"})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f"http://127.0.0.1:{srv.server_address[1]}"


def steps(refund="{{total}}", final_status="refunded", final=True, with_refund=True, total_money="58.33",
          sums=None):
    s = [
        {"name": "create cart", "method": "POST", "path": "/cart", "body": {},
         "expect": {"status": 201, "exists": ["$.cart_id"]}, "capture": {"cart": "$.cart_id"}},
        {"name": "add tees", "method": "POST", "path": "/cart/{{cart}}/items", "body": {"sku": "TEE-1", "qty": 2},
         "expect": {"status": 201, "money": {"$.lines[0].line_total": "39.98"}}},
        {"name": "add mug", "method": "POST", "path": "/cart/{{cart}}/items", "body": {"sku": "MUG-2", "qty": 1},
         "expect": {"status": 201}},
        {"name": "checkout", "method": "POST", "path": "/cart/{{cart}}/checkout",
         "body": {"email": "buyer@example.com", "card": "4242 4242 4242 4242"},
         "expect": {"status": 201, "equals": {"$.status": "paid"}, "money": {"$.tax": "4.85"},
                    "sums": sums or [{"parts": ["$.lines[*].line_total", "$.shipping", "$.tax"],
                                      "equals": "$.total"}]},
         "capture": {"order": "$.order_id", "total": "$.total"}},
        {"name": "confirmation", "method": "GET", "path": "/orders/{{order}}",
         "expect": {"status": 200, "money": {"$.total": total_money}}},
    ]
    if with_refund:
        s.append({"name": "refund", "refund": True, "method": "POST", "path": "/orders/{{order}}/refunds",
                  "body": {"amount": refund}, "expect": {"status": 201}})
    s.append({"name": "final order", "final": final, "method": "GET", "path": "/orders/{{order}}",
              "expect": {"status": 200, "equals": {"$.status": final_status}}})
    return {"name": "made-up checkout", "steps": s}


def case(label, script, argv, want, has=(), lacks=(), env=None):
    out = subprocess.run([sys.executable, str(script)] + [str(a) for a in argv], capture_output=True, text=True,
                         env=dict(os.environ, **(env or {})), timeout=60)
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
    ap.add_argument("pack", type=pathlib.Path, help="path to packs/commerce")
    ap.add_argument("parent", type=pathlib.Path, help="folder in which a new run folder is made")
    args = ap.parse_args()
    script = args.pack / "skills" / "order-flow-test" / "scripts" / "order_flow_test.py"
    work = args.parent / "commerce-order-flow-test"
    if work.exists():
        print(f"{work} already exists; give a new parent folder")
        return 2
    work.mkdir(parents=True)

    def flow(name, doc):
        p = work / f"{name}.json"
        p.write_text(json.dumps(doc))
        return p

    good = flow("good", steps())
    case("--help explains the flow file", script, ["--help"], 0, has=["expect.sums", "--allow-host"])

    url = make_store()
    case("correct store passes", script, [good, "--base-url", url], 0, has=["final state", "7 calls"])
    case("shipping left out of total fails", script, [good, "--base-url", make_store("total")], 1,
         has=["$.total is 53.33, expected 58.33"])
    case("refund not applied fails on final state", script, [good, "--base-url", make_store("refund")], 1,
         has=['$.status is "paid", expected "refunded"'])
    case("wrong status code fails", script, [good, "--base-url", make_store("status")], 1,
         has=["status 200, expected 201"])
    case("tax rounded down fails", script, [good, "--base-url", make_store("tax")], 1,
         has=["$.tax is 4.84, expected 4.85"])
    case("missing field fails and later calls are skipped", script, [good, "--base-url", make_store("rename")], 1,
         has=["$.cart_id is missing", "NOT VERIFIED", "skipped"])
    case("non-JSON order page fails", script, [good, "--base-url", make_store("html")], 1, has=["not JSON"])
    case("store drops the refund call: no answer, then final state fails", script, [good, "--base-url", make_store("drop")], 1,
         has=["got no answer", "NOT VERIFIED step 6"])
    case("redirect is reported, not followed", script, [good, "--base-url", make_store("redirect")], 1,
         has=["status 302, expected 200"], lacks=["Traceback"])
    later = steps()
    later["steps"][-1]["expect"]["money"] = {"$.refunded_total": "{{never_captured}}"}
    case("uncaptured value in an expectation: skipped, not a crash", script, [flow("later", later), "--base-url", url], 2,
         has=["{{never_captured}} was not captured"], lacks=["Traceback"])
    case("58.330 equals 58.33 as money", script, [flow("short", steps(total_money="58.330")), "--base-url", url], 0)
    case("partial refund reaches partially_refunded", script,
         [flow("partial", steps(refund="10.00", final_status="partially_refunded")), "--base-url", url], 0)
    case("missing optional discount counts as 0", script,
         [flow("opt", steps(sums=[{"parts": ["$.lines[*].line_total", "$.shipping", "$.tax"], "minus": ["$.discount"],
                                   "optional": ["$.discount"], "equals": "$.total"}])), "--base-url", url], 0)
    case("missing required discount fails the sum", script,
         [flow("req", steps(sums=[{"parts": ["$.lines[*].line_total", "$.shipping", "$.tax"], "minus": ["$.discount"],
                                   "equals": "$.total"}])), "--base-url", url], 1,
         has=["sum check could not be worked out"])
    case("no final call: not verified", script, [flow("nofinal", steps(final=False)), "--base-url", url], 2,
         has=["final order state was not read"])
    case("no refund call: not verified", script, [flow("norefund", steps(with_refund=False, final_status="paid")), "--base-url", url], 2,
         has=["refunds were not tested"])
    skip = steps()
    skip["steps"][4]["path"] = "/orders/{{never_set}}"
    case("unknown placeholder: step skipped, not verified", script, [flow("skip", skip), "--base-url", url], 2,
         has=["{{never_set}} was not captured"])
    case("dry run sends nothing", script, [good, "--base-url", url, "--dry-run"], 2,
         has=["plan step 1", "dry run"], lacks=["-> 201"])
    case("production-looking host is blocked", script, [good, "--base-url", "https://shop.example.com"], 2,
         has=["blocked: host shop.example.com", "--allow-host shop.example.com"])
    case("label inside a word is not a test label", script, [good, "--base-url", "https://devshop.example.com"], 2,
         has=["blocked: host devshop.example.com"])
    case("staging label allowed (dry run)", script,
         [good, "--base-url", "https://staging.shop.example.com", "--dry-run"], 2, has=["test label 'staging'"])
    case("test word as top-level domain is not a test label", script,
         [good, "--base-url", "https://myshop.dev", "--dry-run"], 2, has=["blocked: host myshop.dev"])
    case("--allow-host names a host (dry run)", script,
         [good, "--base-url", "https://shop.example.org", "--allow-host", "shop.example.org", "--dry-run"], 2,
         has=["named with --allow-host"])
    case("ftp address is blocked", script, [good, "--base-url", "ftp://127.0.0.1"], 2, has=["not an http"])
    realish = steps()
    realish["steps"][3]["body"]["card"] = "4000 1234 5678 9017"
    case("non-test card number is blocked and masked", script, [flow("card", realish), "--base-url", url], 2,
         has=["4000...9017", "not in the test card list"], lacks=["4000123456789017", "4000 1234 5678 9017"])
    case("unset env var in header is blocked", script,
         [good, "--base-url", url, "--header", "Authorization: Bearer {{env:OFT_TEST_TOKEN_UNSET}}"], 2,
         has=["OFT_TEST_TOKEN_UNSET is not set"])
    case("env var header works and is not printed", script,
         [good, "--base-url", url, "--header", "Authorization: Bearer {{env:OFT_TEST_TOKEN}}"], 0,
         env={"OFT_TEST_TOKEN": "tok-made-up-123"}, lacks=["tok-made-up-123"])
    case("store not running is blocked", script, [good, "--base-url", "http://127.0.0.1:9"], 2,
         has=["blocked: store not reachable"])
    case("missing flow file is blocked", script, [work / "nope.json", "--base-url", url], 2, has=["does not exist"])
    bad = work / "bad.json"
    bad.write_text("{not json")
    case("invalid flow JSON is blocked", script, [bad, "--base-url", url], 2, has=["not valid JSON"])
    case("bad method is blocked", script,
         [flow("method", {"steps": [{"method": "FETCH", "path": "/cart"}]}), "--base-url", url], 2,
         has=["is not one of"])
    out = work / "evidence.json"
    case("--out writes a new evidence file", script, [good, "--base-url", url, "--out", out], 0,
         has=["evidence written"])
    RESULTS["run"] += 1
    ok = out.exists() and json.loads(out.read_text()).get("calls")
    print(f"{'ok ' if ok else 'BAD'} evidence file has the calls")
    RESULTS["wrong"] += 0 if ok else 1
    case("--out refuses to overwrite", script, [good, "--base-url", url, "--out", out], 2,
         has=["already exists"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
