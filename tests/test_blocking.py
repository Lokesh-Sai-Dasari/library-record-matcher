from recordmatch.blocking import blocking_keys, candidate_pairs, title_token_counts
from recordmatch.dataset import Record, prepare


def _prep(*records):
    return [prepare(r) for r in records]


def test_same_title_different_punctuation_share_a_block():
    prepared = _prep(
        Record("a", title="The Blade Itself", authors=["Joe Abercrombie"]),
        Record("b", title="Blade itself.", subtitle="Book One"),
        Record("c", title="Introductory Mathematical Analysis", authors=["Ernest F. Haeussler"]),
    )
    pairs, stats = candidate_pairs(prepared)
    assert pairs == [(0, 1)]
    assert stats["all_pairs"] == 3
    assert stats["comparisons_avoided"] == 2


def test_translation_meets_original_through_original_title():
    prepared = _prep(
        Record("a", title="Small Gods", authors=["Terry Pratchett"], languages=["eng"]),
        Record("b", title="Les Petits Dieux", original_titles=["Small Gods"], languages=["fre"]),
    )
    pairs, _ = candidate_pairs(prepared)
    assert pairs == [(0, 1)]


def test_shared_isbn_is_a_key():
    prepared = _prep(
        Record("a", title="Dune", isbns=["0441013597"]),
        Record("b", title="Dune (Movie Tie-In)", isbns=["9780441013593"]),
    )
    keys_a = blocking_keys(prepared[0], title_token_counts(prepared))
    keys_b = blocking_keys(prepared[1], title_token_counts(prepared))
    assert "I:9780441013593" in keys_a & keys_b


def test_oversized_blocks_are_skipped():
    prepared = _prep(*[Record(str(i), title="Poems") for i in range(6)])
    pairs, stats = candidate_pairs(prepared, max_block_size=5)
    assert pairs == []
    assert stats["blocks_skipped_too_big"] == 1
    pairs, _ = candidate_pairs(prepared, max_block_size=6)
    assert len(pairs) == 15
