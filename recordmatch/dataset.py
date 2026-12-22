"""Turn raw Open Library edition records into matcher records plus ground truth.

The matcher only ever sees the ``Record`` objects built here. The work key
(the answer) is returned in a separate ``truth`` dictionary so it cannot leak
into blocking or scoring by accident.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field

from . import normalize as nz


@dataclass
class Record:
    """One edition record, as a library catalog would hold it."""

    rid: str  # opaque identifier, never used as a matching signal
    title: str = ""
    subtitle: str = ""
    original_titles: list = field(default_factory=list)  # "translation of", uniform/other titles
    authors: list = field(default_factory=list)  # names as written on the record
    by_statement: str = ""
    publishers: list = field(default_factory=list)
    publish_date: str = ""
    isbns: list = field(default_factory=list)
    languages: list = field(default_factory=list)
    pages: int | None = None


@dataclass
class Prepared:
    """Normalized view of a record, computed once and reused by every stage."""

    main: str  # main title, normalized, leading article dropped
    sub: str  # subtitle, normalized
    full: str  # main + sub
    originals: tuple  # normalized original/other titles, plus titles after " / " or " = "
    authors: tuple  # tuple of token tuples
    author_keys: frozenset
    by_tokens: frozenset  # name-ish tokens from the by-statement (fallback when no authors)
    year: int | None
    isbns: frozenset
    languages: frozenset
    pages: int | None
    numbers: frozenset


def _as_list(value):
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def record_from_open_library(raw, use_original_titles=True):
    """Build (Record, work_key) from one raw edition dict. Returns None if unusable."""
    title = (raw.get("title") or "").strip()
    works = raw.get("works") or []
    if not title or not works or not raw.get("key"):
        return None
    originals = []
    if use_original_titles:
        for name in ("translation_of", "work_titles", "work_title", "other_titles"):
            for value in _as_list(raw.get(name)):
                if isinstance(value, str) and value.strip():
                    originals.append(value.strip())
    authors = []
    for author in _as_list(raw.get("authors")):
        if isinstance(author, dict) and author.get("name"):
            authors.append(str(author["name"]))
    languages = []
    for lang in _as_list(raw.get("languages")):
        if isinstance(lang, dict) and lang.get("key"):
            languages.append(lang["key"].rsplit("/", 1)[-1])
    pages = raw.get("number_of_pages")
    record = Record(
        rid=raw["key"].rsplit("/", 1)[-1],
        title=title,
        subtitle=(raw.get("subtitle") or "").strip() if isinstance(raw.get("subtitle"), str) else "",
        original_titles=originals,
        authors=authors,
        by_statement=raw.get("by_statement") if isinstance(raw.get("by_statement"), str) else "",
        publishers=[p for p in _as_list(raw.get("publishers")) if isinstance(p, str)],
        publish_date=str(raw.get("publish_date") or ""),
        isbns=[str(x) for x in _as_list(raw.get("isbn_13")) + _as_list(raw.get("isbn_10"))],
        languages=languages,
        pages=pages if isinstance(pages, int) and pages > 0 else None,
    )
    return record, works[0]["key"]


def build_dataset(raw_editions, use_original_titles=True):
    """Return (records, truth) where truth maps record id -> work key."""
    records = []
    truth = {}
    for raw in raw_editions:
        built = record_from_open_library(raw, use_original_titles)
        if built is None:
            continue
        record, work = built
        if record.rid in truth:
            continue
        records.append(record)
        truth[record.rid] = work
    return records, truth


def prepare(record):
    """Normalize one record."""
    main, sub = nz.split_title(record.title, record.subtitle)
    full = (main + " " + sub).strip()
    originals = []
    candidates = [nz.split_title(value)[0] for value in record.original_titles]
    candidates += nz.alternate_titles(record.title)
    for norm in candidates:
        if norm and norm != main and norm not in originals:
            originals.append(norm)
    authors = tuple(tuple(t) for t in (nz.norm_author(a) for a in record.authors) if t)
    by_tokens = frozenset(nz.names_from_by_statement(record.by_statement)) if not authors else frozenset()
    return Prepared(
        main=main,
        sub=sub,
        full=full,
        originals=tuple(originals),
        authors=authors,
        author_keys=frozenset(nz.author_key(a) for a in authors),
        by_tokens=by_tokens,
        year=nz.parse_year(record.publish_date),
        isbns=frozenset(x for x in (nz.norm_isbn(i) for i in record.isbns) if x),
        languages=frozenset(record.languages),
        pages=record.pages,
        numbers=nz.number_tokens(full),
    )


def split_of(work_key, seed=0, fractions=(0.6, 0.2, 0.2)):
    """Deterministically assign a work to 'train', 'val' or 'test'.

    The split is by work, so every edition of a work lands in the same part
    and the held-out works are never seen while fitting or tuning.
    """
    digest = hashlib.sha1(("%s|%s" % (seed, work_key)).encode("utf-8")).hexdigest()
    x = int(digest[:8], 16) / 0xFFFFFFFF
    if x < fractions[0]:
        return "train"
    if x < fractions[0] + fractions[1]:
        return "val"
    return "test"


def split_records(records, truth, seed=0):
    """Return {'train': [...], 'val': [...], 'test': [...]} lists of records.

    Each list is shuffled (with the seed) so that the order of the records
    says nothing about which work they belong to.
    """
    import random

    parts = {"train": [], "val": [], "test": []}
    for record in records:
        parts[split_of(truth[record.rid], seed)].append(record)
    for name in sorted(parts):
        random.Random("%s|%s" % (seed, name)).shuffle(parts[name])
    return parts
