# mstack-supply: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/supply/tests/scripts/inventory_reconcile_cases.py packs/supply .testrun/<new folder>
python3 packs/supply/tests/scripts/lead_time_report_cases.py packs/supply .testrun/<new folder>
python3 packs/supply/tests/scripts/lot_trace_cases.py packs/supply .testrun/<new folder>
python3 packs/supply/tests/scripts/shipment_data_check_cases.py packs/supply .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **145 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| inventory_reconcile_cases.py | 37 | 0 |
| lead_time_report_cases.py | 33 | 0 |
| lot_trace_cases.py | 35 | 0 |
| shipment_data_check_cases.py | 40 | 0 |

`python3 tools/validate.py --strict`: all 4 `supply/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **inventory-reconcile:** checker fixed: The script could end in "RESULT pass" after checking nothing.
- **lead-time-report:** checker fixed: Fixed 2 bugs in scripts/lead_time_report.py.
- **lot-trace:** checker fixed: Fixed a silent pass in scripts/lot_trace.py.
- **shipment-data-check:** checker found nothing to fix.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
