#!/usr/bin/env python3
"""Run the unit-economics script on small made-up tables and compare each exit code with the expected one.

  unit_econ_cases.py <path to packs/money> <parent folder>

A NEW folder <parent>/money-unit-economics/ is made (the run refuses if it exists) and filled with fixtures
built here. Each case prints ok or BAD, the label, the exit code and the expected one, and can require or
forbid text in the output. The last line of every output must be a RESULT or blocked line that fits the
exit code. Exits 1 when any case is wrong. No network, nothing written outside <parent>.
"""
import json
import pathlib
import subprocess
import sys

HEADER = "period,revenue,cost_of_revenue,sm_spend,new_customers,churned_customers,active_customers"
HEALTHY = [
    "2026-01,20000,4000,6000,20,4,200",
    "2026-02,21600,4320,6000,20,4,216",
    "2026-03,23200,4640,6000,20,4,232",
    "2026-04,24800,4960,6000,20,4,248",
    "2026-05,26400,5280,6000,20,4,264",
    "2026-06,28000,5600,6000,20,4,280",
]
RESULTS = {"run": 0, "wrong": 0}


def write(folder, name, lines):
    path = folder / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(path)


def case(label, script, argv, want, has=(), lacks=()):
    proc = subprocess.run([sys.executable, script, *argv], capture_output=True, text=True)
    out = proc.stdout + proc.stderr
    problems = []
    if proc.returncode != want:
        problems.append(f"exit {proc.returncode}, expected {want}")
    for text in has:
        if text not in out:
            problems.append(f"missing '{text}'")
    for text in lacks:
        if text in out:
            problems.append(f"should not contain '{text}'")
    last = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else ""
    if "--help" not in argv:
        fits = {0: last.startswith("RESULT pass"), 1: last.startswith("RESULT fail"),
                2: last.startswith("RESULT not verified") or last.startswith("blocked:")}
        if not fits.get(proc.returncode, False):
            problems.append(f"last line does not fit exit code: '{last}'")
    RESULTS["run"] += 1
    if problems:
        RESULTS["wrong"] += 1
        print(f"BAD  {label}: {'; '.join(problems)}")
        print("     " + "\n     ".join(out.strip().splitlines()[-8:]))
    else:
        print(f"ok   {label} (exit {proc.returncode})")


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    pack, parent = pathlib.Path(sys.argv[1]).resolve(), pathlib.Path(sys.argv[2]).resolve()
    script = str(pack / "skills" / "unit-economics" / "scripts" / "unit_econ.py")
    folder = parent / "money-unit-economics"
    if folder.exists():
        print(f"refusing: {folder} exists; remove it or give another parent folder")
        return 2
    folder.mkdir(parents=True)

    healthy = write(folder, "healthy.csv", [HEADER, *HEALTHY])
    case("help", script, ["--help"], 0, has=["LTV"])
    case("healthy passes with known figures", script, [healthy], 0,
         has=["= 300.00", "= 15.48", "= 3.88", "80.00%", "not financial advice", "[unverified]"])
    case("target ltv_cac met", script, [healthy, "--target", "ltv_cac=3"], 0, has=["[ok] LTV:CAC"])
    case("target ltv_cac missed", script, [healthy, "--target", "ltv_cac=20"], 1, has=["target missed"])
    case("target payback missed", script, [healthy, "--target", "payback=2"], 1, has=["payback"])
    case("target gross margin in percent", script, [healthy, "--target", "gross_margin=85"], 1, has=["gross margin"])
    case("target churn met", script, [healthy, "--target", "churn=5"], 0)
    case("unknown target blocked", script, [healthy, "--target", "nps=40"], 2, has=["unknown"])
    case("bad target value blocked", script, [healthy, "--target", "ltv_cac=high"], 2, has=["not a number"])
    case("last periods only", script, [healthy, "--periods", "3"], 0, has=["last 3 of 6", "2026-04 to 2026-06"])

    zero_churn = write(folder, "zero-churn.csv", [HEADER, "2026-07,5000,1500,4000,10,0,50",
                       "2026-08,6000,1800,4000,10,0,60", "2026-09,7000,2100,4000,10,0,70"])
    case("zero churn withholds LTV", script, [zero_churn], 2,
         has=["LTV withheld", "LTV:CAC withheld"], lacks=["Infinity", "inf ", "LTV              ="])
    case("zero churn with LTV target is not verified", script, [zero_churn, "--target", "ltv_cac=3"], 2,
         has=["target ltv_cac not checked"])

    no_new = write(folder, "no-new.csv", [HEADER, "2026-01,1000,200,500,0,1,10", "2026-02,1000,200,500,0,1,9",
                   "2026-03,1000,200,500,0,1,8"])
    case("no new customers withholds CAC", script, [no_new], 2, has=["CAC withheld"], lacks=["CAC              ="])

    short = write(folder, "short.csv", [HEADER, *HEALTHY[:2]])
    case("two periods not verified", script, [short], 2, has=["only 2 period(s)"])
    case("min periods lowered", script, [short, "--min-periods", "2"], 0)

    mixed = write(folder, "mixed.csv", [HEADER, HEALTHY[0], HEALTHY[1], "2026-Q2,74400,14880,18000,60,12,232"])
    case("months and quarters mixed", script, [mixed], 2, has=["mix lengths"])

    quarters = write(folder, "quarters.csv", [HEADER, "2025-Q3,60000,12000,18000,60,12,200",
                     "2025-Q4,70000,14000,18000,60,12,248", "2026-Q1,80000,16000,18000,60,12,296"])
    case("quarters work", script, [quarters], 0, has=["quarter(s)", "(quarters)"])

    contradict = write(folder, "contradict.csv", [HEADER, *HEALTHY[:2], "2026-03,23200,4640,6000,20,400,232"])
    case("churned more than active fails", script, [contradict], 1, has=["more than the 232 active"])

    negative = write(folder, "negative.csv", [HEADER, *HEALTHY[:2], "2026-03,-23200,4640,6000,20,4,232"])
    case("negative revenue fails", script, [negative], 1, has=["revenue is negative"])

    missing = write(folder, "missing.csv", ["period,revenue,cost_of_revenue,new_customers,churned_customers,active_customers",
                    "2026-01,20000,4000,20,4,200"])
    case("missing column blocked", script, [missing], 2, has=["sm_spend", "columns found"])

    renamed = write(folder, "renamed.csv", ["Month,MRR,COGS,Marketing spend,New,Churned,Customers",
                    *HEALTHY])
    case("map renamed columns", script, [renamed, "--map", "period=Month", "--map", "revenue=MRR",
         "--map", "cost_of_revenue=COGS", "--map", "sm_spend=Marketing spend", "--map", "new_customers=New",
         "--map", "churned_customers=Churned", "--map", "active_customers=Customers"], 0, has=["= 15.48"])
    case("bad map name blocked", script, [renamed, "--map", "sales=MRR"], 2, has=["not a known column"])

    spaced = write(folder, "spaced.csv", ["Period,Revenue,Cost Of Revenue,SM Spend,New Customers,Churned Customers,Active Customers",
                   *HEALTHY])
    case("headers matched without case or spaces", script, [spaced], 0)

    money_fmt = write(folder, "formatted.csv", [HEADER, '2026-01,"$20,000",4000,"6,000",20,4,200',
                      '2026-02,"$21,600",4320,"6,000",20,4,216', '2026-03,"$23,200",4640,"6,000",20,4,232'])
    case("currency and thousands separators read", script, [money_fmt], 0)

    bad_value = write(folder, "bad-value.csv", [HEADER, *HEALTHY[:3], "2026-04,n/a,4960,6000,20,4,248"])
    case("unreadable value not verified", script, [bad_value], 2, has=["not a number", "2026-04"])

    end_rows = [f"{p},{r},{c},{s},20,4,{int(a) + 16}" for p, r, c, s, _, _, a in (l.split(",") for l in HEALTHY)]
    end_file = write(folder, "end.csv", [HEADER, *end_rows])
    case("active at end of period", script, [end_file, "--active-at", "end"], 0, has=["= 15.48", "end of each period"])

    js = folder / "metrics.json"
    keys = HEADER.split(",")
    js.write_text(json.dumps({"periods": [dict(zip(keys, l.split(","))) for l in HEALTHY]}), encoding="utf-8")
    case("JSON input", script, [str(js)], 0, has=["= 15.48"])
    bad_json = folder / "bad.json"
    bad_json.write_text('{"rows": 3}', encoding="utf-8")
    case("JSON of wrong shape blocked", script, [str(bad_json)], 2, has=["cannot read"])

    out = folder / "out.json"
    case("writes new json file", script, [healthy, "--json", str(out)], 0, has=["wrote"])
    if not out.is_file() or "15.48" not in json.loads(out.read_text())["figures"].get("LTV:CAC", "")[:5]:
        RESULTS["run"] += 1
        RESULTS["wrong"] += 1
        print("BAD  json file content: LTV:CAC not found")
    case("refuses existing json file", script, [healthy, "--json", str(out)], 2, has=["already exists"])
    case("missing file blocked", script, [str(folder / "nope.csv")], 2, has=["file not found"])
    empty = write(folder, "empty.csv", [HEADER])
    case("header only blocked", script, [empty], 2, has=["no data rows"])

    print(f"\n{RESULTS['run']} checks, {RESULTS['wrong']} wrong")
    return 1 if RESULTS["wrong"] else 0


if __name__ == "__main__":
    sys.exit(main())
