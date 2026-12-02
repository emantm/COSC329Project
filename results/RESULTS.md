# Measured held-out completion results

300 identifier/keyword prompts across 3 held-out projects. Training candidate vocabulary: 256 identifiers. Candidate coverage: 53.3%.

Accuracy is exact top-1 match. Edit distance is character Levenshtein distance over the entire predicted and expected identifier. Lower distance is better.

| Model | n | Correct / cases | Accuracy | Top 3 | Mean edit distance | Mean latency (ms) |
|---|---:|---:|---:|---:|---:|---:|
| letter-1 | 1 | 1 / 300 | 0.33% | 0.33% | 5.613 | 0.834 |
| letter-2 | 2 | 0 / 300 | 0.00% | 0.00% | 5.860 | 1.419 |
| letter-3 | 3 | 28 / 300 | 9.33% | 14.67% | 5.417 | 2.415 |
| letter-4 | 4 | 35 / 300 | 11.67% | 18.00% | 5.437 | 2.636 |
| letter-5 | 5 | 27 / 300 | 9.00% | 15.33% | 5.477 | 2.867 |
| letter-6 | 6 | 15 / 300 | 5.00% | 10.33% | 5.673 | 2.978 |
| letter-7 | 7 | 7 / 300 | 2.33% | 4.67% | 5.813 | 3.218 |
| letter-8 | 8 | 6 / 300 | 2.00% | 3.33% | 5.827 | 3.475 |
| letter-9 | 9 | 6 / 300 | 2.00% | 2.67% | 5.830 | 3.769 |
| letter-10 | 10 | 6 / 300 | 2.00% | 3.33% | 5.843 | 4.024 |
| word-1 | 1 | 30 / 300 | 10.00% | 14.33% | 5.497 | 0.372 |
| word-2 | 2 | 37 / 300 | 12.33% | 20.33% | 5.473 | 0.470 |
| word-3 | 3 | 43 / 300 | 14.33% | 20.33% | 5.733 | 0.502 |
| word-4 | 4 | 42 / 300 | 14.00% | 19.00% | 5.820 | 0.644 |
| word-5 | 5 | 47 / 300 | 15.67% | 20.67% | 5.827 | 0.581 |
| word-6 | 6 | 48 / 300 | 16.00% | 20.67% | 5.890 | 0.623 |
| word-7 | 7 | 48 / 300 | 16.00% | 20.67% | 5.923 | 0.682 |
| word-8 | 8 | 48 / 300 | 16.00% | 20.67% | 5.923 | 0.748 |
| word-9 | 9 | 48 / 300 | 16.00% | 20.67% | 5.923 | 0.793 |
| word-10 | 10 | 48 / 300 | 16.00% | 20.67% | 5.923 | 0.849 |
| ast | — | 48 / 300 | 16.00% | 21.67% | 5.483 | 5.844 |

Editor defaults: **ast** and **word-6** (best other family).

Editor defaults chosen descriptively from this test comparison. These are not independent estimates of performance after selection.

Every configuration uses the same cases. Out-of-vocabulary targets remain in the denominator. Timing includes ranking and metric bookkeeping and varies by machine. See REPORT.md for the protocol and limitations.
