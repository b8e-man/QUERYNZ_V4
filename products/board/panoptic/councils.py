"""Panoptic's councils domain (docs/research/panoptic-plan-2026-12-04.md): what the councils met about, as a front page.

A story is a council meeting (pub.council_meetings), placed by its meeting date, under its council's heading, with what
its minutes say: the declarations of interest first (they are the news), then how many resolutions it made (and lost) and
who attended (pub.council_resolutions, council_meeting_attendance, council_meeting_declarations). A meeting whose
minutes are not yet listed is an agenda story (Arthur, 4 December 2026: "councils should be divided between agendas and
minutes so we dont have empty stories"): two sections, Minutes (what the minutes say) and Agendas (a meeting whose agenda
is listed and whose minutes are not yet), the agenda linked (pub.council_meeting_documents); a meeting whose minutes
are held is in Minutes only, never also an agenda. The page has no lead story and draws the two as columns side by side
(Arthur, 4 December 2026). A meeting with neither an
agenda nor minutes is not a story. A declaration's text the lane flags as naming an address is never
printed (hard limit 15), and a declaration in a public-excluded part is not shown.

Names are the elected members as the minutes print them (present, apology, absent; never the staff "in attendance"),
the declarants first; they are names as printed and a link to nobody, so they carry no board ref. Connections: the
confirmed links (pub.links) of the meeting's attendance and declaration rows, one query per page.

Two copies, one meeting (5 December 2026): the lane joins the ingest provider's council-meetings corpus (agendas,
minutes and attachments of all 78 councils) into the same meetings, one meeting where the council's InfoCouncil listing
and the provider name the same one. `copied_from` says which (infocouncil, provider, both); a meeting only the
provider names is shown like any other, its source said, and its minutes are held, not read (a new reading needs
Arthur's word). The column is read through the row's JSON, so the page still draws before the lane's next load has
made the view's new column.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import re

from products.board import db
from products.board.panoptic.domain import Domain, Filter, Name, Story

REGISTER = "council_minutes"
CAP = 600                 # the most meetings a page reads before it filters
ELECTED = ("present", "apology", "absent")
NOT_SHOWN = "text not shown: it names an address"
#: the view's copied_from (5 December 2026), read so that a view made before it existed answers None, not an error
COPIED = "(to_jsonb(council_meetings) ->> 'copied_from') as copied_from"
SOURCES = (("infocouncil", "The council's InfoCouncil listing"), ("provider", "The provider's copy only"),
           ("both", "Both"))


def _words(x: str) -> list:
    return [w for w in re.split(r"[^\w']+", (x or "").lower()) if w]


def _has_words(text: str, value: str) -> bool:
    hay = (text or "").lower()
    return all(w in hay for w in _words(value))


def _short(x: str, n: int) -> str:
    x = " ".join((x or "").split())
    return x if len(x) <= n else x[:n - 3].rstrip() + "..."


def _plural(n: int, one: str, many: str = "") -> str:
    return f"{n} {one if n == 1 else (many or one + 's')}"


def connections(conn, refs) -> dict:
    """{ref: confirmed links to rows outside the council minutes}: one query for the page."""
    refs = sorted(set(r for r in refs if r))
    if not refs:
        return {}
    got = db.rows(conn, "select ref, count(*) as n from ("
                        " select row_a as ref from pub.links where row_a = any(%s) and grade = 'confirmed'"
                        "   and split_part(row_b, ':', 1) <> %s"
                        " union all"
                        " select row_b from pub.links where row_b = any(%s) and grade = 'confirmed'"
                        "   and split_part(row_a, ':', 1) <> %s) x group by ref", (refs, REGISTER, refs, REGISTER))
    return {r["ref"]: int(r["n"]) for r in got}


def _declared(d: dict) -> str:
    who = (d.get("member") or "").strip() or "A member"
    item = (d.get("item") or "").strip()
    return f"{who} (item {item})" if item else who


def blurb_of(declarations: list, resolutions: int, lost: int, attendance: list, minutes_held: str) -> str:
    """Two lines: the declarations, then the resolutions and the attendance."""
    lines = []
    if declarations:
        first = declarations[0]
        line = f"Declared an interest: {', '.join(_declared(d) for d in declarations[:4])}"
        if len(declarations) > 4:
            line += f" and {len(declarations) - 4} more"
        if first.get("text_names_address"):
            line += f". ({NOT_SHOWN})"
        elif (first.get("text") or "").strip():
            line += f": \"{_short(first['text'], 110)}\""
        lines.append(line + ("" if line.endswith((".", ")")) else "."))
    if minutes_held != "landed":
        lines.append("Minutes not yet listed on the council's site." if minutes_held == "no minutes listed"
                     else f"Minutes not held ({minutes_held or 'not stated'}).")
    else:
        elected = [a for a in attendance if a["attendance"] in ELECTED]
        present = sum(1 for a in elected if a["attendance"] == "present")
        away = len(elected) - present
        bits = [_plural(resolutions, "resolution") + (f", {lost} lost" if lost else "")]
        if elected:
            bits.append(f"{present} present" + (f", {_plural(away, 'apology or absence', 'apologies or absences')}" if away else ""))
        if not declarations:
            bits.append("no declaration of interest")
        lines.append("; ".join(bits).capitalize() + ".")
    return "\n".join(lines[:2])


def stories(conn, since: dt.date, until: dt.date, f: dict, limit: int) -> list:
    f = f or {}
    sql = ("select key, council, body, meeting_date, kind, minutes_held, minutes_sha256, minutes_url, listing_url, document, "
           f"{COPIED} from pub.council_meetings where meeting_date between %s and %s")
    params = [since, until]
    for key, col in (("council", "council"), ("kind", "kind")):
        v = (f.get(key) or "").strip()
        if v:
            sql += f" and {col} = %s"
            params.append(v)
    paper = (f.get("paper") or "").strip()
    if paper == "minutes":
        sql += " and minutes_held = 'landed'"
    elif paper == "agenda":
        sql += " and minutes_held is distinct from 'landed'"
    src = (f.get("source") or "").strip()
    if src in dict(SOURCES):
        sql += " and coalesce(to_jsonb(council_meetings) ->> 'copied_from', 'infocouncil') = %s"
        params.append(src)
    place = (f.get("place") or "").strip()
    if place:
        sql += " and council ilike %s"
        params.append(f"%{place}%")
    sql += " order by meeting_date desc, council, body limit %s"
    params.append(CAP)
    meetings = db.rows(conn, sql, tuple(params))
    if not meetings:
        return []
    keys = [m["key"] for m in meetings]
    att, dec, res = {}, {}, {}
    for a in db.rows(conn, "select key, meeting_key, seq, name, role, attendance from pub.council_meeting_attendance "
                           "where meeting_key = any(%s) order by meeting_key, seq", (keys,)):
        att.setdefault(a["meeting_key"], []).append(a)
    for d in db.rows(conn, "select key, meeting_key, seq, member, item, text, text_names_address, part "
                           "from pub.council_meeting_declarations where meeting_key = any(%s) and part <> 'public excluded' "
                           "order by meeting_key, seq", (keys,)):
        dec.setdefault(d["meeting_key"], []).append(d)
    for r in db.rows(conn, "select meeting_key, count(*) as n, count(*) filter (where outcome ilike 'lost%%') as lost, "
                           "(array_agg(item_title order by seq) filter (where item_title <> ''))[1:3] as items "
                           "from pub.council_resolutions where meeting_key = any(%s) group by meeting_key", (keys,)):
        res[r["meeting_key"]] = r
    agenda = {}
    for g in db.rows(conn, "select meeting_key, kind, format, file, url, sha256 from pub.council_meeting_documents "
                           "where meeting_key = any(%s) and kind in ('agenda', 'agenda attachments') "
                           "order by meeting_key, kind, (format = 'pdf') desc, key", (keys,)):
        agenda.setdefault(g["meeting_key"], []).append(g)
    refs = {f"{REGISTER}:{x['key']}" for rows in (att, dec) for xs in rows.values() for x in xs}
    counts = connections(conn, refs)
    name, q = (f.get("name") or "").strip(), (f.get("q") or "").strip()
    out = []
    for m in meetings:
        a, d, r = att.get(m["key"], []), dec.get(m["key"], []), res.get(m["key"]) or {}
        body = (m["body"] or "").strip() or "A meeting"
        kind = (m["kind"] or "").strip()
        headline = f"{m['council']}: {body}" + (f" ({kind})" if kind and kind != "meeting" else "")
        items = [i for i in (r.get("items") or []) if i]
        if items and not d:
            headline += f" — {_short(items[0], 90)}"
        people, seen = [], set()
        for who in [x["member"] for x in d] + [x["name"] for x in a if x["attendance"] in ELECTED]:
            w = (who or "").strip()
            if w and w.lower() not in seen:
                seen.add(w.lower())
                people.append(w)
        minutes = (m["minutes_held"] or "") == "landed"
        ag = agenda.get(m["key"], [])
        if not minutes and not ag:
            continue                            # neither agenda nor minutes: nothing to say, not a story
        provider = (m.get("copied_from") or "") == "provider"
        if minutes:
            blurb = blurb_of(d, int(r.get("n") or 0), int(r.get("lost") or 0), a, "landed")
            if not (a or d or r):
                blurb = ("Minutes held (the provider's copy); not yet read." if provider else "Minutes held; not yet read.")
        else:
            att_n = sum(1 for x in ag if x["kind"] == "agenda attachments")
            blurb = ("Agenda published" + (f" with {_plural(att_n, 'attachment')}" if att_n else "")
                     + "; minutes not yet listed.")
        if name and not any(_has_words(p, name) for p in people):
            continue
        if q and not _has_words(f"{headline} {blurb} {' '.join(items)}", q):
            continue
        first = next((x for x in ag if x["kind"] == "agenda"), ag[0] if ag else None)
        if minutes and m.get("minutes_sha256"):
            source, label = f"/doc/{m['minutes_sha256']}", "minutes PDF" + (" (the provider's copy)" if provider else "")
        elif minutes and m.get("minutes_url"):
            source, label = m["minutes_url"], "minutes (the council's site)"
        elif first is not None and first.get("sha256"):
            source, label = f"/doc/{first['sha256']}", "agenda"
        elif first is not None and first.get("url"):
            source, label = first["url"], "agenda (the council's site)"
        elif m.get("document"):
            source, label = f"/doc/{m['document']}", "the council's meeting listing (minutes not listed)"
        elif m.get("listing_url"):
            source, label = m["listing_url"], "the council's meeting listing (minutes not listed)"
        else:
            source, label = "", "not held"
        n = sum(counts.get(f"{REGISTER}:{x['key']}", 0) for x in a + d)
        tags = (("council", m["council"]), ("paper", "minutes" if minutes else "agenda")) + ((("kind", kind),) if kind else ()) + ((("declarations", "1"),) if d else ()) + ((("source", m["copied_from"]),) if m.get("copied_from") else ())
        out.append(Story(key=f"{REGISTER}:{m['key']}", on=m["meeting_date"], inspect=f"council_meetings:{m['key']}", headline=headline, blurb=blurb,
                         section="Minutes" if minutes else "Agendas", names=tuple(Name(p, "person") for p in people[:8]),
                         source=source, source_label=label, connections=n, tags=tags))
    out.sort(key=lambda s: (s.on, s.connections, bool(dict(s.tags).get("declarations"))), reverse=True)
    return out[:limit]


def newest(conn) -> dict:
    """{'meeting': the newest meeting date on or before today, 'minutes': the newest meeting whose minutes are read}."""
    got = db.rows(conn, "select (select max(meeting_date) from pub.council_meetings where meeting_date <= current_date) as meeting, "
                        "(select max(meeting_date) from pub.council_resolutions) as minutes")
    return got[0] if got else {"meeting": None, "minutes": None}


def empty(conn, since=None, until=None, f=None) -> str:
    n = newest(conn)
    return (f"No meeting in this window. The newest meeting held is of {n.get('meeting') or 'none'}, the newest "
            f"minutes read of {n.get('minutes') or 'none'}.")


def councils_choice(conn) -> list:
    return [(r["council"], r["council"]) for r in
            db.rows(conn, "select distinct council from pub.council_meetings where council <> '' order by council")]


def papers_choice(conn) -> list:
    return [("minutes", "Minutes"), ("agenda", "Agendas")]


def sources_choice(conn) -> list:
    return list(SOURCES)


def kinds_choice(conn) -> list:
    return [(r["kind"], r["kind"]) for r in
            db.rows(conn, "select distinct kind from pub.council_meetings where kind <> '' order by kind")]


LIMITS = ("A meeting is placed by its meeting date. The councils held are those the council filter lists: the "
          "twenty-one whose meetings are listed on InfoCouncil sites, and, as the ingest provider's copy of all 78 "
          "councils' agendas and minutes arrives (December 2026), the rest; a meeting both name is one meeting, its "
          "source said, and minutes only the provider's copy holds are held, not read. A meeting is listed before it is held and its minutes "
          "follow a week or more later: measured 4 December 2026, the last 7 days held 39 meetings and no minutes yet, "
          "the newest minutes read being of 25 November 2026, so a recent week is mostly agendas. A meeting "
          "with neither an agenda nor minutes listed is not shown. Declarations, resolutions and attendance are a model's reading of the minutes PDF; a public-excluded "
          "part is never read. Names are as the minutes print them and link to nobody, so connections are 0 until the "
          "links lane confirms a council row.")

DOMAIN = Domain(
    key="councils", label="Councils", date_column="council_meetings.meeting_date",
    stories=stories,
    filters=(Filter("council", "Council", "choice", councils_choice), Filter("paper", "Minutes or agenda", "choice", papers_choice),
             Filter("kind", "Kind of meeting", "choice", kinds_choice),
             Filter("source", "Copied from", "choice", sources_choice)),
    limits=LIMITS, sections=("Agendas", "Minutes"), empty=empty, lead=False, columns=True)
