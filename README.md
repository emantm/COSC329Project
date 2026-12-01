# COSC 329 · Sports Mini-Copilot

A small Python code-completion experiment using **exactly 10 distinct sports-related
GitHub projects**: **7 training projects and 3 held-out test projects**. The assignment
baseline is preserved in `baseline/Assignment-Copilot.zip`; its local HTTP server and
testing approach are adapted into the code editor.

The project implements letter and word n-grams for **every n from 1 to 10**, add-one
smoothing with suffix backoff, and one tolerant Tree-sitter syntax-context model.
All **21 configurations** are evaluated on the same held-out identifier/keyword
completion positions. The editor compares any two configurations side by side.

## Setup and run

Use Python **3.9–3.12** and Git. These commands work on macOS/Linux; on Windows use
`.venv\Scripts\activate` in place of the activation command.

```sh
git clone https://github.com/emantm/COSC329Project.git
cd COSC329Project
git switch codex/sports-mini-copilot
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m copilot.dataset
python -m copilot.train
python -m copilot.evaluate
python editor.py --open
```

Open **http://127.0.0.1:8765/** if the browser does not open automatically. Keep the
terminal running. Stop with Ctrl+C; use `--port 8766` if necessary. On macOS, after
setup and training, double-click `Start Mini Copilot.command` to open the editor.
The HTML needs the Python server; opening it directly does not run the models.

The initial download requires internet access. After the dataset and dependencies
are downloaded, training, evaluation, and editing work offline. No API keys,
neural models, sports API access, or installation of the ten source libraries is
needed. Upstream code is read as text and is never imported or executed.

## Use the editor

1. Type Python or open a `.py` file. Put the cursor where you want a suggestion.
2. Choose Model A and Model B, or keep the measured defaults: **AST** and **word n=6**.
3. Click **Compare models**; suggestions also update while typing.
4. Click a suggestion to insert the missing part of the identifier. Tab accepts
   Model A's first suggestion; Ctrl+Space refreshes both models.
5. Use **Save file** to download your edited code.

Try typing `def score(team):` followed by an indented `ret`: both models can suggest
`return`. The editor does not run code or promise correct Python programs. Suggested
names come from the 256 most frequent training identifiers and keywords.

## Dataset and measured results

The source list, pinned source links, licenses, and split are in **[DATASET.md](DATASET.md)**.
The machine-readable lock lists every selected file, immutable revision, SHA256,
and Git blob hash. It contains exactly ten repositories, with 78 selected Python
files: 56 for training and 22 for testing. This is a reproducible sample from ten
projects, not an evaluation of all their source files.

The recorded run used **300 held-out prompts**, 100 per test project. **AST and word
n=6 both achieved 48/300 exact matches (16%)**. AST's mean edit distance was **5.483**;
word n=6's was **5.890**. Candidate coverage was **53.3%**, which limits attainable
accuracy. These are measured small-corpus results, not general coding performance.

- [All 21 results](results/RESULTS.md), [CSV](results/evaluation.csv), and [JSON](results/evaluation.json)
- [Prompt positions and expected identifiers](results/cases.json)
- [Every model's predictions](results/predictions.jsonl)
- [Verification record](results/VERIFICATION.md) and [editor preview](results/editor-preview.png)
- [Protocol, assignment coverage, and limitations](REPORT.md)
- [Baseline inspection and attribution](baseline/README.md)

Re-running evaluation writes fresh results and timings. Editor defaults are selected
descriptively from that comparison, so their scores are not an independent estimate
after model selection. The held-out projects never contribute model counts or the
candidate vocabulary.

## Checks

```sh
python -m unittest discover -s tests -v
```

Unit tests run without downloading the corpus or training artifacts. The dataset
command additionally validates downloads, licenses, split membership, and exact
file/token-sequence duplicates across the split. Trained local model files live in
`artifacts/`; corpus files live in `data/corpus/`. Both are excluded from Git and
rebuilt using the commands above. Only load model artifacts you trained yourself.

The GitHub workflow runs unit tests on Python 3.9 and 3.12. Local verification used
Python 3.9.6; remote workflow outcomes are separate from those local checks.
