"""Two of the legal report's sections redrawn short for Panoptic (Arthur, 9 December 2026: "let's make these more
readable and concise: Its officers and holders of record, with their dates, The companies those people share, with
dates: the conflict web"). The report's own rows are used as they are; only how they are said changes. Every name opens
its Panoptic dossier. The full wording stays in the shared report (products/report), which other surfaces draw.
"""
from __future__ import annotations

import collections
import datetime as dt
import re
import urllib.parse

from products.board.panes import esc

DOSSIER = "/panoptic/dossier"
_SHARES = re.compile(r"([\d,]+) shares")
_OF = re.compile(r"\b(?:holder of record of|DIRECTOR of|Director of|of) (.+?)(?: \((?:entity|INACTIVE|person|other)\)|, as |, [\d,]+ shares|$)")
_THROUGH = re.compile(r"through a person on the subject \(([^)]+)\)")
_STATUS = re.compile(r": ([A-Za-z][A-Za-z &-]+?)(?: LTD| ULTD| COOP| ASIR|,| NZBN|$)")
_COMPANY = re.compile(r"^(companies:companies/\d{13})")


def _when(d) -> str:
    try:
        return dt.date.fromisoformat(str(d)[:10]).strftime("%b %Y")
    except (TypeError, ValueError):
        return ""


def _span(it: dict) -> str:
    d = it.get("dates") or {}
    a, b = _when(d.get("start")), _when(d.get("end"))
    if a and b:
        return f"{a} – {b}"
    if a:
        return f"since {a}"
    return f"until {b}" if b else ""


def _link(name: str, ref: str) -> str:
    name = (name or "").split(" · ")[0].strip()
    if not ref:
        return esc(name)
    return f'<a href="{esc(DOSSIER + "?" + urllib.parse.urlencode({"d": ref}))}">{esc(name)}</a>'


def _company_ref(ref: str) -> str:
    m = _COMPANY.match(ref or "")
    return m.group(1) if m else ref


def _table(head: tuple, rows: list) -> str:
    if not rows:
        return ""
    return ('<table class="rs"><thead><tr>' + "".join(f"<th>{esc(h)}</th>" for h in head) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows) + "</tbody></table>")


def officers(items: list, party: str) -> str:
    """Who runs and owns it, now and before; what it holds itself; its registered office."""
    now_dir, now_hold, former, own, office = [], [], [], [], []
    for it in items:
        if it.get("suppressed"):
            continue
        view, ended = it.get("view") or "", bool((it.get("dates") or {}).get("end"))
        st = it.get("statement") or ""
        if view == "company_addresses":
            office.append(it)
        elif view == "company_lookup_holdings" and st.startswith(party):
            own.append(it)
        elif view in ("shareholders", "company_lookup_holdings"):
            (former if ended or " past " in st else now_hold).append(("Shareholder", it))
        elif view in ("directors", "company_lookup_roles"):
            (former if ended or "INACTIVE" in st else now_dir).append(("Director", it))
    out = []
    out.append('<p class="rs-g">Directors now</p>' + (_table(("Name", "Since"), [
        (_link(it["title"], it.get("ref")), esc(_span(it).replace("since ", ""))) for _, it in now_dir])
        or '<p class="rs-none">none in the latest companies file</p>'))
    if now_hold:
        out.append('<p class="rs-g">Shareholders now</p>' + _table(("Name", "Shares", "Since"), [
            (_link(it["title"], it.get("ref")),
             esc((_SHARES.search(it.get("statement") or "") or [None, ""])[1]),
             esc(_span(it).replace("since ", "") or "not dated")) for _, it in now_hold]))
    if former:
        former.sort(key=lambda x: str((x[1].get("dates") or {}).get("end") or ""), reverse=True)
        out.append(f'<p class="rs-g">Former directors and shareholders <span class="n">{len(former)}</span></p>'
                   + _table(("Name", "Role", "When"), [(_link(it["title"], it.get("ref")), esc(role), esc(_span(it)))
                                                       for role, it in former]))
    if own:
        out.append('<p class="rs-g">Its own shareholdings in other companies</p>' + _table(("Company", "When"), [
            (_link((_OF.search(it.get("statement") or "") or [None, it.get("title")])[1], _company_ref(it.get("ref"))),
             esc(("held in the past" if " past " in (it.get("statement") or "") else "held now")
                 + ("; first filed " + _span(it).replace("since ", "") if _span(it).startswith("since") else
                    ("; " + _span(it) if _span(it) else "")))) for it in own]))
    if office:
        it = office[0]
        out.append(f'<p class="rs-g">Registered office</p><p class="rs-line">{esc(it.get("title"))}'
                   f' <span class="n">{esc(_span(it))}</span></p>')
    out.append('<p class="rs-note">As the Companies Register files them. A shareholder is the holder of record: a '
               'nominee or trustee holds for someone else.</p>')
    return "".join(out)


def web(items: list) -> str:
    """Each director's other companies; the people who sit with them on several of those; same-name rows apart."""
    by_officer = collections.defaultdict(list)
    beside = collections.defaultdict(lambda: {"ref": "", "companies": []})
    spelled = []
    for it in items:
        if it.get("suppressed"):
            continue
        rule = str(it.get("rule") or "")
        if rule.startswith("name-only"):
            spelled.append(it)
        elif it.get("kind") == "organisation":
            m = _THROUGH.search(it.get("reason") or "")
            by_officer[m.group(1) if m else "a director"].append(it)
        elif rule == "beside-officer":
            name = (it.get("title") or "").split(" · ")[0]
            b = beside[name]
            b["ref"] = b["ref"] or it.get("ref")
            co = (_OF.search(it.get("statement") or "") or [None, ""])[1]
            if co and co not in b["companies"]:
                b["companies"].append(co)
    out = ['<p class="rs-note">These are the directors\' own connections, not the company\'s, and no one here is '
           'confirmed as more than a shared name.</p>']
    if not by_officer:
        out.append('<p class="rs-none">Its directors sit on no other current company.</p>')
    for officer, cos in by_officer.items():
        rows = []
        for it in sorted(cos, key=lambda x: x.get("title") or ""):
            st = (_STATUS.search(it.get("statement") or "") or [None, ""])[1].strip()
            rows.append((_link(it["title"], _company_ref(it.get("ref"))), esc(st),
                         esc(_span(it).replace("since ", "").replace(" – ", ", removed "))))
        out.append(f'<p class="rs-g">{esc(officer)} is also on <span class="n">{len(cos)}</span></p>'
                   + _table(("Company", "Status", "Registered"), rows))
    shared = sorted(((n, b) for n, b in beside.items() if len(b["companies"]) >= 2),
                    key=lambda x: (-len(x[1]["companies"]), x[0]))
    if shared:
        out.append('<p class="rs-g">People who share two or more of those boards</p>' + _table(
            ("Name", "Boards shared", "Including"),
            [(_link(n, b["ref"]), str(len(b["companies"])), esc(", ".join(b["companies"][:3])
                                                               + (" …" if len(b["companies"]) > 3 else "")))
             for n, b in shared[:20]]))
    if spelled:
        out.append('<p class="rs-g">Only the name matches: probably someone else</p>' + _table(
            ("Name", "Since"), [(_link(it["title"], _company_ref(it.get("ref")) if it.get("kind") == "organisation"
                                       else it.get("ref")), esc(_span(it).replace("since ", ""))) for it in spelled]))
    return "".join(out)


def replace(body: str, report: dict) -> str:
    """The report's HTML with the officers and conflict-web sections redrawn (each from its heading to the next)."""
    secs = {s.get("name"): s for s in report.get("sections") or ()}
    party = ((report.get("subject") or {}).get("title") or "").strip()
    for name, draw, title in (("officers", lambda s: officers(s.get("items") or [], party), "Its directors and shareholders"),
                              ("web", lambda s: web(s.get("items") or []), "Its directors' other companies")):
        s = secs.get(name)
        if not s:
            continue
        at = body.find(f"<h3>{esc(s['heading'])}")
        if at < 0:
            continue
        end = body.find("<h3", at + 4)
        end = len(body) if end < 0 else end
        body = body[:at] + f'<h3>{esc(title)}</h3><div class="rs-sec">{draw(s)}</div>' + body[end:]
    return body


CSS = """
.paper.civic .rs-sec{margin:.3rem 0 1.2rem}
.paper.civic .rs-g{font:600 14px var(--body);margin:.9rem 0 .3rem}
.paper.civic .rs-g .n{font:12px var(--data);color:var(--mute);margin-left:.3rem}
.paper.civic table.rs{border-collapse:collapse;width:100%;max-width:52rem;font-size:13.5px}
.paper.civic table.rs th{text-align:left;font:600 11.5px var(--body);color:var(--mute);text-transform:uppercase;
  letter-spacing:.04em;border-bottom:1px solid var(--line);padding:.3rem .5rem}
.paper.civic table.rs td{border-bottom:1px solid #eef1f4;padding:.3rem .5rem;vertical-align:top}
.paper.civic table.rs td:first-child{width:45%}
.paper.civic .rs-note,.paper.civic .rs-none{font-size:12.5px;color:var(--mute);margin:.3rem 0}
.paper.civic .rs-line{font-size:13.5px;margin:.2rem 0}.paper.civic .rs-line .n{color:var(--mute);font-size:12px}
"""
