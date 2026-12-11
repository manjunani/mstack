#!/usr/bin/env python3
"""Made-up payment webhook handler for a test: POST /webhook on 127.0.0.1:8766, writes state.json here.

  python3 handler.py            start it (Ctrl-C stops it)

Signature header Webhook-Signature: t=<unix>,v1=<hex HMAC-SHA256 of "<t>.<body>">, secret in test-secret.txt.
"""
import hashlib
import hmac
import http.server
import json
import pathlib
import time

HERE = pathlib.Path(__file__).resolve().parent
SECRET = (HERE / "test-secret.txt").read_text().strip().encode()
STATE = HERE / "state.json"
state = {"objects": {}, "processed": {}}


def signature_ok(body, value):
    parts = dict(p.split("=", 1) for p in value.split(",") if "=" in p)
    mac = hmac.new(SECRET, f"{parts.get('t', '')}.".encode() + body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(mac, parts.get("v1", "")), int(parts.get("t", "0") or 0)


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code):
        self.send_response(code)
        self.end_headers()
        self.wfile.write(b"{}")

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        ev = json.loads(body)
        value = self.headers.get("Webhook-Signature")
        if value is None:
            return self.reply(401)
        ok, ts = signature_ok(body, value)
        if not ok or abs(time.time() - ts) > 300:
            return self.reply(401)
        obj = ev["data"]["object"]
        state["processed"][ev["id"]] = state["processed"].get(ev["id"], 0) + 1
        state["objects"][obj["id"]] = {"status": obj["status"], "sequence": ev["sequence"]}
        STATE.write_text(json.dumps(state, indent=1))
        self.reply(200)


if __name__ == "__main__":
    print("listening on http://127.0.0.1:8766/webhook")
    http.server.HTTPServer(("127.0.0.1", 8766), Handler).serve_forever()
