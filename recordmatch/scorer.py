"""Two ways to decide whether a compared pair is the same work.

1. ``rule_scores``: a handful of hand-written rules on the pair features.
2. ``LearnedScorer``: logistic regression fitted on labelled pairs from the
   training works. It outputs a probability; pairs above a threshold match.
"""

from __future__ import annotations

from .features import FEATURE_NAMES

_IDX = {name: i for i, name in enumerate(FEATURE_NAMES)}


def rule_match(row):
    """Hand-written decision for one feature row."""
    title_length = row[_IDX["title_length"]]
    if row[_IDX["shared_isbn"]] and row[_IDX["main_title_sim"]] >= 0.6:
        return True
    if row[_IDX["number_conflict"]]:
        return False
    title_ok = (
        row[_IDX["main_title_sim"]] >= 0.92
        or row[_IDX["original_title_sim"]] >= 0.92
        or (row[_IDX["title_prefix"]] and title_length >= 0.4)
    )
    if not title_ok:
        return False
    if row[_IDX["author_unknown"]]:
        return title_length >= 0.4  # no author to check: only trust titles of 2+ words
    return row[_IDX["author_sim"]] >= 0.8


def rule_scores(rows):
    """1.0 where the rules say match, else 0.0 (same interface as the learned scorer)."""
    return [1.0 if rule_match(row) else 0.0 for row in rows]


class LearnedScorer:
    """Logistic regression over the pair features."""

    def __init__(self):
        self.model = None

    def fit(self, rows, labels):
        """Fit on feature rows and 0/1 labels. Returns False if there is too little data."""
        import numpy as np
        from sklearn.linear_model import LogisticRegression

        y = np.asarray(labels, dtype=int)
        if len(y) < 20 or y.min() == y.max():
            return False
        self.model = LogisticRegression(max_iter=2000)
        self.model.fit(np.asarray(rows, dtype=float), y)
        return True

    def probabilities(self, rows):
        import numpy as np

        if not len(rows):
            return np.zeros(0)
        return self.model.predict_proba(np.asarray(rows, dtype=float))[:, 1]

    def weights(self):
        """Feature name -> learned weight, plus the intercept."""
        out = {name: float(w) for name, w in zip(FEATURE_NAMES, self.model.coef_[0])}
        out["(intercept)"] = float(self.model.intercept_[0])
        return out
