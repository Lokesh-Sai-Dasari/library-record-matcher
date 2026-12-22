from recordmatch import normalize as nz


def test_norm_text_strips_accents_case_and_punctuation():
    assert nz.norm_text("Les Misérables!") == "les miserables"
    assert nz.norm_text("Pride & Prejudice [microform]") == "pride and prejudice"
    assert nz.norm_text("Don't  Panic") == "dont panic"


def test_split_title_finds_subtitle_inside_title_field():
    assert nz.split_title("Walden : or, Life in the woods") == ("walden", "or life in the woods")
    assert nz.split_title("Walden", "or, Life in the woods") == ("walden", "or life in the woods")


def test_split_title_drops_article_and_series_note():
    assert nz.split_title("The Hobbit (Collins Modern Classics)")[0] == "hobbit"
    assert nz.split_title("A")[0] == "a"  # a one-word title is kept


def test_author_name_forms_agree():
    inverted = nz.norm_author("Tolkien, J. R. R. (1892-1973)")
    direct = nz.norm_author("J.R.R. Tolkien")
    full = nz.norm_author("John Ronald Reuel Tolkien")
    assert inverted == ["j", "r", "r", "tolkien"]
    assert nz.author_key(inverted) == nz.author_key(full) == "tolkien_j"
    assert nz.author_similarity(inverted, nz.norm_author("J. R. R. Tolkien")) == 1.0
    assert nz.author_similarity(direct, full) >= 0.9 or nz.author_similarity(inverted, full) >= 0.9


def test_author_similarity_separates_different_people():
    austen = nz.norm_author("Jane Austen")
    assert nz.author_similarity(austen, nz.norm_author("Charles Dickens")) == 0.0
    assert nz.author_similarity(austen, nz.norm_author("Austen, Henry")) < 0.5
    assert nz.author_similarity(nz.norm_author("Fyodor Dostoevsky"), nz.norm_author("Fyodor Dostoyevsky")) >= 0.85


def test_isbn_and_year():
    assert nz.norm_isbn("0-575-07785-9") == "9780575077850"
    assert nz.norm_isbn("9780575077850") == "9780575077850"
    assert nz.norm_isbn("not an isbn") == ""
    assert nz.parse_year("Sep 08, 2015") == 2015
    assert nz.parse_year("c1987.") == 1987
    assert nz.parse_year("") is None


def test_number_tokens():
    assert nz.number_tokens("collected works volume 2") == frozenset({"2"})
    assert nz.number_tokens("nineteen eighty four") == frozenset()


def test_alternate_titles_after_slash_or_equals():
    assert nz.alternate_titles("Aleación de Ley / The Alloy of Law") == ["alloy of law"]
    assert nz.alternate_titles("Dune") == []
