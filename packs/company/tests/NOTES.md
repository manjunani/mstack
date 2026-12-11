# mstack-company: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/company/tests/scripts/meeting_actions_cases.py packs/company .testrun/<new folder>
python3 packs/company/tests/scripts/okr_check_cases.py packs/company .testrun/<new folder>
python3 packs/company/tests/scripts/vendor_check_cases.py packs/company .testrun/<new folder>
python3 packs/company/tests/scripts/weekly_report_cases.py packs/company .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **141 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| meeting_actions_cases.py | 31 | 0 |
| okr_check_cases.py | 32 | 0 |
| vendor_check_cases.py | 35 | 0 |
| weekly_report_cases.py | 43 | 0 |

`python3 tools/validate.py --strict`: all 4 `company/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **meeting-actions:** checker fixed: I fixed two false passes in scripts/meeting_actions.py.
- **okr-check:** checker fixed: 1) okr_check.py read_metrics picked the "latest" metric row by comparing date text, so with a non-ISO --date-format (e.g.
- **vendor-check:** checker fixed: A negative price (for example a credit row, -50) was counted and quietly lowered the monthly total.
- **weekly-report:** checker fixed: Fixed two bugs in packs/company/skills/weekly-report/scripts/weekly_report.py.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
