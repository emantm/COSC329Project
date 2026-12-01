# Verification record · December 1, 2026

- **24/24 local tests passed**: 21 unit tests and 3 corpus/model integration tests.
- A clean source copy with no corpus or model artifacts passed the 21 unit tests;
  its 3 optional integration tests were skipped as expected.
- In that clean copy, a fresh download, training run, and complete evaluation
  reproduced the dataset-lock hash, prompt-list hash, all 21 configurations'
  non-timing metrics, and **all 6,300 saved predictions exactly**. Timing varies.
- Python compilation and JavaScript syntax checks passed.
- Saved predictions independently reproduce all reported exact-match counts.
- Browser checks passed for loading the ten-source list, comparing AST and word
  n=6, completing `ret` to `return` by clicking and by Tab, and switching Model B
  to letter n=4. `editor-preview.png` shows the verified local editor.

Commands used:

```sh
python -m copilot.dataset
python -m copilot.train
python -m copilot.evaluate
python -m unittest discover -s tests -v
python editor.py --port 8765
```

Local runtime: Python 3.9.6, tree-sitter 0.23.2, tree-sitter-python 0.23.6.
Remote GitHub workflow results are reported separately from these local checks.
