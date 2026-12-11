# mstack-edu: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/edu/tests/scripts/course_a11y_check_cases.py packs/edu .testrun/<new folder>
python3 packs/edu/tests/scripts/gradebook_check_cases.py packs/edu .testrun/<new folder>
python3 packs/edu/tests/scripts/rubric_check_cases.py packs/edu .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **125 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| course_a11y_check_cases.py | 47 | 0 |
| gradebook_check_cases.py | 37 | 0 |
| rubric_check_cases.py | 41 | 0 |

`python3 tools/validate.py --strict`: all 3 `edu/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **course-a11y-check:** checker found nothing to fix.
- **gradebook-check:** checker found nothing to fix.
- **rubric-check:** checker fixed: Fraction weights (all 1 or less) that add up to less than 1, for example 0.2 x 4 = 0.8, were reported as "weights add up to 0.8 percent, not 100".

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
