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

## Checks

```sh
python -m unittest discover -s tests -v
```

The local working tree passes **46 automated tests**: models, the autocomplete engine
(spacing, word completion, next-token prediction, the file-name cache, the
before-the-cursor-only rule, strings and comments), dataset handling and the HTTP
server. Four corpus/model integration tests need the downloaded dataset and trained
models and are skipped without them.

For an optional browser check, start the editor with trained models and run
`node tools/test_editor.cjs http://127.0.0.1:8765` with a development installation of
Playwright. It types into the editor, accepts suggestions with Tab and by clicking,
cycles alternatives, switches the active model, and checks the Inspector.

Corpus downloads live in `data/corpus/` and trained models in `artifacts/`. Both are
excluded from Git and rebuilt with the commands above. Only load model files you
generated yourself. The GitHub workflow runs the tests on Python 3.9 and 3.12.
