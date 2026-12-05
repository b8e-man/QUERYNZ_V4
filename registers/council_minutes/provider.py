"""The ingest provider's council-meetings corpus (Arthur, 5 December 2026: "work with the mcp to get the councils in
here as well"): agendas, minutes and attachments for all 78 councils, copied by qv4-mcp-pull (`--corpus
council-meetings`), read here into the lane's own `meetings` and `documents` at listing level only. No document is read:
a minutes file the provider holds is marked held, with a ledger line saying it waits unread (a new reading needs
Arthur's word), never passed to minutes.py or the text reader.

One meeting, two sources. A provider document joins the meeting a council's own InfoCouncil listing already shows
when (1) its address is a document that listing links, else (2) on an InfoCouncil host, the listing has a meeting of
the same committee code on the same date, else (3) the listing has a meeting of the same council, the same body (folded:
case, macrons, punctuation and the word "meeting") on the same date. A meeting met only in the provider's copy is its
own row, keyed `provider/<council>/<date>/<body>`. Each meeting and document says its source: `infocouncil` (the
listing), `provider` (the provider's copy) or `both`.

The record's shape. On 5 December 2026 the corpus was named to us (hermes-cull-plan@2026-12-05) and not yet served by
`corpora()`, so no record of it had been read. A record is read here by two routes and set aside, counted, otherwise:
  - an InfoCouncil document address (`RedirectToDoc.aspx?URL=Open/<yyyy>/<mm>/<CODE>_<date>_<TYPE>…`): the council
    from the host, the committee code, the date and the kind from the file name, exactly as read.py names them;
  - a record that names its meeting in the fields `FIELDS` lists (PROVISIONAL: the names are ours until the corpus's
    shape is recorded in support/mcpsource/shapes.json; change `FIELDS` then, and the fixture in the tests with it).

    entry_of(record) -> {council, host, body, code, meeting_date, meeting_time, kind, url, file, format, sha256, ...}
    merge(meetings, documents, entries) -> counts          (in place: the load's dicts)
    held(conn, read_bytes) -> [entries], {reason: n}       (the pull's current version of each record)
"""
from __future__ import annotations

import datetime as dt
import json
import re
import unicodedata
from urllib.parse import unquote, urlsplit

from registers.council_minutes import capture, read

CORPUS = "council-meetings"
READER = "registers/council_minutes/provider.py entry_of 2"
PROFILE = "provider-council-meetings-record"
PROFILE_VERSION = 1
#: PROVISIONAL field names for a record that names its meeting (see the module's note): our field → the record's
FIELDS = {"council": "council", "body": "body", "meeting_date": "meeting_date", "meeting_time": "meeting_time",
          "kind": "document_kind"}
#: a document's kind as the lane names it (read.CELL_KIND's words), from the file name's type
#: (measured on the 4,599 documents the listings linked, 5 December 2026: the type alone decides; `_AT` after an
#: agenda's or minutes' number is the paper "with attachments", in the agenda or minutes cell, not an attachment)
TYPE_KIND = {"AGN": "agenda", "ATT": "agenda attachments", "MIN": "minutes", "MAT": "minutes attachments"}
KINDS = ("agenda", "agenda attachments", "minutes", "minutes attachments")
#: the waiting line a provider's minutes file gets in the minutes ledger: held, never read tonight
WAIT_UNREAD = "waiting: the provider's copy, not read (a new reading needs Arthur's word)"
_OPEN = re.compile(r"RedirectToDoc\.aspx\?URL=Open/(\d{4})/(\d{2})/([^&#]+)$", re.I)
_SHA = re.compile(r"^[0-9a-f]{64}$")


class NotTheShape(ValueError):
    """A record this reader cannot place in a meeting."""


def fold(x: str) -> str:
    """A name compared: case, macrons, apostrophes and punctuation dropped, the word "meeting" too."""
    x = unicodedata.normalize("NFKD", x or "")
    x = "".join(c for c in x if not unicodedata.combining(c)).lower().replace("'", "").replace("’", "")
    return " ".join(w for w in re.split(r"[^a-z0-9]+", x) if w and w != "meeting")


def file_date(digits: str):
    """An InfoCouncil file name's date: `20261104` (most instances) or `10112026` (Tararua, Horowhenua)."""
    for fmt in ("%Y%m%d", "%d%m%Y"):
        try:
            d = dt.datetime.strptime(digits, fmt).date()
        except ValueError:
            continue
        if 2000 <= d.year <= 2100:
            return d
    return None


def _date(v):
    if isinstance(v, dt.date):
        return v
    if isinstance(v, str) and re.match(r"^\d{4}-\d{2}-\d{2}", v):
        return dt.date.fromisoformat(v[:10])
    return None


def _url(record: dict):
    from support.mcpsource import record_url
    return record_url(record)


def _sha(record: dict):
    cap = record.get("capture") if isinstance(record.get("capture"), dict) else {}
    for s in (cap.get("sha256"), record.get("sha256")):
        if isinstance(s, str) and _SHA.match(s):
            return s
    return None


def _infocouncil(url: str):
    """(host, folder, file) of an InfoCouncil document address, or None."""
    p = urlsplit(url)
    m = _OPEN.search(unquote(p.path + ("?" + p.query if p.query else "")))
    return (p.netloc.lower(), f"{m.group(1)}/{m.group(2)}", m.group(3)) if m else None


def entry_of(record: dict) -> dict:
    """One document of one meeting, as the record names it; NotTheShape where it names none."""
    url = _url(record)
    if not url:
        raise NotTheShape("no document address")
    base = {"url": url, "sha256": _sha(record), "seq": record.get("seq"), "id": str(record.get("id") or ""),
            "content_type": record.get("content_type")}
    ic = _infocouncil(url)
    if ic:
        host, folder, fname = ic
        parts = read.file_parts(fname)
        if not parts:
            raise NotTheShape("an InfoCouncil address whose file name is not the platform's")
        code, digits, typ, number, fmt = parts
        date = file_date(digits)
        if date is None:
            raise NotTheShape("an InfoCouncil file name with no date")
        kind = TYPE_KIND.get(typ, "document")
        return dict(base, council=capture.COUNCIL_OF_HOST.get(host) or host, host=host, body=None, code=code,
                    meeting_date=date, meeting_time=None, kind=kind, file=fname,
                    format="pdf" if fmt == "pdf" else "html", key=f"{host}/{fname}")
    council, body = record.get(FIELDS["council"]), record.get(FIELDS["body"])
    date = _date(record.get(FIELDS["meeting_date"]))
    if not (isinstance(council, str) and council.strip() and isinstance(body, str) and body.strip() and date):
        raise NotTheShape("names no council, body and meeting date")
    kind = record.get(FIELDS["kind"])
    kind = kind.strip().lower() if isinstance(kind, str) and kind.strip().lower() in KINDS else "document"
    host = urlsplit(url).netloc.lower()
    fname = unquote(urlsplit(url).path.rsplit("/", 1)[-1]) or url
    ctype = (record.get("content_type") or "").lower()
    fmt = "pdf" if "pdf" in ctype or fname.lower().endswith(".pdf") else ("html" if "html" in ctype else "other")
    tm = record.get(FIELDS["meeting_time"])
    return dict(base, council=" ".join(council.split()), host=host, body=" ".join(body.split()), code=None,
                meeting_date=date, meeting_time=tm if isinstance(tm, str) and tm.strip() else None, kind=kind,
                file=fname, format=fmt, key=f"provider/{base['sha256'] or url}")


def _provider_key(e: dict) -> str:
    who = fold(e["council"]).replace(" ", "-")
    what = e["code"] if e.get("code") else fold(e["body"]).replace(" ", "-")
    return f"provider/{who}/{e['meeting_date'].isoformat()}/{what}"


def merge(meetings: dict, documents: dict, entries: list, files: dict = None) -> dict:
    """Join the provider's documents into the listing's meetings (in place). `files`: {url: (state, sha256)} of the
    files the pull holds (landed or held) by address; a document is held where its file is. Returns counts."""
    from registers.council_minutes.load import kind_of
    files = files or {}
    for m in meetings.values():
        m.setdefault("source", "infocouncil")
    for d in documents.values():
        d.setdefault("source", "infocouncil")
    by_url = {d["url"]: d for d in documents.values()}
    by_code, by_body = {}, {}
    for m in meetings.values():
        if m.get("code"):
            by_code.setdefault((m.get("host"), m["code"], m["meeting_date"]), m)
        by_body.setdefault((fold(m.get("council")), fold(m.get("body")), m["meeting_date"]), m)
    n = {"documents joined to a listed meeting": 0, "meetings joined": 0, "meetings from the provider only": 0,
         "documents from the provider only": 0}
    joined = set()
    for e in entries:
        state, sha = files.get(e["url"], (None, None))
        held = "landed" if state in ("landed", "held") and sha else "not yet copied"
        sha = sha if held == "landed" else None
        d = by_url.get(e["url"])
        if d is not None:                       # (1) the very document the listing links
            d["source"] = "both"
            if not d.get("sha256") and sha:
                d.update(sha256=sha, held=held)
            m = meetings.get(d["meeting_key"])
            n["documents joined to a listed meeting"] += 1
        else:
            m = (by_code.get((e["host"], e["code"], e["meeting_date"])) if e.get("code") else None) or \
                by_body.get((fold(e["council"]), fold(e.get("body") or ""), e["meeting_date"]))
            if m is None:
                key = _provider_key(e)
                m = meetings.get(key)
                if m is None:
                    m = meetings[key] = {
                        "key": key, "council": e["council"], "host": e["host"],
                        "body": e.get("body") or f"committee {e['code']}", "meeting_date": e["meeting_date"],
                        "meeting_time": e.get("meeting_time"), "kind": kind_of(e.get("body") or ""), "code": e.get("code"), "documents": 0,
                        "minutes_file": None, "minutes_url": None, "minutes_sha256": None,
                        "minutes_held": "no minutes listed", "document": e.get("record_sha256"), "page": 1,
                        "place": f"{CORPUS} seq {e.get('seq')}", "listing_url": None, "read_from": "text",
                        "reader": READER, "profile": PROFILE, "profile_version": PROFILE_VERSION, "source": "provider"}
                    by_body.setdefault((fold(m["council"]), fold(m["body"]), m["meeting_date"]), m)
                    if m["code"]:
                        by_code.setdefault((m["host"], m["code"], m["meeting_date"]), m)
                    n["meetings from the provider only"] += 1
            documents[e["key"]] = {"key": e["key"], "meeting_key": m["key"], "kind": e["kind"], "format": e["format"],
                                   "file": e["file"], "url": e["url"], "size_as_printed": None, "sha256": sha,
                                   "held": held, "document": e.get("record_sha256"), "page": 1,
                                   "place": f"{CORPUS} seq {e.get('seq')}", "source": "provider"}
            by_url[e["url"]] = documents[e["key"]]
            m["documents"] = (m.get("documents") or 0) + 1
            n["documents from the provider only"] += 1
        if m is None:
            continue
        if m.get("source") == "infocouncil":
            m["source"] = "both"
            joined.add(m["key"])
        if e["kind"] == "minutes" and m.get("minutes_held") != "landed":
            if m.get("source") == "provider" or not m.get("minutes_url") or m.get("minutes_url") == e["url"]:
                m.update(minutes_file=e["file"], minutes_url=e["url"], minutes_sha256=sha,
                         minutes_held="landed" if sha else "listed by the provider, not yet copied")
    n["meetings joined"] = len(joined)
    return n


def unread_ledger(meetings: dict, read_docs: set) -> list:
    """A minutes ledger line for every provider minutes file marked landed that the reading has not read: held, unread."""
    out, seen = [], set(read_docs)
    for m in meetings.values():
        sha = m.get("minutes_sha256")
        if m.get("source") in ("provider", "both") and m.get("minutes_held") == "landed" and sha and sha not in seen:
            seen.add(sha)
            out.append({"document": sha, "meeting_key": m["key"], "council": m.get("council"), "state": WAIT_UNREAD,
                        "attendance": 0, "resolutions": 0, "declarations": 0, "excluded_parts": 0, "excluded_lines": 0,
                        "forum_items": 0, "forum_lines": 0})
    return out


def entries_of(records: list) -> tuple:
    """([entries], {reason: n}) for records [(record_sha256, record)], each record id once (the newest given last)."""
    newest = {}
    for rsha, r in records:
        newest[str(r.get("id") or rsha)] = (rsha, r)
    out, aside = [], {}
    for rsha, r in newest.values():
        if r.get("withdrawn"):
            aside["withdrawn by the provider"] = aside.get("withdrawn by the provider", 0) + 1
            continue
        try:
            out.append(dict(entry_of(r), record_sha256=rsha))
        except NotTheShape as exc:
            aside[str(exc)] = aside.get(str(exc), 0) + 1
    return out, aside


def held(conn, read_bytes=None) -> tuple:
    """(entries, set aside counts, files {url: (state, sha256)}) from the pull's copy of the corpus, read-only: each
    record's version the pull saw last (support.mcpsource.reads.arrivals, by landed_at)."""
    from support.mcpsource import reads
    if read_bytes is None:
        from support.docstore.landing import read_bytes
    rows = reads.arrivals(conn, [CORPUS])
    files = {}
    for sha, url, done in sorted(reads.landed_files(conn, CORPUS), key=lambda r: str(r[2] or "")):
        files[url] = ("landed", sha)          # an address's newest file wins
    records = []
    for corpus, seq, rsha, url, landed_at, fsha, fstate in rows:
        records.append((rsha, json.loads(read_bytes(rsha))))
    entries, aside = entries_of(records)
    return entries, aside, files
