"""The news lane's search proof (track S2, 6 December 2026; docs/contracts/search.md): the lane's own tables.sql and
publish.sql made in a scratch schema of the SAMPLE database, a sample of read articles copied in from the live
database through the READ login (the articles the subjects pass tagged with the three judged subjects, and a spread
of the rest), `pub.news_search_text` indexed by `support.search.index.run` into a scratch search schema, and the
words leg asked the judged subjects. Nothing is written to the live database; no model is called; the readings
store is not read. Nothing prints an article's text: counts, keys' citations checked, and at most three
address-safe snippets of 320 characters (support.search.snippet).

    python -m registers.news.searchproof [--keep] [--per-subject N] [--spread N]

    render(sql, schema)         a lane SQL file with news, news_private and pub moved into scratch schemas
    make(conn, schema)          tables.sql and publish.sql there
    fill(conn, live, schema)    the sample: subject-tagged and spread articles, copied by key (never printed)
    adapter(schema)             the lane's declaration (support/search/lanes/news.toml), pointed at the scratch view
    prove(conn, schema, ...)    index, query, read back; returns the counts
"""
from __future__ import annotations

import argparse
import dataclasses
import os
import re
import sys
import time

from support.search import index as I
from support.search import query as Q
from support.search import registry, snippet
from support.search.adapter import ViewAdapter

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = "scratch_s2_news"
#: the judged subjects (workplan S5) and the subjects pass's tags that stand for each in the sample
SUBJECTS = {"mussel farming": r"mussel farm", "salmon farming": r"salmon farm", "Fisheries Act": r"fisheries act"}


def render(sql: str, schema: str) -> str:
    """`news_private` -> <schema>_private, `news` -> <schema>, `pub` -> <schema> (the views)."""
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,40}", schema):
        raise ValueError(f"not a scratch schema name: {schema!r}")
    sql = re.sub(r"(?<![\w.])news_private\b", f"{schema}_private", sql)
    sql = re.sub(r"(?<![\w.])news\.(?=[a-z])", f"{schema}.", sql)
    sql = re.sub(r"(?<![\w.])pub\.(?=[a-z])", f"{schema}.", sql)
    return re.sub(r"SCHEMA IF NOT EXISTS news;", f"SCHEMA IF NOT EXISTS {schema};", sql)


def make(conn, schema: str = SCHEMA) -> None:
    for name in ("tables.sql", "publish.sql"):
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            conn.execute(render(f.read(), schema))


def drop(conn, schema: str = SCHEMA) -> None:
    for s in (f"{schema}_search", schema, f"{schema}_private"):
        conn.execute(f"DROP SCHEMA IF EXISTS {s} CASCADE")


def sample_keys(live, per_subject: int = 300, spread: int = 500) -> dict:
    """{label: [url_key]}: per judged subject the articles the subjects pass tagged with it (pub.news_subjects), and a
    spread of the read articles (one in `spread` by a hash of the key)."""
    out = {}
    for label, rx in SUBJECTS.items():
        out[label] = [k for (k,) in live.execute(
            "SELECT DISTINCT url_key FROM pub.news_subjects WHERE subject ~* %s ORDER BY 1 LIMIT %s",
            (rx, per_subject)).fetchall()]
    out["spread"] = [k for (k,) in live.execute(
        "SELECT url_key FROM pub.news_read WHERE outcome IN ('read', 'replayed') AND abs(hashtext(url_key)) %% %s = 0",
        (spread,)).fetchall()]
    return out


def fill(conn, live, schema: str = SCHEMA, keys: list = ()) -> int:
    """The articles named, copied from the live read views into <schema>_private.articles in batches, row to row
    (nothing passes through the caller). `text_changed_at` takes the read time, so the cursor walks real times."""
    n, keys = 0, sorted(set(keys))
    for i in range(0, len(keys), 200):
        rows = live.execute(
            "SELECT t.url_key, r.url, t.host, t.title, r.author, r.published_at, t.text, t.read_at "
            "FROM pub.news_read_text t JOIN pub.news_read r USING (url_key) WHERE t.url_key = ANY(%s)",
            (keys[i:i + 200],)).fetchall()
        with conn.cursor() as cur:
            cur.executemany(
                f"INSERT INTO {schema}_private.articles (url_key, url, host, title, author, published_at, text, chars, "
                f"source, held_by, text_changed_at) VALUES (%s, %s, %s, %s, %s, %s, %s, length(%s), 'provider', "
                f"ARRAY['provider'], %s) ON CONFLICT (url_key) DO NOTHING",
                [(k, u, h, t, a, p, x, x, r) for k, u, h, t, a, p, x, r in rows])
        n += len(rows)
    conn.commit()
    return n


def adapter(schema: str = SCHEMA) -> ViewAdapter:
    """The lane's declaration as built, read from the scratch view in place of pub.news_search_text."""
    src = registry.sources()["news"]
    ad = ViewAdapter(src)
    ad.source = dataclasses.replace(src, view=f"{schema}.news_search_text")
    return ad


def prove(conn, schema: str = SCHEMA, tagged: dict = None, hold: str = None, snippets: int = 3) -> dict:
    """Index the scratch view, ask the words leg each judged subject, read each hit back by its key. `hold`: one
    url_key to hold back (load.held), proving a held article is never indexed. Returns counts; prints nothing."""
    from registers.news import load
    out = {}
    if hold:
        out["held"] = load.held(conn, f"SELECT url_key, 'held by the proof' FROM {schema}_private.articles "
                                      f"WHERE url_key = '{hold.replace(chr(39), chr(39) * 2)}'", f"{schema}_private")
        conn.commit()
    search = f"{schema}_search"
    conn.execute(f"DROP SCHEMA IF EXISTS {search} CASCADE")
    conn.execute(f"CREATE SCHEMA {search}")
    I.apply(conn, search)
    conn.commit()
    ad = adapter(schema)
    out["view"] = dict(zip(("rows", "avg_chars", "held"), conn.execute(
        f"SELECT count(*), avg(length(text))::int, count(*) FILTER (WHERE state = 'held') "
        f"FROM {schema}.news_search_text").fetchone()))
    t0 = time.monotonic()
    out["run"] = I.run(conn, ad, search)
    out["run_seconds"] = round(time.monotonic() - t0, 2)
    out["again"] = I.run(conn, ad, search)                   # the cursor is past every row: nothing to do
    out["store"] = dict(zip(("documents", "current", "held", "failed", "passages"), conn.execute(
        f"SELECT count(*), count(*) FILTER (WHERE state = 'current'), count(*) FILTER (WHERE state = 'held'), "
        f"count(*) FILTER (WHERE state = 'failed'), (SELECT count(*) FROM {search}.passages) "
        f"FROM {search}.documents").fetchone()))
    shown, out["subjects"] = [], {}
    for label in SUBJECTS:
        res = Q.search(conn, Q.Query(label, lanes=("news",), limit=1000, per_leg=1000), search)
        hits = res["hits"]
        keys = {h["item_key"] for h in hits}
        tag = set((tagged or {}).get(label) or ())
        # every hit read back by its key: the cited passage holds a word of the question, the hash is the view's
        texts = ad.texts(conn, [_item(h) for h in hits])
        bad = []
        words = [w.lower()[:5] for w in re.findall(r"\w+", label)]
        for h in hits:
            t = texts.get(h["item_key"])
            cited = t.text[h["char_start"]:h["char_end"]].lower() if t else ""
            if not t or not any(w in cited for w in words):
                bad.append(h["item_key"])
        doc = dict(conn.execute(f"SELECT url_key, document FROM {schema}.news_search_text WHERE url_key = ANY(%s)",
                                ([h["item_key"] for h in hits],)).fetchall())
        bad += [h["item_key"] for h in hits if doc.get(h["item_key"]) != h["sha256"]]
        out["subjects"][label] = {"hits": len(hits), "tagged": len(tag), "tagged_found": len(tag & keys),
                                  "citations_unresolved": len(bad), "legs": res["legs"]}
        if hits and len(shown) < snippets:
            h = hits[0]
            t = texts[h["item_key"]].text
            shown.append((label, h["doc_date"], snippet.window(t, h["char_start"], h["char_end"], label)))
    if hold:
        out["held_hit"] = conn.execute(
            f"SELECT count(*) FROM {search}.passages p JOIN {search}.documents d USING (doc_id) "
            f"WHERE d.item_key = %s", (hold,)).fetchone()[0]
    out["snippets"] = shown
    return out


def _item(h):
    from support.search.adapter import Item
    return Item("news", h["item_key"], h["sha256"], h["kind"], h["reading_key"], h["doc_date"])


def main(argv=None) -> int:
    from support import db
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--keep", action="store_true", help="keep the scratch schemas after")
    ap.add_argument("--per-subject", type=int, default=300)
    ap.add_argument("--spread", type=int, default=500)
    a = ap.parse_args(argv)
    with db.connect(db.READ_KEY, db.LIVE) as live, db.connect(db.OWNER_KEY, "querynz_v4_sample") as conn:
        live.execute("SET statement_timeout = '600s'")
        tagged = sample_keys(live, a.per_subject, a.spread)
        drop(conn)
        make(conn)
        conn.commit()
        n = fill(conn, live, SCHEMA, [k for ks in tagged.values() for k in ks])
        print("sample articles:", n, {k: len(v) for k, v in tagged.items()}, flush=True)
        try:
            out = prove(conn, SCHEMA, tagged, hold=tagged["spread"][0] if tagged["spread"] else None)
            for k, v in out.items():
                if k != "snippets":
                    print(f"{k}: {v}")
            for label, day, text in out["snippets"]:
                print(f"snippet [{label}, {day}]: {text}")
        finally:
            if not a.keep:
                conn.rollback()
                drop(conn)
                conn.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
