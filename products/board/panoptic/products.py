"""Products: the use cases, each a Panoptic page (Arthur, 9 December 2026: "new dropdown. "Products". first item in that
dropdown is usecase 2").

A product here is a subject report run with its use case's template (products/report, products/templates): a name is
searched, a row chosen, and the report drawn on that row. The report is the one the board's subject report tab draws
(subject_report.py) with its template fixed; its links are kept on this page.
"""
from __future__ import annotations

import re
import urllib.parse

from products.board.panes import esc

PATH = "/panoptic/products"
#: (key, use case number, label, template): the drop-down's order
#: Deep Search (Arthur, 9 December 2026: "call it "Deep Search""): use case 2, the legal counterparty and conflict check,
#: with use case 3, banking director history, folded in; it runs the legal template
PRODUCTS = (("legal", "2, 3 and 4", "Organisation Deep Search", "legal"),)   # renamed 9 December 2026   # 4, agriculture, folded in 9 December 2026
BY_KEY = {p[0]: p for p in PRODUCTS}

#: who each product is for and the problem it solves, in plain words, shown folded at the top of its page (Arthur,
#: 9 December 2026: "an expandable section that explains the customer and problem we are addressing in very simple terms")
ABOUT = {
    "legal": {
        "who": (
            "Law firms, before they agree to act for a new client or against a new opposing party (use case 2).",
            "Banks and other lenders, before they lend to a company or a person (use case 3).",
            "Rural suppliers and lenders, and farmers and their accountants, before giving credit to a farm business or "
            "trading with one (use case 4).",
        ),
        "problem": (
            "Before taking someone on, each of these customers has to know who they would really be dealing with: "
            "who runs and owns the company, what other companies those people run or used to run, and whether any of "
            "them is in trouble (being wound up, banned, bankrupt, sanctioned, or in court).",
            "A law firm needs this because it may not act for someone if it already acts for, or against, them or the "
            "people closely tied to them: that is a conflict of interest.",
            "A bank needs it because a borrower whose people have run companies that failed, or who stepped down just "
            "before a failure, is a higher risk.",
            "A rural supplier needs it because a farm business that has been prosecuted by the Ministry for Primary "
            "Industries, or whose people keep winding up companies with the same liquidator, may not pay.",
            "Today a clerk or analyst does this by hand, searching the Companies Office, the Gazette, the Insolvency "
            "Register, court decisions and more, one site at a time.",
        ),
        "gives": (
            "The party first, then red flags: anything serious found about the company or its people.",
            "What could not be checked, so nothing missing is mistaken for a clear.",
            "Every company its people have run, and how each ended, including anyone who left in the year before a "
            "company failed, and the same liquidator turning up across their failed companies.",
            "Court cases with the Ministry for Primary Industries.",
            "Where our records are thin, so the customer knows what this report cannot see.",
            "Underneath, every record found, with its source.",
        ),
        "not": ("It never says there is no conflict, and it never says a loan or credit is safe: it says what the public "
                "records hold, and where they are thin."),
    },
}


def about(key: str) -> str:
    a = ABOUT.get(key)
    if not a:
        return ""
    return ('<details class="pr-about"><summary>Who this is for, and the problem it solves</summary>'
            '<p><strong>Who it is for.</strong></p><ul>' + "".join(f"<li>{esc(x)}</li>" for x in a["who"]) + "</ul>"
            '<p><strong>The problem.</strong></p>' + "".join(f"<p>{esc(x)}</p>" for x in a["problem"])
            + '<p><strong>What this report gives them.</strong></p><ul>'
            + "".join(f"<li>{esc(x)}</li>" for x in a["gives"]) + "</ul>"
            + f'<p><strong>What it does not do.</strong> {esc(a["not"])}</p></details>')


CSS = """
.paper.civic .pr-about{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:.7rem 1.1rem;
  margin:.6rem 0 .4rem;font-size:14.5px;line-height:1.5;max-width:52rem}
.paper.civic .pr-subj{border-bottom:1px solid var(--line);padding:.2rem 0 .9rem;margin:0 0 1rem}
.paper.civic .pr-subj .pr-k{font:600 11.5px var(--body);text-transform:uppercase;letter-spacing:.06em;color:var(--mute);margin:0}
.paper.civic .pr-subj h2{font:700 28px var(--head,Georgia,serif);margin:.2rem 0 .3rem}
.paper.civic .pr-subj .pr-meta{font-size:14px;color:var(--mute);margin:0}
.paper.civic .pr-pending{display:flex;flex-wrap:wrap;gap:.5rem;align-items:flex-start;margin:.7rem 0 0}
.paper.civic .pr-ppsr{margin:0}
.paper.civic .pr-ppsr summary{display:inline-block;cursor:pointer;list-style:none;font:600 13px var(--body);
  padding:.4rem .8rem;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)}
.paper.civic .pr-ppsr summary::-webkit-details-marker{display:none}
.paper.civic .pr-ppsr p{margin:.45rem 0 0;font-size:13.5px;color:var(--mute)}
.paper.civic .pr-about summary{cursor:pointer;font:600 14.5px var(--body);color:var(--accent)}
.paper.civic .pr-about p{margin:.5rem 0}.paper.civic .pr-about ul{margin:.3rem 0 .6rem 1.1rem;padding:0}
.paper.civic .pr-find{display:flex;flex-wrap:wrap;gap:.6rem;align-items:flex-end;margin:.8rem 0 1rem}
.paper.civic .pr-find label{display:flex;flex-direction:column;gap:.2rem;font-size:12px;color:var(--mute)}
.paper.civic .pr-find input{font:14px var(--body);padding:.4rem .55rem;border:1px solid var(--line);border-radius:6px;
  background:var(--paper);color:var(--ink);min-width:22rem}
.paper.civic .pr-find input[name=since]{min-width:8rem}
.paper.civic .pr-find button{font:600 13px var(--body);padding:.45rem .9rem;border:0;border-radius:6px;background:var(--ink);
  color:var(--paper);cursor:pointer}
.paper.civic .pr-body,.paper.civic .pr-find{min-width:min(80rem,calc(100vw - 4rem));box-sizing:border-box}
.paper.civic .pr-body{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:1rem 1.2rem}
"""


def href(key: str, **q) -> str:
    q = {k: v for k, v in q.items() if v}
    return f"{PATH}/{key}" + ("?" + urllib.parse.urlencode(q) if q else "")


def menu_items(on: str = "") -> list:
    """The drop-down's links."""
    return [f'<a class="{"on" if key == on else ""}" data-d="products" href="{esc(href(key))}">'
            f'<div class="t">{n} · {esc(label)}</div></a>' for key, n, label, _ in PRODUCTS]


def label_of(key: str) -> str:
    """The product's name as the page heads it."""
    p = BY_KEY.get(key)
    return p[2] if p else ""


def short_of(key: str) -> str:
    """The product as the closed drop-down says it: its use case's number."""
    p = BY_KEY.get(key)
    return f"use cases {p[1]}" if p and " " in str(p[1]) else f"use case {p[1]}" if p else ""


_SR_LINK = re.compile(r'(href|action)="/subject-report(?:\?([^"]*))?"')


def kept_here(body: str, key: str) -> str:
    """The report's own links (to the board's subject report tab) made this product's page, the template dropped."""
    def to(m):
        qs = urllib.parse.parse_qs((m.group(2) or "").replace("&amp;", "&"), keep_blank_values=True)
        q = {k: (v[0] if v else "") for k, v in qs.items() if k != "template" and not k.startswith("c")}
        return f'{m.group(1)}="{esc(href(key, **q))}"'
    return _SR_LINK.sub(to, body)


_STATUS = re.compile(r":\s*(.+)$")


def subject_head(report: dict) -> str:
    """The party the report is about, first and large (Arthur, 9 December 2026: "put the company that is the subject of
    the report at the top of the report section"): its name, what the register says of it, its dates, its dossier."""
    from products.board.panoptic import report_sections as rs
    subj = report.get("subject") or {}
    name = (subj.get("title") or "").split(" · ")[0].strip()
    if not name:
        return ""
    st = subj.get("statement") or ""
    said = st[len(name):].lstrip(" :") if st.startswith(name) else ""
    d = subj.get("dates") or {}
    when = (f"registered {rs._when(d['start'])}" if d.get("start") and subj.get("kind") == "organisation"
            else rs._span(subj))
    ref = subj.get("ref") or report.get("ref") or ""
    dossier = rs.DOSSIER + "?" + urllib.parse.urlencode({"d": rs.dossier_d(ref)}) if ref else ""
    return ('<div class="pr-subj"><p class="pr-k">This report is about</p>'
            f'<h2>{esc(name)}</h2><p class="pr-meta">' + " · ".join(esc(x) for x in (said, when) if x)
            + (f' · <a href="{esc(dossier)}">its dossier</a>' if dossier else "") + "</p>" + PPSR + "</div>")


#: per-subject searches we will never hold whole, kept as mock-ups that say "Feature pending." (Arthur, 9 December 2026:
#: "ppsr is retired as a feature but has a mock up button on the report that can be clicked and says "feature pending."";
#: then the credit report, the criminal record check and watch-list screening beside it, the motor vehicle check left off)
PENDING = ("Search the Personal Property Securities Register", "Credit report", "Criminal record check",
           "Politically exposed person and watch-list screening")
PPSR = ('<div class="pr-pending">' + "".join(
    f'<details class="pr-ppsr"><summary>{esc(x)}</summary><p>Feature pending.</p></details>' for x in PENDING) + "</div>")


def page(conn, key: str, qs: dict) -> str:
    from products.board.panoptic import page as front
    p = BY_KEY.get(key)
    if p is None:
        return (front.mast("Panoptic · Products", "the use cases", "QueryNZ")
                + '<ul class="pp-lines">' + "".join(f'<li class="pp-line">{a}</li>' for a in menu_items()) + "</ul>")
    _, n, label, tname = p

    def one(k: str, most: int = 300) -> str:
        return ((qs.get(k) or [""])[0] or "").strip()[:most]
    q, ref, since = one("q", 200), one("ref", 600), one("since", 10)
    out = [f"<style>{CSS}</style>", front.mast(f"Panoptic · {label}", short_of(key), "QueryNZ"), about(key),
           f'<form class="pr-find" method="get" action="{esc(href(key))}"><label>person, company or organisation'
           f'<input type="search" name="q" value="{esc(q)}" placeholder="a name, as a register files it" autofocus></label>'
           f'<label title="rows dated on or after this day are marked new">new since<input name="since" '
           f'value="{esc(since)}" placeholder="YYYY-MM-DD"></label><button type="submit">search</button></form>']
    if not q and not ref:
        out.append('<p class="po-why">Type a name and choose a row: the report starts from it.</p>')
        return "".join(out)
    from products.board import subject_report as sr
    from products.report import build, connections, memo, search, template
    try:
        if ref:
            t = template.by_name(tname)
            kind, settings = connections.settings_for(conn, ref, None)
            report = build.build(conn, ref, t, since=since or None,
                                 walker=connections.walker(settings, kind, stage=t.stage))
            from products.board.panoptic import report_sections
            report_sections.bind(report)
            try:                                # the report's gaps for the issues tab (Deep Search plan, step 0)
                from products.board import state
                state.record_gaps(key, report)
            except Exception:                   # a gap not recorded never stops the report
                pass
            body = report_sections.body(report, sr.in_tab(memo.html_body(report), tname))
            from products.board import lights
            from products.board.panoptic import summary
            from products.board import catalogue
            top = summary.html(report, key, t, lights.current(), dict(catalogue.REGISTERS), lead=report_sections.about(report) + report_sections.others(report), conn=conn)
            body = f"<style>{summary.CSS}{report_sections.CSS}</style>" + subject_head(report) + top + body   # "Records found" removed, 9 December 2026
        else:
            body = sr.in_tab(memo.search_results(q, search.search(conn, q, hide_removed=True), tname, since), tname)
            body = ('<p class="po-why">Removed companies, and the directors and shareholders of removed companies, '
                    'are not listed.</p>') + body
    except Exception as e:                      # the page says what failed
        conn.rollback()
        from products.board.panoptic import error_line
        return "".join(out) + f'<p class="po-why">the report could not be drawn: {esc(error_line(e))}</p>'
    body = kept_here(body, key)
    if q:                                       # the term travels on, so "back" keeps it
        body = body.replace(f'{href(key)}?ref=', f'{href(key)}?q={urllib.parse.quote(q)}&amp;ref=')
    out.append(f'<div class="pr-body">{body}</div>')
    return "".join(out)
