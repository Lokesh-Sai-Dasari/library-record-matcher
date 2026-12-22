# Results

Every number in this file was copied from the output of the run described below (`out/full/report.txt` and `out/full/results.json`). Nothing is estimated.

## The run

| | |
|---|---|
| Command | `python run.py` |
| Date | 2026-12-21 (run started 23:34:49 local time) |
| Machine | Laptop CPU: 11th Gen Intel Core i7-11800H @ 2.30 GHz (8 cores, 16 threads), 15.8 GB RAM, Windows 11 |
| Software | Python 3.12.4, rapidfuzz 4.0.1, scikit-learn 1.10.0, numpy 2.5.5 |
| Settings | defaults: 26 subjects, 100 works per subject, at most 20 editions per work, block size limit 300, seed 0 |
| Wall time | 1 minute 37 seconds, reading all 375 responses from the disk cache |

The code uses one CPU core. No GPU is involved.

**Download.** The data was downloaded earlier the same evening by `python run.py --dev`, which makes the same requests. That download made 375 requests to Open Library in 466 seconds (at most one request per second) and filled `data/cache/` with 56 MB of responses. The run in the table above then made 0 network requests and had 375 cache hits. Open Library changes over time, so a fresh download on another day will not return exactly the same records.

## Data

| | |
|---|---|
| Edition records | 34,822 (34,840 fetched, 18 dropped for having no title) |
| Works | 2,264, all with at least 2 records |
| Records per work | median 20, maximum 20 (the sampling limit) |
| Records with an author | 86.4% |
| Records with a language code | 80.3% |
| Records with an ISBN | 81.7% |
| Records with an original-title field | 12.5% |
| Records with a language code other than English | 14.3% |
| Distinct language codes | 81 |
| Most common languages | English 22,976, Spanish 1,306, French 907, German 824, Italian 258, Portuguese 234, Chinese 211, Polish 172 |

Split by work (hash of the work key, seed 0):

| Part | Works | Records | Used for |
|---|---|---|---|
| Training | 1,351 | 20,909 | fitting the logistic regression |
| Validation | 456 | 6,837 | choosing the probability threshold and the main method |
| Test (held out) | 457 | 7,076 | every accuracy number below |

The logistic regression was fitted on 360,832 candidate pairs from the training works, of which 160,710 were same-work pairs.

## Accuracy on the 457 held-out works

| Method | Pair precision | Pair recall | Pair F1 | B-cubed precision | B-cubed recall | B-cubed F1 | Works rebuilt exactly |
|---|---|---|---|---|---|---|---|
| Baseline: exact title + first author | 0.9927 | 0.3726 | 0.5419 | 0.9951 | 0.4303 | 0.6008 | 54 of 457 (11.8%) |
| Blocking + hand-written rules | 0.9409 | 0.7529 | 0.8365 | 0.9785 | 0.7772 | 0.8663 | 185 of 457 (40.5%) |
| Blocking + learned scorer | 0.8985 | 0.8623 | 0.8800 | 0.9644 | 0.8760 | 0.9181 | 250 of 457 (54.7%) |
| Blocking + learned scorer + author check | 0.9058 | 0.8565 | 0.8804 | 0.9690 | 0.8707 | 0.9172 | 241 of 457 (52.7%) |

The held-out records contain 59,496 true same-work pairs.

| Method | Correct pairs | Wrong pairs | Missed pairs |
|---|---|---|---|
| Baseline | 22,171 | 163 | 37,325 |
| Blocking + hand-written rules | 44,794 | 2,815 | 14,702 |
| Blocking + learned scorer | 51,304 | 5,798 | 8,192 |
| Blocking + learned scorer + author check | 50,956 | 5,298 | 8,540 |

Thresholds chosen on the validation works: 0.80 for both learned methods. Validation pair F1 was 0.8690 without the author check and 0.8922 with it, so the version with the author check was named the main method before the test works were scored. On the test works the two are level (0.8800 and 0.8804). The author check refused 91 links there.

### Without the original-title fields

The same experiment with the `translation_of`, `work_titles` and `other_titles` fields removed from every record:

| Method | Pair precision | Pair recall | Pair F1 | B-cubed F1 | Works rebuilt exactly |
|---|---|---|---|---|---|
| Baseline: exact title + first author | 0.9927 | 0.3726 | 0.5419 | 0.6008 | 54 of 457 (11.8%) |
| Blocking + hand-written rules | 0.9738 | 0.6072 | 0.7480 | 0.7836 | 140 of 457 (30.6%) |
| Blocking + learned scorer | 0.8881 | 0.7481 | 0.8121 | 0.8588 | 195 of 457 (42.7%) |
| Blocking + learned scorer + author check | 0.8933 | 0.7445 | 0.8121 | 0.8581 | 193 of 457 (42.2%) |

Thresholds chosen on validation for this variant: 0.74. Blocking kept 52,829 of the 59,496 true pairs (88.8%).

## Blocking

| | Held-out records (7,076) | All records (34,822) |
|---|---|---|
| All possible pairs | 25,031,350 | 606,268,431 |
| Pairs actually compared | 107,461 | 790,920 |
| Comparisons avoided | 24,923,889 (99.571%) | 605,477,511 (99.870%) |
| Blocks skipped for being too big | 0 | 3 |
| True same-work pairs still compared | 54,909 of 59,496 (92.3%) | not reported |

The all-records pass includes the training works, so it is used only for timing and comparison counts.

## Speed

| Method | Records | Seconds | Records per second |
|---|---|---|---|
| Baseline | 7,076 | 0.074 | not reported |
| Blocking + hand-written rules | 7,076 | 2.13 | 3,318 |
| Blocking + learned scorer | 7,076 | 2.26 | 3,137 |
| Blocking + learned scorer + author check | 7,076 | 1.74 | 4,064 |
| Blocking + learned scorer + author check | 34,822 | 16.5 | 2,110 |

Time for the main method on the held-out records by stage: normalize 0.28 s, blocking 0.16 s, pair features 1.20 s, scoring 0.01 s, clustering 0.08 s. On all records: normalize 1.58 s, blocking 1.44 s, pair features 12.46 s, scoring 0.09 s, clustering 0.94 s. Computing the pair features in Python is the slow part.

Timings move from run to run. An earlier run of the same command the same evening took 13.4 s for the all-records pass and 1.77 s for the held-out records. The three blocking methods do the same normalizing, blocking and feature work, so the differences between their rows are run-to-run noise.

## Error breakdown (main method, held-out works)

### Missed pairs: 8,540

By language of the two records:

| | Pairs | Share | Of these, titles look different (similarity below 0.6) |
|---|---|---|---|
| A record has no language code | 4,324 | 50.6% | 3,541 |
| Different language codes (translations) | 2,688 | 31.5% | 2,129 |
| Same language | 1,528 | 17.9% | 885 |

By where the pair was lost:

| | Pairs | Share |
|---|---|---|
| Compared, scored below the threshold | 5,207 | 61.0% |
| Never compared (no shared blocking key) | 3,261 | 38.2% |
| Scored as a match, merge refused by the author check | 72 | 0.8% |

For comparison, the baseline's 37,325 missed pairs: 14,454 with a missing language code, 13,221 same language, 9,650 different languages. Same-language misses fell from 13,221 to 1,528.

Without the original-title fields the best method on validation (the learned scorer without the author check) missed 14,989 pairs: 6,623 different languages, 6,008 with a missing language code, 2,358 same language.

Examples of missed pairs printed by the run: "Il Profeta" and "The Prophet" (Kahlil Gibran, Italian and English), "La Tabla de Flandes" and "Das Geheimnis der schwarzen Dame" (Arturo Pérez-Reverte, Spanish and German), "Sangre en la piscina" and "The Hollow" (Agatha Christie, one record without a language code), "An autobiography" and "Gandhi" (same language, retitled).

### Wrong merges: 5,298 pairs across 25 pairs of works

974 of these pairs were scored as a match directly. The other 4,324 were joined only through other records.

| Kind | Pairs | Share |
|---|---|---|
| Different titles, joined through a chain of other records | 3,846 | 72.6% |
| Same title and same author, but two work keys in the ground truth | 567 | 10.7% |
| Titles carry different numbers (volumes of a set or series) | 421 | 7.9% |
| Different titles, scored as a match | 250 | 4.7% |
| Same title, different authors | 113 | 2.1% |
| Same title, author missing on a record | 101 | 1.9% |

The work pairs merged most often (pairs of records in brackets): two entries for "A Little Princess" by Frances Hodgson Burnett (400), two entries for "Campbell Biology" (360), Shakespeare's "King Henry the Eighth" with "King John" (360), Agatha Christie's "Death in the Clouds" with "The Murder at the Vicarage" (324), "Harry Potter and the Chamber of Secrets" with "Harry Potter and the Cursed Child" (320), two "Diary of a Wimpy Kid" volumes (306), Asimov's "The Currents of Space" with "The Caves of Steel" (306).

## Learned scorer weights

Logistic regression weights from the run, largest first. A positive weight pushes a pair toward "same work".

| Weight | Feature |
|---|---|
| -7.499 | (intercept) |
| +3.769 | author_unknown |
| +3.719 | original_title_sim |
| +3.226 | title_x_author |
| +3.065 | author_sim |
| +2.952 | title_prefix |
| +2.424 | full_title_sim |
| +1.791 | shared_isbn |
| +1.227 | unknown_x_short |
| -1.219 | same_language |
| +1.081 | title_containment |
| +0.418 | title_length |
| +0.364 | different_language |
| +0.318 | pages_closeness |
| +0.160 | year_closeness |
| +0.160 | number_conflict |
| -0.136 | main_title_sim |

Some weights look odd on their own and make sense together. The intercept is the score of a pair whose authors are both known and do not match, so `author_unknown` is positive only relative to that. `same_language` is negative because most same-language pairs that reach the scorer are different books by one author, brought together by the author blocking key. `number_conflict` did not get the negative weight that was expected, which is consistent with the 421 wrongly merged pairs of numbered volumes.

## Checks and caveats

- **The work key never reaches the matcher.** It is kept in a separate dictionary, and a unit test checks that neither the work key nor the author identifier appears in a record. Records are shuffled inside each part so that their order carries no information.
- **Works that look the same on both sides of the split.** 28 of the 457 held-out works share a normalized title and author with a work in the training or validation part. These are likely the same book under two Open Library work keys. The scorer only sees similarity numbers, never the titles themselves, so it cannot memorize them, but the split is not perfectly clean in this sense.
- **Duplicate works inside the held-out part.** 9 held-out works share a normalized title and author with another held-out work. Merging them is counted as an error. The 567 wrong-merge pairs in the "two work keys" row above are pairs of this kind.
- **The ground truth is Open Library's own grouping.** It is edited by volunteers and import scripts and contains both duplicate works and misplaced editions. The size of the effect on the scores was not measured.
- **The sample is easier than a whole catalog.** About 100 well-known works per subject, at most 20 editions each, and every work has at least two editions. A catalog with every book by each author would offer more chances for wrong merges.
- **The reading of the "no language code" misses as translations is an inference.** It rests on the title-similarity count in the table and on the printed examples, not on a check of every pair.
- **How often the test works were scored.** The matcher was developed with `--dev`, which reports on validation works only. The test works were scored by the full command twice. The second time followed one change that shuffles record order (made for cleanliness, not because of a score), and the accuracy numbers were identical to four decimals. The smoke run also scores 5 works that belong to the test part.
