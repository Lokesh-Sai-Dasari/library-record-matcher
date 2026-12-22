import pytest

from recordmatch import metrics


def test_perfect_clustering_scores_one():
    true = ["w1", "w1", "w2", "w2", "w3"]
    pred = [7, 7, 9, 9, 4]
    scores = metrics.pairwise_scores(pred, true)
    assert scores["precision"] == scores["recall"] == scores["f1"] == 1.0
    assert metrics.bcubed_scores(pred, true)["f1"] == 1.0
    assert metrics.exact_work_recovery(pred, true) == {"works": 2, "recovered": 2, "share": 1.0}


def test_pairwise_counts_by_hand():
    # true works: {0,1,2} and {3,4}; prediction splits the first and merges across
    true = ["a", "a", "a", "b", "b"]
    pred = [0, 0, 1, 1, 1]
    scores = metrics.pairwise_scores(pred, true)
    # predicted pairs: (0,1) (2,3) (2,4) (3,4) -> 4, correct: (0,1) (3,4) -> 2, true pairs: 3 + 1 = 4
    assert scores["true_positive_pairs"] == 2
    assert scores["false_positive_pairs"] == 2
    assert scores["false_negative_pairs"] == 2
    assert scores["precision"] == pytest.approx(0.5)
    assert scores["recall"] == pytest.approx(0.5)
    assert metrics.exact_work_recovery(pred, true)["recovered"] == 0


def test_bcubed_by_hand():
    true = ["a", "a", "b"]
    pred = [0, 0, 0]
    scores = metrics.bcubed_scores(pred, true)
    # precision: records 0,1 -> 2/3 each, record 2 -> 1/3 ; recall is 1 for all
    assert scores["precision"] == pytest.approx((2 / 3 + 2 / 3 + 1 / 3) / 3)
    assert scores["recall"] == pytest.approx(1.0)


def test_pair_completeness():
    true = ["a", "a", "a", "b"]
    kept = metrics.pair_completeness([(0, 1), (0, 3)], true)
    assert kept == {"true_pairs": 3, "true_pairs_kept": 1, "share": pytest.approx(1 / 3)}
