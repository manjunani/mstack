# mstack-payments: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/payments/tests/scripts/card_scan_cases.py packs/payments .testrun/<new folder>
python3 packs/payments/tests/scripts/idempotency_check_cases.py packs/payments .testrun/<new folder>
python3 packs/payments/tests/scripts/settlement_reconcile_cases.py packs/payments .testrun/<new folder>
python3 packs/payments/tests/scripts/webhook_replay_cases.py packs/payments .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **143 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| card_scan_cases.py | 37 | 0 |
| idempotency_check_cases.py | 37 | 0 |
| settlement_reconcile_cases.py | 38 | 0 |
| webhook_replay_cases.py | 31 | 0 |

`python3 tools/validate.py --strict`: all 4 `payments/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **card-data-scan:** checker found nothing to fix.
- **idempotency-check:** checker fixed: I made three fixes in packs/payments/skills/idempotency-check/scripts/idempotency_check.py.
- **settlement-reconcile:** checker fixed: Bank deposits were matched to a payout when the reference contained the payout id anywhere in the text, so payout po_1 would also pick up a bank row for po_12.
- **webhook-replay:** checker found nothing to fix.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
