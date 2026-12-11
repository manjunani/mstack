# mstack-pharma: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/pharma/tests/scripts/audit_trail_check_cases.py packs/pharma .testrun/<new folder>
python3 packs/pharma/tests/scripts/batch_record_check_cases.py packs/pharma .testrun/<new folder>
python3 packs/pharma/tests/scripts/cdisc_check_cases.py packs/pharma .testrun/<new folder>
python3 packs/pharma/tests/scripts/label_claim_check_cases.py packs/pharma .testrun/<new folder>
python3 packs/pharma/tests/scripts/pv_case_check_cases.py packs/pharma .testrun/<new folder>
python3 packs/pharma/tests/scripts/stability_trend_cases.py packs/pharma .testrun/<new folder>
python3 packs/pharma/tests/scripts/validation_pack_cases.py packs/pharma .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **239 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| audit_trail_check_cases.py | 30 | 0 |
| batch_record_check_cases.py | 31 | 0 |
| cdisc_check_cases.py | 36 | 0 |
| label_claim_check_cases.py | 36 | 0 |
| pv_case_check_cases.py | 38 | 0 |
| stability_trend_cases.py | 27 | 0 |
| validation_pack_cases.py | 41 | 0 |

`python3 tools/validate.py --strict`: all 7 `pharma/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **audit-trail-check:** checker fixed: Two files changed.
- **batch-record-check:** checker fixed: Fixed one real bug in scripts/batch_record_check.py.
- **cdisc-check:** checker fixed: I made three fixes in skills/cdisc-check/scripts/cdisc_check.py and added a case for each in tests/scripts/cdisc_check_cases.py:
1.
- **label-claim-check:** checker fixed: Probing found three gaps where wrong copy passed: (1) a flipped negation passed as an exact match ("Zorvelin is not a once-daily tablet." matched C1).
- **pv-case-check:** checker fixed: Fixed two bugs in the clock logic in packs/pharma/skills/pv-case-check/scripts/pv_case_check.py.
- **stability-trend:** checker fixed: A censored result written "<x" for an attribute with a lower limit was passed by the spec check unless x was at or below the limit.
- **validation-pack:** checker fixed: Two fixes in scripts/validation_pack.py, each with a new case in tests/scripts/validation_pack_cases.py.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
