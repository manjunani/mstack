# mstack-people: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/people/tests/scripts/interview_kit_check_cases.py packs/people .testrun/<new folder>
python3 packs/people/tests/scripts/job_post_check_cases.py packs/people .testrun/<new folder>
python3 packs/people/tests/scripts/offer_check_cases.py packs/people .testrun/<new folder>
python3 packs/people/tests/scripts/onboarding_check_cases.py packs/people .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **142 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| interview_kit_check_cases.py | 35 | 0 |
| job_post_check_cases.py | 37 | 0 |
| offer_check_cases.py | 32 | 0 |
| onboarding_check_cases.py | 38 | 0 |

`python3 tools/validate.py --strict`: all 4 `people/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **interview-kit-check:** checker fixed: Fixed a false failure in scripts/interview_kit_check.py.
- **job-post-check:** checker fixed: Fixed one bug in scripts/job_post_check.py.
- **offer-check:** checker fixed: A malformed bands file crashed the script.
- **onboarding-check:** checker fixed: A malformed role template used to crash the script or give a false pass.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
