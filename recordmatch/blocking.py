"""Blocking: decide which pairs of records are worth comparing at all.

Comparing every record with every other record costs n*(n-1)/2 comparisons.
Instead each record gets a few cheap keys, and only records that share a key
are compared. The keys are chosen so that two editions of one work almost
always share at least one of them.
"""

from __future__ import annotations

from collections import Counter, defaultdict


def title_token_counts(prepared):
    """How many records each title word appears in (used to find rare words)."""
    counts = Counter()
    for p in prepared:
        counts.update(set(p.main.split()))
    return counts


def blocking_keys(p, token_counts):
    """Return the set of blocking keys for one prepared record."""
    keys = set()
    tokens = p.main.split()
    if p.main:
        keys.add("T:" + p.main)  # whole main title
    for original in p.originals:
        keys.add("T:" + original)  # a translation meets its original here
    if len(tokens) >= 3:
        keys.add("P:" + " ".join(tokens[:2]))  # first two words, catches trailing extras
    content = [t for t in set(tokens) if len(t) >= 3]
    if len(content) >= 2:
        rare = sorted(content, key=lambda t: (token_counts.get(t, 0), t))[:2]
        keys.add("R:" + "|".join(sorted(rare)))  # two rarest words, catches word-order changes
    for key in p.author_keys:
        keys.add("A:" + key)  # same author (family name + first initial): retitled editions meet here
    for isbn in p.isbns:
        keys.add("I:" + isbn)
    return keys


def candidate_pairs(prepared, max_block_size=300):
    """Return (pairs, stats). ``pairs`` is a sorted list of (i, j) with i < j.

    Blocks bigger than ``max_block_size`` are skipped: a key shared by that
    many records (for example the title "Poems") is too common to be useful
    and would bring back the quadratic cost.
    """
    token_counts = title_token_counts(prepared)
    blocks = defaultdict(list)
    for index, p in enumerate(prepared):
        for key in blocking_keys(p, token_counts):
            blocks[key].append(index)

    pairs = set()
    skipped = 0
    for members in blocks.values():
        size = len(members)
        if size < 2:
            continue
        if size > max_block_size:
            skipped += 1
            continue
        for a in range(size):
            ia = members[a]
            for b in range(a + 1, size):
                pairs.add((ia, members[b]))
    n = len(prepared)
    all_pairs = n * (n - 1) // 2
    stats = {
        "records": n,
        "blocks": len(blocks),
        "blocks_skipped_too_big": skipped,
        "candidate_pairs": len(pairs),
        "all_pairs": all_pairs,
        "comparisons_avoided": all_pairs - len(pairs),
        "reduction_ratio": (1.0 - len(pairs) / all_pairs) if all_pairs else 0.0,
    }
    return sorted(pairs), stats
