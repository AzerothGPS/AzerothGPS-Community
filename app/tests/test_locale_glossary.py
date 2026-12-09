"""The translation glossary (Track B, 1.4.10): the game's own words for its terms in each language.

app/azerothgps/data/locale_glossary.json is made by `agps locale-glossary --write` from the client's GlobalStrings and
item names (localeglossary.py); these tests read only it and the locale files, no client needed.
"""
from __future__ import annotations

import pytest

from azerothgps import localeglossary as lg


@pytest.fixture(scope="module")
def glossary():
    return lg.load()


def test_the_glossary_has_every_term_in_every_language(glossary):
    terms = {t["term"]: t for t in glossary["terms"]}
    assert list(terms) == [t["term"] for t in lg.TERMS]
    for spec in lg.TERMS:
        t = terms[spec["term"]]
        assert (t["table"], t["key"]) == (spec["table"], spec["key"])
        assert t["text"]["enUS"].lower() == spec["term"].lower()
        for loc in lg.LOCALES:
            word = t["text"].get(loc)
            assert word and len(word) <= 40 and "|" not in word, (spec["term"], loc, word)
    assert set(glossary["sources"]) == {"enUS", *lg.LOCALES}


def test_the_glossary_stays_small(glossary):
    # (a few short strings, never a dump of the client's tables)
    assert len(glossary["terms"]) <= 40
    assert lg.GLOSSARY.stat().st_size < 16 * 1024


@pytest.mark.parametrize("locale", lg.LOCALES)
def test_translations_use_the_games_words(glossary, locale):
    # (a translation of English text naming a game term says it as the game does: the Hearthstone's item name, the
    # minimap tracking menu's Flight Master, Innkeeper, ...; an inflected form only as FORMS lists it)
    miss = lg.misses(glossary, locale)
    assert not miss, "\n".join(f"{term} should be {word!r}: {en!r} = {tr!r}" for term, word, en, tr in miss[:20])


def test_every_accepted_form_is_used(glossary):
    # (an allowance no translation needs any more goes, so the list can't hide a wrong word later)
    for loc, by_term in lg.FORMS.items():
        assert loc in lg.LOCALES
        pairs = lg.locale_pairs(loc)
        for term, forms in by_term.items():
            assert term in {t["term"] for t in lg.TERMS}
            for form in forms:
                used = any(lg._has_term(en, term) and form.casefold() in tr.casefold() for en, tr in pairs)
                assert used, (loc, term, form)


def test_every_exception_phrase_is_in_the_english():
    keys = [en for en, _ in lg.locale_pairs("deDE")]
    for term, phrases in lg.NOT_THE_TERM.items():
        for phrase in phrases:
            assert term.lower() in phrase.lower()
            assert any(phrase.lower() in en.lower() for en in keys), phrase


def test_a_miss_is_found(tmp_path, glossary):
    # (the check itself: a translation with another word for the term is reported, the game's word passes)
    (tmp_path / "deDE.lua").write_text(
        'L["Use Hearthstone"] = "Herdstein benutzen"\n'
        'L["Talk to the flight master"] = "Sprich mit dem Flugmeister"\n'
        'L["Mining node"] = "Erzvorkommen"\n', encoding="utf-8")
    miss = lg.misses(glossary, "deDE", tmp_path)
    assert [(m[0], m[1]) for m in miss] == [("Hearthstone", "Ruhestein")]


def test_build_refuses_a_key_that_isnt_the_term():
    tables = {"GlobalStrings": {loc: {} for loc in ("enUS",) + lg.LOCALES},
              "ItemSparse": {loc: {6948: "Hearthstone"} for loc in ("enUS",) + lg.LOCALES}}
    tables["GlobalStrings"]["enUS"]["MINIMAP_TRACKING_FLIGHTMASTER"] = "Battle Master"
    with pytest.raises(ValueError):
        lg.build(tables, {})
