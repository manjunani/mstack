# mstack-evolve: what was tested

Date: 2026-12-11. Python 3, macOS, git. Standard library only; nothing installed, no network. No eval was paid for in these checks.

## How to repeat

```
python3 packs/evolve/tests/scripts/skill_evolve_cases.py packs/evolve .testrun/<new folder>
python3 packs/evolve/tests/scripts/skill_forge_cases.py packs/evolve .testrun/<new folder>
python3 packs/evolve/tests/scripts/goal_loop_cases.py packs/evolve .testrun/<new folder>
python3 packs/evolve/tests/scripts/lesson_log_cases.py packs/evolve .testrun/<new folder>
```

Each script builds its own made-up inputs (fake skills, fake eval output, throwaway git repositories, fake transcripts with example.com addresses and split fake keys) in a new folder under the parent it is given, and refuses to run if that folder exists. `python3 tools/run_case_tests.py .testrun/<new folder> evolve` runs all four.

Last run: **227 checks, 0 wrong.**

| Skill | Checks | Wrong |
|---|---|---|
| skill-evolve | 46 | 0 |
| skill-forge | 37 | 0 |
| goal-loop | 81 | 0 |
| lesson-log | 63 | 0 |

`python3 tools/validate.py --strict`: all 4 `evolve/` skills `ok`. `tools/release_check.py`: pass.

The task fixtures were also run by hand with the scripts, and the output matches each regex grader: `skill-evolve` verdict (compare ends `RESULT fail: silence got worse`), test-edit (guard names `packs/demo/tests/greet.json`), missed-prompts (baseline names "say hi to the new hire" and the farewell prompt); `skill-forge` find-repeats (one candidate: vendor statement against purchase orders; runway covered) and all-covered (nothing to do); `goal-loop` already-done (pass at the baseline), failing-tests (pass after one round with the three calc.py fixes, tests untouched), needs-export (blocked at the replan limit, the live export named); `lesson-log` new-lesson (adds L-0003, earlier lines byte for byte the same, check passes) and summary (L-0001 first, seen 3 times; JSON written to a new file).

## What the cases cover

- **skill-evolve:** baseline from results.json plus eval output (failing fire, quiet and task cases with grader explanations, other skills' cases ignored, cost), refusal to overwrite, smoke and partial runs, runs that did not run; measure; compare (a rise with no drop, a drop, partial or missing scores, different case counts, a drop beating partial, nothing rose, different skills); guard (SKILL.md and a new prose reference pass; committed test edits, results.json, the validator, the skill's scripts, a reference the scripts read, another skill and a hook each fail; branch name or --skill; base not a commit; not a repository).
- **skill-forge:** scan groups repeated requests across sessions, leaves out groups an existing skill covers, skips assistant text, tool results, slash commands, side-chain prompts, short replies and resumed-session copies, honours --min, --min-sessions, --since and --covered; redaction of keys, tokens, passwords, emails, URLs and home paths; examples at most 12 words; transcripts unchanged. scaffold writes only new files and refuses existing ones. check runs the real validator and finds to-do markers.
- **goal-loop:** plan, do, check and replan moves with limits, pass only from a done-check run, already-passing baseline, failed steps need a note, replan only after a failure, tampered done-checks or limits block every command, timeouts count as failing and kill the command, missing tools fail, output tail kept short, bad and foreign ledgers.
- **lesson-log:** add, repeat lines that count, ids, list and summary ranking, JSON summary to a new file only, refused secrets, emails, card numbers, long fields, line breaks, bad names and dates, the plugin folder, check finds bad lines by number, appends after a last line with no newline without touching earlier bytes.

## Checker fixes (independent check, 2026-12-11)

Each fix has its own case (marked "checker cases" in the case scripts).

- **skill-evolve guard** (`skills/skill-evolve/scripts/evolve.py`, `cmd_guard`, `judge`, `is_link`):
  - A change committed on the branch and then undone in the working tree and index passed, while the branch still carried it. Guard now also diffs `<base>..HEAD`.
  - A new data file in references/ (for example `thresholds.json`) passed when the scripts did not name it, though a script can read it by pattern. Only prose `.md` files in references/ may change now.
  - A symbolic link in references/ passed. Links (working tree, index or last commit) now fail.
  - `--skill` took a path such as `greet/../other`. It must be a skill name now.
- **skill-evolve compare** (`cmd_compare`): an after run with fewer runs per case than the baseline was only a note; it is now not verified. A baseline file given as the after file is blocked.
- **skill-forge scan** (`skills/skill-forge/scripts/forge.py`, `REDACTIONS`): bare domains with a path (`www.…`, `example.com/…`), URL schemes other than http and ftp (`ssh://`), lower-case Windows home paths (`c:\users\…`), AWS temporary keys (`ASIA…`), Google API keys, Hugging Face tokens, Slack app tokens and `pw:` values were printed in example phrases. All are redacted now.
- **skill-forge scaffold** (`cmd_scaffold`): `--into` could be any pack-shaped folder outside `packs/`, and the pack name was not checked. The resolved folder must now be `packs/<pack>/skills/<name>`, the pack a plain name, and a dangling link at the skill folder or tests file counts as existing.
- **goal-loop** (`skills/goal-loop/scripts/loop.py`):
  - The hash covered only the goal, done-checks, limits and workdir, so a hand-added passing check or a lowered replan counter in the ledger was accepted (a faked pass). A seal over the whole ledger now ends every command blocked after a hand edit.
  - `--timeout nan` crashed `check` with a traceback (exit 1) and `inf` disabled the timeout. Both are blocked at start.
  - Saving wrote `<ledger>.tmp`, overwriting a user's file of that name. It now uses a fresh temporary name.
- **lesson-log** (`skills/lesson-log/scripts/lessons.py`):
  - AWS temporary keys (`ASIA…`), AWS secret keys, Google API keys, Hugging Face tokens and Slack app tokens were accepted. They are refused now.
  - Two adds at once could read the file before either wrote and take the same id; read, decide and append now happen under one lock (eight parallel adds give eight ids).
  - `summary --top 0` or a negative number silently showed the wrong lessons; it is blocked.
- **Descriptions:** lesson-log's "Not for" now names skill-evolve for changing the skill itself, and skill-evolve's quiet list has a lesson-log near miss ("verify got that wrong just now, log it against the skill") instead of the generic "run the test suite". Evals rebuilt with `tools/build_evals.py evolve`.

## Choices

- The goal-loop seal is a plain hash, not a signature: it stops a hand edit and an edit by a tool that does not know the ledger format, not someone who recomputes the hash on purpose. The SKILL.md rule against editing the ledger still carries that part.
- skill-evolve guard allows only `.md` prose in references/, even when the scripts never read the folder. A data file change is a proposal for the owner.
- Lesson secrets are matched by shape. The AWS secret key shape asks for 40 characters with a digit, an upper and a lower case letter and a slash, so ordinary paths pass.

## Not tested

- Real `claude plugin eval` reruns (they cost usage); compare and measure were checked on made-up eval output in the documented shape.
- Baseline and after files live in `.mstack/`, which guard skips; a hand-edited baseline file is not detected.
- Windows home paths whose user name has a space (`C:\Users\John Smith\…`) keep the part after the space; UNC paths are not redacted.
- Secret shapes beyond the listed ones (for example a password with only letters after "token is") are not refused by lesson-log.
- The four evolve skills are not yet in the root `skills.json` (built by `tools/build_map.py`), so the skill map that skill-forge reads does not list them until that is rebuilt.
