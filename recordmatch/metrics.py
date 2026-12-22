"""Scores for a predicted grouping against the true grouping.

All functions take two equal-length lists: the predicted cluster label and the
true work label of every record.
"""

from __future__ import annotations

from collections import Counter, defaultdict


def _pairs(n):
    return n * (n - 1) // 2


def _prf(tp, predicted, actual):
    precision = tp / predicted if predicted else 1.0
    recall = tp / actual if actual else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def pairwise_scores(pred, true):
    """Precision, recall and F1 over pairs of records.

    A pair counts as predicted-positive when both records are in the same
    predicted cluster, and as truly positive when both belong to one work.
    Counted from cluster sizes, so no pair is ever enumerated.
    """
    both = Counter(zip(pred, true))
    tp = sum(_pairs(c) for c in both.values())
    predicted = sum(_pairs(c) for c in Counter(pred).values())
    actual = sum(_pairs(c) for c in Counter(true).values())
    precision, recall, f1 = _prf(tp, predicted, actual)
    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "true_positive_pairs": tp,
        "false_positive_pairs": predicted - tp,
        "false_negative_pairs": actual - tp,
    }


def bcubed_scores(pred, true):
    """B-cubed precision, recall and F1: the per-record average view.

    For each record: what share of its predicted cluster really is the same
    work (precision), and what share of its work landed in its cluster
    (recall). Unlike pairwise scores, big works do not dominate.
    """
    n = len(pred)
    if n == 0:
        return {"precision": 1.0, "recall": 1.0, "f1": 1.0}
    both = Counter(zip(pred, true))
    pred_sizes = Counter(pred)
    true_sizes = Counter(true)
    precision = sum(c * c / pred_sizes[p] for (p, _t), c in both.items()) / n
    recall = sum(c * c / true_sizes[t] for (_p, t), c in both.items()) / n
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {"precision": precision, "recall": recall, "f1": f1}


def exact_work_recovery(pred, true, min_size=2):
    """Share of works (with at least ``min_size`` records) rebuilt exactly.

    "Exactly" means one predicted cluster holds all of the work's records and
    nothing else.
    """
    by_true = defaultdict(set)
    by_pred = defaultdict(set)
    for index, (p, t) in enumerate(zip(pred, true)):
        by_true[t].add(index)
        by_pred[p].add(index)
    works = [members for members in by_true.values() if len(members) >= min_size]
    if not works:
        return {"works": 0, "recovered": 0, "share": 1.0}
    recovered = sum(1 for members in works if by_pred[pred[next(iter(members))]] == members)
    return {"works": len(works), "recovered": recovered, "share": recovered / len(works)}


def pair_completeness(candidate_pairs, true):
    """Share of true same-work pairs that survive blocking (the recall ceiling)."""
    actual = sum(_pairs(c) for c in Counter(true).values())
    kept = sum(1 for i, j in candidate_pairs if true[i] == true[j])
    return {"true_pairs": actual, "true_pairs_kept": kept, "share": kept / actual if actual else 1.0}
