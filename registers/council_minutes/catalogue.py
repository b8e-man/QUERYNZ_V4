"""The provider's council-meetings, catalogued from its own record metadata (track M4; Arthur, 6 December 2026: "we
will store all of it but we will only populate the estate with the minutes and agendas initially. Later we will add the
addenda so we need to have fields prepared for that when the time comes").

One row per provider record in `council_minutes.provider_documents`: doc_kind (minutes, agenda, attachment, other),
the provider's own word for it, meeting_key, parent_sha256, attachment_no, attachment_title, pages, bytes, and
read_state (every document starts `stored`; only a reader moves it). Filled from the record's own fields and its
document address; never from the document's text, and no model is asked: this is a listing, not a reading.

The record's shape. On 6 December 2026 `corpora()` did not list council-meetings and `records` answered "unknown
corpus" (the provider holds its backfill until we take it, hermes-armed@2026-12-06), so no record had been read. The
field names in `FIELDS` are PROVISIONAL: each prepared field takes the first of its candidate names the record carries,
and a field the record lacks stays NULL. When the first records land, record the shape in
support/mcpsource/shapes.json, put the provider's names first here, and say in spec.md which fields it fills.

    prepared_of(record) -> {doc_kind, provider_kind, meeting_key, parent_sha256, attachment_no, ...}
    catalogue(conn, schema, read_bytes) -> counts     each current record not yet catalogued at its version
"""
from __future__ import annotations

import re

from registers.council_minutes import capture, read

CORPUS = "council-meetings"
#: PROVISIONAL: our field -> the record's candidate names, the first present wins (dotted: a field of a block)
FIELDS = {
    "provider_kind": ("document_kind", "doc_kind", "document_type", "doc_type", "type", "kind"),
    "meeting_key": ("meeting_id", "meeting_key", "meeting.id", "meeting"),
    "parent_sha256": ("parent_sha256", "parent.sha256", "parent_document_sha256"),
    "attachment_no": ("attachment_no", "attachment_number", "attachment_index", "item_number"),
    "attachment_title": ("attachment_title", "attachment_name", "title"),
    "pages": ("pages", "page_count", "capture.pages"),
    "bytes": ("capture.bytes", "bytes", "size"),
}
#: the provider's word -> our kind, by the first pattern it matches (an attachment's word is matched first: "agenda
#: attachment" is an attachment)
KIND_WORDS = (("attachment", re.compile(r"attach|appendi|annex|enclos|supporting|addend", re.I)),
              ("minutes", re.compile(r"minute", re.I)),
              ("agenda", re.compile(r"agenda|order paper", re.I)))
#: an InfoCouncil file name's type (provider.TYPE_KIND's letters): ATT and MAT are the agenda's and the minutes'
#: attachments
TYPE_KIND = {"AGN": "agenda", "MIN": "minutes", "ATT": "attachment", "MAT": "attachment"}
_SHA = re.compile(r"^[0-9a-f]{64}$")


def field(record: dict, names):
    """The first of `names` the record carries with a value (a dotted name reads a block's field)."""
    for n in names:
        v = record
        for part in n.split("."):
            v = v.get(part) if isinstance(v, dict) else None
        if v not in (None, "", [], {}):
            return v
    return None


def kind_of(word, url: str = None) -> str:
    """minutes, agenda, attachment or other: from the provider's word, else from an InfoCouncil address's type."""
    if isinstance(word, str):
        for k, pat in KIND_WORDS:
            if pat.search(word):
                return k
    if url:
        from registers.council_minutes import provider
        ic = provider._infocouncil(url)
        parts = read.file_parts(ic[2]) if ic else None
        if parts and parts[2] in TYPE_KIND:
            return TYPE_KIND[parts[2]]
    return "other"


def _int(v):
    if isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v if v >= 0 else None
    if isinstance(v, str) and v.strip().isdigit():
        return int(v.strip())
    return None


def _text(v):
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return str(v)
    return " ".join(v.split()) if isinstance(v, str) and v.strip() else None


def meeting_of(record: dict):
    """The meeting's key: the provider's own where the record names one, else the lane's key (provider.entry_of: the
    InfoCouncil host and the file's committee code and date, or provider/<council>/<date>/<body>), else None."""
    mk = field(record, FIELDS["meeting_key"])
    if isinstance(mk, dict):
        mk = mk.get("id") or mk.get("key")
    if isinstance(mk, (str, int)) and not isinstance(mk, bool) and str(mk).strip():
        return f"{CORPUS}/{str(mk).strip()}"
    from registers.council_minutes import provider
    try:
        e = provider.entry_of(record)
    except provider.NotTheShape:
        return None
    if e.get("code"):
        return f"{e['host']}/{e['code']}/{e['meeting_date'].isoformat()}"
    return provider._provider_key(e)


def prepared_of(record: dict) -> dict:
    """The prepared fields of one record, from its metadata alone; a field it lacks is None."""
    from support.mcpsource import file_pointer, record_url
    url = record_url(record)
    fp = file_pointer(record)
    cap = record.get("capture") if isinstance(record.get("capture"), dict) else {}
    sha = fp[2] if fp else next((s for s in (cap.get("sha256"), record.get("sha256"))
                                 if isinstance(s, str) and _SHA.match(s)), None)
    word = field(record, FIELDS["provider_kind"])
    kind = kind_of(word, url)
    parent = field(record, FIELDS["parent_sha256"])
    title = field(record, FIELDS["attachment_title"]) if kind == "attachment" else None
    return {"sha256": sha, "url": url, "doc_kind": kind, "provider_kind": _text(word),
            "meeting_key": meeting_of(record),
            "parent_sha256": parent if isinstance(parent, str) and _SHA.match(parent) else None,
            "attachment_no": _text(field(record, FIELDS["attachment_no"])) if kind == "attachment" else None,
            "attachment_title": _text(title), "pages": _int(field(record, FIELDS["pages"])),
            "bytes": _int(field(record, FIELDS["bytes"]))}


COLUMNS = ("record_id", "record_sha256", "seq", "sha256", "url", "doc_kind", "provider_kind", "meeting_key",
           "parent_sha256", "attachment_no", "attachment_title", "pages", "bytes")


def catalogue(conn, schema: str = capture.SCHEMA, read_bytes=None, rows=None, log=None,
              pull_schema: str = "mcpsource") -> dict:
    """Each current record of the corpus (the version the pull saw last) not catalogued at that version, read from the
    store (its JSON, never its file) into `provider_documents`; read_state untouched on an update. `rows`: the pull's
    arrivals (support.mcpsource.reads.arrivals), for the tests. Returns counts, and `empty`: per prepared field, the
    rows written with it NULL."""
    import json
    if read_bytes is None:
        from support.docstore.landing import read_bytes
    if rows is None:
        from support.mcpsource import reads
        rows = reads.arrivals(conn, [CORPUS], pull_schema)
    T = capture.table(schema, "provider_documents")
    by_record: dict = {}
    for corpus, seq, rsha, url, landed_at, fsha, fstate in rows:      # oldest first
        by_record.pop(rsha, None)
        by_record[rsha] = seq                                         # kept in the order last seen
    done = {r[0] for r in conn.execute(f"SELECT record_sha256 FROM {T}")}
    out = {"records": len(by_record), "written": 0, "already": 0, "unreadable": 0,
           "empty": {k: 0 for k in COLUMNS[3:] if k not in ("doc_kind",)}, "kinds": {}}
    write = []
    newest: dict = {}
    for rsha, seq in by_record.items():
        if rsha in done:
            out["already"] += 1
            continue
        try:
            rec = json.loads(read_bytes(rsha))
        except (OSError, ValueError):
            out["unreadable"] += 1
            continue
        rid = str(rec.get("id") or "")
        if not rid:
            out["unreadable"] += 1
            continue
        p = prepared_of(rec)
        newest[rid] = dict(p, record_id=rid, record_sha256=rsha, seq=seq)     # the version seen last wins
    for row in newest.values():
        write.append(tuple(row.get(c) for c in COLUMNS))
        out["kinds"][row["doc_kind"]] = out["kinds"].get(row["doc_kind"], 0) + 1
        for k in out["empty"]:
            if row.get(k) is None:
                out["empty"][k] += 1
    if write:
        sets = ", ".join(f"{c} = EXCLUDED.{c}" for c in COLUMNS[1:]) + ", catalogued_at = now()"
        with conn.transaction():
            with conn.cursor() as cur:
                cur.executemany(f"INSERT INTO {T} ({', '.join(COLUMNS)}) VALUES ({', '.join(['%s'] * len(COLUMNS))}) "
                                f"ON CONFLICT (record_id) DO UPDATE SET {sets}", write)
    out["written"] = len(write)
    if log:
        log(f"council_minutes: catalogue: {out['written']} provider documents written ({out['kinds']}), "
            f"{out['already']} already, {out['unreadable']} unreadable; empty fields {out['empty']}")
    return out
