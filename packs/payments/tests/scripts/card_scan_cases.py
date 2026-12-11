#!/usr/bin/env python3
"""Run card-data-scan's script on small made-up files and compare each exit code with the expected one.

  card_scan_cases.py <path to packs/payments> <parent folder>

A NEW folder <parent>/payments-card-data-scan/ is made (the run refuses if it exists) and filled with code, log and
data files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require
text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The
script exits 1 when any case is wrong.

Card numbers used are public provider test numbers only. Some of them are deliberately left out of the skill's
test-card list (4000000000000077, 5200828282828210, 378734493671000) so that they stand in for a leaked card.
All names are made up; emails use example.com and example.org. No network.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
LEAK_VISA = "4000000000000077"
LEAK_MC = "5200828282828210"
LEAK_AMEX = "378734493671000"


def luhn_digit(body):
    total = 0
    for i, ch in enumerate(reversed(body)):
        n = int(ch)
        if i % 2 == 0:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return str((10 - total % 10) % 10)


def put(path, text, mode="w"):
    path.parent.mkdir(parents=True, exist_ok=True)
    if mode == "wb":
        path.write_bytes(text)
    else:
        path.write_text(text)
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
    script = (args.pack / "skills" / "card-data-scan" / "scripts" / "card_scan.py").resolve()
    work = args.parent / "payments-card-data-scan"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    def d(name, files):
        """Make a folder with {relative path: text} and return it."""
        root = work / name
        for rel, text in files.items():
            put(root / rel, text, "wb" if isinstance(text, bytes) else "w")
        root.mkdir(parents=True, exist_ok=True)
        return root

    case("help", script, ["--help"], 0, has=["Exit codes", "PCI DSS v4.0.1"])

    clean = d("clean", {"app.py": "def total(a, b):\n    return a + b  # order 1001, qty 3\n",
                        "notes.txt": "call ana@example.com about invoice 20261201\n"})
    case("clean code passes", script, [clean], 0, has=["RESULT pass", "scanned: 2 text files"])

    f = d("pan-log", {"app.log": f"INFO charge card={LEAK_VISA} amount=10.00\n"})
    case("PAN in a log fails", script, [f], 1, has=["PAN Visa 400000******0077", "(log)"], lacks=[LEAK_VISA])

    f = d("pan-dashes", {"export.csv": "id,card\n1,4000-0000-0000-0077\n"})
    case("PAN with dashes fails", script, [f], 1, has=["400000******0077", "(data)"])

    f = d("pan-expiry", {"dump.txt": "card 4000 0000 0000 0077 12 29\n"})
    case("PAN followed by expiry digits still found", script, [f], 1, has=["400000******0077"])

    f = d("mc", {"payload.json": json.dumps({"pan": LEAK_MC}) + "\n"})
    case("Mastercard PAN fails", script, [f], 1, has=["PAN Mastercard 520082******8210"])

    f = d("amex", {"crm.py": f'CARD = "{LEAK_AMEX}"\n'})
    case("Amex 15-digit PAN fails", script, [f], 1, has=["American Express 378734*****1000"])

    f = d("not-luhn", {"ids.txt": "ref 4000000000000078\n"})
    case("Luhn-invalid number passes", script, [f], 0)

    body = "100000000000000"
    f = d("no-prefix", {"ts.log": f"event at {body + luhn_digit(body)}\n"})
    case("Luhn-valid number with unknown prefix passes", script, [f], 0)

    f = d("long-run", {"ids.txt": "trace 40000000000000770000123\n"})
    case("25-digit run is not a card", script, [f], 0)

    f = d("decimal", {"calc.py": "x = 0.4000000000000077\n"})
    case("digits after a decimal point are not a card", script, [f], 0)

    f = d("test-card", {"test_pay.py": 'CARD = "4242424242424242"\n'})
    case("known test card is listed, passes", script, [f], 0, has=["TEST", "424242******4242 is a known test card"])
    case("--fail-on-test fails the test card", script, [f, "--fail-on-test"], 1, has=["TEST card (--fail-on-test)"])

    f = d("masked", {"receipt.txt": "card 424242******4242 and **** **** **** 1234 and XXXX-XXXX-XXXX-0005\n"})
    case("masked numbers allowed", script, [f], 0, has=["masked numbers allowed: 3"])

    f = d("mask-open", {"ui.log": "showing 40000000****0077\n"})
    case("mask that shows 8 leading digits fails", script, [f], 1, has=["MASK shows first 8 and last 4"])

    f = d("cvv-json", {"req.json": '{"number": "tok_abc", "cvv": "123"}\n'})
    case("CVV value in JSON fails", script, [f], 1, has=["CVV value ***"], lacks=['"123"'])

    f = d("cvv-xml", {"req.xml": "<card><securityCode>4321</securityCode><cvc>987</cvc></card>\n"})
    case("CVV value in XML fails", script, [f], 1, has=["CVV value ***"])

    f = d("cvv-col", {"cards.csv": "id,name,CVV2\n1,Ana Example,123\n2,Ben Example,\n"})
    case("CVV column with digits fails", script, [f], 1, has=["column 'CVV2'"])

    f = d("cvc-check", {"charge.json": '{"cvc_check": "pass", "security_code_result": "M"}\n'})
    case("cvc_check result is not a CVV", script, [f], 0)

    f = d("cvv-log", {"pay.js": "console.log('paying', form.cvc);\n"})
    case("CVV written to a log fails", script, [f], 1, has=["CVV logged"])

    f = d("cvv-read", {"pay.py": "cvv = request.form['cvv']\nclient.charge(token, cvv=cvv)\n"})
    case("CVV read and passed on, not logged, passes", script, [f], 0)

    f = d("cvv-sql", {"schema.sql": "CREATE TABLE cards (\n  id INT,\n  cvv VARCHAR(4)\n);\n"})
    case("CVV column in a SQL schema fails", script, [f], 1, has=["CVV stored"])

    f = d("cvv-orm", {"models.py": "class Card(Base):\n    card_cvv = Column(String(4))\n"})
    case("CVV column in an ORM model fails", script, [f], 1, has=["CVV stored"])

    f = d("cvv-test", {"fixtures.py": 'CARD = {"number": "4242424242424242", "cvc": "123"}\n'})
    case("CVV beside test cards only is listed as TEST", script, [f], 0, has=["beside test cards only"])
    case("--fail-on-test fails that CVV too", script, [f, "--fail-on-test"], 1, has=["CVV value ***"])

    f = d("pdf", {"ok.py": "x = 1\n", "statement.pdf": b"%PDF-1.4 fake"})
    case("PDF is not verified", script, [f], 2, has=["NOT VERIFIED", "statement.pdf"])

    f = d("nul", {"dump.bin": b"abc\x00\x01" + LEAK_VISA.encode()})
    case("binary file is not verified", script, [f], 2, has=["NUL bytes"])

    f = d("big", {"big.log": "x" * 5000 + "\n"})
    case("file over --max-bytes is not verified", script, [f, "--max-bytes", "1000"], 2, has=["over --max-bytes"])

    f = d("pdf-and-pan", {"a.log": f"card={LEAK_VISA}\n", "b.pdf": b"%PDF"})
    case("a fail outranks not verified", script, [f], 1, has=["NOT VERIFIED", "PAN Visa"])

    f = d("images", {"logo.png": b"\x89PNG\x00\x00", "app.py": "x = 1\n"})
    case("images are skipped, not unverified", script, [f], 0, has=["skipped by type"])

    f = d("vendored", {"node_modules/lib/x.js": f"var c='{LEAK_VISA}'\n", "app.js": "let a = 1;\n"})
    case("node_modules is skipped", script, [f], 0)

    f = d("excl", {"seed/data.sql": f"INSERT INTO t VALUES ('{LEAK_VISA}');\n", "app.py": "x = 1\n"})
    case("--exclude skips a path and says so", script, [f, "--exclude", "*/seed/*"], 0, has=["excluded by --exclude: 1"])

    case("missing path is blocked", script, [work / "nope"], 2, has=["does not exist"])
    empty = d("empty", {})
    case("empty folder is blocked", script, [empty], 2, has=["blocked: no text files"])

    report = work / "reports" / "scan.json"
    f = d("report", {"app.log": f"card={LEAK_VISA}\n"})
    case("--out writes a new report", script, [f, "--out", report], 1, has=["report written"])
    ok = report.exists() and LEAK_VISA not in report.read_text() and json.loads(report.read_text())["fail"]
    RESULTS["run"] += 1
    if ok:
        print("ok  report holds the finding and no full card number")
    else:
        RESULTS["wrong"] += 1
        print("BAD report missing, empty or holds a full card number")
    case("--out refuses to overwrite", script, [f, "--out", report], 2, has=["already exists"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
