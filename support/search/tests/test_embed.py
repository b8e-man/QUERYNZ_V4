"""Track S3, the embedding step: the pure parts here, and a run on the sample database in a scratch schema with a fake
embedding server (vectors written, vector_state moves, resumable, a held or withdrawn document never embedded)."""
import datetime as dt
import hashlib
import json
import math

import pytest

from support.search import embed as E
from support.search import index as I
from support.search.adapter import Adapter, Item, Text

SCHEMA = "scratch_s3_embed_test"
MODEL = "bge-m3-q8"


def test_a_piece_key_is_a_doc_id_range():
    assert E.parse_key("1-2000") == (1, 2000)
    for bad in ("", "5", "9-3", "a-b", "1-2-3"):
        with pytest.raises(ValueError):
            E.parse_key(bad)


def test_a_vector_is_checked_and_made_unit_length():
    v = E.normalised([3.0, 4.0] + [0.0] * (E.DIMS - 2))
    assert math.isclose(sum(x * x for x in v), 1.0) and math.isclose(v[0], 0.6)
    for bad in ([1.0] * 10, [0.0] * E.DIMS, [float("nan")] + [1.0] * (E.DIMS - 1)):
        with pytest.raises(ValueError):
            E.normalised(bad)
    assert E.literal([0.5, -0.25]) == "[0.5,-0.25]"


def test_the_document_profile_is_active():
    from support import profiles
    p = profiles.profile(E.DOC_PROFILE)
    assert p["status"] == "active" and "do the embedding pass right now" in p["notes"]
    assert E.doc_profile() == f"{E.DOC_PROFILE}@{p['version']}"


def test_the_job_is_in_the_catalogue():
    from support.scheduler import registry as reg
    jt = reg.load()["qv4-search-embed"]
    assert jt.profile == "embedding" and jt.pieces and jt.pieces_command[-1] == "--pieces"
    assert jt.concurrency == reg.profiles()["embedding"].slots


class Fake(Adapter):
    lane, kinds, reader = "fake", ("synthetic",), "fake 1"

    def __init__(self, rows):
        self.rows = rows                      # item_key -> (Item, text)
        self.asked = []

    def items(self, conn, since=None, after=None, limit=500):
        its = sorted((i for i, _ in self.rows.values()), key=lambda i: (i.changed_at, i.item_key))
        if since is not None:
            its = [i for i in its if (i.changed_at, i.item_key) > (since, after or "")]
        return its[:limit]

    def texts(self, conn, items):
        self.asked += [i.item_key for i in items]
        return {i.item_key: Text(self.rows[i.item_key][1]) for i in items if i.state == "current"}


class FakeServer:
    """A stand-in for the embedding server: a vector from each text's hash; fails after `fail_after` calls."""

    def __init__(self, fail_after=None):
        self.calls, self.texts, self.fail_after = 0, 0, fail_after

    def __call__(self, url, *, lane, model, texts):
        if self.fail_after is not None and self.calls >= self.fail_after:
            raise ConnectionRefusedError("the card was lent away")
        self.calls += 1
        self.texts += len(texts)
        out = []
        for t in texts:
            h = hashlib.sha256(t.encode()).digest()
            out.append([(h[i % 32] - 127.5) * 3.0 for i in range(E.DIMS)])
        return out


@pytest.mark.slow
def test_the_embedding_step_on_the_sample_database(tmp_path):
    from support import db
    t0 = dt.datetime(2026, 12, 6, tzinfo=dt.timezone.utc)
    long = ("The Environment Court allowed the mussel farm in Waiua Bay after a long hearing. " * 60)
    rows = {}
    for i, key in enumerate(("a", "b", "c", "d", "e")):
        rows[key] = (Item("fake", key, f"{i + 1:x}" * 64, "synthetic", None, None, t0 + dt.timedelta(seconds=i)),
                     f"Article {key}. " + long[: 1500 + 900 * i])
    rows["h"] = (Item("fake", "h", "9" * 64, "synthetic", None, None, t0 + dt.timedelta(seconds=9), "held",
                      "a suppressed Gazette notice"), "never read")
    ledger = str(tmp_path / "embeds.jsonl")
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as c:
        try:
            c.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
            I.apply(c, SCHEMA)
            assert I.apply_vectors(c, SCHEMA)
            c.commit()
            fake = Fake(rows)
            I.run(c, fake, SCHEMA)
            ids = dict(c.execute(f"SELECT item_key, doc_id FROM {SCHEMA}.documents").fetchall())
            # withdraw one after indexing: its passages go, it is no longer owed
            rows["e"] = (Item("fake", "e", rows["e"][0].sha256, "synthetic", None, None, t0 + dt.timedelta(seconds=20),
                              "withdrawn", "taken down"), rows["e"][1])
            I.run(c, fake, SCHEMA)
            keys = E.owed_ranges(c, SCHEMA, size=2)
            assert keys == [f"{ids['a']}-{ids['b']}", f"{ids['c']}-{ids['d']}"]
            # the text of d moves after indexing: d is left owed, not embedded on the old offsets
            rows["d"] = (rows["d"][0], rows["d"][1] + " A late correction.")
            whole = f"{min(ids.values())}-{max(ids.values())}"
            # a first run dies after one request (the card lent away): what it committed stays, nothing half-written
            dying = FakeServer(fail_after=1)
            with pytest.raises(ConnectionRefusedError):
                E.piece(c, whole, url="http://127.0.0.1:8110/v1/embeddings", model=MODEL, schema=SCHEMA, embed=dying,
                        served=MODEL, adapters={"fake": fake}, ledger=ledger, read_docs=1, request_passages=64)
            c.rollback()
            made = {k for k, in c.execute(f"SELECT item_key FROM {SCHEMA}.documents WHERE vector_state = 'made'")}
            assert made == {"a"}
            server = FakeServer()
            fake.asked.clear()
            line = E.piece(c, whole, url="http://127.0.0.1:8110/v1/embeddings", model=MODEL, schema=SCHEMA,
                           embed=server, served=MODEL, adapters={"fake": fake}, ledger=ledger, request_passages=3)
            assert line["made"] == 2 and line["moved"] == 1 and line["documents"] == 3
            assert "h" not in fake.asked and "e" not in fake.asked and "a" not in fake.asked
            st = dict(c.execute(f"SELECT item_key, vector_state FROM {SCHEMA}.documents").fetchall())
            assert st == {"a": "made", "b": "made", "c": "made", "d": "owed", "e": "none", "h": "none"}
            # one vector a passage of every made document, unit length, under the one models row
            per = dict(c.execute(
                f"SELECT d.item_key, count(v.n) = d.passages FROM {SCHEMA}.documents d JOIN {SCHEMA}.vectors v "
                f"USING (doc_id) GROUP BY d.item_key, d.passages").fetchall())
            assert per == {"a": True, "b": True, "c": True}
            m = c.execute(f"SELECT model_id, profile, model, dims, pooling, passage_rule, doc_profile "
                          f"FROM {SCHEMA}.models").fetchall()
            assert len(m) == 1 and m[0][1:] == ("embedding", MODEL, 1024, "cls", "p1", E.doc_profile())
            norm = c.execute(f"SELECT ext.l2_norm(embedding) FROM {SCHEMA}.vectors LIMIT 1").fetchone()[0]
            assert abs(norm - 1.0) < 1e-2
            # the meaning leg finds a passage by its own vector
            nearest = c.execute(
                f"SELECT d.item_key FROM {SCHEMA}.vectors v JOIN {SCHEMA}.documents d USING (doc_id) "
                f"ORDER BY v.embedding OPERATOR(ext.<=>) (SELECT embedding FROM {SCHEMA}.vectors v2 JOIN "
                f"{SCHEMA}.documents d2 USING (doc_id) WHERE d2.item_key = 'c' AND v2.n = 1) LIMIT 1").fetchone()[0]
            assert nearest == "c"
            # run again: nothing owed in range but d, which is still left; no request sent for the rest
            again = FakeServer()
            line = E.piece(c, whole, url="http://127.0.0.1:8110/v1/embeddings", model=MODEL, schema=SCHEMA,
                           embed=again, served=MODEL, adapters={"fake": fake}, ledger=ledger)
            assert line["made"] == 0 and again.calls == 0 and line["moved"] == 1
            # the index: dropped and built again
            E.drop_index(c, SCHEMA)
            E.build_index(c, SCHEMA, memory="64MB", workers=0)
            assert c.execute("SELECT 1 FROM pg_indexes WHERE schemaname = %s AND indexname = %s",
                             (SCHEMA, E.INDEX)).fetchone()
            # a server answering with another model makes nothing
            with pytest.raises(RuntimeError):
                E.piece(c, whole, url="http://127.0.0.1:8110/v1/embeddings", model=MODEL, schema=SCHEMA,
                        embed=FakeServer(), served="qwen38-27b", adapters={"fake": fake}, ledger=ledger)
            lines = [json.loads(x) for x in open(ledger)]
            assert all("text" not in x for x in lines) and lines[-1]["piece"] == whole
        finally:
            c.rollback()
            c.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
            c.commit()
