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
PRODUCTS = (("legal", 2, "Legal counterparty and conflict check", "legal"),)
BY_KEY = {p[0]: p for p in PRODUCTS}

CSS = """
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
    return f"use case {p[1]}" if p else ""


_SR_LINK = re.compile(r'(href|action)="/subject-report(?:\?([^"]*))?"')


def kept_here(body: str, key: str) -> str:
    """The report's own links (to the board's subject report tab) made this product's page, the template dropped."""
    def to(m):
        qs = urllib.parse.parse_qs((m.group(2) or "").replace("&amp;", "&"), keep_blank_values=True)
        q = {k: (v[0] if v else "") for k, v in qs.items() if k != "template" and not k.startswith("c")}
        return f'{m.group(1)}="{esc(href(key, **q))}"'
    return _SR_LINK.sub(to, body)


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
    out = [f"<style>{CSS}</style>", front.mast(f"Panoptic · {label}", f"use case {n}", "QueryNZ"),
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
            body = report_sections.replace(sr.in_tab(memo.html_body(report), tname), report)
            from products.board import lights
            from products.board.panoptic import summary
            from products.board import catalogue
            top = summary.html(report, key, t, lights.current(), dict(catalogue.REGISTERS))
            body = f"<style>{summary.CSS}{report_sections.CSS}</style>" + top + body
        else:
            body = sr.in_tab(memo.search_results(q, search.search(conn, q), tname, since), tname)
    except Exception as e:                      # the page says what failed
        conn.rollback()
        from products.board.panoptic import error_line
        return "".join(out) + f'<p class="po-why">the report could not be drawn: {esc(error_line(e))}</p>'
    body = kept_here(body, key)
    if q:                                       # the term travels on, so "back" keeps it
        body = body.replace(f'{href(key)}?ref=', f'{href(key)}?q={urllib.parse.quote(q)}&amp;ref=')
    out.append(f'<div class="pr-body">{body}</div>')
    return "".join(out)
