# Sports Mini-Copilot implementation and evaluation

## Assignment scope and baseline

The supplied `Assignment-Copilot.zip` is an assignment-retrieval chatbot with ten
mock coursework exercises, a BM25 JavaScript engine, an HTML interface, a standard
library Python server, and socket-free server tests. It contains no sports source
dataset, n-gram model implementation, or AST completion benchmark. Its existing
chatbot measurements do not describe this project and were not reused as results.

The new implementation retains that local-browser delivery approach, adapts the
server and its allowlisted asset handling, and extends the same socket-free HTTP
testing approach. The old chat/retrieval engine and assignment corpus are replaced
by Python completion models and ten real sports-code projects. The original ZIP
is retained, unchanged, with its checksum in `baseline/README.md`.

The available prior conversation specifies the one-person scope below. No separate
assignment rubric was present in the ZIP; this mapping therefore covers the
requirements in the request and prior chat, rather than an unseen marking rubric.

| Requirement | Implementation / evidence |
|---|---|
| Exactly 10 Python projects | Ten non-fork sports repositories in `data/sources.lock.json` |
| Reproducible 70/30 project split | Fixed seed 329; 7 complete project groups train, 3 test |
| Letter n-grams n=1..10 | `copilot/models.py`, `NGram('letter')`, all ten reported separately |
| Word n-grams n=1..10 | `NGram('word')`, all ten reported separately |
| Smoothing | Add-one probabilities, explicit unknown symbol, suffix backoff |
| Tolerant AST prediction | Tree-sitter named-node context learned from prefix-only training probes |
| Accuracy and edit distance | Identical held-out prompts for every configuration, exact match and Levenshtein distance |
| Basic editor comparing two models | `editor.py` and `index.html`, two selectors and insertion controls |
| Measured results and reproducibility | `results/`, pinned inputs, dependency versions and hashes |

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
claiming to solve sparse-data problems.

The shared completion candidate set is the 256 most frequent training NAME tokens
(identifiers plus Python keywords), ties sorted lexically. Word n-grams rank these
by next-token probability. Letter n-grams sum log character probabilities over
each candidate followed by a boundary space. This is a whole-word likelihood,
which favors shorter words at small n; no length normalization or test tuning is
applied. The editor restricts candidates to those matching an already typed prefix.

The AST model uses Tree-sitter's error-tolerant concrete syntax tree and its named
nodes as an approximate AST. At a completion position a marker is appended to the
observed prefix and parsed; up to four named ancestor types and the preceding
lexical token form the context. Training uses up to 64 evenly spread identifier
positions per source file, **3,380 prefix-only examples** total. It never parses the
future suffix to obtain the training context. Counts back off from specific
structure+previous-token contexts to structure alone, then identifier unigrams.
Add-one rank order is equivalent to count order; unigram counts and lexical order
break ties. The top twenty candidates are checked with the tolerant parser;
predictions introducing more error/missing nodes than the marker parse are
filtered when possible. If all fail, frequency-ranked candidates are returned.

This is a small learned syntax-context frequency model, not a neural model, type
checker, static analysis engine, or AST generator. It can recover incomplete
syntax but cannot guarantee semantic validity, name availability, or valid full
programs. Tree-sitter is loaded explicitly; no silent substitution is used if the
required dependencies are missing.

## Evaluation protocol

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

Editor defaults select highest accuracy, then lowest mean edit distance, then
lexical model ID; the second default is the best other model family. This chooses
AST and word n=6. Choosing defaults from the test comparison is descriptive model
selection, **not an independent estimate of the selected system**. A further
validation/test design would be needed for that claim. No hyperparameter tuning
or corpus changes were made using these scores.

The run used Python 3.9.6, tree-sitter 0.23.2 and tree-sitter-python 0.23.6. Training
took about 7.3 seconds on this machine before artifact serialization. Timing in
the benchmark includes ranking and metric bookkeeping, excludes initial loading
and tokenization, and varies by hardware. Editor timing measures only ranking
after prefix tokenization. JSON records platform, versions, dataset-lock hash and
prompt-list hash so results can be tied to the actual run.

## Checks and practical limits

Local verification covers probability normalization and positive unknown
probabilities for all n, backoff behavior, n-dependent predictions, file
boundaries, error-tolerant parsing, Unicode offsets, prefix-only AST training,
fragment handling, known edit distances, split integrity, checksum rejection,
cross-split duplicate rejection, and HTTP request handling. The editor was also
opened in a browser and exercised with incomplete code and suggestion insertion.
The test command and setup are documented in README.md.

All 24 local tests passed. A clean source copy passed the 21 unit tests without
the corpus or model artifacts, then downloaded, trained, and evaluated from
scratch. It reproduced all 21 non-timing metric rows and all 6,300 prediction
records exactly. The verification record and browser preview are in `results/`.

Results describe only this small, fixed code sample and 300 deterministic prompts.
Keywords and repeated library patterns can inflate apparent usefulness; 256
candidates exclude almost half the target occurrences. There are only three
held-out projects, no confidence intervals or human coding study, and no
guarantee that results generalize to other sports programs or repositories.
Prefix parsing is tolerant but lexical tokenization may recover only an initial
portion of a malformed input. Long inputs may therefore produce weak context.

The editor binds to loopback, serves only explicitly listed routes, reads no
arbitrary local paths, rejects oversized or malformed completion requests, and
never executes edited or downloaded source code. Corpus bytes and locally trained
pickle artifacts are excluded from Git. Only load artifacts you generated locally;
the repository includes the downloader and complete input provenance instead.
