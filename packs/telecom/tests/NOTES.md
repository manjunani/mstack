# mstack-telecom: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/telecom/tests/scripts/cdr_reconcile_cases.py packs/telecom .testrun/<new folder>
python3 packs/telecom/tests/scripts/number_format_check_cases.py packs/telecom .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **78 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| cdr_reconcile_cases.py | 43 | 0 |
| number_format_check_cases.py | 35 | 0 |

`python3 tools/validate.py --strict`: all 2 `telecom/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **cdr-reconcile:** checker fixed: There was one bug in summary mode (a billed file with no record ids) in packs/telecom/skills/cdr-reconcile/scripts/cdr_reconcile.py.
- **number-format-check:** checker fixed: Two small fixes, both in packs/telecom/skills/number-format-check/scripts/number_format_check.py, with 2 new checks added to packs/telecom/tests/scripts/number_format_check_cases.py (33 checks became 35).

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
