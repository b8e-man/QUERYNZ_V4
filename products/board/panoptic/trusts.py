"""Panoptic's Trusts (Arthur, 5 December 2026: "yes add it to the card and put it in the panoptic interface as a nav bar
item"; card 2026-12-05-panoptic-later item 8). Reads the trusts register's published views only (registers/trusts:
pub.trust_parcels, pub.trust_holdings, pub.trust_holder_people, pub.trust_candidate_groups, pub.trust_declared).

The page is a list, not stories: every jointly held parcel, every parcel a trustee, nominee or custodian holds, and
every trust a member declared, searched by name or holder and filtered by kind. Each opens an inspector: the holders
as filed, the company and its shares, the people behind a company trustee (its current directors), the other parcels
with the same holders (a candidate group the links method has not ruled on, said so), the declarations naming it, and
the line that who a trust is for is on no public register unless a member declared it.

Its stories (for the index and the feed) are the parcels allocated in the window, placed by the allocation's start
as the register states it. No address is read: no view the lane publishes carries one.
"""
from __future__ import annotations

import collections
import datetime as dt
import re

from products.board.panes import esc
from products.board.panoptic.domain import Domain, Filter, Inspection, Line, Name, Story

REF = "trust"                # the inspector's own ref: trust:p/<parcel key> or trust:d/<declared key>
JOINT, TRUSTEE, DECLARED = "joint", "trustee", "declared"
KINDS = ((JOINT, "Joint parcel"), (TRUSTEE, "Trustee holder"), (DECLARED, "Declared"))
PAGE = 200
FOR_WHOM = "Who the trust is for is on no public register unless a member declared it."
UNRULED = ("Same holders in another company: a candidate the links method has not ruled on; the same names may be "
           "different people or different trusts.")
DATE_COLUMN = "the parcel's allocation day as the companies register states it (pub.trust_parcels.started_on)"
LIMITS = ("A trust files nothing on any New Zealand register. These are the shares its trustees hold: a parcel held "
          "jointly, or by a holder whose name says trustee, nominee or custodian, in the companies register's latest "
          "monthly file. A trust that holds no shares, or whose trustees hold alone under ordinary names, is not here. "
          "Parcels with the same holders in two companies are listed as candidates, never joined. Declared trusts are "
          "the MPs' and councillors' registers of interests, by the name the member gave. Land held by trustees and "
          "Māori land trusts are not here. The list is the newest allocations first; the window applies only when "
          "set.")


def _rows(conn, sql: str, params=()) -> list[dict]:
    cur = conn.execute(sql, params)
    names = [getattr(d, "name", None) or d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def _like(s: str) -> str:
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def dossier_href(d: str) -> str:
    """Panoptic's dossier of a record (a company opens on its ownership)."""
    import urllib.parse
    return "/panoptic/dossier?" + urllib.parse.urlencode({"d": d})


def _day(d) -> str:
    return f"{d.day} {d:%B %Y}" if isinstance(d, dt.date) else (d or "")


def _n(x) -> str:
    if x is None:
        return "?"
    x = float(x)
    return f"{int(x):,}" if x == int(x) else f"{x:,.2f}"


def share_of(shares, issued) -> str:
    """"30 of 1,000 shares (3.0%)", or the shares alone where the issued count is not known."""
    if shares is None:
        return "shares not stated"
    if issued:
        return f"{_n(shares)} of {_n(issued)} shares ({100 * float(shares) / float(issued):.1f}%)"
    return f"{_n(shares)} shares"


def kind_of(p: dict) -> str:
    return " and ".join(x for x, on in (("jointly held", p.get("joint")), ("trustee holder", p.get("trustee"))) if on)


# ── the list ─────────────────────────────────────────────────────────────────────────────────────────────────────

def _parcel_where(f: dict, since=None, until=None) -> tuple[str, list]:
    sql, params = [], []
    kind = (f.get("kind") or "").strip()
    if kind == JOINT:
        sql.append("p.joint")
    elif kind == TRUSTEE:
        sql.append("p.trustee")
    name, holder = (f.get("name") or "").strip(), (f.get("holder") or "").strip()
    if name:
        sql.append("(p.name ILIKE %s OR p.company ILIKE %s OR EXISTS (SELECT 1 FROM pub.trust_holdings h "
                   "WHERE h.parcel_key = p.key AND h.name ILIKE %s))")
        params += [_like(name)] * 3
    if holder:
        sql.append("EXISTS (SELECT 1 FROM pub.trust_holdings h WHERE h.parcel_key = p.key AND h.name ILIKE %s)")
        params.append(_like(holder))
    if since and until:
        sql.append("p.started_on BETWEEN %s AND %s")
        params += [since, until]
    return (" WHERE " + " AND ".join(sql)) if sql else "", params


def parcels(conn, f: dict, since=None, until=None, limit: int = PAGE) -> tuple[list, int]:
    where, params = _parcel_where(f, since, until)
    got = _rows(conn, "SELECT p.key, p.entity_key, p.nzbn, p.name, p.company, p.shares, p.issued, p.holders, p.joint, p.trustee, p.started_on, "
                      "p.candidate, p.holder_names FROM pub.trust_parcels p" + where
                + " ORDER BY p.started_on DESC NULLS LAST, p.key LIMIT %s", params + [limit])
    if len(got) < limit:
        return got, len(got)
    return got, _rows(conn, "SELECT count(*) AS n FROM pub.trust_parcels p" + where, params)[0]["n"]


def packages(conn, f: dict, limit: int = PAGE) -> tuple[list, int]:
    """The packages: the same holders in more than one company (pub.trust_candidate_groups), the most holdings shared
    first (Arthur, 8 December 2026: "list packages of holdings by the largest number of holdings shared descending");
    narrowed by a holder's or a company's name and by kind (any of its parcels joint, or with a trustee holder)."""
    sql, params = [], []
    for needle in ((f.get("name") or "").strip(), (f.get("holder") or "").strip()):
        if needle:
            sql.append("(array_to_string(g.holder_names, ' ') ILIKE %s OR EXISTS (SELECT 1 FROM pub.trust_parcels p "
                       "WHERE p.candidate = g.key AND (p.company ILIKE %s OR p.name ILIKE %s)))")
            params += [_like(needle)] * 3
    kind = (f.get("kind") or "").strip()
    if kind in (JOINT, TRUSTEE):
        sql.append(f"EXISTS (SELECT 1 FROM pub.trust_parcels p WHERE p.candidate = g.key AND p.{kind})")
    where = (" WHERE " + " AND ".join(sql)) if sql else ""
    got = _rows(conn, "SELECT g.key, g.holder_names, g.parcels, g.companies, g.ruling FROM pub.trust_candidate_groups g"
                + where + " ORDER BY g.parcels DESC, g.companies DESC, g.key LIMIT %s", params + [limit])
    if len(got) < limit:
        return got, len(got)
    return got, _rows(conn, "SELECT count(*) AS n FROM pub.trust_candidate_groups g" + where, params)[0]["n"]


def _both(names) -> str:
    names = [n for n in names or () if n]
    if len(names) > 4:
        return ", ".join(names[:3]) + f" and {len(names) - 3} more"
    return ", ".join(names[:-1]) + (" and " if len(names) > 1 else "") + (names[-1] if names else "")


def spans(conn, keys: list) -> dict:
    """{package key: (first, last) allocation year} for the packages shown, by key."""
    if not keys:
        return {}
    got = _rows(conn, "SELECT candidate AS key, min(started_on) AS first, max(started_on) AS last FROM pub.trust_parcels "
                      "WHERE candidate = ANY(%s) GROUP BY candidate", (list(keys),))
    return {r["key"]: (r.get("first"), r.get("last")) for r in got}


def _years(span) -> str:
    first, last = span or (None, None)
    if not first:
        return ""
    return f"{first:%Y}" if not last or last.year == first.year else f"{first:%Y}–{last:%Y}"


def package_li(g: dict, open_href, span=None) -> str:
    """One package: who holds it, and how many companies, over which years."""
    n = g["parcels"]
    org = f"together hold shares in {n:,} compan{'y' if n == 1 else 'ies'}" + (
        f", {_years(span)}" if _years(span) else "")
    return _li(f"{n:,}", _both(g.get("holder_names")) or "holders not named", open_href(open=f"{REF}:g/{g['key']}"), org)


def declared(conn, f: dict, limit: int = PAGE) -> tuple[list, int]:
    sql, params = [], []
    for needle in ((f.get("name") or "").strip(), (f.get("holder") or "").strip()):
        if needle:
            sql.append("(d.declared ILIKE %s OR d.member ILIKE %s OR d.holder_company ILIKE %s)")
            params += [_like(needle)] * 3
    where = (" WHERE " + " AND ".join(sql)) if sql else ""
    got = _rows(conn, "SELECT d.key, d.source, d.body, d.member, d.declared, d.capacity, d.last_as_at, d.years, "
                      "d.holder_company FROM pub.trust_declared d" + where
                + " ORDER BY lower(d.declared), d.member, d.key LIMIT %s", params + [limit])
    if len(got) < limit:
        return got, len(got)
    return got, _rows(conn, "SELECT count(*) AS n FROM pub.trust_declared d" + where, params)[0]["n"]


def _li(when: str, head: str, to: str, org: str) -> str:
    return (f'<li class="pp-line"><time>{esc(when)}</time><span class="hb"><a class="h" href="{esc(to)}">{esc(head)}</a>'
            f'<span class="org">{esc(org)}</span></span></li>')


def parcel_li(p: dict, open_href) -> str:
    holders = ", ".join(p.get("holder_names") or ())
    co = p.get("company") or (f"the company with NZBN {p['nzbn']}" if p.get("nzbn") else "a company the register names")
    org = " · ".join(x for x in (f"shares in {co}", share_of(p.get("shares"), p.get("issued")),
                                 kind_of(p), "same holders elsewhere (unruled)" if p.get("candidate") else "") if x)
    head = p["name"]
    when = f"{p['started_on']:%-d %b %Y}" if p.get("started_on") else ""
    return _li(when, head, open_href(open=f"{REF}:p/{p['key']}"), org + (f" · held by {holders}" if p.get("joint") else ""))


def declared_li(d: dict, open_href) -> str:
    who = f"declared by {d['member']}" + (f" ({d['capacity']})" if d.get("capacity") else "")
    body = "Parliament's register of pecuniary interests" if d["source"] == "mp" else f"{d['body']}'s register of interests"
    org = " · ".join(x for x in (who, body, f"held as {d['holder_company']}" if d.get("holder_company") else "") if x)
    years = re.findall(r"(?:19|20)\d\d", str(d.get("last_as_at") or ""))      # councils print the day as text
    return _li(max(years) if years else "", d["declared"], open_href(open=f"{REF}:d/{d['key']}"), org)


#: the note at the top of the page (Arthur, 8 December 2026)
NOT_A_FEED = "Not a feed, a list of packaged holdings"


def page(conn, since: dt.date, until: dt.date, f: dict, open_href) -> str:
    """The list: parcels (newest allocations first) and declared trusts, by kind; the window only when it is set."""
    kind = (f.get("kind") or "").strip()
    dated = bool(f.get("since") or f.get("until"))
    out = [f'<p class="pp-notfeed">{esc(NOT_A_FEED)}</p>']
    if kind in ("", JOINT, TRUSTEE):
        got, n = packages(conn, f)
        sp = spans(conn, [g["key"] for g in got])
        say = f"{n:,} package{'' if n == 1 else 's'}" + (f", the largest {len(got)} shown" if n > len(got) else "")
        out.append(f'<section class="pp-sec"><h2>Packages of holdings: the same holders in many companies, the most first <span class="n">'
                   f'{esc(say)}</span></h2>'
                   + (f'<ul class="pp-lines">{"".join(package_li(g, open_href, sp.get(g["key"])) for g in got)}</ul>' if got
                      else '<p class="why">none found with these filters</p>') + "</section>")
        got, n = parcels(conn, f, since if dated else None, until if dated else None)
        say = (f"{n:,} parcel{'' if n == 1 else 's'}" + (f", the newest {len(got)} shown: narrow by name or holder"
                                                         if n > len(got) else "")
               + (f", allocated {since:%-d %b %Y} to {until:%-d %b %Y}" if dated else ""))
        out.append(f'<section class="pp-sec"><h2>Every shareholding held in trust <span class="n">{esc(say)}</span></h2>'
                   + (f'<ul class="pp-lines">{"".join(parcel_li(p, open_href) for p in got)}</ul>' if got
                      else '<p class="why">none found with these filters</p>') + "</section>")
    if kind in ("", DECLARED):
        got, n = declared(conn, f)
        say = f"{n:,} declared" + (f", {len(got)} shown" if n > len(got) else "")
        out.append(f'<section class="pp-sec"><h2>Trusts members declared <span class="n">{esc(say)}</span></h2>'
                   + (f'<ul class="pp-lines">{"".join(declared_li(d, open_href) for d in got)}</ul>' if got
                      else '<p class="why">none found with these filters</p>') + "</section>")
    out.append(f'<p class="pp-filter">{esc(FOR_WHOM)}</p>')
    return "".join(out)


# ── the inspector ────────────────────────────────────────────────────────────────────────────────────────────────

def _holder_line(h: dict) -> Line:
    if h.get("suppressed"):
        return Line(h["name"], "name suppressed by the register", watch=("none",))
    note = ", ".join(x for x in (h.get("word") or "", h.get("holder_type") or "",
                                 f"{_n(h['shares'])} shares" if h.get("shares") is not None else "") if x)
    if h.get("holder_key"):
        return Line(h["name"], note + f"; its register row by {h['basis']}", ref=f"companies:{h['holder_key']}")
    return Line(h["name"], note, ref=f"shareholders:{h['key']}")


def inspect_parcel(conn, key: str) -> Inspection:
    got = _rows(conn, "SELECT key, entity_key, company, company_number, nzbn, parcel, shares, issued, holders, joint, "
                      "trustee, name, started_on, candidate, candidate_ruling, document FROM pub.trust_parcels "
                      "WHERE key = %s", (key,))
    if not got:
        return Inspection(title="A trust parcel", why="no parcel with this key: the trusts are rebuilt after every "
                                                      "companies load")
    p = got[0]
    holders = _rows(conn, "SELECT key, position, name, suppressed, holder_type, word, holder_key, basis, shares, "
                          "holder_company FROM pub.trust_holdings WHERE parcel_key = %s ORDER BY position", (key,))
    sections = [("Holders, as filed", tuple(_holder_line(h) for h in holders)),
                ("The company and its shares", (Line(p["company"] or "a company the register names",
                                                     f"{share_of(p['shares'], p['issued'])}; parcel {p['parcel']}"
                                                     + (f"; company {p['company_number']}" if p.get("company_number") else ""),
                                                     ref=f"companies:{p['entity_key']}"),))]
    companies = [h for h in holders if h.get("holder_key")]
    for h in companies:
        people = _rows(conn, "SELECT director_key, name, suppressed, appointed_on FROM pub.trust_holder_people "
                             "WHERE holder_key = %s ORDER BY appointed_on NULLS LAST, name", (h["holder_key"],))
        sections.append((f"The people behind {h['holder_company'] or h['name']}: its directors",
                         tuple(Line(x["name"], "name suppressed by the register", watch=("none",)) if x["suppressed"]
                               else Line(x["name"], f"director since {_day(x['appointed_on'])}" if x["appointed_on"]
                                         else "director", ref=f"directors:{x['director_key']}") for x in people)))
    if p.get("candidate"):
        others = _rows(conn, "SELECT key, company, shares, issued FROM pub.trust_parcels WHERE candidate = %s AND key <> %s "
                             "ORDER BY company, key LIMIT 60", (p["candidate"], key))
        sections.append(("Same holders in other companies (candidate, unruled)",
                         (Line(UNRULED, watch=("none",)),) + tuple(
                             Line(o["company"] or "a company", share_of(o["shares"], o["issued"]), ref="",
                                  href=f"/panoptic/trusts?open={REF}:p/{o['key']}", watch=("none",)) for o in others)))
    hk = [h["holder_key"] for h in companies]
    decl = _rows(conn, "SELECT key, member, body, declared, capacity, last_as_at FROM pub.trust_declared "
                       "WHERE holder_key = ANY(%s) ORDER BY last_as_at DESC", (hk,)) if hk else []
    sections.append(("Declarations naming it", tuple(
        Line(f"{d['member']}: {d['declared']}", ", ".join(x for x in (d.get("capacity") or "", d["body"],
                                                                     str(d.get("last_as_at") or "")) if x),
             href=f"/panoptic/trusts?open={REF}:d/{d['key']}", watch=("none",)) for d in decl)))
    sections.append(("Who it is for", (Line(FOR_WHOM, watch=("none",)),)))
    when = " · ".join(x for x in (kind_of(p).capitalize(), f"allocated {_day(p['started_on'])}" if p.get("started_on") else "",
                                  "the companies register's latest monthly file") if x)
    return Inspection(title=p["name"], when=when,
                      links=(("the register's file", f"/doc/{p['document']}"),) if p.get("document") else (),
                      sections=tuple(sections))


def inspect_package(conn, key: str) -> Inspection:
    """A package: who holds it, what it comes to in one place, then its companies newest first, each opening the
    company's dossier; a holding is said only where it differs from the rest (not wholly held, not joint)."""
    got = _rows(conn, "SELECT key, holder_names, parcels, companies, ruling, note FROM pub.trust_candidate_groups "
                      "WHERE key = %s", (key,))
    if not got:
        return Inspection(title="A package of holdings", why="no package with this key: the trusts are rebuilt after "
                                                             "every companies load")
    g = got[0]
    ps = _rows(conn, "SELECT key, company, entity_key, shares, issued, started_on, joint, trustee FROM pub.trust_parcels "
                     "WHERE candidate = %s ORDER BY started_on DESC NULLS LAST, company, key", (key,))
    holders = _rows(conn, "SELECT key, position, name, suppressed, holder_type, word, holder_key, basis, shares, "
                          "holder_company FROM pub.trust_holdings WHERE parcel_key = %s ORDER BY position",
                    (ps[0]["key"],)) if ps else []
    n = len(ps)
    whole = [p for p in ps if p.get("issued") and p.get("shares") == p.get("issued")]
    joint = [p for p in ps if p.get("joint")]
    trustee = [p for p in ps if p.get("trustee")]
    dated = [p["started_on"] for p in ps if p.get("started_on")]
    words = collections.Counter(" ".join((p.get("company") or "").split()[:2]) for p in ps if p.get("company"))
    common, k = words.most_common(1)[0] if words else ("", 0)

    def share(part: list, said: str) -> str:
        return f"all {n:,} {said}" if len(part) == n else f"{len(part):,} of {n:,} {said}"
    summary = [Line(share(whole, "wholly owned by them (every share)"), watch=("none",)),
               Line(share(joint, "held jointly, in all their names together"), watch=("none",))]
    if trustee:
        summary.append(Line(share(trustee, "with a trustee company among the holders"), watch=("none",)))
    if dated:
        summary.append(Line(f"shares allocated from {_day(min(dated))} to {_day(max(dated))}", watch=("none",)))
    if k > 1 and k >= n // 2:
        summary.append(Line(f"{k:,} of the companies' names begin \u201c{common}\u201d", watch=("none",)))

    def line(p: dict) -> Line:
        odd = [x for x in (share_of(p["shares"], p["issued"]) if p not in whole else "",
                           "not joint" if p not in joint else "") if x]
        note = " · ".join([f"allocated {_day(p['started_on'])}" if p.get("started_on") else "no allocation date"] + odd)
        return Line(p["company"] or "a company the register names", note,
                    href=dossier_href(f"companies:{p['entity_key']}") if p.get("entity_key") else
                    f"/panoptic/trusts?open={REF}:p/{p['key']}", watch=("none",))
    import dataclasses                          # a holder's shares in one company say nothing of the package
    who = tuple(dataclasses.replace(ln, note=re.sub(r",? [\d,]+ shares?", "", ln.note or ""))
                for ln in (_holder_line(h) for h in holders))
    sections = [("Who holds them", who),
                ("What it comes to", tuple(summary)),
                (f"The companies ({n:,}), newest first", tuple(line(p) for p in ps)),
                ("What this is", (Line(UNRULED, watch=("none",)),) + (
                    (Line(g["note"], watch=("none",)),) if g.get("note") else ()) + (Line(FOR_WHOM, watch=("none",)),))]
    return Inspection(title=_both(g.get("holder_names")) or "A package of holdings",
                      when=f"together hold shares in {n:,} companies" + (
                          f", {_years((min(dated), max(dated)))}" if dated else ""),
                      sections=tuple(sections))


def inspect_declared(conn, key: str) -> Inspection:
    got = _rows(conn, "SELECT key, source, body, member, declared, capacity, first_as_at, last_as_at, years, rows, "
                      "holder_key, holder_company, holdings FROM pub.trust_declared WHERE key = %s", (key,))
    if not got:
        return Inspection(title="A declared trust", why="no declared trust with this key: the trusts are rebuilt after "
                                                        "every companies load")
    d = got[0]
    register = "Parliament's register of pecuniary interests" if d["source"] == "mp" else f"{d['body']}'s register of interests"
    seen = (f"declared in {d['years']} register{'s' if d['years'] != 1 else ''}, {d['first_as_at']} to {d['last_as_at']}"
            if d["years"] > 1 else f"declared {d['last_as_at'] or ''}".strip())
    sections = [("Declared", (Line(d["member"], ", ".join(x for x in (d.get("capacity") or "", register) if x),
                                   watch=("none",)), Line(seen, watch=("none",))))]
    if d.get("holder_key"):
        ps = _rows(conn, "SELECT p.key, p.company, p.shares, p.issued FROM pub.trust_parcels p JOIN pub.trust_holdings h "
                         "ON h.parcel_key = p.key WHERE h.holder_key = %s ORDER BY p.company LIMIT 60", (d["holder_key"],))
        sections.append((f"Held as {d['holder_company']} (the exact name)",
                         (Line(d["holder_company"], "the company of exactly the declared name",
                               ref=f"companies:{d['holder_key']}"),) + tuple(
                             Line(p["company"] or "a company", share_of(p["shares"], p["issued"]),
                                  href=f"/panoptic/trusts?open={REF}:p/{p['key']}", watch=("none",)) for p in ps)))
    else:
        sections.append(("Shareholdings", (Line("no company holding shares bears exactly this name; a trust's "
                                                "trustees often hold under their own names", watch=("none",)),)))
    sections.append(("Who it is for", (Line(FOR_WHOM + (f" This member declared an interest as {d['capacity']}."
                                                        if d.get("capacity") else ""), watch=("none",)),)))
    return Inspection(title=d["declared"], when=f"declared by {d['member']}, {d['body']}", sections=tuple(sections))


def inspect(conn, ref: str) -> Inspection | None:
    """The trust inspector for trust:p/<parcel>, trust:d/<declared> or trust:g/<package>; None for any other row (the record inspector)."""
    view, _, key = (ref or "").partition(":")
    if view != REF:
        return None
    kind, _, rest = key.partition("/")
    if kind == "p" and rest:
        return inspect_parcel(conn, rest)
    if kind == "d" and rest:
        return inspect_declared(conn, rest)
    if kind == "g" and rest:
        return inspect_package(conn, rest)
    return Inspection(title="A trust", why="not a trust's address")


# ── stories: the parcels allocated in the window (the index and the feed) ─────────────────────────────────────────

def stories(conn, since: dt.date, until: dt.date, f: dict, limit: int) -> list[Story]:
    got, _ = parcels(conn, f or {}, since, until, limit)
    out = []
    for p in got:
        if not p.get("started_on"):
            continue
        names = [Name(p["company"], "organisation", f"companies:{p['entity_key']}")] if p.get("company") else []
        names += [Name(n, "", "") for n in (p.get("holder_names") or ())[:6] if n != "[name suppressed]"]
        out.append(Story(key=p["key"], on=p["started_on"],
                         headline=f"{p['name']}: shares in {p['company'] or 'a company'}",
                         blurb=f"{share_of(p['shares'], p['issued'])}; {kind_of(p)}.",
                         section="Joint parcels" if p.get("joint") else "Trustee holders", names=tuple(names),
                         inspect=f"{REF}:p/{p['key']}"))
    return out


DOMAIN = Domain(key="trusts", label="Trusts", date_column=DATE_COLUMN, stories=stories,
                filters=(Filter("kind", "Kind", "choice", lambda conn: list(KINDS)),
                         Filter("holder", "Holder", "text")),
                limits=LIMITS, sections=("Joint parcels", "Trustee holders"), common=("name",),
                inspect=inspect, page=page)
