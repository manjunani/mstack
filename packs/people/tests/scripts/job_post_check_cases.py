#!/usr/bin/env python3
"""Run job-post-check's script on small made-up job posts and compare each exit code with the expected one.

  job_post_check_cases.py <path to packs/people> <parent folder>

A NEW folder <parent>/people-job-post-check/ is made (the run refuses if it exists) and filled with .md posts
built here. Each case prints one line: ok or BAD, the label and the exit code. A case can also require text in
the output, or forbid it, and the last line must be a RESULT or blocked line that fits the exit code. The last
line printed is "<n> checks, <w> wrong"; the script exits 1 when any case is wrong. All roles, places and
figures are made up. No network.
"""
import argparse
import hashlib
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}


def post(title="Backend Engineer", location="Location: Denver, CO", mode="Work mode: Hybrid",
         required=("3+ years with Go", "Comfortable with PostgreSQL"), nice=("Kubernetes",),
         pay="USD 120,000 - 150,000 per year", body="You will build our billing service.",
         req_heading="## Requirements"):
    parts = [f"# {title}", ""]
    if location:
        parts.append(location)
    if mode:
        parts.append(mode)
    parts += ["", body, ""]
    if req_heading:
        parts.append(req_heading)
        parts += [f"- {r}" for r in required]
        parts.append("")
    if nice:
        parts.append("## Nice to have")
        parts += [f"- {n}" for n in nice]
        parts.append("")
    if pay:
        parts += ["## Pay", "", pay, ""]
    return "\n".join(parts)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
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
    script = (args.pack / "skills" / "job-post-check" / "scripts" / "job_post_check.py").resolve()
    work = args.parent / "people-job-post-check"
    if work.exists():
        print(f"refusing: {work} exists; remove it or pick another parent")
        return 2
    work.mkdir(parents=True)

    case("help", script, ["--help"], 0, has=["Exit codes"])

    f = write(work / "clean.md", post())
    before = hashlib.sha256(f.read_bytes()).hexdigest()
    case("clean Denver post with range passes", script, [f], 0,
         has=["RESULT pass", "Colorado (US)", "USD 120,000 to 150,000"], lacks=["FAIL"])
    if hashlib.sha256(f.read_bytes()).hexdigest() != before:
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD post was changed by the check")

    f = write(work / "leeds.md", post(location="Location: Leeds, UK", mode="Work mode: On-site", pay=""))
    case("unlisted place without pay passes", script, [f], 0, has=["not expected"])

    f = write(work / "no-location.md", post(location="", mode="Work mode: Remote"))
    case("no location line fails", script, [f], 1, has=["no location line"])

    f = write(work / "no-mode.md", post(location="Location: Leeds, UK", mode=""))
    case("no work mode fails", script, [f], 1, has=["no work mode"])

    f = write(work / "vague-mode.md", post(mode="Work mode: flexible"))
    case("work mode line without remote/hybrid/on-site fails", script, [f], 1, has=["does not say remote"])

    f = write(work / "mode-in-location.md", post(location="Location: Denver, CO (hybrid)", mode=""))
    case("work mode inside the location line passes", script, [f], 0, has=["work mode: hybrid"])

    f = write(work / "no-required.md", post(req_heading=""))
    case("no required list fails", script, [f], 1, has=["no required list"])

    f = write(work / "empty-required.md", post(required=()))
    case("empty required list fails", script, [f], 1, has=["has no bullet items"])

    f = write(work / "mixed.md", post(required=("3+ years with Go", "A degree in computing preferred")))
    case("nice-to-have inside required fails", script, [f], 1, has=["says 'preferred'"])

    f = write(work / "no-pay.md", post(pay=""))
    case("listed place without range fails", script, [f], 1, has=["no pay range; Colorado (US) expects one"])

    f = write(work / "single.md", post(pay="Base salary: $130,000 per year"))
    case("single pay figure fails", script, [f], 1, has=["single pay figure"])

    f = write(work / "vague-pay.md", post(pay="Competitive salary and benefits."))
    case("competitive salary fails", script, [f], 1, has=["'Competitive salary' with no figures"])

    f = write(work / "upside-down.md", post(pay="Salary: $150,000 - $120,000"))
    case("range lowest above highest fails", script, [f], 1, has=["lowest figure above its highest"])

    f = write(work / "k.md", post(pay="Salary: $120k-$150k"))
    case("k notation range passes", script, [f], 0, has=["$ 120,000 to 150,000"])

    f = write(work / "not-pay.md", post(body="We raised $10-20 million last year.", pay=""))
    case("currency range that is not pay does not count", script, [f], 1,
         has=["no pay range; Colorado (US) expects one"], lacks=["pay range line"])

    f = write(work / "no-currency.md", post(pay="Salary: 120,000 - 150,000 per year"))
    case("range with no currency is not verified", script, [f], 2, has=["has no currency", "RESULT not verified"])

    f = write(work / "wide.md", post(pay="Salary: $60,000 - $160,000"))
    case("very wide range warns but passes", script, [f], 0, has=["WARN", "more than 2 times"])

    f = write(work / "nyc.md", post(location="Location: New York, NY", pay=""))
    case("New York City matched and range expected", script, [f], 1, has=["New York City (US) expects one"])

    f = write(work / "age.md", post(body="Join a young team that ships every week."))
    case("age word fails", script, [f], 1, has=["'young' (age)"])

    f = write(work / "able.md", post(body="Applicants should be able-bodied."))
    case("ableist word fails", script, [f], 1, has=["'able-bodied' (ableist)"])

    f = write(work / "salesman.md", post(body="We need a salesman for the region."))
    case("gender-coded word fails", script, [f], 1, has=["'salesman' (gender-coded)"])

    f = write(work / "rockstar.md", post(body="We want a Rockstar engineer."))
    case("warn-level word warns only", script, [f], 0, has=["WARN", "'Rockstar'"], lacks=["FAIL"])

    f = write(work / "remote.md", post(location="Location: Anywhere in the US", mode="Work mode: Remote", pay=""))
    case("remote role without range warns", script, [f], 0, has=["remote role with no pay range"])
    case("--jurisdiction covers the remote role", script, [f, "--jurisdiction", "US-CA"], 1,
         has=["California (US) expects one"])
    case("unknown --jurisdiction is blocked", script, [f, "--jurisdiction", "XX-ZZ"], 2,
         has=["blocked: --jurisdiction XX-ZZ"])

    f = write(work / "policy.md", post(location="Location: Leeds, UK", mode="Work mode: On-site", pay=""))
    case("--require-salary expects a range anywhere", script, [f, "--require-salary"], 1,
         has=["no pay range; --require-salary expects one"])

    words = write(work / "words.json", json.dumps({"terms": [
        {"value": "work hard play hard", "category": "culture", "level": "fail", "suggest": "describe the hours"}]}))
    f = write(work / "custom.md", post(body="We work hard play hard."))
    case("own word file is used", script, [f, "--words", words], 1, has=["'work hard play hard' (culture)"])
    badwords = write(work / "bad-words.json", "{not json")
    case("unreadable word file is blocked", script, [f, "--words", badwords], 2, has=["blocked: cannot read the word"])

    places = write(work / "places.json", json.dumps({"jurisdictions": [
        {"id": "EX-1", "value": {"name": "Example Land", "match": ["leeds"]}, "verified": False}]}))
    f = write(work / "own-places.md", post(location="Location: Leeds, UK", mode="Work mode: On-site", pay=""))
    case("own places file is used", script, [f, "--places", places], 1, has=["Example Land expects one"])

    folder = work / "mixed-folder"
    write(folder / "a-good.md", post())
    write(folder / "b-bad.md", post(location=""))
    write(folder / "notes.csv", "not,a,post\n")
    case("folder with one bad post fails and names it", script, [folder], 1,
         has=["2 post(s) checked", "b-bad.md"], lacks=["notes.csv"])

    nvfolder = work / "nv-folder"
    write(nvfolder / "good.md", post())
    (nvfolder / "broken.md").write_bytes(b"\xff\xfe\x00bad bytes \x80\x81")
    case("unreadable post is not verified", script, [nvfolder], 2, has=["NOT VERIFIED broken.md"])

    onlyempty = work / "only-empty"
    write(onlyempty / "blank.md", "   \n")
    case("only an empty post is blocked", script, [onlyempty], 2, has=["blocked: could not read any post"])

    empty = work / "empty"
    empty.mkdir()
    case("empty folder is blocked", script, [empty], 2, has=["blocked: no job posts"])
    case("missing path is blocked", script, [work / "nope.md"], 2, has=["does not exist"])

    f = work / "clean.md"
    out = work / "report.json"
    case("--out writes a new report", script, [f, "--out", out], 0, has=["report written"])
    if not out.exists() or "posts" not in json.loads(out.read_text()):
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD report file missing or wrong shape")
    case("--out refuses to overwrite", script, [f, "--out", out], 2, has=["blocked:", "exists"])

    print(f"{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
