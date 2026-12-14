# Verification record · December 13, 2026

Autocomplete editor, branch `autocomplete-editor`.

- **46/46 local tests passed** (`python -m unittest discover -s tests -v`), including the
  four corpus/model integration tests, after a fresh dataset download and training run.
- Fresh download: the lock's 78 files verified against SHA256 and Git blob hashes
  (7 training projects / 56 files, 3 test projects / 22 files).
- Training: 3,380 identifier probes and 17,318 next-token probes for the AST model;
  about 11 seconds on this machine.
- Identifier benchmark: re-running `python -m copilot.evaluate` reproduced the
  prompt-list hash, all 21 configurations' non-timing metrics, and **all 6,300 saved
  predictions byte for byte**. Only timing fields changed.
- Editor benchmark: new results in `editor_evaluation.json`, `editor_cases.json` and
  `RESULTS.md` (AST 43.0% next token, 67.0% typed completion).
- Browser check (`node tools/test_editor.cjs`, headless Chromium through Playwright
  1.50.1) passed: finishing `ret` to `return` with Tab, a bracket suggested after
  `def add`, Enter auto-indent after a block header, Inspector rows for AST
  (grammar recovery), word (backoff) and letter (first character) models,
  Alt+↓ alternatives, Esc to dismiss, Alt+2 to switch the active model, clicking a
  suggestion, no suggestions inside a string, and no page errors.
  `editor-autocomplete.png` is the screenshot from that run.

Local runtime: Python 3.9.6, tree-sitter 0.23.2, tree-sitter-python 0.23.6.
Remote GitHub workflow results are reported separately from these local checks.
