"""Receipts and the do-not-collect list for the provider (Arthur, 5 December 2026; the channel's
hermes-retention-question@2026-12-04, answered as estate-retention-answer@2026-12-05).

The provider deletes a record's stored bytes 14 days after we receipt it, keeping its index (id, address, sha256)
for good. A record is receipted only when it is safe on our side in two copies: its document in our store AND in a
finished, uploaded off-site copy (the off-site manifest names every store file it holds). A record that points at a
file (its `capture` block) is receipted only when that file is held too, its bytes matching the record's sha256, and
backed up: a pull that failed, a file caught or still waiting is never receipted, whatever the cursor says. Each
record's current version (the arrival the pull saw last) is receipted once; a version served changed later is
receipted when it lands and is backed up.

The do-not-collect list ("holdings"): every document address the store holds on a host the provider's records name,
whatever brought it here, backed up, sent once. The provider treats a listed address as collected and fetches it again
only when the publisher's copy has changed.

Both go on the channel (`asks_put`), kind "other" with body.type "receipt" or "holdings" until the provider confirms
kinds of their own, each part one gzip JSON-lines attachment under PART_BYTES. A part's rows are written to the ledger
(`receipts`, `holdings_sent`) only after the channel took it; a run cut off before that sends those rows again the next
night, which the provider dedupes. The ledgers record what we told the provider and are never deleted.

    python -m support.mcpsource.receipts_main [--dry-run] [--max-parts N]   the job `qv4-mcp-receipts`
    python -m support.mcpsource.receipts_main --check                       red when a record backed up two days is unreceipted
"""
from __future__ import annotations

import base64
import datetime as dt
import gzip
import hashlib
import io
import json
import os
import re

from support.docstore import landing

SCHEMA = "mcpsource"
MANIFEST = os.environ.get("QV4_OFFSITE_MANIFEST") or "/mnt/hdd2/qv4-offsite/manifest.json"
TREE = "qv4-docs"
PART_BYTES = 1024 * 1024          # an attachment's compressed size, at most: a 5 MB part broke the pipe on the first send (6 December 2026, 23:31)
MAX_PARTS = 300                   # parts a night, at most: the first night's 1.4 million rows take about a dozen
OVERDUE_DAYS = 2

TABLES = f"""
CREATE TABLE IF NOT EXISTS {SCHEMA}.receipts (
    corpus          text NOT NULL,
    record_id       text NOT NULL,
    record_sha256   text NOT NULL CHECK (record_sha256 ~ '^[0-9a-f]{{64}}$'),   -- the version receipted (our document)
    seq             bigint NOT NULL,
    capture_sha256  text,                                                        -- the file it points at, held and backed up
    url             text,
    held_since      timestamptz NOT NULL,                                        -- when that version landed here
    backup_stamp    text NOT NULL,                                               -- the off-site copy it was found in
    request_id      text NOT NULL,                                               -- the channel put that carried it
    sent_at         timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (corpus, record_id, record_sha256)
);
CREATE TABLE IF NOT EXISTS {SCHEMA}.holdings_sent (
    address      text NOT NULL,
    sha256       text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{{64}}$'),
    backup_stamp text NOT NULL,
    request_id   text NOT NULL,
    sent_at      timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (address, sha256)
);
"""

#: the current version of each record (the arrival the pull saw last) not yet receipted, with the file it points at
CURRENT = f"""
SELECT c.corpus, c.record_id, c.seq, c.sha256, c.url, c.landed_at, f.capture_sha256, f.state AS file_state
FROM (SELECT DISTINCT ON (a.corpus, a.record_id) a.corpus, a.record_id, a.seq, a.sha256, a.url, a.landed_at
      FROM {SCHEMA}.arrivals a ORDER BY a.corpus, a.record_id, a.landed_at DESC, a.seq DESC) c
LEFT JOIN {SCHEMA}.files f ON f.corpus = c.corpus AND f.seq = c.seq AND f.record_sha256 = c.sha256
WHERE NOT EXISTS (SELECT 1 FROM {SCHEMA}.receipts r
                  WHERE r.corpus = c.corpus AND r.record_id = c.record_id AND r.record_sha256 = c.sha256)
"""

HOST = r"^https?://(?:www\.)?([^/:?#]+)"

#: corpora with a receipt rule of their own: their second copy is the other box's disk, not the off-site copy. Arthur,
#: 6 December 2026 ("agreed"): council-meetings documents are receipted to the provider once BOTH boxes' second disks
#: hold them, verified by sha256 on each side; they are NOT required to be in the off-site copy (the council set stays
#: out of it). A record of such a corpus is receipted when its document, and its file where it points at one, are on
#: the verified list the last store sync left on this box's disk (support.docstore.sync `.held-on-both`: hashed on each
#: side once, never re-hashed here), and the off-site copy is not asked about it. Every other corpus keeps the off-site
#: rule unchanged
TWO_BOX: tuple = ("council-meetings",)


def second_copies(corpora=None) -> set:
    """The hashes held on both boxes' disks, for each TWO_BOX corpus (bytes, as backed_up gives them)."""
    from support.docstore import sync
    out: set = set()
    for c in (TWO_BOX if corpora is None else corpora):
        for root in landing.CORPUS_ROOTS.get(c, ()):
            out |= sync.held_on_both(root)
    return out


def backed_up(path: str = MANIFEST) -> tuple[str, set]:
    """(the stamp, every store hash) of the last finished and uploaded off-site copy, read from its manifest's names
    alone ("ab/<sha256>" under the store's tree), never the whole manifest into memory (1.5 GB of JSON)."""
    head = b""
    with open(path, "rb") as f:
        head = f.read(1 << 20)
    stamp = re.search(rb'"stamp":\s*"([0-9T]+)"', head)
    shas: set = set()
    pat = re.compile(rb'"[0-9a-f]{2}/([0-9a-f]{64})":\s*\[')
    tail = b""
    with open(path, "rb") as f:
        while True:
            chunk = f.read(16 << 20)
            if not chunk:
                break
            buf = tail + chunk
            for m in pat.finditer(buf):
                shas.add(bytes.fromhex(m.group(1).decode()))
            tail = buf[-200:]
    meta = _meta(path)
    if not meta.get("finished") or not meta.get("sent"):
        raise RuntimeError(f"the off-site manifest {path} is not a finished, uploaded copy")
    return (meta.get("stamp") or (stamp.group(1).decode() if stamp else "")), shas


def _meta(path: str) -> dict:
    """The manifest's own top-level stamp, started, finished and sent, read from its end and start (keys sorted)."""
    out = {}
    with open(path, "rb") as f:
        f.seek(0, os.SEEK_END)
        size = f.tell()
        f.seek(max(0, size - (4 << 20)))
        tail = f.read()
        f.seek(0)
        head = f.read(4 << 20)
    for key in ("finished", "stamp", "started"):
        m = re.search(rb'"' + key.encode() + rb'":\s*"([^"]*)"', head) or re.search(rb'"' + key.encode() + rb'":\s*"([^"]*)"', tail)
        if m:
            out[key] = m.group(1).decode()
    m = re.search(rb'"sent":\s*(true|false)', tail) or re.search(rb'"sent":\s*(true|false)', head)
    out["sent"] = bool(m and m.group(1) == b"true")
    return out


def has(shas: set, sha: str | None) -> bool:
    return bool(sha) and bytes.fromhex(sha) in shas


def receipts_due(conn, shas: set, two_box: set = None, two_box_corpora=None) -> list[dict]:
    """Each record's current version not yet receipted whose document, and whose file where it points at one, is held
    and backed up: in the off-site copy (`shas`), or, for a corpus with the two-box rule (TWO_BOX), verified on both
    boxes' disks (`two_box`, second_copies()) and nothing else."""
    corpora = set(TWO_BOX if two_box_corpora is None else two_box_corpora)
    two_box = two_box if two_box is not None else (second_copies(corpora) if corpora else set())
    out = []
    for corpus, rid, seq, sha, url, landed, cap, state in conn.execute(CURRENT):
        held = two_box if corpus in corpora else shas
        if not has(held, sha):
            continue
        if cap is not None and (state not in ("landed", "held") or not has(held, cap)):
            continue
        out.append({"corpus": corpus, "id": rid, "seq": seq, "updated_at": None, "capture_sha256": cap, "url": url,
                    "held_since": landed.isoformat(timespec="seconds"), "_sha": sha})
    return out


def holdings_due(conn, shas: set) -> list[dict]:
    """Every address the store holds on a host the provider's records name, backed up and not yet sent."""
    hosts = {r[0] for r in conn.execute(
        f"SELECT DISTINCT lower(substring(url from %s)) FROM {SCHEMA}.arrivals WHERE url IS NOT NULL "
        f"UNION SELECT DISTINCT lower(substring(url from %s)) FROM {SCHEMA}.files", (HOST, HOST)) if r[0]}
    sent = {(a, s) for a, s in conn.execute(f"SELECT address, sha256 FROM {SCHEMA}.holdings_sent")}
    out = []
    for name, sha, size, fetched in landing.addresses_on(conn, hosts):     # the store's own query (one way, tests/)
        if (name, sha) in sent or not has(shas, sha):
            continue
        out.append({"address": name, "sha256": sha, "size": size,
                    "fetched_at": fetched.isoformat(timespec="seconds") if fetched else None})
    return out


def parts(rows: list[dict], limit: int = PART_BYTES) -> list[tuple[bytes, list[dict]]]:
    """The rows as gzip JSON-lines parts, each under `limit` compressed bytes (a row's `_` keys are ours, never sent).
    The compressed size is read every twentieth of `limit` of raw text and a part closed at 85% of it, so what is added
    after the last reading (at most a twentieth, uncompressed) cannot carry it over."""
    out = []

    def start():
        b = io.BytesIO()
        return b, gzip.GzipFile(fileobj=b, mode="wb", compresslevel=9, mtime=0)
    buf, z = start()
    cur, since = [], 0
    for r in rows:
        line = (json.dumps({k: v for k, v in r.items() if not k.startswith("_")}, sort_keys=True,
                           separators=(",", ":"), ensure_ascii=False) + "\n").encode()
        z.write(line)
        cur.append(r)
        since += len(line)
        if since >= limit // 20:
            z.flush()
            since = 0
            if buf.tell() >= limit * 0.85:
                z.close()
                out.append((buf.getvalue(), cur))
                buf, z = start()
                cur = []
    z.close()
    if cur:
        out.append((buf.getvalue(), cur))
    return out


def put(client, request_id: str, kind: str, body: dict, name: str, data: bytes) -> dict:
    """One part on the channel; the channel's answer (a receipt with its sha256), or an error raised."""
    att = {"name": name, "content_type": "application/gzip", "sha256": hashlib.sha256(data).hexdigest(),
           "bytes_base64": base64.b64encode(data).decode()}
    got = client.call("asks_put", {"request_id": request_id, "kind": "other", "body": {"type": kind, **body},
                                   "attachments": [att]})
    if not isinstance(got, dict) or not got.get("request_id") or (got.get("attachments_stored") or 0) < 1:
        raise RuntimeError(f"the channel did not store {request_id}: {str(got)[:200]}")
    return got


def send(conn, client, kind: str, rows: list[dict], stamp: str, now: dt.datetime, max_parts: int, log=print) -> tuple:
    """`rows` in parts on the channel, each part's rows written to its ledger once the channel took it; (the rows sent,
    the parts used)."""
    done, used = 0, 0
    ps = parts(rows)
    for i, (data, chunk) in enumerate(ps[:max_parts], 1):
        rid = f"estate-{kind}@{now:%Y-%m-%dT%H%M}-{i}"
        by: dict = {}
        for r in chunk:
            by[r.get("corpus", "")] = by.get(r.get("corpus", ""), 0) + 1
        body = {f"{kind}_version": 1, "part": f"{i} of {len(ps)}", "rows": len(chunk), "backup_stamp": stamp,
                **({"by_corpus": by} if kind == "receipt" else {}),
                **({"note": "updated_at is null: a stored version of a record is covered when its updated_at is no "
                            "later than held_since (we took it then or after)"} if kind == "receipt" else {})}
        put(client, rid, kind, body, f"{kind}-{now:%Y-%m-%d}-{i}.jsonl.gz", data)
        with conn.transaction():
            if kind == "receipt":
                with conn.cursor().copy(f"COPY {SCHEMA}.receipts (corpus, record_id, record_sha256, seq, capture_sha256, "
                                        "url, held_since, backup_stamp, request_id) FROM STDIN") as cp:
                    for r in chunk:
                        cp.write_row((r["corpus"], r["id"], r["_sha"], r["seq"], r["capture_sha256"], r["url"],
                                      r["held_since"], stamp, rid))
            else:
                with conn.cursor().copy(f"COPY {SCHEMA}.holdings_sent (address, sha256, backup_stamp, request_id) "
                                        "FROM STDIN") as cp:
                    for r in chunk:
                        cp.write_row((r["address"], r["sha256"], stamp, rid))
        done += len(chunk)
        used += 1
        log(f"{kind}: part {i} of {len(ps)} sent as {rid}: {len(chunk)} rows, {len(data)} bytes")
    return done, used


def overdue(conn, shas: set, stamp: str, days: int = OVERDUE_DAYS) -> int:
    """Records backed up in a copy older than `days` and still unreceipted (a file waiting or caught excepted)."""
    try:
        when = dt.datetime.strptime(stamp, "%Y%m%dT%H%M%S").astimezone()
    except ValueError:
        return 0
    cut = when - dt.timedelta(days=days)
    return sum(1 for r in receipts_due(conn, shas) if dt.datetime.fromisoformat(r["held_since"]) < cut)
