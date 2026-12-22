"""Error breakdown: which same-work pairs were missed, and which merges were wrong."""

from __future__ import annotations

import random
from collections import Counter, defaultdict

from .features import FEATURE_NAMES, pair_features

_IDX = {name: i for i, name in enumerate(FEATURE_NAMES)}


def missed_pairs(pred, true):
    """Pairs of the same work that ended up in different predicted clusters."""
    by_true = defaultdict(list)
    for index, t in enumerate(true):
        by_true[t].append(index)
    for members in by_true.values():
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                if pred[members[a]] != pred[members[b]]:
                    yield members[a], members[b]


def false_merge_pairs(pred, true):
    """Pairs of different works that ended up in one predicted cluster."""
    by_pred = defaultdict(list)
    for index, p in enumerate(pred):
        by_pred[p].append(index)
    for members in by_pred.values():
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                if true[members[a]] != true[members[b]]:
                    yield members[a], members[b]


def _describe(record):
    author = record.authors[0] if record.authors else "(no author)"
    language = ",".join(record.languages) or "?"
    return "%s / %s [%s]" % (record.title[:70], author[:40], language)


def language_relation(a, b):
    if not a.languages or not b.languages:
        return "language missing on a record"
    if a.languages & b.languages:
        return "same language"
    return "different languages (translations)"


def missed_breakdown(records, prepared, pred, true, candidate_pairs, matched_pairs, examples=8, seed=0):
    """Count missed pairs by language relation, by stage, and by title likeness."""
    candidates = set(candidate_pairs)
    matched = set(matched_pairs)
    by_language = Counter()
    by_stage = Counter()
    different_title = Counter()
    by_language_stage = Counter()
    sample = defaultdict(list)
    total = 0
    for i, j in missed_pairs(pred, true):
        total += 1
        a, b = prepared[i], prepared[j]
        relation = language_relation(a, b)
        if (i, j) in matched:
            stage = "scored as a match, but the merge was refused by the author check"
        elif (i, j) in candidates:
            stage = "compared, scored below the threshold"
        else:
            stage = "never compared (no shared blocking key)"
        row = pair_features(a, b)
        by_language[relation] += 1
        by_stage[stage] += 1
        by_language_stage[(relation, stage)] += 1
        if max(row[_IDX["main_title_sim"]], row[_IDX["original_title_sim"]]) < 0.6:
            different_title[relation] += 1
        sample[relation].append((i, j))
    rng = random.Random(seed)
    shown = {}
    for relation, pairs in sample.items():
        picks = rng.sample(pairs, min(examples, len(pairs)))
        shown[relation] = [[_describe(records[i]), _describe(records[j])] for i, j in picks]
    return {
        "missed_pairs": total,
        "by_language": dict(by_language),
        "titles_look_different_by_language": dict(different_title),
        "by_stage": dict(by_stage),
        "by_language_and_stage": {"%s | %s" % key: value for key, value in by_language_stage.items()},
        "examples": shown,
    }


def _false_merge_kind(row, directly_matched):
    same_title = row[_IDX["main_title_sim"]] >= 0.92 or row[_IDX["original_title_sim"]] >= 0.92
    if row[_IDX["number_conflict"]]:
        return "titles carry different numbers (volumes of a set or series)"
    if same_title and row[_IDX["author_unknown"]]:
        return "same title, author missing on a record"
    if same_title and row[_IDX["author_sim"]] >= 0.8:
        return "same title and same author, but two work keys in the ground truth"
    if same_title:
        return "same title, different authors"
    if directly_matched:
        return "different titles, scored as a match"
    return "different titles, joined through a chain of other records"


def false_merge_breakdown(records, prepared, pred, true, matched_pairs, examples=12):
    """Count false merges by kind and list the work pairs merged most often."""
    matched = set(matched_pairs)
    by_kind = Counter()
    direct = 0
    total = 0
    work_pairs = Counter()
    work_pair_example = {}
    work_pair_kind = defaultdict(Counter)
    for i, j in false_merge_pairs(pred, true):
        total += 1
        is_direct = (i, j) in matched
        direct += is_direct
        kind = _false_merge_kind(pair_features(prepared[i], prepared[j]), is_direct)
        by_kind[kind] += 1
        key = tuple(sorted((true[i], true[j])))
        work_pairs[key] += 1
        work_pair_kind[key][kind] += 1
        if key not in work_pair_example or is_direct:
            work_pair_example[key] = (i, j)
    top = []
    for key, count in work_pairs.most_common(examples):
        i, j = work_pair_example[key]
        top.append(
            {
                "pairs": count,
                "kind": work_pair_kind[key].most_common(1)[0][0],
                "record_a": _describe(records[i]),
                "record_b": _describe(records[j]),
            }
        )
    return {
        "false_merge_pairs": total,
        "directly_matched_pairs": direct,
        "joined_only_through_other_records": total - direct,
        "distinct_work_pairs_merged": len(work_pairs),
        "by_kind": dict(by_kind),
        "most_merged_work_pairs": top,
    }
