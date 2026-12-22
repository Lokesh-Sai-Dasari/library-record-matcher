"""Render the results dictionary as a plain-text report."""

from __future__ import annotations

METHOD_TITLES = {
    "baseline_exact_title_author": "Baseline: exact title + first author",
    "blocking_plus_rules": "Blocking + hand-written rules",
    "blocking_plus_learned_scorer": "Blocking + learned scorer",
    "blocking_plus_learned_scorer_author_check": "Blocking + learned scorer + author check",
}


def _pct(x):
    return "%.1f%%" % (100.0 * x)


def _method_table(methods):
    lines = [
        "%-42s %9s %9s %9s   %9s %9s %9s   %s"
        % ("method", "pair P", "pair R", "pair F1", "B3 P", "B3 R", "B3 F1", "works rebuilt exactly"),
    ]
    for name, title in METHOD_TITLES.items():
        if name not in methods:
            continue
        m = methods[name]
        pw, b3, ex = m["pairwise"], m["bcubed"], m["exact_works"]
        lines.append(
            "%-42s %9.4f %9.4f %9.4f   %9.4f %9.4f %9.4f   %d / %d (%s)"
            % (title, pw["precision"], pw["recall"], pw["f1"], b3["precision"], b3["recall"], b3["f1"],
               ex["recovered"], ex["works"], _pct(ex["share"]))
        )
    return lines


def _counts(title, counts, total=None):
    lines = [title]
    total = total if total is not None else sum(counts.values())
    for key, value in sorted(counts.items(), key=lambda kv: -kv[1]):
        share = _pct(value / total) if total else "-"
        lines.append("  %8d  %6s  %s" % (value, share, key))
    return lines


def render(out):
    L = []
    d = out["dataset"]
    L.append("library-record-matcher results  (%s)" % out["started"])
    L.append("=" * 78)
    L.append("DATA  (Open Library, public JSON APIs)")
    L.append("  records: %d   works: %d   works with 2+ records: %d" % (d["records"], d["works"], d["works_with_2_or_more_records"]))
    L.append("  records per work: median %s, max %s" % (d["records_per_work_median"], d["records_per_work_max"]))
    L.append(
        "  share of records with: author %s, language %s, ISBN %s, an original-title field %s"
        % (_pct(d["share_with_author"]), _pct(d["share_with_language"]), _pct(d["share_with_isbn"]), _pct(d["share_with_original_title"]))
    )
    L.append("  not in English: %s of records   distinct languages: %d" % (_pct(d["share_not_english"]), d["distinct_languages"]))
    L.append("  top languages: " + ", ".join("%s %d" % (k, v) for k, v in d["top_languages"]))
    f = out["fetch"]
    L.append("  network requests this run: %d   cache hits: %d   fetch time: %.0f s" % (f["network_requests"], f["cache_hits"], f["seconds"]))
    L.append("")
    L.append("SPLIT  (by work, so no work is on both sides)")
    for name in ("train", "val", "test"):
        s = out["split_sizes"][name]
        L.append("  %-5s %6d records  %5d works" % (name, s["records"], s["works"]))
    L.append("  evaluated split: %s" % out["eval_split"])
    lk = out["leakage_check"]
    L.append(
        "  leakage check: %d of %d evaluated works share a normalized title + author with a work in the other splits"
        % (lk["eval_works_sharing_title_and_author_with_other_splits"], lk["eval_works"])
    )
    L.append(
        "  ground-truth check: %d evaluated works share a normalized title + author with another evaluated work"
        % lk["eval_works_sharing_title_and_author_with_another_eval_work"]
    )
    tr = out["training"]
    L.append("  training pairs used: %d of %d candidates (%d same-work)" % (tr["pairs_used"], tr["candidate_pairs"], tr["positive_pairs"]))
    for name, v in out.get("validation", {}).items():
        L.append("  %s: threshold %.2f chosen on validation works (pairwise F1 there %.4f)" % (METHOD_TITLES[name], v["threshold"], v["pairwise_f1"]))
    L.append("  main method (best on validation): %s" % METHOD_TITLES[out["main_method"]])
    L.append("")
    L.append("ACCURACY on the %s works" % ("held-out test" if out["eval_split"] == "test" else "validation (development run)"))
    L.extend("  " + line for line in _method_table(out["methods"]))
    for name, m_ in out["methods"].items():
        if m_.get("refused_links"):
            L.append("  links refused by the author check in %s: %d" % (METHOD_TITLES[name], m_["refused_links"]))
    L.append("")
    L.append("  Without the original-title fields (ablation):")
    L.extend("  " + line for line in _method_table(out["ablation_without_original_titles"]["methods"]))
    L.append("")
    b = out["blocking"]
    L.append("BLOCKING on the evaluated records (same for every blocking method)")
    L.append("  all pairs: %d   compared: %d   avoided: %d (%.3f%%)" % (b["all_pairs"], b["candidate_pairs"], b["comparisons_avoided"], 100 * b["reduction_ratio"]))
    pc = b["pair_completeness"]
    L.append("  true same-work pairs kept by blocking: %d of %d (%s)" % (pc["true_pairs_kept"], pc["true_pairs"], _pct(pc["share"])))
    L.append("  blocks skipped for being too big: %d" % b["blocks_skipped_too_big"])
    L.append("")
    L.append("SPEED")
    for name, title in METHOD_TITLES.items():
        m = out["methods"].get(name)
        if not m:
            continue
        if "records_per_second" in m:
            t = m["timings"]
            L.append(
                "  %-42s %.2f s, %.0f records/s  (normalize %.2f, blocking %.2f, features %.2f, scoring %.2f, clustering %.2f)"
                % (title, m["seconds"], m["records_per_second"], t["normalize"], t["blocking"], t["pair_features"], t["scoring"], t["clustering"])
            )
        else:
            L.append("  %-42s %.3f s" % (title, m["seconds"]))
    s = out["all_records_scale_run"]
    sb = s["blocking"]
    L.append(
        "  main method on all %d records at once (timing only): %.1f s, %.0f records/s; compared %d of %d pairs, avoided %.3f%%; %d blocks skipped as too big"
        % (s["records"], s["timings"]["total"], s["records_per_second"], sb["candidate_pairs"], sb["all_pairs"], 100 * sb["reduction_ratio"], sb["blocks_skipped_too_big"])
    )
    L.append("")
    e = out["errors"]
    m = e["missed"]
    L.append("MISSED PAIRS for %s: %d" % (METHOD_TITLES[out["main_method"]], m["missed_pairs"]))
    L.extend(_counts("  by language of the two records:", m["by_language"]))
    L.extend(_counts("  by where the pair was lost:", m["by_stage"]))
    L.extend(_counts("  of those, pairs whose titles look different (similarity < 0.6):", m["titles_look_different_by_language"], m["missed_pairs"]))
    L.extend(_counts("  baseline's missed pairs by language, for comparison:", e["baseline_missed"]))
    for relation, pairs in m["examples"].items():
        L.append("  examples, %s:" % relation)
        for a, b_ in pairs:
            L.append("    %s   <->   %s" % (a, b_))
    L.append("")
    fm = e["false_merges"]
    L.append("FALSE MERGES: %d pairs across %d pairs of works" % (fm["false_merge_pairs"], fm["distinct_work_pairs_merged"]))
    L.append("  scored as a match directly: %d   joined only through other records: %d" % (fm["directly_matched_pairs"], fm["joined_only_through_other_records"]))
    L.extend(_counts("  by kind:", fm["by_kind"]))
    L.append("  work pairs merged most often:")
    for item in fm["most_merged_work_pairs"]:
        L.append("    %5d pairs  [%s]" % (item["pairs"], item["kind"]))
        L.append("           %s" % item["record_a"])
        L.append("           %s" % item["record_b"])
    L.append("")
    if "model_weights" in out:
        L.append("LEARNED SCORER WEIGHTS (logistic regression)")
        for name, weight in sorted(out["model_weights"].items(), key=lambda kv: -abs(kv[1])):
            L.append("  %+8.3f  %s" % (weight, name))
    return "\n".join(L) + "\n"


def markdown_table(methods):
    """The accuracy table as Markdown (used for README.md and RESULTS.md)."""
    lines = [
        "| Method | Pair precision | Pair recall | Pair F1 | B-cubed F1 | Works rebuilt exactly |",
        "|---|---|---|---|---|---|",
    ]
    for name, title in METHOD_TITLES.items():
        if name not in methods:
            continue
        m = methods[name]
        pw, ex = m["pairwise"], m["exact_works"]
        lines.append(
            "| %s | %.3f | %.3f | %.3f | %.3f | %d of %d (%s) |"
            % (title, pw["precision"], pw["recall"], pw["f1"], m["bcubed"]["f1"], ex["recovered"], ex["works"], _pct(ex["share"]))
        )
    return "\n".join(lines) + "\n"
