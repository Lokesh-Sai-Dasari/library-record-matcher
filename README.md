# library-record-matcher

Libraries around the world describe the same book in slightly different ways. One record says *The Blade Itself* by "Joe Abercrombie", another says *Blade itself : book one* with no author at all, and a third is the Spanish translation with a different title. A shared catalog has to decide which records describe the same work and group them, otherwise a reader searching for one book gets twenty separate results.

This project does that grouping on real catalog records and measures how well it works. It takes edition records from Open Library, hides the field that says which work each edition belongs to, tries to rebuild the groups from the titles, authors and other fields, and then compares its groups with the hidden answer.

Built with AI pair-programming (Claude Code); I reviewed and ran it.

## Results in short

The full run used 34,822 edition records from 2,264 works in 81 languages. The numbers below are for 457 held-out works (7,076 records) that were not used to fit or tune anything.

| Method | Pair precision | Pair recall | Pair F1 | B-cubed F1 | Works rebuilt exactly |
|---|---|---|---|---|---|
| Baseline: exact title + first author | 0.993 | 0.373 | 0.542 | 0.601 | 54 of 457 (11.8%) |
| Blocking + hand-written rules | 0.941 | 0.753 | 0.836 | 0.866 | 185 of 457 (40.5%) |
| Blocking + learned scorer | 0.898 | 0.862 | 0.880 | 0.918 | 250 of 457 (54.7%) |
| Blocking + learned scorer + author check | 0.906 | 0.856 | 0.880 | 0.917 | 241 of 457 (52.7%) |

- The exact-match baseline is almost never wrong when it joins two records, but it finds only 37% of the pairs that belong together. The improved matcher finds 86% of them at 91% precision.
- Blocking compared 107,461 of the 25,031,350 possible pairs on the held-out records, so 99.57% of the comparisons were avoided, and 92.3% of the true same-work pairs were still among the pairs compared.
- The held-out records were matched in 1.74 seconds (about 4,000 records per second) on a laptop CPU. All 34,822 records together took 16.5 seconds.
- Most of what is still missed is translations. Most of the wrong merges come from a few long chains among books by the same author.

`RESULTS.md` has the exact command, the machine, every number and the caveats.

## Where the data comes from

All data comes from the public [Open Library](https://openlibrary.org) JSON APIs. No API key is needed.

1. `/search.json` is asked for 100 works in each of 26 subjects (fantasy, poetry, mathematics, medicine, cooking and so on), keeping only works with at least two editions.
2. For each work up to 20 of its editions are picked at random with a fixed seed, and `/api/books` returns the full edition records in batches of 100.

Each edition record carries fields such as title, subtitle, author names, a free-text "by" statement, publisher, publication date, ISBNs, language and page count. The record also names the work it belongs to. That work key is the answer, so it is stored separately and the matcher never sees it. Open Library's author identifiers are not used either, only the author names as written.

The downloader sends at most one request per second, retries with a growing wait on errors, and saves every response under `data/cache/`, so a second run makes no requests. It identifies itself with a generic User-Agent and sends no personal details.

## How it works

**Baseline.** Lowercase the title and the first author, strip accents and punctuation, and call two records the same work only when both strings are exactly equal.

**Improved matcher.** Four steps:

1. **Normalize.** Titles lose accents, punctuation, bracketed notes such as `[microform]`, trailing series notes such as `(Penguin Classics)` and a leading article. A subtitle is split off whether it sits in its own field or after a colon in the title. Author names are put in one order, so "Tolkien, J. R. R. (1892-1973)" and "J.R.R. Tolkien" agree, and initials can match full given names. ISBN-10s are converted to ISBN-13s.
2. **Block.** Comparing every record with every other record does not scale, so each record gets a few cheap keys and only records that share a key are compared. The keys are the whole main title, any original title on the record, the first two title words, the two rarest title words, the author (family name plus first initial) and each ISBN. A key shared by more than 300 records is ignored.
3. **Score each pair.** Sixteen numbers describe a pair: how alike the main titles are, how alike the full titles are, whether one title starts the other, how many words they share, whether a title on one record matches an "original title" on the other, how well the authors match, whether an author is missing, whether the languages agree, how close the years and page counts are, whether they share an ISBN, and whether the titles contain different numbers (volume 1 against volume 2). Two scorers use these numbers. One is a short list of hand-written rules. The other is a logistic regression fitted on pairs from the training works. It gives a probability that the pair is the same work, and pairs above a threshold count as matches.
4. **Cluster.** Matched pairs are joined into groups with union-find. The "author check" version adds one rule. Links are applied strongest first, and two groups that already name different authors are not merged. This is meant to stop an author-less record titled "Poems" from pulling several poets into one group.

**No peeking.** Works are divided 60/20/20 into training, validation and test by a hash of the work key, so all editions of a work stay together. The logistic regression is fitted on training works, the threshold is chosen on validation works, and the reported numbers come from the test works.

## What goes wrong

The error breakdown is the most useful part of the output.

**Missed pairs (8,540 on the held-out works).**

- 31.5% are between records with two different language codes, which means translations. "Il Profeta" and "The Prophet" share an author and nothing else that a title comparison can use.
- 50.6% involve a record with no language code. In 3,541 of those 4,324 pairs the titles look different, which is what a translation without a language code looks like. The examples the run prints fit that reading, but the pairs were not checked one by one.
- 17.9% are same-language pairs. The baseline missed 13,221 same-language pairs and the improved matcher misses 1,528.
- When a record has an "original title" field, the translation is found through it. Without those fields F1 falls from 0.880 to 0.812 and the cross-language misses rise from 2,688 to 6,623. Only 12.5% of records have such a field.

**Wrong merges (5,298 pairs, but only 25 pairs of works).**

- 72.6% of the wrongly merged pairs were never matched to each other directly. They were joined through a chain of other records, mostly among books by one author such as Agatha Christie or Isaac Asimov. The author check cannot stop these because the author is the same.
- 10.7% have the same title and the same author but sit under two work keys in Open Library, for example two separate entries for *A Little Princess* by Frances Hodgson Burnett. These are probably correct merges that the ground truth counts as errors.
- 7.9% are numbered volumes of a series merged with each other.

## Limits

- **The ground truth is imperfect.** Open Library's work grouping is maintained by volunteers and import scripts. Some books appear under two work keys, and some works contain editions that do not belong. Both push the measured precision and recall below what a perfect answer key would give. By how much was not measured.
- **This is a sample, not a whole catalog.** The run has about 100 well-known works per subject and at most 20 editions of each. A real catalog holds every book by an author and many more look-alike titles, so precision would likely be lower there.
- **Every work has at least two editions.** A real catalog also has many books with a single record.
- **The author check did not carry over.** On the validation works it raised F1 from 0.869 to 0.892. On the held-out works it moved F1 from 0.8800 to 0.8804, which is no real gain. It trades a little recall for a little precision.
- **Translations need more than text similarity.** Matching "Il Profeta" to "The Prophet" would need a multilingual title model or more complete original-title data.
- **Open Library author names are tidier than raw catalog data**, because they are attached to the edition from a shared author record. Raw records from many libraries would have more spelling variants.

## How to run it

Python 3.12 was used.

```
python -m venv .venv
.venv\Scripts\activate          (Windows)   or   source .venv/bin/activate
pip install -r requirements.txt

pytest -q                       unit tests, no network needed
python run.py --smoke           about 30 works, five requests, under a minute
python run.py                   the full run
```

The full run downloads about 35,000 edition records in roughly 375 requests the first time, which took about eight minutes, and then works from the cache in under two minutes. Results are written to `out/full/` as `results.json`, `report.txt` and `results_table.md`. The smoke run is only a check that everything works. Its numbers come from five test works and mean nothing.

Useful options: `--dev` reports on the validation works and leaves the test works alone (use it while changing the matcher), `--offline` refuses to download, `--subjects`, `--works-per-subject` and `--max-editions-per-work` change the sample, `--seed` changes the split.

To turn on continuous integration, copy `ci/github-actions.yml` to `.github/workflows/`.

## Layout

```
run.py                    command line entry point
recordmatch/fetch.py      Open Library client: cache, rate limit, retries
recordmatch/dataset.py    builds records, keeps the work key apart, splits by work
recordmatch/normalize.py  title, author, ISBN and date clean-up
recordmatch/blocking.py   blocking keys and candidate pairs
recordmatch/features.py   the sixteen numbers that describe a pair
recordmatch/scorer.py     hand-written rules and the logistic regression
recordmatch/cluster.py    union-find, with and without the author check
recordmatch/metrics.py    pairwise and B-cubed scores, exact work recovery
recordmatch/errors.py     breakdown of missed pairs and wrong merges
recordmatch/pipeline.py   the experiment from download to results
recordmatch/report.py     plain-text and Markdown reports
tests/                    unit tests on hand-made records
ci/github-actions.yml     test workflow (copy to .github/workflows/ to enable)
```

## How the scores are defined

- **Pair precision** is the share of record pairs placed in the same group that really belong to the same work. **Pair recall** is the share of true same-work pairs that ended up in the same group. **F1** combines the two.
- **B-cubed** asks the same two questions per record and averages over records, so works with many editions do not dominate.
- **Works rebuilt exactly** counts works for which one group holds all of the work's records and nothing else.

## License

MIT. See `LICENSE`. The data belongs to Open Library and its contributors and is not included in this repository.
