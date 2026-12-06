"""The hybrid query (contract: docs/contracts/search.md, "The query").

Two legs, each a ranked list of passages: words (PostgreSQL full text, ts_rank_cd over the passages' word index) and
meaning (cosine distance over the passages' vectors, once pgvector and the vectors exist). Each leg is collapsed to
documents by its best passage, and the documents are fused by reciprocal rank fusion: a document's score is the sum,
over the legs that found it, of weight / (K + rank), rank from 1 (Cormack, Clarke and Buettcher 2009; K = 60). A
local scoring model reorders the fused head later (track S4); nothing here calls a model: the query's vector is made
by the caller (one query embeds on the processor) and passed in.

    rrf(legs, k, weights, limit)       pure: {leg: [key, ...] best first} -> [Fused]
    collapse(rows)                      pure: passage rows best first -> each document once, at its best passage
    refused(q)                          why a question is refused (an address-shaped one: hard limit 15), or None
    search(conn, Query, schema)         both legs, fused, each hit with its citation

The board alone calls this (hard limit 13)."""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field

from support.search import snippet
from support.search.index import WORDS_CONFIG

K = 60
PER_LEG = 200
LEGS = ("words", "meaning")


@dataclass(frozen=True)
class Fused:
    key: object
    score: float
    ranks: dict                       # leg -> rank from 1, for the legs that found it


def rrf(legs: dict, k: int = K, weights: dict = None, limit: int = None) -> list:
    """Reciprocal rank fusion. A key listed twice in one leg counts at its first (best) place. Ties are broken by
    the number of legs that found the key, then its best single rank, then the order the legs were given in."""
    if k < 0:
        raise ValueError("k is not negative")
    weights = weights or {}
    score, ranks, first_seen = {}, {}, {}
    for li, (leg, keys) in enumerate(legs.items()):
        w = weights.get(leg, 1.0)
        seen = set()
        for pos, key in enumerate(keys):
            if key in seen:
                continue
            seen.add(key)
            rank = len(seen)
            score[key] = score.get(key, 0.0) + w / (k + rank)
            ranks.setdefault(key, {})[leg] = rank
            first_seen.setdefault(key, (li, pos))
    out = [Fused(key, score[key], ranks[key]) for key in score]
    out.sort(key=lambda f: (-f.score, -len(f.ranks), min(f.ranks.values()), first_seen[f.key]))
    return out[:limit] if limit else out


def collapse(rows) -> list:
    """Passage rows (doc_id, n, ...) best first -> one row a document, at its best passage, best first."""
    seen, out = set(), []
    for r in rows:
        if r[0] not in seen:
            seen.add(r[0])
            out.append(r)
    return out


def refused(q: str) -> str | None:
    if snippet.address_shaped(q or ""):
        return "an address-shaped question is not searched (hard limit 15: no product finds who lives at an address)"
    if not (q or "").strip():
        return "an empty question"
    return None


@dataclass(frozen=True)
class Query:
    q: str                                    # the question, in web-search syntax ("quoted phrase", or, -not)
    also: tuple = ()                          # other words a watched subject carries (Arthur adds them), each OR-ed
    lanes: tuple = ()
    kinds: tuple = ()
    date_from: dt.date | None = None
    date_to: dt.date | None = None
    vector: tuple | None = None               # the question's embedding, made by the caller; None: words alone
    model_id: int | None = None               # the model that made it (search.models)
    limit: int = 50
    per_leg: int = PER_LEG
    weights: dict = field(default_factory=dict)


def _filters(query: Query, alias: str = "d") -> tuple:
    where, args = [f"{alias}.state = 'current'"], []
    if query.lanes:
        where.append(f"{alias}.lane = ANY(%s)"); args.append(list(query.lanes))
    if query.kinds:
        where.append(f"{alias}.kind = ANY(%s)"); args.append(list(query.kinds))
    if query.date_from:
        where.append(f"{alias}.doc_date >= %s"); args.append(query.date_from)
    if query.date_to:
        where.append(f"{alias}.doc_date <= %s"); args.append(query.date_to)
    return " AND ".join(where), args


def tsquery_sql(query: Query) -> tuple:
    parts = ["websearch_to_tsquery(%s::regconfig, %s)"] * (1 + len(query.also))
    args = []
    for t in (query.q, *query.also):
        args += [WORDS_CONFIG, t]
    return "(" + " || ".join(parts) + ")", args


def words_sql(query: Query, schema: str = "search") -> tuple:
    tsq, targs = tsquery_sql(query)
    where, wargs = _filters(query)
    return (f"SELECT p.doc_id, p.n, ts_rank_cd(p.words, q.q, 32) AS score FROM {schema}.passages p "
            f"JOIN {schema}.documents d USING (doc_id), (SELECT {tsq} AS q) AS q "
            f"WHERE p.words @@ q.q AND {where} ORDER BY score DESC, p.doc_id, p.n LIMIT %s",
            targs + wargs + [query.per_leg])


def meaning_sql(query: Query, schema: str = "search") -> tuple:
    where, wargs = _filters(query)
    return (f"SELECT v.doc_id, v.n, v.embedding OPERATOR(ext.<=>) %s::ext.halfvec AS distance FROM {schema}.vectors v "
            f"JOIN {schema}.documents d USING (doc_id) WHERE v.model_id = %s AND {where} "
            f"ORDER BY distance, v.doc_id, v.n LIMIT %s",
            ["[" + ",".join(f"{x:.6g}" for x in query.vector) + "]", query.model_id] + wargs + [query.per_leg])


def search(conn, query: Query, schema: str = "search") -> dict:
    """{"hits": [...], "legs": [...], "refused": reason or None}. Each hit cites its document and passage:
    lane, item_key, sha256, reading_key, kind, doc_date, page, char_start, char_end; and its score and ranks."""
    why = refused(query.q)
    if why:
        return {"hits": [], "legs": [], "refused": why}
    legs, best = {}, {}
    sql, args = words_sql(query, schema)
    rows = collapse(conn.execute(sql, args).fetchall())
    legs["words"] = [r[0] for r in rows]
    for r in rows:
        best.setdefault(r[0], {})["words"] = r[1]
    has_vectors = conn.execute("SELECT to_regclass(%s)", (f"{schema}.vectors",)).fetchone()[0] is not None
    if query.vector is not None and query.model_id is not None and has_vectors:
        sql, args = meaning_sql(query, schema)
        rows = collapse(conn.execute(sql, args).fetchall())
        legs["meaning"] = [r[0] for r in rows]
        for r in rows:
            best.setdefault(r[0], {})["meaning"] = r[1]
    fused = rrf(legs, weights=query.weights, limit=query.limit)
    if not fused:
        return {"hits": [], "legs": list(legs), "refused": None}
    ids = [f.key for f in fused]
    docs = {r[0]: r for r in conn.execute(
        f"SELECT doc_id, lane, item_key, sha256, reading_key, kind, doc_date FROM {schema}.documents "
        f"WHERE doc_id = ANY(%s)", (ids,)).fetchall()}
    cite = {}
    for f in fused:                       # the passage cited: the best passage of the leg that ranked it highest
        leg = min(f.ranks, key=lambda lg: (f.ranks[lg], LEGS.index(lg)))
        cite[f.key] = best[f.key][leg]
    pas = {(r[0], r[1]): r for r in conn.execute(
        f"SELECT doc_id, n, page, char_start, char_end FROM {schema}.passages "
        f"WHERE (doc_id, n) IN (SELECT * FROM unnest(%s::bigint[], %s::int[]))",
        ([k for k in cite], [cite[k] for k in cite])).fetchall()}
    hits = []
    for f in fused:
        d, p = docs[f.key], pas.get((f.key, cite[f.key]))
        hits.append({"doc_id": f.key, "lane": d[1], "item_key": d[2], "sha256": d[3], "reading_key": d[4],
                     "kind": d[5], "doc_date": d[6], "n": cite[f.key], "page": p[2] if p else None,
                     "char_start": p[3] if p else None, "char_end": p[4] if p else None,
                     "score": f.score, "ranks": f.ranks})
    return {"hits": hits, "legs": list(legs), "refused": None}
