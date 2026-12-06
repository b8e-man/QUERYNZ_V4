"""The tables, a refresh, a withdrawal and the words leg on the sample database, in a scratch schema dropped after."""
import datetime as dt

import pytest

from support.search import index as I
from support.search import query as Q
from support.search.adapter import Adapter, Item, Text

SCHEMA = "scratch_s0_search_test"
SHA = "c" * 64


class Fake(Adapter):
    lane, kinds, reader = "fake", ("synthetic",), "fake 1"

    def __init__(self, rows):
        self.rows = rows                     # item_key -> (Item, text)

    def items(self, conn, since=None, after=None, limit=500):
        its = sorted((i for i, _ in self.rows.values()), key=lambda i: (i.changed_at, i.item_key))
        if since is not None:
            its = [i for i in its if (i.changed_at, i.item_key) > (since, after or "")]
        return its[:limit]

    def texts(self, conn, items):
        return {i.item_key: Text(self.rows[i.item_key][1]) for i in items}


@pytest.mark.slow
def test_the_store_on_the_sample_database():
    from support import db
    t0 = dt.datetime(2026, 12, 6, tzinfo=dt.timezone.utc)
    body = ("The Environment Court allowed the mussel farm in Waiua Bay. " * 40) + "Marine farming was the issue."
    other = "Salmon farming in the Marlborough Sounds expanded under the new consent. " * 30
    rows = {"a": (Item("fake", "a", SHA, "synthetic", None, dt.date(2026, 11, 30), t0), body),
            "b": (Item("fake", "b", "d" * 64, "synthetic", None, dt.date(2026, 12, 1), t0 + dt.timedelta(seconds=1)), other)}
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as c:
        try:
            c.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
            I.apply(c, SCHEMA)
            got = I.run(c, Fake(rows), SCHEMA, batch=1)
            assert got["insert"] == 2 and got["batches"] == 2
            assert I.run(c, Fake(rows), SCHEMA)["insert"] == 0          # the cursor moved past both
            out = Q.search(c, Q.Query("mussel farm"), SCHEMA)
            assert [h["item_key"] for h in out["hits"]] == ["a"] and out["legs"] == ["words"]
            h = out["hits"][0]
            assert h["sha256"] == SHA and h["char_end"] > h["char_start"] and h["ranks"] == {"words": 1}
            assert body[h["char_start"]:h["char_end"]]
            also = Q.search(c, Q.Query("mussel farm", also=("salmon farming",)), SCHEMA)
            assert {x["item_key"] for x in also["hits"]} == {"a", "b"}
            # a new reading of b (new hash, a later change) refreshes it; a withdrawal keeps the row, drops passages
            rows["b"] = (Item("fake", "b", "e" * 64, "synthetic", None, None, t0 + dt.timedelta(seconds=2)), "Oysters.")
            rows["a"] = (Item("fake", "a", SHA, "synthetic", None, None, t0 + dt.timedelta(seconds=3), "withdrawn",
                              "the publisher withdrew it"), body)
            got = I.run(c, Fake(rows), SCHEMA)
            assert got["refresh"] == 1 and got["withdraw"] == 1
            assert Q.search(c, Q.Query("mussel farm"), SCHEMA)["hits"] == []
            st = dict(c.execute(f"SELECT item_key, state FROM {SCHEMA}.documents").fetchall())
            assert st == {"a": "withdrawn", "b": "current"}
            assert c.execute(f"SELECT count(*) FROM {SCHEMA}.passages p JOIN {SCHEMA}.documents d USING (doc_id) "
                             f"WHERE d.item_key = 'a'").fetchone()[0] == 0
            assert I.apply_vectors(c, SCHEMA) is I.have_pgvector(c)
        finally:
            c.rollback()
            c.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
            c.commit()
