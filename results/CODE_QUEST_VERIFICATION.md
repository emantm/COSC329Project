# Code Quest verification · December 1, 2026

The working tree passed **40 automated tests** after the game pivot. This includes
the original model/data tests, mission API tests, and the restricted Python runner.
Three corpus/model integration tests require local downloads and training artifacts;
they are skipped when those inputs are absent.

Verified behavior:

- All three intended mission functions execute real Python and pass their five
  predefined checks: 15 functional examples in total.
- A wrong return value fails the appropriate checks; the zero-game case exposes
  division by zero when its guard is removed.
- Unfilled gaps and Python syntax errors produce concise feedback.
- Imports, arbitrary calls, attribute access, while loops, changed signatures,
  top-level effects, unknown missions, and oversized input are rejected.
- The parent timeout handles a worker that takes too long.
- Unicode comments are accepted without truncating the worker request.
- Mission suggestions use the same code prefix for both real prediction models,
  with no future suffix supplied and no correct keyword inserted into predictions.
- The welcome route, mission list, and Python checks remain available when model
  artifacts are missing; suggestion requests explain that state.

Python compilation and whitespace checks passed for the backend files. The command
for the complete local suite is:

```sh
python -m unittest discover -s tests -v
```

The three authored missions and their 15 examples are teaching/functional checks.
They do **not** replace the original 300-prompt held-out benchmark. The saved model
results, prompt list, and 6,300 prediction records were not changed by this pivot.

Browser verification used a separate headless Chromium context against the running
local Python service. Verified flows included:

- Welcome instructions, start, and navigation back to How to play.
- Genuine model suggestions, all 21 choices in each comparison selector, hints,
  manual keyword entry, and editing the full mission function.
- Wrong-answer feedback followed by a corrected answer and real passing checks.
- All three missions, progression, and the completion screen.
- Reload preserving code/progress; code edits clearing previous passed checks.
- Model-only changes preserving functional results and the Next mission action.
- Delayed-response checks for rapid mission/model changes, navigation during a
  check, and switching models during an unchanged-code check.
- About dialog showing exactly ten source projects and 21 measured benchmark rows.
- Desktop and phone layouts, with no horizontal page overflow at 320, 375, or 390
  pixels and no browser runtime errors in the exercised flows.

The current interface is shown in `code-quest-welcome.png` and
`code-quest-game.png`. The older `VERIFICATION.md` and `editor-preview.png`
describe the pre-pivot editor.
