"""Panoptic's GETS (Arthur, 8 December 2026: "let's have a gets tab too in panoptic"). Reads the tenders lane's published
views only (registers/tenders: pub.award_notices, pub.award_suppliers): a story is a contract award notice the
Government Electronic Tenders Service published, placed by its award date, with the agency, the value as published
and the suppliers named; the inspector holds the notice whole and each supplier, a supplier with an NZBN opening its
company.

Related documents (Arthur, 8 December 2026: "yes do that"): the tender's own GETS page as the provider captured it
(pub.tender_pages, by the RFx ID; about one notice in ten has one), opened whole from the captured bytes, with the
live page beside it; and the award report file the notice was read from (MBIE's CSV, by hash, its record named). Its
In the news section is the one every inspector carries (in_news.py), around the award date: a supplier and the agency
each corroborate the other.
"""
from __future__ import annotations

import datetime as dt
import html

from products.board.panoptic.domain import Domain, Filter, Inspection, Line, Name, Story

REF = "gets"                 # the inspector's own ref: gets:<notice key>
DATE_COLUMN = "the notice's award date as GETS publishes it (pub.award_notices.awarded_on)"
AWARDED, NOT_AWARDED = "Awarded", "Not awarded"
LIMITS = ("Contract award notices from GETS's award reports, current (2019 on) and historic (2014 to 2019). An agency "
          "that publishes no award notice, or awards outside GETS, is not here. The value is as the notice publishes "
          "it; many notices publish none. A supplier is linked to its company only where the notice gives an NZBN.")


def _rows(conn, sql: str, params=()) -> list[dict]:
    cur = conn.execute(sql, params)
    cols = [d.name for d in cur.description]
    return [dict(zip(cols, r)) for r in cur.fetchall()]


def _like(s: str) -> str:
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def text(s) -> str:
    return html.unescape(s or "").strip()


def money(v) -> str:
    if v is None:
        return ""
    v = float(v)
    return f"${v / 1e6:,.1f}m" if v >= 1e6 else f"${v:,.0f}"


def rfx_types(conn) -> list:
    return [(r["rfx_type"], r["rfx_type"]) for r in
            _rows(conn, "SELECT DISTINCT rfx_type FROM pub.award_notices WHERE rfx_type IS NOT NULL ORDER BY 1")]


def outcomes(conn) -> list:
    return [("Awarded", AWARDED), ("Not Awarded", NOT_AWARDED)]


def notices(conn, since: dt.date, until: dt.date, f: dict, limit: int) -> list[dict]:
    where, params = ["n.awarded_on BETWEEN %s AND %s"], [since, until]
    for key, col in (("outcome", "award_type"), ("rfx", "rfx_type")):
        v = (f.get(key) or "").strip()
        if v:
            where.append(f"n.{col} = %s")
            params.append(v)
    agency = (f.get("agency") or "").strip()
    if agency:
        where.append("n.posting_agency ILIKE %s")
        params.append(_like(agency))
    q = (f.get("q") or "").strip()
    if q:
        where.append("(n.title ILIKE %s OR n.reference_number ILIKE %s OR n.rfx_id::text = %s)")
        params += [_like(q), _like(q), q]
    name = (f.get("name") or "").strip()
    if name:                             # a supplier or the agency, each word in any order
        words = name.split()[:6]
        one = " AND ".join(["{c} ILIKE %s"] * len(words))
        where.append("(" + one.format(c="n.posting_agency") + " OR EXISTS (SELECT 1 FROM pub.award_suppliers s WHERE "
                     "s.notice_key = n.key AND " + one.format(c="s.business_name") + "))")
        params += [_like(w) for w in words] * 2
    params.append(int(limit))
    return _rows(conn, f"""
        SELECT n.key, n.title, n.posting_agency, n.rfx_type, n.award_type, n.awarded_on, n.value_nzd,
               n.awarded_amount_as_published, n.categories,
               (SELECT array_agg(s.business_name ORDER BY s.key) FROM pub.award_suppliers s WHERE s.notice_key = n.key) AS suppliers,
               (SELECT array_agg(s.nzbn ORDER BY s.key) FROM pub.award_suppliers s WHERE s.notice_key = n.key) AS nzbns
        FROM pub.award_notices n WHERE {' AND '.join(where)}
        ORDER BY n.awarded_on DESC, n.value_nzd DESC NULLS LAST, n.key LIMIT %s""", params)


def stories(conn, since: dt.date, until: dt.date, f: dict, limit: int) -> list[Story]:
    out = []
    for n in notices(conn, since, until, f or {}, limit):
        sup = [text(s) for s in (n.get("suppliers") or []) if s]
        nz = list(n.get("nzbns") or [None] * len(sup))
        value = money(n.get("value_nzd"))
        who = ", ".join(sup[:3]) + (f" and {len(sup) - 3} more" if len(sup) > 3 else "")
        awarded = n.get("award_type") == "Awarded"
        blurb = "; ".join(x for x in (n.get("rfx_type"), f"awarded to {who}" if who and awarded else
                                      ("not awarded" if not awarded else ""), value) if x)
        names = [Name(text(n["posting_agency"]), "organisation", "")] if n.get("posting_agency") else []
        names += [Name(s, "organisation", f"companies:companies/{z}" if z else "") for s, z in zip(sup, nz)][:7]
        out.append(Story(key=n["key"], on=n["awarded_on"],
                         headline=f"{text(n['posting_agency'])}: {text(n['title'])}",
                         blurb=blurb + ".", section=AWARDED if awarded else NOT_AWARDED, names=tuple(names),
                         tags=(("agency", text(n["posting_agency"])),) if n.get("posting_agency") else (),
                         inspect=f"{REF}:{n['key']}"))
    return out


def inspect(conn, ref: str) -> Inspection:
    key = ref.split(":", 1)[1] if ref.startswith(f"{REF}:") else ref
    got = _rows(conn, "SELECT * FROM pub.award_notices WHERE key = %s", (key,))
    if not got:
        return Inspection(title="Award notice", why="notice not found in the tenders register")
    n = got[0]
    agencies = {"agency", "department"}
    facts = tuple(Line(text=str(v), note=k, watch=() if k in agencies else ("none",),
                       kind="organisation" if k in agencies else "") for k, v in (
        ("agency", text(n.get("posting_agency"))), ("department", text(n.get("department"))),
        ("GETS id", n.get("rfx_id")), ("reference", n.get("reference_number")), ("type", n.get("rfx_type")),
        ("competition", n.get("competition_type")), ("coverage", n.get("tender_coverage")),
        ("prequalification", n.get("prequalification_required")), ("outcome", n.get("award_type")),
        ("opened", n.get("opened_on")), ("closed", n.get("closed_on")), ("awarded", n.get("awarded_on")),
        ("value", money(n.get("value_nzd"))), ("value as published", n.get("awarded_amount_as_published")),
        ("value note", n.get("value_note")), ("regions", n.get("regions")), ("categories", n.get("categories")),
        ("era", n.get("era"))) if v not in (None, "", [], ()))
    sup = _rows(conn, "SELECT key, business_name, nzbn, nzbn_as_published, country FROM pub.award_suppliers "
                      "WHERE notice_key = %s ORDER BY key", (key,))
    people = tuple(Line(text=text(s["business_name"]) or "name not published",
                        note=" · ".join(x for x in (f"NZBN {s['nzbn']}" if s.get("nzbn") else
                                                    (f"NZBN as published {s['nzbn_as_published']}" if s.get("nzbn_as_published") else ""),
                                                    s.get("country")) if x),
                        ref=f"companies:companies/{s['nzbn']}" if s.get("nzbn") else f"award_suppliers:{s['key']}",
                        kind="organisation") for s in sup)
    source = tuple(Line(text=str(v), note=k, watch=("none",)) for k, v in (
        ("report", n.get("report_date")), ("read from", n.get("read_from")),
        ("profile", f"{n.get('profile')} v{n.get('profile_version')}" if n.get("profile") else None),
        ("licence", n.get("licence")), ("attribution", n.get("attribution"))) if v)
    links, page_lines = [], ()
    page = _rows(conn, "SELECT * FROM pub.tender_pages WHERE rfx_id = %s", (str(n.get("rfx_id") or ""),))
    if page:
        p = page[0]
        links.append(("the tender's page, as captured", f"/doc/{p['page_sha256']}"))
        if p.get("url"):
            links.append(("the tender's page on GETS now", p["url"]))
        page_lines = tuple(Line(text=text(str(v)), note=k, watch=("none",)) for k, v in (
            ("indicative value", p.get("indicative_total_value")), ("status", p.get("project_status")),
            ("expected contracts", p.get("expected_contracts")), ("type", p.get("tender_type")),
            ("closed", p.get("closed_as_printed")),
            ("captured", (p.get("fetched_at") or "")[:10])) if v not in (None, "", "None"))
    if n.get("document"):
        links.append((f"the award report file ({n.get('place') or 'its record'})", f"/doc/{n['document']}"))
    sections = [("The notice", facts), (f"Suppliers ({len(sup)})", people)]
    if page_lines:
        sections.append(("The tender's page", page_lines))
    sections.append(("Where this comes from", source))
    return Inspection(title=text(n.get("title")) or "Award notice",
                      when=f"awarded {n['awarded_on']:%-d %B %Y}" if n.get("awarded_on") else "",
                      links=tuple(links), sections=tuple(sections), on=n.get("awarded_on"))


DOMAIN = Domain(key="gets", label="GETS", date_column=DATE_COLUMN, stories=stories,
                filters=(Filter("agency", "Agency", "text"), Filter("outcome", "Outcome", "choice", outcomes),
                         Filter("rfx", "Notice type", "choice", rfx_types)),
                limits=LIMITS, sections=(AWARDED, NOT_AWARDED), common=("name", "q"), inspect=inspect)
