"""One matcher for a watched subject (panoptic/subject_match.py, track S4): the search in place of the reader's tags in
the feed, the subject tone bars and the related subjects, behind the switch (default off); a watched subject's other
words; a fake search store, invented articles."""
import datetime as dt

import pytest

from products.board import db
from products.board.panoptic import feed as F
from products.board.panoptic import related as R
from products.board.panoptic import subject_match as SM
from products.board.panoptic import tones as T
from products.board.panoptic import watch as W
from products.board.panoptic.domain import Domain, Story

D = dt.date(2026, 12, 6)
PRESS = ("The Environment Court allowed the marine farm in Waiua Bay over the council's objection. The applicant, of "
         "12 Example Street, Havelock, said the mussel lines would sit 300 metres off the point. Marine farming "
         "groups welcomed the ruling.")
HERALD = "Mussel farms in dolphin habitat were fast-tracked despite a warning from the Conservation Minister."


class Cur:
    def __init__(self, rows, names=()):
        self.rows, self.description = rows, [(n,) for n in names]

    def fetchall(self):
        return list(self.rows)

    def fetchone(self):
        return self.rows[0] if self.rows else None

    def __iter__(self):
        return iter(self.rows)


class Store:
    """A fake connection: the search store's tables (support.search.query's statements, answered from lists) and
    pub's news views. The words leg answers `found` whatever is asked; what was asked is kept."""

    def __init__(self, found=((1, 0, 0.9), (2, 0, 0.5))):
        self.found, self.sql, self.asked = list(found), [], []
        self.docs = {1: (1, "news", "press.nz/a", "a" * 64, None, "news-article", dt.date(2026, 11, 30)),
                     2: (2, "news", "herald.nz/b", "b" * 64, None, "news-article", dt.date(2026, 12, 5))}
        self.passages = {(1, 0): (1, 0, None, 0, len(PRESS)), (2, 0): (2, 0, None, 0, len(HERALD))}
        self.texts = {"press.nz/a": PRESS, "herald.nz/b": HERALD}

    def execute(self, sql, params=()):
        self.sql.append(sql)
        if "ts_rank_cd" in sql:
            self.asked.append(params)
            return Cur(self.found)
        if "to_regclass" in sql:
            return Cur([(None,)])                       # no vectors table: the meaning leg is not run
        if "documents WHERE doc_id = ANY" in sql:
            return Cur([self.docs[i] for i in params[0] if i in self.docs])
        if "passages WHERE (doc_id, n) IN" in sql:
            return Cur([self.passages[k] for k in zip(*params) if k in self.passages])
        if "pub.news_read_text" in sql:
            return Cur([(k, self.texts[k]) for k in params[0] if k in self.texts], ("url_key", "text"))
        if "pub.news_read_items" in sql and "unnest(%(keys)s" in sql:
            n = len(params["keys"])
            return Cur([(n, "negative", 2), (n, "positive", 1)], ("articles", "tone", "n"))
        if "pub.news_subjects" in sql:
            raise AssertionError("the tags are read with the switch on")
        return Cur([], ())


def subject(name="mussel farming", also=()):
    item = W.item_of("subject", subject=name)
    return {**item, "also": list(also)} if also else item


def test_the_switch_is_off_unless_the_environment_or_the_address_turns_it_on(monkeypatch):
    monkeypatch.delenv(SM.ENV, raising=False)
    assert SM.on() is False and SM.on({}) is False
    assert SM.on({"match": ["search"]}) is True
    monkeypatch.setenv(SM.ENV, "1")
    assert SM.on() is True and SM.on({"match": ["tags"]}) is False, "the address overrides the setting for a page"


def test_other_words_are_split_folded_kept_once_and_an_address_is_refused():
    assert SM.also_words("aquaculture,  marine   farming\nAquaculture; mussel lines") == \
        ["aquaculture", "marine farming", "mussel lines"]
    assert SM.also_words(["a" * 300]) == ["a" * SM.ALSO_LEN]
    with pytest.raises(ValueError):
        SM.also_words("aquaculture, 12 Example Street")


def test_a_subject_is_asked_with_its_other_words_news_only_in_the_window_and_words_alone(monkeypatch):
    monkeypatch.setattr(SM, "EMBED", None)
    q = SM.query_of(subject(also=["marine farming", "aquaculture"]), D - dt.timedelta(days=30), D)
    assert q.q == "mussel farming" and q.also == ("marine farming", "aquaculture") and q.lanes == ("news",)
    assert q.date_from == D - dt.timedelta(days=30) and q.date_to == D and q.vector is None and q.model_id is None
    conn = Store()
    m = SM.match(conn, subject(also=["marine farming"]), D - dt.timedelta(days=30), D)
    assert m["legs"] == ["words"] and m["refused"] is None and not m["capped"]
    assert [h.url_key for h in m["hits"]] == ["press.nz/a", "herald.nz/b"]
    assert m["hits"][0].cite == {"lane": "news", "item_key": "press.nz/a", "sha256": "a" * 64, "reading_key": None,
                                 "n": 0, "page": None, "char_start": 0, "char_end": len(PRESS)}
    args = conn.asked[0]
    assert "mussel farming" in args and "marine farming" in args and ["news"] in args


def test_the_embedding_hook_passes_the_question_s_vector_when_it_is_set(monkeypatch):
    said = []
    monkeypatch.setattr(SM, "EMBED", lambda text: said.append(text) or ((0.1, 0.2), 7))
    q = SM.query_of(subject(also=["aquaculture"]))
    assert said == ["mussel farming aquaculture"] and q.vector == (0.1, 0.2) and q.model_id == 7
    monkeypatch.setattr(SM, "EMBED", lambda text: None)
    assert SM.query_of(subject()).vector is None, "no embedding to hand: words alone"


def test_a_hit_s_snippet_is_its_passage_around_the_word_with_the_address_withheld():
    conn = Store()
    m = SM.match(conn, subject())
    SM.snippets(conn, subject(), m["hits"])
    s = m["hits"][0].snippet
    assert "mussel" in s.lower() and "[address withheld]" in s and "Example Street" not in s
    assert m["hits"][1].snippet.startswith("Mussel farms")


def test_an_address_shaped_subject_is_refused_and_said():
    conn = Store()
    m = SM.match(conn, subject("12 Example Street"))
    assert m["hits"] == [] and "address" in m["refused"] and conn.asked == []


NEWS = Domain("news", "News", "d", lambda *a: [])
STORIES = [Story("press.nz/a", D - dt.timedelta(days=6), "Court overrules council on mussel farm"),
           Story("herald.nz/b", D - dt.timedelta(days=1), "Mussel farms in dolphin habitat fast-tracked"),
           Story("other.nz/c", D, "Rugby")]


def test_the_feed_finds_a_subject_s_news_by_search_with_the_switch_on_and_reads_no_tag():
    conn = Store()
    notes = []
    hits = F.items_found(conn, [NEWS], [subject()], D - dt.timedelta(days=30), D, read=lambda *a: STORIES,
                         search=True, notes=notes)
    assert [h.story.key for h in hits] == ["herald.nz/b", "press.nz/a"] and notes == []
    why = hits[1].why[0][1]
    assert why.startswith("about mussel farming (search): ") and "[address withheld]" in why
    assert not any("pub.news_subjects" in s for s in conn.sql)


def test_with_the_switch_off_the_feed_reads_the_tags_and_never_the_search():
    class Tags(Store):
        def execute(self, sql, params=()):
            self.sql.append(sql)
            assert "search." not in sql, "the search is read with the switch off"
            if "pub.news_subjects" in sql:
                return Cur([("press.nz/a", "mussel farming law")], ("url_key", "subject"))
            return Cur([], ())
    conn = Tags()
    hits = F.items_found(conn, [NEWS], [subject()], D - dt.timedelta(days=30), D, read=lambda *a: STORIES)
    assert [(h.story.key, h.why[0][1]) for h in hits] == [("press.nz/a", "about mussel farming")]


def test_the_feed_says_when_search_finds_nothing_or_cannot_be_read():
    notes = []
    F.items_found(Store(found=()), [NEWS], [subject()], D, D, read=lambda *a: STORIES, search=True, notes=notes)
    assert notes == [f"mussel farming: {SM.EMPTY}"]

    class Broken(Store):
        def execute(self, sql, params=()):
            if "ts_rank_cd" in sql:
                raise PermissionError("no grant")
            return super().execute(sql, params)
    html = F.page(Broken(), [NEWS], [subject()], D, D, lambda *a: STORIES, lambda h, why: "", search=True)
    assert "the search could not be read (PermissionError)" in html


def test_a_subject_s_tone_bar_counts_the_articles_search_finds_said_as_found_by_search():
    conn = Store()
    c = T.searched_counted(conn, subject(), D - dt.timedelta(days=30), D + dt.timedelta(days=1))
    assert c["articles"] == 2 and c["tones"] == {"negative": 2, "positive": 1} and c["search"]
    assert conn.asked[0][-3:-1] == [D - dt.timedelta(days=30), D], "the bar's until is exclusive, the search's inclusive"
    h = T.feed_part(conn, [subject()], D - dt.timedelta(days=30), D, search=True)
    assert "3 tones in 2 articles found by search about it" in h
    h = T.feed_part(Store(found=()), [subject()], D - dt.timedelta(days=30), D, search=True)
    assert SM.EMPTY in h


def test_the_related_subjects_find_the_list_s_subjects_articles_by_search_with_the_switch_on(monkeypatch):
    asked = []
    monkeypatch.setattr(db, "rows", lambda conn, sql, p=(): asked.append((sql, p)) or
                        [{"subject": "marine farming", "n": 2, "broad": False}])
    got = R.related(Store(), [subject()], D, search=True)
    sql, p = asked[0]
    assert got == [("marine farming", 2, False)]
    assert "unnest(%(searched)s::text[])" in sql and p["searched"] == ["herald.nz/b", "press.nz/a"]
    assert "where lower(s.subject) = any(%(subjects)s)" not in sql.split("mine as")[0], "no tag finds them"
    R.related(Store(), [subject()], D)
    assert "where lower(s.subject) = any(%(subjects)s)" in asked[1][0] and "searched" not in asked[1][1]
    R.articles(Store(), [subject()], "marine farming", D, search=True)
    assert "unnest(%(searched)s::text[])" in asked[2][0] and asked[2][1]["about"] == "marine farming"
    h = R.panel("l1", "Farms", got, "/x", keep={"match": "search"}, search=True)
    assert "about=marine+farming&amp;match=search" in h and "found by search" in h


def test_a_watched_subject_s_other_words_are_ledger_lines_carried_to_a_list_ticked_later(tmp_path):
    p = str(tmp_path / "watch.jsonl")
    W.take({"kind": ["subject"], "subject": ["mussel farming"], "new": ["Farms"], "back": ["/panoptic/x"]}, path=p)
    item = W.watched(p)[0]
    assert W.take({"do": ["also"], "id": [item["id"]], "words": ["aquaculture, marine farming"],
                   "back": ["/panoptic/watchlist"]}, path=p) == "/panoptic/watchlist"
    now = W.watched(p)[0]
    assert now["also"] == ["aquaculture", "marine farming"] and now["id"] == item["id"]
    assert now["since"] == item["since"], "an edit keeps when it was first watched"
    farms = W.lists(p)[0]["list"]
    W.take({"kind": ["subject"], "subject": ["mussel farming"], "lists": [farms], "new": ["Coast"],
            "back": ["/panoptic/x"]}, path=p)
    coast = next(x["list"] for x in W.lists(p) if x["name"] == "Coast")
    assert W.watched(p, coast)[0]["also"] == ["aquaculture", "marine farming"]
    with pytest.raises(ValueError):
        W.take({"do": ["also"], "id": [item["id"]], "words": ["12 Example Street"]}, path=p)
    assert W.watched(p)[0]["also"] == ["aquaculture", "marine farming"], "a refused edit writes nothing"
    with pytest.raises(ValueError):
        W.take({"do": ["also"], "id": ["nothing"], "words": ["x"]}, path=p)
    h = W.page("/panoptic/watchlist", farms, path=p)
    assert 'value="also"' in h and 'value="aquaculture, marine farming"' in h and "Other words · 2" in h
    assert "also searched: aquaculture, marine farming" in h
    lines = open(p).read().splitlines()
    W.take({"do": ["also"], "id": [item["id"]], "words": [""]}, path=p)
    assert W.watched(p)[0]["also"] == [] and len(open(p).read().splitlines()) == len(lines) + 2, "one line a list"


def test_the_feed_page_carries_the_switch_and_keeps_match_on_its_links(monkeypatch, tmp_path):
    from products.board import panoptic as P
    monkeypatch.delenv(SM.ENV, raising=False)
    monkeypatch.setattr(W, "lists", lambda path=None: [])
    monkeypatch.setattr(W, "watched", lambda path=None, list_id="": [subject()])
    seen = {}
    monkeypatch.setattr(T, "feed_part", lambda conn, items, a, b, search=False: seen.update(tones=search) or "")
    monkeypatch.setattr(F, "page", lambda *a, search=False, **k: seen.update(feed=search) or "<p>feed</p>")
    h = P.own_page("feed", [], None, {"match": ["search"]}, D)
    assert seen == {"tones": True, "feed": True}
    assert "Watched subjects matched by search" in h and "match=tags" in h
    assert '<input type="hidden" name="match" value="search">' in h
    seen.clear()
    h = P.own_page("feed", [], None, {}, D)
    assert seen == {"tones": False, "feed": False} and "the reader&#x27;s subject tags" in h and "match=search" in h


@pytest.mark.slow
def test_the_matcher_on_a_scratch_search_store_in_the_sample_database():
    """The words leg for real: two invented articles indexed into a scratch schema of querynz_v4_sample (dropped after);
    "mussel farming" with the other word "marine farming" finds the one no tag would, the snippet withholds the
    address. Never live."""
    from support import db as sdb
    from support.search import index as I
    from support.search.adapter import Adapter, Item, Text
    schema = "scratch_s4_subject_match_test"
    t0 = dt.datetime(2026, 12, 6, tzinfo=dt.timezone.utc)
    rows = {"press.nz/a": (Item("news", "press.nz/a", "a" * 64, "news-article", None, dt.date(2026, 11, 30), t0), PRESS),
            "herald.nz/b": (Item("news", "herald.nz/b", "b" * 64, "news-article", None, dt.date(2026, 12, 5),
                                 t0 + dt.timedelta(seconds=1)), HERALD),
            "other.nz/c": (Item("news", "other.nz/c", "c" * 64, "news-article", None, dt.date(2026, 12, 5),
                                t0 + dt.timedelta(seconds=2)), "The rugby final was played in Wellington.")}

    class Fake(Adapter):
        lane, kinds, reader = "news", ("news-article",), "fake 1"

        def items(self, conn, since=None, after=None, limit=500):
            its = sorted((i for i, _ in rows.values()), key=lambda i: (i.changed_at, i.item_key))
            if since is not None:
                its = [i for i in its if (i.changed_at, i.item_key) > (since, after or "")]
            return its[:limit]

        def texts(self, conn, items):
            return {i.item_key: Text(rows[i.item_key][1]) for i in items}

    with sdb.connect(sdb.OWNER_KEY, "querynz_v4_sample") as c:
        try:
            c.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
            I.apply(c, schema)
            I.run(c, Fake(), schema)
            alone = SM.match(c, subject("mussel farming"), schema=schema)
            assert {h.url_key for h in alone["hits"]} == {"herald.nz/b", "press.nz/a"}, "farm and farming stem alike"
            item = subject("mussel farm lines", also=["marine farming"])
            m = SM.match(c, item, dt.date(2026, 11, 1), dt.date(2026, 12, 6), schema=schema)
            assert [h.url_key for h in m["hits"]] == ["press.nz/a"] and m["legs"] == ["words"]
            SM.snippets(c, item, m["hits"], read=lambda conn, keys: {k: rows[k][1] for k in keys})
            assert "[address withheld]" in m["hits"][0].snippet and "Example Street" not in m["hits"][0].snippet
            assert SM.match(c, subject("mussel farming"), dt.date(2026, 12, 1), schema=schema)["hits"][0].url_key \
                == "herald.nz/b", "the window is the record's own date"
        finally:
            c.rollback()
            c.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
            c.commit()
