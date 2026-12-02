# Code Quest verification · December 2, 2026

The working tree passed **50 automated tests** after the suggestion-flow fix. This includes
the original model/data tests, exercise API tests, and the restricted Python runner.
Three corpus/model integration tests require local downloads and training artifacts;
they are skipped when those inputs are absent.

Verified behavior:

- All five intended exercise functions execute real Python and pass their five
  predefined checks: 25 functional examples in total.
- A wrong return value fails the appropriate checks; the zero-game case exposes
  division by zero when its guard is removed.
- Match-points checks cover both branches and equality at the threshold. Bonus
  checks fail when `or` is used in place of the required `and`.
- Unfilled gaps and Python syntax errors produce concise feedback. A syntax error
  caused solely by an inserted word names that word and suggests retrying or Hint;
  separate indentation edits retain syntax/indentation feedback.
- Imports, arbitrary calls, attribute access, while loops, changed signatures,
  top-level effects, unknown exercises, and oversized input are rejected.
- The parent timeout handles a worker that takes too long.
- Unicode comments are accepted without truncating the worker request.
- Raw comparison predictions use the same code prefix for both real models, with
  no suffix supplied. The main game's separate syntax filter checks the whole
  visible function and its bound variables, without executing tests or injecting
  an expected answer. Raw benchmark predictions remain unchanged.
- The welcome route, exercise list, and Python checks remain available when model
  artifacts are missing; suggestion requests explain that state.

Python compilation and whitespace checks passed for the backend files. The command
for the complete local suite is:

```sh
python -m unittest discover -s tests -v
```

The five authored exercises and their 25 examples are teaching/functional checks.
They do **not** replace the original 300-prompt held-out benchmark. The saved model
results, prompt list, and 6,300 prediction records were not changed by this pivot.

Browser verification used a separate headless Chromium context against the local
Python service. The current five-exercise flow verified all 25 checks through the
interface, a wrong answer followed by a correction, hints, real model suggestions,
all 21 comparison options, five completion badges, and restart to a fresh first
exercise. Earlier regression checks also covered saved progress, edits clearing
passed checks, model changes preserving functional results, and delayed responses.

The welcome copy and instructions use plain language. The former promotional
phrases were checked as absent from the rendered page and title. Welcome and game
layouts fit 320, 375, 390, and 1365 pixels without horizontal page overflow. No
browser runtime errors were observed in the exercised flows.

The header uses the original text wordmark and code icon. The welcome page shows
the code-completion illustration. The supplied knight image is retained as an
unused source asset; it is not displayed in the interface or used for the tab icon.
The five exercises and direct instruction copy are unchanged.

The current screenshots are `code-quest-welcome.png` and `code-quest-game.png`.
The older `VERIFICATION.md` and `editor-preview.png` describe the pre-pivot editor.

Retry regression checks also verified replacing an incorrect saved word after a
reload, after revisiting an exercise, and after editing only the keyword. Recovery
requires the exact starter-code prefix and suffix, so custom function-body edits
are preserved. All five corrected functions passed their 25 checks in the browser.
`code-quest-retry.png` shows a corrected first exercise.

Answer-entry regression: previously, typing a new word and selecting Check code
without Add could resubmit the previous source. Check code now applies pending
answer text before capturing the code to submit. Gap clicks focus the answer box,
while Edit code remains the explicit way to change the full function.

The portable browser regression in `tools/test_answer_entry.cjs` passed nine groups
of checks, including all five direct typed answers (25/25 function checks), replacing
an earlier incorrect word, invalid input without stale submission, reset, explicit
Add/Enter, full editing, preserved custom bodies, and delayed-check invalidation.
`code-quest-answer-entry.png` shows a passing direct-entry answer.

The earlier browser checks supplied known answers and missed a usability defect:
raw top-three model predictions offered no passing answer for three exercises.
The main list now ranks the full training vocabulary with the selected models,
then filters candidates using Python syntax and the shared runner constraints.
Raw predictions remain visible as noninteractive text in Compare models.

On December 2, the complete 50-test Python suite passed locally (no skips), and
`tools/test_suggestion_flow.cjs` clicked every displayed main suggestion through
all five exercises in a fresh headless Chromium context. These are observed game
checks, separate from the held-out benchmark:

| Exercise | Displayed word and functional checks passed |
|---|---|
| Win percentage | `return` 5/5; `not` 1/5 |
| Total score | `for` 5/5 |
| Count wins | `if` 5/5 |
| Match points | `else` 5/5 |
| Bonus points | `or` 3/5; `and` 5/5 |

All seven displayed choices executed the checks, with no syntax/runner rejection.
Each exercise had a passing suggestion, and the full game reached five completion
badges. Retaining incorrect but syntactically valid `not` and `or` demonstrates
that the filter does not select choices by functional test outcomes. The browser
test also switched all 21 model options, checked raw comparison rendering, checked
manual entry when filtered choices are empty, and rejected a stale response from
an earlier exercise. No browser runtime errors were observed.

The nine answer-entry regression groups were rerun successfully after this change.
An additional browser check saved `self` in Win percentage, reloaded the page,
replaced it with the displayed `return` choice, and passed all five checks. The
expanded comparison panel fit widths of 320, 375, and 390 pixels without page overflow.
`suggestion-flow-results.json` records the new browser run, and
`code-quest-suggestions.png` shows the last exercise with all five checks passed.
The original benchmark files were not regenerated or modified.

## Demo progress reset

Progress now stays only in the current page's memory. Startup removes the exact
legacy `codequest-progress-v1` key; exercise code, completion flags, and current
exercise are neither loaded from nor written to browser storage. Refresh starts
with exercise 1, zero completed exercises, and the original five starter functions.
Navigation between exercises retains progress during the open page's session.

A focused browser check seeded an old completed save and custom code, verified
automatic cleanup while preserving an unrelated storage entry, completed the first
exercise, navigated away and back, and refreshed. All five starters were restored,
the progress count was zero, and no progress key was recreated in local or session
storage. The complete `test_suggestion_flow.cjs` browser run also passed again:
all five exercises completed, all 21 model options worked, and no browser runtime
errors were observed. This frontend change did not rerun or modify the benchmark.
