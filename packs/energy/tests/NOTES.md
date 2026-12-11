# mstack-energy: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/energy/tests/scripts/meter_data_check_cases.py packs/energy .testrun/<new folder>
python3 packs/energy/tests/scripts/tariff_test_cases.py packs/energy .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **81 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| meter_data_check_cases.py | 49 | 0 |
| tariff_test_cases.py | 32 | 0 |

`python3 tools/validate.py --strict`: all 2 `energy/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **meter-data-check:** checker fixed: Fixed one bug in scripts/meter_data_check.py.
- **tariff-test:** checker fixed: I fixed three silent-pass gaps in packs/energy/skills/tariff-test/scripts/tariff_test.py and added one check for each to tests/scripts/tariff_test_cases.py.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
