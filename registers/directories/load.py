"""Loading: the provider's copy of the two corpora (estate-whitepages, estate-yellow) into the ledger, the dated copies,
the observations and the two lists. Everything here is rebuilt at every load from the pull's documents.

Each record is placed by `read.recognise` and dispatched by its kind:

  sitemap               the addresses it names                         -> directories_private.sitemap_urls
  cdx, cc_index         the dated copies the index names               -> directories_private.copies
  listing, archived,    the page is itself a dated copy                -> directories_private.copies
  warc                  and its listings (the listing reader)          -> directories_private.observations

Then the sightings: a listing read from one copy's bytes is seen at that copy's capture (`its own bytes`) and at every
capture of the same address an index names with the same digest and a 200 (`the same digest`: the archive stored the
same bytes again). Then the spans (`occupancy`): one row per name as listed at one address, first and last seen.

The dating rule (read.py): a copy is dated by its capture, never by its fetch; an archived copy naming no capture time
is set aside. Until the samples are read the listing reader raises WaitingOnSamples and every page is counted
`waiting: reader`: the load runs, the ledger reconciles, and no observation is made.

    python -m registers.directories.load [--schema scratch_…] [--database querynz_v4_sample]
    python -m registers.directories.load --job

Every line printed is a count.
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
from collections import Counter
from urllib.parse import urlsplit

from registers.directories import capture, read
from support.staging import unlog as unlog_staging

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = "directories"
PRIVATE = f"{SCHEMA}_private"
JOB = "qv4-directories-load"
STAGING = "staging_directories_load"
TABLES = (("read_documents", False), ("copies", True), ("sitemap_urls", True), ("observations", True),
          ("occupancy", True))
VIEWS = (("party_addresses", True), ("address_occupiers", True))
COLUMNS = {
    "read_documents": ("record_sha256", "corpus", "seq", "document", "doc_kind", "archive", "source_host",
                       "capture_at", "state", "listings", "copies", "urls", "reason", "reader", "profile",
                       "profile_version"),
    "copies": ("url", "url_key", "source_host", "archive", "capture_at", "digest", "status", "mime", "length",
               "warc_filename", "warc_offset", "named_by", "from_kind"),
    "sitemap_urls": ("url", "url_key", "lastmod", "is_index", "sitemap", "capture_at"),
    "observations": ("key", "listing_kind", "name", "address", "address_key", "address_is_home",
                     "address_names_address", "phone", "party_key", "source_host", "url", "url_key", "archive",
                     "capture_at", "digest", "seen_by", "document", "record_sha256", "place", "reader", "profile",
                     "profile_version"),
    "occupancy": ("party_key", "address_key", "listing_kind", "name", "address", "phone", "address_is_home",
                  "address_names_address", "first_seen", "last_seen", "sightings", "documents", "archives",
                  "source_hosts"),
}
#: a page copy that shows its listings: the archive's own status for the capture (None: a live copy the provider kept)
SHOWN = (200, None)


# ── names of tables in the lane's schemas or a scratch or staging schema ─────────────────────────────────────────

def table(schema: str, t: str, private: bool = False) -> str:
    """The lane's own schemas hold their tables by name; any other schema (a scratch or staging one) holds them all,
    prefixed by the schema they stand for (`directories_private_observations`)."""
    if schema == SCHEMA:
        return f"{PRIVATE if private else SCHEMA}.{t}"
    return f"{private_of(schema) if private else schema}.{PRIVATE if private else SCHEMA}_{t}"


def private_of(schema: str) -> str:
    """The private twin of a scratch or staging schema, `<schema>_private`, as every lane names it: a home address
    never sits in a schema the session reader can see, a test's scratch schema included (6 December 2026: the shared
    sample fill put this lane's private address columns beside party_returns' published ones)."""
    return PRIVATE if schema == SCHEMA else f"{schema[:55]}_private"


_NAMES = re.compile(r"(?<![A-Za-z0-9_])(directories_private|directories|pub_private|pub)\.([a-z_]+)")


def sql(name: str, schema: str = SCHEMA) -> str:
    """tables.sql, publish.sql or the private views' file for `schema`: unchanged for the lane's own, else every name moved
    into `schema` with its schema as a prefix (so a test builds and publishes in one scratch schema)."""
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        text = f.read()
    if schema == SCHEMA:
        return text
    return _NAMES.sub(lambda m: f"{private_of(schema) if m.group(1).endswith('_private') else schema}."
                             f"{m.group(1)}_{m.group(2)}", text)


def create_tables(conn, schema: str) -> None:
    for s in (schema, private_of(schema)):
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {s}")
    for v, private in VIEWS:
        conn.execute(f"DROP VIEW IF EXISTS {table(schema, v, private)} CASCADE")
    for t, private in TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table(schema, t, private)} CASCADE")
        if private and schema != SCHEMA:          # the first scaffold's names: private tables in the scratch schema itself
            conn.execute(f"DROP TABLE IF EXISTS {schema}.{PRIVATE}_{t} CASCADE")
    if schema != SCHEMA:
        for v, private in VIEWS:
            if private:
                conn.execute(f"DROP VIEW IF EXISTS {schema}.{PRIVATE}_{v} CASCADE")
    conn.execute(sql("tables.sql", schema))
    unlog_staging(conn, schema)   # a staging build writes no WAL; the lane's own schema stays logged (R2, 6 December 2026)


def _copy(conn, name: str, cols: tuple, rows) -> int:
    n = 0
    with conn.cursor().copy(f"COPY {name} ({', '.join(cols)}) FROM STDIN") as cp:
        for row in rows:
            cp.write_row(tuple(row.get(c) for c in cols))
            n += 1
    return n


# ── one document ─────────────────────────────────────────────────────────────────────────────────────────────────

def _host(url) -> str | None:
    return capture.host_of(urlsplit(url or "").netloc) if url else None


def _copy_row(c: read.Copy, named_by: str, kind: str):
    h = _host(c.url)
    if not h:
        return None
    return {"url": c.url, "url_key": read.url_key(c.url), "source_host": h, "archive": c.archive,
            "capture_at": c.capture_at, "digest": c.digest, "status": c.status, "mime": c.mime, "length": c.length,
            "warc_filename": c.warc_filename, "warc_offset": c.warc_offset, "named_by": named_by, "from_kind": kind}


def read_item(item: capture.Item, listing_reader=read.read_listing_page) -> dict:
    """One record of the provider's copy, dispatched by its kind: {ledger, copies, sitemap_urls, page} where `page`
    (a listing kind only) is {url, url_key, digests, capture_at, archive, listings, ...} for the sightings."""
    rec, body = item.record, item.body
    led = {"record_sha256": item.record_sha256, "corpus": item.corpus, "seq": item.seq,
           "document": item.file_sha256 or item.record_sha256, "doc_kind": None, "archive": None, "source_host": None,
           "capture_at": None, "state": "set aside", "listings": 0, "copies": 0, "urls": 0, "reason": None,
           "reader": read.READER, "profile": None, "profile_version": None}
    out = {"ledger": led, "copies": [], "sitemap_urls": [], "page": None}
    if rec.get("withdrawn"):
        led["reason"] = "withdrawn by the provider"
        return out
    try:
        kind = read.recognise(rec, body)
    except read.NotOurs as exc:
        led["reason"] = str(exc)
        return out
    slug, version = read.PROFILE[kind]
    led.update(doc_kind=kind, archive=read.archive_of(kind), profile=slug, profile_version=version)
    as_row = isinstance(rec.get("urlkey"), str)              # an index row that is the record itself
    if body is None and not as_row:
        led.update(state="waiting: file", reason="the pull has not landed the file this record points at")
        return out
    when = read.capture_at(kind, rec, body)
    led["capture_at"] = when
    if when is None:
        led["reason"] = ("an archived copy naming no capture time (never dated by its fetch)"
                         if kind in ("archived", "warc") else "no capture time")
        return out

    if kind in read.INDEX_KINDS:
        rows = read.read_cdx(rec, body) if kind == "cdx" else read.read_cc_index(rec, body)
        kept = [r for r in (_copy_row(c, item.record_sha256, kind) for c in rows) if r]
        out["copies"] = kept
        led.update(state="index read", copies=len(kept),
                   reason=(f"{len(rows) - len(kept)} rows of another host" if len(rows) > len(kept) else None))
        return out

    if kind == "sitemap":
        try:
            locs = read.read_sitemap(body)
        except Exception as exc:                             # a sitemap that is not XML: aside, named by its type
            led["reason"] = f"not a sitemap's XML ({type(exc).__name__})"
            return out
        out["sitemap_urls"] = [{"url": u, "url_key": read.url_key(u), "lastmod": m, "is_index": ix,
                                "sitemap": item.record_sha256, "capture_at": when} for u, m, ix in locs]
        led.update(state="index read", urls=len(locs), source_host=_host(read.record_url(rec)))
        return out

    # a page: live, a Wayback capture, or a WARC record
    url = read.original_url(kind, rec, body)
    host = _host(url)
    led["source_host"] = host
    if not host:
        led["reason"] = "a page of another host"
        return out
    status, payload, stated = None, body, read.norm_digest(rec.get(read.FIELDS["digest"]))
    if kind == "warc":
        got = read.warc_payload(body)
        if got is None:
            led["reason"] = "a WARC record that is not a response"
            return out
        status, _headers, payload = got
        stated = read.norm_digest(read.warc_headers(body).get("warc-payload-digest")) or stated
    elif kind == "archived":
        status = 200                                         # an id_ capture served whole is the archive's 200 copy
        st = rec.get("statuscode") or rec.get("status")
        status = int(st) if str(st or "").isdigit() else status
    own = read.payload_digest(payload)
    digests = {own} | ({stated} if stated else set())
    copy = {"url": url, "url_key": read.url_key(url), "source_host": host, "archive": read.archive_of(kind),
            "capture_at": when, "digest": stated or own, "status": status, "mime": read.content_type(rec) or None,
            "length": len(payload), "warc_filename": None, "warc_offset": None, "named_by": item.record_sha256,
            "from_kind": kind}
    out["copies"] = [copy]
    led["copies"] = 1
    if stated and stated != own:
        led["reason"] = "the archive's digest differs from the bytes' own"
    if status not in SHOWN:
        led.update(state="read", reason=f"the copy's status is {status}: no listing shown")
        return out
    try:
        listings = listing_reader(payload, url, host, when)
    except read.WaitingOnSamples:
        led.update(state="waiting: reader", reason="the listing reader waits on the provider's samples")
        return out
    led.update(state="read", listings=len(listings))
    out["page"] = {"url": url, "url_key": copy["url_key"], "source_host": host, "digests": digests,
                   "capture_at": when, "archive": copy["archive"], "digest": copy["digest"],
                   "document": item.file_sha256 or item.record_sha256, "record_sha256": item.record_sha256,
                   "listings": listings, "profile": slug, "profile_version": version}
    return out


# ── the sightings and the spans ──────────────────────────────────────────────────────────────────────────────────

def _obs(page: dict, ls: read.Listing, archive, when, digest, seen_by) -> dict:
    kind = ls.kind if ls.kind in ("residential", "business") else "residential"   # unproven: residential (a home)
    akey = read.address_key(ls.address)
    k = hashlib.sha256(f"{page['document']}|{ls.place}|{archive}|{when.isoformat()}|{page['url_key']}".encode()).hexdigest()
    return {"key": k, "listing_kind": kind, "name": ls.name, "address": ls.address, "address_key": akey,
            "address_is_home": kind == "residential", "address_names_address": read.names_address(ls.address),
            "phone": ls.phone, "party_key": read.party_key(kind, ls.name), "source_host": page["source_host"],
            "url": page["url"], "url_key": page["url_key"], "archive": archive, "capture_at": when, "digest": digest,
            "seen_by": seen_by, "document": page["document"], "record_sha256": page["record_sha256"],
            "place": ls.place, "reader": read.READER, "profile": page["profile"],
            "profile_version": page["profile_version"]}


def sightings(pages: list, copies: list) -> list:
    """One observation per listing per dated copy: each page's listings at its own capture, then at every other copy of
    the same address (url_key) with a digest the page's bytes carry and a status that shows listings. A digest read from
    two documents is read from the first. A business at an address any copy lists residential is a home too."""
    by = {}
    out, seen = [], set()
    for p in pages:
        for d in p["digests"]:
            by.setdefault((p["url_key"], d), p)
        for ls in p["listings"]:
            o = _obs(p, ls, p["archive"], p["capture_at"], p["digest"], "its own bytes")
            if o["key"] not in seen:
                seen.add(o["key"])
                out.append(o)
    own = {(p["url_key"], p["capture_at"], p["archive"]) for p in pages}
    for c in copies:
        if c.get("status") not in SHOWN or not c.get("digest"):
            continue
        p = by.get((c["url_key"], c["digest"]))
        if p is None or (c["url_key"], c["capture_at"], c["archive"]) in own:
            continue
        for ls in p["listings"]:
            o = _obs(p, ls, c["archive"], c["capture_at"], c["digest"], "the same digest")
            if o["key"] not in seen:
                seen.add(o["key"])
                out.append(o)
    homes = {o["address_key"] for o in out if o["listing_kind"] == "residential" and o["address_key"]}
    for o in out:
        if o["address_key"] in homes:
            o["address_is_home"] = True
    return out


def occupancy(observations: list) -> list:
    """The two lists' rows: per (party_key, address_key), the span of capture times, and the name, address and phone
    as listed at the last sighting. An observation with no address names no place and makes no row."""
    groups = {}
    for o in observations:
        if o["address_key"]:
            groups.setdefault((o["party_key"], o["address_key"]), []).append(o)
    out = []
    for (pk, ak), obs in sorted(groups.items()):
        obs.sort(key=lambda o: (o["capture_at"], o["key"]))
        last = obs[-1]
        out.append({"party_key": pk, "address_key": ak, "listing_kind": last["listing_kind"], "name": last["name"],
                    "address": last["address"], "phone": last["phone"],
                    "address_is_home": any(o["address_is_home"] for o in obs),
                    "address_names_address": read.names_address(last["address"]),
                    "first_seen": obs[0]["capture_at"], "last_seen": last["capture_at"],
                    "sightings": len({o["capture_at"] for o in obs}), "documents": len({o["document"] for o in obs}),
                    "archives": sorted({o["archive"] for o in obs}), "source_hosts": sorted({o["source_host"] for o in obs})})
    return out


def reading(items: list, listing_reader=read.read_listing_page) -> dict:
    """Every table's rows from the held items, and the counts. Raises if the ledger does not reconcile."""
    rows = {t: [] for t, _ in TABLES}
    pages = []
    for it in items:
        got = read_item(it, listing_reader)
        rows["read_documents"].append(got["ledger"])
        rows["copies"] += got["copies"]
        rows["sitemap_urls"] += got["sitemap_urls"]
        if got["page"]:
            pages.append(got["page"])
    rows["observations"] = sightings(pages, rows["copies"])
    rows["occupancy"] = occupancy(rows["observations"])
    states = Counter(r["state"] for r in rows["read_documents"])
    if sum(states.values()) != len(items):
        raise RuntimeError("the ledger does not reconcile: records in != lines")
    counts = {f"records {s}": n for s, n in sorted(states.items())}
    counts.update({t: len(v) for t, v in rows.items() if t != "read_documents"}, records=len(items))
    return {"rows": rows, "counts": counts}


def build(conn, schema: str, items: list, listing_reader=read.read_listing_page) -> dict:
    got = reading(items, listing_reader)
    create_tables(conn, schema)
    for t, private in TABLES:
        _copy(conn, table(schema, t, private), COLUMNS[t], got["rows"][t])
    return got["counts"]


def load(conn, schema: str, log=print) -> int:
    """The merge gate's staging step: what the pull holds of the two corpora, read under `schema` (empty tables when
    nothing is held: the corpora were not served on 6 December 2026)."""
    items = capture.held(conn)
    counts = build(conn, schema, items)
    log(f"{SCHEMA}: " + ", ".join(f"{k} {v}" for k, v in counts.items()) + f" into {schema}")
    return counts.get("observations", 0)


def publish(conn, staging: str, log=print) -> None:
    with conn.transaction():
        create_tables(conn, SCHEMA)
        for t, private in TABLES:
            conn.execute(f"INSERT INTO {table(SCHEMA, t, private)} SELECT * FROM {table(staging, t, private)}")
        conn.execute(sql("publish.sql"))
    log(f"{SCHEMA}: published from {staging}")


def job(log=print) -> int:
    """qv4-directories-load: build in staging, publish. Harmless before the corpora are served: with no record held it
    records a green run that says so and writes nothing."""
    from support import db, jobrun
    started = jobrun.now()
    with db.connect(db.OWNER_KEY, "querynz_v4") as conn:
        conn.execute("SET statement_timeout = '600s'")
        items = capture.held(conn)
        if not items:
            log(f"{SCHEMA}: neither corpus is held yet ({', '.join(capture.CORPORA)}); nothing loaded")
            jobrun.record(JOB, True, "nothing held: the corpora are not served yet", started, {})
            return 0
        with conn.transaction():
            counts = build(conn, STAGING, items)
        publish(conn, STAGING, log)
    detail = ", ".join(f"{k} {v}" for k, v in counts.items())
    jobrun.record(JOB, True, "published: " + detail, started, counts)
    log(f"{SCHEMA}: published: " + detail)
    return 0


def main(argv=None) -> int:
    from support import db
    ap = argparse.ArgumentParser(prog="python -m registers.directories.load")
    ap.add_argument("--schema", default="scratch_directories_full")
    ap.add_argument("--database", default="querynz_v4_sample")
    ap.add_argument("--job", action="store_true")
    a = ap.parse_args(argv)
    if a.job:
        return job()
    if not a.schema.startswith(("scratch_", "staging_")):
        print(f"{SCHEMA}: a session loads only a scratch or staging schema")
        return 2
    with db.connect(db.OWNER_KEY, a.database) as conn:
        with conn.transaction():
            counts = build(conn, a.schema, capture.held(conn))
    for k, v in counts.items():
        print(f"{SCHEMA}: {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
