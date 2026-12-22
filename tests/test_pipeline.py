from recordmatch.dataset import Record, build_dataset, prepare, split_of
from recordmatch.errors import false_merge_pairs, missed_pairs
from recordmatch.features import FEATURE_NAMES, pair_features
from recordmatch.pipeline import baseline_labels, run_matcher
from recordmatch.scorer import rule_scores

RECORDS = [
    Record("e1", title="Pride and Prejudice", authors=["Jane Austen"], languages=["eng"]),
    Record("e2", title="Pride & prejudice : a novel", authors=["Austen, Jane, 1775-1817"], languages=["eng"]),
    Record("e3", title="Pride and prejudice"),  # no author on the record
    Record("e4", title="Orgullo y prejuicio", authors=["Jane Austen"], original_titles=["Pride and Prejudice"], languages=["spa"]),
    Record("e5", title="Emma", authors=["Jane Austen"], languages=["eng"]),
    Record("e6", title="Emma", authors=["Austen, Jane"], languages=["eng"]),
    Record("e7", title="Pride and Prejudice", authors=["Some Other Writer"], languages=["eng"]),
]
TRUE = ["w1", "w1", "w1", "w1", "w2", "w2", "w3"]


def test_baseline_only_joins_identical_title_and_author():
    labels = baseline_labels(RECORDS)
    assert labels[4] != labels[5]  # "Jane Austen" vs "Austen, Jane" defeats the exact match
    assert labels[0] != labels[1]
    assert len(set(labels)) == 7


def test_rule_matcher_groups_name_forms_subtitles_and_translations():
    run = run_matcher(RECORDS, rule_scores)
    labels = run["labels"]
    assert labels[0] == labels[1] == labels[2] == labels[3]
    assert labels[4] == labels[5]
    assert labels[0] != labels[4]
    assert run["blocking"]["candidate_pairs"] < run["blocking"]["all_pairs"]


def test_authorless_record_can_chain_a_false_merge():
    # e7 has the same title but another author. It is not matched to e1 directly,
    # but the authorless e3 matches both, so union-find joins them. The error
    # breakdown must be able to see this.
    labels = run_matcher(RECORDS, rule_scores)["labels"]
    assert labels[6] == labels[0]
    assert (0, 6) in set(false_merge_pairs(labels, TRUE))
    assert list(missed_pairs(labels, TRUE)) == []


def test_author_check_stops_the_chained_merge():
    labels = run_matcher(RECORDS, rule_scores, guard=True)["labels"]
    assert labels[0] == labels[1] == labels[3]
    assert labels[6] != labels[0]  # the other writer's book stays out
    assert labels[4] == labels[5]


def test_pair_features_shape_and_signals():
    a, b, other = prepare(RECORDS[0]), prepare(RECORDS[1]), prepare(RECORDS[6])
    row = dict(zip(FEATURE_NAMES, pair_features(a, b)))
    assert len(row) == len(FEATURE_NAMES)
    assert row["main_title_sim"] == 1.0
    assert row["author_sim"] >= 0.9
    assert dict(zip(FEATURE_NAMES, pair_features(a, other)))["author_sim"] == 0.0


def test_work_key_is_kept_out_of_records():
    raw = [{"key": "/books/OL1M", "title": "Emma", "works": [{"key": "/works/OL9W"}], "authors": [{"key": "/authors/OL1A", "name": "Jane Austen"}]}]
    records, truth = build_dataset(raw)
    assert truth == {"OL1M": "/works/OL9W"}
    assert "OL9W" not in repr(records[0])
    assert "OL1A" not in repr(records[0])  # author identifiers are not used either, only names


def test_split_is_deterministic_and_by_work():
    assert split_of("/works/OL1W", seed=0) == split_of("/works/OL1W", seed=0)
    parts = {split_of("/works/OL%dW" % i, seed=0) for i in range(200)}
    assert parts == {"train", "val", "test"}


def test_split_records_keeps_each_work_in_one_part():
    from recordmatch.dataset import split_records

    records = [Record("r%d" % i, title="t") for i in range(300)]
    truth = {r.rid: "/works/OL%dW" % (i // 3) for i, r in enumerate(records)}
    parts = split_records(records, truth, seed=0)
    assert sum(len(v) for v in parts.values()) == 300
    seen = {}
    for name, rs in parts.items():
        for r in rs:
            assert seen.setdefault(truth[r.rid], name) == name
