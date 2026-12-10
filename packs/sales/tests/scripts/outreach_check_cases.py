#!/usr/bin/env python3
"""Run the outreach-check skill's script on small made-up drafts and compare each exit code with the expected one.

  outreach_check_cases.py <path to packs/sales> <parent folder>

A NEW folder <parent>/sales-outreach-check/ is made (the run refuses if it exists) and filled with drafts,
recipient lists and schedules built here. Each case prints one line: ok or BAD, the label, the exit code and the
expected one. A case can also require text in the output, or forbid it, and the last line must be a RESULT or
blocked line that fits the exit code. The script exits 1 when any case is wrong. Nothing outside <parent> is
written. No network; nothing is sent. Every name, address and link is made up (example.com, example.org).
"""
import argparse
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


def case(label, script, argv, want, has=(), lacks=()):
    RESULTS["run"] += 1
    proc = subprocess.run([sys.executable, str(script), *argv], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    last = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    problems = []
    if proc.returncode != want:
        problems.append(f"exit {proc.returncode}, expected {want}")
    if argv != ["--help"]:
        if want == 0 and not last.startswith("RESULT pass"):
            problems.append(f"last line '{last}'")
        if want == 1 and not last.startswith("RESULT fail"):
            problems.append(f"last line '{last}'")
        if want == 2 and not (last.startswith("RESULT not verified") or last.startswith("blocked:")):
            problems.append(f"last line '{last}'")
    for text in has:
        if text not in out:
            problems.append(f"missing '{text}'")
    for text in lacks:
        if text in out:
            problems.append(f"should not contain '{text}'")
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD {label}: " + "; ".join(problems))
        print("    " + "\n    ".join(out.splitlines()[-14:]))
    else:
        print(f"ok  {label}: exit {proc.returncode}")


FOOT = "Example Labs, 12 Example Road, Pune 411001\nNot interested? Unsubscribe: {{unsubscribe_url}}\n"

GOOD = """---
subject: Quick question about {{company}}
from: Asha Rao <asha@example.com>
---
Hi {{first_name}},

I read [your post on onboarding](https://www.example.com/blog/onboarding). We help teams like {{company}} cut setup time.

Worth a 15 minute call? [Book a time](https://cal.example.com/asha)

Asha
""" + FOOT


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return str(path)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pack")
    ap.add_argument("parent")
    args = ap.parse_args()
    script = pathlib.Path(args.pack).resolve() / "skills/outreach-check/scripts/outreach_check.py"
    root = pathlib.Path(args.parent).resolve() / "sales-outreach-check"
    if root.exists():
        print(f"refusing: {root} exists; give a new parent folder")
        return 2
    root.mkdir(parents=True)
    w = lambda name, text: write(root / name, text)  # noqa: E731

    good = w("good.md", GOOD)
    recips = w("recipients.csv", "first_name,company,email\nRavi,Acme Tools,ravi@example.org\nMeera,Globex,meera@example.org\n")
    gap = w("gap.csv", "first_name,company,email\nRavi,Acme Tools,ravi@example.org\n,Globex,meera@example.org\nLi,,li@example.org\n")
    nocol = w("nocol.csv", "first_name,email\nRavi,ravi@example.org\n")
    empty_merge = w("empty.csv", "first_name,company\n")

    case("help", script, ["--help"], 0, has=["Exit codes"])
    case("good draft filled for every recipient", script, [good, "--merge", recips], 0,
         has=["every placeholder filled for all 2 recipients", "renders as: Quick question about Acme Tools",
              "cal.example.com"])
    case("good draft without merge file: placeholders unfilled", script, [good], 1,
         has=["unfilled placeholder(s): {{company}}, {{first_name}}"])
    case("empty merge values named by line", script, [good, "--merge", gap], 1,
         has=["{{first_name}} is empty for 1 recipient(s): merge file line(s) 3",
              "{{company}} is empty for 1 recipient(s): merge file line(s) 4"])
    case("placeholder with no merge column", script, [good, "--merge", nocol], 1,
         has=["placeholder(s) with no column in the merge file: {{company}}"])
    case("empty merge file is blocked", script, [good, "--merge", empty_merge], 2, has=["no recipient rows"])

    styles = w("styles.md", "Subject: Hello [First Name]\n\nHi {name}, I work with <COMPANY> and %CITY% teams.\n"
               "Pricing: TODO\n\n" + FOOT)
    case("every placeholder style and TODO caught", script, [styles], 1,
         has=["[First Name]", "{name}", "<COMPANY>", "%CITY%", "unfinished marker(s) in the text: TODO"])

    html_ok = w("html.html", "Subject: A note on reporting\n\n<p>Hi Ravi,</p><p>See <a href=\"https://www.example.com/r\">"
                "example.com/r</a> and [the guide](https://docs.example.com/g).</p>"
                "<p>Example Labs, 12 Example Road, Pune 411001</p><p><a href=\"https://example.com/u\">Unsubscribe</a></p>\n")
    case("html tags and markdown links are not placeholders; same-site link text passes", script, [html_ok], 0,
         lacks=["unfilled placeholder(s)", "goes to"])

    nosub = w("nosubject.md", "Hi Ravi,\n\nA short note.\n\n" + FOOT.replace("{{unsubscribe_url}}", "https://example.com/u"))
    case("missing subject fails", script, [nosub], 1, has=["no subject line"])
    longsub = w("longsub.md", "Subject: " + "A very long subject line about our new reporting features " * 2
                + "\n\nHi Ravi,\n\n" + FOOT.replace("{{unsubscribe_url}}", "https://example.com/u"))
    case("long subject only warns", script, [longsub], 0, has=["WARN subject is", "RESULT pass with 1 warning"])

    nounsub = w("nounsub.md", "Subject: Hello\n\nHi Ravi,\n\nExample Labs, 12 Example Road, Pune 411001\n")
    case("no unsubscribe fails", script, [nounsub], 1, has=["no unsubscribe link or opt-out line"])
    footer = w("footer.txt", "Example Labs, 12 Example Road, Pune 411001\nTo opt out, reply STOP.\n")
    bare = w("bare.md", "Subject: Hello\n\nHi Ravi,\n\nA short note.\n")
    case("footer supplies unsubscribe and address", script, [bare, "--footer", footer], 0, has=["sender postal address present"])
    case("missing footer file is blocked", script, [bare, "--footer", str(root / "nope.txt")], 2, has=["cannot read --footer"])

    noaddr = w("noaddr.md", "Subject: Hello\n\nHi Ravi,\n\nAsha\nUnsubscribe: https://example.com/u\n")
    case("no postal address fails", script, [noaddr], 1, has=["no postal address for the sender"])
    case("--address found passes", script, [w("addr.md", "Subject: Hello\n\nHi,\n\nExample Labs, Plot 7, Hinjewadi Phase 2\n"
                                                    "Unsubscribe: https://example.com/u\n"),
                                            "--address", "Plot 7, Hinjewadi Phase 2"], 0)
    case("--address not in the text fails", script, [noaddr, "--address", "Plot 7, Hinjewadi Phase 2"], 1,
         has=["looked for 'Plot 7, Hinjewadi Phase 2'"])

    mismatch = w("mismatch.html", "Subject: Your invoice\n\n<p>Pay at <a href=\"https://pay.example.net/x\">www.example.com/pay</a>"
                 "</p><p>Example Labs, 12 Example Road, Pune 411001</p><p>Unsubscribe: https://example.com/u</p>\n")
    case("link text showing another domain fails", script, [mismatch], 1,
         has=["link text shows example.com but goes to pay.example.net"])
    http = w("http.md", "Subject: Hello\n\nSee http://example.com/old for details.\n\n"
             + FOOT.replace("{{unsubscribe_url}}", "https://example.com/u"))
    case("http link warns", script, [http], 0, has=["link is not https: http://example.com/old"])
    spam = w("spam.md", "Subject: Act now, limited time\n\nHi Ravi, this is guaranteed!!!\n\n"
             + FOOT.replace("{{unsubscribe_url}}", "https://example.com/u"))
    case("spam phrases warn only", script, [spam], 0, has=["spam-trigger phrase(s)", "'act now'", "'guaranteed'"])

    esp = w("esp.md", "Subject: Hello *|FNAME|*\n\nHi,\n\nNote.\n\n*|LIST:ADDRESS|*\n*|UNSUB|*\n")
    case("sending tool tags count as unsubscribe and address", script, [esp], 0,
         has=["unsubscribe or opt-out present", "sender postal address present"])

    eml = w("mail.eml", "From: Asha <asha@example.com>\nTo: ravi@example.org\nSubject: Following up\n"
            "Content-Type: text/plain; charset=utf-8\n\nHi Ravi,\n\nFollowing up on my note.\n\n"
            "Example Labs, 12 Example Road, Pune 411001\nUnsubscribe: https://example.com/u\n")
    case(".eml draft is read", script, [eml], 0, has=["subject present"])

    folder = root / "drafts"
    write(folder / "one.md", "Subject: One\n\nHi.\n\n" + FOOT.replace("{{unsubscribe_url}}", "https://example.com/u"))
    write(folder / "two.md", "Subject: Two\n\nHi [First Name].\n\n" + FOOT.replace("{{unsubscribe_url}}", "https://example.com/u"))
    case("folder: the bad draft is named", script, [str(folder)], 1, has=["== two.md", "[First Name]", "2 email(s)"])

    mixed = root / "mixed"
    write(mixed / "one.md", "Subject: One\n\nHi.\n\n" + FOOT.replace("{{unsubscribe_url}}", "https://example.com/u"))
    write(mixed / "broken.csv", "a,b\n1,2\n")
    case("unreadable sequence beside a good draft: not verified", script, [str(mixed)], 2,
         has=["broken.csv could not be read", "needs subject and body columns"])

    seq = w("sequence.csv", "step,day,subject,body\n1,0,Hi {{first_name}},\"Hello {{first_name}}.\\n\\n"
            "Example Labs, 12 Example Road, Pune 411001\\nUnsubscribe: {{unsubscribe_url}}\"\n"
            "2,3,Following up,\"Just checking in.\\n\\nExample Labs, 12 Example Road, Pune 411001\\n"
            "Unsubscribe: {{unsubscribe_url}}\"\n")
    many = w("many.csv", "first_name,email\n" + "".join(f"Lead{i},lead{i}@example.org\n" for i in range(60)))
    case("sequence over the daily limit fails by date", script,
         [seq, "--merge", many, "--start", "2026-12-14", "--daily-limit", "50"], 1,
         has=["2026-12-14: 60 over the limit", "2026-12-17: 60 over the limit"])
    case("sequence within the daily limit passes", script,
         [seq, "--merge", many, "--start", "2026-12-14", "--daily-limit", "100"], 0, has=["2026-12-14: 60"])
    case("sequence without start date counts by day", script, [seq, "--merge", many, "--daily-limit", "100"], 0,
         has=["day 0: 60", "day 3: 60"])
    case("daily limit with nothing to count is not verified", script, [good, "--merge", recips, "--daily-limit", "50"], 2,
         has=["nothing to count"])

    sched = w("sched.csv", "date,count\n2026-12-14,40\n2026-12-14,30\n2026-12-15,20\n")
    case("schedule over the limit fails", script, [esp, "--schedule", sched, "--daily-limit", "50"], 1,
         has=["2026-12-14: 70 over the limit", "2026-12-15: 20"])
    case("schedule without a limit is blocked", script, [esp, "--schedule", sched], 2, has=["needs --daily-limit"])
    badsched = w("badsched.csv", "when,n\n2026-12-14,4\n")
    case("schedule without date and count columns is blocked", script, [esp, "--schedule", badsched, "--daily-limit", "5"], 2,
         has=["needs date and count columns"])

    case("missing path is blocked", script, [str(root / "nothing.md")], 2, has=["does not exist"])
    (root / "emptydir").mkdir()
    case("folder with no drafts is blocked", script, [str(root / "emptydir")], 2, has=["no email drafts found"])

    print(f"\n{RESULTS['run']} cases, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
