# Mini-Copilot: code autocompletion with n-gram and syntax-tree models

## Introduction

Mini-Copilot is a small code autocompleter for Python. While the user types in a
browser editor, a model suggests the rest of the current word or the next piece of
code, shown as grey text at the cursor and accepted with Tab. The aim of the project
was to build and compare three families of language models for code, trained on the
same data:

- **letter n-grams**, which predict the next character from the previous n−1
  characters;
- **word n-grams**, which predict the next Python token from the previous n−1 tokens;
- an **AST model**, which predicts the next token from the position in the syntax
  tree, recovered with an error-tolerant parser even when the code is unfinished.

Letter and word models are built for every n from 1 to 10, giving 21 configurations.
All are trained on 7 sports-related open-source Python projects and tested on 3
other projects they never saw. The editor shows any two configurations side by side,
with an Inspector that explains each prediction.

The main result is that the AST model is the best autocompleter: it predicts the
exact next token 43.0% of the time (61.3% within its top 3), against 36.0% for the
best word model and 24.7% for the best letter model. Once the user has typed two
characters of a name, all three families finish it correctly about two-thirds of the
time. The report describes the editor, the data, the models and their training, the
evaluation, testing, and a discussion of the results.

## Background and starting point

The project started from a supplied starter project, `Assignment-Copilot.zip`: an
assignment-retrieval chatbot with ten mock coursework exercises, a BM25 JavaScript
search engine, an HTML interface, a standard-library Python server and server tests.
It contains no source-code dataset, n-gram models or completion benchmark, so its
chatbot measurements were not reused. Mini-Copilot keeps its approach of a local
Python server and a plain browser page, adapts its server code, and extends its
server tests. The original ZIP is kept unchanged in `baseline/`, with its checksum.

An earlier version of this project (“Code Quest”) turned the editor into an exercise
game in which the player chose one keyword for a marked gap. That did not meet the
brief of a code autocompleter, because the user was not writing code with
suggestions. This version replaces the game with an autocompleting editor and
extends the models to predict any next token, not just names. The game remains in
the Git history.

The project requirements, and where each is met:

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

## Training

`python -m copilot.train` fits all 21 configurations in one pass over the 56
training files (7 projects); nothing from the 3 test projects is read. Training is
counting, not gradient descent:

1. **Tokenize** each file with Python's tokenizer (see *Data and preprocessing*).
2. **Count n-grams.** For every position, the word model counts the next token after
   each of the previous 0–9 tokens, and the letter model does the same over characters.
   One set of counts serves every n, because an n-gram model only reads the counts of
   order n−1 and below. The result has a word vocabulary of 2,034 tokens and a
   letter vocabulary of 84 characters.
3. **Probe the AST model.** For each sampled position the code *before* it is parsed
   with Tree-sitter, the syntax path at that point is recovered, and the next token
   is counted under each of the six context levels: **17,318 next-token examples**
   and 3,380 identifier examples (for the original benchmark). Parsing only the
   prefix makes training look like use: the model learns from incomplete code, which
   is what it sees in the editor.
4. **Save** the models to `artifacts/models.pkl.gz` with a schema version, so the
   editor refuses model files from an older version instead of misreading them.

Training takes about 11 seconds on a laptop. The fixed
settings are: add-one smoothing (α = 1), orders 1–10, a 256-name candidate list for
the identifier benchmark, a beam of 8 for letter models, a 40% confidence threshold
for continuations, and cache weights of 0.3 (word completion) and 0.5 (next name).
They were set by hand while building the editor, by checking its behaviour on small
examples. They were not searched over on the test benchmark, and no validation set
was used, which the Discussion returns to.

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

The AST model is best at predicting the next token. Its lead over word n=3 (129
against 108 correct of 300) is unlikely to be chance: in a paired McNemar test, AST
alone was right on 48 prompts and word n=3 alone on 27 (exact p = 0.02). The lead
comes both from names and keywords (18.3% against 8.7%) and from punctuation and
literals (60.9% against 55.7%). Letter models generate plausible
punctuation but rarely the exact next name. Typed completion is close across
families once two characters are known (52–67%). The file-name cache changes overall
next-token accuracy by at most about one percentage point on these long library
files. Its value is in small files a user writes, where the names just defined are
the likely next names; that effect is shown in the editor but not measured here.

Editor defaults are the highest next-token accuracy (AST) and the best model of
another family (word n=3). As with the identifier benchmark, choosing them from the
test results is **descriptive**, not an independent estimate. Full rows for all 21
configurations are in `results/RESULTS.md` and `results/editor_evaluation.json`.

## Testing

Testing has three parts, each with its own pass criterion.

| Kind of test | Passes when | Result |
|---|---|---|
| 46 unit and integration tests (`python -m unittest discover -s tests -v`) | Every test passes | 46/46 locally; GitHub Actions passes on Python 3.9 and 3.12 |
| Model evaluation (`python -m copilot.evaluate`) | It produces the measurements in this report, and the identifier benchmark reproduces its 6,300 saved predictions exactly | Reproduced exactly; results above |
| Browser test (`tools/test_editor.cjs`, Playwright) | Every scripted action in the real editor page succeeds with no page errors | Passed |

The unit tests check the models directly: n-gram probabilities sum to 1 and stay
positive for unknown symbols for every n, backoff works, n-grams never cross file
boundaries, n changes predictions, Tree-sitter recovers incomplete code and Unicode
offsets, AST training only parses code before each position, and edit distance
gives known values. Dataset tests check the 10-project, 7/3 split and reject
corrupted downloads, unsafe paths and duplicates across train and test. Autocomplete
tests check Python spacing and indentation, string and comment detection, that the
fast word ranking equals a brute-force ranking, that every model finishes a word and
suggests insertable code, the new-name rule after `def`, names from the user's file,
that only code before the cursor is used, the Inspector fields and literal
placeholders. Server tests check the routes, request validation and cross-site
protection. Four integration tests run on the real downloaded corpus and trained
models, checking that no test prompt contains code after its target and that every
one of the 21 models suggests code.

The browser test types into the real editor: it accepts `ret` → `return` with Tab,
checks that a bracket is suggested after `def add`, checks auto-indent after a block
header, reads the Inspector for each model family, cycles alternatives with Alt+↓,
dismisses with Esc, switches the active model, clicks a suggestion, and checks that
no suggestion appears inside a string. `results/VERIFICATION.md` records the runs.

## Discussion

**What was expected.** The AST model being the best next-token predictor was
expected. An n-gram model makes the Markov assumption: it sees only the last n−1
tokens. Code structure reaches further back than that. Whether the next token should
be `)`, `,` or `:` depends on a bracket or keyword that may be twenty tokens back. The
syntax path summarises the whole left context, much as a context-free grammar tracks
structure that a finite-window model cannot. It was also expected that typed
completion would be similar across families (52–67%). Once two characters are typed,
few known words match, and how frequent each word is matters more than the context.
Word n=1, which ignores context entirely, still finishes 63.3% of names, although it
predicts the next token only 4.7% of the time.

**Word models stop improving after a few tokens of context.** Next-token accuracy
rises from word n=1 (4.7%) to n=3 (36.0%) and then stays flat. On the identifier
benchmark, n=6 to n=10 all score 48/300, and n=7 to n=10 differ on only a single
prediction. This is the sparse-data
problem from the course. The training set has about 300 KB of code, so long token
sequences are rarely seen twice. On the test prompts, word n=3 finds its full 2-token
context in training 62% of the time, but word n=10 finds its full 9-token context
only 13% of the time. The rest back off to the same shorter contexts that smaller
models use, so larger n adds almost nothing. Small n underfits (too little context);
large n has too little data per context.

**Letter models get worse with longer contexts. This was unexpected.** Letter
accuracy peaks at n=4–5 (24.7% next token, 11.7% identifiers) and then falls (16.7% at
n=8, and about 2% identifier accuracy from n=7 on). It does not plateau the way word models
do. The cause is add-one smoothing together with how backoff works here: the model
backs off only when a context was *never* seen. Character contexts are almost always
seen (letter n=10 uses its full 9-character context 59% of the time), but often only a
few times: 34% of letter n=10 predictions use a context seen fewer than five times.
With 84 characters plus the unknown symbol, a context seen once gives its observed
next character 2/86 ≈ 2.3% and every other character 1/86 ≈ 1.2%. The estimate is
mostly the uniform prior, and the beam search multiplies these nearly flat
distributions character after character. This is the known weakness of Laplace
smoothing: it moves too much probability to unseen events when counts are small.

**Other unusual results.**

- *Very short letter models prefer short names.* Letter n=1 and 2 get 0–0.3% on the
  identifier benchmark: they give the same answer to all 300 prompts, the one-letter
  names `e` and `s`. A candidate's score is a product of character probabilities, so
  every extra character lowers it, and with little context the shortest candidate
  wins. This is the length bias of comparing sequences by raw probability.
- *Word models memorise one training project.* Word n=7 to n=10 predict
  `API_WEB_V1`, a constant repeated throughout the NHL API training project, for
  48 of the 300 identifier prompts. A long context that matches that project's
  repetitive code wins even in unrelated test files. This is overfitting to one
  repetitive training project, and a reason to limit how much any one project can
  contribute to the counts.
- *Results go up and down between neighbouring n.* For example, word n=3 gets 35.3%
  (model only) but n=4 gets 30.7%, and letter n=9 gets 21.0% against 16.7% for n=8.
  With 300 prompts the 95% confidence interval around 43% is about ±5.6 points, so
  differences of a few points between neighbouring n are mostly noise. The large gaps
  are real: in paired McNemar tests, AST beats word n=3 (p = 0.02), and word n=3 beats
  letter n=4 (p < 0.001).
- *The names-in-file cache had almost no effect* (about ±1 point), although Tu et al.
  found a cache helps code models. The test files are long library modules whose
  most common names (such as `self`) the models already know from training, and the
  cache only moves probability the model has already given to "some name". It should
  matter more in short files a user writes, where the names just defined are new to
  the model, but this benchmark does not measure that.
- *Overall accuracy flatters the models.* Punctuation is easy: AST is right 60.9% of
  the time on operators, brackets and literals, but only 18.3% on names and keywords.
  The identifier benchmark has a hard ceiling. Only 160 of its 300 targets are in the
  256-name candidate list, so the best 48/300 (16%) is 30% of the reachable cases.
  This is the out-of-vocabulary problem.
- *The metrics disagree.* Letter n=3 has the lowest mean edit distance but not the
  highest accuracy, so "best model" depends on which metric is used.

**How the results could be improved.**

1. **Better smoothing.** Kneser–Ney or Witten–Bell smoothing, or interpolating all
   orders (Jelinek–Mercer), would stop sparse long contexts from flattening the
   distribution. They should remove the letter-model decline and let larger n help.
   A quick first step is add-k smoothing with a small k (for example 0.01).
2. **A validation set.** Holding out one training project for tuning would let n, k,
   the cache weights and the confidence threshold be chosen from data instead of by
   hand, and would keep the three test projects only for the final numbers. It would
   also remove the caveat that the editor defaults were chosen on test results.
3. **Combining models.** The AST model knows the structure and word n-grams know local
   token sequences. Interpolating their probabilities, or using the syntax path as
   extra context for an n-gram, should beat either alone.
4. **Length normalisation** for letter scoring (average log probability per
   character), to remove the bias towards short names.
5. **Better tokens.** Adding NEWLINE and INDENT tokens would let models predict line
   structure. Splitting names into parts (`load_games` → `load`, `games`) or using
   byte-pair encoding would let models build names they never saw whole.
6. **Scope information.** Suggesting only names that are defined and in scope at the
   cursor (light static analysis) would cut wrong name suggestions.
7. **More and more varied data.** Eight files per project is small, and library code
   is not like a student's script. A larger corpus that includes beginner programs
   would help every model, and would make a neural model (an LSTM or small
   transformer) worth trying; with this little data it would probably overfit.
8. **A fuller evaluation.** More prompts with bootstrap confidence intervals, a
   keystrokes-saved measure, and a small user study would show how useful the editor
   is to a person typing, which accuracy alone does not.

## Limitations

Results describe only this small, fixed code sample and 300 prompts per benchmark,
from three held-out projects. There is no study with users, and results may not
generalise to other sports programs or repositories. The training corpus is library
code, so suggestions favour its idioms (`self.`, `""` arguments) over beginner
scripts. The token stream has no newline tokens, so the editor relies on block
headers and statement heuristics for line structure. Prefix parsing is tolerant,
but lexical tokenization may use only the first part of a malformed input.
Probabilities are smoothed model scores, not calibrated confidence. The AST model is
the slowest (about 43 ms per suggestion, against 3–11 ms for n-grams), which is not
noticeable while typing.

The server binds to loopback, serves only explicitly listed routes, reads no
arbitrary local paths, rejects oversized or malformed requests and cross-origin
posts, and never executes the user's code or the downloaded corpus. Corpus bytes and
locally trained pickle artifacts are excluded from Git. Only load artifacts you
generated locally; the repository includes the downloader and complete input
provenance instead.

## Conclusion

Mini-Copilot shows that simple, count-based models can drive a usable code
autocompleter. They are trained in seconds on ten small projects. The
syntax-tree model predicts the next token best (43.0%, 61.3% in the top 3), because
the parser gives it structure that a fixed n-gram window cannot see. Word models
stop improving after about three tokens of context because of sparse data. Letter
models get worse with long contexts because add-one smoothing over-smooths rarely
seen contexts. The clearest next steps are better smoothing, a validation set for
tuning, and combining the syntax and n-gram models.
