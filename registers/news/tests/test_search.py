"""The news lane's text for the search store (docs/contracts/search.md; S2, 6 December 2026): the declaration, the
view, the held articles and the cursor's change time, synthetic; the store on the sample database and the proof on a
live sample, slow."""
import datetime as dt
import os
import re

import pytest

from registers.news import load, searchproof
from support.search import index as I
from support.search import query as Q
from support.search import registry

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _view_columns(name: str) -> list:
    with open(os.path.join(HERE, "publish.sql"), encoding="utf-8") as f:
        sql = f.read()
    body = re.search(rf"CREATE OR REPLACE VIEW pub\.{name} AS\s+SELECT(.*?)\bFROM news_private", sql, re.S).group(1)
    cols, depth, cur = [], 0, ""
    for ch in body:
        depth += ch == "("
        depth -= ch == ")"
        if ch == "," and depth == 0:
            cols.append(cur)
            cur = ""
        else:
            cur += ch
    cols.append(cur)
    return [re.split(r"\s+AS\s+|\.", c.strip())[-1].strip() for c in cols]


def test_the_news_source_is_built_and_names_the_views_columns():
    src = registry.sources()["news"]
    assert src.state == "built" and not src.problems() and src.view == "pub.news_search_text"
    cols = set(_view_columns("news_search_text"))
    assert cols == {"url_key", "document", "host", "dated", "changed_at", "state", "state_why", "text"}
    for c in (src.key, src.sha256, src.date, src.changed, src.item_state, src.state_why, src.text):
        assert c in cols, c
    assert src.kind == "=news-article" and list(registry.sources())[0] == "news"     # the backfill's first lane


def test_the_document_key_is_the_one_the_read_text_and_the_sightings_carry():
    with open(os.path.join(HERE, "publish.sql"), encoding="utf-8") as f:
        sql = f.read()
    sha = "encode(sha256(convert_to(a.text, 'UTF8')), 'hex') AS document"
    assert sql.count(sha) == 2


def test_a_held_article_carries_no_text_and_the_change_time_is_never_null():
    with open(os.path.join(HERE, "publish.sql"), encoding="utf-8") as f:
        view = f.read().split("CREATE OR REPLACE VIEW pub.news_search_text")[1]
    assert "CASE WHEN h.url_key IS NULL THEN concat_ws" in view and "END AS text" in view
    with open(os.path.join(HERE, "tables.sql"), encoding="utf-8") as f:
        tables = f.read()
    assert "text_changed_at timestamptz NOT NULL DEFAULT now()" in tables
    assert "articles_text_changed ON news_private.articles (text_changed_at, url_key)" in tables


def test_the_load_moves_the_change_time_only_when_it_replaces_the_text():
    with open(load.__file__, encoding="utf-8") as f:
        src = f.read()
    sets = re.findall(r"text = CASE WHEN (EXCLUDED\.chars >=? a\.chars) THEN EXCLUDED\.text ELSE a\.text END", src)
    moves = re.findall(r"text_changed_at = CASE WHEN (EXCLUDED\.chars >=? a\.chars) AND EXCLUDED\.text IS DISTINCT "
                       r"FROM a\.text\s+THEN now\(\) ELSE a\.text_changed_at END", src)
    assert len(sets) == 2 and moves == sets          # the same condition that replaces the text, in both upserts


def test_the_held_rule_reads_the_gazette_lanes_published_status_only():
    assert "FROM pub.gazette_notices g" in load.HELD_SQL and "gazette." not in load.HELD_SQL.replace(
        "pub.gazette_notices", "").replace("gazette.govt.nz", "")
    assert "g.status = 'suppressed'" in load.HELD_SQL


def test_render_moves_every_schema_into_scratch():
    with open(os.path.join(HERE, "tables.sql"), encoding="utf-8") as f:
        t = searchproof.render(f.read(), "scratch_x")
    with open(os.path.join(HERE, "publish.sql"), encoding="utf-8") as f:
        p = searchproof.render(f.read(), "scratch_x")
    code = "\n".join(line.split("--")[0] for line in (t + p).splitlines())
    assert not re.search(r"(?<![\w.])(news_private|news|pub)\.[a-z]", code)
    assert "CREATE SCHEMA IF NOT EXISTS scratch_x;" in t and "VIEW scratch_x.news_search_text" in p
    with pytest.raises(ValueError):
        searchproof.render("", "Bad; DROP")


SCHEMA = "scratch_s2_news_test"
T0 = dt.datetime(2026, 12, 1, tzinfo=dt.timezone.utc)
ROWS = {
    "a.nz/mussel": ("Court allows mussel farm", "The Environment Court allowed the mussel farm in Waiua Bay. " * 40),
    "a.nz/salmon": ("Salmon", "Salmon farming in the Marlborough Sounds expanded under the new consent. " * 30),
    "a.nz/act": ("Rules", "The notice is made under section 192A of the Fisheries Act 1996. " * 10),
    "a.nz/held": ("Mussel", "A mussel farm notice the Gazette suppresses. " * 20),
}


@pytest.mark.slow
def test_the_lane_in_the_store_on_the_sample_database():
    from support import db
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as c:
        try:
            searchproof.drop(c, SCHEMA)
            searchproof.make(c, SCHEMA)
            for i, (k, (title, text)) in enumerate(ROWS.items()):
                c.execute(f"INSERT INTO {SCHEMA}_private.articles (url_key, url, host, title, text, chars, source, "
                          f"held_by, published_at, text_changed_at) VALUES (%s, %s, 'a.nz', %s, %s, length(%s), "
                          f"'provider', ARRAY['provider'], %s, %s)",
                          (k, "https://" + k, title, text, text, T0, T0 + dt.timedelta(seconds=i)))
            c.execute(f"INSERT INTO {SCHEMA}_private.articles (url_key, url, host, text, chars, source, held_by) "
                      f"VALUES ('a.nz/empty', 'https://a.nz/empty', 'a.nz', '', 0, 'provider', ARRAY['provider'])")
            hsql = f"SELECT url_key, 'a suppressed notice' FROM {SCHEMA}_private.articles WHERE url_key = 'a.nz/held'"
            assert load.held(c, hsql, f"{SCHEMA}_private") == {"held": 1, "entered": 1, "left": 0}
            assert load.held(c, hsql, f"{SCHEMA}_private") == {"held": 1, "entered": 0, "left": 0}
            v = dict((r[0], r[1:]) for r in c.execute(
                f"SELECT url_key, state, state_why, text IS NULL, changed_at, dated FROM {SCHEMA}.news_search_text"))
            assert set(v) == set(ROWS)                                     # an article with no text is no row
            assert v["a.nz/held"][:3] == ("held", "a suppressed notice", True) and v["a.nz/held"][3] > T0
            assert v["a.nz/mussel"][:3] == ("current", None, False) and v["a.nz/mussel"][4] == dt.date(2026, 12, 1)
            search = f"{SCHEMA}_search"
            c.execute(f"CREATE SCHEMA {search}")
            I.apply(c, search)
            ad = searchproof.adapter(SCHEMA)
            got = I.run(c, ad, search, batch=2)
            assert (got["insert"], got["hold"], got["failed"]) == (3, 1, 0)
            out = Q.search(c, Q.Query("mussel farming"), search)
            assert [h["item_key"] for h in out["hits"]] == ["a.nz/mussel"]     # the held one is not found
            h = out["hits"][0]
            text = ad.texts(c, [searchproof._item(h)])["a.nz/mussel"].text
            assert text.startswith("Court allows mussel farm\n\n") and "mussel" in text[h["char_start"]:h["char_end"]]
            assert [x["item_key"] for x in Q.search(c, Q.Query("Fisheries Act"), search)["hits"]] == ["a.nz/act"]
            # the notice is no longer suppressed: it leaves, its change time moves, the store indexes it again
            assert load.held(c, "SELECT NULL::text, NULL::text WHERE false", f"{SCHEMA}_private")["left"] == 1
            c.commit()
            again = I.run(c, ad, search)
            assert (again["refresh"], again["insert"], again["same"]) == (1, 0, 0)
            assert {x["item_key"] for x in Q.search(c, Q.Query("mussel farm"), search)["hits"]} == {
                "a.nz/mussel", "a.nz/held"}
        finally:
            c.rollback()
            searchproof.drop(c, SCHEMA)
            c.commit()


@pytest.mark.slow
def test_the_proof_on_a_small_live_sample():
    """The proof as run for the integrator, smaller: live read login in, the sample database's scratch out."""
    from support import db
    schema = "scratch_s2_news_proof_test"
    with db.connect(db.READ_KEY, db.LIVE) as live, db.connect(db.OWNER_KEY, "querynz_v4_sample") as c:
        live.execute("SET statement_timeout = '600s'")
        tagged = searchproof.sample_keys(live, per_subject=15, spread=20000)
        try:
            searchproof.drop(c, schema)
            searchproof.make(c, schema)
            c.commit()
            n = searchproof.fill(c, live, schema, [k for ks in tagged.values() for k in ks])
            assert n > 30
            out = searchproof.prove(c, schema, tagged, hold=tagged["spread"][0])
            assert out["store"]["failed"] == 0 and out["store"]["held"] == 1 and out["held_hit"] == 0
            assert out["again"]["batches"] == 0
            for label, s in out["subjects"].items():
                assert s["hits"] > 0 and s["citations_unresolved"] == 0, label
                assert s["tagged_found"] >= 0.6 * s["tagged"], (label, s)
        finally:
            c.rollback()
            searchproof.drop(c, schema)
            c.commit()
