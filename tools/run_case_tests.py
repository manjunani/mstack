#!/usr/bin/env python3
"""Run every pack's script tests (packs/*/tests/scripts/*_cases.py), each into a new folder.

  run_case_tests.py <new folder> [--skip PACK/FILE ...] [PACK ...]

Case files take their arguments in a few shapes; the shape is read from each file's usage line:
  <path to packs/X> <parent>     newer packs
  <path to script.py> <folder>   product pack (the script is the skill's one script)
  --work <folder>                web pack
  --base <folder>                design pack
  (no folder)                    growth pack
  <folder>                       everything else
Core's guard, remember and scan tests need extra arguments and stay in their own CI step.
Prints one line per file and a total; exit 0 when every file passed, 1 otherwise, 2 on bad usage.
"""
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SKIP = {"core/guard_cases", "core/scan_cases", "core/remember_cases", "apps/casekit"}


def argv_for(case, pack, out):
    text = case.read_text(encoding="utf-8")
    head = text[:2500]
    if re.search(r"<path to packs/", head) or re.search(r"add_argument\(\s*[\"']pack[\"']", text):
        return [str(ROOT / "packs" / pack), str(out)]
    m = re.search(r"<path to (\w+\.py)>", head)
    if m:
        scripts = list((ROOT / "packs" / pack / "skills").glob(f"*/scripts/{m.group(1)}"))
        return [str(scripts[0]), str(out)] if scripts else None
    if "--work" in head:
        return ["--work", str(out)]
    if "--base <folder>" in head:
        return ["--base", str(out)]
    if pack == "growth":
        return []
    return [str(out)]


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    args = sys.argv[2:]
    skip = set(SKIP)
    while "--skip" in args:
        i = args.index("--skip")
        skip.add(args[i + 1])
        del args[i:i + 2]
    out = pathlib.Path(sys.argv[1]).resolve()
    if out.exists():
        print(f"blocked: {out} exists; give a new folder")
        return 2
    out.mkdir(parents=True)
    packs = args or sorted(p.name for p in (ROOT / "packs").iterdir() if (p / "tests" / "scripts").is_dir())
    bad, n = [], 0
    for pack in packs:
        for case in sorted((ROOT / "packs" / pack / "tests" / "scripts").glob("*_cases.py")):
            key = f"{pack}/{case.stem}"
            if key in skip:
                print(f"skip {key}")
                continue
            argv = argv_for(case, pack, out / f"{pack}-{case.stem}")
            if argv is None:
                print(f"BAD  {key}: script named in its usage line not found")
                bad.append(key)
                continue
            n += 1
            r = subprocess.run([sys.executable, str(case), *argv], cwd=ROOT, capture_output=True, text=True)
            last = (r.stdout.strip().splitlines() or [""])[-1][:100]
            (out / f"{pack}-{case.stem}.txt").write_text(r.stdout + r.stderr, encoding="utf-8")
            print(f"{'ok  ' if r.returncode == 0 else 'BAD '} {key}: {last}")
            if r.returncode:
                bad.append(key)
                for line in (r.stdout + r.stderr).strip().splitlines()[-12:]:
                    print(f"     | {line[:200]}")
    print(f"{n} case files, {len(bad)} failed" + (": " + ", ".join(bad) if bad else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
