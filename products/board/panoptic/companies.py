"""Panoptic's companies domain: new directors, liquidations, insolvencies (Arthur, 4 December 2026;
docs/research/panoptic-plan-2026-12-04.md). Reads published views only, through parameterised SQL.

Three sections, one story per company and event:
- New directors: `pub.company_changes` kind `director_appointed` (the monitor's dated difference between two answers
  of the NZBN register), placed by `effective_on`, the appointment day the register states (`date_basis` 'register'
  on every such row). `seen_on`, the day the monitor saw it, runs 0 to 40 days behind; placing by it would put an
  appointment of 1987, first seen this week, on this week's front page. A change dated after the day it was seen is
  never placed. `pub.directors` is not read: it is the monthly file's list, whose newest appointment is the file's cut.
- Liquidations: Gazette notices (`pub.gazette_liquidations`, by `published_on`), then a register status change to
  "In Liquidation" (`company_changes` kind `status`, by `seen_on`: the register states no day for a status) for a
  company with no notice in the window.
- Insolvencies: the Insolvency and Trustee Service register's company liquidations (`pub.insolvency_companies`, by
  `liquidated_on`), the Companies Office's monthly insolvency file (`pub.company_insolvencies`, by `started_on`: a
  receivership, a voluntary administration, a liquidation appointment) and a status change to receivership or
  voluntary administration; each for a company no earlier story in the window already carries.

Directors are people: a change the lane marks `suppressed`, or whose name is blank, never becomes a story; no address
column is read (a director's residential address is sealed and never published). The ITS register's personal
estates
(bankruptcies, no-asset procedures, debt repayment orders) and `pub.insolvency_people` are not read: they are people's
insolvencies, not companies' (the Gazette domain carries bankruptcy notices). The insolvency file's appointees are
named by their firm only. The shell's name and word filters both read the names a story carries (a company's, a
director's), in the query and again here.
"""
from __future__ import annotations

import datetime as dt

from products.board.panoptic import gazette as gazette_tab
from products.board.panoptic.domain import Domain, Filter, Name, Story

DIRECTOR, LIQUIDATION, INSOLVENCY = "director", "liquidation", "insolvency"
SECTIONS = {DIRECTOR: "New directors", LIQUIDATION: "Liquidations", INSOLVENCY: "Insolvencies"}
#: the ITS register's estate types that are a company's (the rest are a person's or a partnership's)
ITS_COMPANY_TYPES = ("Court Liquidation", "Voluntary Liquidation")

DATE_COLUMN = ("the event's own day: a director's appointment as the register states it (company_changes.effective_on); "
               "a Gazette notice's publication (gazette_liquidations.published_on); the insolvency register's "
               "liquidation day (insolvency_companies.liquidated_on); the monthly insolvency file's start "
               "(company_insolvencies.started_on); a status change's day seen (company_changes.seen_on), the register "
               "states none")

LIMITS = ("New directors come from the company monitor, which asks the register about companies the register's change "
          "search lists, so an appointment is seen up to five weeks after its day: a week's directors fill in over the "
          "following month. The Companies Office's monthly insolvency file is a month behind by its nature (the "
          "November package, cut 2 November and received 1 December, ends at 30 October); the insolvency register and "
          "the Gazette are read daily and carry the recent weeks. A status change is placed on the day the monitor saw "
          "it. Personal insolvencies (bankruptcies) are not here. There is no region filter: no published column holds "
          "a registered office's region, and the place filter is not applied.")


def _rows(conn, sql: str, params) -> list[dict]:
    cur = conn.execute(sql, params)
    names = [getattr(d, "name", None) or d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur.fetchall()]


def _like(s: str) -> str:
    return "%" + s.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _has(text, needle: str) -> bool:
    return bool(needle) and needle.lower() in (text or "").lower()


def _doc(sha) -> str:
    return f"/doc/{sha}" if sha else ""


def _day(d) -> str:
    return f"{d.day} {d:%B %Y}" if d else ""


def _company(name: str, key: str) -> Name:
    return Name(name, "organisation", f"companies:{key}" if key else "")


# ── the queries: each takes the window and the name and word filters, applied here and again in Python ──────────

def _text_clause(cols: tuple, name: str, q: str) -> tuple[str, list]:
    sql, params = "", []
    for needle in (name, q):
        if needle:
            sql += " AND (" + " OR ".join(f"{c} ILIKE %s" for c in cols) + ")"
            params += [_like(needle)] * len(cols)
    return sql, params


def directors(conn, since, until, name="", q="", limit=500) -> list[dict]:
    t, tp = _text_clause(("c.subject", "co.name"), name, q)
    return _rows(conn,
                 "SELECT c.key, c.entity_key, c.subject, c.effective_on AS on_, c.seen_on, c.document, c.suppressed, "
                 "co.name AS company FROM pub.company_changes c LEFT JOIN pub.companies co ON co.key = c.entity_key "
                 "WHERE c.kind = 'director_appointed' AND c.date_basis = 'register' AND NOT coalesce(c.suppressed, false) "
                 "AND coalesce(c.subject, '') <> '' AND c.effective_on BETWEEN %s AND %s AND c.effective_on <= c.seen_on"
                 + t + " ORDER BY c.effective_on DESC, c.key LIMIT %s", [since, until] + tp + [limit])


def gazette(conn, since, until, name="", q="", limit=500) -> list[dict]:
    t, tp = _text_clause(("company",), name, q)
    return _rows(conn,
                 "SELECT key, notice, published_on AS on_, company, company_number, appointed_by, appointed_on, "
                 "corrigendum, register_key AS entity_key, document FROM pub.gazette_liquidations "
                 "WHERE published_on BETWEEN %s AND %s AND coalesce(company, '') <> ''"
                 + t + " ORDER BY published_on DESC, key LIMIT %s", [since, until] + tp + [limit])


def status_changes(conn, since, until, name="", q="", limit=500) -> list[dict]:
    t, tp = _text_clause(("co.name",), name, q)
    return _rows(conn,
                 "SELECT c.key, c.entity_key, c.before, c.after, c.seen_on AS on_, c.document, co.name AS company "
                 "FROM pub.company_changes c LEFT JOIN pub.companies co ON co.key = c.entity_key "
                 "WHERE c.kind = 'status' AND c.seen_on BETWEEN %s AND %s AND (c.after ILIKE '%%liquidation%%' "
                 "OR c.after ILIKE '%%receivership%%' OR c.after ILIKE '%%administration%%') "
                 "AND coalesce(c.before, '') NOT ILIKE '%%liquidation%%'"
                 + t + " ORDER BY c.seen_on DESC, c.key LIMIT %s", [since, until] + tp + [limit])


def its(conn, since, until, name="", q="", limit=500) -> list[dict]:
    t, tp = _text_clause(("name",), name, q)
    return _rows(conn,
                 "SELECT key, entity_key, name AS company, insolvency_type, status, liquidated_on AS on_, document, "
                 "suppressed FROM pub.insolvency_companies WHERE insolvency_type = ANY(%s) AND NOT coalesce(suppressed, false) "
                 "AND liquidated_on BETWEEN %s AND %s AND coalesce(name, '') <> ''"
                 + t + " ORDER BY liquidated_on DESC, key LIMIT %s", [list(ITS_COMPANY_TYPES), since, until] + tp + [limit])


def insolvency_file(conn, since, until, name="", q="", limit=500) -> list[dict]:
    t, tp = _text_clause(("entity_name",), name, q)
    return _rows(conn,
                 "SELECT DISTINCT ON (entity_key, insolvency_type, started_on) key, entity_key, entity_name AS company, "
                 "insolvency_type, appointment_type, started_on AS on_, organisation, document, place "
                 "FROM pub.company_insolvencies WHERE started_on BETWEEN %s AND %s AND coalesce(entity_name, '') <> ''"
                 + t + " ORDER BY entity_key, insolvency_type, started_on, key LIMIT %s", [since, until] + tp + [limit])


# ── rows into stories ─────────────────────────────────────────────────────────────────────────────────────────

def director_story(r: dict) -> Story | None:
    if r.get("suppressed") or not (r.get("subject") or "").strip():
        return None
    if r.get("seen_on") and r["on_"] > r["seen_on"]:
        return None
    company = r.get("company") or "a company the register names"
    return Story(key=f"director:{r['key']}", on=r["on_"], section=SECTIONS[DIRECTOR],  inspect=f"company_changes:{r['key']}",
                 headline=f"{r['subject']} appointed director of {company}",
                 blurb=f"Appointed {_day(r['on_'])}, as the register states; seen {_day(r.get('seen_on'))}.",
                 names=(Name(r["subject"], "person", f"company_changes:{r['key']}"), _company(company, r.get("entity_key"))),
                 source=_doc(r.get("document")), source_label="the NZBN register's entity detail, as it answered",
                 tags=(("event", DIRECTOR),))


def gazette_story(r: dict) -> Story:
    by = {"shareholders": "by the shareholders", "court": "by the court", "board": "by the board",
          "creditors": "by the creditors"}.get(r.get("appointed_by") or "", "")
    blurb = " ".join(x for x in (f"Liquidators appointed {by}".strip() + (f" on {_day(r['appointed_on'])}" if r.get("appointed_on") else "") + ".",
                                 "A correction of an earlier notice." if r.get("corrigendum") else "") if x)
    return Story(key=f"gazette:{r['key']}", on=r["on_"], section=SECTIONS[LIQUIDATION], inspect=f"gazette_liquidations:{r['key']}",
                 headline=f"{r['company']} placed in liquidation" + (" (correction)" if r.get("corrigendum") else ""),
                 blurb=blurb, names=(_company(r["company"], r.get("entity_key")),),
                 source=_doc(r.get("document")), source_label=f"Gazette notice {r.get('notice') or ''}".strip(),
                 tags=(("event", LIQUIDATION),))


def status_story(r: dict) -> Story:
    company = r.get("company") or "A company the register names"
    after = r.get("after") or ""
    section = LIQUIDATION if "liquidation" in after.lower() else INSOLVENCY
    return Story(key=f"status:{r['key']}", on=r["on_"], section=SECTIONS[section], inspect=f"company_changes:{r['key']}",
                 headline=f"{company}: {r.get('before') or 'a status'} to {after}",
                 blurb=f"The register's status changed; seen {_day(r['on_'])} (the register states no day for a status).",
                 names=(_company(company, r.get("entity_key")),),
                 source=_doc(r.get("document")), source_label="the NZBN register's entity detail, as it answered",
                 tags=(("event", section),))


def its_story(r: dict) -> Story | None:
    if r.get("suppressed"):
        return None
    return Story(key=f"its:{r['key']}", on=r["on_"], section=SECTIONS[INSOLVENCY], inspect=f"insolvency_companies:{r['key']}",
                 headline=f"{r['company']}: {(r.get('insolvency_type') or 'liquidation').lower()}",
                 blurb=f"On the insolvency register from {_day(r['on_'])}" + (f"; {r['status'].lower()}" if r.get("status") else "") + ".",
                 names=(_company(r["company"], r.get("entity_key")),),
                 source=_doc(r.get("document")), source_label="the insolvency register's entry",
                 tags=(("event", INSOLVENCY),))


def file_story(r: dict) -> Story:
    kind = r.get("insolvency_type") or "an insolvency"
    how = r.get("appointment_type") or ""
    return Story(key=f"file:{r['key']}", on=r["on_"], section=SECTIONS[INSOLVENCY], inspect=f"company_insolvencies:{r['key']}",
                 headline=f"{r['company']}: {kind.lower()} from {_day(r['on_'])}",
                 blurb="; ".join(x for x in (how, f"appointed: {r['organisation']}" if r.get("organisation") else "") if x),
                 names=(_company(r["company"], r.get("entity_key")),),
                 source=_doc(r.get("document")),
                 source_label=f"the Companies Office's monthly insolvency file, {r.get('place') or ''}".rstrip(", "),
                 tags=(("event", INSOLVENCY),))


def _match(s: Story, name: str, q: str) -> bool:
    """The name and word filters read the names a story carries, as the SQL does: a story is never dropped or kept by
    a text the query did not read."""
    names = " ".join(n.text for n in s.names)
    return (not name or _has(names, name)) and (not q or _has(names, q))


def _quota(by: dict, limit: int) -> list[Story]:
    """Newest first within each section; every section gets a share of `limit` before the newest of the rest fill it."""
    lists = [sorted(v, key=lambda s: (s.on, s.key), reverse=True) for v in by.values() if v]
    if not lists:
        return []
    share = max(1, limit // len(lists))
    out = [s for v in lists for s in v[:share]]
    rest = sorted((s for v in lists for s in v[share:]), key=lambda s: (s.on, s.key), reverse=True)
    out += rest[:max(0, limit - len(out))]
    return sorted(out[:limit], key=lambda s: (s.on, s.key), reverse=True)


def stories(conn, since: dt.date, until: dt.date, f: dict, limit: int) -> list[Story]:
    f = f or {}
    event = (f.get("event") or "").strip().lower()
    name, q = (f.get("name") or "").strip(), (f.get("q") or "").strip()
    want = lambda k: not event or event == k  # noqa: E731
    cap = max(limit * 4, 400)
    by: dict[str, list[Story]] = {DIRECTOR: [], LIQUIDATION: [], INSOLVENCY: []}
    seen: set = set()          # (entity key) already carrying a liquidation or insolvency story

    def put(s: Story | None, entity_key=None):
        if s is None or not (since <= s.on <= until) or not _match(s, name, q):
            return
        if entity_key:
            if (s.section, entity_key) in seen or (SECTIONS[LIQUIDATION], entity_key) in seen:
                return
            seen.add((s.section, entity_key))
        sec = next(k for k, v in SECTIONS.items() if v == s.section)
        if want(sec):
            by[sec].append(s)

    if want(DIRECTOR):
        for r in directors(conn, since, until, name, q, cap):
            put(director_story(r))
    if want(LIQUIDATION) or want(INSOLVENCY):
        changes = status_changes(conn, since, until, name, q, cap)
        for r in gazette(conn, since, until, name, q, cap):
            put(gazette_story(r), r.get("entity_key"))
        for r in changes:
            if "liquidation" in (r.get("after") or "").lower():
                put(status_story(r), r.get("entity_key"))
        if want(INSOLVENCY):
            for r in its(conn, since, until, name, q, cap):
                put(its_story(r), r.get("entity_key"))
            for r in insolvency_file(conn, since, until, name, q, cap):
                put(file_story(r), r.get("entity_key"))
            for r in changes:
                if "liquidation" not in (r.get("after") or "").lower():
                    put(status_story(r), r.get("entity_key"))
    return _quota(by, limit)


EVENTS = ((DIRECTOR, "New directors"), (LIQUIDATION, "Liquidations"), (INSOLVENCY, "Insolvencies"))

DOMAIN = Domain(key="companies", label="Companies", date_column=DATE_COLUMN, stories=stories,
                filters=(Filter("event", "Event", "choice", lambda conn: list(EVENTS)),),
                limits=LIMITS, sections=tuple(SECTIONS.values()), common=("name", "q"),
                tab_label="Register", tabs=(("gazette", "Gazette", gazette_tab.COMPANY_TAB),))
