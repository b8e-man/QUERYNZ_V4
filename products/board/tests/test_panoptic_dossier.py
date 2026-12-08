"""Panoptic's Dossier page (panoptic/dossier.py), its entity search, the inspector's count of confirmed links opening it,
and the tones bar (panoptic/tones.py) on the dossier and the feed (Arthur, 5 December 2026). Every name here is made up."""
from __future__ import annotations

import datetime as dt
import re

import pytest

from products.board import catalogue as cat, db, dossier as board_dossier, links_view, search
from products.board import panoptic as P
from products.board.panoptic import dossier as D, record, tones

TODAY = dt.date(2026, 12, 5)
ENTITY = {"kind": "entity", "chosen": "entity:g1", "group_id": "g1",
          "describe": {"label": "THE MINISTER FOR TESTING AND EXAMPLES", "number": "", "contested": False},
          "rows": [], "names": [("Hon Ann Example", 30), ("THE MINISTER FOR TESTING AND EXAMPLES", 1)], "links": [],
          "near": [], "near_total": 0, "related": [], "decisions": [], "far": {}, "bodies": {}, "interests": [],
          "docs": {}, "report": "", "hidden": set()}
SOME = {"tones": {"negative": 5, "positive": 3, "mixed": 1}, "articles": 7, "tied": 2}


def text(h: str) -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", h).split())


@pytest.fixture
def board(monkeypatch):
    """The board's gather and the search faked; what the tones were asked, recorded."""
    asked = []
    got = {"x": dict(ENTITY)}
    monkeypatch.setattr(board_dossier, "gather", lambda conn, d, report_url="": got["x"])
    monkeypatch.setattr(P, "watch_found", lambda conn, term, register="": asked.append(("search", register)) or {"whole": [
        ("members:m1", "Ann EXAMPLE · list", "person · members"), ("companies:companies/1", "Example Limited", "organisation · companies")],
        "whole_rows": 2, "part": [], "part_rows": 0, "failed": False})

    def counted(conn, targets, since, until):
        asked.append((targets, since, until))
        return {k: dict(SOME) for k in targets}
    monkeypatch.setattr(tones, "counted", counted)
    return got, asked


def test_the_dossier_is_in_the_nav_after_the_feed():
    nav = P.row([], "dossier")
    keys = re.findall(r'data-d="([^"]+)"', nav)
    assert keys[-3:] == ["watchlist", "feed", "dossier"]
    assert 'class="own on" data-d="dossier" href="/panoptic/dossier"' in nav


def test_no_entity_shows_the_search_box_and_a_search_lists_records_each_opening_its_dossier(board):
    h = D.page(None, {}, TODAY)
    assert 'name="s"' in h and "Find a person or organisation" in h and "pp-dossier" not in h
    h = D.page(None, {"s": ["Ann Example"]}, TODAY)
    assert 'href="/panoptic/dossier?d=members%3Am1"' in h and "Ann EXAMPLE · list" in h
    assert h.index("members%3Am1") < h.index("companies%3Acompanies%2F1"), "the search's own order is kept"


def test_an_entity_is_titled_by_the_name_filed_on_the_most_records_and_its_note_says_so(board):
    h = D.page(None, {"d": ["entity:g1"]}, TODAY)
    assert "<h2>Hon Ann Example</h2>" in h
    assert D.MOST_FILED_NOTE in h
    assert "fullest filed" not in text(h), "the board's own note is replaced, not left beside the new title"


def test_the_board_keeps_its_fullest_filed_title_and_note():
    h = board_dossier.pane(dict(ENTITY))
    assert "<h2>THE MINISTER FOR TESTING AND EXAMPLES</h2>" in h and "fullest filed" in h


def test_a_suppressed_row_names_nothing_and_has_no_bar(board):
    got, asked = board
    got["x"] = {"kind": "suppressed", "chosen": "court_people:k1", "why": "this row's name is suppressed"}
    h = D.page(None, {"d": ["court_people:k1"]}, TODAY)
    assert "this row&#x27;s name is suppressed" in h
    assert "Tone toward" not in h and not asked, "no tone is read for a suppressed row"


def test_the_bar_sits_under_the_title_with_the_period_control_and_reads_the_last_30_days_by_default(board):
    _, asked = board
    h = D.page(None, {"d": ["entity:g1"]}, TODAY)
    assert h.index("<h2>") < h.index("Tone toward it in the news") < h.index("Names as filed")
    targets, since, until = asked[-1]
    assert targets == {"me": ("g1", [], ["Hon Ann Example", "THE MINISTER FOR TESTING AND EXAMPLES"])}
    assert (since, until) == (TODAY - dt.timedelta(days=30), TODAY + dt.timedelta(days=1))
    assert '<a class="on" href="/panoptic/dossier?d=entity%3Ag1">last 30 days</a>' in h
    assert 'href="/panoptic/dossier?d=entity%3Ag1&amp;p=90"' in h
    assert "9 tones from 7 articles last 30 days" in text(h)


def test_a_period_of_all_reads_without_bounds_and_a_year_from_a_year_ago(board):
    _, asked = board
    D.page(None, {"d": ["entity:g1"], "p": ["all"]}, TODAY)
    assert asked[-1][1:] == (None, None)
    D.page(None, {"d": ["entity:g1"], "p": ["365"]}, TODAY)
    assert asked[-1][1] == TODAY - dt.timedelta(days=365)
    D.page(None, {"d": ["entity:g1"], "p": ["nonsense"]}, TODAY)
    assert asked[-1][1] == TODAY - dt.timedelta(days=30)


def test_a_lone_row_is_its_own_target(board, monkeypatch):
    got, asked = board
    v = cat.BY_NAME["members"]
    got["x"] = {**ENTITY, "kind": "row", "group_id": "", "chosen": "members:m1", "rows": [("house:m1", v, {"key": "m1"})],
                "names": [("Ann EXAMPLE", 1)]}
    D.page(None, {"d": ["members:m1"]}, TODAY)
    assert asked[-1][0] == {"me": ("", ["house:m1"], ["Ann EXAMPLE"])}


def test_a_bar_that_cannot_be_read_is_said_and_the_dossier_stands(board, monkeypatch):
    def broken(*a):
        raise RuntimeError("statement timeout")
    monkeypatch.setattr(tones, "counted", broken)
    h = D.page(None, {"d": ["entity:g1"]}, TODAY)
    assert "the tones could not be read" in h and "<h2>Hon Ann Example</h2>" in h


# ── the bar ──────────────────────────────────────────────────────────────────

def test_the_bar_counts_each_tone_says_how_many_articles_and_that_tones_are_a_models_reading():
    h = tones.bar(SOME, period="last 30 days")
    t = text(h)
    assert "5 negative" in t and "1 mixed" in t and "3 positive" in t and "neutral" not in t
    assert "9 tones from 7 articles last 30 days" in t and "2 of the articles tied" in t
    assert "a model's reading" in tones.NOTE and "90% right" in tones.NOTE and "model&#x27;s reading" in h
    order = re.findall(r'class="tb-s tb-(\w+)" style="flex:(\d+)"', h)
    assert order == [("negative", "5"), ("mixed", "1"), ("positive", "3")], "negative to positive, each its share"
    assert 'aria-label="5 negative; 1 mixed; 3 positive"' in h


def test_an_empty_bar_says_there_is_no_tone_and_a_label_is_escaped():
    h = tones.bar({"tones": {}, "articles": 0, "tied": 0}, label="Example & <Sons>", period="last year")
    assert "no tone toward it in the news last year" in text(h) and "&lt;Sons&gt;" in h


def test_names_drop_an_honorific_turn_surname_given_round_and_never_take_an_office():
    got = tones.name_forms(["Hon Ann Example", "Example, Rt Hon Ann", "Prime Minister", "MINISTER FOR TESTING",
                            "Dr. Bea Sample", "Ann", "EXAMPLE HOLDINGS LIMITED"])
    assert "ann example" in got and "hon ann example" in got and "rt hon ann example" in got
    assert "bea sample" in got and "example holdings limited" in got
    assert not any("minister" in n for n in got) and "ann" not in got
    assert not any("," in n for n in got)


def test_counted_sums_tones_and_counts_each_article_once(monkeypatch):
    seen = {}

    def rows(conn, sql, params=()):
        seen["sql"], seen["params"] = sql, params
        return [{"k": "a", "tone": "negative", "n": 3, "arts": ["u1", "u2"], "tied": ["u1"]},
                {"k": "a", "tone": "positive", "n": 1, "arts": ["u2"], "tied": None},
                {"k": "b", "tone": "neutral", "n": 2, "arts": ["u3"], "tied": None}]
    monkeypatch.setattr(db, "rows", rows)
    got = tones.counted(None, {"a": ("g1", [], ["Hon Ann Example"]), "b": ("", ["companies:companies/1"], []),
                               "c": ("", [], [])}, dt.date(2026, 11, 5), dt.date(2026, 12, 6))
    assert got["a"] == {"tones": {"negative": 3, "positive": 1}, "articles": 2, "tied": 1}
    assert got["b"] == {"tones": {"neutral": 2}, "articles": 1, "tied": 0}
    assert got["c"] == {"tones": {}, "articles": 0, "tied": 0}
    p = seen["params"]
    assert p["gid"] == ["g1"] and p["ref"] == ["companies:companies/1"] and "ann example" in p["name"]
    assert "join arts a on a.url_key = t.url_key" in seen["sql"] and "i.kept" in seen["sql"]
    tones.counted(None, {"a": ("g1", [], [])}, None, None)
    assert "join arts" not in seen["sql"], "an unbounded period scans the names once, no join to every article"


# ── the feed's bars ─────────────────────────────────────────────────────────

def test_the_feed_has_a_bar_per_watched_person_or_organisation_over_its_window(monkeypatch):
    asked = []
    monkeypatch.setattr(tones, "watched_targets", lambda conn, items: {i["id"]: ("", [i["ref"]], [i["label"]]) for i in items})

    def counted(conn, targets, since, until):
        asked.append((since, until))
        return {"i1": {"tones": {"positive": 1}, "articles": 1, "tied": 1}, "i2": dict(SOME)}
    monkeypatch.setattr(tones, "counted", counted)
    monkeypatch.setattr(tones, "subject_counted", lambda conn, subject, since, until:
                        {"tones": {}, "articles": 0, "tied": 0, "subject": True})
    items = [{"id": "i1", "kind": "entity", "ref": "house:m1", "label": "Ann EXAMPLE"},
             {"id": "i2", "kind": "entity", "ref": "companies:companies/1", "label": "Example Limited"},
             {"id": "i3", "kind": "subject", "subject": "testing", "label": "testing"}]
    h = tones.feed_part(None, items, dt.date(2026, 11, 5), dt.date(2026, 12, 5))
    assert asked == [(dt.date(2026, 11, 5), dt.date(2026, 12, 6))], "the window's last day is counted"
    assert "5 Nov to 5 Dec 2026" in h and h.count('class="tb"') == 2 and "about testing" in h, "a subject's own bar"
    assert h.index("Example Limited") < h.index("Ann EXAMPLE"), "most tones first"
    assert h.count("a model&#x27;s reading") == 1, "one note for every bar"
    assert "about testing" in tones.feed_part(None, items[2:], dt.date(2026, 11, 5), dt.date(2026, 12, 5))
    assert tones.feed_part(None, [], dt.date(2026, 11, 5), dt.date(2026, 12, 5)) == ""


# ── the inspector ───────────────────────────────────────────────────────────

@pytest.fixture
def inspected(monkeypatch):
    row = {"key": "m1", "name": "Ann EXAMPLE", "electorate": "Example"}
    monkeypatch.setattr(search, "row", lambda conn, view, key: dict(row) if key == "m1" else None)
    monkeypatch.setattr(search, "children", lambda conn, v, r, limit=200: [])
    monkeypatch.setattr(db, "rows", lambda conn, sql, params=(): [])
    links = {"n": 61}
    monkeypatch.setattr(links_view, "links_of", lambda conn, ref: {
        "built": True, "why": "", "near": [], "related": [],
        "confirmed": [{"other": f"hansard:t{i}", "register": "hansard", "rule": "seat@1", "relation": None}
                      for i in range(links["n"])]})
    return links


def test_confirmed_links_are_one_line_counting_them_and_opening_the_dossier(inspected):
    x = record.inspect(None, "members:m1", lambda r: f"/open?{r}")
    (line,) = dict(x.sections)["Confirmed links to other registers"]
    assert line.text == "61 confirmed links: open the dossier"
    assert line.href == "/panoptic/dossier?d=members%3Am1"

def test_past_the_500_links_read_the_confirmed_links_are_counted(inspected, monkeypatch):
    inspected["n"] = 500
    asked = []

    def rows(conn, sql, params=()):
        if "count(*)" in sql and "pub.links" in sql:
            asked.append(params)
            return [{"n": 700}, {"n": 12}]
        return []
    monkeypatch.setattr(db, "rows", rows)
    x = record.inspect(None, "members:m1", lambda r: f"/open?{r}")
    assert dict(x.sections)["Confirmed links to other registers"][0].text == "712 confirmed links: open the dossier"
    assert asked == [("house:m1",) * 3]


def test_a_person_or_organisation_inspector_header_opens_the_dossier_and_other_rows_do_not():
    assert P.dossier_link("members:m1") == '<a href="/panoptic/dossier?d=members%3Am1">open the dossier</a>'
    other = next(v.name for v in cat.VIEWS if v.kind not in ("person", "organisation"))
    assert P.dossier_link(f"{other}:k1") == "" and P.dossier_link("news_read:x") == ""


def test_the_dossier_route_draws_the_nav_with_the_dossier_on(board, monkeypatch):
    monkeypatch.setattr(P, "domains", lambda: ([], {}))
    h = P.render(None, "/panoptic/dossier", {"d": ["entity:g1"]}, TODAY)
    assert 'class="own on" data-d="dossier"' in h and "<h2>Hon Ann Example</h2>" in h and "tb-bar" in h


def test_the_dossier_carries_the_graph_for_its_own_entity(board):
    h = D.page(None, {"d": ["entity:g1"]}, TODAY)
    assert 'class="pg-graph"' in h and 'data-ref="entity:g1"' in h
    assert 'class="pg-graph"' not in D.page(None, {}, TODAY), "no graph before an entity is chosen"


def test_the_search_can_be_narrowed_to_one_register_and_an_unknown_one_is_every_register(board):
    asked = board[1]
    h = D.page(None, {"s": ["Ann Example"], "r": ["companies"]}, TODAY)
    assert '<option value="companies" selected>' in h and '<option value="">every register</option>' in h
    assert ("search", "companies") in asked and 'href="/?q=Ann+Example&amp;r=companies"' in h
    D.page(None, {"s": ["Ann Example"], "r": ["no_such_register"]}, TODAY)
    assert asked[-1] == ("search", "")


def test_a_company_opens_on_its_beneficial_ownership_with_the_graph_first(board):
    h = D.page(None, {"d": ["companies:companies/9429000000001"]}, TODAY)
    assert 'data-mode="ownership"' in h and h.index('class="pg-graph"') < h.index('class="pp-dossier"')
    h = D.page(None, {"d": ["entity:g1"]}, TODAY)
    assert 'data-mode="connections"' in h and h.index('class="pp-dossier"') < h.index('class="pg-graph"')
    assert D.is_company("entity:g1", {"rows": [("companies:companies/9429000000001", None, {})]})
    assert not D.is_company("entity:g1", {"rows": [("companies:companies/9429000000001/director/abc", None, {})]})


def test_a_record_link_in_the_dossier_stays_in_panoptic_a_company_row_opening_the_company():
    from products.board.panoptic import dossier as PD
    pane = ('<a href="/?q=&amp;p=directors%3Acompanies%2F9429030982475%2Fdirector%2Fb948">Director of X</a>'
            '<a href="/?q=&amp;p=court_judgment_parties%3Ak1">a case</a><a href="/doc/abc">file</a>'
            '<a href="/?q=x&amp;all=1">every row</a>')
    out = PD.here(pane)
    assert 'href="/panoptic/dossier?d=companies%3Acompanies%2F9429030982475"' in out
    assert 'href="/panoptic/dossier?d=court_judgment_parties%3Ak1"' in out
    assert 'href="/doc/abc"' in out and 'all=1' in out


def test_the_nav_row_starts_with_home():
    from products.board import panoptic as P
    ds, _ = P.domains()
    html = P.row(ds, "courts")
    assert html.index('data-d="home"') < html.index("po-feeds") and f'href="{P.PATH}"' in html
    assert 'class="own home on"' in P.row(ds, "-")
