"""Panoptic's Land (Arthur, 7 December 2026: "put linz in the panoptic navbar"). Reads the LINZ lane's published views
only (registers/linz: pub.linz_titles, pub.linz_title_owners): a story is a title issued in the window, placed by its
issue date, with its owners as LINZ prints them.

No address is read: the published views carry none (the property spine stays in linz_private), so a title is shown by
its number, type, estate and land district alone, never by where it is (hard limit 15).
"""
from __future__ import annotations

import datetime as dt

from products.board.panoptic.domain import Domain, Filter, Inspection, Line, Name, Story

REF = "linz"                 # the inspector's own ref: linz:<title number>
DATE_COLUMN = "the title's issue date as LINZ records it (pub.linz_titles.issued_on)"
TYPES = ("Freehold", "Unit Title", "Cross lease", "Leasehold")
OTHER = "Other titles"
OWNERS_SHOWN = 6
LIMITS = ("Titles LINZ has issued, by issue date, from the land register's weekly copy (the newest pull's titles; a "
          "title issued after the pull is not here yet). Owners are as LINZ prints them: a trust holds land through "
          "its trustees, so a trust shows as its trustees' names or a trustee company. No title carries an address "
          "here: the published views hold none.")


def _rows(conn, sql: str, params=()) -> list[dict]:
    cur = conn.execute(sql, params)
    cols = [d.name for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _like(s: str) -> str:
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def districts(conn) -> list:
    return [(r["land_district"], r["land_district"]) for r in
            _rows(conn, "SELECT DISTINCT land_district FROM pub.linz_titles WHERE land_district IS NOT NULL ORDER BY 1")]


def types(conn) -> list:
    return [(t, t) for t in TYPES] + [("other", OTHER)]


def section_of(kind: str) -> str:
    return kind if kind in TYPES else OTHER


def owner_line(owners: list, n: int) -> str:
    shown = [o for o in owners if o][:OWNERS_SHOWN]
    more = max(0, (n or len(owners)) - len(shown))
    return ", ".join(shown) + (f" and {more} more" if more else "") if shown else "no owner listed"


def titles(conn, since: dt.date, until: dt.date, f: dict, limit: int) -> list[dict]:
    name, q = (f.get("name") or "").strip(), (f.get("q") or "").strip()
    # a search by owner or title number looks at every title unless dates were asked: a person's land is rarely new
    # (Arthur, 7 December 2026: "I cant find arthur falls in there")
    every = bool(name or q) and not (f.get("since") or f.get("until"))
    where, params = (["true"], []) if every else (["t.issued_on BETWEEN %s AND %s"], [since, until])
    district = (f.get("district") or "").strip()
    if district:
        where.append("t.land_district = %s")
        params.append(district)
    kind = (f.get("type") or "").strip()
    if kind == "other":
        where.append("NOT (t.type = ANY(%s))")
        params.append(list(TYPES))
    elif kind:
        where.append("t.type = %s")
        params.append(kind)
    if q:
        where.append("t.title_no ILIKE %s")
        params.append(_like(q))
    if name:                             # every word of the name, in any order: "Arthur Falls" finds "Arthur John FALLS"
        words = name.split()[:6]
        where.append("EXISTS (SELECT 1 FROM pub.linz_title_owners o WHERE o.title_no = t.title_no AND "
                     + " AND ".join(["coalesce(o.corporate_name, o.name) ILIKE %s"] * len(words)) + ")")
        params += [_like(w) for w in words]
    params.append(int(limit))
    return _rows(conn, f"""
        SELECT t.key, t.title_no, t.type, t.land_district, t.issued_on, t.estate_description, t.number_owners,
               (SELECT array_agg(coalesce(o.corporate_name, o.name) ORDER BY o.key)
                  FROM pub.linz_title_owners o WHERE o.title_no = t.title_no) AS owners
        FROM pub.linz_titles t WHERE {' AND '.join(where)}
        ORDER BY t.issued_on DESC, t.title_no LIMIT %s""", params)


def stories(conn, since: dt.date, until: dt.date, f: dict, limit: int) -> list[Story]:
    out = []
    for t in titles(conn, since, until, f or {}, limit):
        owners = list(dict.fromkeys(o for o in (t.get("owners") or []) if o))   # one name once, in order
        estate = (t.get("estate_description") or "").strip()
        out.append(Story(
            key=t["key"], on=t["issued_on"],
            headline=(f"{owner_line(owners[:2], len(owners)) if owners else 'No owner listed'}: "      # who first: a line
                      f"{(t['type'] or 'title').lower()} title {t['title_no']}, {t['land_district'] or 'district not stated'}"),
            blurb=f"Owners: {owner_line(owners, t.get('number_owners'))}." + (f"\n{estate[:160]}" if estate else ""),
            section=section_of(t.get("type") or ""),
            names=tuple(Name(o, "", "") for o in owners[:8]),
            tags=(("district", t["land_district"]),) if t.get("land_district") else (),
            inspect=f"{REF}:{t['title_no']}"))
    return out


def inspect(conn, ref: str) -> Inspection:
    title_no = ref.split(":", 1)[1] if ref.startswith(f"{REF}:") else ref
    got = _rows(conn, "SELECT title_no, status, type, land_district, issued_on, guarantee_status, estate_description, "
                      "number_owners FROM pub.linz_titles WHERE title_no = %s", (title_no,))
    if not got:
        return Inspection(title=f"Title {title_no}", why="title not found in the land register's newest copy")
    t = got[0]
    owners = _rows(conn, "SELECT coalesce(corporate_name, name) AS name, owner_type, estate_share FROM "
                         "pub.linz_title_owners WHERE title_no = %s ORDER BY key", (title_no,))
    facts = tuple(Line(text=v, note=k) for k, v in (
        ("type", t.get("type")), ("land district", t.get("land_district")), ("status", t.get("status")),
        ("guarantee", t.get("guarantee_status")), ("estate", t.get("estate_description"))) if v)
    people = tuple(Line(text=o["name"] or "name not printed",
                        note=" · ".join(x for x in (o.get("owner_type"), o.get("estate_share")) if x)) for o in owners)
    return Inspection(title=f"Title {t['title_no']}", when=f"issued {t['issued_on']:%-d %B %Y}" if t.get("issued_on") else "",
                      sections=(("The title", facts), (f"Owners ({len(owners)})", people)))


DOMAIN = Domain(key="linz", label="Land", date_column=DATE_COLUMN, stories=stories,
                filters=(Filter("district", "Land district", "choice", districts),
                         Filter("type", "Title type", "choice", types)),
                limits=LIMITS, sections=TYPES + (OTHER,), common=("name", "q"), inspect=inspect)
