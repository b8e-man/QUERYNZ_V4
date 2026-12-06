"""Panoptic's watchlist and feed (panoptic/watch.py, feed.py; Arthur, 5 December 2026): entities by their register
record and the links one step from it, roles at one organisation, subjects; a fake connection, invented names."""
import datetime as dt

import pytest

from products.board.panoptic import feed as F
from products.board.panoptic import watch as W
from products.board.panoptic.domain import Domain, Line, Name, Story

D = dt.date(2026, 12, 2)


def test_an_item_is_what_it_is_and_a_second_watch_is_the_same_item():
    a = W.item_of("entity", ref="companies:companies/1", label="Acme Limited")
    assert a["ref"] == "companies:companies/1" and a["id"] == W.item_of("entity", ref="companies:companies/1", label="other")["id"]
    assert W.item_of("entity", ref="court_judgment_parties:x/party/1")["ref"] == "courts:x/party/1", "a board row as its record"
    r = W.item_of("role", role="Director", org="Acme Limited")
    assert r["label"] == "Director of Acme Limited" and r["id"] == W.item_of("role", role="director ", org="acme  limited")["id"]
    for bad in (dict(kind="entity"), dict(kind="role", role="director"), dict(kind="subject"), dict(kind="person", ref="x:1")):
        with pytest.raises(ValueError):
            W.item_of(**bad)


def test_the_ledger_only_grows_and_the_newest_line_counts(tmp_path):
    p = str(tmp_path / "watch.jsonl")
    back = W.take({"kind": ["subject"], "subject": ["3D printing"], "new": ["Tech"], "back": ["/panoptic/feed"]}, path=p)
    assert back == "/panoptic/feed" and [x["label"] for x in W.watched(p)] == ["3D printing"]
    assert W.take({"kind": ["subject"], "subject": ["3d  Printing"], "back": ["https://elsewhere"]}, path=p) \
        == "/panoptic/watchlist", "an address off Panoptic is never followed; no list ticked takes it off every list"
    assert W.watched(p) == [] and len(open(p).read().splitlines()) == 3


def test_a_thing_sits_on_several_lists_and_a_typed_name_makes_one(tmp_path):
    p = str(tmp_path / "watch.jsonl")
    acme = {"kind": ["entity"], "ref": ["companies:companies/1"], "label": ["Acme"], "back": ["/panoptic/x"]}
    W.take({**acme, "new": ["Clients"]}, path=p)
    clients = W.lists(p)[0]["list"]
    W.take({**acme, "lists": [clients], "new": ["property"]}, path=p)
    W.take({"kind": ["subject"], "subject": ["Dairy"], "new": ["Clients "], "back": ["/panoptic/x"]}, path=p)
    names = {x["name"]: x["list"] for x in W.lists(p)}
    assert list(names) == ["Clients", "property"], "the same name, folded, is the same list"
    assert W.state(p)["on"][W.item_of("entity", ref="companies:companies/1")["id"]] == set(names.values())
    assert [r["label"] for r in W.watched(p, names["property"])] == ["Acme"]
    assert [r["label"] for r in W.watched(p, clients)] == ["Acme", "Dairy"] and len(W.watched(p)) == 2
    W.take({**acme, "lists": [names["property"]]}, path=p)          # untick Clients
    assert [r["label"] for r in W.watched(p, clients)] == ["Dairy"]


def test_a_list_is_renamed_or_retired_and_its_lines_stay(tmp_path):
    p = str(tmp_path / "watch.jsonl")
    W.take({"kind": ["subject"], "subject": ["Dairy"], "new": ["Farm"], "back": ["/panoptic/x"]}, path=p)
    lid = W.lists(p)[0]["list"]
    W.take({"do": ["rename"], "list": [lid], "name": ["Farming"], "back": ["/panoptic/watchlist?l=" + lid]}, path=p)
    assert W.name_of(lid, p) == "Farming" and len(W.watched(p, lid)) == 1
    assert W.take({"do": ["retire"], "list": [lid]}, path=p) == "/panoptic/watchlist"
    assert W.lists(p) == [] and W.watched(p) == [] and len(open(p).read().splitlines()) == 4
    with pytest.raises(ValueError):
        W.take({"do": ["rename"], "list": [lid], "name": ["x"]}, path=p)


def test_a_line_from_before_lists_is_on_the_first_watchlist(tmp_path):
    p = tmp_path / "watch.jsonl"
    p.write_text('{"kind": "subject", "subject": "Dairy", "label": "Dairy", "id": "abc", "on": true, '
                 '"at": "2026-12-05T00:00:00+00:00", "since": "2026-12-05T00:00:00+00:00"}\n')
    assert W.lists(str(p)) == [{"list": W.MAIN, "name": "Watchlist", "at": "2026-12-05T00:00:00+00:00"}]
    assert [r["id"] for r in W.watched(str(p), W.MAIN)] == ["abc"]


def test_the_control_ticks_each_list_the_thing_is_on():
    item = W.item_of("entity", ref="companies:companies/1", label="Acme")
    st = {"lists": [{"list": "a", "name": "Clients", "at": ""}, {"list": "b", "name": "Property", "at": ""}],
          "on": {item["id"]: {"a", "b"}}}
    on = W.button("entity", "/panoptic/x", st, ref="companies:companies/1", label="Acme")
    off = W.button("entity", "/panoptic/x", {"lists": st["lists"], "on": {}}, ref="companies:companies/1", label="Acme")
    assert "Watching · 2</summary>" in on and on.count(" checked>") == 2 and 'name="new" value=""' in on
    assert ">Watch</summary>" in off and " checked" not in off
    first = W.button("entity", "/p", {"lists": [], "on": {}}, ref="companies:companies/1", label="Acme")
    assert 'name="new" value="Watchlist"' in first, "with no list yet, the first is named for you"
    assert W.button("role", "/p", st, role="director", org="") == "", "a role needs its organisation"


def test_the_watchlist_page_lists_the_lists_and_opens_one(tmp_path):
    p = str(tmp_path / "watch.jsonl")
    assert "No watchlist yet" in W.page("/panoptic/watchlist", path=p)
    W.take({"kind": ["subject"], "subject": ["Dairy"], "new": ["Farm <b>"], "back": ["/panoptic/x"]}, path=p)
    lid = W.lists(p)[0]["list"]
    every = W.page("/panoptic/watchlist", path=p)
    assert f'href="/panoptic/watchlist?l={lid}"' in every and "Farm &lt;b&gt;" in every and "1 subjects" in every
    one = W.page(f"/panoptic/watchlist?l={lid}", lid, path=p)
    assert "Rename" in one and "Retire this list" in one and f"/panoptic/feed?l={lid}&amp;w=" in one
    assert "No such watchlist" in W.page("/p", "nope", path=p)


def test_an_inspector_line_is_watchable_by_its_record_or_its_watch():
    from products.board import panoptic
    assert ">Watch</summary>" in panoptic.watch_of(Line("Acme", ref="companies:companies/1"), "/panoptic/x", set())
    assert 'name="subject" value="Dairy prices"' in panoptic.watch_of(Line("dairy", watch=("subject", "Dairy prices")), "/p", set())
    assert 'name="role" value="chair"' in panoptic.watch_of(Line("x", watch=("role", "chair", "Acme", "")), "/p", set())
    assert panoptic.watch_of(Line("plain"), "/p", set()) == ""
    assert panoptic.watch_of(Line("x", ref="companies:companies/1", watch=("none",)), "/p", set()) == ""


class Fake:
    def __init__(self):
        self.sql = []

    def execute(self, sql, params=()):
        self.sql.append(sql)
        if "from pub.links" in sql:
            rows = [("companies:companies/1", "courts:j/party/2", "near"), ("charities:c/9", "companies:companies/1", "confirmed")]
            return Cur([dict(row_a=a, row_b=b, grade=g) for a, b, g in rows])
        return Cur([])


class Cur:
    def __init__(self, rows):
        self.rows = rows
        self.description = [(k,) for k in (rows[0] if rows else {})]

    def __iter__(self):
        return iter([tuple(r.values()) for r in self.rows])


def stories(key):
    return {
        "companies": [Story("c1", D, "Ann Example appointed director of Acme Limited",
                            names=(Name("Ann Example", "person"), Name("Acme Limited", "organisation", "companies:companies/1"))),
                      Story("c2", D, "Other Limited removed", names=(Name("Other Limited", "organisation", "companies:companies/2"),))],
        "courts": [Story("j", D - dt.timedelta(days=1), "Acme v Beta", names=(Name("Acme Ltd", "organisation", "court_judgment_parties:j/party/2"),))],
        "hansard": [Story("h", D - dt.timedelta(days=2), "Dairy Prices Bill — Third Reading")],
        "councils": [],
    }[key]


DS = [Domain(k, k.title(), "d", lambda *a: []) for k in ("companies", "courts", "hansard", "councils")]


def test_the_feed_finds_the_record_its_links_the_role_and_the_subject_newest_first():
    items = [W.item_of("entity", ref="companies:companies/1", label="Acme Limited"),
             W.item_of("role", role="director", org="Acme Limited", org_ref="companies:companies/1"),
             W.item_of("subject", subject="dairy prices")]
    hits = F.items_found(Fake(), DS, items, D - dt.timedelta(days=30), D, read=lambda d, a, b: stories(d.key))
    got = [(h.story.key, [w for _, w in h.why]) for h in hits]
    assert got == [("c1", ["names Acme Limited", "director of Acme Limited"]),
                   ("j", ["near match for Acme Limited: Acme Ltd"]),
                   ("h", ["about dairy prices (its words)"])]


def test_an_empty_watchlist_reads_nothing():
    conn = Fake()
    assert F.items_found(conn, DS, [], D, D, read=lambda *a: 1 / 0) == [] and conn.sql == []
    assert "Nothing is watched yet" in F.page(conn, DS, [], D, D, None, None)


def test_words_match_whole_words_from_their_start():
    assert F.has_words("The Dairy Prices Bill", F._words("dairy price"))
    assert F.has_words("Dairyland prices", F._words("dairy price")), "a word is matched from its start (3D-printed)"
    assert not F.has_words("Fonterra", F._words("dairy"))


def test_the_feed_is_one_list_newest_first_with_no_lead_and_no_sections(monkeypatch):
    hits = [F.Hit(Story("h", D, "Dairy Bill", connections=9), "hansard", "Hansard", [("y", "about dairy")]),
            F.Hit(Story("c", D - dt.timedelta(days=1), "Acme v Beta"), "courts", "Courts", [("x", "names Acme")])]
    monkeypatch.setattr(F, "items_found", lambda *a, **k: hits)
    html = F.page(Fake(), DS, [W.item_of("subject", subject="dairy")], D, D, None,
                  lambda h, why: f"<li>{h.story.headline} · {why}</li>")
    assert html.index("Dairy Bill") < html.index("Acme v Beta") and "Newest first" in html
    assert "lead" not in html and "sec-courts" not in html and html.count("<section") == 1


def test_a_list_is_created_by_its_button_and_its_search_adds_a_record_or_a_subject(tmp_path):
    p = str(tmp_path / "watch.jsonl")
    assert "Create watchlist" in W.page("/panoptic/watchlist", path=p), "no list yet: the button is there"
    back = W.take({"do": ["create"], "name": ["Breweries"]}, path=p)
    lid = W.lists(p)[0]["list"]
    assert back == "/panoptic/watchlist?l=" + lid and W.watched(p, lid) == []
    assert "Create watchlist" in W.page("/panoptic/watchlist", path=p)
    found = [("companies:companies/1", "Acme <Brewing> Limited", "organisation · companies")]
    one = W.page("/panoptic/watchlist?l=" + lid, lid, path=p, term="acme", found=found)
    assert 'name="s" value="acme"' in one and "Acme &lt;Brewing&gt; Limited" in one and "Add as a subject" in one
    W.take({"do": ["add"], "list": [lid], "kind": ["entity"], "ref": ["companies:companies/1"], "label": ["Acme"]}, path=p)
    W.take({"do": ["add"], "list": [lid], "kind": ["entity"], "ref": ["companies:companies/1"], "label": ["Acme"]}, path=p)
    W.take({"do": ["add"], "list": [lid], "kind": ["subject"], "subject": ["craft beer"]}, path=p)
    assert [r["label"] for r in W.watched(p, lid)] == ["Acme", "craft beer"] and len(open(p).read().splitlines()) == 3
    other = W.make_list("Other", p)
    W.take({"do": ["add"], "list": [other], "kind": ["entity"], "ref": ["companies:companies/1"], "label": ["Acme"]}, path=p)
    assert W.state(p)["on"][W.item_of("entity", ref="companies:companies/1")["id"]] == {lid, other}, "adding keeps the rest"
    with pytest.raises(ValueError):
        W.take({"do": ["add"], "list": ["nope"], "kind": ["subject"], "subject": ["x"]}, path=p)
    assert "No person or organisation" in W.finder(lid, "zzz", [])


def test_a_watchlist_page_draws_no_tone_bars_the_feed_has_them(monkeypatch):
    import datetime as dt
    from products.board.panoptic import tones, watch as W
    seen = {}
    monkeypatch.setattr(W, "name_of", lambda lid: "Ports" if lid == "l1" else "")
    monkeypatch.setattr(W, "page", lambda *a, **k: "<p>the list</p>")
    monkeypatch.setattr(tones, "feed_part", lambda *a: seen.update(called=True) or "bars")
    from products.board import panoptic as P
    h = P.own_page("watchlist", [], None, {"l": ["l1"]}, dt.date(2026, 12, 6))
    assert "the list" in h and not seen and "pp-feed-tones" not in h


def test_the_search_puts_the_closest_name_first_and_a_short_name_before_a_longer_one(monkeypatch):
    from products.board import catalogue as cat, panes, search
    from products.board import panoptic as P
    companies = next(v for v in cat.VIEWS if v.name == "companies")
    rows = [{"key": k, "name": n} for k, n in (("k1", "ACME PORTS CAPTIVE HOLDINGS LIMITED"), ("k2", "ACMEVILLE LIMITED"),
                                               ("k3", "ACME PORTS LIMITED"), ("k4", "THE ACME PORTS TRUST LIMITED"))]
    monkeypatch.setattr(search, "search", lambda conn, term, limit=5, views=None, whole=False, removed=True:
                        {"companies": [(companies, len(rows), rows)], "held": set(), "hidden": {}})
    monkeypatch.setattr(panes, "title_of", lambda v, r: r["name"])
    monkeypatch.setattr(panes, "is_suppressed", lambda v, r: False)
    got = [label for _, label, _ in P.watch_search(None, "acme ports")]
    assert got[0] == "ACME PORTS LIMITED", got
    assert got.index("ACME PORTS CAPTIVE HOLDINGS LIMITED") < got.index("THE ACME PORTS TRUST LIMITED")
    assert "ACMEVILLE LIMITED" not in got, "a name that holds neither the words nor their beginnings is not offered"
    f = P.watch_found(None, "acme")
    assert [x[1] for x in f["part"]] == ["ACMEVILLE LIMITED"] and "ACMEVILLE LIMITED" not in [x[1] for x in f["whole"]]
    assert (f["whole_rows"], f["part_rows"]) == (4, 0)


def test_the_dossier_says_both_parts_of_a_search_and_how_many_rows_match(monkeypatch):
    from products.board.panoptic import dossier as D
    found = {"whole": [("companies:k1", "ACME LIMITED", "organisation · companies")], "whole_rows": 40,
             "part": [], "part_rows": 0, "failed": False}
    h = D.results(found, "acme")
    assert "the 1 closest names of 40 matching rows" in h and "words beginning \u201cacme\u201d: none" in h
    assert 'href="/?q=acme"' in h


def test_a_possessive_is_searched_with_and_without_its_apostrophe():
    from products.board import panoptic as P
    assert P.possessive_forms("acmes") == ["acmes", "acme's"]
    assert P.possessive_forms("Acme’s Fisheries") == ["Acme’s Fisheries", "Acmes Fisheries"]
    assert P.possessive_forms("bus") == ["bus"], "three letters or fewer are left alone"
    assert P._search_term("acmes group") == "acmes|acme's group"
    assert P._closeness("ACME'S GROUP LIMITED", "acme's group") == 0


def test_removed_companies_are_listed_apart_and_counted_apart(monkeypatch):
    from products.board import catalogue as cat, panes, search
    from products.board import panoptic as P
    companies = next(v for v in cat.VIEWS if v.name == "companies")
    rows = [{"key": "k1", "name": "ACME FISHING LIMITED", "status": "Registered"},
            {"key": "k2", "name": "ACME FISHING (OLD) LIMITED", "status": "Removed"},
            {"key": "k3", "name": "ACME LIMITED", "status": " removed "}]

    def fake(conn, term, limit=5, views=None, whole=False, removed=True):
        if not removed:                          # the current rows alone, the removed ones counted as hidden
            cur = [r for r in rows if r["status"] == "Registered"]
            return {"companies": [(companies, len(cur), cur)], "held": set(), "hidden": {"companies": 2}}
        return {"companies": [(companies, len(rows), rows)], "held": set(), "hidden": {}}
    monkeypatch.setattr(search, "search", fake)
    monkeypatch.setattr(panes, "title_of", lambda v, r: r["name"])
    monkeypatch.setattr(panes, "is_suppressed", lambda v, r: False)
    f = P.watch_found(None, "acme")
    assert [x[1] for x in f["whole"]] == ["ACME FISHING LIMITED"] and f["whole_rows"] == 1
    assert [x[1] for x in f["whole_removed"]] == ["ACME LIMITED", "ACME FISHING (OLD) LIMITED"]
    assert f["whole_removed_rows"] == 2
    from products.board.panoptic import dossier as D
    h = D.results(f, "acme")
    assert h.index("ACME FISHING LIMITED") < h.index("removed companies: 2 names") < h.index("ACME LIMITED")


def test_a_watched_subject_gets_the_tone_of_its_coverage_said_as_such(monkeypatch):
    import datetime as dt
    from products.board import db
    from products.board.panoptic import tones
    asked = []

    def rows(conn, sql, params=()):
        asked.append(params)
        assert "pub.news_subjects" in sql and "kind = 'sentiment'" in sql
        return [{"articles": 5, "tone": "negative", "n": 3}, {"articles": 5, "tone": "positive", "n": 1}]
    monkeypatch.setattr(db, "rows", rows)
    c = tones.subject_counted(None, "Deep Sea Fishing", dt.date(2026, 11, 1), dt.date(2026, 12, 1))
    assert c == {"tones": {"negative": 3, "positive": 1}, "articles": 5, "tied": 0, "subject": True}
    assert asked[0]["like"] == "%deep%sea%fishing%" and "\\mfishing\\M" in asked[0]["words"]
    h = tones.feed_part(None, [{"id": "s1", "kind": "subject", "subject": "deep sea fishing", "label": "deep sea fishing"}],
                        dt.date(2026, 11, 1), dt.date(2026, 11, 30))
    assert "about deep sea fishing" in h and "4 tones in 5 articles about it" in h
    assert "gives a subject no tone of its own" in h
    monkeypatch.setattr(db, "rows", lambda conn, sql, params=(): [{"articles": 2, "tone": None, "n": None}])
    assert "no tone in the news about it" in tones.bar(tones.subject_counted(None, "kelp", None, None), "about kelp")


def test_the_graph_s_capture_makes_one_list_of_every_entity_drawn_and_passes_over_parcels(tmp_path):
    import json
    p = str(tmp_path / "watch.jsonl")
    items = [["companies:companies/1", "ACME EXAMPLE LIMITED"], ["shareholders:companies/1/shareholder/0002", "Ann Example"],
             ["parcel:companies/1:p2", "held jointly by 2"], ["companies:companies/1", "ACME EXAMPLE LIMITED"]]
    back = W.take({"do": ["capture"], "name": ["graph of Acme"], "items": [json.dumps(items)]}, path=p)
    lid = W.lists(p)[0]["list"]
    assert back == f"/panoptic/watchlist?l={lid}" and W.lists(p)[0]["name"] == "graph of Acme"
    assert [r["label"] for r in W.watched(p, lid)] == ["ACME EXAMPLE LIMITED", "Ann Example"], "no parcel, no twice"
    W.take({"do": ["capture"], "name": ["Graph of acme"], "items": [json.dumps(items)]}, path=p)
    assert len(W.lists(p)) == 1 and len(W.watched(p, lid)) == 2, "the same name again adds nothing twice"
    with pytest.raises(ValueError):
        W.take({"do": ["capture"], "name": ["empty"], "items": [json.dumps(items[2:3])]}, path=p)
    with pytest.raises(ValueError):
        W.take({"do": ["capture"], "name": [""], "items": [json.dumps(items)]}, path=p)


def test_the_graph_carries_the_capture_watchlist_form():
    from products.board.panoptic import graph as G
    h = G.section("companies:companies/1", "ownership")
    assert 'class="pg-capture"' in h and 'action="/panoptic/watch"' in h and 'value="capture"' in h
    assert ">Capture watchlist</button>" in h


def test_a_watchlist_s_related_subjects_open_in_a_pane_with_a_tick_each_and_select_all(monkeypatch, tmp_path):
    import datetime as dt
    from products.board import db
    from products.board.panoptic import related as R, watch as W
    asked = []
    monkeypatch.setattr(db, "rows", lambda conn, sql, p=(): asked.append(p) or [
        {"subject": "commercial fishing", "n": 21, "broad": False}, {"subject": "politics", "n": 115, "broad": True}])
    got = R.related(None, [{"kind": "subject", "subject": "Fisheries", "label": "Fisheries"}], dt.date(2026, 12, 6))
    assert got == [("commercial fishing", 21, False), ("politics", 115, True)]
    assert asked[0]["subjects"] == ["fisheries"] and asked[0]["since"] == dt.date(2025, 12, 6)
    assert R.related(None, []) == []
    h = R.panel("l1", "Ports", got, "/panoptic/watchlist?l=l1")
    assert 'class="pp-insp wl-rel"' in h and 'data-all="subject"' in h and "Select all" in h
    assert h.index("commercial fishing") < h.index("Broad subjects") < h.index("politics")
    assert h.count('name="subject"') == 2 and 'value="subjects"' in h
    assert "No related subject" in R.panel("l1", "Ports", [], "/x")
    # the ticked ones go onto the list, once
    p = str(tmp_path / "watch.jsonl")
    lid = W.make_list("Ports", p)
    form = {"do": ["subjects"], "list": [lid], "subject": ["commercial fishing", "politics", "commercial fishing"]}
    assert W.take(form, path=p) == f"/panoptic/watchlist?l={lid}"
    assert [r["label"] for r in W.watched(p, lid)] == ["commercial fishing", "politics"]
    with pytest.raises(ValueError):
        W.take({**form, "list": ["nope"]}, path=p)
    # the page: a Related subjects button; rel=1 opens the pane beside the list
    from products.board import panoptic as P
    monkeypatch.setattr(W, "name_of", lambda l: "Ports" if l == "l1" else "")
    monkeypatch.setattr(W, "page", lambda *a, **k: '<p>the list</p><a class="wl-relbtn">Related subjects</a>')
    monkeypatch.setattr(W, "watched", lambda list_id=None: [])
    monkeypatch.setattr(R, "related", lambda conn, items, today=None, search=False: got)
    h = P.own_page("watchlist", [], None, {"l": ["l1"], "rel": ["1"]}, dt.date(2026, 12, 6))
    assert "<div class=\"pp-split open\">" in h and h.index("the list") < h.index("pp-insp wl-rel")
    assert "pp-insp" not in P.own_page("watchlist", [], None, {"l": ["l1"]}, dt.date(2026, 12, 6))


def test_the_list_page_carries_the_related_subjects_button(tmp_path):
    p = str(tmp_path / "watch.jsonl")
    lid = W.make_list("Ports", p)
    W.save(W.item_of("subject", subject="ports"), True, lid, p)
    h = W.page("/panoptic/watchlist", lid, path=p)
    assert f'href="/panoptic/watchlist?l={lid}&amp;rel=1">Related subjects</a>' in h


def test_a_related_subject_s_count_opens_its_articles_each_in_the_inspector(monkeypatch):
    import datetime as dt
    from products.board import db
    from products.board.panoptic import related as R, watch as W
    h = R.panel("l1", "Ports", [("commercial fishing", 21, False)], "/x")
    assert 'href="/panoptic/watchlist?l=l1&amp;about=commercial+fishing"' in h and ">21 articles</a>" in h
    asked = []
    row = {"url_key": "example.nz/a", "title": "Quota cut", "host": "example.nz", "url": "https://example.nz/a",
           "published_at": dt.datetime(2026, 12, 2, 9)}
    monkeypatch.setattr(db, "rows", lambda conn, sql, p=(): asked.append((sql, p)) or [row])
    got = R.articles(None, [{"kind": "subject", "subject": "Fisheries"}], " Commercial  Fishing ", dt.date(2026, 12, 6))
    assert got == [row] and asked[0][1]["about"] == "commercial fishing" and "order by n.published_at desc" in asked[0][0]
    assert R.articles(None, [], "x") == [] and R.articles(None, [{"kind": "subject", "subject": "a"}], "") == []
    from products.board import panoptic as P
    from products.board.panoptic.domain import Inspection
    monkeypatch.setattr(W, "name_of", lambda l: "Ports" if l == "l1" else "")
    monkeypatch.setattr(W, "watched", lambda list_id=None: [{"kind": "subject", "subject": "fisheries"}])
    monkeypatch.setattr(R, "articles", lambda conn, items, about, today=None, search=False: [row])
    page = P.own_page("watchlist", [], None, {"l": ["l1"], "about": ["commercial fishing"]}, dt.date(2026, 12, 6))
    assert "Panoptic · commercial fishing" in page and "Quota cut" in page and "pp-insp" not in page
    assert "about=commercial+fishing&amp;open=news_read%3Aexample.nz%2Fa" in page
    news = type("D", (), {"key": "news", "inspect": staticmethod(lambda conn, ref: Inspection(title="Quota cut", when="2 Dec 2026"))})()
    monkeypatch.setattr(P, "inspection", lambda conn, x, board, open_href=None, back="": f"<h2>{x.title}</h2>")
    page = P.own_page("watchlist", [news], None, {"l": ["l1"], "about": ["commercial fishing"], "open": ["news_read:example.nz/a"]},
                      dt.date(2026, 12, 6))
    assert '<aside class="pp-insp">' in page and "pp-line on" in page and page.index("Quota cut") < page.index("pp-insp")
