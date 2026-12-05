"""How the directories arrive: case 2 of 1.10, a corpus the ingest provider serves (request estate-directories@2026-11-13b,
chased as estate-directories-status@2026-12-06). The estate fetches nothing here, ever: website crawls are the
provider's (the 5 November 2026 split), and this module never asks whitepages.co.nz, yellow.co.nz, yellowpages.co.nz,
web.archive.org or commoncrawl.org for anything. The pull (`qv4-mcp-pull`, support.mcpsource) lands every record
whole as a document and every file a record points at by its own hash; this module only lists what the pull holds,
through support.mcpsource.reads (the one module that queries the pull's schema).

On 6 December 2026 neither corpus was in `corpora()` and no record had been read: the record's field names below are
PROVISIONAL (ours, from the provider's description of what it collects), to be replaced by the recorded shape
(support/mcpsource/shapes.json) when the three samples of each arrive.

    held(conn, read_bytes) -> [Item]    each record's current version (the one the pull saw last), with its file's bytes
"""
from __future__ import annotations

import json
from dataclasses import dataclass

CORPORA = ("estate-whitepages", "estate-yellow")
#: the directory hosts (a subdomain counts as its parent)
DIRECTORY_HOSTS = ("whitepages.co.nz", "yellow.co.nz", "yellowpages.co.nz")
#: the archives a dated copy may come from, and the word each row carries
ARCHIVES = ("live", "wayback", "commoncrawl")


@dataclass
class Item:
    """One record of the provider's copy: the record (JSON, whole), and the bytes of the file it points at, if landed."""
    corpus: str
    seq: int
    record_sha256: str
    record: dict
    file_sha256: str | None = None
    body: bytes | None = None


def host_of(host: str) -> str | None:
    """The directory host a network name belongs to (`www.whitepages.co.nz` -> `whitepages.co.nz`), else None."""
    h = (host or "").lower().rstrip(".")
    for d in DIRECTORY_HOSTS:
        if h == d or h.endswith("." + d):
            return d
    return None


def held(conn, read_bytes=None) -> list:
    """Every record the pull holds of the two corpora, each record id once (the version the pull saw last, by
    landed_at; support.mcpsource's rule), with its file's bytes where the file is landed. Read-only."""
    from support.mcpsource import reads
    if read_bytes is None:
        from support.docstore.landing import read_bytes
    newest = {}
    for corpus, seq, rsha, url, landed_at, fsha, fstate in reads.arrivals(conn, list(CORPORA)):
        rec = json.loads(read_bytes(rsha))
        newest[(corpus, str(rec.get("id") or rsha))] = (corpus, seq, rsha, rec, fsha if fstate in ("landed", "held") else None)
    out = []
    for corpus, seq, rsha, rec, fsha in newest.values():
        body = read_bytes(fsha) if fsha else None
        out.append(Item(corpus=corpus, seq=seq, record_sha256=rsha, record=rec, file_sha256=fsha, body=body))
    return out
