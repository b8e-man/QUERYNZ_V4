"""The embedding step, track S3 (contract: docs/contracts/search.md, "Vectors"; the document profile `search-embedding`).

Arthur, 6 December 2026: "do the embedding pass right now", told what it reads (the profile's paragraph). With it:
the vectors in search.vectors, keyed by document sha256, model and passage rule, ARE the kept reading for ruling 50;
no second copy goes to the readings store (that is what `support.scheduler.embed`, the old `qv4-embed`, did).

    python -m support.search.embed --pieces [--size 2000]    owed documents as doc_id ranges "LO-HI", one a line
    python -m support.search.embed LO-HI                     one piece (the worker appends the key; QV4_MODEL_URL)
    python -m support.search.embed --drop-index              the HNSW index dropped before the bulk load
    python -m support.search.embed --build-index             built once after it (minutes to hours; see the contract)

A piece takes the documents in its range that are current and owe vectors, reads each one's text BY KEY through its
lane's adapter (the store holds no text), checks the text is the one indexed (its hash) and that rule p1 cuts it at
the stored offsets, sends each passage's text, and nothing else, to the embedding server the scheduler placed for
profile `embedding` (a local address; the served model read from /v1/models, never the answer's echo), checks every
vector (1,024 dimensions, not all zeros), L2-normalises it, writes one ext.halfvec row a passage and marks the
document `made`, committing every READ_DOCS documents. All of a document's vectors or none. A document whose text
moved, or whose lane now holds or withdraws it, is left owed and counted (the next index run refreshes or marks it).
A piece run again does only what is still owed: it is idempotent and resumable. The ledger holds counts, never text.
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib
import math
import os
import re
import sys
import time

from support import appendline
from support.search import index as I
from support.search import passage
from support.search import registry
from support.search.adapter import Adapter, Item, ViewAdapter

PROFILE = "embedding"               # support/scheduler/profiles.toml
DOC_PROFILE = "search-embedding"    # support/profiles/profiles.jsonl
DIMS = 1024
POOLING = "cls"
PIECE_DOCS = 2000                   # documents a piece (about 4,600 passages at news's 2.3 a document)
READ_DOCS = 200                     # documents read by key, embedded and committed together
REQUEST_PASSAGES = 32               # passages a request; the server spreads them over its 8 slots
LIVE = os.environ.get("QV4_LIVE") or "/home/user/querynzv4-work/live"
LEDGER = os.path.join(LIVE, "search", "embeds.jsonl")
_KEY = re.compile(r"^(\d+)-(\d+)$")


def doc_profile() -> str:
    from support import profiles
    return f"{DOC_PROFILE}@{profiles.reading_version(DOC_PROFILE)}"


# ── the pieces ───────────────────────────────────────────────────────────────

def owed_ranges(conn, schema: str = "search", size: int = PIECE_DOCS) -> list[str]:
    """The owed current documents as doc_id ranges of `size` documents each (the partial index documents_vectors_owed
    answers it), "LO-HI" inclusive, in doc_id order."""
    rows = conn.execute(
        f"SELECT min(doc_id), max(doc_id) FROM (SELECT doc_id, (row_number() OVER (ORDER BY doc_id) - 1) / %s AS g "
        f"FROM {schema}.documents WHERE vector_state = 'owed' AND state = 'current') s GROUP BY g ORDER BY g",
        (size,)).fetchall()
    return [f"{lo}-{hi}" for lo, hi in rows]


def parse_key(key: str) -> tuple[int, int]:
    m = _KEY.match(key or "")
    if not m or int(m.group(1)) > int(m.group(2)):
        raise ValueError(f"a piece is LO-HI doc_ids: {key!r}")
    return int(m.group(1)), int(m.group(2))


# ── the model row ────────────────────────────────────────────────────────────

def model_id(conn, served: str, schema: str = "search", doc_prof: str = None) -> int:
    """The search.models row for this served model, rule and document profile; inserted once (an advisory lock keeps
    eight pieces starting together from writing two)."""
    doc_prof = doc_prof or doc_profile()
    key = (PROFILE, served, DIMS, POOLING, passage.RULE, doc_prof)
    sel = (f"SELECT model_id FROM {schema}.models WHERE profile = %s AND model = %s AND dims = %s AND pooling = %s "
           f"AND passage_rule = %s AND doc_profile = %s")
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{schema}.models",))
        row = conn.execute(sel, key).fetchone()
        if row:
            return row[0]
        return conn.execute(
            f"INSERT INTO {schema}.models (model_id, profile, model, dims, pooling, passage_rule, doc_profile) "
            f"SELECT coalesce(max(model_id), 0) + 1, %s, %s, %s, %s, %s, %s FROM {schema}.models RETURNING model_id",
            key).fetchone()[0]


# ── the text, by key ─────────────────────────────────────────────────────────

def adapter_of(lane: str) -> Adapter:
    """The lane's adapter: its own module where its declaration names one (`adapter = "registers.courts.search"`,
    imported by name, so support never imports a lane), else the generic view adapter."""
    src = registry.sources().get(lane)
    if src is None or src.state != "built":
        raise LookupError(f"{lane}: no built search source")
    mod = src.extra.get("adapter")
    if mod:
        return importlib.import_module(mod).adapter_for()
    return ViewAdapter(src)


def items_by_key(conn, adapter: Adapter, docs: list[dict]) -> dict:
    """item_key -> Item as the lane holds it NOW (its state may have moved since the index run). A view adapter is
    asked by key; another adapter gets the item as the store recorded it."""
    if isinstance(adapter, ViewAdapter):
        s = adapter.source
        rows = conn.execute(adapter._select() + f" WHERE {s.key}::text = ANY(%s)",
                            ([d["item_key"] for d in docs],)).fetchall()
        out = {}
        for key, sha, kind, date, changed, state, why, rks in rows:
            rks = tuple(rks or ())
            out[str(key)] = Item(adapter.lane, str(key), sha, kind, rks[0] if rks else None, date, changed, state, why,
                                 rks)
        return out
    return {d["item_key"]: Item(d["lane"], d["item_key"], d["sha256"], d["kind"], d["reading_key"]) for d in docs}


# ── the vectors ──────────────────────────────────────────────────────────────

def normalised(v) -> list[float]:
    """The vector at unit length; ValueError on a wrong size, a non-number or all zeros (the profile's gates)."""
    if len(v) != DIMS:
        raise ValueError(f"{len(v)} dimensions, not {DIMS}")
    norm = math.sqrt(sum(float(x) * float(x) for x in v))
    if not norm or not math.isfinite(norm):
        raise ValueError("an all-zero or non-finite vector")
    return [float(x) / norm for x in v]


def literal(v) -> str:
    return "[" + ",".join(f"{x:.6g}" for x in v) + "]"


def _embed_fn():
    from support import modelclient
    return modelclient.embed


def _served(url: str) -> str | None:
    from support import modelclient
    return modelclient.served_model(url)


def piece(conn, key: str, *, url: str, model: str, schema: str = "search", embed=None, served: str = None,
          adapters: dict = None, ledger: str = None, read_docs: int = READ_DOCS,
          request_passages: int = REQUEST_PASSAGES, run_id: str = "") -> dict:
    """One range of documents embedded; returns the ledger line. `embed(url, lane=, model=, texts=)` and `served` are
    for the tests; on the boxes they are the model client's."""
    lo, hi = parse_key(key)
    embed = embed or _embed_fn()
    served = served if served is not None else _served(url)
    if not served or served.strip() != model.strip():
        raise RuntimeError(f"the server answers with {served!r}, not {model!r}: no vector made")
    mid = model_id(conn, served, schema)
    adapters = {} if adapters is None else adapters
    counts = {"documents": 0, "made": 0, "passages": 0, "moved": 0, "not_current": 0, "no_text": 0, "cut_differs": 0,
              "no_lane": 0}
    t0, after = time.monotonic(), lo - 1
    while True:
        docs = [dict(zip(("doc_id", "lane", "item_key", "sha256", "kind", "reading_key", "text_sha256"), r))
                for r in conn.execute(
                    f"SELECT doc_id, lane, item_key, sha256, kind, reading_key, text_sha256 FROM {schema}.documents "
                    f"WHERE doc_id > %s AND doc_id <= %s AND vector_state = 'owed' AND state = 'current' "
                    f"ORDER BY doc_id LIMIT %s", (after, hi, read_docs)).fetchall()]
        if not docs:
            break
        after = docs[-1]["doc_id"]
        counts["documents"] += len(docs)
        stored = {}
        for doc_id, n, cs, ce in conn.execute(
                f"SELECT doc_id, n, char_start, char_end FROM {schema}.passages WHERE doc_id = ANY(%s) ORDER BY doc_id, n",
                ([d["doc_id"] for d in docs],)).fetchall():
            stored.setdefault(doc_id, []).append((n, cs, ce))
        ready = []                                   # (doc, [passage texts])
        by_lane = {}
        for d in docs:
            by_lane.setdefault(d["lane"], []).append(d)
        for lane, ds in by_lane.items():
            try:
                ad = adapters.get(lane) or adapters.setdefault(lane, adapter_of(lane))
            except LookupError:
                counts["no_lane"] += len(ds)
                continue
            items = items_by_key(conn, ad, ds)
            fit = []
            for d in ds:
                it = items.get(d["item_key"])
                if it is None or it.state != "current":
                    counts["not_current"] += 1
                elif it.sha256 != d["sha256"]:
                    counts["moved"] += 1
                else:
                    fit.append((d, it))
            texts = ad.texts(conn, [it for _, it in fit]) if fit else {}
            for d, it in fit:
                t = texts.get(d["item_key"])
                if t is None:
                    counts["no_text"] += 1
                    continue
                if I.text_sha(t.text) != d["text_sha256"]:
                    counts["moved"] += 1
                    continue
                cuts = passage.cut(t.text, t.pages)
                if [(c.n, c.start, c.end) for c in cuts] != stored.get(d["doc_id"], []):
                    counts["cut_differs"] += 1
                    continue
                ready.append((d, [t.text[c.start:c.end] for c in cuts]))
        flat = [(d["doc_id"], n, s) for d, ps in ready for n, s in enumerate(ps)]
        vecs = []
        for i in range(0, len(flat), request_passages):
            chunk = flat[i:i + request_passages]
            got = embed(url, lane="search", model=model, texts=[s for _, _, s in chunk])
            if len(got) != len(chunk):
                raise RuntimeError(f"{len(got)} vectors for {len(chunk)} passages")
            vecs += [normalised(v) for v in got]
        if flat:
            conn.execute(
                f"INSERT INTO {schema}.vectors (doc_id, n, model_id, embedding) "
                f"SELECT u.d, u.n, %s, u.e::ext.halfvec FROM unnest(%s::bigint[], %s::int[], %s::text[]) AS u(d, n, e) "
                f"ON CONFLICT (doc_id, n, model_id) DO UPDATE SET embedding = EXCLUDED.embedding, made_at = now()",
                (mid, [f[0] for f in flat], [f[1] for f in flat], [literal(v) for v in vecs]))
        made = [d["doc_id"] for d, _ in ready]
        if made:
            conn.execute(f"UPDATE {schema}.documents SET vector_state = 'made' WHERE doc_id = ANY(%s) "
                         f"AND vector_state = 'owed'", (made,))
        conn.commit()
        counts["made"] += len(made)
        counts["passages"] += len(flat)
    secs = round(time.monotonic() - t0, 1)
    line = {"at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "run_id": run_id, "piece": key,
            "model_id": mid, "model": served, "seconds": secs,
            "passages_a_second": round(counts["passages"] / secs, 1) if secs else None, **counts}
    ledger = ledger or LEDGER
    os.makedirs(os.path.dirname(ledger), exist_ok=True)
    appendline.append_json(ledger, line)
    return line


# ── the HNSW index ───────────────────────────────────────────────────────────

INDEX = "vectors_hnsw"


def drop_index(conn, schema: str = "search") -> None:
    conn.execute(f"DROP INDEX IF EXISTS {schema}.{INDEX}")
    conn.commit()


def build_index(conn, schema: str = "search", memory: str = "8GB", workers: int = 7) -> None:
    """Built once after the bulk load (S0: an index kept up row by row writes far more change log). The statement is
    vectors.sql's own."""
    conn.execute("SET statement_timeout = 0")
    conn.execute(f"SET maintenance_work_mem = '{memory}'")
    conn.execute(f"SET max_parallel_maintenance_workers = {int(workers)}")
    conn.execute(f"CREATE INDEX IF NOT EXISTS {INDEX} ON {schema}.vectors USING hnsw (embedding ext.halfvec_cosine_ops) "
                 f"WITH (m = 16, ef_construction = 64)")
    conn.commit()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m support.search.embed")
    ap.add_argument("key", nargs="?", help="a piece: LO-HI doc_ids")
    ap.add_argument("--pieces", action="store_true")
    ap.add_argument("--size", type=int, default=PIECE_DOCS)
    ap.add_argument("--drop-index", action="store_true")
    ap.add_argument("--build-index", action="store_true")
    ap.add_argument("--memory", default="8GB", help="--build-index: maintenance_work_mem")
    ap.add_argument("--database", default="querynz_v4")
    ap.add_argument("--schema", default="search")
    a = ap.parse_args(argv)
    from support import db
    with db.connect(db.OWNER_KEY, a.database) as conn:
        if a.pieces:
            for k in owed_ranges(conn, a.schema, a.size):
                print(k)
            return 0
        if a.drop_index:
            drop_index(conn, a.schema)
            print(f"embed: {a.schema}.{INDEX} dropped")
            return 0
        if a.build_index:
            t0 = time.monotonic()
            build_index(conn, a.schema, a.memory)
            print(f"embed: {a.schema}.{INDEX} built in {time.monotonic() - t0:.0f}s")
            return 0
        if not a.key:
            ap.error("a piece key, --pieces, --drop-index or --build-index")
        url = os.environ["QV4_MODEL_URL"].replace("/chat/completions", "/embeddings")
        line = piece(conn, a.key, url=url, model=os.environ["QV4_MODEL"], schema=a.schema,
                     run_id=os.environ.get("QV4_RUN_ID", ""))
        left = {k: v for k, v in line.items() if k in ("moved", "not_current", "no_text", "cut_differs", "no_lane") and v}
        print(f"embed: {a.key}: {line['made']} of {line['documents']} documents, {line['passages']} passages in "
              f"{line['seconds']}s ({line['passages_a_second']}/s){'; left owed ' + str(left) if left else ''}")
        return 0


if __name__ == "__main__":
    sys.exit(main())
