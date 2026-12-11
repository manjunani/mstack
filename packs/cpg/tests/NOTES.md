# mstack-cpg: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/cpg/tests/scripts/forecast_backtest_cases.py packs/cpg .testrun/<new folder>
python3 packs/cpg/tests/scripts/nutrition_label_check_cases.py packs/cpg .testrun/<new folder>
python3 packs/cpg/tests/scripts/planogram_check_cases.py packs/cpg .testrun/<new folder>
python3 packs/cpg/tests/scripts/price_pack_check_cases.py packs/cpg .testrun/<new folder>
python3 packs/cpg/tests/scripts/product_data_check_cases.py packs/cpg .testrun/<new folder>
python3 packs/cpg/tests/scripts/retail_claim_check_cases.py packs/cpg .testrun/<new folder>
python3 packs/cpg/tests/scripts/trade_spend_reconcile_cases.py packs/cpg .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **217 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| forecast_backtest_cases.py | 28 | 0 |
| nutrition_label_check_cases.py | 34 | 0 |
| planogram_check_cases.py | 31 | 0 |
| price_pack_check_cases.py | 29 | 0 |
| product_data_check_cases.py | 33 | 0 |
| retail_claim_check_cases.py | 33 | 0 |
| trade_spend_reconcile_cases.py | 29 | 0 |

`python3 tools/validate.py --strict`: all 7 `cpg/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **forecast-backtest:** checker fixed: 1) scripts/forecast_backtest.py crashed with a traceback on a non-UTF-8 CSV, such as a Latin-1 Excel export.
- **nutrition-label-check:** checker fixed: Found one real bug and fixed it.
- **planogram-check:** checker fixed: Fixed a false fail in packs/cpg/skills/planogram-check/scripts/planogram_check.py.
- **price-pack-check:** checker found nothing to fix.
- **product-data-check:** checker fixed: A JSON feed whose top level was not a list or object, such as a bare number or {"products": 5}, crashed the script with a TypeError traceback.
- **retail-claim-check:** checker fixed: 1) A nutrient value of NaN or inf in the product data crashed scripts/retail_claim_check.py with a decimal.InvalidOperation traceback.
- **trade-spend-reconcile:** checker found nothing to fix.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
