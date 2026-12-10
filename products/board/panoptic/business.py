"""Businesses that are not companies, in the shared report (Arthur, 10 December 2026: farm businesses that are not
companies, "build it all into the shared report"): the sole traders, partnerships and trusts the NZBN register lists under
the party's name or its people's names (pub.business_name_hits; the search: registers/companies/monitor.py, its legal
position docs/legal/positions/nzbn-name-search.md).

Each report asks the register for its names through the product login (pub.request_name_search); the answers arrive
with the monitor's next request run, within about three hours. The register's search is loose (a part of a word
matches), so an entry is kept only where it carries every word of the name asked, or, for a person, their surname as a
word and is a partnership or a trust. A name is not a person: every entry is said to be a same name only."""
from __future__ import annotations

import re

from products.board.panes import esc

PRODUCT = "panoptic-deep-search"
COMPANY_WORDS = re.compile(r"\b(limited|ltd|incorporated|inc|company|co)\b\.?", re.I)
GROUPS = ("partnership", "trust")


def _words(s: str) -> list:
    return re.findall(r"[a-z0-9]+", (s or "").lower())


def terms(report: dict) -> list:
    """(term, kind) the report asks: the party's name without "Limited", and each of its people's full names."""
    from products.board.panoptic import land
    subj = report.get("subject") or {}
    out = []
    name = (subj.get("title") or "").strip()
    if (subj.get("ref") or "").startswith("companies:"):
        bare = " ".join(COMPANY_WORDS.sub(" ", name).split())
        if len(bare) >= 3:
            out.append((bare, "party"))
    for p in land._people(report):
        if len(p.split()) >= 3:
            out.append((p, "person"))
    return list(dict.fromkeys(out))


def ask(conn, report: dict) -> int:
    """Each term asked of the register (a term asked within a day is not asked again); the count asked."""
    from products.board import db
    ts = terms(report)
    if not ts:
        return 0
    with db.scan_connect() as pc:
        for t, _ in ts:
            pc.execute("SELECT pub.request_name_search(%s, %s)", (t, PRODUCT))
    return len(ts)


def kept(term: str, kind: str, hit: dict) -> bool:
    want, have = _words(term), set(_words(hit.get("name")) + _words(hit.get("trading_names")))
    if all(w in have for w in want):
        return True
    t = (hit.get("type_description") or hit.get("entity_type") or "").lower()
    return kind == "person" and want and want[-1] in have and any(g in t for g in GROUPS)


def gather(conn, report: dict) -> dict:
    """{'terms': [(term, kind)], 'hits': {term: [hit]}, 'waiting': [term]}."""
    ts = terms(report)
    if not ts:
        return {"terms": [], "hits": {}, "waiting": []}
    rows = conn.execute(
        "SELECT term, nzbn, name, entity_type, type_description, status, registered_on, industry, trading_names "
        "FROM pub.business_name_hits WHERE lower(term) = ANY(%s)", ([t.lower() for t, _ in ts],)).fetchall()
    cols = ("term", "nzbn", "name", "entity_type", "type_description", "status", "registered_on", "industry",
            "trading_names")
    by = {}
    for r in rows:
        h = dict(zip(cols, r))
        by.setdefault(h["term"].lower(), []).append(h)
    answered = {r[0].lower() for r in conn.execute(
        "SELECT DISTINCT term FROM pub.business_name_hits WHERE lower(term) = ANY(%s)", ([t.lower() for t, _ in ts],))}
    hits = {t: [h for h in by.get(t.lower(), []) if kept(t, k, h)] for t, k in ts}
    return {"terms": ts, "hits": {t: v for t, v in hits.items() if v},
            "waiting": [t for t, _ in ts if t.lower() not in answered]}


def html(found: dict) -> str:
    """The section: nothing when no name was asked."""
    if not found["terms"]:
        return ""
    out = ['<details class="bz" open><summary>Businesses that are not companies</summary>']
    if found["hits"]:
        for t, hs in found["hits"].items():
            rows = "".join(
                f'<tr><td>{esc(h["name"])}</td><td>{esc(h["type_description"] or h["entity_type"] or "")}</td>'
                f'<td>{esc(h["status"] or "")}</td>'
                f'<td>{h["registered_on"].year if h.get("registered_on") else ""}</td>'
                f'<td>{esc(h["industry"] or "")}</td><td>{esc(h["trading_names"] or "")}</td></tr>' for h in hs)
            out.append(f'<p class="bz-h">Listed under the name {esc(t)}: same name only.</p>'
                       '<table class="bz-t"><tr><th>Name</th><th>Kind</th><th>Status</th><th>Since</th>'
                       '<th>Industry</th><th>Trading as</th></tr>' + rows + "</table>")
    else:
        out.append('<p class="bz-h">No sole trader, partnership or trust found under these names.</p>'
                   if not found["waiting"] else "")
    if found["waiting"]:
        out.append(f'<p class="bz-note">Asked of the business-number register today for {len(found["waiting"])} '
                   f'name(s); the answers arrive within about three hours.</p>')
    out.append('<p class="bz-note">From the NZBN register: sole traders, partnerships and trusts that hold a business '
               'number. Many do not, and the register does not say who benefits from a trust.</p></details>')
    return "".join(out)


CSS = """
.paper.civic .bz{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:.6rem 1rem;margin:1rem 0}
.paper.civic .bz summary{font-weight:600;cursor:pointer}
.paper.civic .bz-h{margin:.7rem 0 .3rem;font-size:14px}
.paper.civic .bz-t{border-collapse:collapse;width:100%;font-size:13px}
.paper.civic .bz-t th,.paper.civic .bz-t td{border-bottom:1px solid var(--line);padding:.3rem .45rem;text-align:left;vertical-align:top}
.paper.civic .bz-t th{font-size:11.5px;text-transform:uppercase;color:var(--mute)}
.paper.civic .bz-note{font-size:12.5px;color:var(--mute);margin:.6rem 0 0}
"""
