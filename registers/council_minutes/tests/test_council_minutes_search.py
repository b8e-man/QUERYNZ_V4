"""The lane's text for the search store (track S2, 6 December 2026; docs/contracts/search.md): pub.council_minutes_text
declared in support/search/lanes/council_minutes.toml, built, the text the document store's text layer. The sample's
fill reads no minutes, so here the sample's listings are read with the sample's three real minutes PDFs landed as the
minutes of three of its meetings (standing in: the association is the test's, the PDFs and their reading are real); a
minutes PDF read is indexed, found by its words and read back by key, and nothing not read is an item."""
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
SCHEMA = "scratch_gate_council_minutes_search"


def test_the_declaration_is_built_and_names_a_view_the_lane_publishes():
    src = registry.sources()["council_minutes"]
    assert src.state == "built" and src.problems() == [] and src.text_from == "docstore"
    publish = open(os.path.join(LANE, "publish.sql"), encoding="utf-8").read()
    body = re.search(r"VIEW pub\.council_minutes_text AS(.*?);\n", publish, re.S).group(1)
    for col in (src.key, src.sha256, src.kind, src.date, src.changed, src.item_state, src.state_why):
        assert re.search(rf"\b{col}\b", body), col
    assert "r.state = 'read'" in body and "_private" not in body


@pytest.fixture(scope="module")
def conn():
    if os.environ.get("QV4_NO_DB") or not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no sample database environment here (QV4_NO_DB, or no credential file)")
    from registers.council_minutes import load as L, sample as S
    items = sample.read_list(os.path.join(LANE, "sample.list"))
    probes = [i.split()[2] for i in items if i.startswith("key: minutes ")][1:]      # the three with a text layer
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as c:
        try:
            for s in (SCHEMA, f"{SCHEMA}_private", f"{SCHEMA}_out"):
                c.execute(f"DROP SCHEMA IF EXISTS {s} CASCADE")
                c.execute(f"CREATE SCHEMA {s}")
            listings = S.listings_of(items, c)
            L.build(c, SCHEMA, listings, {}, minutes=False)
            urls = [u for (u,) in c.execute(f"SELECT url FROM {L.table(SCHEMA, 'documents')} WHERE kind = 'minutes' "
                                            f"AND format = 'pdf' ORDER BY key LIMIT 3").fetchall()]
            assert len(urls) == len(probes) == 3
            L.build(c, SCHEMA, listings, {u: ("landed", sha) for u, sha in zip(urls, probes)})
            c.execute(L.sql("publish.sql", SCHEMA).replace("pub.", f"{SCHEMA}.v_"))
            I.apply(c, f"{SCHEMA}_out")
            c.commit()
            yield c, L.table(SCHEMA, "minutes_read")
        finally:
            c.rollback()
            for s in (SCHEMA, f"{SCHEMA}_private", f"{SCHEMA}_out"):
                c.execute(f"DROP SCHEMA IF EXISTS {s} CASCADE")
            c.commit()


def test_every_minutes_read_is_indexed_found_and_read_back_by_key(conn):
    c, ledger = conn
    src = registry.sources()["council_minutes"]
    a, out = ViewAdapter(src), f"{SCHEMA}_out"
    a.source = dataclasses.replace(src, view=f"{SCHEMA}.v_council_minutes_text")
    read = {d for (d,) in c.execute(f"SELECT document FROM {ledger} WHERE state = 'read'").fetchall()}
    assert read and {k for (k,) in c.execute(f"SELECT key FROM {a.source.view}").fetchall()} == read
    got = I.run(c, a, out, batch=2)
    assert got["insert"] == len(read) and got["failed"] == 0
    hits = Q.search(c, Q.Query("resolution", lanes=("council_minutes",)), out)["hits"]
    assert hits and all(h["page"] for h in hits)
    for h in hits[:2]:
        it = [i for i in a.items(c) if i.item_key == h["item_key"]]
        text = a.texts(c, it)[h["item_key"]].text
        assert "resol" in text[h["char_start"]:h["char_end"]].lower()
