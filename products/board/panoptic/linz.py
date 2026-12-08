"""Panoptic's Land (Arthur, 7 December 2026: "put linz in the panoptic navbar"). Reads the LINZ lane's published views
only (registers/linz: pub.linz_titles, pub.linz_title_owners, pub.linz_title_addresses): a story is a title, newest
issued first, with its owners as LINZ prints them; the inspector adds its street address. Panoptic is the board tidied,
not a product (Arthur, 7 December 2026: "dont apply any limitations to the panoptic interface"), so the address is shown
whole (ruling 102: the board shows a view's text whole). Suppressed names stay suppressed (hard limit 16).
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
          "its trustees, so a trust shows as its trustees' names or a trustee company. A title's address is joined "
          "by LINZ's property spine, or by the parcel's shape where the spine gives none; a property several titles "
          "share gives each the same address.")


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
    # no date filter at all: every title, newest issued first; since and until are taken and ignored (Arthur,
    # 7 December 2026: "remove the date selection and dont apply any date filtering to records")
    where, params = ["t.issued_on IS NOT NULL"], []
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
    extra = _rows(conn, "SELECT spatial_extents_shared, read_from, profile, profile_version, loaded_at "
                        "FROM pub.linz_titles WHERE title_no = %s", (title_no,))[0]
    owners = _rows(conn, "SELECT key, name, corporate_name, prime_surname, prime_other_names, name_suffix, owner_type, kind, "
                         "estate_share FROM pub.linz_title_owners WHERE title_no = %s ORDER BY key", (title_no,))
    facts = tuple(Line(text=str(v), note=k, watch=("none",)) for k, v in (
        ("title number", t.get("title_no")), ("type", t.get("type")), ("land district", t.get("land_district")),
        ("status", t.get("status")), ("issued", f"{t['issued_on']:%-d %B %Y}" if t.get("issued_on") else None),
        ("guarantee", t.get("guarantee_status")), ("estate", t.get("estate_description")),
        ("owners on the title", t.get("number_owners")),
        ("land shared with other titles", {True: "yes", False: "no"}.get(extra.get("spatial_extents_shared"))))
        if v not in (None, ""))
    people = []
    for o in owners:
        shown = o.get("corporate_name") or o.get("name") or "name not printed"
        parts = " ".join(x for x in (o.get("prime_other_names"), o.get("prime_surname"), o.get("name_suffix")) if x)
        note = " · ".join(x for x in (o.get("kind") or o.get("owner_type"), f"share {o['estate_share']}"
                                      if o.get("estate_share") else "", f"as filed: {parts}" if parts and parts != shown else "") if x)
        people.append(Line(text=shown, note=note, ref=f"linz_title_owners:{o['key']}",
                           kind="organisation" if o.get("corporate_name") else "person"))
    # the other titles each owner's exact name holds (the register gives no owner id: a shared name may be two people)
    names = list(dict.fromkeys(o.get("name") for o in owners if o.get("name")))[:6]
    others = _rows(conn, "SELECT o.name, t.title_no, t.type, t.land_district, t.issued_on FROM pub.linz_title_owners o "
                         "JOIN pub.linz_titles t USING (title_no) WHERE lower(o.name) = ANY(%s) AND o.title_no <> %s "
                         "ORDER BY t.issued_on DESC NULLS LAST LIMIT 40",
                   ([n.lower() for n in names], title_no)) if names else []
    held = tuple(Line(text=f"Title {r['title_no']}: {(r['type'] or 'title').lower()}, {r['land_district'] or ''}".rstrip(", "),
                      note=" · ".join(x for x in (r["name"], f"issued {r['issued_on']:%-d %b %Y}" if r.get("issued_on") else "") if x),
                      ref=f"{REF}:{r['title_no']}", watch=("none",)) for r in others)
    addresses = _rows(conn, "SELECT full_address, joined_how, titles_sharing, addresses_sharing, address_lifecycle "
                            "FROM pub.linz_title_addresses WHERE title_no = %s ORDER BY joined_how DESC, full_address",
                      (title_no,))
    where = tuple(Line(text=a["full_address"], watch=("none",), note=" · ".join(x for x in (
        f"by {a['joined_how']}", a.get("address_lifecycle"),
        f"{a['titles_sharing']} titles share it" if (a.get("titles_sharing") or 0) > 1 else "") if x)) for a in addresses)
    source = tuple(Line(text=str(v), note=k, watch=("none",)) for k, v in (
        ("read from", extra.get("read_from")), ("profile", f"{extra.get('profile')} v{extra.get('profile_version')}"
                                                if extra.get("profile") else None),
        ("loaded", f"{extra['loaded_at']:%-d %B %Y %H:%M}" if extra.get("loaded_at") else None)) if v)
    return Inspection(title=f"Title {t['title_no']}", when=f"issued {t['issued_on']:%-d %B %Y}" if t.get("issued_on") else "",
                      sections=(("The title", facts), (f"Address ({len(where)})", where), (f"Owners ({len(owners)})", tuple(people)),
                                ("Other titles under the same owner names", held), ("Where this comes from", source)))


DOMAIN = Domain(key="linz", label="Land", date_column=DATE_COLUMN, stories=stories,
                filters=(Filter("district", "Land district", "choice", districts),
                         Filter("type", "Title type", "choice", types)),
                limits=LIMITS, sections=TYPES + (OTHER,), common=("name", "q"), inspect=inspect, dated=False)
