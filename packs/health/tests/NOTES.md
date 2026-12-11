# mstack-health: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/health/tests/scripts/code_set_check_cases.py packs/health .testrun/<new folder>
python3 packs/health/tests/scripts/fhir_validate_cases.py packs/health .testrun/<new folder>
python3 packs/health/tests/scripts/hl7_check_cases.py packs/health .testrun/<new folder>
python3 packs/health/tests/scripts/phi_scan_cases.py packs/health .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **143 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| code_set_check_cases.py | 34 | 0 |
| fhir_validate_cases.py | 42 | 0 |
| hl7_check_cases.py | 34 | 0 |
| phi_scan_cases.py | 33 | 0 |

`python3 tools/validate.py --strict`: all 4 `health/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **code-set-check:** checker fixed: Version matching in scripts/code_set_check.py treated a list labelled "FY2026" as a different version from a stated "2026", because letters counted as a boundary.
- **fhir-validate:** checker fixed: 1) Conditional references (e.g.
- **hl7-check:** checker fixed: One real bug, now fixed.
- **phi-scan:** checker found nothing to fix.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
