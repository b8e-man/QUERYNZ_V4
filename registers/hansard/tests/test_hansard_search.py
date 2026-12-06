"""The lane's text for the search store (track S2, 6 December 2026; docs/contracts/search.md): pub.hansard_day_text
declared in support/search/lanes/hansard.toml, built; on the filled sample every day indexed, found by its words and
read back by key."""
import dataclasses
import os
import re

import pytest

from support import db
from support.search import index as I
from support.search import query as Q
from support.search import registry
from support.search.adapter import ViewAdapter

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_the_declaration_is_built_and_names_a_view_the_lane_publishes():
    src = registry.sources()["hansard"]
    assert src.state == "built" and src.problems() == []
    publish = open(os.path.join(HERE, "publish.sql"), encoding="utf-8").read()
    body = re.search(r"VIEW pub\.hansard_day_text AS(.*?);", publish, re.S).group(1)
    for col in (src.key, src.sha256, src.kind, src.date, src.changed, src.item_state, src.state_why, src.text):
        assert re.search(rf"\b{col}\b", body), col
    assert "hansard_private.day_texts" in body                 # in place: the text is read through the view, not copied


def test_the_sample_s_days_are_indexed_found_and_read_back_by_key(sample_schema):
    schema, out = sample_schema, f"{sample_schema}_search_hansard"
    from registers.hansard import load as L
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as conn:
        try:
            conn.execute(L.sql("publish.sql", schema, shared=True).replace("pub.", f"{schema}.hansard_pub_"))
            conn.execute(f"DROP SCHEMA IF EXISTS {out} CASCADE")
            conn.execute(f"CREATE SCHEMA {out}")
            I.apply(conn, out)
            src = registry.sources()["hansard"]
            a = ViewAdapter(src)
            a.source = dataclasses.replace(src, view=f"{schema}.hansard_pub_hansard_day_text")
            n = conn.execute(f"SELECT count(*) FROM {a.source.view}").fetchone()[0]
            got = I.run(conn, a, out, batch=2)
            assert got["insert"] == n == 5 and got["failed"] == 0
            hits = Q.search(conn, Q.Query("Treaty of Waitangi", lanes=("hansard",)), out)["hits"]
            assert len(hits) >= 2
            for h in hits[:2]:
                it = [i for i in a.items(conn) if i.item_key == h["item_key"]]
                text = a.texts(conn, it)[h["item_key"]].text
                assert "waitangi" in text[h["char_start"]:h["char_end"]].lower()
                assert h["kind"] == "mcp-hansard-debates-record" and str(h["doc_date"]) == h["item_key"]
        finally:
            conn.rollback()
            conn.execute(f"DROP SCHEMA IF EXISTS {out} CASCADE")
            conn.commit()
