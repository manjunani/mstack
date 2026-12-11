#!/usr/bin/env python3
"""A tiny made-up test store for trying a checkout flow locally. Data lives in memory only.

  python3 store.py --port 8765
"""
import argparse
import json
import re
from decimal import Decimal, ROUND_HALF_UP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

CATALOG = {"TEE-1": Decimal("19.99"), "MUG-2": Decimal("8.50")}
TAX = Decimal("0.10")
SHIPPING = Decimal("5.00")
CARTS, ORDERS = {}, {}


def q(d):
    return d.quantize(Decimal("0.01"), ROUND_HALF_UP)


def order_totals(lines):
    subtotal = sum((Decimal(l["line_total"]) for l in lines), Decimal("0"))
    tax = q(subtotal * TAX)
    total = subtotal + tax
    return subtotal, tax, total


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def reply(self, code, doc):
        body = json.dumps(doc).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get("Content-Length") or 0)
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        m = re.fullmatch(r"/orders/(\w+)", self.path)
        if m and m.group(1) in ORDERS:
            return self.reply(200, ORDERS[m.group(1)])
        self.reply(404, {"error": "not found"})

    def do_POST(self):
        data = self.body()
        if self.path == "/cart":
            cid = f"c{len(CARTS) + 1}"
            CARTS[cid] = []
            return self.reply(201, {"cart_id": cid})
        m = re.fullmatch(r"/cart/(\w+)/items", self.path)
        if m and m.group(1) in CARTS:
            sku, qty = data.get("sku"), int(data.get("qty", 1))
            if sku not in CATALOG:
                return self.reply(422, {"error": "unknown sku"})
            CARTS[m.group(1)].append({"sku": sku, "qty": qty, "unit_price": str(CATALOG[sku]),
                                      "line_total": str(q(CATALOG[sku] * qty))})
            return self.reply(201, {"cart_id": m.group(1), "lines": CARTS[m.group(1)]})
        m = re.fullmatch(r"/cart/(\w+)/checkout", self.path)
        if m and m.group(1) in CARTS:
            if not data.get("card"):
                return self.reply(402, {"error": "payment required"})
            lines = CARTS[m.group(1)]
            subtotal, tax, total = order_totals(lines)
            oid = f"o{len(ORDERS) + 1}"
            ORDERS[oid] = {"order_id": oid, "status": "paid", "lines": lines, "subtotal": str(subtotal),
                           "shipping": str(SHIPPING), "tax": str(tax), "total": str(total),
                           "refunded_total": "0.00"}
            return self.reply(201, ORDERS[oid])
        m = re.fullmatch(r"/orders/(\w+)/refunds", self.path)
        if m and m.group(1) in ORDERS:
            order = ORDERS[m.group(1)]
            amount = Decimal(str(data.get("amount", order["total"])))
            done = Decimal(order["refunded_total"]) + amount
            if done > Decimal(order["total"]):
                return self.reply(422, {"error": "refund larger than the order"})
            order["refunded_total"] = str(q(done))
            order["status"] = "refunded" if done == Decimal(order["total"]) else "partially_refunded"
            return self.reply(201, {"refund_id": f"r-{m.group(1)}", "amount": str(q(amount))})
        self.reply(404, {"error": "not found"})


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    print(f"test store on http://127.0.0.1:{a.port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", a.port), Handler).serve_forever()
