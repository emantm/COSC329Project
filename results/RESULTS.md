# Measured held-out completion results

300 identifier/keyword prompts across 3 held-out projects. Training candidate vocabulary: 256 identifiers. Candidate coverage: 53.3%.

Accuracy is exact top-1 match. Edit distance is character Levenshtein distance over the entire predicted and expected identifier. Lower distance is better.

| Model | n | Correct / cases | Accuracy | Top 3 | Mean edit distance | Mean latency (ms) |
|---|---:|---:|---:|---:|---:|---:|
| letter-1 | 1 | 1 / 300 | 0.33% | 0.33% | 5.613 | 0.472 |
| letter-2 | 2 | 0 / 300 | 0.00% | 0.00% | 5.860 | 0.858 |
| letter-3 | 3 | 28 / 300 | 9.33% | 14.67% | 5.417 | 1.382 |
| letter-4 | 4 | 35 / 300 | 11.67% | 18.00% | 5.437 | 1.669 |
| letter-5 | 5 | 27 / 300 | 9.00% | 15.33% | 5.477 | 1.683 |
| letter-6 | 6 | 15 / 300 | 5.00% | 10.33% | 5.673 | 1.815 |
| letter-7 | 7 | 7 / 300 | 2.33% | 4.67% | 5.813 | 1.931 |
| letter-8 | 8 | 6 / 300 | 2.00% | 3.33% | 5.827 | 2.067 |
| letter-9 | 9 | 6 / 300 | 2.00% | 2.67% | 5.830 | 2.226 |
| letter-10 | 10 | 6 / 300 | 2.00% | 3.33% | 5.843 | 3.075 |
| word-1 | 1 | 30 / 300 | 10.00% | 14.33% | 5.497 | 0.218 |
| word-2 | 2 | 37 / 300 | 12.33% | 20.33% | 5.473 | 0.273 |
| word-3 | 3 | 43 / 300 | 14.33% | 20.33% | 5.733 | 0.300 |
| word-4 | 4 | 42 / 300 | 14.00% | 19.00% | 5.820 | 0.310 |
| word-5 | 5 | 47 / 300 | 15.67% | 20.67% | 5.827 | 0.337 |
| word-6 | 6 | 48 / 300 | 16.00% | 20.67% | 5.890 | 0.365 |
| word-7 | 7 | 48 / 300 | 16.00% | 20.67% | 5.923 | 0.410 |
| word-8 | 8 | 48 / 300 | 16.00% | 20.67% | 5.923 | 0.434 |
| word-9 | 9 | 48 / 300 | 16.00% | 20.67% | 5.923 | 0.468 |
| word-10 | 10 | 48 / 300 | 16.00% | 20.67% | 5.923 | 0.503 |
| ast | — | 48 / 300 | 16.00% | 21.67% | 5.483 | 3.747 |

Editor defaults: **ast** and **word-6** (best other family).

Editor defaults chosen descriptively from this test comparison. These are not independent estimates of performance after selection.

Every configuration uses the same cases. Out-of-vocabulary targets remain in the denominator. Timing includes ranking and metric bookkeeping and varies by machine. See REPORT.md for the protocol and limitations.

# Editor autocompletion results

300 held-out positions sampled from every lexical token (126 names/keywords; the rest are operators, brackets and literals). Typed completion gives the first two characters of 109 names longer than two characters and checks that the editor finishes the exact word.

*Model only* ranks the model's own predictions. The other columns use the editor ranking, which also boosts names already written before the cursor (a cache model).

| Model | Next token (model only) | Next token | Next token top 3 | Next name/keyword | Typed completion | Mean latency (ms) |
|---|---:|---:|---:|---:|---:|---:|
| letter-1 | 0.00% | 1.33% | 1.67% | 3.17% | 54.13% | 3.167 |
| letter-2 | 4.67% | 4.67% | 17.00% | 0.00% | 54.13% | 5.229 |
| letter-3 | 22.33% | 22.00% | 44.00% | 0.79% | 58.72% | 8.243 |
| letter-4 | 23.67% | 24.67% | 47.00% | 3.97% | 64.22% | 10.068 |
| letter-5 | 24.33% | 24.00% | 46.67% | 4.76% | 63.30% | 10.346 |
| letter-6 | 21.00% | 21.00% | 43.33% | 2.38% | 62.39% | 9.855 |
| letter-7 | 17.67% | 18.00% | 37.67% | 2.38% | 58.72% | 9.868 |
| letter-8 | 16.67% | 16.67% | 34.67% | 1.59% | 55.05% | 9.857 |
| letter-9 | 21.00% | 21.00% | 33.67% | 0.79% | 52.29% | 9.872 |
| letter-10 | 20.67% | 20.67% | 33.67% | 0.00% | 52.29% | 10.007 |
| word-1 | 4.67% | 4.67% | 21.33% | 0.00% | 63.30% | 11.293 |
| word-2 | 25.00% | 25.67% | 49.33% | 6.35% | 63.30% | 5.917 |
| word-3 | 35.33% | 36.00% | 50.33% | 8.73% | 65.14% | 5.188 |
| word-4 | 30.67% | 31.33% | 48.33% | 9.52% | 65.14% | 5.361 |
| word-5 | 35.33% | 35.33% | 48.67% | 10.32% | 64.22% | 4.971 |
| word-6 | 34.67% | 34.67% | 48.67% | 9.52% | 64.22% | 5.523 |
| word-7 | 34.67% | 34.67% | 48.67% | 9.52% | 64.22% | 5.024 |
| word-8 | 36.33% | 35.33% | 49.33% | 9.52% | 64.22% | 5.275 |
| word-9 | 36.33% | 35.33% | 49.33% | 9.52% | 64.22% | 5.436 |
| word-10 | 36.33% | 35.33% | 49.33% | 9.52% | 64.22% | 5.069 |
| ast | 43.33% | 43.00% | 61.33% | 18.25% | 66.97% | 43.498 |

Editor defaults: **ast** and **word-3** (best other family).

Editor defaults chosen descriptively from this test comparison. These are not independent estimates of performance after selection.
