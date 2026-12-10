#!/usr/bin/env python3
"""Run the pipeline-check skill's script on small made-up deal exports and compare each exit code with the
expected one.

  pipeline_check_cases.py <path to packs/sales> <parent folder>

A NEW folder <parent>/sales-pipeline-check/ is made (the run refuses if it exists) and filled with CSV and
JSON fixtures built here. Each case prints one line: ok or BAD, the label, the exit code and the expected
one. A case can also require text in the output, or forbid it, and the last line must be a RESULT or
blocked line that fits the exit code. The script exits 1 when any case is wrong. Nothing outside <parent>
is written. No network. All companies, people and amounts are made up.
"""
import argparse
import json
import pathlib
import subprocess
import sys

RESULTS = {"run": 0, "wrong": 0}
AS_OF = ["--as-of", "2026-12-10"]
HEAD = "Deal Name,Deal Owner,Deal Stage,Amount,Currency,Close Date,Next Step,Next Step Date,Last Activity Date,Create Date"


def case(label, script, argv, want, has=(), lacks=()):
    RESULTS["run"] += 1
    proc = subprocess.run([sys.executable, str(script), *argv], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    last = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    problems = []
    if proc.returncode != want:
        problems.append(f"exit {proc.returncode}, expected {want}")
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


def write(path, lines):
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def build(root):
    f = {}
    f["clean"] = write(root / "clean.csv", [HEAD,
        "Acme Robotics,Priya,Proposal,40000,USD,2027-01-15,Send revised quote,2026-12-12,2026-12-08,2026-09-01",
        "Bluefin Labs,Priya,Negotiation,60000,USD,2026-12-20,Legal review,2026-12-15,2026-12-05,2026-08-14",
        "Granite Works,Priya,Closed Won,50000,USD,2026-11-15,,,2026-11-15,2026-06-01",
        "Harbor Cafe,Marco,Closed Lost,8000,USD,2026-11-02,,,,2026-09-09"])
    f["mixed"] = write(root / "problems.csv", [HEAD,
        "Acme Robotics,Priya,Proposal,40000,USD,2027-01-15,Send revised quote,2026-12-12,2026-12-08,2026-09-01",
        "Bluefin Labs,Priya,Negotiation,60000,USD,2026-12-20,Legal review,2026-12-15,2026-12-05,2026-08-14",
        "Cobalt Foods,Marco,Demo,25000,USD,2027-02-28,Demo follow-up,2026-12-18,2026-10-20,2026-10-01",
        "Delta Freight,Marco,Discovery,15000,USD,2026-11-30,Call the CFO,2026-12-14,2026-12-01,2026-10-11",
        "Evergreen Clinics,Sana,Qualified,10000,USD,2027-03-31,,,2026-12-09,2026-11-20",
        "Fjord Media,Sana,Commit,30000,USD,2026-12-31,Collect signature,2026-12-03,2026-12-02,2026-07-30",
        "Granite Works,Priya,Closed Won,50000,USD,2026-11-15,,,2026-11-15,2026-06-01"])
    f["zero"] = write(root / "zero.csv", [HEAD,
        "Acme Robotics,Priya,Proposal,0,USD,2027-01-15,Quote,2026-12-12,2026-12-08,2026-09-01",
        "Bluefin Labs,Priya,Negotiation,,USD,2026-12-20,Legal,2026-12-15,2026-12-05,2026-08-14"])
    f["unknown"] = write(root / "unknown.csv", [HEAD,
        "Acme Robotics,Priya,Proposal,40000,USD,2027-01-15,Quote,2026-12-12,2026-12-08,2026-09-01",
        "Ivy Analytics,Lena,Pilot running,20000,USD,2027-01-20,Check pilot,2026-12-16,2026-12-07,2026-11-01"])
    f["badamount"] = write(root / "badamount.csv", [HEAD,
        "Acme Robotics,Priya,Proposal,about 40k,USD,2027-01-15,Quote,2026-12-12,2026-12-08,2026-09-01",
        "Bluefin Labs,Priya,Negotiation,60000,USD,2026-12-20,Legal,2026-12-15,2026-12-05,2026-08-14"])
    f["baddate"] = write(root / "baddate.csv", [HEAD,
        "Acme Robotics,Priya,Proposal,40000,USD,2027-01-15,Quote,2026-12-12,2026-12-08,2026-09-01",
        "Bluefin Labs,Priya,Negotiation,60000,USD,next quarter,Legal,2026-12-15,2026-12-05,2026-08-14"])
    f["currencies"] = write(root / "currencies.csv", [HEAD,
        "Ivy Analytics,Lena,Proposal,20000,USD,2027-01-20,Pricing call,2026-12-16,2026-12-07,2026-11-01",
        "Juniper Hotels,Lena,Negotiation,45000,EUR,2027-01-31,Redlines,2026-12-17,2026-12-08,2026-10-01"])
    f["minimal"] = write(root / "minimal.csv", ["Opportunity,Stage,Amount,Close Date",
        "Acme Robotics,Proposal,40000,2027-01-15",
        "Bluefin Labs,Negotiation,60000,2026-12-20"])
    f["noclose"] = write(root / "noclose.csv", ["Opportunity,Stage,Amount,Owner", "Acme Robotics,Proposal,40000,Priya"])
    f["custom_headers"] = write(root / "custom.csv", ["Opp,Rep,Phase,Deal Value,Expected Close,Next Action,Action Due,Touched",
        "Acme Robotics,Priya,Proposal,\"$40,000\",01/15/2027,Quote,12/12/2026,12/08/2026",
        "Bluefin Labs,Priya,Negotiation,\"$60,000\",12/20/2026,Legal,12/15/2026,12/05/2026"])
    f["ambiguous"] = write(root / "ambiguous.csv", ["Deal Name,Deal Stage,Amount,Close Date,Last Activity Date",
        "Acme Robotics,Proposal,USD 40000,05/01/2027,08/12/2026",
        "Bluefin Labs,Negotiation,60000 USD,04/02/2027,07/12/2026"])
    f["closedonly"] = write(root / "closed.csv", [HEAD,
        "Granite Works,Priya,Closed Won,50000,USD,2026-11-15,,,2026-11-15,2026-06-01"])
    f["noactivity"] = write(root / "noactivity.csv", [HEAD,
        "Kestrel Bikes,Omar,Demo,12000,USD,2027-02-15,Second demo,2026-12-19,,2026-08-01"])
    f["dup"] = write(root / "dup.csv", [HEAD,
        "Acme Robotics,Priya,Proposal,40000,USD,2027-01-15,Quote,2026-12-12,2026-12-08,2026-09-01",
        "Acme Robotics,Sana,Proposal,40000,USD,2027-01-15,Quote,2026-12-12,2026-12-08,2026-09-01"])
    f["percent_stages"] = root / "percent.json"
    f["percent_stages"].write_text(json.dumps({"Proposal": 40, "Negotiation": 80, "Won": 100, "Lost": 0}), encoding="utf-8")
    f["list_stages"] = root / "list.json"
    f["list_stages"].write_text(json.dumps({"stages": {"value": [
        {"name": "Proposal", "probability": 0.5}, {"name": "Negotiation", "probability": 0.5},
        {"name": "Pilot running", "probability": 0.6}]}, "stale_days": {"value": 14}}), encoding="utf-8")
    f["bad_stages"] = root / "bad.json"
    f["bad_stages"].write_text(json.dumps({"Proposal": 250}), encoding="utf-8")
    f["broken_stages"] = root / "broken.json"
    f["broken_stages"].write_text("{not json", encoding="utf-8")
    f["xlsx"] = root / "deals.xlsx"
    f["xlsx"].write_bytes(b"PK\x03\x04 not really a workbook")
    f["headeronly"] = write(root / "headeronly.csv", [HEAD])
    return f


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("pack", type=pathlib.Path, help="path to packs/sales")
    parser.add_argument("parent", type=pathlib.Path, help="folder under which a new test folder is made")
    args = parser.parse_args()
    script = args.pack / "skills" / "pipeline-check" / "scripts" / "pipeline_check.py"
    root = args.parent / "sales-pipeline-check"
    if root.exists():
        print(f"{root} exists; give a new parent folder or move it aside")
        return 2
    root.mkdir(parents=True)
    f = build(root)
    s = script

    RESULTS["run"] += 1
    proc = subprocess.run([sys.executable, str(s), "--help"], capture_output=True, text=True)
    if proc.returncode != 0 or "weighted" not in proc.stdout:
        RESULTS["wrong"] += 1
        print("BAD help: --help did not print the docstring")
    else:
        print("ok  help: exit 0")

    case("clean pipeline passes, closed deals not checked", s, [str(f["clean"]), *AS_OF], 0,
         has=("closed won 1, closed lost 1", "TOTAL pipeline USD 100,000.00; weighted 62,000.00", "EXAMPLE"),
         lacks=("Granite Works (line", "FAIL"))
    case("problem deals fail with reasons", s, [str(f["mixed"]), *AS_OF], 1,
         has=("FAIL Cobalt Foods", "stale: last activity 2026-10-20, 51 day(s) ago",
              "FAIL Delta Freight", "slipped 10 day(s)", "FAIL Evergreen Clinics", "no next step",
              "FAIL Fjord Media", "next step date 2026-12-03 is overdue",
              "TOTAL pipeline USD 180,000.00; weighted 100,500.00", "past due"),
         lacks=("FAIL Acme Robotics", "FAIL Bluefin Labs"))
    case("forecast per owner", s, [str(f["mixed"]), *AS_OF], 1,
         has=("Marco", "weighted      10,500.00", "Priya", "weighted      62,000.00"))
    case("quota coverage", s, [str(f["mixed"]), *AS_OF, "--quota", "200000"], 1,
         has=("coverage vs quota 200,000.00: pipeline 0.90x, weighted 0.50x",))
    case("stale days override clears the stale deal", s, [str(f["mixed"]), *AS_OF, "--stale-days", "60"], 1,
         lacks=("FAIL Cobalt Foods",))
    case("zero and missing amount fail", s, [str(f["zero"]), *AS_OF], 1,
         has=("amount 0.00 is zero or below", "no amount"))
    case("unknown stage is not verified and not weighted", s, [str(f["unknown"]), *AS_OF], 2,
         has=("stage 'Pilot running' is not in the stage list", "has an unknown stage and is not weighted"))
    case("own stage list knows the stage", s, [str(f["unknown"]), *AS_OF, "--stages", str(f["list_stages"])], 0,
         has=("weighted 32,000.00", "stale after 14 day(s)"), lacks=("EXAMPLE",))
    case("percent probabilities", s, [str(f["clean"]), *AS_OF, "--stages", str(f["percent_stages"])], 0,
         has=("Proposal 40%", "weighted 64,000.00"))
    case("unreadable amount is not verified", s, [str(f["badamount"]), *AS_OF], 2,
         has=("amount 'about 40k' cannot be read",))
    case("unreadable close date is not verified", s, [str(f["baddate"]), *AS_OF], 2,
         has=("close date 'next quarter' cannot be read",))
    case("mixed currencies block totals", s, [str(f["currencies"]), *AS_OF], 2,
         has=("blocked: open deals are in 2 currencies (EUR, USD)",), lacks=("TOTAL pipeline",))
    case("--currency totals one and lists the rest", s, [str(f["currencies"]), *AS_OF, "--currency", "usd"], 2,
         has=("TOTAL pipeline USD 20,000.00", "left out of totals: Juniper Hotels"))
    case("minimal columns: checks not run", s, [str(f["minimal"]), *AS_OF], 2,
         has=("NOT RUN no next_step column", "NOT RUN no last_activity column", "weighted 62,000.00"))
    case("no close date column blocks", s, [str(f["noclose"]), *AS_OF], 2,
         has=("blocked: no close_date column found", "--map close_date="))
    case("--map with US dates and $ amounts", s,
         [str(f["custom_headers"]), *AS_OF, "--map", "deal=Opp", "--map", "owner=Rep", "--map", "stage=Phase",
          "--map", "amount=Deal Value", "--map", "close_date=Expected Close", "--map", "next_step=Next Action",
          "--map", "next_step_date=Action Due", "--map", "last_activity=Touched"], 0,
         has=("TOTAL pipeline 100,000.00; weighted 62,000.00",))
    case("ambiguous day/month dates warn; currency codes in amounts read", s, [str(f["ambiguous"]), *AS_OF], 2,
         has=("WARN date format is ambiguous", "TOTAL pipeline 100,000.00"))
    case("--date-format day first reads December activity as recent", s,
         [str(f["ambiguous"]), *AS_OF, "--date-format", "%d/%m/%Y"], 2,
         has=("2027-01", "2027-02"), lacks=("WARN date format", "stale:"))
    case("--map to a header that does not exist", s, [str(f["clean"]), "--map", "stage=Phase"], 2,
         has=("'Phase' is not a column",))
    case("only closed deals: nothing to do", s, [str(f["closedonly"]), *AS_OF], 0,
         has=("no open deals to check",))
    case("no activity logged: stale from created date", s, [str(f["noactivity"]), *AS_OF], 1,
         has=("stale: created (no activity logged) 2026-08-01",))
    case("duplicate deal name warns", s, [str(f["dup"]), *AS_OF], 0,
         has=("WARN deal name 'Acme Robotics' appears 2 times",))
    case("probability over 100 blocks", s, [str(f["clean"]), "--stages", str(f["bad_stages"])], 2,
         has=("outside 0 to 1",))
    case("broken stages file blocks", s, [str(f["clean"]), "--stages", str(f["broken_stages"])], 2,
         has=("cannot read the stages file",))
    case("xlsx blocks with export advice", s, [str(f["xlsx"])], 2, has=("export the deals sheet to CSV",))
    case("missing file blocks", s, [str(root / "nope.csv")], 2, has=("does not exist",))
    case("header only blocks", s, [str(f["headeronly"])], 2, has=("no deals",))
    case("bad --as-of blocks", s, [str(f["clean"]), "--as-of", "10/12/2026"], 2, has=("is not YYYY-MM-DD",))
    case("bad --quota blocks", s, [str(f["clean"]), *AS_OF, "--quota", "lots"], 2, has=("not a positive number",))
    out = root / "out.json"
    case("--json writes a new file", s, [str(f["mixed"]), *AS_OF, "--json", str(out)], 1, has=("wrote",))
    try:
        data = json.loads(out.read_text(encoding="utf-8"))
        RESULTS["run"] += 1
        if data.get("weighted") != "100500.00" or len(data.get("fail", [])) != 4:
            RESULTS["wrong"] += 1
            print(f"BAD --json content: weighted {data.get('weighted')}, fails {len(data.get('fail', []))}")
        else:
            print("ok  --json content")
    except (OSError, ValueError) as exc:
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print(f"BAD --json content: {exc}")
    case("--json refuses to overwrite", s, [str(f["mixed"]), *AS_OF, "--json", str(out)], 2, has=("exists",))
    before = f["mixed"].read_bytes()
    subprocess.run([sys.executable, str(s), str(f["mixed"]), *AS_OF], capture_output=True)
    RESULTS["run"] += 1
    if f["mixed"].read_bytes() != before:
        RESULTS["wrong"] += 1
        print("BAD input unchanged: the export was modified")
    else:
        print("ok  input unchanged")

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
