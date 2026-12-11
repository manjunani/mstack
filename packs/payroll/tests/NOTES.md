# mstack-payroll: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/payroll/tests/scripts/headcount_reconcile_cases.py packs/payroll .testrun/<new folder>
python3 packs/payroll/tests/scripts/leave_balance_check_cases.py packs/payroll .testrun/<new folder>
python3 packs/payroll/tests/scripts/payroll_check_cases.py packs/payroll .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **106 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| headcount_reconcile_cases.py | 39 | 0 |
| leave_balance_check_cases.py | 33 | 0 |
| payroll_check_cases.py | 34 | 0 |

`python3 tools/validate.py --strict`: all 3 `payroll/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **headcount-reconcile:** checker fixed: Tightened the graders in packs/payroll/tests/headcount-reconcile.json.
- **leave-balance-check:** checker fixed: One fix, in packs/payroll/skills/leave-balance-check/SKILL.md.
- **payroll-check:** checker fixed: Fixed two false FAILs when a deduction cell cannot be read (for example pension "abc").

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
