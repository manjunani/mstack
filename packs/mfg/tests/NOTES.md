# mstack-mfg: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/mfg/tests/scripts/bom_check_cases.py packs/mfg .testrun/<new folder>
python3 packs/mfg/tests/scripts/oee_report_cases.py packs/mfg .testrun/<new folder>
python3 packs/mfg/tests/scripts/spc_check_cases.py packs/mfg .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **114 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| bom_check_cases.py | 30 | 0 |
| oee_report_cases.py | 37 | 0 |
| spc_check_cases.py | 47 | 0 |

`python3 tools/validate.py --strict`: all 3 `mfg/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **bom-check:** checker found nothing to fix.
- **oee-report:** checker fixed: Two fixes in packs/mfg/skills/oee-report/scripts/oee_report.py, each with a new case in packs/mfg/tests/scripts/oee_report_cases.py (35 checks became 37).
- **spc-check:** checker fixed: 1) A float rounding bug at zone boundaries.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
