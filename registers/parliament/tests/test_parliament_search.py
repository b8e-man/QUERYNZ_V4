"""The lane's text for the search store (track S2, 6 December 2026; docs/contracts/search.md): pub.parliament_text
declared in support/search/lanes/parliament.toml, built; on the lane's sample every record indexed, a record the source
no longer serves withdrawn, and a hit found by its words and read back by key."""
import dataclasses
import os
import re

import pytest

from support import db, sample
from support.search import index as I
from support.search import query as Q
from support.search import registry
from support.search.adapter import ViewAdapter

LANE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = "scratch_gate_parliament_search"


def test_the_declaration_is_built_and_names_a_view_the_lane_publishes():
    src = registry.sources()["parliament"]
    assert src.state == "built" and src.problems() == []
    publish = open(os.path.join(LANE, "publish.sql"), encoding="utf-8").read()
    body = re.search(r"VIEW pub\.parliament_text AS(.*?);", publish, re.S).group(1)
    for col in (src.key, src.sha256, src.kind, src.date, src.changed, src.item_state, src.state_why, src.text,
                "text_names_address"):
        assert re.search(rf"\b{col}\b", body), col
    assert body.count("UNION ALL") == 2 and "_private" not in body


@pytest.fixture(scope="module")
def conn():
    if os.environ.get("QV4_NO_DB") or not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no sample database environment here (QV4_NO_DB, or no credential file)")
    from registers.parliament import load as L, sample as S
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as c:
        try:
            for s in (SCHEMA, f"{SCHEMA}_private", f"{SCHEMA}_out"):
                c.execute(f"DROP SCHEMA IF EXISTS {s} CASCADE")
                c.execute(f"CREATE SCHEMA {s}")
            S.fill(c, SCHEMA, sample.read_list(os.path.join(LANE, "sample.list")))
            c.execute(L.sql("publish.sql", SCHEMA, shared=True).replace("pub.", f"{SCHEMA}.pub_"))
            I.apply(c, f"{SCHEMA}_out")
            c.commit()
            yield c
        finally:
            c.rollback()
            for s in (SCHEMA, f"{SCHEMA}_private", f"{SCHEMA}_out"):
                c.execute(f"DROP SCHEMA IF EXISTS {s} CASCADE")
            c.commit()


def _adapter(view):
    src = registry.sources()["parliament"]
    a = ViewAdapter(src)
    a.source = dataclasses.replace(src, view=view)
    return a


def test_every_record_is_indexed_found_and_read_back_by_key(conn):
    a, out = _adapter(f"{SCHEMA}.pub_parliament_text"), f"{SCHEMA}_out"
    rows = dict(conn.execute(f"SELECT split_part(key, ':', 1), count(*) FROM {a.source.view} GROUP BY 1").fetchall())
    assert set(rows) == {"written_question", "api_item", "wayback_page"}
    got = I.run(conn, a, out, batch=20)
    assert got["insert"] == sum(rows.values()) and got["failed"] == 0
    hits = Q.search(conn, Q.Query("select committee", lanes=("parliament",)), out)["hits"]
    assert len(hits) >= 2
    for h in hits[:2]:
        it = [i for i in a.items(conn, limit=10000) if i.item_key == h["item_key"]]
        text = a.texts(conn, it)[h["item_key"]].text
        assert "committee" in text[h["char_start"]:h["char_end"]].lower()
    # a record the source stops serving: its row is kept withdrawn, its passages gone, and it is not found again
    key = hits[0]["item_key"]
    table, _, k = key.partition(":")
    conn.execute(f"UPDATE {SCHEMA}.parliament_{table}s SET served = false, loaded_at = loaded_at + interval '1 day' "
                 f"WHERE key = %s", (k,))
    assert I.run(conn, a, out)["withdraw"] == 1
    assert key not in {h["item_key"] for h in Q.search(conn, Q.Query("select committee", lanes=("parliament",)), out)["hits"]}
    assert conn.execute(f"SELECT state, passages FROM {out}.documents WHERE item_key = %s", (key,)).fetchone() == ("withdrawn", 0)
