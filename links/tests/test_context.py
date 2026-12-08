"""links/context.py: a news name resolved by its article's context, kept apart from the register's links (card
a-subject-register-the-news-reader-chooses-from, step 3; Arthur, 8 December 2026)."""
from __future__ import annotations

import re

import pytest

from links import context as cx


def test_conservative_needs_two_companies_and_no_rival_with_any():
    two = {"g1": {"c1": "organisation", "c2": "p9"}}
    won, pieces = cx.decide(two, ["g1", "g2", "g3"])
    assert won == "g1" and [p["company"] for p in pieces] == ["c1", "c2"]
    assert cx.decide({"g1": {"c1": "organisation"}}, ["g1", "g2"]) is None            # one piece is not enough
    assert cx.decide({"g1": {"c1": "organisation", "c2": "organisation"}, "g2": {"c3": "p1"}}, ["g1", "g2"]) is None
    assert cx.decide({}, ["g1", "g2"]) is None


def test_one_person_named_is_one_piece_however_many_companies_they_share():
    # the mayor named beside the council's two companies (MDC Holdings, Marlborough Airport) is one piece
    assert cx.decide({"g1": {"c1": "mayor", "c2": "mayor"}}, ["g1", "g2"]) is None
    assert cx.decide({"g1": {"c1": "mayor", "c2": "organisation"}}, ["g1", "g2"])[0] == "g1"
    assert cx.sources({"c1": "p1", "c2": "p1", "c3": "organisation"}) == {"p1", "c3"}


def test_a_company_and_its_director_named_together_are_one_piece():
    # the evidence is keyed by company: the company named and its director named count once
    ev = {"g1": {}}
    for company, via in (("c1", "organisation"), ("c1", "p5")):
        ev["g1"].setdefault(company, via)
    assert cx.decide(ev, ["g1", "g2"]) is None


def test_only_the_conservative_mode_is_built():
    with pytest.raises(ValueError):
        cx.decide({"g1": {"c1": "o", "c2": "o"}}, ["g1"], "aggressive")


def test_it_writes_its_own_table_alone_and_never_the_links_or_groups():
    sql = cx.DDL + cx.PUBLISH + cx.GATHER
    for written in re.findall(r"(?:INSERT INTO|UPDATE|DELETE FROM|CREATE (?:UNLOGGED )?TABLE (?:IF NOT EXISTS )?|"
                              r"CREATE OR REPLACE VIEW)\s+([\w.]+)", sql, re.I):
        assert written in ("links.context_ties", "links.context_switch", "pub.context_ties") or "." not in written, written
    for never in ("pub.links", "links.news_ties (", "pub.groups ("):
        assert f"INSERT INTO {never}" not in sql and f"UPDATE {never}" not in sql


def test_the_switch_defaults_off_and_the_view_shows_only_the_switched_mode():
    assert "DEFAULT 'off'" in cx.DDL
    assert "JOIN links.context_switch s ON s.mode = t.mode" in cx.PUBLISH
    assert cx.SWITCH == ("off", "conservative", "aggressive")


def test_every_row_says_it_is_an_inference_from_an_article():
    assert cx.BASIS == "article context" and "basis" in cx.PUBLISH


def test_allegation_articles_are_never_resolved():
    words = re.compile(cx.ALLEGATION.replace(r"\M", r"\b"))
    for s in ("crime", "crime and law", "police", "law and justice", "courts"):
        assert words.search(s), s
    for s in ("business", "politics", "agriculture", "lawn bowls"):
        assert not words.search(s), s
