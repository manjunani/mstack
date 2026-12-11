#!/usr/bin/env python3
"""Run metadata-id-check's script on small made-up catalog files and compare each exit code with the expected one.

  metadata_id_check_cases.py <path to packs/publishing> <parent folder>

A NEW folder <parent>/publishing-metadata-id-check/ is made (the run refuses if it exists) and filled with CSV, TSV
and JSON catalogs built here, with check digits worked out by this file independently of the script. Each case
prints one line: ok or BAD, the label, the exit code and the expected one. A case can also require text in the
output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The run ends
with "<n> checks, <w> wrong" and exits 1 when any case is wrong. Titles and identifiers are made up. No network.
"""
import argparse
import csv
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


def isbn13(first12):
    s = sum(int(c) * (1 if i % 2 == 0 else 3) for i, c in enumerate(first12))
    return first12 + str((10 - s % 10) % 10)


def isbn10(first9):
    s = sum(int(c) * (10 - i) for i, c in enumerate(first9))
    v = (11 - s % 11) % 11
    return first9 + ("X" if v == 10 else str(v))


def issn(first7):
    s = sum(int(c) * (8 - i) for i, c in enumerate(first7))
    v = (11 - s % 11) % 11
    return first7 + ("X" if v == 10 else str(v))


def wrong_last(code):
    return code[:-1] + ("1" if code[-1] != "1" else "2")


def write_csv(path, head, rows, delim=","):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh, delimiter=delim)
        w.writerow(head)
        w.writerows(rows)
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
    script = (args.pack / "skills" / "metadata-id-check" / "scripts" / "metadata_id_check.py").resolve()
    work = args.parent / "publishing-metadata-id-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    a, b, c = isbn13("978180000101"), isbn13("978180000102"), isbn13("979100000103")
    a10 = isbn10("180000101")
    assert isbn13("978" + a10[:9]) == a

    case("help", script, ["--help"], 0, has=["Exit codes", "ISRC"])

    books_head = ["title", "format", "isbn13", "isbn10"]
    f = write_csv(work / "clean-books.csv", books_head, [
        ["The Tide Clock", "hardback", a, a10],
        ["The Tide Clock", "paperback", b, ""],
        ["Salt Roads", "ebook", c, ""]])
    case("clean books pass", script, [f], 0, has=["RESULT pass", "3 distinct"])

    f = write_csv(work / "hyphens.csv", ["title", "isbn"], [
        ["Hyphen Book", f"ISBN {a[:3]}-{a[3]}-{a[4:9]}-{a[9:12]}-{a[12]}"],
        ["Ten Book", f"ISBN-10: {isbn10('180000201')[0]}-{isbn10('180000201')[1:]}"]])
    case("labels and hyphens are stripped", script, [f], 0, has=["RESULT pass"])

    f = write_csv(work / "bad13.csv", ["title", "isbn"], [["Bad Digit", wrong_last(a)]])
    case("ISBN-13 check digit fails", script, [f], 1, has=["check digit is", f"expected {a[-1]}"])

    f = write_csv(work / "bad10.csv", ["title", "isbn"], [["Bad Ten", wrong_last(a10)]])
    case("ISBN-10 check digit fails", script, [f], 1, has=["check digit is", f"expected {a10[-1]}"])

    xten = next(isbn10(f"18000{n:04d}") for n in range(1000) if isbn10(f"18000{n:04d}").endswith("X"))
    f = write_csv(work / "x10.csv", ["title", "isbn"], [["Ex Book", xten.lower()]])
    case("ISBN-10 ending in x passes", script, [f], 0)
    f = write_csv(work / "xmid.csv", ["title", "isbn"], [["Ex Mid", "18000X0012"]])
    case("X inside an ISBN-10 fails", script, [f], 1, has=["only allowed as the last"])

    ismn = isbn13("979000000001")
    f = write_csv(work / "ismn.csv", ["title", "isbn"], [["Score", ismn], ["Mag", isbn13("977290000100")]])
    case("ISMN and ISSN barcodes are not ISBNs", script, [f], 1, has=["ISMN", "ISSN barcode"])
    f = write_csv(work / "prefix.csv", ["title", "isbn"], [["Odd", isbn13("501234567890")]])
    case("wrong ISBN-13 prefix fails", script, [f], 1, has=["starts 501"])

    f = write_csv(work / "nine.csv", ["title", "isbn"], [["Zero Lost", isbn10("012345678")[1:]]])
    case("9-digit ISBN fails with leading-zero hint", script, [f], 1, has=["dropped a leading zero", "would be a valid"])

    f = write_csv(work / "reuse.csv", books_head, [["Salt Roads", "paperback", b, ""], ["Paper Moons", "paperback", b, ""]])
    case("ISBN reused across titles fails", script, [f], 1, has=["reused across 2 different titles", "Paper Moons"])
    f = write_csv(work / "reuse-1013.csv", books_head, [["Salt Roads", "paperback", "", a10], ["Paper Moons", "paperback", a, ""]])
    case("ISBN-10 on one title and its ISBN-13 on another fail", script, [f], 1, has=["reused across"])

    f = write_csv(work / "formats.csv", books_head, [["Lantern Street", "hardback", a, ""], ["lantern street ", "ebook", a, ""]])
    case("one ISBN on two formats fails", script, [f], 1, has=["2 formats", "each format needs its own ISBN"])

    f = write_csv(work / "dup.csv", books_head, [["Lantern Street", "hardback", a, ""], ["Lantern Street", "hardback", a, ""]])
    case("duplicate row fails", script, [f], 1, has=["listed 2 times", "a duplicate"])
    case("--allow-repeats turns the duplicate into info", script, [f, "--allow-repeats"], 0, has=["allowed by --allow-repeats"])

    f = write_csv(work / "mismatch.csv", books_head, [["Pair Book", "paperback", b, a10]])
    case("isbn10 and isbn13 on one row disagree", script, [f], 1, has=["they are not the same book"])
    f = write_csv(work / "979-10.csv", books_head, [["Nine Seven Nine", "paperback", c, a10]])
    case("979 ISBN-13 with an ISBN-10 beside it fails", script, [f], 1, has=["no ISBN-10"])

    f = write_csv(work / "print-ebook.csv", ["title", "print_isbn", "ebook_isbn"], [["Twin", a, a]])
    case("same ISBN in print and ebook columns fails", script, [f], 1, has=["print_isbn and ebook_isbn"])

    f = write_csv(work / "mangled.csv", ["title", "isbn"], [["Sheet Book", "9.78180000101E+12"], ["Float", a + ".0"]])
    case("spreadsheet numbers are not verified", script, [f], 2, has=["NOT VERIFIED", "export the column as text"])

    isrc_head = ["track_title", "release", "isrc"]
    f = write_csv(work / "tracks-ok.csv", isrc_head, [
        ["Northern Lights", "Harbour EP", "ZZ-EXA-26-00001"],
        ["Northern Lights", "Winter Sampler", "ZZEXA2600001"],
        ["Ember", "Harbour EP", "zz-exa-26-00002"]])
    case("ISRC on two releases of one title passes", script, [f], 0, has=["on 2 releases"])
    f = write_csv(work / "tracks-bad.csv", isrc_head, [
        ["Rope Swing", "Harbour EP", "ZZ-EXA-2A-00004"], ["Short", "Harbour EP", "ZZEXA26001"],
        ["Digits", "Harbour EP", "12EXA2600006"]])
    case("ISRC structure fails", script, [f], 1, has=["year '2A'", "12 (CC-XXX-YY-NNNNN)", "not 2 letters"])
    f = write_csv(work / "tracks-reuse.csv", isrc_head, [
        ["Glass Weather", "Harbour EP", "ZZEXA2600002"], ["Slow Tide", "Harbour EP", "ZZEXA2600002"]])
    case("ISRC reused across titles fails", script, [f], 1, has=["reused across 2 different titles"])
    f = write_csv(work / "tracks-dup.csv", isrc_head, [
        ["Glass Weather", "Harbour EP", "ZZEXA2600002"], ["Glass Weather", "Harbour EP", "ZZEXA2600002"]])
    case("ISRC duplicate on one release fails", script, [f], 1, has=["listed 2 times"])

    j1, j2 = issn("2900001"), issn("0900002")
    jhead = ["journal_title", "issue", "issn"]
    f = write_csv(work / "journals-ok.csv", jhead, [
        ["Coastal Notes", "1", f"{j1[:4]}-{j1[4:]}"], ["Coastal Notes", "2", f"ISSN {j1[:4]}-{j1[4:]}"],
        ["Field Letters", "12", j2]], delim="\t")
    f = f.rename(work / "journals-ok.tsv")
    case("ISSN issues of one serial pass (TSV)", script, [f], 0, has=["issues of a serial"])
    f = write_csv(work / "journals-bad.csv", jhead, [
        ["Quarterly Ink", "7", wrong_last(j1)], ["Field Letters", "13", j2[1:]], ["Barcode", "1", isbn13("977290000100")]])
    case("ISSN check digit, lost zero and barcode fail", script, [f], 1,
         has=[f"expected {j1[-1]}", "dropped a leading zero", "ISSN barcode"])
    f = write_csv(work / "journals-reuse.csv", jhead, [["Coastal Notes", "1", j1], ["Harbour Review", "1", j1]])
    case("ISSN on two titles fails", script, [f], 1, has=["reused across"])

    f = write_csv(work / "no-title.csv", ["title", "isbn"], [["", a], ["Has Title", b]])
    case("identifier without a title is not verified", script, [f], 2, has=["no title"], lacks=["RESULT pass"])
    f = write_csv(work / "no-title-col.csv", ["sku", "isbn"], [["S1", a], ["S2", b]])
    case("no title column warns but passes when nothing repeats", script, [f], 0, has=["WARN no title column"])

    jf = work / "catalog.json"
    jf.write_text(json.dumps([{"title": "Json Book", "isbn": a, "isrc": None},
                              {"title": "Json Track", "isrc": "ZZEXA2600009"}]))
    case("JSON list passes", script, [jf], 0, has=["RESULT pass"])
    jb = work / "bad.json"
    jb.write_text(json.dumps([{"title": "Json Book", "isbn": wrong_last(a)}]))
    case("JSON check digit fails with item number", script, [jb], 1, has=["item 1"])

    f = write_csv(work / "empty-ids.csv", ["title", "isbn"], [["Blank", ""], ["Blank Two", ""]])
    case("empty identifier columns are not verified", script, [f], 2, has=["no identifiers to check"])
    f = write_csv(work / "noid.csv", ["Work", "Product ID"], [["Odd Header", a]])
    case("no identifier column is blocked", script, [f], 2, has=["columns seen: Work", "--map isbn="])
    case("--map names the columns", script, [f, "--map", "isbn=Product ID", "--map", "title=Work"], 0)
    case("bad --map type is blocked", script, [f, "--map", "ean=Product ID"], 2, has=["is not one of"])
    case("--map to a missing column is blocked", script, [f, "--map", "isbn=Nope"], 2, has=["no such column"])
    case("missing file is blocked", script, [work / "nope.csv"], 2, has=["does not exist"])
    f = work / "header-only.csv"
    f.write_text("title,isbn\n")
    case("header only is blocked", script, [f], 2, has=["no rows"])
    jn = work / "notlist.json"
    jn.write_text(json.dumps({"title": "x"}))
    case("JSON that is not a list is blocked", script, [jn], 2, has=["not a list of objects"])

    before = sorted(p.name for p in work.iterdir())
    snap = (work / "dup.csv").read_text()
    case("input untouched after a run", script, [work / "dup.csv"], 1)
    if sorted(p.name for p in work.iterdir()) != before or (work / "dup.csv").read_text() != snap:
        RESULTS["wrong"] += 1
        print("BAD the script wrote or changed a file in the work folder")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
