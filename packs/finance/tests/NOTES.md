# mstack-finance: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/finance/tests/scripts/fx_check_cases.py packs/finance .testrun/<new folder>
python3 packs/finance/tests/scripts/ledger_balance_cases.py packs/finance .testrun/<new folder>
python3 packs/finance/tests/scripts/reconcile_cases.py packs/finance .testrun/<new folder>
python3 packs/finance/tests/scripts/report_tie_out_cases.py packs/finance .testrun/<new folder>
python3 packs/finance/tests/scripts/sanctions_screen_test_cases.py packs/finance .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **153 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| fx_check_cases.py | 29 | 0 |
| ledger_balance_cases.py | 30 | 0 |
| reconcile_cases.py | 34 | 0 |
| report_tie_out_cases.py | 30 | 0 |
| sanctions_screen_test_cases.py | 30 | 0 |

`python3 tools/validate.py --strict`: all 5 `finance/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **fx-check:** checker found nothing to fix.
- **ledger-balance:** checker fixed: money() in packs/finance/skills/ledger-balance/scripts/ledger_balance.py removed every comma before parsing.
- **reconcile:** checker fixed: I fixed a false AMOUNT DIFFERS fail in the reference pass of packs/finance/skills/reconcile/scripts/reconcile.py.
- **report-tie-out:** checker fixed: Fixed a silent sign error in money() in packs/finance/skills/report-tie-out/scripts/report_tie_out.py.
- **sanctions-screen-test:** checker fixed: I made one change, in packs/finance/skills/sanctions-screen-test/scripts/sanctions_screen_test.py.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
