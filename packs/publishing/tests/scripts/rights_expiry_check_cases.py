#!/usr/bin/env python3
"""Run rights-expiry-check's script on small made-up rights lists and compare each exit code with the expected one.

  rights_expiry_check_cases.py <path to packs/publishing> <parent folder>

A NEW folder <parent>/publishing-rights-expiry-check/ is made (the run refuses if it exists) and filled with rights
and usage CSV files built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also
require text in the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit
code. The script exits 1 when any case is wrong. All titles and companies are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
HEAD = ["licence_id", "asset", "licensee", "territory", "media", "start", "end", "exclusive", "status"]
UHEAD = ["asset", "territory", "media", "date"]
ASOF = ["--as-of", "2026-12-10"]


def grant(lid, asset, licensee="Example Press Ltd", territory="GB", media="print", start="2025-01-01",
          end="2028-12-31", exclusive="no", status="live"):
    return dict(licence_id=lid, asset=asset, licensee=licensee, territory=territory, media=media, start=start,
                end=end, exclusive=exclusive, status=status)


def use(asset, territory="GB", media="print", date="2026-12-10"):
    return dict(asset=asset, territory=territory, media=media, date=date)


def write_csv(path, rows, head):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=head, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path


def pair(work, name, grants, uses=None, head=HEAD, uhead=UHEAD):
    r = write_csv(work / f"{name}-rights.csv", grants, head)
    if uses is None:
        return [r]
    u = write_csv(work / f"{name}-usage.csv", uses, uhead)
    return [r, "--usage", u]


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
    script = (args.pack / "skills" / "rights-expiry-check" / "scripts" / "rights_expiry_check.py").resolve()
    work = args.parent / "publishing-rights-expiry-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes", "Not legal advice"])

    clean = [grant("L-1", "Winter Ledger"), grant("L-2", "Glass Harbour", territory="WORLD", media="audio",
                                                  exclusive="yes", licensee="Example Audio Co")]
    uses = [use("Winter Ledger"), use("Glass Harbour", territory="JP", media="audio")]
    case("clean list passes", script, pair(work, "clean", clean, uses) + ASOF, 0,
         has=["RESULT pass", "2 of 2"], lacks=["FAIL", "EXPIRING"])

    soon = [grant("L-3", "Lantern Keeper", end="2026-12-31")]
    a = pair(work, "soon", soon, [use("Lantern Keeper")])
    case("expiring is listed, still a pass", script, a + ASOF, 0, has=["EXPIRING Lantern Keeper", "in 21 day(s)"])
    case("expiring fails with --fail-on-expiring", script, a + ASOF + ["--fail-on-expiring"], 1,
         has=["FAIL Lantern Keeper"])
    case("short window leaves it out", script, a + ASOF + ["--days", "10"], 0, lacks=["EXPIRING"])
    case("end date on the window edge counts", script, a + ASOF + ["--days", "21"], 0, has=["EXPIRING"])

    old = [grant("L-4", "Salt Road Atlas", end="2026-10-31", status="live")]
    case("expired but marked live fails", script, pair(work, "expired", old, []) + ASOF, 1,
         has=["ended 2026-10-31", "still marked in use"])
    gone = [grant("L-5", "Salt Road Atlas", end="2026-10-31", status="withdrawn")]
    case("expired and withdrawn passes", script, pair(work, "withdrawn", gone, []) + ASOF, 0, lacks=["FAIL"])
    renewed = old + [grant("L-6", "Salt Road Atlas", start="2026-11-01", end="2029-10-31")]
    case("expired row covered by a renewal warns", script, pair(work, "renewed", renewed, []) + ASOF, 0,
         has=["WARN Salt Road Atlas", "covers it now"])

    clash = [grant("L-7", "Glass Harbour", territory="WORLD", media="audio", exclusive="yes",
                   licensee="Example Audio Co", end="2027-12-31"),
             grant("L-8", "Glass Harbour", territory="DE", media="audio", exclusive="yes",
                   licensee="Sample Sound GmbH", start="2026-06-01", end="2028-05-31")]
    case("two exclusive grants overlap fails", script, pair(work, "clash", clash, []) + ASOF, 1,
         has=["two exclusive grants overlap in DE", "from 2026-06-01 to 2027-12-31"])
    mixed = [clash[0], grant("L-9", "Glass Harbour", territory="FR", media="audio", exclusive="no",
                             licensee="Sample Sound GmbH")]
    case("exclusive and non-exclusive overlap fails", script, pair(work, "mixed", mixed, []) + ASOF, 1,
         has=["an exclusive grant and another grant"])
    apart = [clash[0], dict(clash[1], start="2028-01-01")]
    case("exclusive grants in different years pass", script, pair(work, "apart", apart, []) + ASOF, 0,
         lacks=["overlap"])
    other_media = [clash[0], dict(clash[1], media="print")]
    case("exclusive grants in different media pass", script, pair(work, "media", other_media, []) + ASOF, 0)
    same = [clash[0], dict(clash[1], licensee="Example Audio Co")]
    case("same licensee overlap only warns", script, pair(work, "same", same, []) + ASOF, 0,
         has=["same licensee"])

    gfile = work / "groups.json"
    gfile.write_text(json.dumps({"groups": {"DACH": {"value": ["DE", "AT", "CH"]}}}))
    grp = [grant("L-10", "Copper Kite", territory="DACH", exclusive="yes"),
           grant("L-11", "Copper Kite", territory="AT", exclusive="yes", licensee="Sample Books Inc")]
    g = pair(work, "groups", grp, [])
    case("group unknown without --groups passes", script, g + ASOF, 0)
    case("group expands with --groups and clashes", script, g + ASOF + ["--groups", gfile], 1,
         has=["overlap in AT"])

    lic = [grant("L-12", "Quiet Orchard", territory="US", media="ebook", end="2026-11-30")]
    uses = [use("Paper Moths"), use("Quiet Orchard", territory="US", media="ebook"),
            use("Quiet Orchard", territory="GB", media="ebook", date="2026-11-01"),
            use("Quiet Orchard", territory="US", media="audio", date="2026-11-01")]
    case("usage without and outside a licence fails", script, pair(work, "usage", lic, uses) + ASOF, 1,
         has=["Paper Moths: used", "no licence on the list", "ended 2026-11-30", "no grant covers territory GB",
              "no grant covers media audio"])
    case("no usage list is not verified", script, [work / "clean-rights.csv"] + ASOF, 2,
         has=["no --usage list given"])

    bad = [grant("L-13", "Morning Ferry", end="31/12/2027"), grant("L-14", "Morning Ferry", end="")]
    case("unreadable and empty end dates not verified", script, pair(work, "dates", bad, []) + ASOF, 2,
         has=["unreadable end date", "no end date"])
    perp = [grant("L-15", "Morning Ferry", end="perpetual")]
    case("perpetual end passes", script, pair(work, "perp", perp, [use("Morning Ferry", date="2040-01-01")]) + ASOF,
         0)
    excl = [grant("L-16", "Morning Ferry", territory="World excl. US")]
    case("territory exclusion is not verified", script, pair(work, "excl", excl, []) + ASOF, 2,
         has=["exclusion"])
    flag = [grant("L-17", "Morning Ferry", exclusive="maybe")]
    case("unknown exclusive flag is not verified", script, pair(work, "flag", flag, []) + ASOF, 2,
         has=["is not yes or no"])
    back = [grant("L-18", "Morning Ferry", start="2027-01-01", end="2026-01-01")]
    case("ends before it starts fails", script, pair(work, "back", back, []) + ASOF, 1, has=["before it starts"])

    head = [h for h in HEAD if h != "exclusive"]
    case("no exclusive column is not verified", script,
         pair(work, "noexcl", [grant("L-19", "Morning Ferry")], [], head) + ASOF, 2,
         has=["clashing exclusive grants are not checked"])

    odd = ["Ref", "Title", "Who", "Where", "Rights", "From", "Licence expiry", "Sole", "State"]
    rows = [dict(zip(odd, [grant("L-20", "Winter Ledger")[h] for h in HEAD]))]
    f = write_csv(work / "odd-rights.csv", rows, odd)
    case("no end column is blocked", script, [f, "--usage", work / "clean-usage.csv"] + ASOF, 2,
         has=["columns seen: Ref", "--map end="])
    case("--map names the column", script,
         [f, "--usage", work / "clean-usage.csv", "--map", "end=Licence expiry", "--map", "exclusive=Sole",
          "--map", "territory=Where"] + ASOF, 1, has=["Glass Harbour: used"])
    case("bad --map is blocked", script, [f, "--map", "expiry=Licence expiry"] + ASOF, 2,
         has=["not a canonical name"])
    case("missing file is blocked", script, [work / "nope.csv"] + ASOF, 2, has=["does not exist"])
    case("missing usage file is blocked", script, [work / "clean-rights.csv", "--usage", work / "nope.csv"] + ASOF, 2,
         has=["usage file"])
    empty = write_csv(work / "empty.csv", [], HEAD)
    case("header only is blocked", script, [empty] + ASOF, 2, has=["no rows"])
    case("bad --as-of is blocked", script, [work / "clean-rights.csv", "--as-of", "10/12/2026"], 2,
         has=["not YYYY-MM-DD"])

    watched = [work / "usage-rights.csv", work / "usage-usage.csv"]
    before = [p.read_bytes() for p in watched]
    case("inputs unchanged after a failing run", script,
         [watched[0], "--usage", watched[1]] + ASOF + ["--fail-on-expiring"], 1)
    if [p.read_bytes() for p in watched] != before:
        RESULTS["wrong"] += 1
        print("BAD input file changed")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
