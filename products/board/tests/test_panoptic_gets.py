"""Panoptic's GETS (Arthur, 8 December 2026: "let's have a gets tab too in panoptic")."""
import datetime as dt

from products.board import panoptic
from products.board.panoptic import gets as G


def test_gets_is_in_the_navbar_before_news_and_opens_its_own_inspector():
    assert panoptic.ORDER.index("gets") == panoptic.ORDER.index("news") - 1
    assert "gets" in panoptic.OWN_REFS and G.DOMAIN.inspect is G.inspect and G.DOMAIN.label == "GETS"
    assert panoptic.opened({"open": ["gets:abc"]}) == "gets:abc"


def test_a_value_reads_in_millions_and_a_title_is_unescaped():
    assert G.money(55_000_000) == "$55.0m" and G.money(400_000) == "$400,000" and G.money(None) == ""
    assert G.text("Walls &amp; Roads ") == "Walls & Roads"


def _hit(k):
    return {"item_key": k}


def test_news_keeps_only_articles_holding_the_supplier_name_whole_and_the_agency_ones_first():
    """Arthur, 8 December 2026 ("yes do that"): the inspector's news names a supplier; a search hit whose text lacks
    the name whole is dropped; one that also names the awarding agency comes first and says so."""
    texts = {"a": {"title": "Other", "host": "x.nz", "published": "2026-01-02", "text": "Hawkinson Ltd builds a shed"},
             "b": {"title": "Plain", "host": "x.nz", "published": "2026-01-03", "text": "Hawkins Ltd wins a job"},
             "c": {"title": "Both", "host": "y.nz", "published": "2026-01-04",
                   "text": "Timaru District Council picked Hawkins Ltd"}}
    lines, why = G.in_the_news(None, [{"business_name": "Hawkins Ltd"}], dt.date(2025, 6, 1),
                               search=lambda name, since, until: [_hit("a"), _hit("b"), _hit("c")],
                               read=lambda conn, keys: {k: texts[k] for k in keys},
                               agency="Timaru District Council")
    assert [ln.text for ln in lines] == ["Both", "Plain"] and why == ""
    assert lines[0].note.endswith("names Hawkins Ltd and Timaru District Council")
    assert lines[0].ref == "news_read:c" and lines[0].watch == ("none",)


def test_news_says_why_when_nothing_is_searched_or_the_search_fails():
    assert G.in_the_news(None, [{"business_name": "ABC"}], None)[1].startswith("no supplier name")

    def broken(name, since, until):
        raise RuntimeError("store down")
    lines, why = G.in_the_news(None, [{"business_name": "Hawkins Ltd"}], None, search=broken, read=lambda c, k: {})
    assert lines == [] and "could not be read" in why
