"""The ingest MCP as a source of the estate (rulings 94, 96).

`query-nz-ingest` (on Arthur's provider's box, reached through the tunnel
unit `qv4-mcp-tunnel`) serves corpora of beehive.govt.nz and parliament.nz
records, captured and read on that box, outside the estate. There is no
push: `corpora` reports each corpus's `ingest_cursor` (its record count;
records are appended in a stable arrival order) and `records` pages from
any cursor. So a pull polls `corpora` and takes `records` from the cursor
it stored last, 200 a page, one request at a time.

Every record lands whole as a captured document through the landing
wrapper: its bytes are the record's JSON, keys sorted, no spaces, UTF-8,
without `seq` (the record's stable number in the MCP's arrival order, with
holes where records were withdrawn; the server's bookkeeping and not the
record: an unchanged record that arrives
again is the same document). Source `query-nz`; names `<corpus>/<id>` and
the record's `url` where it has one. A record the MCP later serves changed
has other bytes, so it lands as a second document under the same names,
never over the first (one frozen reading each). `arrivals` keeps each
record's `seq`, hash and `landed_at`; a lane takes as a record's current
version the one the pull saw last (by `landed_at`), never the highest `seq`
(before 15 November 2026 a removal renumbered the records after it, so an old
arrival row can sit at a seq another record now holds).

The cursor advances only after its page is landed, in the same transaction
as the page's arrival rows and catch lines. A record that cannot be landed
(no `id`, or a landing that failed twice) is a catch line and the cursor
passes it; `--retry-caught` asks for each such record again by its place.
The MCP changes records in place (re-processing moves `updated_at`), where
a cursor never looks: after the cursor, the pull follows the MCP's own
change feed `changes` from the newest stamp it has read to the end, and
each changed record lands as a second document. `--rewalk` (from 0, the
cursor unmoved) is the fallback if the feed is ever in doubt. A
page whose shape is not the MCP's (no `records`, a `seq` out of place) stops
the run and the cursor holds. A field the recorded shapes (`shapes.json`)
do not hold is landed (the bytes are whole) and logged in `drift`, and the
run is red until a register carries it.

The files (ruling 126). A record whose `capture` block carries a sha256 and
that names a content type points at a file the provider captured (today
the courts corpus: case pages, judgment PDFs, media releases). When such a
record lands, the pointer goes to `files` (state `waiting`). After the
records and change feeds of every corpus, the download step takes the
waiting pointers in order, one request at a time with the pull's pause,
inside what is left of the run's budget: a file whose hash the store
already holds is landed again from disk under the record's url and never
fetched (the tool is metered per call); the rest are asked for with the
`download` tool, format `raw` (never the text resource: the text is ours to
read from the bytes, one reading per document), and the bytes are refused
when their sha256 is not the record's (a catch line, stage `file`). A file
lands by hash, named by the record's `url`, source `query-nz`, with the
record's content type and the capture's fetch time. A run that stops on
its budget leaves the rest waiting for the next night.

By seq (6 December 2026; the provider's `after_seq`, live 5 December, hermes-after-seq-live@2026-12-05). Where
`corpora` reports a corpus's `max_seq`, the pull resumes from the last seq it took (`cursors.after_seq`), not from
its count of places: the provider deletes a record's bytes 14 days after our receipt, a deletion compacts the places
but never moves a seq, so a pull by place would pass over new records. The first pull by seq starts from the seq of
the record at the place before the cursor (or the highest seq taken, if lower; a re-delivered window lands as held).
Complete when the last seq taken is `max_seq`; a count that fell is then no fault. The cursor of places is still
counted beside it, and a re-walk still walks by place.

A corpus with a job of its own (OWN_JOB; 6 December 2026, council-meetings on both boxes' second disks) is passed by
unless `--corpus` names it, and its job takes a lock of its own (`--lock`), so it runs beside the main pull. Its
documents land in its own root (support.docstore.landing CORPUS_ROOTS, `corpus_root`), and `--floor-gb` stops the run
cleanly and red, before a page or a file, when that root has too little free or is not there (`floor_guard`).

    pull(conn, client, corpus)            one corpus, from its stored cursor
    pull_by_seq(conn, client, corpus)     one corpus, from the last seq taken to max_seq
    pull_all(conn, client)                every corpus `corpora` names, then each one's change feed, then the files
    follow_changes(conn, client, corpus)  the MCP's `changes` from the stamp followed last
    download_files(conn, client, corpus)  the waiting file pointers of one corpus, fetched and landed
    python -m support.mcpsource [--database D] [--schema S] [--corpus C …]

Tests: support/mcpsource/tests/ (a fake server; the live shape, slow).
"""
import base64
import datetime as dt
import hashlib
import json
import os
import re
import time

from support.mcpsource.client import Client, McpError  # noqa: F401  (re-exported)

SOURCE = "query-nz"
SCHEMA = "mcpsource"
JOB = "qv4-mcp-pull"
PAGE = 200
RETRY_WINDOW = PAGE      # places below a caught record's seq a retry looks for it in (one hole per withdrawn record)
PAUSE_S = 1.0
HERE = os.path.dirname(os.path.abspath(__file__))
LOCK_KEY = 0x6D6370                                   # 'mcp': one pull at a time per database
_TYPES = {str: "str", int: "int", float: "float", bool: "bool", type(None): "null", list: "list", dict: "dict"}


class ShapeError(Exception):
    """A page that is not the MCP's shape: the run stops, the cursor holds."""


def record_bytes(record: dict) -> bytes:
    """The document: the record's JSON, keys sorted, no spaces, without `seq`."""
    body = {k: v for k, v in record.items() if k != "seq"}
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def record_name(corpus: str, record_id: str) -> str:
    return f"{corpus}/{record_id}"


_SHA = re.compile(r"^[0-9a-f]{64}$")


def record_url(record: dict):
    """The record's page address: its `url`, else its capture block's, else the first of its `urls` (the shape of the
    estate-* corpora, the sources handed over on 5 November 2026: `urls: [{url, via}]`); None where it has none."""
    for u in (record.get("url"), (record.get("capture") or {}).get("url") if isinstance(record.get("capture"), dict) else None):
        if isinstance(u, str) and u.startswith(("http://", "https://")):
            return u
    for x in record.get("urls") or []:
        u = x.get("url") if isinstance(x, dict) else x
        if isinstance(u, str) and u.startswith(("http://", "https://")):
            return u
    return None


#: a news article's capture names no content type; its pointer waits with this one, and the download's answer
#: (`meta.content_type`) replaces it when the file lands
UNTYPED = "application/octet-stream"
# the record kinds that name no content type but point at a file the estate keeps: estate-news articles; the
# raw comment threads (estate-comments) and Substack post, comment and archive JSON (estate-substack), whole
UNTYPED_KINDS = ("article", "comment_capture", "substack_post", "substack_comments", "substack_archive")


def file_pointer(record: dict):
    """(url, content_type, sha256, bytes) for the file a record points at:
    a `capture` block with a sha256, a content type (the record's or the
    block's) and an http(s) `url`; None where the record points at none."""
    cap = record.get("capture")
    if not isinstance(cap, dict):
        return None
    sha = cap.get("sha256")
    ctype = record.get("content_type") or cap.get("content_type")
    if not ctype and record.get("kind") in UNTYPED_KINDS:
        ctype = UNTYPED          # these name no type: the download's own answer names it (17 and 24 November 2026)
    url = record_url(record)
    if not (isinstance(sha, str) and _SHA.match(sha) and isinstance(ctype, str) and ctype.strip()
            and isinstance(url, str) and url.startswith(("http://", "https://"))):
        return None
    size = cap.get("bytes", record.get("bytes"))
    return url, ctype.strip(), sha, size if isinstance(size, int) else None


def shapes(path: str = None) -> dict:
    with open(path or os.path.join(HERE, "shapes.json"), encoding="utf-8") as f:
        return json.load(f)


def drift_of(record: dict, shape: dict) -> list:
    """[(field, type)] the recorded shape does not hold: a new field, or a
    type other than null it was not seen with; a list's items field by
    field (`quotes.speaker`), and a block's fields too (`capture.status`). A field a record lacks is not drift: the
    MCP's older records carry fewer fields. A block the shape names `open` (`"open": {"page_fields": ["str"]}`) has
    open-ended keys: a key its `items` do not list is no drift while its value is of a type `open` records (the gets
    pages' "Regions: <the regions> Exemption Reason" labels); a top-level field is never open."""
    out = []
    shape = shape or {}
    fields, items, opens = shape.get("fields", {}), shape.get("items", {}), shape.get("open", {})
    for k, v in record.items():
        t = _TYPES.get(type(v), type(v).__name__)
        if k not in fields or (t != "null" and t not in fields[k]):
            out.append((k, t))
        if isinstance(v, (list, dict)):
            for x in (v if isinstance(v, list) else [v]):
                subs = x.items() if isinstance(x, dict) else (("*", x),)
                for kk, vv in subs:
                    tt = _TYPES.get(type(vv), type(vv).__name__)
                    known = items.get(k, {}).get(kk)
                    if known is None and isinstance(x, dict):
                        known = opens.get(k)
                    if known is None or (tt != "null" and tt not in known):
                        out.append((f"{k}.{kk}", tt))
    return sorted(set(out))


def check_page(page, corpus: str, cursor: int) -> list:
    """The page's records, or ShapeError: the MCP's page carries `records`
    and `next_cursor`, starts where it was asked, and numbers its records
    upward. A record's `seq` is its stable arrival number, never reused, and
    a withdrawal leaves a hole; the cursor counts places in the feed, so a
    record's seq is never below its place (the provider, 25 November 2026,
    estate-councillor-interests-seq@2026-11-26: "seq is now a stable number
    with holes by design, cursor counts positions")."""
    if not isinstance(page, dict) or not isinstance(page.get("records"), list) or "next_cursor" not in page:
        raise ShapeError(f"{corpus}: the page at {cursor} is not the MCP's shape: "
                         f"{sorted(page) if isinstance(page, dict) else type(page).__name__}")
    recs = page["records"]
    if page.get("cursor", cursor) != cursor:
        raise ShapeError(f"{corpus}: asked for {cursor}, the page starts at {page.get('cursor')}")
    if page["next_cursor"] != cursor + len(recs):
        raise ShapeError(f"{corpus}: {len(recs)} records from {cursor} but next_cursor {page['next_cursor']}")
    last = None
    for i, r in enumerate(recs):
        seq = r.get("seq") if isinstance(r, dict) else None
        if not isinstance(seq, int) or isinstance(seq, bool) or seq < cursor + i or (last is not None and seq <= last):
            raise ShapeError(f"{corpus}: record {i} of the page at {cursor} has seq "
                             f"{seq if isinstance(r, dict) else type(r).__name__}, not above {last if last is not None else cursor + i - 1} "
                             f"and at least its place {cursor + i}")
        last = seq
    return recs


def check_seq_page(page, corpus: str, after: int) -> list:
    """The page's records, or ShapeError: a page asked by `after_seq` (live 5 December 2026) carries `records`,
    `next_after_seq` and `max_seq`; its records' seqs are above `after` and rise; `next_after_seq` is the last seq
    served, or `max_seq` when no live record remains above it (a withdrawn run at the top cannot leave the walk
    short); never below `after`, never above `max_seq`."""
    if not isinstance(page, dict) or not isinstance(page.get("records"), list) \
            or not isinstance(page.get("next_after_seq"), int) or not isinstance(page.get("max_seq"), int):
        raise ShapeError(f"{corpus}: the page after seq {after} is not the MCP's shape: "
                         f"{sorted(page) if isinstance(page, dict) else type(page).__name__}")
    recs, last = page["records"], after
    for i, r in enumerate(recs):
        seq = r.get("seq") if isinstance(r, dict) else None
        if not isinstance(seq, int) or isinstance(seq, bool) or seq <= last:
            raise ShapeError(f"{corpus}: record {i} of the page after seq {after} has seq "
                             f"{seq if isinstance(r, dict) else type(r).__name__}, not above {last}")
        last = seq
    nxt, top = page["next_after_seq"], page["max_seq"]
    if nxt < last or nxt > top or (recs and nxt not in (last, top)) or (not recs and nxt not in (after, top)):
        raise ShapeError(f"{corpus}: {len(recs)} records after seq {after} (last {last}) but next_after_seq {nxt}, "
                         f"max_seq {top}")
    return recs


class Tables:
    def __init__(self, conn, schema: str = SCHEMA, lock: str = None):
        # the pull's lock: one per schema, or per `lock` name (a corpus with a job of its own takes its own, so it runs
        # beside the main pull; the two never take the same corpus, OWN_JOB)
        self.conn, self.schema = conn, schema
        self.lock = schema if not lock else f"{schema}/{lock}"

    def t(self, name: str) -> str:
        return f"{self.schema}.{name}"

    def create(self) -> None:
        with open(os.path.join(HERE, "tables.sql"), encoding="utf-8") as f:
            # one pass: a schema whose own name holds `mcpsource_` (a session's scratch) is not replaced twice
            sql = re.sub(rf"\b{SCHEMA}(?=[._])", self.schema, f.read())
        with self.conn.transaction():
            self.conn.execute(f"CREATE SCHEMA IF NOT EXISTS {self.schema}")
            self.conn.execute(sql)

    def cursor_of(self, corpus: str) -> int:
        row = self.conn.execute(f"SELECT cursor FROM {self.t('cursors')} WHERE corpus = %s", (corpus,)).fetchone()
        return row[0] if row else 0

    def cursors(self) -> dict:
        return {r[0]: r[1] for r in self.conn.execute(f"SELECT corpus, cursor FROM {self.t('cursors')}")}

    def try_lock(self) -> bool:
        return self.conn.execute("SELECT pg_try_advisory_lock(%s, hashtext(%s))", (LOCK_KEY, self.lock)).fetchone()[0]

    def unlock(self) -> None:
        self.conn.execute("SELECT pg_advisory_unlock(%s, hashtext(%s))", (LOCK_KEY, self.lock))

    def changes_since(self, corpus: str):
        """The stamp the change feed was last followed to; with none yet, an
        hour before this corpus was first taken (UTC), so every record the
        MCP changed since the first pull began is asked for."""
        row = self.conn.execute(f"SELECT changes_since FROM {self.t('cursors')} WHERE corpus = %s", (corpus,)).fetchone()
        if row and row[0]:
            return row[0]
        first = self.conn.execute(f"SELECT min(landed_at) FROM {self.t('arrivals')} WHERE corpus = %s", (corpus,)).fetchone()
        if not first or first[0] is None:
            return None
        return (first[0] - dt.timedelta(hours=1)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def last_seq(self, corpus: str):
        """The highest seq taken of `corpus`, or None: every record at or below it has been taken (a new arrival
        always takes a number above every existing one)."""
        return self.conn.execute(f"SELECT max(seq) FROM {self.t('arrivals')} WHERE corpus = %s", (corpus,)).fetchone()[0]

    def after_seq_of(self, corpus: str):
        """The last seq taken by seq (the provider's resume point), or None before the first pull by seq."""
        row = self.conn.execute(f"SELECT after_seq FROM {self.t('cursors')} WHERE corpus = %s", (corpus,)).fetchone()
        return row[0] if row else None

    def seqs(self) -> dict:
        """{corpus: (after_seq, max_seq)} as the last pull by seq left them."""
        return {r[0]: (r[1], r[2]) for r in self.conn.execute(f"SELECT corpus, after_seq, max_seq FROM {self.t('cursors')}")}

    def rewalk_at(self, corpus: str) -> int:
        row = self.conn.execute(f"SELECT rewalk_at FROM {self.t('cursors')} WHERE corpus = %s", (corpus,)).fetchone()
        return row[0] if row and row[0] is not None else 0

    def set_rewalk_at(self, corpus: str, at) -> None:
        self.conn.execute(f"UPDATE {self.t('cursors')} SET rewalk_at = %s WHERE corpus = %s", (at, corpus))

    def set_changes_since(self, corpus: str, stamp: str) -> None:
        self.conn.execute(f"UPDATE {self.t('cursors')} SET changes_since = %s WHERE corpus = %s", (stamp, corpus))

    def commit_page(self, corpus: str, cursor: int, total, arrivals: list, catches: list, drift: dict,
                    move: bool = True, files: list = None, after_seq: int = None, max_seq: int = None) -> None:
        """The page's arrival rows, file pointers, catch lines and drift, and
        the cursor moved past it (unless `move` is false: a re-walk), in one
        transaction."""
        with self.conn.transaction():
            with self.conn.cursor() as cur:
                if arrivals:
                    cur.executemany(f"INSERT INTO {self.t('arrivals')} (corpus, seq, record_id, url, sha256, new) "
                                    "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (corpus, seq, sha256) DO NOTHING", arrivals)
                if files:
                    cur.executemany(f"INSERT INTO {self.t('files')} (corpus, seq, record_sha256, record_id, url, "
                                    "content_type, capture_sha256, bytes) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                                    "ON CONFLICT (corpus, seq, record_sha256) DO NOTHING", files)
                if catches:
                    cur.executemany(f"INSERT INTO {self.t('catch')} (corpus, seq, record_id, stage, reason) "
                                    "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (corpus, seq, stage) "
                                    "DO UPDATE SET reason = EXCLUDED.reason, at = now(), resolved_at = NULL", catches)
                for (field, t), (first, n) in sorted(drift.items()):
                    cur.execute(f"INSERT INTO {self.t('drift')} (corpus, field, type, first_seq, records) "
                                "VALUES (%s, %s, %s, %s, %s) ON CONFLICT (corpus, field, type) "
                                f"DO UPDATE SET records = {self.t('drift')}.records + EXCLUDED.records", (corpus, field, t, first, n))
            if not move:
                return
            self.conn.execute(f"INSERT INTO {self.t('cursors')} (corpus, cursor, source_total, updated_at) "
                              "VALUES (%s, %s, %s, now()) ON CONFLICT (corpus) DO UPDATE SET cursor = EXCLUDED.cursor, "
                              "source_total = EXCLUDED.source_total, updated_at = now()", (corpus, cursor, total))
            if after_seq is not None:
                self.conn.execute(f"UPDATE {self.t('cursors')} SET after_seq = %s, max_seq = %s WHERE corpus = %s",
                                  (after_seq, max_seq, corpus))


#: corpora a job of their own pulls (M4, 6 December 2026): the main pull, its re-walk and its change feeds pass them
#: by unless `--corpus` names them, so the council backfill (1.3 to 2.2 TB) never slows the six-hourly pull
OWN_JOB = {"council-meetings": "qv4-council-meetings-pull"}


FLOOR = "floor:"


def floor_guard(corpora, floor_gb: float, free_gb=None, root_of=None):
    """A `stop` for the pull: None while every named corpus's own root is on this box with at least `floor_gb` free;
    else the line saying why the run stops ("floor: ..."), checked before each page and each file. A corpus of the
    main root is not guarded here (its disk is the off-site copy's and the boxes check's)."""
    from support.docstore import landing
    free_gb = free_gb or landing.free_gb
    root_of = root_of or landing.root_for

    def stop():
        for c in corpora or ():
            try:
                root = root_of(c)
            except landing.RootAbsent as e:
                return f"{FLOOR} {e}"
            if root is None:
                continue
            gb = free_gb(root)
            if gb < floor_gb:
                return (f"{FLOOR} {root} has {gb:,.0f} GB free, under the {floor_gb:,.0f} GB floor: {c} stops here and "
                        "takes nothing more until space is made")
        return None
    return stop


def corpus_root(corpus: str, root: str = None):
    """The document root a corpus lands in: `root` when a caller names one (the tests' scratch store), else the
    corpus's own root on this box (support.docstore.landing.root_for; None, the main root, for most)."""
    if root is not None:
        return root
    from support.docstore.landing import root_for
    return root_for(corpus)


def land_record(conn, corpus: str, record: dict, fetched_at: str, root: str = None, land=None):
    """(sha256, new) for one record landed under its names (its bytes as served: an `id` stays its own type)."""
    if land is None:
        from support.docstore.landing import land
    root = corpus_root(corpus, root)
    data = record_bytes(record)
    ref, new = land(data, name=record_name(corpus, str(record["id"])), source=SOURCE, conn=conn, name_kind="file",
                    content_type="application/json", fetched_at=fetched_at, root=root)
    url = record.get("url")      # an estate-* record's page address names its file, never the record's JSON
    if isinstance(url, str) and url.startswith(("http://", "https://")):
        land(data, name=url, source=SOURCE, conn=conn, name_kind="url", content_type="application/json",
             fetched_at=fetched_at, root=root)
    return ref.sha256, new


def _land_page(conn, corpus: str, recs: list, shape: dict, root, land, log):
    at = dt.datetime.now().astimezone().isoformat(timespec="seconds")
    arrivals, catches, drift, n = [], [], {}, {"landed": 0, "held": 0, "caught": 0}
    files = []
    for r in recs:
        for d in drift_of(r, shape):
            first, k = drift.get(d, (r["seq"], 0))
            drift[d] = (first, k + 1)
        rid = r.get("id")
        if not isinstance(rid, (str, int)) or str(rid) == "":
            catches.append((corpus, r["seq"], None, "shape", f"no id: fields {sorted(r)[:12]}"))
            n["caught"] += 1
            continue
        rid = str(rid)
        why = None
        for attempt in (1, 2):                         # a failed landing is retried once, then caught
            try:
                sha, new = land_record(conn, corpus, r, at, root, land)
                break
            except Exception as exc:  # noqa: BLE001 — one record's failure is a catch line, not the night's end
                why = f"{type(exc).__name__}: {str(exc)[:300]}"
        else:
            catches.append((corpus, r["seq"], rid, "land", why))
            n["caught"] += 1
            if log:
                log(f"mcpsource: {corpus} seq {r['seq']}: not landed ({why[:120]})")
            continue
        url = record_url(r)
        arrivals.append((corpus, r["seq"], rid, url, sha, new))
        n["landed" if new else "held"] += 1
        fp = file_pointer(r)
        if fp:
            files.append((corpus, r["seq"], sha, rid, fp[0], fp[1], fp[2], fp[3]))
    return arrivals, catches, drift, n, files


def seq_start(conn, client, corpus: str, schema: str = SCHEMA, sleep=time.sleep, log=None) -> int:
    """Where the first pull by seq starts: -1 for a corpus never taken; else the seq of the record at the place before
    the cursor (asked once, by place, before any deletion can have moved the places), or the highest seq taken if that
    is lower: the lower start re-delivers a short window, which lands as held, and never skips one."""
    t = Tables(conn, schema)
    cursor = t.cursor_of(corpus)
    if cursor <= 0:
        return -1
    page = client.call_retrying("records", {"corpus": corpus, "cursor": cursor - 1, "limit": 1}, sleep=sleep, log=log)
    recs = check_page(page, corpus, cursor - 1)
    at = recs[0]["seq"] if recs else None
    taken = t.last_seq(corpus)
    known = [x for x in (at, taken) if x is not None]
    return min(known) if known else -1


def pull_by_seq(conn, client, corpus: str, schema: str = SCHEMA, limit: int = PAGE, pause_s: float = PAUSE_S,
                budget_s: float = None, max_pages: int = None, root: str = None, land=None, shape=None, log=None,
                sleep=time.sleep, stop=None) -> dict:
    """Take `corpus` by seq (the provider's `after_seq`, live 5 December 2026) from the last seq taken to `max_seq`
    (or the budget). The resume point is a seq, stable and never reused, so a withdrawal below it moves nothing and
    receipts (which let the provider delete) are safe; the cursor of places is still counted beside it. ShapeError or
    McpError leaves both at the last page landed."""
    t = Tables(conn, schema)
    shape = shape if shape is not None else shapes().get(corpus)
    after = t.after_seq_of(corpus)
    started = after is None
    if after is None:
        after = seq_start(conn, client, corpus, schema, sleep=sleep, log=log)
    cursor, t0 = t.cursor_of(corpus), time.monotonic()
    out = {"corpus": corpus, "from": cursor, "from_seq": after, "pages": 0, "landed": 0, "held": 0, "caught": 0,
           "drift": 0, "total": None, "stopped": "end", "rewalk": False, "by": "seq", "seq started": started}
    while True:
        if max_pages is not None and out["pages"] >= max_pages:
            out["stopped"] = "page limit"
            break
        if budget_s is not None and time.monotonic() - t0 > budget_s:
            out["stopped"] = "budget"
            break
        why = stop() if stop else None
        if why:                                   # a floor or a guard of the caller's: the run stops cleanly here
            out["stopped"] = why
            break
        page = client.call_retrying("records", {"corpus": corpus, "after_seq": after, "limit": limit,
                                                "include_text": True}, sleep=sleep, log=log)
        recs = check_seq_page(page, corpus, after)
        out["total"], out["max_seq"] = page.get("total"), page["max_seq"]
        arrivals, catches, drift, n, files = _land_page(conn, corpus, recs, shape, root, land, log) if recs \
            else ([], [], {}, {}, [])
        cursor += len(recs)
        after = page["next_after_seq"]
        t.commit_page(corpus, cursor, page.get("total"), arrivals, catches, drift, files=files,
                      after_seq=after, max_seq=page["max_seq"])
        out["pages"] += 1
        out["drift"] += sum(k for _, k in drift.values())
        for k, v in n.items():
            out[k] += v
        if not recs or after >= page["max_seq"]:
            break
        if pause_s:
            sleep(pause_s)
    out["to"], out["to_seq"] = cursor, after
    return out


def pull(conn, client, corpus: str, schema: str = SCHEMA, limit: int = PAGE, pause_s: float = PAUSE_S,
         budget_s: float = None, max_pages: int = None, root: str = None, land=None, shape=None, log=None,
         sleep=time.sleep, rewalk: bool = False, stop=None) -> dict:
    """Take `corpus` from its stored cursor to the end the MCP serves (or
    the budget). Returns the counts; ShapeError or McpError leaves the
    cursor at the last page landed.

    `rewalk`: walk again from 0 up to the stored cursor without moving it.
    The MCP may change a record in place (its `updated_at` moves), where a
    cursor never looks; a re-walk lands each changed record as a second
    document (an arrival row at the same `seq` with the new hash) and
    finds the rest already held."""
    t = Tables(conn, schema)
    shape = shape if shape is not None else shapes().get(corpus)
    upto = t.cursor_of(corpus) if rewalk else None
    cursor = start = t.rewalk_at(corpus) if rewalk else t.cursor_of(corpus)       # a re-walk resumes where it stopped
    t0 = time.monotonic()
    out = {"corpus": corpus, "from": start, "pages": 0, "landed": 0, "held": 0, "caught": 0, "drift": 0,
           "total": None, "stopped": "end", "rewalk": rewalk}
    while True:
        if max_pages is not None and out["pages"] >= max_pages:
            out["stopped"] = "page limit"
            break
        if budget_s is not None and time.monotonic() - t0 > budget_s:
            out["stopped"] = "budget"
            break
        why = stop() if stop else None
        if why:                                   # a floor or a guard of the caller's: the run stops cleanly here
            out["stopped"] = why
            break
        if upto is not None and cursor >= upto:
            break
        page = client.call_retrying("records", {"corpus": corpus, "cursor": cursor,
                                                "limit": limit if upto is None else min(limit, upto - cursor),
                                                "include_text": True}, sleep=sleep, log=log)
        recs = check_page(page, corpus, cursor)
        out["total"] = page.get("total")
        if not recs:
            break
        arrivals, catches, drift, n, files = _land_page(conn, corpus, recs, shape, root, land, log)
        cursor += len(recs)
        t.commit_page(corpus, cursor, page.get("total"), arrivals, catches, drift, move=not rewalk, files=files)
        if rewalk:
            t.set_rewalk_at(corpus, cursor)
        out["pages"] += 1
        out["drift"] += sum(k for _, k in drift.values())
        for k, v in n.items():
            out[k] += v
        if page.get("total") is not None and cursor >= page["total"]:
            break
        if pause_s:
            sleep(pause_s)
    if rewalk and out["stopped"] == "end":
        t.set_rewalk_at(corpus, None)                    # walked to the end: the next re-walk starts from 0
    if rewalk and out["total"] is not None and upto is not None and out["total"] < upto and out["stopped"] == "end":
        # the MCP removed records: every one it still serves was walked and landed or found held, so the cursor
        # comes back to its count and the next arrivals are taken from there
        t.commit_page(corpus, out["total"], out["total"], [], [], {}, move=True)
        out["cursor reset"] = f"{upto} to {out['total']}"
        cursor = out["total"]
    out["to"] = cursor
    return out


def check_changes_page(page, corpus: str, cursor: int) -> list:
    """A `changes` page: `records` and `next_cursor` from where it was
    asked; its records come in (updated_at, seq) order, each with its own
    `seq` and `updated_at`."""
    if not isinstance(page, dict) or not isinstance(page.get("records"), list) or "next_cursor" not in page:
        raise ShapeError(f"{corpus}: the change page at {cursor} is not the MCP's shape: "
                         f"{sorted(page) if isinstance(page, dict) else type(page).__name__}")
    recs = page["records"]
    if page["next_cursor"] != cursor + len(recs):
        raise ShapeError(f"{corpus}: {len(recs)} changes from {cursor} but next_cursor {page['next_cursor']}")
    for r in recs:
        if not isinstance(r, dict) or not isinstance(r.get("seq"), int) or not isinstance(r.get("updated_at"), str):
            raise ShapeError(f"{corpus}: a change without its seq and updated_at")
    return recs


def _earlier(stamp: str, seconds: int = 0) -> str:
    """`stamp`, or a moment earlier. Asked strictly after the newest stamp
    seen (0 s): on 27 October 203,464 diary records shared one second, and a
    margin re-served them all every night. A record changed later in that
    same second is the weekly re-walk's."""
    if not seconds:
        return stamp
    try:
        t = dt.datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    except ValueError:
        return stamp
    return (t - dt.timedelta(seconds=seconds)).astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def follow_changes(conn, client, corpus: str, schema: str = SCHEMA, limit: int = PAGE, pause_s: float = PAUSE_S,
                   root: str = None, land=None, shape=None, log=None, sleep=time.sleep, budget_s: float = None,
                   stop=None) -> dict:
    """The MCP's change feed for `corpus` from the stamp followed last: each
    record it serves lands (bytes it changed are a second document under
    the same names; the rest are found held) with an arrival row at its
    own `seq`. Only records already taken (`seq` at or below the highest
    taken; seq has holes, so the cursor, a count of places, is not the
    bound) are counted as changes; a fresh arrival is left to the cursor."""
    t = Tables(conn, schema)
    shape = shape if shape is not None else shapes().get(corpus)
    since, upto = t.changes_since(corpus), t.cursor_of(corpus)
    top = t.last_seq(corpus)
    out = {"since": since, "changes": 0, "changed": 0, "unchanged": 0, "caught": 0, "drift": 0, "pages": 0}
    if since is None:
        out["stopped"] = "nothing taken yet"
        return out
    newest, cursor, t0 = since, 0, time.monotonic()
    while True:
        if budget_s is not None and time.monotonic() - t0 > budget_s:
            out["stopped"] = "budget"
            break
        why = stop() if stop else None
        if why:                                   # a floor or a guard of the caller's: the run stops cleanly here
            out["stopped"] = why
            break
        page = client.call_retrying("changes", {"corpus": corpus, "since": _earlier(since), "cursor": cursor,
                                                "limit": limit, "include_text": True}, sleep=sleep, log=log)
        recs = check_changes_page(page, corpus, cursor)
        if not recs:
            out["stopped"] = "end"
            break
        cursor += len(recs)
        taken = [r for r in recs if top is not None and r["seq"] <= top]
        newest = max([newest] + [r["updated_at"] for r in recs])
        arrivals, catches, drift, n, files = _land_page(conn, corpus, taken, shape, root, land, log)
        t.commit_page(corpus, upto, page.get("total"), arrivals, catches, drift, move=False, files=files)
        out["pages"] += 1
        out["changes"] += len(taken)
        out["changed"] += n["landed"]
        out["unchanged"] += n["held"]
        out["caught"] += n["caught"]
        out["drift"] += sum(k for _, k in drift.values())
        if pause_s:
            sleep(pause_s)
    if out.get("stopped") == "end" and not out["caught"]:
        t.set_changes_since(corpus, newest)     # moved only when the feed was read to its end and every change landed
    out["to"] = newest
    return out


def retry_caught(conn, client, schema: str = SCHEMA, root: str = None, land=None, held=None, log=None,
                 sleep=time.sleep) -> dict:
    """Each unresolved catch line asked for again (one request each) and
    landed; resolved when it lands. A record's line (stage shape or land) is
    asked for in the window of places that can hold its seq (a place is never
    above its seq; the window reaches RETRY_WINDOW places below it); a file's
    (stage `file`) by its pointer, through `download` again."""
    t = Tables(conn, schema)
    rows = conn.execute(f"SELECT corpus, seq, stage FROM {t.t('catch')} WHERE resolved_at IS NULL "
                        "ORDER BY corpus, seq").fetchall()
    n = {"asked": 0, "landed": 0}
    for corpus, seq, stage in rows:
        if stage == "file":
            for fp in conn.execute(f"SELECT corpus, seq, record_sha256, record_id, url, content_type, capture_sha256 "
                                   f"FROM {t.t('files')} WHERE corpus = %s AND seq = %s AND state = 'caught'",
                                   (corpus, seq)).fetchall():
                n["asked"] += 1
                state, _ = _take_file(conn, client, t, fp, root, land, held, log, sleep)
                if state in ("landed", "held"):
                    with conn.transaction():
                        conn.execute(f"UPDATE {t.t('catch')} SET resolved_at = now() WHERE corpus = %s AND seq = %s "
                                     "AND stage = 'file'", (corpus, seq))
                    n["landed"] += 1
            continue
        at = max(0, seq - RETRY_WINDOW + 1)
        page = client.call_retrying("records", {"corpus": corpus, "cursor": at, "limit": seq - at + 1,
                                                "include_text": True}, sleep=sleep, log=log)
        recs = [r for r in check_page(page, corpus, at) if r["seq"] == seq]
        n["asked"] += 1
        if not recs:
            continue
        arrivals, catches, drift, k, files = _land_page(conn, corpus, recs, shapes().get(corpus), root, land, log)
        if arrivals:
            t.commit_page(corpus, seq, None, arrivals, [], {}, move=False, files=files)
            with conn.transaction():
                conn.execute(f"UPDATE {t.t('catch')} SET resolved_at = now() WHERE corpus = %s AND seq = %s", (corpus, seq))
            n["landed"] += 1
    return n


# ── the files (ruling 126) ───────────────────────────────────────────────────

FILE_FORMAT = "raw"


def file_of(parts: list):
    """(meta, bytes) from a `download` answer's content parts: the meta
    block is the JSON of its text part, the bytes are the base64 blob of
    its embedded resource. ShapeError when either is missing."""
    meta, data = None, None
    for p in parts:
        if p.get("type") == "text" and meta is None:
            try:
                got = json.loads(p.get("text", ""))
            except ValueError:
                continue
            if isinstance(got, dict):
                meta = got
        elif p.get("type") == "resource" and isinstance(p.get("resource"), dict) and data is None:
            blob = p["resource"].get("blob")
            if isinstance(blob, str):
                try:
                    data = base64.b64decode(blob, validate=True)
                except ValueError as e:
                    raise ShapeError(f"the file's blob is not base64: {e}")
    if data is None:
        raise ShapeError("the download answer carries no embedded resource with a blob: "
                         f"{[p.get('type') for p in parts]}")
    return meta or {}, data


def _stamp(value):
    """`value` when it is an ISO 8601 moment, else None."""
    if not isinstance(value, str):
        return None
    try:
        dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return value


def _held_bytes(conn, sha: str, root: str = None):
    """The bytes of a document the store already holds by hash, or None."""
    from support.docstore.landing import documents_of, read_bytes
    if sha not in documents_of([sha], conn):
        return None
    try:
        return read_bytes(sha, root=root)
    except OSError:
        if root is None:
            return None
    try:
        return read_bytes(sha)          # held in another root (the main store): landed again into this one from disk
    except OSError:
        return None


def _take_file(conn, client, t: "Tables", fp: tuple, root, land, held, log, sleep) -> tuple:
    """One file pointer (a `files` row) taken: ('landed' | 'held' | 'caught',
    calls made). Held: the store has the hash, the bytes are landed again
    from disk under the record's url, no request. Landed: fetched through
    `download`, hash checked, landed. Caught: the hash is not the record's,
    the answer is not the MCP's shape, or the landing failed; a catch line
    with stage `file`, the row marked caught."""
    corpus, seq, rsha, rid, url, ctype, want = fp
    if land is None:
        from support.docstore.landing import land
    root = corpus_root(corpus, root)
    if held is None:
        held = lambda sha: _held_bytes(conn, sha, root)         # noqa: E731
    data, calls, why, new = held(want), 0, None, False
    fetched_at = None
    if data is None:
        calls = 1
        try:
            parts = client.call_retrying("download", {"record_id": rid, "corpus": corpus, "format": FILE_FORMAT},
                                         sleep=sleep, log=log, parts=True)
            meta, data = file_of(parts)
            got = hashlib.sha256(data).hexdigest()
            if got != want:
                why = (f"hash differs: the record promises {want[:12]}…, the bytes are {got[:12]}… "
                       f"({len(data)} bytes; the MCP's delivered_sha256 {str(meta.get('delivered_sha256'))[:12]}…)")
                data = None
            cap = meta.get("capture") if isinstance(meta.get("capture"), dict) else {}
            fetched_at = _stamp(cap.get("fetched_at"))                  # the provider's fetch time, where it is one
            if ctype == UNTYPED:
                said = meta.get("content_type") or cap.get("content_type")
                if isinstance(said, str) and said.strip():
                    ctype = said.strip()
        except (McpError, ShapeError) as e:
            if isinstance(e, McpError) and e.transient:
                raise                                             # the server is away: the run stops, the row waits
            why = f"{type(e).__name__}: {str(e)[:300]}"
            data = None
    if data is not None:
        try:
            ref, new = land(data, name=url, source=SOURCE, conn=conn, name_kind="url", content_type=ctype,
                            fetched_at=fetched_at, root=root)
            assert ref.sha256 == want
        except Exception as exc:  # noqa: BLE001 — one file's failure is a catch line, not the night's end
            why = f"{type(exc).__name__}: {str(exc)[:300]}"
            data = None
    state = "caught" if data is None else ("landed" if calls else "held")
    with conn.transaction():
        conn.execute(f"UPDATE {t.t('files')} SET state = %s, calls = calls + %s, done_at = now() "
                     "WHERE corpus = %s AND seq = %s AND record_sha256 = %s", (state, calls, corpus, seq, rsha))
        if state == "caught":
            conn.execute(f"INSERT INTO {t.t('catch')} (corpus, seq, record_id, stage, reason) VALUES (%s, %s, %s, 'file', %s) "
                         "ON CONFLICT (corpus, seq, stage) DO UPDATE SET reason = EXCLUDED.reason, at = now(), "
                         "resolved_at = NULL", (corpus, seq, rid, why))
            if log:
                log(f"mcpsource: {corpus} seq {seq}: file not landed ({why[:160]})")
    return state, calls


def point_held(conn, corpus: str, schema: str = SCHEMA, read=None) -> int:
    """File pointers for records already landed whose pointer the pull did not make then (estate-news before
    17 November 2026: its records name no content type). Reads each landed record from the store; writes only
    `files` rows, each waiting, so the next pull downloads them. Returns the pointers added."""
    if read is None:
        from support.docstore.landing import read_bytes as read
    t = Tables(conn, schema)
    rows = conn.execute(f"SELECT a.seq, a.sha256, a.record_id FROM {t.t('arrivals')} a WHERE a.corpus = %s "
                        f"AND NOT EXISTS (SELECT 1 FROM {t.t('files')} f WHERE f.corpus = a.corpus AND f.seq = a.seq "
                        f"AND f.record_sha256 = a.sha256)", (corpus,)).fetchall()
    out = []
    for seq, sha, rid in rows:
        try:
            fp = file_pointer(json.loads(read(sha)))
        except (OSError, ValueError, TypeError):
            continue
        if fp:
            out.append((corpus, seq, sha, rid, fp[0], fp[1], fp[2], fp[3]))
    with conn.transaction():
        with conn.cursor() as cur:
            cur.executemany(f"INSERT INTO {t.t('files')} (corpus, seq, record_sha256, record_id, url, content_type, "
                            "capture_sha256, bytes) VALUES (%s, %s, %s, %s, %s, %s, %s, %s) "
                            "ON CONFLICT (corpus, seq, record_sha256) DO NOTHING", out)
    return len(out)


def files_waiting(conn, schema: str = SCHEMA) -> dict:
    t = Tables(conn, schema)
    return {r[0]: r[1] for r in conn.execute(f"SELECT corpus, count(*) FROM {t.t('files')} WHERE state = 'waiting' "
                                             "GROUP BY corpus")}


def download_files(conn, client, corpus: str, schema: str = SCHEMA, pause_s: float = PAUSE_S, budget_s: float = None,
                   root: str = None, land=None, held=None, log=None, sleep=time.sleep, clock=time.monotonic,
                   max_files: int = None, stop=None) -> dict:
    """The waiting file pointers of `corpus`, in order of place, each taken
    (`_take_file`) and its row updated in its own transaction, so a run that
    stops on its budget (or the server going away) resumes at the next
    waiting row. The pause falls between requests only; a held file costs
    none. Returns the counts."""
    t = Tables(conn, schema)
    t0 = clock()
    out = {"landed": 0, "held": 0, "caught": 0, "calls": 0, "stopped": "end"}
    rows = conn.execute(f"SELECT corpus, seq, record_sha256, record_id, url, content_type, capture_sha256 "
                        f"FROM {t.t('files')} WHERE corpus = %s AND state = 'waiting' ORDER BY seq, added_at",
                        (corpus,)).fetchall()
    out["waiting"] = len(rows)
    called = False
    for fp in rows:
        if budget_s is not None and clock() - t0 > budget_s:
            out["stopped"] = "budget"
            break
        why = stop() if stop else None
        if why:                                   # a floor or a guard of the caller's: the run stops cleanly here
            out["stopped"] = why
            break
        if max_files is not None and out["landed"] + out["caught"] + out["held"] >= max_files:
            out["stopped"] = "file limit"
            break
        if called and pause_s:
            sleep(pause_s)
        state, calls = _take_file(conn, client, t, fp, root, land, held, log, sleep)
        called = bool(calls)
        out[state] += 1
        out["calls"] += calls
        out["waiting"] -= 1
    return out


def pull_all(conn, client, schema: str = SCHEMA, only=None, log=None, follow: bool = True, files: bool = True,
             on_listing=None, **kw) -> dict:
    """Every corpus `corpora` names (or `only`), each from its cursor, then
    (with `follow`) each one's change feed from the stamp followed last,
    then (with `files`) the files its records point at, in what is left of
    `budget_s` after the records of every corpus, so a short budget still
    lands the listings: {corpus: counts}. A corpus that fails is recorded
    with its error and the others still run. `on_listing`, when given, is
    called with the whole `corpora` listing before any corpus is pulled."""
    t0 = time.monotonic()
    listing = client.call_retrying("corpora", {}, log=log, sleep=kw.get("sleep", time.sleep))
    corpora = listing.get("corpora") if isinstance(listing, dict) else None
    if not isinstance(corpora, list) or not all(isinstance(c, dict) and "name" in c for c in corpora):
        raise ShapeError(f"`corpora` is not the MCP's shape: {type(listing).__name__}")
    if on_listing:      # every corpus of the listing, `only` or not: the freshness record (ruling 159, freshness.py)
        on_listing(corpora)
    # a corpus with a job of its own (OWN_JOB) is taken only when `only` names it: never by the main pull or its re-walk
    corpora = [c for c in corpora if c["name"] not in OWN_JOB or (only and c["name"] in only)]
    held = Tables(conn, schema).cursors()
    seqs = Tables(conn, schema).seqs()
    res = {}
    for c in corpora:
        name = c["name"]
        if only and name not in only:
            continue
        want = c.get("ingest_cursor", c.get("records"))
        top = c.get("max_seq")
        if isinstance(top, int) and not isinstance(top, bool) and not kw.get("rewalk"):
            # the provider's resume point by seq (live 5 December 2026): a withdrawal moves no seq, so a count that
            # fell is no fault here; complete when the last seq taken is max_seq
            last = seqs.get(name, (None, None))[0]
            if last is not None and last >= top:
                res[name] = {"corpus": name, "from": held.get(name, 0), "to": held.get(name, 0), "pages": 0, "landed": 0,
                             "held": 0, "caught": 0, "drift": 0, "total": want, "stopped": "nothing new", "by": "seq",
                             "from_seq": last, "to_seq": last, "max_seq": top}
            else:
                try:
                    res[name] = pull_by_seq(conn, client, name, schema, log=log,
                                            **{k: v for k, v in kw.items() if k not in ("held", "rewalk")})
                except (McpError, ShapeError) as e:
                    res[name] = {"corpus": name, "error": f"{type(e).__name__}: {e}"[:500]}
            res[name]["source_cursor"] = want
            continue
        if want is not None and held.get(name, 0) > want and not kw.get("rewalk"):
            # the MCP counts fewer records than we have taken: it removed some, every later place moved, and a
            # cursor would pass over the next arrivals. Red until a re-walk (`--rewalk`) has reconciled it
            res[name] = {"corpus": name, "error": f"the MCP counts {want} records, fewer than the {held[name]} taken: "
                         "it removed records and the places after them moved; run --rewalk"}
            res[name]["source_cursor"] = want
            continue
        if not kw.get("rewalk") and want is not None and held.get(name, 0) >= want:
            res[name] = {"corpus": name, "from": held.get(name, 0), "to": held.get(name, 0), "pages": 0, "landed": 0,
                         "held": 0, "caught": 0, "drift": 0, "total": want, "stopped": "nothing new"}
            continue
        try:
            res[name] = pull(conn, client, name, schema, log=log, **{k: v for k, v in kw.items() if k != "held"})
        except (McpError, ShapeError) as e:
            res[name] = {"corpus": name, "error": f"{type(e).__name__}: {e}"[:500]}
        res[name]["source_cursor"] = want
    if follow and not kw.get("rewalk"):
        for name in [c["name"] for c in corpora if (not only or c["name"] in only)]:
            if "error" in res.get(name, {}):
                continue
            try:
                ch = follow_changes(conn, client, name, schema, log=log,
                                    **{k: v for k, v in kw.items() if k in ("sleep", "pause_s", "land", "root", "budget_s", "stop")})
            except (McpError, ShapeError) as e:
                res[name]["error"] = f"changes: {type(e).__name__}: {e}"[:500]
                continue
            res[name]["changes"] = ch
            res[name]["caught"] += ch["caught"]
            res[name]["drift"] += ch["drift"]
    if files and not kw.get("rewalk"):
        waiting = files_waiting(conn, schema)
        for name in [c["name"] for c in corpora if (not only or c["name"] in only)]:
            if name not in res or "error" in res[name] or not waiting.get(name):
                continue
            left = None if kw.get("budget_s") is None else max(0.0, kw["budget_s"] - (time.monotonic() - t0))
            if left == 0.0:
                res[name]["files"] = {"landed": 0, "held": 0, "caught": 0, "calls": 0, "waiting": waiting[name],
                                      "stopped": "budget"}
                continue
            try:
                fl = download_files(conn, client, name, schema, budget_s=left, log=log,
                                    **{k: v for k, v in kw.items() if k in ("sleep", "pause_s", "land", "root", "held", "stop")})
            except (McpError, ShapeError) as e:
                res[name]["error"] = f"files: {type(e).__name__}: {e}"[:500]
                continue
            res[name]["files"] = fl
            res[name]["caught"] += fl["caught"]
    return res


# ── the integrator, once: a session's proven pull carried into the live database ─────────────

ADOPT_TABLES = ("cursors", "arrivals", "catch", "drift")
ADOPT_BATCH = 20_000


def _by_corpus(conn, table: str) -> dict:
    return {r[0]: r[1] for r in conn.execute(f"SELECT corpus, count(*) FROM {table} GROUP BY corpus")}


def _copy_table(src, dst, src_table: str, dst_table: str) -> int:
    """The rows of `src_table` that `dst_table` lacks (by its key), streamed
    from one database to the other through a COPY each way, in one
    transaction on `dst`: rows the next statement adds or nothing."""
    cols = [r[0] for r in dst.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = %s "
                                      "AND table_name = %s ORDER BY ordinal_position", tuple(dst_table.split(".")))]
    cl = ", ".join(cols)
    with dst.transaction():
        dst.execute(f"CREATE TEMP TABLE _adopt (LIKE {dst_table} INCLUDING DEFAULTS) ON COMMIT DROP")
        with src.cursor() as rc, dst.cursor() as wc:
            with rc.copy(f"COPY (SELECT {cl} FROM {src_table}) TO STDOUT") as out, \
                    wc.copy(f"COPY _adopt ({cl}) FROM STDIN") as into:
                for block in out:
                    into.write(block)
            wc.execute(f"INSERT INTO {dst_table} ({cl}) SELECT {cl} FROM _adopt ON CONFLICT DO NOTHING")
            return wc.rowcount


def adopt(src, dst, src_schema: str, dst_schema: str = SCHEMA, log=print, batch: int = ADOPT_BATCH, root: str = None,
          src_store: str = "docs", dst_store: str = "docs", copy=None) -> dict:
    """Carry a session's pull record (its schema in the sample database)
    into `dst_schema` on `dst`, and the store rows of its documents into
    the store tables on `dst` (the bytes are already in the one store on
    disk; no request to the MCP). Resumable and idempotent: a table is
    copied only where the live one holds fewer rows than the source (rows
    it holds are kept), and documents are copied in batches of `batch`
    hashes, those the live store holds skipped; a rerun after a kill
    finishes the rest. Ends with a count per table and per corpus, source
    against live: `ok` is false where any differs, a document has no bytes
    on disk, or the source store lacks its row."""
    if copy is None:
        from support.docstore.landing import copy_documents as copy
    t = Tables(dst, dst_schema)
    t.create()
    if not t.try_lock():
        raise RuntimeError(f"{dst_schema}: a pull or another adopt holds the record; nothing adopted")
    try:
        t0 = time.monotonic()
        out = {"tables": {}, "documents": {}, "red": []}
        for x in ADOPT_TABLES:
            n_src = src.execute(f"SELECT count(*) FROM {src_schema}.{x}").fetchone()[0]
            n_dst = dst.execute(f"SELECT count(*) FROM {t.t(x)}").fetchone()[0]
            added = _copy_table(src, dst, f"{src_schema}.{x}", t.t(x)) if n_dst < n_src else 0
            out["tables"][x] = {"source": n_src, "live before": n_dst, "added": added}
            log(f"mcpsource: adopt {x}: {n_src} in the source, {n_dst} live before, {added} added "
                f"({time.monotonic() - t0:.0f} s)")
        docs = {"asked": 0, "copied": 0, "held": 0, "no source row": 0, "no bytes": 0, "names": 0, "names copied": 0,
                "names live": 0}
        per = {}                                       # corpus: [documents in the source, held live after]
        after, last = "", time.monotonic()
        while True:
            rows = src.execute(f"SELECT sha256, array_agg(DISTINCT corpus) FROM {src_schema}.arrivals WHERE sha256 > %s "
                               "GROUP BY sha256 ORDER BY sha256 LIMIT %s", (after, batch)).fetchall()
            if not rows:
                break
            n = copy(src, dst, [r[0] for r in rows], root=root, src_store=src_store, dst_store=dst_store)
            absent = set(n["absent"])
            for sha, corpora in rows:
                for c in corpora:
                    k = per.setdefault(c, [0, 0])
                    k[0] += 1
                    k[1] += sha not in absent
            for f in docs:
                docs[f] += n[f]
            after = rows[-1][0]
            if time.monotonic() - last > 60:
                last = time.monotonic()
                log(f"mcpsource: adopt documents: {docs['asked']} hashes, {docs['copied']} copied, {docs['held']} held "
                    f"({docs['asked'] / max(last - t0, 1):.0f} a second)")
        out["documents"] = docs
        out["per corpus"] = per
        for x in ADOPT_TABLES:
            s, d = _by_corpus(src, f"{src_schema}.{x}"), _by_corpus(dst, t.t(x))
            for c in sorted(set(s) | set(d)):
                if s.get(c, 0) != d.get(c, 0):
                    out["red"].append(f"{x} {c}: {s.get(c, 0)} in the source, {d.get(c, 0)} live")
        for c, (s, d) in sorted(per.items()):
            if s != d:
                out["red"].append(f"documents {c}: {s} in the source, {d} live")
        for f in ("no source row", "no bytes"):
            if docs[f]:
                out["red"].append(f"documents: {docs[f]} with {f}")
        if docs["names live"] != docs["names"]:
            out["red"].append(f"names: {docs['names']} in the source, {docs['names live']} live")
        out["seconds"] = round(time.monotonic() - t0, 1)
        out["ok"] = not out["red"]
        log(f"mcpsource: adopt documents: {docs['asked']} hashes, {docs['copied']} copied, {docs['held']} already held, "
            f"{docs['names copied']} names copied, in {out['seconds']} s")
        for line in out["red"]:
            log(f"mcpsource: adopt RED: {line}")
        return out
    finally:
        t.unlock()


def summary(res: dict) -> str:
    parts = []
    for name, r in sorted(res.items()):
        if "error" in r:
            parts.append(f"{name}: FAILED {r['error'][:160]}")
        else:
            ch, fl = r.get("changes") or {}, r.get("files") or {}
            parts.append(f"{name}: {r['from']}→{r['to']} of {r.get('source_cursor', r.get('total'))}, "
                         f"{r['landed']} landed, {r['held']} held, {r['caught']} caught, {r['drift']} drift ({r['stopped']})"
                         + (f"; changes since {ch['since']}: {ch['changed']} changed, {ch['unchanged']} unchanged "
                            f"({ch.get('stopped')})" if ch else "")
                         + (f"; files: {fl['landed']} landed, {fl['held']} held, {fl['caught']} caught, "
                            f"{fl['waiting']} waiting, {fl['calls']} calls ({fl['stopped']})" if fl else ""))
    return "; ".join(parts)


def moved(res: dict) -> list:
    """The corpora this pull moved: at least one record landed or caught, a
    change landed, or a file landed (`caught` already counts the change
    feed's and the files' catches). A corpus that failed is left out; a
    failed pull queues no follower anyway. The worker reads the list from
    QV4_MOVED (support/scheduler/jobs.toml `then_needs`: a lane's load is
    queued only when a corpus it reads moved, or once a day)."""
    out = []
    for name, r in sorted(res.items()):
        if "error" in r:
            continue
        if r.get("landed") or r.get("caught") or (r.get("changes") or {}).get("changed") or (r.get("files") or {}).get("landed"):
            out.append(name)
    return out


def write_moved(path, corpora: list) -> None:
    """{"moved": [corpora]} at `path` (the worker's QV4_MOVED), whole or not at all."""
    if not path:
        return
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"moved": list(corpora)}, f)
    os.replace(tmp, path)


def outcome(res: dict) -> bool:
    """Green when every corpus answered and reached the MCP's cursor with
    nothing caught (a record or a file) and no field new to us. Files left
    waiting on the budget are not red: the next night takes them. A run stopped on a disk floor is red (FLOOR): the
    gathering has stopped until space is made."""
    for r in res.values():
        if "error" in r or r["caught"] or r["drift"]:
            return False
        if any(str(x.get("stopped") or "").startswith(FLOOR) for x in (r, r.get("files") or {}, r.get("changes") or {})):
            return False
        if (not r.get("rewalk") and r.get("source_cursor") is not None and r["to"] < r["source_cursor"]
                and r["stopped"] == "end"):
            return False
    return True
