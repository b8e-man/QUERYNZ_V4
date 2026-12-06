"""The lane's text for the search store (track S2, 6 December 2026; docs/contracts/search.md): pub.court_search_text
declared in support/search/lanes/courts.toml, built, its text read by registers/courts/search.py. On the lane's sample:
every file one item; a file any suppression reaches held with nothing of it indexed; an order the lever records after
the load reaches the store at the next run; a hit found by its words, cited by page and read back by key."""
import datetime as dt
import os
import re

import pytest

from support import db, sample
from support.search import index as I
from support.search import query as Q
from support.search import registry
from registers.courts import check
from registers.courts.search import adapter_for

LANE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = "scratch_gate_courts_search"


def test_the_declaration_is_built_names_the_lane_s_adapter_and_a_view_it_publishes():
    src = registry.sources()["courts"]
    assert src.state == "built" and src.problems() == [] and src.text_from == "docstore"
    assert src.extra.get("adapter") == "registers.courts.search"
    publish = open(os.path.join(LANE, "publish.sql"), encoding="utf-8").read()
    assert not check.publish_sql_names_private(publish)
    body = re.search(r"VIEW pub\.court_search_text AS(.*?);\n", publish, re.S).group(1)
    for col in (src.key, src.sha256, src.kind, src.date, src.changed, src.item_state, src.state_why):
        assert re.search(rf"\b{col}\b", body), col
    for reach in ("d.suppressed", "suppression_orders", "j.suppression"):
        assert reach in body


@pytest.fixture(scope="module")
def conn():
    if os.environ.get("QV4_NO_DB") or not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no sample database environment here (QV4_NO_DB, or no credential file)")
    from registers.courts import load as L, sample as S
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as c:
        try:
            for s in (SCHEMA, f"{SCHEMA}_private", f"{SCHEMA}_out"):
                c.execute(f"DROP SCHEMA IF EXISTS {s} CASCADE")
                c.execute(f"CREATE SCHEMA {s}")
            S.fill(c, SCHEMA, sample.read_list(os.path.join(LANE, "sample.list")))
            c.execute(L.sql("publish.sql", SCHEMA, shared=True).replace("pub.", f"{SCHEMA}.courts_pub_"))
            I.apply(c, f"{SCHEMA}_out")
            c.commit()
            yield c
        finally:
            c.rollback()
            for s in (SCHEMA, f"{SCHEMA}_private", f"{SCHEMA}_out"):
                c.execute(f"DROP SCHEMA IF EXISTS {s} CASCADE")
            c.commit()


def test_every_file_is_indexed_or_held_found_by_page_and_an_order_after_the_load_holds_it(conn):
    a, out = adapter_for(f"{SCHEMA}.courts_pub_court_search_text"), f"{SCHEMA}_out"
    v, docs = a.source.view, f"{SCHEMA}.courts_documents"
    files = conn.execute(f"SELECT count(DISTINCT document) FROM {docs} WHERE document IS NOT NULL").fetchone()[0]
    rows = dict(conn.execute(f"SELECT item_state, count(*) FROM {v} GROUP BY 1").fetchall())
    assert sum(rows.values()) == files and rows.get("held", 0) > 0
    # every file a suppressed judgment is, or a record the read marked, is held
    supp = {d for (d,) in conn.execute(f"SELECT document FROM {SCHEMA}.courts_judgments WHERE suppression "
                                       f"UNION SELECT document FROM {docs} WHERE suppressed").fetchall()}
    held = {k for (k,) in conn.execute(f"SELECT key FROM {v} WHERE item_state = 'held'").fetchall()}
    assert supp and supp <= held
    got = I.run(conn, a, out, batch=10)
    assert got["insert"] == rows["current"] and got["hold"] == rows["held"] and got["failed"] == 0
    assert conn.execute(f"SELECT count(*) FROM {out}.passages p JOIN {out}.documents d USING (doc_id) "
                        f"WHERE d.state <> 'current'").fetchone()[0] == 0
    hits = Q.search(conn, Q.Query("appeal", lanes=("courts",)), out)["hits"]
    assert len(hits) >= 2 and all(h["page"] for h in hits)
    for h in hits[:2]:
        it = [i for i in a.items(conn, limit=1000) if i.item_key == h["item_key"]]
        text = a.texts(conn, it)[h["item_key"]].text
        assert "appeal" in text[h["char_start"]:h["char_end"]].lower()
    # the lever records an order on a file the store holds as current: the next run holds it (its time moved)
    sha = hits[0]["item_key"]
    conn.execute(f"INSERT INTO {SCHEMA}.courts_suppression_orders (document, reason, by_whom, ordered_at) "
                 f"VALUES (%s, 'a test order', 'test', %s)", (sha, dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)))
    assert I.run(conn, a, out)["hold"] == 1
    assert sha not in {h["item_key"] for h in Q.search(conn, Q.Query("appeal", lanes=("courts",)), out)["hits"]}
