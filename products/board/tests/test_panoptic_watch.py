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


def test_the_feed_is_a_paper_a_lead_then_a_section_per_type_features_then_lines():
    from products.board import panoptic
    hits = [F.Hit(Story(f"c{i}", D - dt.timedelta(days=i), f"Court story {i}", inspect=f"court_judgments:c{i}"),
                  "courts", "Courts", [("x", "names Acme")]) for i in range(5)]
    hits.append(F.Hit(Story("h", D, "Dairy Bill", connections=9, inspect="hansard_day:h"), "hansard", "Hansard",
                      [("y", "about dairy (its words)")]))
    html = panoptic.feed_paper(hits, DS, {"since": "2026-11-01"})
    top, rest = html.split("</section>", 1)
    assert "Dairy Bill" in top and 'class="pp-story lead' in top, "the most connected story leads"
    assert rest.index("Court story 0") < rest.index("Court story 4") and "Dairy Bill" not in rest
    courts = rest.split('id="sec-courts"')[1].split('</section>')[0]
    assert courts.count('class="pp-story') == 3 and courts.count('class="pp-line"') == 2
    assert "names Acme" in courts and "open=court_judgments%3Ac0" in courts and "in=courts" in courts
    assert panoptic.feed_paper([], DS, {}) == ""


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
