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
    back = W.take({"kind": ["subject"], "subject": ["3D printing"], "back": ["/panoptic/feed"]}, path=p)
    assert back == "/panoptic/feed" and [x["label"] for x in W.watched(p)] == ["3D printing"]
    assert W.take({"kind": ["subject"], "subject": ["3d  Printing"], "off": ["1"], "back": ["https://elsewhere"]}, path=p) \
        == "/panoptic/watchlist", "an address off Panoptic is never followed"
    assert W.watched(p) == [] and len(open(p).read().splitlines()) == 2


def test_a_button_says_watch_or_watching_and_posts_what_it_is():
    item = W.item_of("entity", ref="companies:companies/1", label="Acme")
    off = W.button("entity", "/panoptic/x", set(), ref="companies:companies/1", label="Acme")
    on = W.button("entity", "/panoptic/x", {item["id"]}, ref="companies:companies/1", label="Acme")
    assert ">Watch</button>" in off and 'name="off"' not in off and ">Watching</button>" in on and 'name="off" value="1"' in on
    assert W.button("role", "/p", set(), role="director", org="") == "", "a role needs its organisation"


def test_an_inspector_line_is_watchable_by_its_record_or_its_watch():
    from products.board import panoptic
    assert ">Watch<" in panoptic.watch_of(Line("Acme", ref="companies:companies/1"), "/panoptic/x", set())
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
