# mstack-insurance: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/insurance/tests/scripts/claim_completeness_cases.py packs/insurance .testrun/<new folder>
python3 packs/insurance/tests/scripts/policy_rule_check_cases.py packs/insurance .testrun/<new folder>
python3 packs/insurance/tests/scripts/rating_test_cases.py packs/insurance .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **92 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| claim_completeness_cases.py | 32 | 0 |
| policy_rule_check_cases.py | 32 | 0 |
| rating_test_cases.py | 28 | 0 |

`python3 tools/validate.py --strict`: all 3 `insurance/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **claim-completeness:** checker fixed: A claim with no policy start date could pass.
- **policy-rule-check:** checker found nothing to fix.
- **rating-test:** checker fixed: 1) rating_test.py silently skipped engine output rows with a blank case id.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
