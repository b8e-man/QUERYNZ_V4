"""Panoptic's ministers' diaries domain (Arthur, 4 December 2026; docs/research/panoptic-plan-2026-12-04.md).

A story is one diary entry, a meeting: the minister, who attended, what it was about, from the release the entry is
in. Reads `pub.minister_diary_entries`, `pub.minister_diary_attendees` and `pub.minister_diary_releases` only, through
parameterised SQL. A story is placed by `entry_on`, the meeting's day; the section is the minister, as released.

Diaries are released monthly and in arrears, so the last week is usually empty. When the window holds nothing,
`stories` returns [] and `empty(conn, since, until, f)` says what the newest release covers to; `newest(conn)` is
that day.

What never reaches a story: the location (never read into a story or a filter: the lane flags a location that names a
home or a bare street); the meeting text where the lane flags a street address in it (`meeting_names_address`); the
attendees, as text or as names, where it flags one in them (`attendees_names_address`). The name and word filters read
only the texts a story could show, so no filter can be used to probe a withheld text.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import re

from products.board.panoptic.domain import Domain, Filter, Name, Story

DATE_COLUMN = "minister_diary_entries.entry_on: the meeting's day as the release prints it"

LIMITS = ("Ministers' diaries are released monthly, a month or more in arrears (the newest release, loaded 4 December "
          "2026, ends on 31 August 2026), so the last weeks are empty until a release covers them; an empty window "
          "says what the newest release covers to. Each meeting is as the release prints it: a field the release "
          "withholds stays withheld, the location is never shown, and a meeting or attendee text the lane flags as "
          "naming a street address is left out. The place filter is not applied (it would read the location).")

GENERIC = {"attendees", "organiser", "organisers", "officials", "-", "staff", "media", "invited guests", "guests",
           "multi ministers", "multi-ministers", "ministers", "office staff"}
WITHHELD_MEETING = "a meeting (its text names a street address and is not shown here)"
HEADLINE_NAMES = 3


def _rows(conn, sql: str, params) -> list[dict]:
    cur = conn.execute(sql, params)
    names = [getattr(d, "name", None) or d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def _like(s: str) -> str:
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _has(text, needle: str) -> bool:
    return bool(needle) and needle.lower() in (text or "").lower()


def _day(d) -> str:
    return f"{d.day} {d:%B %Y}" if d else ""


def _doc(sha, page=None) -> str:
    if not sha:
        return ""
    n = int(page) if isinstance(page, int) else 0
    return f"/doc/{sha}" + (f"#page={n}" if n > 0 else "")


def entries(conn, since, until, minister="", portfolio="", name="", q="", limit=500) -> list[dict]:
    """The window's entries with their release's document; the name and word filters read the meeting and the attendees
    only where the lane has not flagged an address in them."""
    sql, params = "", []
    if minister:
        sql += " AND e.minister = %s"
        params.append(minister)
    if portfolio:
        sql += " AND e.portfolio ILIKE %s"
        params.append(_like(portfolio))
    if name:
        sql += " AND (e.attendees ILIKE %s AND NOT coalesce(e.attendees_names_address, false))"
        params.append(_like(name))
    if q:
        sql += (" AND ((e.meeting ILIKE %s AND NOT coalesce(e.meeting_names_address, false)) OR "
                "(e.attendees ILIKE %s AND NOT coalesce(e.attendees_names_address, false)))")
        params += [_like(q)] * 2
    return _rows(conn,
                 "SELECT e.key, e.release, e.minister, e.portfolio, e.entry_on, e.time, e.meeting, e.attendees, "
                 "e.withheld, e.meeting_names_address, e.attendees_names_address, e.document AS entry_document, "
                 "r.document, r.page, r.month, r.file_name FROM pub.minister_diary_entries e "
                 "LEFT JOIN pub.minister_diary_releases r ON r.key = e.release WHERE e.entry_on BETWEEN %s AND %s"
                 + sql + " ORDER BY e.entry_on DESC, e.minister, e.key LIMIT %s", [since, until] + params + [limit])


def attendees(conn, keys: list) -> dict[str, list[dict]]:
    """Each entry's attendees as the lane folded them, in their order; none for an entry whose attendees name an address."""
    if not keys:
        return {}
    out: dict[str, list[dict]] = {}
    for r in _rows(conn, "SELECT entry, position, attendee, kind, crown, attendees_names_address "
                         "FROM pub.minister_diary_attendees WHERE entry = ANY(%s) ORDER BY entry, position", [list(keys)]):
        out.setdefault(r["entry"], []).append(r)
    return out


def newest(conn) -> dt.date | None:
    """The last meeting day the newest release covers."""
    r = _rows(conn, "SELECT max(last_on) AS last_on FROM pub.minister_diary_releases", [])
    return r[0]["last_on"] if r else None


def empty(conn, since=None, until=None, f=None) -> str:
    """What an empty window says, instead of an empty page."""
    d = newest(conn)
    return f"No meetings in this window: the newest release covers to {_day(d)}." if d else "No diary release is held."


def _names(e: dict, att: list[dict]) -> tuple:
    if e.get("attendees_names_address"):
        return ()
    out, seen = [], set()
    for a in sorted(att, key=lambda a: (bool(a.get("crown")), a.get("position") or 0)):
        if a.get("attendees_names_address") or a.get("kind") not in ("person", "organisation", "crown"):
            continue
        t = (a.get("attendee") or "").strip()
        if not t or t.lower() in GENERIC or t.lower() in seen:
            continue
        seen.add(t.lower())
        out.append(Name(t, "person" if a["kind"] == "person" else "organisation"))
    return tuple(out[:8])


def story(e: dict, att: list[dict]) -> Story:
    minister = (e.get("minister") or "A minister").strip()
    meeting = WITHHELD_MEETING if e.get("meeting_names_address") else ((e.get("meeting") or "").strip() or "a meeting")
    names = _names(e, att)
    who = ", ".join(n.text for n in names[:HEADLINE_NAMES]) + (" and others" if len(names) > HEADLINE_NAMES else "")
    redundant = who and all(n.text.lower() in meeting.lower() for n in names[:HEADLINE_NAMES])
    headline = f"{minister} met {who} about {meeting}" if who and not redundant else f"{minister}: {meeting}"
    withheld = [w for w in (e.get("withheld") or []) if w]
    blurb = " · ".join(x for x in (e.get("portfolio") or "", (e.get("time") or "").strip(), _day(e.get("entry_on")),
                                   ("the release withholds: " + ", ".join(withheld)) if withheld else "") if x)
    return Story(key=e["key"], on=e["entry_on"], inspect=f"minister_diary_entries:{e['key']}", headline=headline, blurb=blurb, section=minister,
                 names=(Name(minister, "person"),) + names[:7],
                 source=_doc(e.get("document") or e.get("entry_document"), e.get("page")),
                 source_label=("diary release" + (f", {e['month']}" if e.get("month") else "")
                               + (f" ({e['file_name']})" if e.get("file_name") else "")),
                 tags=(("minister", minister),) + ((("portfolio", e["portfolio"]),) if e.get("portfolio") else ()))


def _keep(s: Story, e: dict, f: dict, since: dt.date, until: dt.date) -> bool:
    """The filters again, on what the story shows: a story is never kept by a text it does not show."""
    minister, portfolio = (f.get("minister") or "").strip(), (f.get("portfolio") or "").strip()
    name, q = (f.get("name") or "").strip(), (f.get("q") or "").strip()
    shown_att = "" if e.get("attendees_names_address") else (e.get("attendees") or "")
    shown_meet = "" if e.get("meeting_names_address") else (e.get("meeting") or "")
    return (since <= s.on <= until
            and (not minister or (e.get("minister") or "") == minister)
            and (not portfolio or _has(e.get("portfolio"), portfolio))
            and (not name or _has(shown_att, name))
            and (not q or _has(shown_meet, q) or _has(shown_att, q)))


def stories(conn, since: dt.date, until: dt.date, f: dict, limit: int) -> list[Story]:
    return [s for s, _ in _pairs(conn, since, until, f, limit)]


def _pairs(conn, since: dt.date, until: dt.date, f: dict, limit: int) -> list[tuple]:
    """[(Story, its entry row)], the filters applied."""
    f = f or {}
    rows = entries(conn, since, until, (f.get("minister") or "").strip(), (f.get("portfolio") or "").strip(),
                   (f.get("name") or "").strip(), (f.get("q") or "").strip(), limit)
    att = attendees(conn, [e["key"] for e in rows if not e.get("attendees_names_address")])
    out = []
    for e in rows:
        s = story(e, att.get(e["key"], []))
        if _keep(s, e, f, since, until):
            out.append((s, e))
    return out[:limit]


def ministers(conn) -> list[tuple[str, str]]:
    return [(r["minister"], r["minister"]) for r in
            _rows(conn, "SELECT DISTINCT minister FROM pub.minister_diary_releases WHERE coalesce(minister, '') <> '' "
                        "ORDER BY minister", [])]


#: the diary itself, one story per meeting: the Diary tab (Arthur, 5 December 2026)
DIARY = Domain(key="diaries", label="Ministers' diaries · Diary", date_column=DATE_COLUMN, stories=stories,
               filters=(Filter("minister", "Minister", "choice", ministers), Filter("portfolio", "Portfolio", "text")),
               limits=LIMITS, empty=empty, common=("name", "q"))


#: the default page, every minister's meetings day by day (Arthur, 5 December 2026: "change the sections in minister
#: diaries to days and list the meetings by day including all ministers"): about 70 meetings a released weekday
DAY_WINDOW, DAY_LIMIT = 7, 1500
TIME = re.compile(r"(\d{1,2})(?:[:.](\d{2}))?\s*([ap])\.?m\b", re.I)
TIME24 = re.compile(r"\b([01]?\d|2[0-3])[:.]?([0-5]\d)\b")


def minutes(time) -> int:
    """The meeting's start as minutes after midnight, from the release's printed time ("9:30am", "2.15 pm - 3pm",
    "14:00", "0800 - 0830"); a time that cannot be read sorts after every read one."""
    t = (time or "").strip()
    m = TIME.search(t)
    if m:
        h = int(m.group(1)) % 12 + (12 if m.group(3).lower() == "p" else 0)
        return h * 60 + int(m.group(2) or 0)
    m = TIME24.search(t)
    if m and int(m.group(1)) < 24:
        return int(m.group(1)) * 60 + int(m.group(2))
    return 24 * 60


def day_heading(d: dt.date) -> str:
    return f"{d:%A} {d.day} {d:%B %Y}"


def by_day(conn, since: dt.date, until: dt.date, f: dict, limit: int) -> list[Story]:
    """The diary's meetings, one section a day, newest day first, each day's meetings by their start time then the
    minister: every minister unless the minister filter names one. Reads up to DAY_LIMIT meetings, not the page's
    usual limit, so that a week is whole."""
    got = [(dataclasses.replace(s, section=day_heading(s.on)), minutes(e.get("time")), e.get("minister") or "")
           for s, e in _pairs(conn, since, until, f, DAY_LIMIT)]
    return [s for s, _, _ in sorted(got, key=lambda x: (-x[0].on.toordinal(), x[1], x[2], x[0].key))]


def day_window(conn, today: dt.date) -> tuple:
    """The DAY_WINDOW days ending on the newest released day (today where nothing is released)."""
    d = newest(conn)
    until = min(d or today, today)
    return until - dt.timedelta(days=DAY_WINDOW - 1), until


def _inspect(conn, ref: str):
    from products.board.panoptic import diary_views
    return diary_views.inspect(conn, ref)


def _domain() -> Domain:
    """The page: every minister's meetings day by day first (Arthur, 5 December 2026); who gets access, rounds, the
    grid across the ministers and connections as tabs."""
    from products.board.panoptic import diary_views as V
    tabs = (("access", "Who gets access", Domain(**V.ACCESS)), ("rounds", "Rounds", V.ROUNDS),
            ("grid", "Across the ministers", V.GRID), ("connections", "Connections", V.CONNECTIONS))
    tabs = tuple((k, label, dataclasses.replace(d, inspect=_inspect)) for k, label, d in tabs)
    return dataclasses.replace(DIARY, label="Ministers' diaries", stories=by_day, default_window=day_window, lead=False,
                               ordered=True, inspect=_inspect, tab_label="By day", tabs=tabs,
                               date_column="minister_diary_entries.entry_on: the meeting's day; a section a day")


DOMAIN = _domain()
