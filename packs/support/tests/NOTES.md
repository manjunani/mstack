# mstack-support: what was tested

Date: 2026-12-11. Python 3, macOS. Standard library only; nothing installed, no network.

## How to repeat

```
python3 packs/support/tests/scripts/feedback_themes_cases.py packs/support .testrun/<new folder>
python3 packs/support/tests/scripts/help_docs_check_cases.py packs/support .testrun/<new folder>
python3 packs/support/tests/scripts/reply_check_cases.py packs/support .testrun/<new folder>
python3 packs/support/tests/scripts/ticket_triage_cases.py packs/support .testrun/<new folder>
```

Each script builds its own made-up fixtures in a new folder under the parent it is given and refuses to run if that folder exists.

Last run: **134 checks, 0 wrong.**

| Case script | Checks | Wrong |
|---|---|---|
| feedback_themes_cases.py | 33 | 0 |
| help_docs_check_cases.py | 27 | 0 |
| reply_check_cases.py | 38 | 0 |
| ticket_triage_cases.py | 36 | 0 |

`python3 tools/validate.py --strict`: all 4 `support/` skills `ok`.

## How each skill was checked

Each skill was written by one agent and then checked by a second agent that had not written it. The checker ran the case script into a new folder, ran the script on both task fixtures and compared the output with the graders, read the script against standard/RULES.md, and fixed what it found.

- **feedback-themes:** checker fixed: Bug: a value that is not a number for --max-unthemed or --rise-points, such as --max-unthemed abc, crashed with a decimal.InvalidOperation traceback and exit 1.
- **help-docs-check:** checker fixed: Fixed a false failure in scripts/help_docs_check.py: a bold name written as a Markdown link, such as **[Export to CSV](#export)**, was checked as "[Export to CSV]", brackets included, so it never matched the strings file.
- **reply-check:** checker fixed: 1) False fail on delivery wording: a sentence like "We dispatched your order today and it arrives in 3 to 5 business days" failed as a 0-day delivery promise, because "today" was counted next to the real day span.
- **ticket-triage:** checker fixed: 1) Rounding could hide a breach.

## Choices

- Rules, limits, code lists and thresholds live in dated `references/` files marked `verified: false`. They are examples to replace with the user's own rules, not authoritative rule sets.
- Fixtures are made up: example.com and example.org addresses, invented names and ids.

## Not tested

- Rule values in `references/` against their sources (all marked unverified).
- Real exports from real systems; only made-up fixtures were used.
