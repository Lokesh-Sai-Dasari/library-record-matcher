"""The experiment: download (or load cached) data, split, match, measure."""

from __future__ import annotations

import json
import platform
import random
import statistics
import time
from collections import Counter, defaultdict
from pathlib import Path

from . import metrics
from .blocking import candidate_pairs
from .cluster import cluster_pairs, cluster_pairs_guarded, labels_from_keys
from .dataset import build_dataset, prepare, split_records
from .errors import false_merge_breakdown, missed_breakdown
from .features import best_author_similarity, featurize
from .fetch import OpenLibraryClient, collect_raw_editions
from .normalize import norm_text
from .scorer import LearnedScorer, rule_scores

DEFAULT_SUBJECTS = [
    "fantasy", "science fiction", "mystery", "romance", "historical fiction", "poetry", "drama",
    "juvenile fiction", "classic literature", "biography", "history", "philosophy", "religion",
    "psychology", "economics", "political science", "mathematics", "physics", "chemistry",
    "biology", "medicine", "computer science", "art", "music", "cooking", "travel",
]
SMOKE_SUBJECTS = ["fantasy", "mathematics"]


# ----------------------------------------------------------------------------- methods

def baseline_labels(records):
    """Baseline: same normalized title and same normalized first author, exactly."""
    keys = []
    for record in records:
        first_author = norm_text(record.authors[0]) if record.authors else ""
        keys.append((norm_text(record.title), first_author))
    return labels_from_keys(keys)


def score_candidates(records, score_fn, max_block_size=300):
    """Normalize, block and score. Returns everything needed to cluster afterwards."""
    import numpy as np

    timings = {}
    t = time.perf_counter()
    prepared = [prepare(record) for record in records]
    timings["normalize"] = time.perf_counter() - t

    t = time.perf_counter()
    pairs, blocking_stats = candidate_pairs(prepared, max_block_size)
    timings["blocking"] = time.perf_counter() - t

    # Score in chunks so a few million candidate pairs never sit in memory as features.
    scores = []
    timings["pair_features"] = 0.0
    timings["scoring"] = 0.0
    chunk = 50_000
    for begin in range(0, len(pairs), chunk):
        t = time.perf_counter()
        rows = featurize(prepared, pairs[begin : begin + chunk])
        timings["pair_features"] += time.perf_counter() - t
        t = time.perf_counter()
        scores.append(np.asarray(score_fn(rows), dtype=np.float32))
        timings["scoring"] += time.perf_counter() - t
    scores = np.concatenate(scores) if scores else np.zeros(0, dtype=np.float32)
    return {"prepared": prepared, "pairs": pairs, "scores": scores, "blocking": blocking_stats, "timings": timings}


def cluster_scored(scored, threshold, guard):
    """Cluster the pairs scoring at least ``threshold``. Returns (labels, matched pairs, refused links)."""
    prepared, pairs, scores = scored["prepared"], scored["pairs"], scored["scores"]
    keep = [k for k in range(len(pairs)) if scores[k] >= threshold]
    matched = [pairs[k] for k in keep]
    if not guard:
        return cluster_pairs(len(prepared), matched), matched, 0
    family_names = [{author[-1] for author in p.authors} for p in prepared]

    def same_author(i, j):
        return best_author_similarity(prepared[i], prepared[j])[0] >= 0.8

    links = [(float(scores[k]), pairs[k][0], pairs[k][1]) for k in keep]
    labels, refused = cluster_pairs_guarded(len(prepared), links, family_names, same_author)
    return labels, matched, refused


def run_matcher(records, score_fn, threshold=0.5, guard=False, max_block_size=300):
    """Block, score and cluster a list of records.

    ``score_fn`` maps a feature matrix to one score per pair. ``guard`` turns
    on the author check during clustering.
    """
    start = time.perf_counter()
    scored = score_candidates(records, score_fn, max_block_size)
    t = time.perf_counter()
    labels, matched, refused = cluster_scored(scored, threshold, guard)
    timings = scored["timings"]
    timings["clustering"] = time.perf_counter() - t
    timings["total"] = time.perf_counter() - start
    return {
        "labels": labels,
        "prepared": scored["prepared"],
        "pairs": scored["pairs"],
        "matched": matched,
        "refused_links": refused,
        "blocking": scored["blocking"],
        "timings": timings,
    }


def evaluate(labels, true):
    return {
        "pairwise": metrics.pairwise_scores(labels, true),
        "bcubed": metrics.bcubed_scores(labels, true),
        "exact_works": metrics.exact_work_recovery(labels, true),
        "predicted_clusters": len(set(labels)),
        "true_works": len(set(true)),
    }


def training_pairs(records, truth, max_block_size, max_pairs, seed):
    """Candidate pairs of the training works with features and 0/1 same-work labels."""
    prepared = [prepare(record) for record in records]
    pairs, _stats = candidate_pairs(prepared, max_block_size)
    total = len(pairs)
    if total > max_pairs:
        pairs = sorted(random.Random(seed).sample(pairs, max_pairs))
    rows = featurize(prepared, pairs)
    labels = [1 if truth[records[i].rid] == truth[records[j].rid] else 0 for i, j in pairs]
    return rows, labels, total


def choose_threshold(scored, true, guard):
    """Pick the probability cut-off with the best pairwise F1 after clustering."""
    best = (0.5, -1.0)
    curve = []
    for step in range(10, 49):
        threshold = step / 50.0  # 0.20 .. 0.96
        labels, _matched, _refused = cluster_scored(scored, threshold, guard)
        f1 = metrics.pairwise_scores(labels, true)["f1"]
        curve.append((threshold, f1))
        if f1 > best[1]:
            best = (threshold, f1)
    return best[0], best[1], curve


# ----------------------------------------------------------------------------- experiment

def dataset_summary(records, truth):
    per_work = Counter(truth[r.rid] for r in records)
    sizes = sorted(per_work.values())
    languages = Counter(lang for r in records for lang in r.languages)
    n = len(records) or 1
    return {
        "records": len(records),
        "works": len(per_work),
        "works_with_2_or_more_records": sum(1 for s in sizes if s >= 2),
        "records_per_work_median": statistics.median(sizes) if sizes else 0,
        "records_per_work_max": sizes[-1] if sizes else 0,
        "share_with_author": sum(1 for r in records if r.authors) / n,
        "share_with_language": sum(1 for r in records if r.languages) / n,
        "share_with_isbn": sum(1 for r in records if r.isbns) / n,
        "share_with_original_title": sum(1 for r in records if r.original_titles) / n,
        "share_not_english": sum(1 for r in records if r.languages and "eng" not in r.languages) / n,
        "distinct_languages": len(languages),
        "top_languages": languages.most_common(8),
    }


def leakage_check(parts, truth, eval_split):
    """Do held-out works share a title + author with works used for fitting or tuning?

    The split is by Open Library work key, but Open Library sometimes holds
    the same book under two work keys. Such twins can land on both sides.
    """
    def signatures(record):
        p = prepare(record)
        return {(p.main, key) for key in p.author_keys}

    seen_elsewhere = set()
    for name, records in parts.items():
        if name != eval_split:
            for record in records:
                seen_elsewhere |= signatures(record)
    works = set()
    touched = set()
    inside = defaultdict(set)
    for record in parts[eval_split]:
        work = truth[record.rid]
        works.add(work)
        sigs = signatures(record)
        if sigs & seen_elsewhere:
            touched.add(work)
        for sig in sigs:
            inside[sig].add(work)
    twins = set()
    for group in inside.values():
        if len(group) > 1:
            twins |= group
    return {
        "eval_works": len(works),
        "eval_works_sharing_title_and_author_with_other_splits": len(touched),
        "eval_works_sharing_title_and_author_with_another_eval_work": len(twins),
    }


def run_experiment(records, truth, seed=0, max_block_size=300, dev=False, log=print):
    """Fit on train works, tune on validation works, report on held-out works."""
    parts = split_records(records, truth, seed)
    eval_split = "val" if dev else "test"
    result = {
        "eval_split": eval_split,
        "split_sizes": {
            name: {"records": len(rs), "works": len({truth[r.rid] for r in rs})} for name, rs in parts.items()
        },
        "leakage_check": leakage_check(parts, truth, eval_split),
    }

    # --- fit the learned scorer on training works
    t = time.perf_counter()
    train_rows, train_labels, train_total = training_pairs(parts["train"], truth, max_block_size, 600_000, seed)
    scorer = LearnedScorer()
    fitted = scorer.fit(train_rows, train_labels)
    result["training"] = {
        "candidate_pairs": train_total,
        "pairs_used": len(train_labels),
        "positive_pairs": int(sum(train_labels)),
        "fitted": bool(fitted),
        "seconds": time.perf_counter() - t,
    }
    log("  training pairs: %d (%d same-work), model fitted: %s" % (len(train_labels), sum(train_labels), fitted))

    # --- the methods: name -> (score function, threshold, author check on/off)
    setups = {"blocking_plus_rules": [rule_scores, 0.5, False]}
    if fitted:
        result["model_weights"] = scorer.weights()
        val = parts["val"]
        val_true = [truth[r.rid] for r in val]
        val_scored = score_candidates(val, scorer.probabilities, max_block_size)
        result["validation"] = {}
        for name, guard in (("blocking_plus_learned_scorer", False), ("blocking_plus_learned_scorer_author_check", True)):
            threshold, f1, curve = choose_threshold(val_scored, val_true, guard)
            setups[name] = [scorer.probabilities, threshold, guard]
            result["validation"][name] = {"threshold": threshold, "pairwise_f1": f1, "curve": curve}
            log("  %s: threshold %.2f chosen on validation works (F1 %.4f there)" % (name, threshold, f1))
        # the main method is whichever learned variant did better on validation
        main_name = max(result["validation"], key=lambda k: result["validation"][k]["pairwise_f1"])
    else:
        main_name = "blocking_plus_rules"
    result["main_method"] = main_name
    result["thresholds"] = {name: setup[1] for name, setup in setups.items()}

    # --- evaluate every method on the same held-out records
    held = parts[eval_split]
    true = [truth[r.rid] for r in held]
    methods = {}

    t = time.perf_counter()
    base = baseline_labels(held)
    base_seconds = time.perf_counter() - t
    methods["baseline_exact_title_author"] = evaluate(base, true)
    methods["baseline_exact_title_author"]["seconds"] = base_seconds

    runs = {}
    for name, (score_fn, threshold, guard) in setups.items():
        run = run_matcher(held, score_fn, threshold, guard, max_block_size)
        runs[name] = run
        methods[name] = evaluate(run["labels"], true)
        methods[name]["seconds"] = run["timings"]["total"]
        methods[name]["timings"] = run["timings"]
        methods[name]["records_per_second"] = len(held) / run["timings"]["total"] if run["timings"]["total"] else 0.0
        methods[name]["refused_links"] = run["refused_links"]
    result["methods"] = methods

    main = runs[main_name]
    blocking = dict(main["blocking"])
    blocking["pair_completeness"] = metrics.pair_completeness(main["pairs"], true)
    result["blocking"] = blocking
    result["errors"] = {
        "missed": missed_breakdown(held, main["prepared"], main["labels"], true, main["pairs"], main["matched"], seed=seed),
        "false_merges": false_merge_breakdown(held, main["prepared"], main["labels"], true, main["matched"]),
        "baseline_missed": missed_breakdown(held, main["prepared"], base, true, [], [], examples=0, seed=seed)["by_language"],
    }

    # --- scale check: the same fitted matcher over every record at once
    everything = parts["train"] + parts["val"] + parts["test"]
    score_fn, threshold, guard = setups[main_name]
    scale = run_matcher(everything, score_fn, threshold, guard, max_block_size)
    result["all_records_scale_run"] = {
        "note": "Timing and blocking only. Includes the works used for fitting, so no accuracy is reported from it.",
        "records": len(everything),
        "blocking": scale["blocking"],
        "timings": scale["timings"],
        "records_per_second": len(everything) / scale["timings"]["total"] if scale["timings"]["total"] else 0.0,
    }
    return result


def load_records(config, log=print):
    """Download or load from cache, then build records with and without original titles."""
    client = OpenLibraryClient(
        Path(config["data_dir"]) / "cache", requests_per_second=config["rps"], offline=config["offline"]
    )
    t = time.perf_counter()
    raw = collect_raw_editions(
        client, config["subjects"], config["works_per_subject"], config["max_editions_per_work"],
        seed=config["seed"], log=log,
    )
    fetch = {
        "network_requests": client.network_requests,
        "cache_hits": client.cache_hits,
        "seconds": time.perf_counter() - t,
        "raw_edition_records": len(raw),
    }
    log("  %d network requests, %d cache hits, %.0f s" % (fetch["network_requests"], fetch["cache_hits"], fetch["seconds"]))
    return raw, fetch


def run(config, log=print):
    """Whole pipeline. Returns the results dictionary (also written to out_dir)."""
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    log("1/4 collecting edition records from Open Library")
    raw, fetch = load_records(config, log)

    log("2/4 building records (work key hidden from the matcher)")
    records, truth = build_dataset(raw, use_original_titles=True)
    summary = dataset_summary(records, truth)
    log("  %d records, %d works" % (summary["records"], summary["works"]))

    log("3/4 main experiment")
    result = run_experiment(records, truth, config["seed"], config["max_block_size"], config["dev"], log)

    log("4/4 ablation: the same experiment without the original-title fields")
    records_plain, truth_plain = build_dataset(raw, use_original_titles=False)
    ablation = run_experiment(records_plain, truth_plain, config["seed"], config["max_block_size"], config["dev"], log)

    out = {
        "started": started,
        "config": {k: v for k, v in config.items()},
        "machine": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "python": platform.python_version(),
        },
        "fetch": fetch,
        "dataset": summary,
        **result,
        "ablation_without_original_titles": {
            "thresholds": ablation["thresholds"],
            "methods": ablation["methods"],
            "pair_completeness": ablation["blocking"]["pair_completeness"],
            "missed_by_language": ablation["errors"]["missed"]["by_language"],
        },
    }
    out_dir = Path(config["out_dir"])
    out_dir.mkdir(parents=True, exist_ok=True)
    with open(out_dir / "results.json", "w", encoding="utf-8") as fh:
        json.dump(out, fh, indent=2, ensure_ascii=False)
    from .report import markdown_table, render

    text = render(out)
    with open(out_dir / "report.txt", "w", encoding="utf-8") as fh:
        fh.write(text)
    with open(out_dir / "results_table.md", "w", encoding="utf-8") as fh:
        fh.write(markdown_table(out["methods"]))
    return out, text
