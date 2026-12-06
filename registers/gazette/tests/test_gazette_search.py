"""The lane's text for the search store (track S2, 6 December 2026; docs/contracts/search.md): pub.gazette_notice_text
declared in support/search/lanes/gazette.toml, built; every notice's text kept in gazette_private.notice_texts; on the
lane's sample every notice indexed, a notice naming a person the lane withholds held with nothing of it indexed, and a
hit found by its words and read back by key."""
import dataclasses
import os
import re

import pytest

from support import db, sample
from support.search import index as I
from support.search import query as Q
from support.search import registry
from support.search.adapter import ViewAdapter
from registers.gazette import read

LANE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCHEMA = "scratch_gate_gazette_search"


def test_the_declaration_is_built_and_names_a_view_the_lane_publishes():
    src = registry.sources()["gazette"]
    assert src.state == "built" and src.problems() == []
    publish = open(os.path.join(LANE, "publish.sql"), encoding="utf-8").read()
    body = re.search(r"VIEW pub\.gazette_notice_text AS(.*?);\n", publish, re.S).group(1)
    for col in (src.key, src.sha256, src.kind, src.date, src.changed, src.item_state, src.state_why, src.text,
                "text_names_address"):
        assert re.search(rf"\b{col}\b", body), col
    for withheld in ("status = 'suppressed'", "withheld_by", "superseded_in_error"):
        assert withheld in body


def test_every_notice_read_keeps_its_text_and_a_suppressed_one_keeps_it_only_privately():
    line = {"notice": "2020-al1", "article": "a1", "title": "Appointment of Liquidator",
            "text": "Example Limited. I, Jane Example, give notice of my appointment as liquidator.",
            "published_on": "2020-01-02", "url": "https://gazette.govt.nz/notice/id/2020-al1"}
    held = dict(line, notice="2020-al2", url="https://gazette.govt.nz/notice/id/2020-al2")
    data = "\n".join(__import__("json").dumps(x) for x in (line, held)).encode()
    res = read.read(data, "a" * 64, suppressed={"2020-al2"})
    assert [(k, t) for k, t, _ in res.texts] == [("gazette/2020-al1", line["text"])]
    assert [s["notice"] for s in res.suppressed] == ["2020-al2"]


@pytest.fixture(scope="module")
def conn():
    if os.environ.get("QV4_NO_DB") or not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no sample database environment here (QV4_NO_DB, or no credential file)")
    from registers.gazette import load as L, sample as S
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


def test_every_notice_is_indexed_or_held_found_and_read_back_by_key(conn):
    src = registry.sources()["gazette"]
    a, out = ViewAdapter(src), f"{SCHEMA}_out"
    a.source = dataclasses.replace(src, view=f"{SCHEMA}.pub_gazette_notice_text")
    v = a.source.view
    notices = conn.execute(f"SELECT count(*), count(*) FILTER (WHERE status <> 'suppressed') FROM {SCHEMA}.gazette_notices").fetchone()
    assert conn.execute(f"SELECT count(*) FROM {SCHEMA}_private.gazette_notice_texts").fetchone()[0] == notices[1]
    rows = dict(conn.execute(f"SELECT item_state, count(*) FROM {v} GROUP BY 1").fetchall())
    assert sum(rows.values()) == notices[0] and rows.get("held", 0) > 0
    assert conn.execute(f"SELECT count(*) FROM {v} WHERE item_state = 'held' AND (text IS NOT NULL OR state_why IS NULL)").fetchone()[0] == 0
    assert {k for (k,) in conn.execute(f"SELECT DISTINCT kind FROM {v}").fetchall()} <= set(src.kinds)
    assert conn.execute(f"SELECT count(*) FROM {v} WHERE text_names_address").fetchone()[0] > 0
    got = I.run(conn, a, out, batch=25)
    assert got["insert"] == rows["current"] and got["hold"] == rows["held"] and got["failed"] == 0
    assert conn.execute(f"SELECT count(*) FROM {out}.documents d JOIN {out}.passages p USING (doc_id) "
                        f"WHERE d.state = 'held'").fetchone()[0] == 0
    hits = Q.search(conn, Q.Query("liquidator", lanes=("gazette",)), out)["hits"]
    assert len(hits) >= 2
    for h in hits[:2]:
        it = [i for i in a.items(conn, limit=10000) if i.item_key == h["item_key"]]
        text = a.texts(conn, it)[h["item_key"]].text
        assert "liquidator" in text[h["char_start"]:h["char_end"]].lower()
