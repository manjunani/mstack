# mstack-money: what was tested

Date: 2026-12-10. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/money/tests/scripts/runway_cases.py packs/money .testrun/<new folder>
python3 packs/money/tests/scripts/invoice_check_cases.py packs/money .testrun/<new folder>
python3 packs/money/tests/scripts/unit_econ_cases.py packs/money .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists. Each case states the expected exit code and text that must or must not appear.

Last run: **87 checks, 0 wrong.**

| Skill | Checks | Wrong |
|---|---|---|
| runway | 27 | 0 |
| invoice-check | 28 | 0 |
| unit-economics | 32 | 0 |

`python3 tools/validate.py --strict`: all 3 `money/` skills `ok`.

## What the cases cover

- **runway:** signed amounts, debit and credit columns, a balance column that adds up and one that does not (fail), `--cash-now`, the window of full months, a partial first and current month left out, rows tagged one-off left out and listed, a business with no net burn (pass, "no run-out date"), a gap month, too few months and unreadable rows (not verified, figure marked UNVERIFIED), `--floor` (fail only when the figure is verified), missing columns, no cash figure and an `.xlsx` file (blocked).
- **invoice-check:** a clean series (pass), a gap and a duplicate number, a wrong line total, a wrong invoice total, a one-cent rounding difference (listed, not a failure), a tax code with no rate (not verified), a due date before the issue date, due dates worked out from `--terms`, overdue unpaid invoices (listed only), a folder of `.json` invoices, columns that cannot be mapped (blocked, columns printed) and `--map`.
- **unit-economics:** a healthy table with known answers (CAC 300.00, gross margin 80.00%, LTV:CAC 15.48, payback 3.88 months), zero churn and zero new customers (figure withheld, not verified), too few periods, months mixed with quarters, more churned than active and negative values (fail), `--target` met and missed, a missing column (blocked) and `--map`.

## Choices

- No real tax rates ship. `invoice-check` checks the maths against the rate written on a line or in the user's own rates file; `references/tax-rates.json` holds made-up codes only, marked unverified.
- Rules of thumb in `unit-economics` (LTV:CAC 3, payback 12 months) are printed for information, marked unverified, and never fail a run. Only the user's own `--target` can fail it.
- Spreadsheets are read as CSV exports. The skills point to `sheet-audit` (data pack) for the workbook itself, without depending on its files.

## Not tested

- Real bank exports from specific banks. Column names are matched by common words; other layouts need the column flags or `--map`.
- Very large files (tens of thousands of rows).
