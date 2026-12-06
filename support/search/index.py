"""The search store's tables and rows (contract: docs/contracts/search.md, "Refresh").

    apply(conn, schema)           tables.sql, in `search` or a scratch schema of the sample database
    apply_vectors(conn, schema)   vectors.sql, only where the extension exists in schema ext; False otherwise
    action(row, item, text_sha)   what one item needs: insert | refresh | same | withdraw | hold
    write(conn, item, text, ...)  the document row and its passages (word index and offsets), vectors owed
    mark(conn, item, state)       withdrawn or held: the row kept, its passages (and vectors) removed
    run(conn, adapter, ...)       one lane from its cursor, in batches, committing each

Never create_tables on the live database from a session (support.db refuses the owner login there): the live tables
are made by S1 through the integrator."""
from __future__ import annotations

import hashlib
import os
import re

from support.search import passage
from support.search.adapter import Adapter, Item, Text

WORDS_CONFIG = "english"           # S1 may make search.english_nz (unaccent + english stemmer); a change re-indexes
RULE = f"{passage.RULE}/{WORDS_CONFIG}"
HERE = os.path.dirname(os.path.abspath(__file__))
_SCHEMA = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
_TOKEN = re.compile(r"(?<![\w.])search(?=\.|;|\s+IS\b)")


def sql(name: str, schema: str = "search") -> str:
    if not _SCHEMA.match(schema):
        raise ValueError(f"not a schema name: {schema!r}")
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        text = f.read()
    return text if schema == "search" else _TOKEN.sub(schema, text)


def apply(conn, schema: str = "search") -> None:
    conn.execute(sql("tables.sql", schema))


def have_pgvector(conn) -> bool:
    """The extension is created in this database, in schema `ext` (vectors.sql names its types there)."""
    return bool(conn.execute("SELECT 1 FROM pg_extension e JOIN pg_namespace n ON n.oid = e.extnamespace "
                             "WHERE e.extname = 'vector' AND n.nspname = 'ext'").fetchone())


def apply_vectors(conn, schema: str = "search") -> bool:
    if not have_pgvector(conn):
        return False
    conn.execute(sql("vectors.sql", schema))
    return True


def text_sha(text: str) -> str:
    return hashlib.sha256((text or "").encode("utf-8")).hexdigest()


def action(row: dict | None, item: Item, text_sha256: str | None, reader: str) -> str:
    """What `item` needs given its row (None when absent). `text_sha256` is None when the text was not read."""
    if item.state == "withdrawn":
        return "same" if row and row["state"] == "withdrawn" else ("withdraw" if row else "same")
    if item.state == "held":
        return "same" if row and row["state"] == "held" else "hold"
    if row is None:
        return "insert"
    if (row["state"] != "current" or row["rule"] != RULE or row["reader"] != reader or row["sha256"] != item.sha256
            or row["reading_key"] != item.reading_key or (text_sha256 and row["text_sha256"] != text_sha256)):
        return "refresh"
    return "same"


def _upsert_row(conn, schema: str, item: Item, reader: str, state: str, **cols) -> int:
    cols = {"sha256": item.sha256, "reading_key": item.reading_key, "kind": item.kind, "doc_date": item.doc_date,
            "state": state, "state_why": item.state_why, "rule": RULE, "reader": reader,
            "source_changed_at": item.changed_at, **cols}
    names = ", ".join(cols)
    sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in cols)
    return conn.execute(
        f"INSERT INTO {schema}.documents (lane, item_key, {names}) VALUES (%s, %s, {', '.join(['%s'] * len(cols))}) "
        f"ON CONFLICT (lane, item_key) DO UPDATE SET {sets}, indexed_at = now() RETURNING doc_id",
        (item.lane, item.item_key, *cols.values())).fetchone()[0]


def write(conn, item: Item, text: Text, reader: str, schema: str = "search") -> int:
    """The row and its passages, made again whole; vectors owed. Returns doc_id."""
    cuts = passage.cut(text.text, text.pages)
    doc_id = _upsert_row(conn, schema, item, reader, "current", text_sha256=text_sha(text.text), chars=len(text.text),
                         passages=len(cuts), vector_state="owed" if cuts else "none")
    conn.execute(f"DELETE FROM {schema}.passages WHERE doc_id = %s", (doc_id,))
    if cuts:
        conn.execute(
            f"INSERT INTO {schema}.passages (doc_id, n, page, char_start, char_end, words) "
            f"SELECT %s, u.n, u.pg, u.cs, u.ce, to_tsvector(%s::regconfig, u.t) "
            f"FROM unnest(%s::int[], %s::int[], %s::int[], %s::int[], %s::text[]) AS u(n, pg, cs, ce, t)",
            (doc_id, WORDS_CONFIG, [c.n for c in cuts], [c.page for c in cuts], [c.start for c in cuts],
             [c.end for c in cuts], [text.text[c.start:c.end] for c in cuts]))
    return doc_id


def mark(conn, item: Item, reader: str, schema: str = "search") -> int:
    """A withdrawn or held item: the row stays (so a backfill does not bring it back), its passages go."""
    doc_id = _upsert_row(conn, schema, item, reader, item.state, text_sha256=None, chars=None, passages=0,
                         vector_state="none")
    conn.execute(f"DELETE FROM {schema}.passages WHERE doc_id = %s", (doc_id,))
    return doc_id


def run(conn, adapter: Adapter, schema: str = "search", batch: int = 200, max_batches: int = None) -> dict:
    """One lane from its cursor; commits each batch so a stop loses at most one. Returns counts."""
    lane, reader = adapter.lane, adapter.reader
    cur = conn.execute(f"SELECT since, after_key, reader FROM {schema}.cursors WHERE lane = %s", (lane,)).fetchone()
    since, after = (cur[0], cur[1]) if cur and cur[2] == reader else (None, None)
    counts = {"insert": 0, "refresh": 0, "same": 0, "withdraw": 0, "hold": 0, "failed": 0, "batches": 0}
    while max_batches is None or counts["batches"] < max_batches:
        items = adapter.items(conn, since, after, batch)
        if not items:
            break
        rows = {r[0]: dict(zip(("item_key", "state", "rule", "reader", "sha256", "reading_key", "text_sha256"), r))
                for r in conn.execute(
                    f"SELECT item_key, state, rule, reader, sha256, reading_key, text_sha256 FROM {schema}.documents "
                    f"WHERE lane = %s AND item_key = ANY(%s)", (lane, [i.item_key for i in items])).fetchall()}
        # Read text only where the row cannot be judged without it: new, or the reading moved (fewest reads by key).
        need = [i for i in items if action(rows.get(i.item_key), i, None, reader) in ("insert", "refresh")]
        texts = adapter.texts(conn, need) if need else {}
        for it in items:
            t = texts.get(it.item_key)
            act = action(rows.get(it.item_key), it, text_sha(t.text) if t else None, reader)
            if act in ("insert", "refresh") and t is None:
                _upsert_row(conn, schema, it, reader, "failed", state_why="no text read by its key", passages=0,
                            vector_state="none")
                act = "failed"
            elif act in ("insert", "refresh"):
                write(conn, it, t, reader, schema)
            elif act in ("withdraw", "hold"):
                mark(conn, it, reader, schema)
            counts[act] += 1
        since, after = items[-1].changed_at, items[-1].item_key
        conn.execute(f"INSERT INTO {schema}.cursors (lane, reader, since, after_key) VALUES (%s, %s, %s, %s) "
                     f"ON CONFLICT (lane) DO UPDATE SET reader = EXCLUDED.reader, since = EXCLUDED.since, "
                     f"after_key = EXCLUDED.after_key, updated_at = now()", (lane, reader, since, after))
        conn.commit()
        counts["batches"] += 1
        if len(items) < batch:
            break
    return counts
