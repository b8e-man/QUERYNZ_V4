"""Two of the legal report's sections redrawn short for Panoptic (Arthur, 9 December 2026: "let's make these more
readable and concise: Its officers and holders of record, with their dates, The companies those people share, with
dates: the conflict web"). The report's own rows are used as they are; only how they are said changes. Every name opens
its Panoptic dossier. The full wording stays in the shared report (products/report), which other surfaces draw.
"""
from __future__ import annotations

import collections
import datetime as dt
import contextvars
import re
import urllib.parse

from products.board.panes import esc

DOSSIER = "/panoptic/dossier"
_SHARES = re.compile(r"([\d,]+) shares")
_OF = re.compile(r"\b(?:holder of record of|of record in|DIRECTOR of|Director of|of) (.+?)(?: \((?:entity|INACTIVE|person|other)\)|, as |, [\d,]+ shares|$)")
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


#: each record's view, by its report ref, for the report being drawn: a report names a record `<register>:<key>`, the
#: dossier `<view>:<key>`, and only the companies register's own rows read the same both ways (Arthur, 9 December 2026:
#: "the record links dont open anything")
VIEWS = contextvars.ContextVar("report_sections_views", default={})


def bind(report: dict) -> None:
    """The views of every record the report carries, so its links open their dossiers."""
    m = {}
    for sec in report.get("sections") or ():
        for it in sec.get("items") or ():
            if it.get("ref") and it.get("view"):
                m[it["ref"]] = it["view"]
    subj = report.get("subject") or {}
    if subj.get("ref") and subj.get("view"):
        m[subj["ref"]] = subj["view"]
    VIEWS.set(m)


def dossier_d(ref: str) -> str:
    """A report ref as the dossier's `d=`: its view, then its key."""
    view = VIEWS.get().get(ref)
    return f"{view}:{ref.partition(':')[2]}" if view else ref


def _link(name: str, ref: str, whole: bool = False) -> str:
    name = (name or "").strip() if whole else (name or "").split(" · ")[0].strip()
    if not ref:
        return esc(name)
    return f'<a href="{esc(DOSSIER + "?" + urllib.parse.urlencode({"d": dossier_d(ref)}))}">{esc(name)}</a>'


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
            by_officer[m.group(1) if m else ""].append(it)
        elif rule == "beside-officer":
            name = (it.get("title") or "").split(" · ")[0]
            b = beside[name]
            b["ref"] = b["ref"] or it.get("ref")
            co = (_OF.search(it.get("statement") or "") or [None, ""])[1]
            if co and co not in b["companies"]:
                b["companies"].append(co)
    out = ['<p class="rs-note">A matching name may be a different person.</p>']
    if not by_officer:
        out.append('<p class="rs-none">Its directors and shareholders are on no other current company.</p>')
    for officer, cos in by_officer.items():
        rows = []
        for it in sorted(cos, key=lambda x: x.get("title") or ""):
            if (it.get("title") or "").strip().lower() == officer.strip().lower():
                continue                       # a company shareholder is not its own other company
            st = (_STATUS.search(it.get("statement") or "") or [None, ""])[1].strip()
            rows.append((_link(it["title"], _company_ref(it.get("ref"))), esc(st),
                         esc(_span(it).replace("since ", "").replace(" – ", ", removed "))))
        if not rows:
            continue
        head = f"{officer} is also on" if officer else "Companies reached through these roles"
        # each person folded, closed by default (Arthur, 9 December 2026)
        out.append(f'<details class="rs-more"><summary>{esc(head)} <span class="n">{len(rows)}</span></summary>'
                   + _table(("Company", "Status", "Registered"), rows) + "</details>")
    shared = sorted(((n, b) for n, b in beside.items() if len(b["companies"]) >= 2),
                    key=lambda x: (-len(x[1]["companies"]), x[0]))
    if shared:
        out.append('<details class="rs-more"><summary>People who share two or more of those boards</summary>' + _table(
            ("Name", "Boards shared", "Including"),
            [(_link(n, b["ref"]), str(len(b["companies"])), esc(", ".join(b["companies"][:3])
                                                               + (" …" if len(b["companies"]) > 3 else "")))
             for n, b in shared[:20]]) + "</details>")
    if spelled:
        out.append('<details class="rs-more"><summary>Only the name matches: probably someone else</summary>' + _table(
            ("Name", "Since"), [(_link(it["title"], _company_ref(it.get("ref")) if it.get("kind") == "organisation"
                                       else it.get("ref")), esc(_span(it).replace("since ", ""))) for it in spelled])
                   + "</details>")
    return "".join(out)


_NOISE = re.compile(r", as the business-number register states it|\s*\((?:Qualified|Registered)?;? ?disqualified as the "
                    r"register states it: no\)|\s*·\s*(?:Director|Shareholder)(?=:)")
_PERSON_LINK = re.compile(r"through a person on the subject \(([^)]+)\)")


def _record(it: dict) -> str:
    """A record in a few words: its statement without the register's own boilerplate."""
    return _NOISE.sub("", " ".join((it.get("statement") or it.get("title") or "").split())).strip()


def _date(it: dict) -> str:
    d = it.get("dates") or {}
    span = _span(it)
    if span:
        return span.replace("since ", "from ")
    for k, said in (("published", "published"), ("on", ""), ("filed", "filed")):
        if d.get(k):
            return (said + " " + (_when(d[k]) or str(d[k]))).strip()
    if d.get("year"):
        return str(d["year"])
    return "not dated"


def _basis(it: dict) -> str:
    """How the record is tied to the party, in a reader's words."""
    if it.get("grade") == "confirmed":
        return "the party's own"
    rule = str(it.get("rule") or "")
    if rule.startswith(("name-only", "same-name")):
        return "same name only"
    m = _PERSON_LINK.search(it.get("reason") or "")
    if m:
        return f"through director {m.group(1)}"
    if rule == "beside-officer":
        return "beside one of its directors"
    return "possible, not confirmed"


def records(items: list, empty: str = "") -> str:
    """A section's records as one table: the record, its date, how it is tied to the party; the party's own first."""
    items = [it for it in items if not it.get("suppressed")]
    if not items:
        return f'<p class="rs-none">{esc(empty)}</p>' if empty else ""
    items.sort(key=lambda it: (it.get("grade") != "confirmed", _basis(it) == "same name only"))
    return _table(("Record", "When", "Tied to the party"), [
        (_link(_record(it), it.get("ref"), whole=True), esc(_date(it)), esc(_basis(it))) for it in items])


def roles(items: list) -> str:
    """Started from a person: their own roles, then the rows that only share the name, folded."""
    items = [it for it in items if it.get("kind") != "place" and not it.get("suppressed")]
    own = [it for it in items if it.get("grade") == "confirmed"]
    near = [it for it in items if it.get("grade") != "confirmed"]

    def rows(xs):
        return [(_link((_OF.search(it.get("statement") or "") or [None, _record(it)])[1],
                       _company_ref(it.get("ref"))),
                 esc("Director" if it.get("view") in ("directors", "company_lookup_roles") else
                     "Shareholder" if it.get("view") in ("shareholders", "company_lookup_holdings") else
                     (it.get("view") or "").replace("_", " ")),
                 esc(_date(it))) for it in xs]
    out = [f'<p class="rs-g">This person\'s roles <span class="n">{len(own)}</span></p>'
           + (_table(("Company or body", "Role", "When"), rows(own)) or '<p class="rs-none">none confirmed</p>')]
    if near:
        out.append(f'<details class="rs-more"><summary>Same name, may be someone else ({len(near)})</summary>'
                   + _table(("Company or body", "Role", "When"), rows(near)) + "</details>")
    return "".join(out)


def checks(flags: list) -> str:
    """Every check in one table: found, could not check, nothing found; in a reader's words."""
    from products.board.panoptic.summary import PLAIN, REMOVED, first
    flags = [f for f in flags if f["rule"] not in REMOVED]
    order = {"fired": 0, "blocked": 1, "clear": 2}
    sev = {"red": 0, "amber": 1, "info": 2}
    said = {"fired": "Found", "blocked": "Could not check", "clear": "Nothing found"}
    rows = []
    for f in sorted(flags, key=lambda f: (order.get(f["status"], 3), sev.get(f["severity"], 3))):
        cls = f"res-{f['status']}" + (f" sev-{f['severity']}" if f["status"] == "fired" else "")
        rows.append((esc(PLAIN.get(f["rule"], f["rule"].replace("-", " ").capitalize())),
                     f'<span class="{cls}">{esc(said.get(f["status"], f["status"]))}</span>',
                     f'<span title="{esc(f["text"])}">{esc(first(f["text"], f["status"] == "fired"))}</span>'))
    return _table(("Check", "Result", "What it says"), rows)


#: the item sections drawn as tables, with a reader's heading (the rest are said in the summary, or folded)
HEADINGS = {"identity": "Others with the same name", "gazette": "Gazette notices", "money": "Charities, societies and political money",
            "insolvency": "The Insolvency Register", "discipline": "Professional discipline", "sanctions": "Sanctions lists",
            "regulators": "Regulators", "past-roles": "Past roles, from the business-number register",
            "possessions": "Lenders taking possession", "courts": "Court judgments"}


def _chunk(html_: str, heading: str) -> str:
    """One h3 section of the shared report's HTML, heading to the next h3 or the end."""
    at = html_.find(f"<h3>{heading}")
    if at < 0:
        return ""
    end = html_.find("<h3", at + 4)
    return html_[at:end if end >= 0 else len(html_)]


def about(report: dict) -> str:
    """What the register says of the party itself, first (Arthur, 9 December 2026: "Move the actual information about
    the subject to the top of the report"): a company's directors and shareholders, former ones, its holdings and office;
    a person's roles."""
    secs = {s.get("name"): s for s in report.get("sections") or ()}
    if "officers" not in secs:
        return ""
    subj = report.get("subject") or {}
    person = subj.get("kind") == "person"
    items = secs["officers"].get("items") or []
    inner = roles(items) if person else officers(items, (subj.get("title") or "").strip())
    if not inner:
        return ""
    inner += report.get("media_html") or ""    # media mentions, under the registered office (11 December 2026)
    return ('<section class="rs-found"><h2 class="rs-h">' + ("Roles" if person else "Who runs and owns it")
            + '</h2><div class="rs-sec">' + inner + "</div></section>")


def found(report: dict) -> str:
    """The records found, each register's with its date and how it ties to the party, then the registers searched with
    nothing found in one line: at the top of the report (Arthur, 9 December 2026: "put the found records at the top of
    the report")."""
    secs = {s.get("name"): s for s in report.get("sections") or ()}
    out, nothing = [], []
    for name, heading in HEADINGS.items():
        s = secs.get(name)
        if not s:
            continue
        items = [it for it in s.get("items") or () if not it.get("suppressed")]
        if items:
            out.append(f'<h3>{esc(heading)} <span class="n">{len(items)}</span></h3>' + records(items))
        elif name != "identity":
            nothing.append(heading)
    if nothing:
        out.append('<h3>Searched, nothing found</h3><p class="rs-line">' + esc(", ".join(nothing)) + "</p>")
    if not out:
        return ""
    return '<section class="rs-found"><h2 class="rs-h">What we found</h2>' + "".join(out) + "</section>"


def others(report: dict) -> str:
    """A company's directors' and shareholders' other companies, for the summary box; "" for a person."""
    subj = report.get("subject") or {}
    secs = {s.get("name"): s for s in report.get("sections") or ()}
    if subj.get("kind") == "person" or "web" not in secs:
        return ""
    return ('<h2 class="rs-h">Its directors\' and shareholders\' other companies</h2><div class="rs-sec">'
            + web(secs["web"].get("items") or []) + "</div>")


def body(report: dict, memo_html: str) -> str:
    """The full report under the summary, in a reader's words: the party; every check; who runs and owns it; its
    directors' other companies; each register's records; the sections with nothing found named in one line; the
    network's hubs and what the walk left out; the limits, what is not held and the sources folded."""
    subj = report.get("subject") or {}
    secs = {s.get("name"): s for s in report.get("sections") or ()}
    party = (subj.get("title") or "").strip()
    person = subj.get("kind") == "person"
    out = []   # no "The full report" heading or party line (Arthur, 9 December 2026: the party heads the page)
    # "Every check" removed (Arthur, 9 December 2026: "we dont need to have "Every check" in the report")
    if "web" in secs and person:   # a company's people's other companies sit in the summary box (9 December 2026)
        out.append('<h3>Their companies\' other directors</h3><div class="rs-sec">' + web(secs["web"].get("items") or [])
                   + "</div>")
    hubs = report.get("hubs") or []
    if hubs:
        out.append(f'<details class="rs-more"><summary>Shared directors, shareholders and addresses that don\'t '
                   f'mean a connection ({len(hubs)})</summary><p class="rs-note">Each of these acts for many companies, '
                   'so sharing one with this company says little about it.</p>' + _table(("Name", "Why"), [
                       (_link(h.get("title"), _company_ref(h.get("ref"))), esc(_short_why(h.get("text"))))
                       for h in hubs]) + "</details>")
    from products.board.panoptic import summary
    out.append(summary.clear_list(report))   # the addenda open with what was checked and found nothing (10 December 2026)
    for heading, title in (("What the walk left out", "What this report did not follow"), ("Known limits", "Known limits"),
                           ("Not held", "Records not held"), ("Citations", "Sources")):
        chunk = _chunk(memo_html, heading)
        if chunk:
            inner = chunk[chunk.find("</h3>") + 5:] if "</h3>" in chunk else chunk
            out.append(f'<details class="rs-more"><summary>{esc(title)}</summary>{inner}</details>')
    return "".join(out)


def _short_why(text: str) -> str:
    text = text or ""
    return text.split(":")[0] if ":" in text else text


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
.paper.civic h2.rs-h{font:700 20px var(--head,Georgia,serif);margin:1.6rem 0 .4rem}
.paper.civic .rs-more{margin:.8rem 0}.paper.civic .rs-more summary{cursor:pointer;font:600 14px var(--body)}
.paper.civic .res-fired{font-weight:600}.paper.civic .res-fired.sev-red{color:#a3261b}
.paper.civic .res-fired.sev-amber{color:#8a5a00}.paper.civic .res-blocked{color:#8a5a00}
.paper.civic .res-clear{color:#2e6b47}
.paper.civic .rs-line{font-size:13.5px;margin:.2rem 0}.paper.civic .rs-line .n{color:var(--mute);font-size:12px}
"""
