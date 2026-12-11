# mstack-compliance: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/compliance/tests/scripts/access_review_cases.py packs/compliance .testrun/<new folder>
python3 packs/compliance/tests/scripts/control_evidence_cases.py packs/compliance .testrun/<new folder>
python3 packs/compliance/tests/scripts/policy_coverage_cases.py packs/compliance .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **108 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| access_review_cases.py | 35 | 0 |
| control_evidence_cases.py | 36 | 0 |
| policy_coverage_cases.py | 37 | 0 |

`python3 tools/validate.py --strict`: all 3 `compliance/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **access-review:** checker found nothing to fix.
- **control-evidence:** checker fixed: Fixed two false results in scripts/control_evidence.py.
- **policy-coverage:** checker found nothing to fix.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
