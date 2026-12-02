# COSC 329 · Code Quest

Code Quest is a Python code-completion game with five exercises and a mini-copilot.
A welcome page explains the game before the first exercise. Players fill one missing
word, check the code against real Python examples, and use hints when they need help.

The research behind the game uses **exactly 10 distinct sports-related GitHub
projects**: **7 training projects and 3 held-out test projects**. It implements
letter and word n-grams for **every n from 1 to 10**, add-one smoothing with suffix
backoff, and one tolerant Tree-sitter syntax-context model. All **21 configurations**
are available in the optional model comparison panel.

## Open the game

Use Python **3.9–3.12** and Git. These commands work on macOS/Linux; on Windows use
`.venv\Scripts\activate` in place of the activation command.

```sh
git clone https://github.com/emantm/COSC329Project.git
cd COSC329Project
git switch codex/sports-mini-copilot
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python editor.py --open
```

Open **http://127.0.0.1:8765/** if the browser does not open automatically. Keep the
terminal running. Stop with Ctrl+C; use `--port 8766` if the port is already in use.
The welcome page and exercise checks work before model training. When model files
are missing, players can use the written hints, enter their own word, and check the
code; model suggestions become available after the training steps below.

On macOS, after installing the dependencies, double-click
`Start Mini Copilot.command` to launch the game. Opening `index.html` directly does
not start its Python services.

## Play Code Quest

1. Read the welcome page's three steps, then click **Start exercises**.
2. Find the gap marked `___`. Click a suggested word or type one under
   **Or type your own word**. Clicking the gap focuses that answer box.
3. Click **Check code** to apply the word you typed and run five examples of the
   exercise's function. **Add** is optional if you only want to preview the word
   in the code first. Each result shows the expected and actual output.
4. Use **Hint**, try a different word, or choose **Edit code** to
   adjust the function. You can replace a word when revisiting an exercise during
   the current session. **Reset exercise** restores its starter code.
5. After all five checks pass, continue with **Next exercise**. Finishing all five
   exercises opens the completion page.

The five exercises are **Win percentage**, **Total score**, **Count wins**,
**Match points**, and **Bonus points**. They cover `return`, `for`, `if`, `else`,
and `and`. Their starter code, hints, explanations, and test examples are authored teaching material in `copilot/missions.py`.

The main suggestions are ranked by the selected models, then filtered to words
that form valid Python in the displayed function and use its defined variables.
This filter reads the whole visible function but does not run the exercise tests
or insert the expected answer. For example, both `and` and `or` fit the Bonus
points statement; running the checks shows which produces the required result.
Written hints explain the relevant keyword. Progress and edited code last only
while the page is open. Refreshing starts a fresh demo with zero completed
exercises and the original starter code. Old progress from earlier builds is
cleared automatically; no exercise progress is written to browser storage.

**Compare models** opens two model selectors without interrupting the game.
It displays each model's raw, unfiltered predictions as text for comparison.
The recorded defaults are **AST** and **word n=6**; each selector includes all 21
configurations. **About the project** contains the ten-source list and the saved
model benchmark. Technical settings are optional for playing the exercises.

## Train the copilot and reproduce its benchmark

Stop the server, then run these commands with the virtual environment active:

```sh
python -m copilot.dataset
python -m copilot.train
python -m copilot.evaluate
python editor.py --open
```

The dataset command downloads only the exact source files recorded in the lock and
verifies their checksums. Training fits the models using only the seven training
projects. Evaluation writes fresh results for all 21 configurations using the same
held-out completion positions. Restarting the server loads the trained models.

The initial source/dependency downloads require internet access. After that, the
game, training, and evaluation work offline. No API keys, neural models, sports API
access, or installation of the ten source libraries is needed. Corpus files are
read as text and are never imported or executed. Only the player's short exercise
function is executed during an exercise check, in the restricted child process
explained in REPORT.md.

## Dataset and measured results

[DATASET.md](DATASET.md) lists the ten sources, fixed revisions, licenses, and split.
The lock records every selected file, its source link, SHA256, and Git blob hash.
The bounded sample contains 78 complete Python files: 56 for training and 22 for
testing. It is a sample from ten projects, rather than all of their source code.

The original benchmark contains **300 held-out completion prompts**, 100 per test
project. **AST and word n=6 both achieved 48/300 exact matches (16%)**. AST's mean
edit distance was **5.483**; word n=6's was **5.890**. The 256-name candidate
vocabulary covered **53.3%** of targets. These recorded measurements are unchanged
by the game redesign.

The **five authored game exercises and their 25 functional checks are a separate
teaching demonstration**. Passing them does not measure model accuracy or replace
the 300-prompt benchmark. Hints and manual answers can help a player finish even
when a model's guesses are wrong.

- [All 21 benchmark results](results/RESULTS.md), [CSV](results/evaluation.csv), and [JSON](results/evaluation.json)
- [Benchmark prompt positions](results/cases.json) and [all 6,300 predictions](results/predictions.jsonl)
- [Code Quest verification](results/CODE_QUEST_VERIFICATION.md), [welcome preview](results/code-quest-welcome.png), and [game preview](results/code-quest-game.png)
- [Original experiment verification](results/VERIFICATION.md); its screenshot shows the earlier editor
- [Protocol, implementation, and limitations](REPORT.md)
- [Preserved baseline and attribution](baseline/README.md)

Model defaults were selected descriptively from the original test comparison.
Their reported scores are not an independent estimate after selection. Re-running
`copilot.evaluate` replaces benchmark outputs; playing exercises does not.

## Checks

```sh
python -m unittest discover -s tests -v
```

The current local working tree passed **50 automated tests**, including model,
dataset, HTTP, and exercise-runner checks. Three corpus/model integration tests
require the downloaded dataset and training artifacts; they are skipped when those
inputs are absent. The remaining tests do not require a corpus download.

For optional browser regression checks, start the server with trained models and
run `node tools/test_answer_entry.cjs http://127.0.0.1:8765` and
`node tools/test_suggestion_flow.cjs http://127.0.0.1:8765` using a development
installation of Playwright. The second script plays all five exercises by clicking
every displayed suggestion, checks that each exercise can be completed, and
compares all 21 model options. Script headers document optional module/browser
paths. Playwright is not required to play the game.

Corpus downloads live in `data/corpus/`; locally trained artifacts live in
`artifacts/`. Both are excluded from Git and reconstructed using the commands above.
Only load model artifacts you generated yourself. The GitHub workflow runs tests
on Python 3.9 and 3.12; remote workflow outcomes are separate from local results.
