#!/usr/bin/env python3
"""Run label-claim-check's script on small made-up copy and approved-claims files and compare each exit code.

  label_claim_check_cases.py <path to packs/pharma> <parent folder>

A NEW folder <parent>/pharma-label-claim-check/ is made (the run refuses if it exists) and filled with copy and
approved files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also
require text in the output, or forbid it, and the last line has to be a RESULT or blocked line that fits the
exit code. The last line printed is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong.
The product "Zorvelin" and every claim are made up. No network.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}

APPROVED = [
    ("C1", "claim", "Zorvelin is a once-daily tablet."),
    ("C2", "claim", "In clinical studies 65% of adults saw clear or almost clear skin at week 16."),
    ("C3", "claim", "Zorvelin reduced itch within 2 weeks for most adults in clinical studies."),
    ("C4", "claim", "Zorvelin is the only once-daily tablet of its kind for plaque psoriasis."),
    ("I1", "indication", "moderate to severe plaque psoriasis in adults"),
    ("S1", "safety", "Zorvelin can cause serious infections."),
    ("S2", "safety", "Tell your doctor if you have liver problems before taking Zorvelin."),
]
ISI = "\n## Important Safety Information\n\nZorvelin can cause serious infections. " \
      "Tell your doctor if you have liver problems before taking Zorvelin.\n"


def write_approved(path, rows=APPROVED):
    lines = ["id,type,text"] + [f'{i},{t},"{x}"' for i, t, x in rows]
    path.write_text("\n".join(lines) + "\n")
    return path


def write_copy(path, body, isi=True):
    path.write_text("# Zorvelin\n\n" + body + "\n" + (ISI if isi else ""))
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
    script = (args.pack / "skills" / "label-claim-check" / "scripts" / "label_claim_check.py").resolve()
    work = args.parent / "pharma-label-claim-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)
    appr = write_approved(work / "approved.csv")

    case("help", script, ["--help"], 0, has=["Exit codes", "fair balance"])

    f = write_copy(work / "clean.md", "Zorvelin is a once-daily tablet.\n\n"
                   "In clinical studies 65% of adults saw clear or almost clear skin at week 16.\n\nAsk your doctor.")
    case("approved wording passes", script, [f, "--approved", appr], 0,
         has=["RESULT pass", "2 of 2 safety"], lacks=["FAIL", "REVIEW"])

    f = write_copy(work / "paraphrase.md", "Zorvelin reduced itch within 2 weeks for most adults.")
    case("close paraphrase passes and is listed", script, [f, "--approved", appr], 0, has=["REVIEW", "C3"])

    f = write_copy(work / "reorder.md", "In clinical studies, Zorvelin reduced itch for most adults within 2 weeks.")
    case("reordered approved claim passes", script, [f, "--approved", appr], 0, lacks=["FAIL"])

    f = write_copy(work / "indication.md", "Zorvelin is for adults with moderate to severe plaque psoriasis.")
    case("approved indication passes", script, [f, "--approved", appr], 0, lacks=["FAIL"])

    f = write_copy(work / "number.md",
                   "In clinical studies 75% of adults saw clear or almost clear skin at week 16.")
    case("changed number fails", script, [f, "--approved", appr], 1, has=["number(s) 75", "C2"])

    f = write_copy(work / "superlative.md", "Zorvelin is the best once-daily tablet.")
    case("superlative not in the approved claim fails", script, [f, "--approved", appr], 1,
         has=['superlative "best"'])

    f = write_copy(work / "only-approved.md", "Zorvelin is the only once-daily tablet of its kind for plaque psoriasis.")
    case("superlative in the approved claim passes", script, [f, "--approved", appr], 0, lacks=["FAIL"])

    f = write_copy(work / "unapproved.md", "Zorvelin works twice as fast as other psoriasis pills.")
    case("claim with no approved match fails", script, [f, "--approved", appr], 1, has=["unapproved claim"])

    f = write_copy(work / "wrong-ind.md", "Zorvelin also treats psoriatic arthritis.")
    case("unapproved indication fails", script, [f, "--approved", appr], 1,
         has=['unapproved indication "psoriatic arthritis"'])

    f = write_copy(work / "extra-ind.md", "Zorvelin treats plaque psoriasis and eczema.")
    case("extra condition word fails", script, [f, "--approved", appr], 1, has=["eczema"])

    f = write_copy(work / "broad-ind.md", "Zorvelin is approved for adults with psoriasis.")
    case("broadened indication fails", script, [f, "--approved", appr], 1, has=["broader", "plaque"])

    f = write_copy(work / "negation.md", "Zorvelin is not a once-daily tablet.")
    case("flipped negation fails", script, [f, "--approved", appr], 1, has=["negation", "C1"])

    f = write_copy(work / "added-word.md", "Zorvelin reduced itch within 2 weeks for all adults.")
    case("paraphrase lists the added words", script, [f, "--approved", appr], 0,
         has=["REVIEW", "words not in C3: all"])

    f = write_copy(work / "no-isi.md", "Zorvelin is a once-daily tablet.", isi=False)
    case("missing fair balance fails", script, [f, "--approved", appr], 1, has=["S1 missing", "S2 missing"])

    f = write_copy(work / "half-isi.md", "Zorvelin is a once-daily tablet.\n\n"
                   "## Important Safety Information\n\nZorvelin can cause serious infections.", isi=False)
    case("one safety statement missing fails", script, [f, "--approved", appr], 1,
         has=["S2 missing"], lacks=["S1 missing"])

    f = write_copy(work / "isi-claimlike.md", "Zorvelin is a once-daily tablet.\n\n## Important Safety Information\n\n"
                   "Zorvelin can cause serious infections. Tell your doctor if you have liver problems before "
                   "taking Zorvelin. Stop treatment if 2 or more symptoms of infection start.", isi=False)
    case("sentences under the safety heading are not claims", script, [f, "--approved", appr], 0,
         lacks=["unapproved claim"])

    nosafe = write_approved(work / "no-safety.csv", [r for r in APPROVED if r[1] != "safety"])
    f = write_copy(work / "plain.md", "Zorvelin reduced itch within 2 weeks for most adults in clinical studies.",
                   isi=False)
    case("no safety rows is not verified", script, [f, "--approved", nosafe], 2, has=["fair balance", "NOT VERIFIED"])

    noind = write_approved(work / "no-ind.csv", [r for r in APPROVED if r[1] != "indication"])
    f = write_copy(work / "ind2.md", "Zorvelin is for adults with moderate to severe plaque psoriasis.")
    case("indication with no indication rows is not verified", script, [f, "--approved", noind], 2,
         has=["no indication rows"])

    f = write_copy(work / "both.md", "Zorvelin is the safest pill.", isi=False)
    case("fail wins over not verified", script, [f, "--approved", nosafe], 1, has=["RESULT fail", "not verified"])

    f = write_copy(work / "noclaims.md", "Ask your doctor.\n\nVisit example.com to learn more.", isi=False)
    case("no claim sentences passes with reason", script, [f, "--approved", appr], 0,
         has=["no claim sentences", "not needed"])

    h = work / "page.html"
    h.write_text("<html><body><h1>Zorvelin</h1><p>Zorvelin is a once-daily tablet.</p>"
                 "<p>Zorvelin is the strongest pill ever.</p><h2>Important Safety Information</h2>"
                 "<p>Zorvelin can cause serious infections.</p><p>Tell your doctor if you have liver problems "
                 "before taking Zorvelin.</p><script>var best = 1;</script></body></html>")
    case("html copy is read", script, [h, "--approved", appr], 1, has=['superlative "strongest"'],
         lacks=["var best"])

    j = work / "approved.json"
    j.write_text(json.dumps([{"id": i, "type": t, "text": x} for i, t, x in APPROVED]))
    f = write_copy(work / "json.md", "Zorvelin is a once-daily tablet.")
    case("json approved file is read", script, [f, "--approved", j], 0)

    rep = work / "report.json"
    f = write_copy(work / "rep.md", "Zorvelin is the best once-daily tablet.")
    case("report written to a new file", script, [f, "--approved", appr, "--report", rep], 1, has=["report:"])
    ok = rep.exists() and json.loads(rep.read_text()).get("fails")
    RESULTS["run"] += 1
    if not ok:
        RESULTS["wrong"] += 1
        print("BAD report file has the fails")
    else:
        print("ok  report file has the fails")
    case("report refuses to overwrite", script, [f, "--approved", appr, "--report", rep], 2, has=["exists"])

    strict = work / "strict-rules.json"
    rules = json.loads((args.pack / "skills" / "label-claim-check" / "references" / "claim-rules.json").read_text())
    rules["paraphrase_threshold"]["value"] = "0.95"
    strict.write_text(json.dumps(rules))
    f = write_copy(work / "para2.md", "Zorvelin reduced itch within 2 weeks for most adults.")
    case("stricter rules file fails the paraphrase", script, [f, "--approved", appr, "--rules", strict], 1,
         has=["unapproved claim", "needs 0.95"])

    case("missing copy is blocked", script, [work / "nope.md", "--approved", appr], 2, has=["does not exist"])
    case("missing approved file is blocked", script, [f, "--approved", work / "nope.csv"], 2, has=["does not exist"])
    noclaims = write_approved(work / "only-safety.csv", [r for r in APPROVED if r[1] == "safety"])
    case("no approved claims is blocked", script, [f, "--approved", noclaims], 2, has=["no approved claims"])
    badtype = work / "bad-type.csv"
    badtype.write_text('id,type,text\nC1,slogan,"Zorvelin is a once-daily tablet."\n')
    case("unknown row type is blocked", script, [f, "--approved", badtype], 2, has=["slogan"])
    notext = work / "no-text.csv"
    notext.write_text("id,kind,words\nC1,claim,x\n")
    case("approved file with no text column is blocked", script, [f, "--approved", notext], 2, has=["no text column"])
    empty = work / "empty.md"
    empty.write_text("\n\n")
    case("empty copy is blocked", script, [empty, "--approved", appr], 2, has=["no text found"])
    badrules = work / "bad-rules.json"
    badrules.write_text("{}")
    case("rules file without values is blocked", script, [f, "--approved", appr, "--rules", badrules], 2,
         has=["rules file lacks"])

    before = appr.read_text()
    case("input left unchanged after a run", script, [f, "--approved", appr], 0)
    RESULTS["run"] += 1
    if appr.read_text() != before:
        RESULTS["wrong"] += 1
        print("BAD approved file changed")
    else:
        print("ok  approved file unchanged")

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
