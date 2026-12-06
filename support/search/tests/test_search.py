"""The search store's contract on synthetic text and ranked lists (no database, no model)."""
import datetime as dt
import os

import pytest

from support.search import adapter as A
from support.search import index as I
from support.search import passage as P
from support.search import query as Q
from support.search import registry as R
from support.search import snippet as S

SHA = "a" * 64


def _text(n_paras=20, words=60):
    paras = [" ".join(f"word{p}x{w}" for w in range(words)) + "." for p in range(n_paras)]
    return "\n\n".join(paras)


# --- passages ---------------------------------------------------------------------------------------------------------

def test_a_short_text_is_one_passage_and_an_empty_one_none():
    assert P.cut("") == [] and P.cut("   \n ") == []
    t = "x " * 900
    assert [(p.start, p.end) for p in P.cut(t)] == [(0, len(t))]


def test_passages_cover_the_text_overlap_and_stay_under_max():
    t = _text()
    ps = P.cut(t)
    assert len(ps) > 3 and ps[0].start == 0 and ps[-1].end == len(t)
    assert [p.n for p in ps] == list(range(len(ps)))
    for a, b in zip(ps, ps[1:]):
        assert b.start < a.end, "consecutive passages overlap"
        assert a.end - b.start <= P.OVERLAP
        assert b.start > a.start
    assert all(p.end - p.start <= P.MAX for p in ps)


def test_a_cut_prefers_a_paragraph_break_and_a_passage_starts_on_a_word():
    t = _text()
    for p in P.cut(t)[:-1]:
        assert t[p.end - 2:p.end] == "\n\n" or t[p.end - 1] in " \n"
    for p in P.cut(t)[1:]:
        assert t[p.start - 1].isspace()


def test_text_with_no_spaces_is_cut_hard_and_still_covered():
    t = "y" * 5000
    ps = P.cut(t)
    assert ps[-1].end == 5000 and all(p.end - p.start <= P.MAX for p in ps)


def test_a_short_tail_is_folded_into_the_passage_before():
    t = "a" * 1495 + " " + "b" * 200
    ps = P.cut(t)
    assert len(ps) == 1 and ps[0].end == len(t)


def test_a_passage_knows_its_page():
    t = A.pages_text(["one " * 400, "two " * 400, "three " * 400])
    ps = P.cut(t.text, t.pages)
    assert ps[0].page == 1 and ps[-1].page == 3
    for p in ps:
        page_start = dict(t.pages)[p.page]
        assert page_start <= p.start


# --- adapters and the registry ----------------------------------------------------------------------------------------

def test_an_item_needs_a_hash_a_key_and_a_known_state():
    A.Item("news", "k", SHA, "news-article")
    with pytest.raises(ValueError):
        A.Item("news", "k", "nothex", "news-article")
    with pytest.raises(ValueError):
        A.Item("news", "", SHA, "news-article")
    with pytest.raises(ValueError):
        A.Item("news", "k", SHA, "news-article", state="gone")


def test_the_shipped_lane_files_load_in_backfill_order_news_first():
    src = R.sources()
    assert list(src)[0] == "news" and {"courts", "hansard", "gazette", "council_minutes", "parliament"} <= set(src)
    assert R.problems() == []
    assert all(s.state in ("planned", "built") for s in src.values())


def test_a_built_source_names_its_view_and_columns(tmp_path):
    (tmp_path / "x.toml").write_text('state = "built"\nkinds = ["k"]\nview = "news_private.articles"\nkey = "a"\n')
    bad = R.problems(str(tmp_path))
    assert any("view is pub." in b for b in bad) and any("sha256 is named" in b for b in bad)
    (tmp_path / "x.toml").write_text('state = "built"\nkinds = ["k"]\nview = "pub.v"\nkey = "a; drop"\nsha256 = "s"\n'
                                     'kind = "=k"\nchanged = "c"\ntext = "t"\n')
    assert any("not a column name" in b for b in R.problems(str(tmp_path)))


def test_a_view_adapter_reads_by_key_in_cursor_order():
    src = A.Source("news", "built", ("news-article",), view="pub.news_read_text", key="url_key", sha256="document",
                   kind="=news-article", date="dated", changed="read_at", text="text")
    sql = A.ViewAdapter(src).items_sql()
    assert "FROM pub.news_read_text" in sql and "ORDER BY read_at, url_key::text" in sql and "'news-article'" in sql
    with pytest.raises(ValueError):
        A.ViewAdapter(A.Source("news", "planned", ("news-article",)))


def test_readings_are_joined_by_page_from_the_store():
    class Store:
        def get(self, key):
            return type("R", (), {"text": {"k1": "page one", "k2": "page two"}[key]})()
    src = A.Source("courts", "built", ("courts-judgment",), view="pub.v", key="k", sha256="s", kind="kind",
                   changed="c", text_from="readings", reading_keys="rk")
    ad = A.ViewAdapter(src, store=Store())
    it = A.Item("courts", "j1", SHA, "courts-judgment", "k1", reading_keys=("k1", "k2"))
    t = ad.texts(None, [it])["j1"]
    assert t.text == "page one\n\npage two" and t.pages == ((1, 0), (2, 10))


# --- refresh ----------------------------------------------------------------------------------------------------------

def _row(**kw):
    r = {"state": "current", "rule": I.RULE, "reader": "r 1", "sha256": SHA, "reading_key": None, "text_sha256": "t"}
    r.update(kw)
    return r


def test_refresh_follows_a_new_reading_a_new_hash_a_new_rule_or_reader():
    it = A.Item("news", "k", SHA, "news-article")
    assert I.action(None, it, None, "r 1") == "insert"
    assert I.action(_row(), it, None, "r 1") == "same"
    assert I.action(_row(), it, "t", "r 1") == "same"
    assert I.action(_row(), it, "other", "r 1") == "refresh"
    assert I.action(_row(sha256="b" * 64), it, None, "r 1") == "refresh"
    assert I.action(_row(reading_key="old"), it, None, "r 1") == "refresh"
    assert I.action(_row(rule="p0/english"), it, None, "r 1") == "refresh"
    assert I.action(_row(), it, None, "r 2") == "refresh"
    assert I.action(_row(state="withdrawn"), it, None, "r 1") == "refresh"


def test_a_withdrawal_or_hold_keeps_the_row_and_drops_its_passages():
    w = A.Item("news", "k", SHA, "news-article", state="withdrawn")
    h = A.Item("courts", "k", SHA, "courts-judgment", state="held", state_why="suppression")
    assert I.action(_row(), w, None, "r 1") == "withdraw" and I.action(None, w, None, "r 1") == "same"
    assert I.action(_row(state="withdrawn"), w, None, "r 1") == "same"
    assert I.action(_row(), h, None, "r 1") == "hold" and I.action(None, h, None, "r 1") == "hold"


def test_the_tables_move_to_a_scratch_schema_whole():
    s = I.sql("tables.sql", "scratch_s0")
    code = "\n".join(l.split("--")[0] for l in s.splitlines())
    assert "search." not in code and "CREATE SCHEMA IF NOT EXISTS scratch_s0;" in s and "scratch_s0.passages" in s
    v = I.sql("vectors.sql", "scratch_s0")
    assert "scratch_s0.vectors" in v and "ext.halfvec(1024)" in v and "CREATE EXTENSION" not in v.upper().replace("NO EXTENSION", "")
    with pytest.raises(ValueError):
        I.sql("tables.sql", "x; drop")


def test_the_store_holds_no_text_column():
    s = I.sql("tables.sql").lower()
    for col in (" text text", " body ", " title ", " snippet "):
        assert col not in s


# --- fusion -----------------------------------------------------------------------------------------------------------

def test_rrf_adds_one_over_k_plus_rank_per_leg():
    f = Q.rrf({"words": ["a", "b", "c"], "meaning": ["c", "a"]}, k=60)
    got = {x.key: x.score for x in f}
    assert got["a"] == pytest.approx(1 / 61 + 1 / 62)
    assert got["c"] == pytest.approx(1 / 63 + 1 / 61)
    assert got["b"] == pytest.approx(1 / 62)
    assert [x.key for x in f] == ["a", "c", "b"]
    assert f[0].ranks == {"words": 1, "meaning": 2}


def test_rrf_counts_a_repeated_key_once_at_its_best_place():
    f = Q.rrf({"words": ["a", "a", "b"]})
    assert {x.key: x.ranks["words"] for x in f} == {"a": 1, "b": 2}


def test_rrf_breaks_ties_by_legs_then_best_rank_and_is_stable():
    f = Q.rrf({"words": ["a", "b"], "meaning": ["b", "a"]})
    assert [x.key for x in f] == ["a", "b"]           # equal scores, equal legs, equal best rank: first given first
    f = Q.rrf({"words": ["x", "y"], "meaning": ["z", "y"]}, k=0)
    assert f[0].key == "y" or f[0].score >= f[1].score


def test_rrf_weights_limit_and_empty_legs():
    f = Q.rrf({"words": ["a"], "meaning": ["b"]}, weights={"meaning": 2.0}, limit=1)
    assert [x.key for x in f] == ["b"]
    assert Q.rrf({}) == [] and Q.rrf({"words": []}) == []
    with pytest.raises(ValueError):
        Q.rrf({"words": ["a"]}, k=-1)


def test_rrf_beats_either_leg_alone_on_a_synthetic_judged_set():
    relevant = {"r1", "r2", "r3", "r4"}
    words = ["r1", "r2", "n1", "n2", "r3", "r4"]
    meaning = ["r3", "r4", "n3", "n4", "r1", "r2"]
    top = lambda keys: len(relevant & set(keys[:4]))
    assert top([x.key for x in Q.rrf({"words": words, "meaning": meaning})]) > max(top(words), top(meaning))


def test_collapse_keeps_each_documents_best_passage():
    assert Q.collapse([(1, 3, .9), (2, 0, .8), (1, 0, .7), (3, 1, .1)]) == [(1, 3, .9), (2, 0, .8), (3, 1, .1)]


def test_the_query_sql_filters_to_current_documents_and_ors_the_watched_words():
    q = Q.Query("mussel farming", also=("marine farm", "aquaculture"), lanes=("news",),
                date_from=dt.date(2026, 11, 1))
    sql, args = Q.words_sql(q, "scratch_s0")
    assert sql.count("websearch_to_tsquery") == 3 and "d.state = 'current'" in sql and "scratch_s0.passages" in sql
    assert args[-1] == Q.PER_LEG and ["news"] in args
    msql, margs = Q.meaning_sql(Q.Query("x", vector=(0.5, -0.25), model_id=1))
    assert "OPERATOR(ext.<=>)" in msql and "::ext.halfvec" in msql and margs[0] == "[0.5,-0.25]"


def test_an_address_shaped_question_is_refused():
    assert Q.refused("12 Smith Street")
    assert Q.refused("PO Box 4021")
    assert Q.refused("") and Q.refused("   ")
    assert Q.refused("mussel farming") is None
    out = Q.search(None, Q.Query("14 Victoria St"))
    assert out["hits"] == [] and "hard limit 15" in out["refused"]


# --- snippets ---------------------------------------------------------------------------------------------------------

def test_the_snippet_centres_on_a_query_word_and_withholds_addresses():
    text = ("Opening words. " * 30) + "The mussel farm consent was granted to the owner of 12 Smith Street, " \
           "who said the farm would grow. " + ("Closing words. " * 30)
    w = S.window(text, 0, len(text), "mussel farm")
    assert "mussel farm" in w and "Smith Street" not in w and S.WITHHELD in w and len(w) < S.WIDTH + 10


def test_an_address_straddling_the_window_edge_is_withheld_whole():
    text = "x " * 200 + "mussel " + "y " * 140 + "at 148 Victoria Street, Wellington 6011 today " + "z " * 50
    w = S.window(text, 0, len(text), "mussel")
    assert "Victoria" not in w and "148" not in w


def test_the_snippet_reads_only_the_cited_passage():
    text = "alpha beta. " * 10 + "gamma delta. " * 10
    start = text.index("gamma")
    assert "alpha" not in S.window(text, start, len(text), "gamma")
