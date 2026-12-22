"""Text normalization for titles, author names, ISBNs and dates.

Everything here is a pure function on strings, so it is easy to test.
"""

from __future__ import annotations

import re
import unicodedata

# Leading articles in a few common catalog languages. They are dropped from the
# start of a title so that "The Hobbit" and "Hobbit" compare equal.
ARTICLES = {
    "the", "a", "an",
    "le", "la", "les", "l", "un", "une",
    "der", "die", "das", "ein", "eine",
    "el", "los", "las", "il", "lo", "gli", "i",
    "o", "os", "as", "de", "het", "een",
}

HONORIFICS = {"dr", "sir", "prof", "professor", "mr", "mrs", "ms", "jr", "sr", "dame", "lord", "lady", "rev"}

# Words that show up in "by ..." statements and are not part of a name.
BY_STATEMENT_NOISE = {
    "by", "edited", "editor", "ed", "eds", "translated", "translation", "translator", "illustrated",
    "illustrations", "illustrator", "with", "and", "the", "an", "a", "of", "from", "introduction",
    "foreword", "preface", "notes", "abridged", "narrated", "read", "written", "adapted", "retold",
    "selected", "compiled", "in", "et", "al", "von", "de", "par", "por", "da", "di",
}

_BRACKETS = re.compile(r"\[[^\]]*\]")
_TRAILING_PARENS = re.compile(r"\s*\([^)]*\)\s*$")
_NON_WORD = re.compile(r"[^\w\s]", re.UNICODE)
_SPACES = re.compile(r"\s+")
_YEAR = re.compile(r"(?<!\d)(1[4-9]\d\d|20[0-2]\d)(?!\d)")
_DATES_IN_NAME = re.compile(r"\(?\b\d{3,4}\s*-\s*(\d{3,4})?\)?|\bb\.\s*\d{4}|\bd\.\s*\d{4}")
_SUBTITLE_SPLIT = re.compile(r"\s*(?: : |: | ; | = | / | -- | - | — | – )\s*")


def strip_accents(text):
    """'Brontë' -> 'Bronte'. Non-Latin scripts are left as they are."""
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def norm_text(text):
    """Lowercase, strip accents and punctuation, collapse spaces."""
    if not text:
        return ""
    text = strip_accents(str(text)).casefold()
    text = text.replace("&", " and ")
    text = _BRACKETS.sub(" ", text)  # cataloguer notes such as [microform]
    text = text.replace("'", "").replace("\u2019", "")  # don't -> dont, not "don t"
    text = _NON_WORD.sub(" ", text)
    text = text.replace("_", " ")
    return _SPACES.sub(" ", text).strip()


def drop_leading_article(normalized):
    tokens = normalized.split()
    if len(tokens) > 1 and tokens[0] in ARTICLES:
        tokens = tokens[1:]
    return " ".join(tokens)


def split_title(title, subtitle=""):
    """Return (main, sub) as normalized strings.

    Catalogs disagree on where the subtitle goes. Some records keep it in its
    own field, others put "Title : subtitle" or "Title / by Somebody" in the
    title field. This pulls the main title out in both cases.
    """
    title = str(title or "")
    subtitle = str(subtitle or "")
    title = _TRAILING_PARENS.sub("", title) or title  # "Emma (Penguin Classics)"
    parts = _SUBTITLE_SPLIT.split(title, maxsplit=1)
    main = norm_text(parts[0])
    rest = norm_text(parts[1]) if len(parts) > 1 else ""
    if not main:  # the whole title was punctuation or brackets
        main = norm_text(title)
        rest = ""
    sub = " ".join(x for x in (rest, norm_text(subtitle)) if x)
    return drop_leading_article(main), sub


def alternate_titles(title):
    """Second titles written after ' / ' or ' = ' in the title field.

    'Aleación de Ley / The Alloy of Law' -> ['alloy of law']. Booksellers and
    cataloguers often put the original or parallel title there.
    """
    parts = re.split(r" / | = ", str(title or ""))
    out = []
    for part in parts[1:]:
        norm = drop_leading_article(norm_text(_TRAILING_PARENS.sub("", part) or part))
        if norm:
            out.append(norm)
    return out


def norm_author(name):
    """Return the name as a list of lowercase tokens in 'given ... family' order.

    'Tolkien, J. R. R. (1892-1973)' -> ['j', 'r', 'r', 'tolkien']
    """
    if not name:
        return []
    name = _DATES_IN_NAME.sub(" ", str(name))
    if "," in name:  # "Family, Given" -> "Given Family"
        family, _, given = name.partition(",")
        given = given.split(",")[0]
        name = given + " " + family
    tokens = [t for t in norm_text(name).split() if t not in HONORIFICS and not t.isdigit()]
    return tokens


def author_key(tokens):
    """A coarse key: family name plus first initial, e.g. 'tolkien_j'."""
    if not tokens:
        return ""
    if len(tokens) == 1:
        return tokens[0]
    return tokens[-1] + "_" + tokens[0][0]


def names_from_by_statement(statement):
    """Loose bag of name tokens from a 'by Jane Austen ; edited by ...' statement."""
    tokens = norm_text(statement).split()
    return [t for t in tokens if t not in BY_STATEMENT_NOISE and not t.isdigit() and len(t) > 1]


def _given_names_compatible(a, b):
    """True if two given-name lists could be the same person ('j r r' vs 'john ronald')."""
    if not a or not b:
        return True
    for x, y in zip(a, b):
        if x == y:
            continue
        if (len(x) == 1 or len(y) == 1) and x[0] == y[0]:
            continue
        return False
    return True


def author_similarity(a, b):
    """Score two token lists from norm_author between 0 and 1."""
    if not a or not b:
        return 0.0
    if a == b or sorted(a) == sorted(b):
        return 1.0
    if a[-1] == b[-1]:
        if _given_names_compatible(a[:-1], b[:-1]):
            return 0.9
        return 0.4
    from rapidfuzz import fuzz

    ratio = fuzz.ratio(" ".join(a), " ".join(b)) / 100.0
    return ratio if ratio >= 0.85 else 0.0  # spelling variants: dostoevsky / dostoyevsky


def parse_year(publish_date):
    """First plausible 4-digit year in a free-text date, or None."""
    if not publish_date:
        return None
    match = _YEAR.search(str(publish_date))
    return int(match.group(1)) if match else None


def isbn10_to_13(isbn10):
    core = "978" + isbn10[:9]
    total = sum(int(d) * (1 if i % 2 == 0 else 3) for i, d in enumerate(core))
    return core + str((10 - total % 10) % 10)


def norm_isbn(raw):
    """Return a 13-digit ISBN string, or '' if the value is not a usable ISBN."""
    if not raw:
        return ""
    value = re.sub(r"[^0-9Xx]", "", str(raw)).upper()
    if len(value) == 13 and value.isdigit():
        return value
    if len(value) == 10 and value[:9].isdigit():
        return isbn10_to_13(value)
    return ""


def number_tokens(normalized):
    """Digits in a title ('volume 2', 'book 3'). Different numbers hint at different volumes."""
    return frozenset(t for t in normalized.split() if t.isdigit() and len(t) <= 3)
