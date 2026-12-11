# mstack-food: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/food/tests/scripts/cold_chain_check_cases.py packs/food .testrun/<new folder>
python3 packs/food/tests/scripts/haccp_log_check_cases.py packs/food .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **72 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| cold_chain_check_cases.py | 35 | 0 |
| haccp_log_check_cases.py | 37 | 0 |

`python3 tools/validate.py --strict`: all 2 `food/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **cold-chain-check:** checker fixed: Real bug in scripts/cold_chain_check.py: a reading of "NaN" (or "inf"), which logger exports often contain for missing values, parsed as a Decimal NaN.
- **haccp-log-check:** checker fixed: Three fixes, all in packs/food/skills/haccp-log-check/scripts/haccp_log_check.py:
(1) A blank result on a pass/fail CCP (one with an accept list) used to be reported as an unhandled out-of-limit deviation, a FAIL.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
