"""The reading of the directories: which kind each document is, when its copy was made, and what it holds.

Six kinds of document, one draft profile each (`profiles-proposed.jsonl`, every one `draft-until-samples`):

  sitemap      a whitepages.co.nz sitemap or sitemap index (XML)            -> the listing addresses it names
  listing      a listing page as the provider fetched it live               -> listings (the reader: a stub)
  cdx          Wayback CDX index rows for the three hosts                   -> dated copies (url, timestamp, digest)
  archived     a Wayback capture in its raw `id_` form                      -> listings (the same reader)
  cc_index     Common Crawl index rows                                      -> dated copies
  warc         a Common Crawl WARC record                                   -> listings (the same reader)

The dating rule: a copy is dated by its CAPTURE, never by its fetch. A Wayback copy is dated by the 14 digits of its
timestamp (UTC), a Common Crawl copy by its WARC-Date or its index row's timestamp, and a live page by the moment the
provider captured it (that capture is the copy). The provider's fetch of an archived copy in 2026, and the pull's
landing of it, date nothing. An archived copy with no capture timestamp is set aside, never dated by its fetch.

The index readers (sitemap, CDX, Common Crawl index, the WARC envelope) read published formats and are written. The
listing reader is a STUB: no listing page has been seen (6 December 2026), so its interface is fixed here and its body
raises `WaitingOnSamples`; the load counts each such document as waiting, never as a fault. A listing page's shapes
(residential by name slug, residential by numbered detail, from at least 2012; business listings) are recorded from
the provider's samples before the parse is written (profiles before readers), and a reading by a model needs a
profile and Arthur's word first.
"""
from __future__ import annotations

import base64
import datetime as dt
import gzip
import hashlib
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from urllib.parse import parse_qs, unquote, urlsplit

from registers.directories import capture

READER = "registers.directories.read 1"
KINDS = ("sitemap", "listing", "cdx", "archived", "cc_index", "warc")
#: kind -> (profile slug, version) in the lane's proposed profiles; all draft until the samples are recorded
PROFILE = {"sitemap": ("directory-sitemap", 1), "listing": ("directory-listing-page", 1),
           "cdx": ("wayback-cdx-rows", 1), "archived": ("wayback-archived-capture", 1),
           "cc_index": ("commoncrawl-index-rows", 1), "warc": ("commoncrawl-warc-record", 1)}
#: which kinds hold listings (through the listing reader) and which hold dated copies of addresses (index rows)
LISTING_KINDS = ("listing", "archived", "warc")
INDEX_KINDS = ("cdx", "cc_index")
#: PROVISIONAL field names of a record (ours until the shape is recorded; see capture.py): our name -> the record's
FIELDS = {"archive": "archive", "capture_timestamp": "capture_timestamp", "original": "original_url",
          "digest": "digest", "kind": "kind"}
#: the provider's own `kind` words we would take as ours, PROVISIONAL likewise
KIND_WORDS = {"sitemap": "sitemap", "listing": "listing", "listing_page": "listing", "cdx": "cdx", "cdx_rows": "cdx",
              "wayback": "archived", "wayback_capture": "archived", "archived": "archived",
              "cc_index": "cc_index", "commoncrawl_index": "cc_index", "warc": "warc", "warc_record": "warc"}
CDX_COLUMNS = ("urlkey", "timestamp", "original", "mimetype", "statuscode", "digest", "length")
_WAYBACK = re.compile(r"^/web/(\d{14})(?:[a-z]{2}_)?/(.+)$")
_TS14 = re.compile(r"^\d{14}$")


class WaitingOnSamples(NotImplementedError):
    """The listing reader is not written: no sample of this shape has been seen (profiles before readers)."""


class NotOurs(ValueError):
    """A document this lane cannot place: the reason is the message (never a value of the document)."""


# ── what kind of document ────────────────────────────────────────────────────────────────────────────────────────

def record_url(record: dict):
    from support.mcpsource import record_url as ru
    return ru(record)


def content_type(record: dict) -> str:
    cap = record.get("capture") if isinstance(record.get("capture"), dict) else {}
    return str(record.get("content_type") or cap.get("content_type") or "").lower()


def recognise(record: dict, body: bytes | None = None) -> str:
    """The document's kind (one of KINDS), from its address and type first, the provider's word second, its first
    bytes last; NotOurs where none fits."""
    url = record_url(record) or ""
    p = urlsplit(url)
    host, path = p.netloc.lower(), p.path
    ctype = content_type(record)
    if isinstance(record.get("urlkey"), str) and isinstance(record.get("filename"), str):
        return "cc_index"                                   # one Common Crawl index row as the record
    if isinstance(record.get("urlkey"), str) and isinstance(record.get("original"), str):
        return "cdx"                                        # one Wayback CDX row as the record
    if host.endswith("web.archive.org") or host == "archive.org":
        if path.startswith("/cdx/"):
            return "cdx"
        if _WAYBACK.match(path):
            return "archived"
    if host == "index.commoncrawl.org" or re.search(r"/CC-MAIN-\d{4}-\d{2}-index", path):
        return "cc_index"
    if host in ("data.commoncrawl.org", "commoncrawl.s3.amazonaws.com") or "warc" in ctype or \
            re.search(r"\.warc(\.gz)?$", path):
        return "warc"
    if capture.host_of(host):
        if record.get(FIELDS["archive"]) and record.get(FIELDS["capture_timestamp"]):
            return "archived"                               # an archived copy named by fields, not by a replay address
        if "sitemap" in path.lower() and (path.lower().endswith((".xml", ".xml.gz")) or "xml" in ctype):
            return "sitemap"
        if "html" in ctype or not ctype:
            return "listing"
    word = KIND_WORDS.get(str(record.get(FIELDS["kind"]) or "").lower())
    if word:
        return word
    head = (body or b"")[:512].lstrip()
    if head.startswith(b"WARC/"):
        return "warc"
    if head.startswith(b"<?xml") and (b"<urlset" in head or b"<sitemapindex" in head):
        return "sitemap"
    raise NotOurs("not a directories document by address, type, the provider's kind or its first bytes")


# ── when the copy was made ───────────────────────────────────────────────────────────────────────────────────────

def ts14(s: str):
    """A Wayback or Common Crawl timestamp, `YYYYMMDDhhmmss`, as an aware UTC datetime; None where not one."""
    s = str(s or "").strip()
    if not _TS14.match(s):
        return None
    try:
        return dt.datetime.strptime(s, "%Y%m%d%H%M%S").replace(tzinfo=dt.timezone.utc)
    except ValueError:
        return None


def iso(s):
    """An ISO 8601 stamp as an aware datetime (UTC where it names no zone); None where not one."""
    if isinstance(s, dt.datetime):
        return s if s.tzinfo else s.replace(tzinfo=dt.timezone.utc)
    if not isinstance(s, str) or not re.match(r"^\d{4}-\d{2}-\d{2}", s):
        return None
    try:
        d = dt.datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def wayback_parts(url: str):
    """(capture time, original address) of a Wayback replay address `/web/<14 digits>[id_]/<original>`, else None."""
    p = urlsplit(url or "")
    if not (p.netloc.lower().endswith("web.archive.org") or p.netloc.lower() == "archive.org"):
        return None
    m = _WAYBACK.match(p.path + ("?" + p.query if p.query else ""))
    if not m:
        return None
    when, original = ts14(m.group(1)), m.group(2)
    if not original.startswith(("http://", "https://")):
        original = "http://" + original.lstrip("/")
    return (when, original) if when else None


def fetched_at(record: dict):
    cap = record.get("capture") if isinstance(record.get("capture"), dict) else {}
    return iso(cap.get("fetched_at")) or iso(record.get("fetched_at"))


def capture_at(kind: str, record: dict, body: bytes | None = None):
    """The time the copy was made (the dating rule, above). None where an archived copy names no capture time: the
    caller sets it aside, and never falls back to the fetch."""
    if kind == "archived":
        wp = wayback_parts(record_url(record) or "")
        if wp:
            return wp[0]
        v = record.get(FIELDS["capture_timestamp"])
        return ts14(v) or iso(v)
    if kind == "warc":
        head = warc_headers(body) if body else {}
        return iso(head.get("warc-date")) or ts14(record.get(FIELDS["capture_timestamp"])) or \
            iso(record.get(FIELDS["capture_timestamp"]))
    return fetched_at(record)                               # a live copy (listing, sitemap) or an index document


def archive_of(kind: str) -> str:
    return {"archived": "wayback", "cdx": "wayback", "warc": "commoncrawl", "cc_index": "commoncrawl"}.get(kind, "live")


def original_url(kind: str, record: dict, body: bytes | None = None):
    """The directory page's own address the copy is of (not the archive's replay address)."""
    if kind == "archived":
        wp = wayback_parts(record_url(record) or "")
        return wp[1] if wp else (record.get(FIELDS["original"]) or record_url(record))
    if kind == "warc":
        return warc_headers(body).get("warc-target-uri") if body else record.get(FIELDS["original"])
    return record_url(record)


# ── digests: the same bytes at another capture ───────────────────────────────────────────────────────────────────

def payload_digest(payload: bytes) -> str:
    """The digest the Wayback CDX and Common Crawl give a payload: SHA-1, base32, upper case."""
    return base64.b32encode(hashlib.sha1(payload).digest()).decode("ascii")


def norm_digest(d) -> str | None:
    """`sha1:ABC…` or `ABC…` -> `ABC…`; None where empty."""
    if not isinstance(d, str) or not d.strip():
        return None
    d = d.strip()
    return (d.split(":", 1)[1] if d.lower().startswith("sha1:") else d).upper()


def url_key(url: str) -> str | None:
    """An address compared across archives: scheme and `www.` dropped, host lower case, a trailing slash dropped,
    the query kept. Never published for a residential page (it can spell a name)."""
    if not url:
        return None
    p = urlsplit(url if "://" in url else "http://" + url)
    host = p.netloc.lower().split("@")[-1].split(":")[0]
    host = host[4:] if host.startswith("www.") else host
    path = unquote(p.path).rstrip("/") or "/"
    return host + path + ("?" + p.query if p.query else "")


# ── the index readers (published formats; written) ───────────────────────────────────────────────────────────────

@dataclass
class Copy:
    """A dated copy of a directory address, as an index names it."""
    url: str
    capture_at: dt.datetime
    archive: str
    digest: str | None
    status: int | None
    mime: str | None
    length: int | None = None
    warc_filename: str | None = None
    warc_offset: int | None = None


def _int(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def read_sitemap(body: bytes) -> list:
    """[(loc, lastmod or None, is_index)] of a sitemap or sitemap index (gzip or plain). `lastmod` is the
    publisher's claim, kept as text; it dates no copy."""
    if body[:2] == b"\x1f\x8b":
        body = gzip.decompress(body)
    root = ET.fromstring(body)
    is_index = root.tag.rsplit("}", 1)[-1] == "sitemapindex"
    out = []
    for el in root:
        loc = lastmod = None
        for c in el:
            t = c.tag.rsplit("}", 1)[-1]
            if t == "loc":
                loc = (c.text or "").strip()
            elif t == "lastmod":
                lastmod = (c.text or "").strip() or None
        if loc:
            out.append((loc, lastmod, is_index))
    return out


def _cdx_row(d: dict):
    when = ts14(d.get("timestamp"))
    url = d.get("original")
    if not (when and isinstance(url, str) and url):
        return None
    return Copy(url=url, capture_at=when, archive="wayback", digest=norm_digest(d.get("digest")),
                status=_int(d.get("statuscode")), mime=d.get("mimetype"), length=_int(d.get("length")))


def read_cdx(record: dict, body: bytes | None) -> list:
    """Wayback CDX rows: a record that is one row (its fields), or a body of rows, space-separated text in the
    default column order or JSON (`output=json`: the first row names the columns). A malformed row is skipped and
    counted by the caller (rows given minus copies made)."""
    if isinstance(record.get("urlkey"), str):
        c = _cdx_row(record)
        return [c] if c else []
    text = (body or b"").decode("utf-8", "replace").strip()
    if not text:
        return []
    out = []
    if text.startswith("["):
        rows = json.loads(text)
        if rows and all(isinstance(x, str) for x in rows[0]):
            head, rows = rows[0], rows[1:]
        else:
            head = list(CDX_COLUMNS)
        for r in rows:
            c = _cdx_row(dict(zip(head, r)))
            if c:
                out.append(c)
        return out
    for line in text.splitlines():
        parts = line.split()
        if len(parts) >= 7:
            c = _cdx_row(dict(zip(CDX_COLUMNS, parts[:7])))
            if c:
                out.append(c)
    return out


def _cc_row(d: dict):
    when = ts14(d.get("timestamp"))
    url = d.get("url")
    if not (when and isinstance(url, str) and url):
        return None
    return Copy(url=url, capture_at=when, archive="commoncrawl", digest=norm_digest(d.get("digest")),
                status=_int(d.get("status")), mime=d.get("mime") or d.get("mime-detected"),
                length=_int(d.get("length")), warc_filename=d.get("filename"), warc_offset=_int(d.get("offset")))


def read_cc_index(record: dict, body: bytes | None) -> list:
    """Common Crawl index rows: a record that is one row, or a body of rows, each a JSON object (`output=json`) or
    CDXJ (`<urlkey> <timestamp> {json}`)."""
    if isinstance(record.get("urlkey"), str) and isinstance(record.get("filename"), str):
        c = _cc_row(record)
        return [c] if c else []
    out = []
    for line in (body or b"").decode("utf-8", "replace").splitlines():
        line = line.strip()
        if not line:
            continue
        if not line.startswith("{"):
            parts = line.split(" ", 2)
            if len(parts) < 3:
                continue
            try:
                d = json.loads(parts[2])
            except ValueError:
                continue
            d.setdefault("timestamp", parts[1])
        else:
            try:
                d = json.loads(line)
            except ValueError:
                continue
        c = _cc_row(d)
        if c:
            out.append(c)
    return out


def _warc_bytes(body: bytes) -> bytes:
    return gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body


def warc_headers(body: bytes) -> dict:
    """The WARC record's own headers, names lower case; {} where the bytes are not a WARC record."""
    raw = _warc_bytes(body or b"")
    if not raw.startswith(b"WARC/"):
        return {}
    head = raw.split(b"\r\n\r\n", 1)[0].decode("utf-8", "replace")
    out = {}
    for line in head.split("\r\n")[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def warc_payload(body: bytes):
    """(http status, http headers lower case, payload bytes) of a WARC `response` record; None for any other type."""
    raw = _warc_bytes(body or b"")
    if warc_headers(raw).get("warc-type") != "response":
        return None
    block = raw.split(b"\r\n\r\n", 1)[1] if b"\r\n\r\n" in raw else b""
    if b"\r\n\r\n" not in block:
        return None
    http, payload = block.split(b"\r\n\r\n", 1)
    lines = http.decode("iso-8859-1").split("\r\n")
    m = re.match(r"^HTTP/\d(?:\.\d)?\s+(\d{3})", lines[0])
    headers = {}
    for line in lines[1:]:
        if ":" in line:
            k, v = line.split(":", 1)
            headers[k.strip().lower()] = v.strip()
    n = _int(warc_headers(raw).get("content-length"))
    if n is not None:                                        # the record's block ends where its length says
        payload = payload[: max(0, n - len(http) - 4)]
    return (int(m.group(1)) if m else None), headers, payload


# ── the listing reader (a STUB until the samples) ────────────────────────────────────────────────────────────────

@dataclass
class Listing:
    """One listing on one page, as printed. `kind` is residential or business: a listing the reader cannot prove a
    business is residential (its address is then a home address: flagged, never shown by a product)."""
    kind: str
    name: str
    address: str | None
    phone: str | None
    place: str                       # where on the page: "listing 3", never a value


def listing_shape(url: str, captured_at: dt.datetime | None = None) -> str:
    """Which page shape an address is: residential by name slug, residential by numbered detail, a business listing,
    a results page. WAITING: the shapes are recorded from the provider's samples (estate-directories-status@2026-12-06)."""
    raise WaitingOnSamples("listing shapes are recorded from the provider's samples first")


def read_listing_page(body: bytes, url: str, host: str, captured_at: dt.datetime | None = None) -> list:
    """[Listing] of one listing page's bytes (the raw page: live, a Wayback `id_` capture, or a WARC payload). The
    page's template changed over the years, so `captured_at` picks the template. WAITING on samples: raises
    WaitingOnSamples until a sample of each shape is recorded in the profile `directory-listing-page`."""
    raise WaitingOnSamples("no listing page has been seen; the parse is written from the samples")


# ── names and addresses compared ─────────────────────────────────────────────────────────────────────────────────

_ABBREV = {"st": "street", "rd": "road", "ave": "avenue", "av": "avenue", "dr": "drive", "pl": "place",
           "tce": "terrace", "cres": "crescent", "cr": "crescent", "ln": "lane", "hwy": "highway", "pde": "parade",
           "cl": "close", "gr": "grove", "sq": "square", "blvd": "boulevard", "mt": "mount"}


def fold(x: str) -> str:
    """Case, macrons, apostrophes and punctuation dropped; words kept in order."""
    x = unicodedata.normalize("NFKD", x or "")
    x = "".join(c for c in x if not unicodedata.combining(c)).lower().replace("'", "").replace("’", "")
    return " ".join(w for w in re.split(r"[^a-z0-9]+", x) if w)


def address_key(address: str | None) -> str | None:
    """An address compared: folded, the common street-type abbreviations spelled out. Held private: for a residential
    listing it is the home address itself."""
    if not address or not address.strip():
        return None
    return " ".join(_ABBREV.get(w, w) for w in fold(address).split()) or None


def party_key(kind: str, name: str) -> str:
    """A name as listed, folded, with its kind. Not an identity: who is the same person or business across names and
    places is the links lane's work (memory: alias ids, not entity ids)."""
    return f"{kind}/{fold(name)}"


#: a value that names a street address by its shape (ruling 102's flag); a company named for its address (a shape
#: followed by a legal ending) is the company's own name, not an address
_STREET = re.compile(r"\b\d{1,5}[A-Za-z]?(?:/\d+)?\s+(?:[A-ZĀĒĪŌŪa-zāēīōū][\w'’\-āēīōū]+\s+){1,3}(?:Street|St|Road|Rd|"
                     r"Avenue|Ave|Drive|Dr|Place|Pl|Terrace|Tce|Crescent|Cres|Lane|Ln|Highway|Hwy|Parade|Pde|Quay|Way|"
                     r"Grove|Close|Rise|Esplanade|Boulevard|Square|Mews|Heights|Track)\b", re.I)
_LEGAL = re.compile(r"\b(?:limited|ltd|incorporated|inc|trust|partnership)\b", re.I)
_PO_BOX = re.compile(r"\b(?:P\.?\s?O\.?\s+Box|Private\s+Bag|PO\s?Box)\s+\d+", re.I)


def names_address(value: str | None) -> bool:
    if not value:
        return False
    m = _STREET.search(value)
    if m and _LEGAL.search(value[m.end():]):
        return False
    return bool(m or _PO_BOX.search(value))
