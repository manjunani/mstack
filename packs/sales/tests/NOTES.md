# mstack-sales: what was tested

Date: 2026-12-10. Python 3, macOS. Standard library only; nothing installed, no network. Nothing is ever sent.

## How to repeat

```
python3 packs/sales/tests/scripts/lead_check_cases.py packs/sales .testrun/<new folder>
python3 packs/sales/tests/scripts/pipeline_check_cases.py packs/sales .testrun/<new folder>
python3 packs/sales/tests/scripts/outreach_check_cases.py packs/sales .testrun/<new folder>
python3 packs/sales/tests/scripts/proposal_check_cases.py packs/sales .testrun/<new folder>
```

Each script builds its own made-up fixtures (example.com addresses, invented companies) in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **127 checks, 0 wrong.**

| Skill | Checks | Wrong |
|---|---|---|
| lead-list-check | 29 | 0 |
| pipeline-check | 34 | 0 |
| outreach-check | 32 | 0 |
| proposal-check | 32 | 0 |

`python3 tools/validate.py --strict`: all 4 `sales/` skills `ok`.

## What the cases cover

- **lead-list-check:** duplicate emails (case and spaces ignored), malformed addresses, no source, a missing or unknown lawful basis, leads on a do-not-contact file (email, `@domain` or bare domain) or marked opted out, role addresses and free-mail domains (warnings), legitimate interest in a listed country (warning), no do-not-contact list given (not verified), `--clean` writing a new file and refusing an existing one.
- **pipeline-check:** missing stage, amount, close date or next step, slipped close dates, overdue next steps, stale deals, closed deals left out, unknown stages (not verified, not weighted), weighted forecast per month and per owner with known totals, mixed currencies (blocked without `--currency`), ambiguous day and month dates. Bugs the cases caught and that are fixed: "about 40k" read as 40, and dates read with different formats in different columns.
- **outreach-check:** placeholders in several styles, blank merge values per recipient, TODO and XXX, no subject, no unsubscribe line, no postal address, link text that shows a different domain from the link, http links and spam phrases (warnings), sends per day over a limit from a schedule or a sequence, merge tags the sending tool fills (unsubscribe, address) accepted.
- **proposal-check:** SKUs not on the price list, discounts over the limit, prices below the floor, an approved discount, line, subtotal, tax and total maths, a Markdown proposal with a table, a passed or missing expiry date, missing payment terms, mixed currencies (blocked), `.pdf` and `.docx` (blocked, export first).

## Choices

- Consent bases, role addresses, free-mail domains, countries that need consent, spam phrases, stage probabilities and the stale-deal limit live in dated `references/` files marked unverified. They are examples to replace with the user's own rules, not legal rule sets.
- No skill sends email, calls a CRM or looks up DNS. `mail-domain-check` (growth pack) covers sending-domain records.

## Not tested

- Exports from specific CRMs and sending tools. Columns are found by common names; other layouts need `--map`.

## Eval notes (0.5.0)

Every task scored higher with the skill than without. In a few tasks the reply with the skill still missed one grader in some runs: it described the problems without naming the end state word (`investor-update-check` wrong-figures, `outreach-check` cold-email, `cap-table-check` round-price), or the judge wanted one more figure named. These are recorded as measured, not reworded to pass.
