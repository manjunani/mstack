# mstack-money: what was tested

Date: 2026-12-10 (0.4.0: runway, invoice-check, unit-economics; 0.5.0: pricing-check, cap-table-check, investor-update-check). Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/money/tests/scripts/runway_cases.py packs/money .testrun/<new folder>
python3 packs/money/tests/scripts/invoice_check_cases.py packs/money .testrun/<new folder>
python3 packs/money/tests/scripts/unit_econ_cases.py packs/money .testrun/<new folder>
python3 packs/money/tests/scripts/pricing_check_cases.py packs/money .testrun/<new folder>
python3 packs/money/tests/scripts/cap_table_cases.py packs/money .testrun/<new folder>
python3 packs/money/tests/scripts/update_check_cases.py packs/money .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists. Each case states the expected exit code and text that must or must not appear.

Last run: **179 checks, 0 wrong.**

| Skill | Checks | Wrong |
|---|---|---|
| runway | 27 | 0 |
| invoice-check | 28 | 0 |
| unit-economics | 32 | 0 |
| pricing-check | 27 | 0 |
| cap-table-check | 33 | 0 |
| investor-update-check | 32 | 0 |

`python3 tools/validate.py --strict`: all 6 `money/` skills `ok`.

## What the cases cover

- **runway:** signed amounts, debit and credit columns, a balance column that adds up and one that does not (fail), `--cash-now`, the window of full months, a partial first and current month left out, rows tagged one-off left out and listed, a business with no net burn (pass, "no run-out date"), a gap month, too few months and unreadable rows (not verified, figure marked UNVERIFIED), `--floor` (fail only when the figure is verified), missing columns, no cash figure and an `.xlsx` file (blocked).
- **invoice-check:** a clean series (pass), a gap and a duplicate number, a wrong line total, a wrong invoice total, a one-cent rounding difference (listed, not a failure), a tax code with no rate (not verified), a due date before the issue date, due dates worked out from `--terms`, overdue unpaid invoices (listed only), a folder of `.json` invoices, columns that cannot be mapped (blocked, columns printed) and `--map`.
- **unit-economics:** a healthy table with known answers (CAC 300.00, gross margin 80.00%, LTV:CAC 15.48, payback 3.88 months), zero churn and zero new customers (figure withheld, not verified), too few periods, months mixed with quarters, more churned than active and negative values (fail), `--target` met and missed, a missing column (blocked) and `--map`.
- **pricing-check:** a tier cheaper than the one below it, a limit that shrinks, a dropped feature, a stated annual discount that does not match (20% stated, 16.67% real), per-seat ladder, gross margin below the user's floor, mixed currencies (blocked), a free plan, unreadable prices (not verified). A clean ladder passes.
- **cap-table-check:** class totals against issued and authorised, options against the pool, exercised against granted, vesting with and without a cliff on a fixed date, fully diluted percentages against stated ones, a round's price (pre-money / pre-round fully diluted shares), new shares rounded down, post-money, an option pool top-up before the round, dilution per holder, and a SAFE without conversion terms (not verified, never guessed).
- **investor-update-check:** figures written as $1.2M, 1,200,000, 12% and "18 months" matched at the precision written, ARR against MRR x 12, runway against cash / burn, month-on-month and year-on-year growth, churn from the month before, the same metric written twice, a figure with no column in the sheet (not verified), claim words listed as not checked, a month missing from the sheet (blocked). Bugs the cases caught and that are fixed: a figure paired with the wrong metric across a comma, and a number inside "lost 6 customers" missed.

## Choices

- No real tax rates ship. `invoice-check` checks the maths against the rate written on a line or in the user's own rates file; `references/tax-rates.json` holds made-up codes only, marked unverified.
- Rules of thumb in `unit-economics` (LTV:CAC 3, payback 12 months) are printed for information, marked unverified, and never fail a run. Only the user's own `--target` can fail it.
- `cap-table-check` treats a rounds file as a pro forma on top of the current table; a round already in the table is not put in the rounds file again.
- `investor-update-check` checks money metrics against one monthly sheet. Figures that come from queries are `number-trace`'s job (data pack).
- Spreadsheets are read as CSV exports. The skills point to `sheet-audit` (data pack) for the workbook itself, without depending on its files.

## Not tested

- Real bank exports from specific banks. Column names are matched by common words; other layouts need the column flags or `--map`.
- Very large files (tens of thousands of rows).

## Eval notes (0.5.0)

Every task scored higher with the skill than without. In a few tasks the reply with the skill still missed one grader in some runs: it described the problems without naming the end state word (`investor-update-check` wrong-figures, `outreach-check` cold-email, `cap-table-check` round-price), or the judge wanted one more figure named. These are recorded as measured, not reworded to pass.
