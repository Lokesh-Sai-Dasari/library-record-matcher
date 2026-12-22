"""Pairwise features: how alike are two edition records?

Each candidate pair becomes a short list of numbers between 0 and 1. The same
numbers feed the hand-written rule scorer and the logistic regression.
"""

from __future__ import annotations

from rapidfuzz import fuzz

from .normalize import author_similarity

FEATURE_NAMES = [
    "main_title_sim",      # similarity of the main titles (character level)
    "full_title_sim",      # similarity of title + subtitle, word order ignored
    "title_prefix",        # one main title starts the other's full title
    "title_containment",   # share of the shorter title's words found in the longer title
    "original_title_sim",  # a title on one record matches an "original title" on the other
    "author_sim",          # best author-name match (0 when unknown)
    "author_unknown",      # at least one record has no author information
    "same_language",       # both languages known and equal
    "different_language",  # both languages known and different
    "year_closeness",      # 1 for the same year, 0 for 50+ years apart or unknown
    "shared_isbn",         # the two records carry the same ISBN
    "number_conflict",     # the titles contain different numbers (volume 1 vs volume 2)
    "title_length",        # words in the shorter main title, capped at 5, divided by 5
    "pages_closeness",     # relative closeness of page counts (0 when unknown)
    "title_x_author",      # main_title_sim * author_sim
    "unknown_x_short",     # author_unknown * (1 - title_length): short title and no author
]


def best_author_similarity(a, b):
    """Return (similarity, unknown_flag) for two prepared records."""
    if a.authors and b.authors:
        return max(author_similarity(list(x), list(y)) for x in a.authors for y in b.authors), 0.0
    # Fall back to the free-text "by ..." statement when a record lists no author.
    if a.authors and b.by_tokens:
        return (0.8 if any(x[-1] in b.by_tokens for x in a.authors) else 0.0), 0.0
    if b.authors and a.by_tokens:
        return (0.8 if any(y[-1] in a.by_tokens for y in b.authors) else 0.0), 0.0
    if a.by_tokens and b.by_tokens:
        overlap = len(a.by_tokens & b.by_tokens) / min(len(a.by_tokens), len(b.by_tokens))
        return (0.8 if overlap >= 0.5 else 0.0), 0.0
    return 0.0, 1.0


def _original_title_sim(a, b):
    if not a.originals and not b.originals:
        return 0.0
    best = 0.0
    for original in a.originals:
        best = max(best, fuzz.ratio(original, b.main))
        for other in b.originals:
            best = max(best, fuzz.ratio(original, other))
    for original in b.originals:
        best = max(best, fuzz.ratio(original, a.main))
    return best / 100.0


def pair_features(a, b):
    """Feature list for one pair of Prepared records, in FEATURE_NAMES order."""
    main_sim = fuzz.ratio(a.main, b.main) / 100.0
    full_sim = fuzz.token_sort_ratio(a.full, b.full) / 100.0
    prefix = 0.0
    if a.main and b.main:
        if (b.full + " ").startswith(a.main + " ") or (a.full + " ").startswith(b.main + " "):
            prefix = 1.0
    words_a, words_b = set(a.full.split()), set(b.full.split())
    containment = 0.0
    if words_a and words_b:
        containment = len(words_a & words_b) / min(len(words_a), len(words_b))
    original_sim = _original_title_sim(a, b)
    author_sim, author_unknown = best_author_similarity(a, b)

    same_language = different_language = 0.0
    if a.languages and b.languages:
        if a.languages & b.languages:
            same_language = 1.0
        else:
            different_language = 1.0

    year_closeness = 0.0
    if a.year is not None and b.year is not None:
        year_closeness = 1.0 - min(abs(a.year - b.year), 50) / 50.0

    shared_isbn = 1.0 if a.isbns and (a.isbns & b.isbns) else 0.0
    number_conflict = 1.0 if (a.numbers or b.numbers) and a.numbers != b.numbers else 0.0
    title_length = min(len(a.main.split()), len(b.main.split()), 5) / 5.0

    pages_closeness = 0.0
    if a.pages and b.pages:
        pages_closeness = 1.0 - abs(a.pages - b.pages) / max(a.pages, b.pages)

    return [
        main_sim,
        full_sim,
        prefix,
        containment,
        original_sim,
        author_sim,
        author_unknown,
        same_language,
        different_language,
        year_closeness,
        shared_isbn,
        number_conflict,
        title_length,
        pages_closeness,
        main_sim * author_sim,
        author_unknown * (1.0 - title_length),
    ]


def featurize(prepared, pairs, chunk=50_000):
    """Feature matrix (numpy, one row per pair) for a list of (i, j) index pairs."""
    import numpy as np

    blocks = []
    for start in range(0, len(pairs), chunk):
        rows = [pair_features(prepared[i], prepared[j]) for i, j in pairs[start : start + chunk]]
        blocks.append(np.asarray(rows, dtype=np.float32))
    if not blocks:
        return np.zeros((0, len(FEATURE_NAMES)), dtype=np.float32)
    return np.concatenate(blocks)
