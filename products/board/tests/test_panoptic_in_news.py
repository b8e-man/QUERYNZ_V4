"""In the news in every Panoptic inspector and dossier (products/board/panoptic/in_news.py; Arthur, 8 December 2026:
"let's use the in the news section for all inspectors/dossiers"). Every name here is made up."""
from __future__ import annotations

import datetime as dt

from products.board.panoptic import in_news as N
from products.board.panoptic.domain import Inspection, Line

TEXTS = {"a": {"title": "Other", "host": "x.nz", "published": "2026-01-02", "text": "Hawkinson Ltd builds a shed"},
         "b": {"title": "Plain", "host": "x.nz", "published": "2026-01-03", "text": "Hawkins Ltd wins a job"},
         "c": {"title": "Both", "host": "y.nz", "published": "2026-01-04", "text": "Timaru District Council picked Hawkins"},
         "p": {"title": "Person alone", "host": "z.nz", "published": "2026-01-05", "text": "Ann Example scored a try"},
         "q": {"title": "Person and firm", "host": "z.nz", "published": "2026-01-06",
               "text": "Ann Example, who runs Example Farms, said"}}


def fake(keys):
    return lambda name, since, until: [{"item_key": k} for k in keys]


def read(conn, keys):
    return {k: TEXTS[k] for k in keys}


def test_an_article_is_kept_only_holding_the_name_whole():
    lines, _ = N.find(None, [("Hawkins Ltd", "organisation")], search=fake("abc"), read=read)
    assert [ln.text for ln in lines] == ["Plain", "Both"]      # "Hawkinson" is not "Hawkins"
    lines, why = N.find(None, [("Hawkins Construction Ltd", "organisation")], search=fake("b"), read=read)
    assert lines == [] and why


def test_a_lone_organisation_stands_and_two_names_need_two():
    lines, _ = N.find(None, [("Hawkins Group Limited", "organisation")], search=fake("bc"),
                      read=lambda c, k: {x: {**TEXTS[x], "text": TEXTS[x]["text"].replace("Hawkins", "Hawkins Group")}
                                         for x in k})
    assert [ln.text for ln in lines] == ["Plain", "Both"]
    lines, _ = N.find(None, [("Hawkins Group Limited", "organisation"), ("Timaru District Council", "organisation")],
                      search=fake("bc"),
                      read=lambda c, k: {x: {**TEXTS[x], "text": TEXTS[x]["text"].replace("Hawkins", "Hawkins Group")}
                                         for x in k})
    assert [ln.text for ln in lines] == ["Both"] and lines[0].note.endswith("and Timaru District Council")
    assert lines[0].ref == "news_read:c" and lines[0].watch == ("none",)


def test_a_person_is_kept_only_beside_another_of_the_records_names():
    lines, why = N.find(None, [("EXAMPLE, Ann Mary", "person")], search=fake("pq"), read=read)
    assert lines == [] and "beside" in why
    lines, _ = N.find(None, [("EXAMPLE, Ann Mary", "person")], search=fake("pq"), read=read,
                      also=("EXAMPLE FARMS LIMITED",))
    assert [ln.text for ln in lines] == ["Person and firm"] and "EXAMPLE FARMS" in lines[0].note


def test_the_forms_the_news_writes():
    assert N.person_form("COOPER, Peter John") == "Peter COOPER" and N.person_form("Peter John Cooper") == "Peter Cooper"
    assert N.core("JONES & COOPER (1995) LIMITED") == "JONES & COOPER"
    assert N.core("THE WAREHOUSE LIMITED") == "THE WAREHOUSE"


def test_a_suppressed_name_is_never_searched_and_a_failing_search_is_said():
    asked = []
    N.find(None, [("name suppressed", "person")], search=lambda n, s, u: asked.append(n) or [], read=read)
    assert asked == []

    def broken(name, since, until):
        raise RuntimeError("store down")
    lines, why = N.find(None, [("Hawkins Group", "organisation")], search=broken, read=read)
    assert lines == [] and "could not be read" in why


def test_the_section_goes_before_where_this_comes_from_and_searches_around_the_records_date():
    seen = {}

    def search(name, since, until):
        seen["window"] = (since, until)
        return []
    x = Inspection(title="t", sections=(("Suppliers", (Line("Hawkins Group", kind="organisation"),)),
                                        ("Where this comes from", ())), on=dt.date(2025, 6, 1))
    y = N.add(None, x, search=search, read=read)
    assert [h for h, _ in y.sections] == ["Suppliers", "In the news", "Where this comes from"]
    assert seen["window"] == (dt.date(2024, 6, 1), dt.date(2027, 6, 1))
    z = N.add(None, Inspection(title="t", sections=(("Facts", (Line("a fact"),)),)))
    assert z.sections[-1][0] == "In the news" and "names no person" in z.sections[-1][1][0].text
