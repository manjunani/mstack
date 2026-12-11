# mstack-legal: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/legal/tests/scripts/company_calendar_cases.py packs/legal .testrun/<new folder>
python3 packs/legal/tests/scripts/contract_check_cases.py packs/legal .testrun/<new folder>
python3 packs/legal/tests/scripts/privacy_match_cases.py packs/legal .testrun/<new folder>
python3 packs/legal/tests/scripts/terms_check_cases.py packs/legal .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **155 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| company_calendar_cases.py | 37 | 0 |
| contract_check_cases.py | 42 | 0 |
| privacy_match_cases.py | 36 | 0 |
| terms_check_cases.py | 40 | 0 |

`python3 tools/validate.py --strict`: all 4 `legal/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **company-calendar:** checker found nothing to fix.
- **contract-check:** checker fixed: contract_check.py crashed with a traceback (exit 1, which looks like a fail) or gave wrong results when the playbook was valid JSON but the wrong shape.
- **privacy-match:** checker fixed: One real false positive fixed in scripts/privacy_match.py.
- **terms-check:** checker fixed: 1) In scripts/terms_check.py, the cancellation check paired a sentence with the next sentence even when that sentence was in the next section.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
