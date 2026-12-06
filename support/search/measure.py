"""The S0 proof: the change log (WAL) and the size of the search store per passage, measured on synthetic passages in
a scratch schema of the SAMPLE database (never the live one). Track S6 runs the same with a lane's real adapter.

    QV4_JOB=s0-proof QV4_RUN_ID=<id> QV4_WAL_LEDGER=<file> python -m support.search.measure [--passages 10000]

Each phase runs on its own connection, so support.db's job connection writes that phase's own WAL into the ledger
as it closes (workplan R0). The vectors are measured without pgvector in the sample database: float4[1024] (the
size of ext.vector(1024)) and bytea of 2,048 bytes (the size of ext.halfvec(1024)), both of random values, which
compress as poorly as real embeddings. The scratch schema is dropped at the end. The synthetic text is the plan's own
prose (docs/plan/*.md) cut at random places: English, no register row, no person."""
from __future__ import annotations

import argparse
import glob
import json
import os
import random
import struct
import sys

from support import db
from support.search import index as I
from support.search.adapter import Item, Text

SCHEMA = "scratch_s0_search"
DATABASE = "querynz_v4_sample"
PHASES = ("words_bulk", "words_gin_build", "words_incremental", "vectors_float4", "vectors_half_bytea", "vectors_float4_raw")


def corpus() -> str:
    root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return "\n\n".join(open(p, encoding="utf-8").read() for p in sorted(glob.glob(os.path.join(root, "docs/plan/*.md"))))


def documents(n_passages: int, seed: int = 6122026):
    """(Item, Text) pairs whose texts cut to about n_passages passages (4 to a document)."""
    rnd, text = random.Random(seed), corpus()
    out, i = [], 0
    while sum(len(t.text) for _, t in out) < n_passages * 1300 + 1:      # about 1,300 new characters a passage
        at = rnd.randrange(0, len(text) - 5200)
        body = text[at:at + 5200]
        sha = format(rnd.getrandbits(256), "064x")
        out.append((Item("s0", f"doc{i}", sha, "synthetic", None, None), Text(body)))
        i += 1
    return out


BASE = {"run": "s0"}


def _conn(phase: str):
    os.environ["QV4_RUN_ID"] = f"{BASE['run']}:{phase}"
    return db.connect(db.OWNER_KEY, DATABASE)


def sizes(conn) -> dict:
    return {r[0]: {"heap": r[1], "toast": r[2], "indexes": r[3], "total": r[4], "rows": r[5]} for r in conn.execute(
        "SELECT c.relname, pg_relation_size(c.oid), coalesce(pg_total_relation_size(nullif(c.reltoastrelid, 0)), 0), "
        "pg_indexes_size(c.oid), pg_total_relation_size(c.oid), c.reltuples::bigint FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname = %s AND c.relkind = 'r'", (SCHEMA,)).fetchall()}


def run(n_passages: int, ledger: str) -> dict:
    os.environ["QV4_JOB"] = os.environ.get("QV4_JOB") or "s0-proof"
    os.environ["QV4_WAL_LEDGER"] = ledger
    docs = documents(n_passages)
    out = {}
    with _conn("setup") as c:                                # set up: not measured as a phase
        c.execute(db.scratch_sql("s0_search"))
        c.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
        I.apply(c, SCHEMA)
        c.execute(f"DROP INDEX {SCHEMA}.passages_words")
        c.execute(f"CREATE TABLE {SCHEMA}.vec_f4 (doc_id bigint, n int, embedding float4[], PRIMARY KEY (doc_id, n))")
        c.execute(f"CREATE TABLE {SCHEMA}.vec_half (doc_id bigint, n int, embedding bytea, PRIMARY KEY (doc_id, n))")
        c.execute(f"CREATE TABLE {SCHEMA}.vec_f4_raw (doc_id bigint, n int, embedding float4[], PRIMARY KEY (doc_id, n))")
        c.execute(f"ALTER TABLE {SCHEMA}.vec_f4_raw ALTER COLUMN embedding SET STORAGE EXTERNAL")
    c = _conn("words_bulk")                                  # 1. rows and word index, no GIN yet (a lane's bulk load)
    for k in range(0, len(docs), 200):
        for it, t in docs[k:k + 200]:
            I.write(c, it, t, "s0 1", SCHEMA)
        c.commit()
    out["sizes_words"] = sizes(c)
    c.close()
    c = _conn("words_gin_build")                             # 2. the GIN index built once after the load
    c.execute(f"CREATE INDEX passages_words ON {SCHEMA}.passages USING gin (words)"); c.commit()
    out["gin_size"] = c.execute(f"SELECT pg_relation_size('{SCHEMA}.passages_words')").fetchone()[0]
    c.close()
    c = _conn("words_incremental")                           # 3. as many new documents again, the GIN kept up
    for k in range(0, len(docs), 200):
        for it, t in docs[k:k + 200]:
            I.write(c, Item(it.lane, "inc" + it.item_key, it.sha256, it.kind), t, "s0 1", SCHEMA)
        c.commit()
    c.close()
    with _conn("read") as c:
        keys = c.execute(f"SELECT p.doc_id, p.n FROM {SCHEMA}.passages p JOIN {SCHEMA}.documents d USING (doc_id) "
                         f"WHERE d.item_key LIKE 'doc%%' ORDER BY 1, 2").fetchall()
        out["passages"], out["documents"] = len(keys), len(docs)
    rnd = random.Random(1)
    for phase, table, make in (
            ("vectors_float4", "vec_f4", lambda: [rnd.uniform(-1, 1) for _ in range(1024)]),
            ("vectors_half_bytea", "vec_half", lambda: struct.pack("<1024e", *[rnd.uniform(-1, 1) for _ in range(1024)])),
            ("vectors_float4_raw", "vec_f4_raw", lambda: [rnd.uniform(-1, 1) for _ in range(1024)])):
        c = _conn(phase)
        for k in range(0, len(keys), 500):
            rows = [(d, n, make()) for d, n in keys[k:k + 500]]
            with c.cursor() as cur:
                cur.executemany(f"INSERT INTO {SCHEMA}.{table} VALUES (%s, %s, %s)", rows)
            c.commit()
        c.close()
    with _conn("teardown") as c:
        c.execute(f"ANALYZE {SCHEMA}.passages, {SCHEMA}.documents, {SCHEMA}.vec_f4, {SCHEMA}.vec_half, {SCHEMA}.vec_f4_raw")
        out["sizes"] = sizes(c)
        c.execute(f"DROP SCHEMA {SCHEMA} CASCADE")
    run_id = BASE["run"]
    wal = {}
    if os.path.exists(ledger):
        for line in open(ledger, encoding="utf-8"):
            r = json.loads(line)
            if r.get("job") == os.environ["QV4_JOB"] and (r.get("run_id") or "").split(":")[0] == run_id:
                wal[(r.get("run_id") or "").split(":", 1)[-1]] = wal.get((r.get("run_id") or "").split(":", 1)[-1], 0) + r["wal_bytes"]
    out["wal_bytes"] = wal
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--passages", type=int, default=10000)
    a = ap.parse_args(argv)
    ledger = os.environ.get("QV4_WAL_LEDGER")
    if not ledger:
        print("set QV4_WAL_LEDGER to a scratch file", file=sys.stderr)
        return 2
    BASE["run"] = os.environ.get("QV4_RUN_ID") or "s0"
    print(json.dumps(run(a.passages, ledger), default=str, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
