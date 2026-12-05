"""The ministers' diaries across ministers (diary_views.py): who gets access, rounds, the grid, a party whole. Fake rows;
every name is a public body or made up."""
from __future__ import annotations

import datetime as dt

import pytest

from products.board import db
from products.board import panoptic as P
from products.board.panoptic import diaries, diary_views as V

D = dt.date(2026, 8, 20)


def test_a_round_is_three_ministers_within_fourteen_days_taken_greedily():
    day = lambda n: D + dt.timedelta(days=n)  # noqa: E731
    got = V.rounds_in([(day(0), "Hon A"), (day(3), "Hon B"), (day(10), "Hon C"), (day(12), "Hon A"), (day(40), "Hon D")])
    assert [(a, b, len(run)) for a, b, run in got] == [(day(0), day(12), 4)]
    assert V.rounds_in([(day(0), "Hon A"), (day(1), "Hon A"), (day(2), "Hon B")]) == [], "two ministers is no round"
    assert V.rounds_in([(day(0), "Hon A"), (day(8), "Hon B"), (day(15), "Hon C")]) == [], "15 days is too long"


@pytest.fixture
def fake(monkeypatch):
    def rows(conn, sql, params=()):
        if "count(distinct p.entry) as meetings" in sql:
            return [{"folded": "federatedfarmers", "name": "Federated Farmers", "sector": "industry body",
                     "kind": "organisation", "meetings": 7, "ministers": 4, "last": D,
                     "who": ["Hon Todd McClay", "Hon Nicola Willis", "Hon Mark Patterson", "Hon Simon Watts"],
                     "portfolios": ["Agriculture", "Finance", None]},
                    {"folded": "acmeltd", "name": "Acme Ltd", "sector": "business", "kind": "organisation",
                     "meetings": 1, "ministers": 1, "last": D, "who": ["Hon Nicola Willis"], "portfolios": ["Finance"]}]
        if "from pub.minister_diary_meetings m" in sql:
            wk = dt.date(2026, 8, 17)
            return [{"minister": "Hon Nicola Willis", "wk": wk, "total": 30, "outside": 6, "media": 4},
                    {"minister": "Hon Todd McClay", "wk": wk - dt.timedelta(days=7), "total": 10, "outside": 2, "media": 1}]
        if "select minister, portfolio, count(*) as n" in sql:
            return [{"minister": "Hon Nicola Willis", "portfolio": "Finance", "n": 20},
                    {"minister": "Hon Nicola Willis", "portfolio": "Finance & Social Investment", "n": 3},
                    {"minister": "Hon Nicola Willis", "portfolio": "Ministerial", "n": 9},
                    {"minister": "Hon Todd McClay", "portfolio": "Trade", "n": 1}]
        if "max(entry_on) as last from pub.minister_diary_entries group by 1" in sql:
            return [{"minister": "Hon Nicola Willis", "last": D}, {"minister": "Hon Todd McClay", "last": dt.date(2026, 8, 14)}]
        if "where p.folded = %s" in sql:
            return [{"entry": "e2", "name": "Federated Farmers", "sector": "industry body", "kind": "organisation",
                     "person": "Wayne Langford", "activity": "meeting", "minister": "Hon Todd McClay",
                     "portfolio": "Agriculture", "entry_on": D, "time": "9:00", "meeting": "MEET: Federated Farmers",
                     "meeting_names_address": False},
                    {"entry": "e1", "name": "Federated Farmers", "sector": "industry body", "kind": "organisation",
                     "person": None, "activity": "meeting", "minister": "Hon Nicola Willis", "portfolio": "Finance",
                     "entry_on": D - dt.timedelta(days=30), "time": "", "meeting": "SECRET STREET 12",
                     "meeting_names_address": True}]
        if "from pub.members m left join pub.electorates" in sql:
            return []                   # the roll holds nobody here: the grid keeps the diaries' own portfolios
        raise AssertionError(sql)
    monkeypatch.setattr(db, "rows", rows)


def test_who_gets_access_ranks_parties_by_ministers_met_and_opens_the_party(fake):
    got = V.access(None, D - dt.timedelta(days=90), D, {}, 50)
    assert got[0].headline == "Federated Farmers met 4 ministers" and got[0].connections == 4
    assert got[0].section == "Industry body" and got[0].inspect == "diary_party:federatedfarmers"
    assert "7 meetings · Mark Patterson, Nicola Willis, Simon Watts, Todd McClay" in got[0].blurb
    assert got[1].headline == "Acme Ltd met Nicola Willis"


def test_the_grid_greys_a_week_after_the_ministers_newest_release_and_links_each_cell_to_the_diary(fake):
    html = V.grid(None, dt.date(2026, 8, 3), D, {}, lambda **k: "/x?" + "&".join(f"{a}={b}" for a, b in sorted(k.items())))
    assert html.index("Nicola Willis") < html.index("Todd McClay"), "most outside meetings first"
    assert '/x?minister=Hon Nicola Willis&amp;since=2026-08-17&amp;tab=diary&amp;until=2026-08-23">6<' in html
    assert 'Nicola Willis<span class="dg-port">Finance, Social Investment</span>' in html, "most named first"
    assert "Todd McClay</th>" in html, "a portfolio named once is not shown"
    mcclay = html[html.index("Todd McClay"):]
    assert mcclay.count('title="not released yet"') == 1, "the week of 17 August is after 14 August"


def test_a_party_whole_lists_every_meeting_newest_first_naming_the_minister_and_never_a_meeting_naming_an_address(fake):
    x = V.inspect(None, "diary_party:federatedfarmers")
    s = dict(x.sections)
    assert x.title == "Federated Farmers" and "2 meetings with 2 ministers" in s["In short"][0].text
    assert "Todd McClay 1" in s["In short"][-1].text
    met = s["Meetings, newest first"]
    days = [dt.datetime.strptime(l.text.split(" · ")[0], "%d %b %Y").date() for l in met]
    assert days == sorted(days, reverse=True), "most recent to oldest (Arthur, 5 December 2026)"
    mcclay = next(l for l in met if "Todd McClay" in l.text)
    assert "MEET: Federated Farmers" in mcclay.text and "with Wayne Langford" in mcclay.note
    assert all(l.watch == ("none",) for l in met), "a meeting is no watch"
    assert mcclay.ref == "minister_diary_entries:e2"
    assert "SECRET" not in repr(x)
    assert V.inspect(None, "court_judgments:j1") is None


def test_a_party_its_title_named_on_a_register_opens_that_record(monkeypatch):
    from products.board.panoptic import record
    from products.board.panoptic.domain import Inspection, Line

    def rows(conn, sql, params=()):
        if "where entry = %s order by position" in sql:
            return [{"name": "Karoro Breweries", "folded": "karorobreweries", "kind": "organisation", "sector": "business",
                     "person": None, "register_ref": "companies:companies/9429000000001"},
                    {"name": "Acme Growers", "folded": "acmegrowers", "kind": "organisation", "sector": "industry body",
                     "person": "Jo Bloggs", "register_ref": None}]
        if "where p.folded = %s" in sql:
            return [{"entry": "e9", "name": "Karoro Breweries", "sector": "business", "kind": "organisation",
                     "person": None, "activity": "visit", "minister": "Hon A Minister", "portfolio": "Trade",
                     "entry_on": D, "time": "", "meeting": "VISIT: Karoro Breweries Site", "meeting_names_address": False,
                     "register_ref": "companies:companies/9429000000001"}]
        raise AssertionError(sql)
    monkeypatch.setattr(db, "rows", rows)
    monkeypatch.setattr(record, "inspect", lambda conn, ref, open_href: Inspection(title="VISIT: Karoro Breweries Site", sections=(
        ("Release", (Line("a release", href=open_href("minister_diary_releases:r1")),)),
        ("minister diary parties under it", (Line("Karoro Breweries", href=open_href("minister_diary_parties:e9/party/1")),)))))
    x = V.inspect(None, "minister_diary_entries:e9")
    s = dict(x.sections)
    assert s["Release"][0].ref == "minister_diary_releases:r1" and not s["Release"][0].href
    assert s["Release"][0].watch == ("none",), "a row beneath or above is no watch, as before"
    assert "minister diary parties under it" not in s
    brew, grow = s["Outside parties"]
    assert brew.ref == "companies:companies/9429000000001" and "on the register" in brew.note and brew.watch == ()
    assert grow.ref == "diary_party:acmegrowers" and grow.watch == ("none",)
    whole = dict(V.inspect(None, "diary_party:karorobreweries").sections)["In short"]
    assert any(l.ref == "companies:companies/9429000000001" for l in whole)


def test_a_domains_own_ref_opens_in_the_inspector():
    from products.board.panoptic.domain import Inspection, Line
    x = Inspection(title="t", sections=(("Outside parties", (Line("Acme Growers", ref="diary_party:acmegrowers",
                                                                  watch=("none",)),)),))
    html = P.inspection(None, x, "", lambda r: f"/panoptic/diaries?open={r}")
    assert 'href="/panoptic/diaries?open=diary_party:acmegrowers"' in html


def test_the_diaries_page_is_the_grid_across_the_ministers_with_four_tabs():
    d = diaries.DOMAIN
    assert d.tab_label == "Across the ministers" and d.page is V.grid
    assert [k for k, _, _ in d.tabs] == ["access", "rounds", "connections", "diary"]
    assert all(t.key == "diaries" and t.inspect is not None for _, _, t in d.tabs)
    assert "diary_party" in P.OWN_REFS


def test_a_ministers_portfolios_are_read_from_the_printed_column():
    assert V.portfolio_parts("Biosecurity, Food Safety & Assoc Agriculture") == ["Biosecurity", "Food Safety", "Associate Agriculture"]
    assert V.portfolio_parts("Customs / Associate Police") == ["Customs", "Associate Police"]
    assert V.portfolio_parts("Biosecurity and Associate Environment") == ["Biosecurity", "Associate Environment"]
    assert V.portfolio_parts("Workplace Relations and Safety") == ["Workplace Relations and Safety"]
    assert V.portfolio_parts("Associate Agriculture ?") == ["Associate Agriculture"]
    for none in ("Ministerial", "All", "Withheld under OIA", "", None):
        assert V.portfolio_parts(none) == [], none
