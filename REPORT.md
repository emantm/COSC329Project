# Mini-Copilot implementation and evaluation

## Assignment scope and baseline

The supplied `Assignment-Copilot.zip` is an assignment-retrieval chatbot with ten
mock coursework exercises, a BM25 JavaScript engine, an HTML interface, a standard
library Python server, and socket-free server tests. It contains no sports source
dataset, n-gram model implementation, or AST completion benchmark. Its existing
chatbot measurements do not describe this project and were not reused as results.

Mini-Copilot keeps that local-browser delivery approach, adapts the server and its
allowlisted asset handling, and extends the same socket-free HTTP testing approach.
The original ZIP is kept unchanged, with its checksum in `baseline/README.md`.

An intermediate version of this project (“Code Quest”) turned the editor into a
fill-in-one-keyword exercise game. That did not meet the brief of a code
autocompleter: the player chose one word for a marked gap rather than writing code
with suggestions. This version replaces the game with an autocompleting editor and
extends the models to predict any next token. The game remains in the Git history.

The available prior conversation specifies the one-person scope below. No separate
assignment rubric was present in the ZIP, so this mapping covers the requirements in
the request and prior chat, not an unseen marking rubric.

| Requirement | Implementation / evidence |
|---|---|
| Exactly 10 Python projects | Ten non-fork sports repositories in `data/sources.lock.json` |
| Reproducible 70/30 project split | Fixed seed 329; 7 complete project groups train, 3 test |
| Letter n-grams n=1..10 | `copilot/models.py`, `NGram('letter')`, all ten reported separately |
| Word n-grams n=1..10 | `NGram('word')`, all ten reported separately |
| Smoothing | Add-one probabilities, explicit unknown symbol, suffix backoff |
| Tolerant AST prediction | Tree-sitter syntax path with error-node recovery, learned from prefix-only probes |
| Code autocompletion | `copilot/autocomplete.py`: word completion and next-token prediction at the cursor, Tab to accept |
| Editor comparing two models | Two model cards with all 21 configurations, suggestions and an Inspector |
| Accuracy and edit distance | Identifier benchmark (exact match, Levenshtein); editor benchmark (next token, typed completion) |
| Measured results and reproducibility | `results/`, pinned inputs, dependency versions and hashes |

## The editor

`index.html`, `app.js` and `styles.css` implement a plain-browser code editor: a
textarea under a syntax-highlighted overlay that also draws the suggestion as grey
“ghost” text at the cursor, with line numbers, auto-indent, file open/save, and
browser-local persistence. After each pause in typing or cursor move, the browser
sends the whole file and the cursor offset to `POST /complete` with the two selected
models. The server uses only the text before the cursor. The response gives each
model's ranked suggestions, the exact text to insert, and Inspector data. Tab
accepts the active model's suggestion and immediately asks for the next, so code
can be written token by token; Alt+↓/↑ cycles alternatives in a list at the cursor.

Each model card shows the Inspector, the equivalent of the explanation in the
course demo: for n-grams, the context the model wanted, the longest context matched
in training, whether it backed off, and the smoothed probability (for letter models
also the first-character probability); for the AST model, the syntax path at the
cursor, grammar-recovery status, parse-error count, context level used, and syntax
check results. Each card also shows the configuration's held-out scores.

## From the models to a suggestion

`copilot/autocomplete.py` turns any of the 21 configurations into editor suggestions.

**Where the cursor is.** No suggestion is made inside a string or comment (a small
scanner tracks quotes, triple quotes, escapes and `#`) or in the middle of a word.
A trailing identifier before the cursor is the *fragment* being typed.

**Finishing a word.** With a fragment, the candidates are known words that start
with it: training tokens plus names already written before the cursor. Each model
scores every candidate at the position where the word starts. The word n-gram uses
its add-one probability after backoff, the letter n-gram uses the product of
character probabilities including the closing word boundary, and the AST model uses
its next-token tables (below). Names in the file add a cache term (30% weight, by
their frequency before the cursor). If the fragment is itself a known word, the
editor finishes it only when an extension is strictly more likely than stopping.
Otherwise the fragment is treated as complete and the next token is predicted after
it. A name typed directly after `def` or `class` is new, so it is never completed
into an existing name.

**Predicting the next token.** Without a fragment (or after a finished one), each
model ranks the next token from an open vocabulary: names, keywords, operators,
brackets and the `<STR>`/`<NUM>` literal placeholders.

- *Word n-grams* find the longest observed context suffix (up to n−1 tokens) and rank
  every symbol by add-one probability there; ties among unseen symbols are broken by
  counts in successively shorter contexts. Only observed symbols are collected, order
  by order, until there are enough candidates. A unit test checks that this matches a
  brute-force ranking over the whole vocabulary.
- *Letter n-grams* generate the next token one character at a time with a beam search
  (width 8, up to 32 characters) until they produce the word-boundary space, so they
  can build words never seen whole. This is the character-level behaviour of the model.
- *The AST model* is described in the Models section.

**File names (cache model).** Code is locally repetitive (Tu et al., *On the
Localness of Software*). The model's top 20 candidates (10 for letter models) are
renormalised, and the share of probability they give to user names is the *name
share*. Half of that share is redistributed over names already written before the
cursor, by frequency. Where the model expects an operator or bracket, the name share
is small and the cache barely acts. The cache is off after a name or literal (two
operands in a row are never valid Python), uses only attribute names after a dot,
is off inside a `def` parameter list, and never offers a class or function its own
name. Chips show this ranking score; the Inspector keeps the model's own probability.

**Formatting and continuation.** Tokens are joined using common Python spacing: no
space before `)`, `,`, `:` or `.`; none between a name and its call bracket; none
around `=` in keyword arguments; a new indented line after a block header's `:`.
Placeholders become `""` (cursor placed inside) or `0` (selected). Each suggestion is
then extended greedily with the same model, up to the length chosen in the editor
(1, 4 or 8 tokens). It stops when the next token's share of the top candidates falls
below 40%, after a block header's `:`, at a literal, at an unmatched closing bracket,
when the model repeats itself, or where a new statement would start. Because the
token stream has no newline tokens, two operands in a row or a statement keyword at
bracket depth 0 is taken as the end of the statement.

## Data and preprocessing

Exactly ten projects were verified through their upstream GitHub metadata, source
trees, complete selected Python files, and root license texts on December 1, 2026.
No forks are included. The selection is a bounded source-code sample: up to eight
files per repository, sorted by SHA256 of path, 300–24,000 bytes each. Test, example,
documentation, vendored-directory and `__init__.py` files are excluded. Files must
decode with Python's declared encoding, tokenize successfully, and have at least
ten lines. Soccerdata has six qualifying selected files. The exact inputs are locked;
normal reproduction does not query moving branches. Some NBA API files contain
repeated/generated endpoint patterns, so this sample is not uniformly handwritten.

The corpus is 517,199 bytes in 78 files. Whole repository identities are assigned
before model fitting: 56 files / 308,228 bytes train, 22 files / 208,971 bytes test.
All files and license notices are checked against SHA256. Source bytes are also
checked against their upstream Git blob SHA. Audit rejects exact file duplicates
and identical lexical token streams across train and test. It does not establish
absence of near-duplicate functions or shared conventions between libraries.

Python `tokenize` preserves identifier and keyword spelling and punctuation.
Comments, indentation, and line-break tokens are omitted; complete string and
number literals become `<STR>` and `<NUM>`. Identifier positions retain original
character offsets. The word model operates on this lexical sequence. The letter
model operates on the same tokens joined by single spaces, including a final
boundary space. Thus 'letter' means characters of normalized Python code, not the
original file's formatting. N-grams do not cross file boundaries.

## Models

Here n is the **total n-gram length**: n=1 has zero context, n=10 has at most nine
preceding symbols. All orders share stored counts, but predictions and metrics use
the specified order. For context h and next symbol x, the probability is
`(count(h,x) + 1) / (count(h) + V)`, with V including one unknown symbol. An unseen
context backs off to its longest observed suffix; seen contexts use add-one
smoothing even for unseen continuations. This avoids zero probabilities without
claiming to solve sparse-data problems. Add-one smoothing over a vocabulary of about
2,000 tokens makes absolute probabilities small even for confident predictions, so
the editor measures confidence relative to the top candidates.

The AST model uses Tree-sitter's error-tolerant concrete syntax tree and its named
nodes as an approximate AST. At a completion position a marker is appended to the
code before the cursor (after a space if the code ends in a name, so the marker never
merges with it) and parsed. Up to four named ancestor types form the *syntax path*.
When the marker lands inside an `ERROR` node, the model recovers the intended
construct from the node's children: a leading keyword (`for`, `if`, `def`, `class`,
`return`, `import`, …) names the statement, an `=` child marks an assignment, and an
unmatched opening bracket marks an argument list, list/subscript or dictionary. These
recovered types appear in the path marked `~` (shown as “recovered” in the Inspector).
A slot with no recognisable construct is reported as unparsed.

Next-token training probes up to 400 evenly spread token positions per training file
(**17,318 examples**), parsing only the code before each position. Counts are kept at
six levels, most specific first: syntax path + previous token; parent node + previous
token; syntax path + previous-token kind; parent node + previous-token kind; syntax
path only; token frequency. The previous-token *kind* maps user names to one class
and keeps keywords and operators exact, so `def add` and `def total` share
statistics. Prediction uses the most specific level observed in training, add-one
probabilities there, and lower levels to break ties. The top 20 candidates are then
checked with the parser: candidates whose insertion does not raise the parse-error
count are listed first.

The original identifier-only components are unchanged and still drive the identifier
benchmark: the 256 most frequent training NAME tokens are the candidate set; word
n-grams rank them by next-token probability; letter n-grams sum log character
probabilities over each candidate plus a boundary space; the AST identifier model
uses up to 64 identifier probes per file (**3,380 examples**) with backoff from
structure+previous token to structure to unigrams, and a parser check of its top 20.

This is a small learned syntax-context frequency model, not a neural model, type
checker, static analysis engine, or AST generator. It can recover incomplete
syntax but cannot guarantee semantic validity, name availability, or valid full
programs. Tree-sitter is loaded explicitly; no silent substitution is used if the
required dependencies are missing.

## Evaluation protocol

### Identifier benchmark (original)

All 21 configurations were fixed before evaluation. For each test repository,
all eligible NAME-token positions in the selected files are ordered by SHA256 of
`repository/path:character_offset`; the first 100 are selected, giving 300 prompts.
Each prompt contains only the code before the target identifier. No character of
the target, future token, or held-out identifier is used to build model counts,
candidate vocabulary, or AST training contexts. Targets absent from the training
candidate set remain in the denominator; coverage is 160/300 (53.33%).

Top-1 accuracy is exact whole-identifier match, including case. Top-3 accuracy
checks the returned list. Edit distance is character Levenshtein distance between
the top prediction and entire expected identifier; empty predictions count as
deletions. JSON/CSV also report normalized distance and macro project accuracy.
Equal numbers of cases make micro and macro accuracy equal in this run. A
per-project breakdown and every prediction are retained for inspection.

The highest observed accuracy is **48/300 (16%)**, reached by AST and word n=6..10.
AST has the lower mean edit distance among those ties (**5.483**, versus **5.890**
for word n=6). Letter n=4 reaches **35/300 (11.67%)**, the highest letter-model
accuracy. Letter n=3 has the smallest overall mean edit distance (**5.417**),
showing that the metrics can favor different configurations. The full twenty-one
rows are in `results/RESULTS.md` and are generated by the evaluator, not hand-filled.

This benchmark previously also chose the editor defaults (AST and word n=6); the
editor now uses the editor benchmark below. Choosing defaults from a test comparison
is descriptive model selection, **not an independent estimate of the selected
system**. No hyperparameter tuning or corpus changes were made using these scores.
The extensions in this version add new tables and methods but leave this protocol's
code paths unchanged: re-running it reproduces all 6,300 saved predictions exactly.

The run used Python 3.9.6, tree-sitter 0.23.2 and tree-sitter-python 0.23.6. Training
took about 11 seconds on this machine before artifact serialization. Timing in
the benchmark includes ranking and metric bookkeeping, excludes initial loading
and tokenization, and varies by hardware. Editor timing measures only ranking
after prefix tokenization. JSON records platform, versions, dataset-lock hash and
prompt-list hash so results can be tied to the actual run.

### Editor benchmark

The editor benchmark measures what the autocompleter does. Every lexical token
position after the first in the held-out files is eligible (names, keywords,
operators, brackets and literal placeholders); 100 positions per test project are
chosen by SHA256 of `token:repository/path:offset`, giving 300 prompts, of which 126
are names or keywords. Each prompt is the code before the token.

- *Next token (model only)*: the model's own top prediction equals the target.
- *Next token* and *top 3*: the editor ranking, including the file-name cache built
  from the prompt only.
- *Typed completion*: for the 109 name targets longer than two characters, the first
  two characters are typed and the full editor pipeline must finish the exact word.

| Model | Next token (model only) | Next token | Top 3 | Typed completion |
|---|---:|---:|---:|---:|
| AST | 43.3% | **43.0%** | **61.3%** | **67.0%** |
| Word n=3 | 35.3% | 36.0% | 50.3% | 65.1% |
| Word n=8..10 | 36.3% | 35.3% | 49.3% | 64.2% |
| Letter n=4 | 23.7% | 24.7% | 47.0% | 64.2% |
| Letter n=1 | 0.0% | 1.3% | 1.7% | 54.1% |

The AST model is clearly best at predicting the next token, largely because it knows
which punctuation a construct needs next (it predicts the next name/keyword 18.3% of
the time, against at most 10.3% for word models). Letter models generate plausible
punctuation but rarely the exact next name. Typed completion is close across
families once two characters are known (52–67%). The file-name cache changes overall
next-token accuracy by at most about one percentage point on these long library
files. Its value is in small files a user writes, where the names just defined are
the likely next names; that effect is shown in the editor but not measured here.

Editor defaults are the highest next-token accuracy (AST) and the best model of
another family (word n=3). As with the identifier benchmark, choosing them from the
test results is **descriptive**, not an independent estimate. Full rows for all 21
configurations are in `results/RESULTS.md` and `results/editor_evaluation.json`.

## Checks and practical limits

The test suite covers probability normalization and positive unknown probabilities
for all n, backoff behavior, n-dependent predictions, file boundaries,
error-tolerant parsing and construct recovery, Unicode offsets, prefix-only AST
training (identifier and next-token), fragment handling, known edit distances,
split integrity, checksum rejection, cross-split duplicate rejection, and HTTP
request handling. Autocomplete tests cover Python spacing and block indentation,
string/comment detection, the exactness of the fast word ranking, finishing words
with every model, insertable next-token suggestions from every model, the new-name
rule after `def`, names from the user's file, use of only the code before the
cursor, Inspector fields, and literal placeholder selection. The local working tree
passes all 46 tests; `results/VERIFICATION.md` records the run and the browser check.

Results describe only this small, fixed code sample and 300-prompt samples per
benchmark. Keywords, punctuation and repeated library patterns can make next-token
accuracy look high; the 18% name/keyword accuracy of the best model is a better
guide to how often a name suggestion is right. There are only three held-out
projects, no confidence intervals and no study with users. Results may not
generalize to other sports programs or repositories. The training corpus is
library code, so suggestions favour its idioms (`self.`, `""` arguments) over
beginner scripts. The token stream has no newline tokens, so models cannot
predict line breaks; the editor relies on block headers and statement heuristics
for line structure. Prefix parsing is tolerant, but lexical tokenization may
recover only an initial portion of a malformed input. Probabilities are smoothed
model scores, not calibrated confidence.

The server binds to loopback, serves only explicitly listed routes, reads no
arbitrary local paths, rejects oversized or malformed requests and cross-origin
posts, and never executes the user's code or the downloaded corpus. Corpus bytes and
locally trained pickle artifacts are excluded from Git. Only load artifacts you
generated locally; the repository includes the downloader and complete input
provenance instead.
