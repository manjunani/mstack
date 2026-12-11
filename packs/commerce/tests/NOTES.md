# mstack-commerce: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/commerce/tests/scripts/catalog_check_cases.py packs/commerce .testrun/<new folder>
python3 packs/commerce/tests/scripts/feed_check_cases.py packs/commerce .testrun/<new folder>
python3 packs/commerce/tests/scripts/order_flow_test_cases.py packs/commerce .testrun/<new folder>
python3 packs/commerce/tests/scripts/price_tax_check_cases.py packs/commerce .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **158 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| catalog_check_cases.py | 42 | 0 |
| feed_check_cases.py | 35 | 0 |
| order_flow_test_cases.py | 35 | 0 |
| price_tax_check_cases.py | 46 | 0 |

`python3 tools/validate.py --strict`: all 4 `commerce/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **catalog-check:** checker fixed: Price parsing in scripts/catalog_check.py accepted values with junk letters as valid prices.
- **feed-check:** checker fixed: feed_check.py crashed with an AttributeError traceback (exit 1, which reads as "fail") when --rules pointed at JSON that was not an object, for example a list.
- **order-flow-test:** checker fixed: 1) Crash: a {{name}} placeholder in an expect value (equals/money) that was never captured raised an uncaught Missing and printed a traceback, with no RESULT line.
- **price-tax-check:** checker fixed: Fixed a bug in the rules loader in scripts/price_tax_check.py.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
