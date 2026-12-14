# COSC 329 · Mini-Copilot

Mini-Copilot is a Python code editor with autocomplete. As you type, two models
suggest what comes next at the cursor: the rest of the word you are typing, or the
next piece of code (a name, keyword, operator, bracket or literal), with a short
continuation when the model is confident. The suggestion appears as grey text at
the cursor; **Tab** accepts it.

The models are trained on **exactly 10 distinct sports-related GitHub projects**:
**7 training projects and 3 held-out test projects**. The project implements letter
and word n-grams for **every n from 1 to 10** (add-one smoothing with suffix
backoff) and one error-tolerant Tree-sitter syntax-tree (AST) model. All **21
configurations** can be selected and compared side by side in the editor.

![The Mini-Copilot editor](results/editor-autocomplete.png)

**Contents:** [Project status](#project-status) · [File structure](#file-structure) ·
[Open the editor](#open-the-editor) · [Use the editor](#use-the-editor) ·
[Reproduce the measurements](#reproduce-the-measurements) ·
[Dataset and results](#dataset-and-measured-results) · [Testing](#testing) ·
[Report](REPORT.md)

## Project status

**All planned features are complete and tested.** Last verified December 13, 2026
(46/46 automated tests and the browser check pass; see
[results/VERIFICATION.md](results/VERIFICATION.md)).

| Planned feature | Status | Where it is shown |
|---|---|---|
| Dataset of exactly 10 sports-related Python projects, 7 train / 3 test | ✅ Done | [DATASET.md](DATASET.md), `python -m copilot.dataset` |
| Letter n-gram models, n = 1..10, with smoothing | ✅ Done | Model selector in the editor; [results/RESULTS.md](results/RESULTS.md) |
| Word n-gram models, n = 1..10, with smoothing | ✅ Done | Same as above |
| Error-tolerant AST model (Tree-sitter) | ✅ Done | Editor Inspector shows the syntax path and grammar recovery |
| Code autocompletion: finish the word, predict the next code, Tab to accept | ✅ Done | The editor; screenshot above |
| Compare two models side by side, with an Inspector explaining each prediction | ✅ Done | Model A / Model B cards |
| Evaluation: accuracy and edit distance for all 21 configurations | ✅ Done | [results/RESULTS.md](results/RESULTS.md), `python -m copilot.evaluate` |
| Reproducible results and automated tests | ✅ Done | [Testing](#testing), GitHub Actions workflow |

The earlier "Code Quest" exercise game was **removed** in this version because a
fill-in-one-word game did not meet the brief of a code autocompleter. It remains in
the Git history (commit `aea5800`).

**Known bugs and limitations** (none of these stop the editor from working):

- **Weak letter models.** Letter n = 1 and 2 almost never predict the right next
  token (0–5%), and letter n = 1–3 and 10 can treat a short training word as already
  finished (for example, they may not extend `ret` to `return`, because `ret` is
  itself a name in the training code). This is the models' real behaviour, not a
  display error.
- **Library-style suggestions.** The models learned from 56 library files, so they
  favour library idioms such as `self.` and `""` arguments, even in a beginner script.
- **No line breaks.** The token stream has no newline tokens, so models cannot
  predict where a line ends. The editor starts a new line only after a block
  header's `:` and stops a continuation where a new statement seems to begin, which
  is occasionally a token too early or too late.
- **Malformed input.** If the code before the cursor cannot be tokenized (for example,
  an unclosed triple-quoted string), only the part before the problem is used.
- **Speed.** The AST model averages about 43 ms per suggestion, against 3–11 ms for
  n-grams; this is not noticeable while typing.
- **Not measured.** The boost for names already written in your file is not shown to
  help on the benchmark's long library files (about ±1 point); it is designed for
  small files a user writes.

## File structure

```text
COSC329Project/
├── index.html, app.js, styles.css  Editor page: grey suggestion text, Tab to accept,
│                                   two model cards, Inspector, examples, open/save
├── editor.py                       Local web server: serves the page, answers POST /complete
├── copilot/                        The models and the experiment (Python package)
│   ├── dataset.py                  Downloads and verifies the 10 locked projects; 7/3 split; audit
│   ├── tokens.py                   Python tokenizer; strings/numbers become <STR>/<NUM>
│   ├── models.py                   Letter and word n-grams (n = 1..10, add-one + backoff)
│   │                               and the Tree-sitter AST model
│   ├── train.py                    Fits all 21 configurations, saves them to artifacts/
│   ├── autocomplete.py             Turns model predictions into editor suggestions
│   │                               (word completion, next token, spacing, continuation)
│   ├── predict.py                  Identifier ranking used by the identifier benchmark
│   └── evaluate.py                 Runs both benchmarks and writes results/
├── data/
│   ├── sources.lock.json           Exact files, commits, checksums and licenses (the dataset)
│   ├── licenses/                   License notice of each source project
│   └── corpus/                     Downloaded source files (created by copilot.dataset; not in Git)
├── artifacts/                      Trained models (created by copilot.train; not in Git)
├── results/                        Measured results, test prompts, predictions, screenshot,
│                                   verification record
├── tests/                          Automated tests (see Testing)
├── tools/
│   ├── test_editor.cjs             Browser test of the editor (Playwright)
│   └── lock_sources.py             How the dataset lock was created (do not rerun)
├── baseline/                       The supplied starter project, kept unchanged
├── DATASET.md                      The ten projects, licenses and split
├── REPORT.md                       Report: method, training, results and discussion
├── requirements.txt                Python dependencies (pinned)
├── Start Mini Copilot.command      macOS double-click launcher
└── .github/workflows/tests.yml     Runs the tests on every push (Python 3.9 and 3.12)
```

## Open the editor

Use Python **3.9–3.12** and Git. These commands work on macOS/Linux; on Windows use
`.venv\Scripts\activate` in place of the activation command.

```sh
git clone https://github.com/emantm/COSC329Project.git
cd COSC329Project
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m copilot.dataset     # download the locked source files (internet needed once)
python -m copilot.train       # fit all 21 models, about 10 seconds
python editor.py --open
```

Open **http://127.0.0.1:8765/** if the browser does not open automatically. Keep the
terminal running and stop it with Ctrl+C; use `--port 8766` if the port is in use.
On macOS, after installing and training, you can double-click
`Start Mini Copilot.command`. Opening `index.html` directly does not start the
Python service the models run in.

## Use the editor

Type Python in the editor. After a short pause the **active model** (Model A at
first) shows its best suggestion as grey text at the cursor.

| Key | Action |
|---|---|
| **Tab** | Accept the grey suggestion (inserts four spaces when there is none) |
| **Esc** | Dismiss the suggestion; Esc then Tab moves focus out of the editor |
| **Alt + ↓ / ↑** | Show the next or previous alternative in a list at the cursor |
| **Ctrl + Space** | Ask for suggestions again and show the list |
| **Alt + 1 / 2** | Make Model A or Model B the active model |
| **Enter** | New line, keeping the indent and indenting after a `:` |

What a suggestion contains:

- **Finishing a word.** After `ret`, models suggest `urn`. Completions come from words
  the models know (training tokens) and names already written above the cursor,
  ranked by each model's own probability.
- **Predicting the next code.** After `for item in ` or `class Team`, models predict
  the next token of any kind: `(`, `:`, `==`, a name, a keyword, `""` or `0`. A string
  or number literal is inserted as a placeholder and selected so you can type over it.
  After a block header such as `def add(a, b):`, the suggestion starts on a new,
  indented line.
- **A new name.** A name typed right after `def` or `class` is not completed into an
  existing name; the models predict what follows it, usually `(` or `:`.
- **Short continuations.** The *Suggestion length* menu allows up to 4 or 8 tokens
  (or just the next token). A continuation stops when the model is no longer
  confident, at the end of a block header, or where a new statement would begin.

There are no suggestions inside strings or comments, or in the middle of a word.
**Examples…** loads small starting files, **Open** and **Save** read and download
`.py` files in the browser, and your code is kept in this browser's local storage.

### The two model cards and the Inspector

Each card has a model selector (all 21 configurations), its ranked suggestions, and
an Inspector explaining the prediction. Click a suggestion to insert it. Select
*Tab uses this model* to make that card's model the one shown at the cursor.

- **Word and letter n-grams:** the context the model wanted (the previous n−1 tokens
  or characters), the context it actually matched in training, whether it had to
  **back off** to a shorter context, and its probability. For letter models the
  Inspector also shows the probability of the first character.
- **AST:** the syntax path at the cursor (for example
  `identifier ← for_statement (recovered) ← module`), the **grammar recovery**
  status (*parsed*, *recovered* when the parser placed the cursor in an error node
  but the construct could be inferred from its tokens, or *unparsed*), the number of
  parse errors, which context level was used, and the syntax check of its top
  candidates.
- **Names in file:** how much of the model's probability for "some name" was shared
  with names already written above the cursor (a small cache model).
- **Held-out score** for the selected configuration.

Both models see only the code before the cursor. Your code is sent only to the local
Python server and is never executed.

## Reproduce the measurements

```sh
python -m copilot.dataset
python -m copilot.train
python -m copilot.evaluate
```

The dataset command downloads only the exact source files recorded in the lock and
verifies their checksums. Training uses only the seven training projects. Evaluation
runs two protocols on the three held-out projects and writes fresh results for all
21 configurations. Restart the editor after training so it loads the new models.

After the initial downloads, the editor, training and evaluation work offline. No API
keys, neural models, sports API access, or installation of the ten source libraries
is needed. Corpus files are read as text and are never imported or executed.

## Dataset and measured results

[DATASET.md](DATASET.md) lists the ten sources, fixed revisions, licenses and split.
The bounded sample contains 78 complete Python files: 56 for training and 22 for
testing.

**Editor benchmark** (300 held-out positions drawn from every token kind):

| Model | Next token | Next token, top 3 | Finishes a name after 2 typed characters |
|---|---:|---:|---:|
| AST | **43.0%** | **61.3%** | **67.0%** |
| Word n=3 (best word model) | 36.0% | 50.3% | 65.1% |
| Letter n=4 (best letter model) | 24.7% | 47.0% | 64.2% |

**Original identifier benchmark** (300 held-out name positions, fixed 256-name
vocabulary): AST and word n=6 both achieved **48/300 exact matches (16%)**; AST's mean
edit distance was 5.483. This benchmark is unchanged and its 6,300 predictions
reproduce exactly.

- [All 21 configurations for both benchmarks](results/RESULTS.md),
  [editor JSON](results/editor_evaluation.json), [identifier JSON](results/evaluation.json)
  and [CSV](results/evaluation.csv)
- Prompt positions: [editor](results/editor_cases.json), [identifier](results/cases.json);
  [all identifier predictions](results/predictions.jsonl)
- [Verification record](results/VERIFICATION.md)
- [Protocol, implementation and limitations](REPORT.md)
- [Preserved baseline and attribution](baseline/README.md)

Editor defaults (AST and word n=3) were chosen from the test comparison. Their
scores are descriptive, not an independent estimate after selection.

## Testing

The project is tested in three ways, each with its own pass criterion.

| Kind of test | How to run it | Passes when | Result |
|---|---|---|---|
| **Unit and integration tests** (46) | `python -m unittest discover -s tests -v` | Every test passes | **46/46 pass** locally; GitHub Actions passes on Python 3.9 and 3.12 |
| **Model evaluation** on the 3 held-out projects | `python -m copilot.evaluate` | Produces the measured accuracy, top-3 and edit distance for all 21 configurations, and the identifier benchmark reproduces its 6,300 saved predictions exactly | AST: 43.0% next token, 61.3% top 3, 67.0% typed completion ([all rows](results/RESULTS.md)) |
| **Browser test** of the editor | Start the editor, then `node tools/test_editor.cjs http://127.0.0.1:8765` (needs Playwright) | Every scripted check in the real page succeeds with no page errors | Passed ([record](results/VERIFICATION.md), [screenshot](results/editor-autocomplete.png)) |

What each test file covers:

| Test file | Tests | Covers |
|---|---:|---|
| [tests/test_models.py](tests/test_models.py) | 12 | N-gram probabilities sum to 1 for every n, add-one smoothing and backoff, no n-grams across files, n changes predictions, AST parsing of incomplete code and Unicode, tokenizer, edit distance, exactly 21 configurations |
| [tests/test_autocomplete.py](tests/test_autocomplete.py) | 17 | Python spacing and indentation, strings/comments detection, the names-in-file cache, fast ranking equals brute force, AST grammar recovery, every model finishes a word and suggests insertable code, `def` rule, only code before the cursor is used, Inspector fields, literal placeholders |
| [tests/test_dataset.py](tests/test_dataset.py) | 4 | Exactly 10 projects and a 7/3 split, corrupted downloads rejected, unsafe paths rejected, duplicates across train/test rejected |
| [tests/test_editor_server.py](tests/test_editor_server.py) | 9 | Web server routes, the `/complete` request and response, error messages, malformed requests, cross-site requests rejected |
| [tests/test_reproduction.py](tests/test_reproduction.py) | 4 | On the real corpus and trained models: the split, prompts contain no future code, and every trained model finishes `ret` and suggests code |

The four tests in `test_reproduction.py` need the downloaded dataset and trained
models (run `copilot.dataset` and `copilot.train` first); without them they are
skipped, not failed.

**Test data:** the unit tests use small code snippets written inside the test files.
The model evaluation uses the held-out projects listed in [DATASET.md](DATASET.md)
(downloaded by `python -m copilot.dataset`), with the exact prompt positions saved in
[results/editor_cases.json](results/editor_cases.json) and
[results/cases.json](results/cases.json), and every identifier prediction in
[results/predictions.jsonl](results/predictions.jsonl).

Corpus downloads live in `data/corpus/` and trained models in `artifacts/`. Both are
excluded from Git and rebuilt with the commands above. Only load model files you
generated yourself.
