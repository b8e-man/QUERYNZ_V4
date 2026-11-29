"""The reading of the `parliament-diaries` records (profile `mcp-diary-entry`, v1).

A document is one record of the ingest MCP's `parliament-diaries` corpus as
support/mcpsource landed it: the record's JSON, keys sorted, without its
`seq`. Each record is one meeting or event of a minister's monthly diary
release (a Beehive proactive release, a PDF), which Arthur's provider read
from the PDF on its own box, outside the estate (ruling 78). The reading
takes the provider's fields as served: no model, no inference, nothing
fetched, nothing looked up. Where the MCP has served a record more than
once with different bytes, the entry is read from the version the pull saw
last (`items` come in the order the pull landed them; never the highest
`seq`), and the others are kept in `files` as older versions.

    read(items, get_bytes)   items: [(sha256, seq or None, record id or None)] → Result

What the reading keeps, and what it holds back:

  - names as the release prints them (the minister, who attended), a public
    role at most beside a name, nothing resolved or linked (that is product
    (b), after links);
  - the release's own withholdings ("Withheld under s9(2)(f)(iv)", "Withheld
    under OIA") kept as released, and each entry's withheld fields counted;
  - the location, the meeting and who attended as released, nothing held
    back or masked (ruling 102: hard limit 15 binds the products, not the
    published views); beside them the flags a product applies the limit by,
    set here by the value's shape: `location_names_home` (the release's words
    name a home or residence), `location_street_only` (a street address with
    no place of business named), `meeting_names_address` and
    `attendees_names_address` (a street address in either);
  - the provider's `text` (its own join of the fields) goes to the private
    table only.

The release (one per `source_url`) is the PDF: its minister, the month, the
PDF's address where the provider served one (most serve the Beehive's file
address; some serve a file name only, and then no address is made up), and
its entry count.
"""
import datetime as dt
import json
import re
import urllib.parse
from dataclasses import dataclass, field

#: 3 (29 November 2026): a release's dates the provider read month for day are put right (`unswapped`); the date as
#: served stays in `date_as_released`
READER = "registers.ministers_diaries.read 4"
PROFILE = "mcp-diary-entry"
PROFILE_VERSION = 4       # v4, 29 November 2026: the provider's `_correction` (its re-read of the day/month releases, estate-diaries-day-month@2026-11-29); v3, 24 November 2026: the provider's `sha256` and `pdf_fetched_at` (v2, 4 November: `file`, `path`, `capture.path`)
SOURCE_NOTE = ("one meeting of a minister's monthly diary release (a Beehive proactive release), read from the "
               "release PDF by Arthur's provider off-estate and served by the query-nz ingest MCP (ruling 78); the "
               "estate never fetched the PDF")
PDF_HOST = "https://www.beehive.govt.nz/"
KNOWN = ("id", "rowid", "minister", "portfolio", "date", "year", "time", "meeting", "location", "attendees",
         "source_url", "_collected", "updated_at", "capture", "text", "file", "path", "file_uri",
         "sha256", "pdf_fetched_at", "_correction")      # the release PDF's hash and fetch time (provenance, asked 14 Nov, served 20 Nov)
CAPTURE = ("_collected", "source_url", "path", "sha256")
FIELDS = ("portfolio", "time", "meeting", "location", "attendees")      # where a withholding is looked for
FLAGS = ("location_names_home", "location_street_only", "meeting_names_address", "attendees_names_address")
MONTHS = ("january", "february", "march", "april", "may", "june", "july", "august", "september", "october",
          "november", "december")

# A withholding the release prints in place of what it held back (Official Information Act 1982, ss 6, 9, 18)
WITHHELD = re.compile(r"\bwithheld\b|\bredacted\b|(?:\b|(?<=[sS]))9\s*\)?\s*\(\s*2\s*\)\s*\(\s*[a-k]\s*\)|"
                      r"\b(?:s|section)\s*\.?\s*6\s*\(\s*[a-d]\s*\)", re.I)
# A location that names a home, whatever else it says
HOME = re.compile(r"\bhome\b|\bresidences?\b|\bhomestead\b|\bprivate\s+(?:address|property|dwelling)\b|"
                  r"[’']s\s+(?:house|place|property|farm)\b", re.I)
# A street address: a number, one to three capitalised words, a street word
STREET = re.compile(r"\b\d{1,5}[A-Za-z]?(?:\s*[-/]\s*\d{1,5}[A-Za-z]?)?,?\s+(?:[A-ZĀĒĪŌŪ][\w'’.-]*\s+){1,3}"
                    r"(?:Street|St|Road|Rd|Avenue|Ave|Terrace|Tce|Drive|Dr|Place|Pl|Crescent|Cres|Lane|Ln|Way|Grove|"
                    r"Quay|Highway|Hwy|Parade|Square|Sq|Esplanade|Rise|Close|Boulevard|Blvd|Mews|Court|Ct)\b\.?")
# A place of business named beside a street address (outside the address itself): the location is then not street-only
BUSINESS = re.compile(r"\b(?:Ltd|Limited|Inc|Incorporated|Council|Offices?|Buildings?|House|Centre|Center|School|"
                      r"College|Kura|Hotel|University|Hospital|Marae|Ministry|Department|Embassy|Commission|Club|Hall|"
                      r"Church|Station|Port|Airport|Library|Museum|Courts?|Tower|Plaza|Trust|Group|Parliament|Beehive|"
                      r"Wharf|Studios?|Restaurant|Cafe|Café|Bar|Theatre|Stadium|Park|Factory|Plant|Mill|Mine|Base|Camp|"
                      r"Police|Prison|Clinic|Society|Association|Institute|Foundation|Chambers|Board|Authority|Agency|"
                      r"Services?|Company|Lodge|Venue|Conference|Room|Suite|Level|Floor|Arena|Pavilion|Gallery|Hub|"
                      r"Campus|Academy|Polytechnic|Wānanga|Wananga|Terminal|Headquarters|HQ)\b")


@dataclass
class Result:
    entries: list = field(default_factory=list)
    releases: list = field(default_factory=list)
    private: list = field(default_factory=list)        # (key, text): the provider's text, private
    files: list = field(default_factory=list)          # (sha256, record id, seq, status)
    set_aside: list = field(default_factory=list)      # (item, stage, reason)
    attendees: list = field(default_factory=list)      # one per attendee of an entry (attendees.split)
    attendees_set_aside: list = field(default_factory=list)  # (entry key, reason): an attendees text not split
    counts: dict = field(default_factory=dict)


def _stamp(sha: str, place: str, loaded_at: str) -> dict:
    return {"document": sha, "page": 1, "place": place, "read_from": "text", "reader": READER, "profile": PROFILE,
            "profile_version": PROFILE_VERSION, "loaded_at": loaded_at}


def _str(v):
    return v.strip() if isinstance(v, str) and v.strip() else None


def _iso_date(v):
    if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v.strip()):
        return None
    try:
        return dt.date.fromisoformat(v.strip()).isoformat()
    except ValueError:
        return None


def recognise(rec) -> str:
    """'' when the document is this profile's shape, else why not."""
    if not isinstance(rec, dict):
        return "not a JSON object"
    if not _str(str(rec.get("id")) if rec.get("id") is not None else None):
        return "no id"
    if not _str(rec.get("source_url")):
        return "no source_url: no release to place it in"
    if not _str(rec.get("minister")):
        return "no minister"
    for f in FIELDS + ("date", "year", "text"):
        if rec.get(f) is not None and not isinstance(rec[f], str):
            return f"`{f}` is not text"
    return ""


def unread(rec: dict) -> list:
    out = set(rec) - set(KNOWN)
    if isinstance(rec.get("capture"), dict):
        out |= {f"capture.{k}" for k in rec["capture"] if k not in CAPTURE}
    return sorted(out)


def withheld(rec: dict) -> list:
    """The fields in which the release prints a withholding, in field order."""
    return [f for f in FIELDS if WITHHELD.search(rec.get(f) or "")]


def location_flags(location) -> tuple:
    """(names a home, a street address with no place of business named) for
    the location as released. A withholding is the release's own and is
    neither."""
    loc = _str(location)
    if loc is None or WITHHELD.search(loc):
        return False, False
    home = bool(HOME.search(loc))
    return home, not home and bool(STREET.search(loc)) and not BUSINESS.search(STREET.sub(" ", loc))


def names_address(v) -> bool:
    """A street address anywhere in the value (the meeting, the attendees)."""
    s = _str(v)
    return bool(s and STREET.search(s))


def release_parts(source_url: str) -> dict:
    """The PDF's address (only where the provider served one on the Beehive's
    host), its file name, the site's upload folder (`YYYY-MM`) and the month
    the file name gives (`YYYY-MM`), each None where not given."""
    s = source_url.strip()
    url = s if s.startswith(PDF_HOST) else None
    name = urllib.parse.unquote(s.rsplit("/", 1)[-1])
    folder = re.search(r"/files/(\d{4}-\d{2})/", s) if url else None
    named = {f"{y}-{MONTHS.index(mo.lower()) + 1:02d}"
             for mo, y in re.findall(r"\b(" + "|".join(MONTHS) + r")[\s_.,-]*((?:19|20)\d{2})\b", name, re.I)}
    return {"pdf_url": url, "file_name": name, "upload_folder": folder.group(1) if folder else None,
            "month_named": named.pop() if len(named) == 1 else None}     # a span of months names no one month


def _bump(n: dict, k: str, by: int = 1) -> None:
    n[k] = n.get(k, 0) + by


def read_one(sha: str, rec: dict, seq, versions: int, out: Result, loaded_at: str) -> None:
    n = out.counts
    key = str(rec["id"]).strip()
    home, street_only = location_flags(rec.get("location"))
    in_meeting, in_attendees = names_address(rec.get("meeting")), names_address(rec.get("attendees"))
    w = withheld(rec)
    on = _iso_date(rec.get("date"))
    for k, flag in zip(FLAGS, (home, street_only, in_meeting, in_attendees)):
        if flag:
            _bump(n, k)
    if w:
        _bump(n, "entries with a withholding")
    if rec.get("date") is not None and on is None:
        _bump(n, "dates not ISO")
    year = _str(rec.get("year"))
    if on and year and year != on[:4]:
        _bump(n, "years that are not the date's")
    cap = rec.get("capture") if isinstance(rec.get("capture"), dict) else {}
    if cap.get("source_url") is not None and cap.get("source_url") != rec["source_url"]:
        _bump(n, "capture blocks naming another source_url")
    if cap.get("path") is not None and rec.get("path") is not None and cap["path"] != rec["path"]:
        _bump(n, "capture blocks naming another path")
    out.entries.append({
        "key": key, "release": rec["source_url"].strip(), "rowid": rec.get("rowid") if isinstance(rec.get("rowid"), int) else None,
        "minister": _str(rec.get("minister")), "portfolio": _str(rec.get("portfolio")), "entry_on": on,
        "date_as_released": _str(rec.get("date")), "year": year, "time": _str(rec.get("time")),
        "meeting": _str(rec.get("meeting")), "attendees": _str(rec.get("attendees")),
        "location": _str(rec.get("location")), "location_names_home": home, "location_street_only": street_only,
        "meeting_names_address": in_meeting, "attendees_names_address": in_attendees, "withheld": w,
        "collected_at": _str(rec.get("_collected")) or _str(cap.get("_collected")),
        "updated_at": _str(rec.get("updated_at")),
        "provider_file": _str(rec.get("file")), "provider_path": _str(rec.get("path")),
        "provider_file_uri": _str(rec.get("file_uri")),
        "capture_path": _str(cap.get("path")),
        "provider_corrected": rec.get("_correction") is True,
        "text_words": len(rec["text"].split()) if isinstance(rec.get("text"), str) else 0,
        "fields_unread": unread(rec), "versions": versions, "seq": seq, "source_note": SOURCE_NOTE,
        **_stamp(sha, "record", loaded_at)})
    out.private.append((key, rec.get("text") if isinstance(rec.get("text"), str) else None))
    attendees_of(out.entries[-1], out)


def attendees_of(e: dict, out: Result) -> None:
    """The entry's attendees, one row each (attendees.split), cited to the entry's document; or the entry set aside
    from the split, with the reason."""
    from registers.ministers_diaries import attendees as A
    rows, why = A.split(e["attendees"])
    if why:
        out.attendees_set_aside.append((e["key"], why))
        return
    for r in rows:
        out.attendees.append({**r, "key": f"{e['key']}/{r['position']}", "entry": e["key"],
                              **{k: e[k] for k in ("document", "page", "read_from", "profile", "profile_version",
                                                   "loaded_at")},
                              "place": f"record: attendees, attendee {r['position']}", "reader": A.READER})


def releases_of(entries: list, loaded_at: str) -> list:
    """One release per `source_url`: its minister (as the entries name them;
    more than one is counted, never chosen silently), portfolios in order of
    first appearance, the month, the PDF's address, and its entry count. It
    cites the document of its first entry (lowest rowid, then key)."""
    by = {}
    for e in entries:
        by.setdefault(e["release"], []).append(e)
    out = []
    for src, es in by.items():
        es = sorted(es, key=lambda e: (e["rowid"] is None, e["rowid"] or 0, e["key"]))
        ministers = list(dict.fromkeys(e["minister"] for e in es if e["minister"]))
        portfolios = list(dict.fromkeys(e["portfolio"] for e in es if e["portfolio"]))
        days = sorted(e["entry_on"] for e in es if e["entry_on"])
        months = sorted({d[:7] for d in days})
        parts = release_parts(src)
        out.append({
            "key": src, "source_url": src, **parts, "minister": ministers[0] if ministers else None,
            "ministers_named": len(ministers), "portfolios": portfolios,
            "entries_month": months[0] if len(months) == 1 else None, "months": len(months),
            "month": parts["month_named"] or (months[0] if len(months) == 1 else None),
            "first_on": days[0] if days else None, "last_on": days[-1] if days else None,
            "entries": len(es), "withheld_entries": sum(1 for e in es if e["withheld"]),
            "locations_flagged": sum(1 for e in es if e["location_names_home"] or e["location_street_only"]),
            "source_note": SOURCE_NOTE, **_stamp(es[0]["document"], f"release of {len(es)} entries; first entry {es[0]['key']}",
                                                 loaded_at)})
    return out


#: the share of a release's entries that must fall in its named month once its swapped dates are put right
UNSWAP_INSIDE = 0.9


def unswapped(entries: list, counts: dict = None) -> list:
    """The entries with the dates the provider read month for day put right, release by release (29 November 2026:
    "September 2025.pdf" served 4 September as 2025-04-09, every day of the 1st to the 12th as the 9th of a month; its
    13th to 30th, which no month can hold, were not served at all). A release whose file name gives one month
    (`release_parts` month_named) is put right when at least two of its entries lie outside that month, sit on the
    day that is the month's number in its year, and come into the month with day and month exchanged, and when, so
    exchanged, nine in ten of the release's dated entries lie in the month. Only those entries change; `date_as_released`
    keeps what was served. A release of several months, or one whose entries are elsewhere for another reason, is left
    as served."""
    by: dict = {}
    for e in entries:
        by.setdefault(e["release"], []).append(e)
    for src, es in by.items():
        month = release_parts(src)["month_named"]
        dated = [e for e in es if e["entry_on"]]
        if not month or not dated:
            continue
        y, m = int(month[:4]), int(month[5:7])
        swap = {}
        for e in dated:
            d = dt.date.fromisoformat(e["entry_on"])
            if (d.year, d.month) == (y, m) or d.year != y or d.day != m:
                continue
            try:
                swap[e["key"]] = dt.date(y, m, d.month).isoformat()
            except ValueError:
                continue
        inside = sum(1 for e in dated if swap.get(e["key"], e["entry_on"])[:7] == month)
        if len(swap) < 2 or inside < UNSWAP_INSIDE * len(dated):
            continue
        for e in es:
            if e["key"] in swap:
                e["entry_on"] = swap[e["key"]]
        if counts is not None:
            _bump(counts, "dates read month for day, put right", len(swap))
            _bump(counts, "releases with dates put right")
    return entries


def read(items, get_bytes, loaded_at: str = None) -> Result:
    """Every document in `items` (in the order the pull saw them) read or set
    aside, then the releases built from the entries. A document's record id is
    its own `id`; where `items` names one too, the two must agree."""
    loaded_at = loaded_at or dt.datetime.now().astimezone().isoformat(timespec="seconds")
    out = Result()
    newest, last, order, named = {}, {}, [], {}
    for pos, (sha, seq, rid) in enumerate(items):
        if sha not in newest:
            order.append(sha)
        newest[sha], last[sha] = seq, pos
        if rid is not None:
            named.setdefault(sha, set()).add(str(rid))
    by_record = {}
    for sha in order:
        try:
            rec = json.loads(get_bytes(sha))
        except (OSError, ValueError) as e:
            out.set_aside.append((sha, "open", f"{type(e).__name__}: {str(e)[:200]}"))
            out.files.append((sha, None, newest[sha], "set aside"))
            continue
        why = recognise(rec)
        if not why and named.get(sha) and named[sha] != {str(rec["id"]).strip()}:
            why = "the arrival names another record"
        if why:
            out.set_aside.append((sha, "recognise", why))
            out.files.append((sha, str(rec["id"]) if isinstance(rec, dict) and rec.get("id") is not None else None,
                              newest[sha], "set aside"))
            continue
        by_record.setdefault(str(rec["id"]).strip(), []).append((last[sha], sha, rec))
    for rid, versions in by_record.items():
        versions.sort(key=lambda v: v[0])           # the version the pull saw last is the record's current one
        _, sha, rec = versions[-1]
        read_one(sha, rec, newest[sha], len(versions), out, loaded_at)
        out.files.append((sha, rid, newest[sha], "read"))
        out.files += [(s, rid, newest[s], "older version") for _, s, _ in versions[:-1]]
    unswapped(out.entries, out.counts)
    out.releases = releases_of(out.entries, loaded_at)
    out.counts.update({k: out.counts.get(k, 0) for k in FLAGS})        # the flagged entries, by key, zero included
    out.counts.update({"documents": len(order), "entries": len(out.entries), "releases": len(out.releases),
                       "older versions": sum(len(v) - 1 for v in by_record.values()),
                       "ministers": len({e["minister"] for e in out.entries}),
                       "withheld fields": sum(len(e["withheld"]) for e in out.entries),
                       "set aside": len(out.set_aside), "attendee rows": len(out.attendees),
                       "attendees set aside": len(out.attendees_set_aside)})
    return out
