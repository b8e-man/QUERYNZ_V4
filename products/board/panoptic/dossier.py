"""Panoptic's Dossier page (Arthur, 5 December 2026: "a click through to a dossier page that contains all the information
we have on an entity"; "we need the dossier with an entity search in panoptic"; "in the dossier show a sentiment bar").

    /panoptic/dossier                     a search box: the watchlist's search (watch_search, a register's own record
                                          first); each result opens its dossier
    /panoptic/dossier?s=<words>           the search's results
    /panoptic/dossier?d=<view:key|entity:group>[&p=30|90|365|all]
                                          the board's dossier (products/board/dossier.py, ruling 110) in Panoptic's
                                          colours, titled by the name filed on the most of its records, with the tones
                                          toward it in the news over the period (tones.py; the last 30 days unless `p`)

A suppressed row's dossier names nothing and has no bar (hard limit 16): the board's gather says so and nothing else is
read for it.
"""
from __future__ import annotations

import datetime as dt
import html
import re
import urllib.parse

from products.board.panes import esc

PATH = "/panoptic/dossier"
PERIODS = (("30", "last 30 days", 30), ("90", "last 90 days", 90), ("365", "last year", 365), ("all", "all", None))
MOST_FILED_NOTE = "name shown is the one filed on the most records, a display choice and not a link"


def href(d: str = "", **more) -> str:
    q = {"d": d} if d else {}
    q.update({k: v for k, v in more.items() if v})
    return PATH + ("?" + urllib.parse.urlencode(q) if q else "")


def one(qs: dict, k: str, n: int = 300) -> str:
    return ((qs.get(k) or [""])[0] or "").strip()[:n]


def retitled(x: dict) -> dict:
    """An entity's dossier titled by the name filed on the most of its records, not the fullest (the fullest of Chris
    Hipkins's group is "THE MINISTER FOR COVID-19 RESPONSE", a written question's addressee), its note saying so."""
    names = [(n, k) for n, k in (x.get("names") or ()) if (n or "").strip()]
    if x.get("kind") != "entity" or not names or not x.get("describe"):
        return x
    best = max(names, key=lambda t: (t[1], -len(t[0])))[0]
    return {**x, "describe": {**x["describe"], "label": best}, "label_note": MOST_FILED_NOTE}


def search_form(term: str = "", register: str = "", choices=()) -> str:
    """The search box, and a register to search (every register unless one is chosen)."""
    opts = '<option value="">every register</option>' + "".join(
        f'<option value="{esc(r)}"{" selected" if r == register else ""}>{esc(label)}</option>' for r, label in choices)
    return (f'<form class="po-bar dz-find" method="get" action="{PATH}"><label>person or organisation'
            f'<input type="search" name="s" value="{esc(term)}" placeholder="a name, as a register files it" autofocus>'
            f'</label><label>register<select name="r">{opts}</select></label><button type="submit">find</button></form>')


def results(found, term: str, register: str = "") -> str:
    """The search's names: those holding the term as whole words, then those holding it only as the beginnings of
    words; in each, the current names, then the removed companies apart (Arthur, 6 December 2026: "divide the
    results between current and removed companies"); each list saying how many rows match in all, and a link to
    every row on the board's own search."""
    if isinstance(found, list):                 # a plain list (the watchlist's finder shape)
        found = {"whole": found, "whole_rows": len(found), "part": [], "part_rows": 0}
    if found.get("failed"):
        return f'<p class="po-why">the search could not run for {esc(term)}</p>'
    lists = ("whole", "whole_removed", "part", "part_removed")
    if not any(found.get(k) for k in lists):
        return f'<p class="po-why">nothing found for {esc(term)}</p>'
    every = "/?" + urllib.parse.urlencode({"q": term, **({"r": register} if register else {})})

    def lines(xs: list) -> str:
        return '<ul class="dz-found">' + "".join(
            f'<li><a href="{esc(href(ref))}">{esc(label)}</a> <span class="dz-what">{esc(what)}</span></li>'
            for ref, label, what in xs) + "</ul>"

    def said(xs: list, rows: int) -> str:
        return (f"the {len(xs)} closest names of {rows:,} matching rows" if rows > len(xs)
                else f"{len(xs)} {'name' if len(xs) == 1 else 'names'}")

    def part(head: str, key: str) -> str:
        xs, rows = found.get(key) or [], found.get(f"{key}_rows", 0)
        gone, gone_rows = found.get(f"{key}_removed") or [], found.get(f"{key}_removed_rows", 0)
        out = (f'<h4 class="dz-head">{esc(head)}: {esc(said(xs, rows))}</h4>{lines(xs)}' if xs
               else f'<h4 class="dz-head">{esc(head)}: none current</h4>' if gone else
               f'<h4 class="dz-head">{esc(head)}: none</h4>')
        if gone:
            out += (f'<h5 class="dz-head dz-gone">removed companies: {esc(said(gone, gone_rows))}</h5>'
                    f'<div class="dz-removed">{lines(gone)}</div>')
        return out
    return (part(f"\u201c{term}\u201d as a whole word", "whole")
            + part(f"words beginning \u201c{term}\u201d", "part")
            + '<p class="dz-more">a longer name narrows these</p>'
            + f'<p class="dz-more"><a href="{esc(every)}">every matching row, register by register, on the board\'s '
              f'search</a></p>')


def period_of(qs: dict) -> tuple:
    p = one(qs, "p", 8)
    return next((x for x in PERIODS if x[0] == p), PERIODS[0])


def targets_of(conn, x: dict) -> dict:
    """The dossier's entity as tones.counted's target: its group (every row of it) or its lone row, and its names."""
    from products.board import links_view
    names = [n for n, _ in x.get("names") or ()]
    if x.get("kind") == "entity" and x.get("group_id"):
        return {"me": (x["group_id"], [], names)}
    refs = [ref for ref, _, _ in x.get("rows") or ()]
    if not refs and x.get("chosen") and ":" in x["chosen"]:
        from products.board import catalogue as cat
        view, _, key = x["chosen"].partition(":")
        v = cat.BY_NAME.get(view)
        refs = [links_view.ref(v, key)] if v is not None else []
    return {"me": ("", refs, names)}


def tone_part(conn, x: dict, d: str, qs: dict, today: dt.date) -> str:
    """The bar for the dossier's entity over the chosen period, the periods as links above it."""
    from products.board.panoptic import tones
    key, said, days = period_of(qs)
    since = today - dt.timedelta(days=days) if days else None
    until = today + dt.timedelta(days=1) if days else None
    links = "".join(f'<a class="{"on" if k == key else ""}" href="{esc(href(d, p=k if k != PERIODS[0][0] else ""))}">'
                    f'{esc(s)}</a>' for k, s, _ in PERIODS)
    try:
        t = targets_of(conn, x)
        c = tones.counted(conn, t, since, until)["me"]
        if not sum((c.get("tones") or {}).values()):
            whole = c if not days else tones.counted(conn, t, None, None)["me"]
            if not sum((whole.get("tones") or {}).values()):
                return ""     # no tone in the news at all: the section is left out (Arthur, 10 December 2026)
        body = tones.bar(c, period=said if days else "")
    except Exception as e:                      # a bar that cannot be read says so; the dossier stands
        from products.board.panoptic import error_line
        body = f'<p class="po-why">the tones could not be read: {esc(error_line(e))}</p>'
    return (f'<section class="dz-tones"><h3>Tone toward it in the news</h3><nav class="tb-period">{links}</nav>'
            f'{body}</section>')


def page(conn, qs: dict, today: dt.date = None) -> str:
    """The whole Dossier page: the search, then the chosen entity's dossier."""
    from products.board import dossier
    from products.board.panoptic import page as front
    from products.board.panoptic import error_line, watch_found
    today = today or dt.date.today()
    term = one(qs, "s", 200)
    d = dossier.parse(one(qs, "d"))
    head = front.mast("Panoptic · Dossier", "everything the estate holds on one person or organisation", "QueryNZ")
    from products.board.panoptic import watch_registers
    choices = watch_registers()
    register = one(qs, "r", 60)
    register = register if register in {r for r, _ in choices} else ""
    out = [head, search_form(term, register, choices)]
    if term:
        out.append(results(watch_found(conn, term, register), term, register))
    if not d:
        if not term:
            out.append('<p class="po-why">Find a person or organisation by name; a register\'s own record is offered '
                       'first. Each result opens its dossier.</p>')
        return "".join(out)
    try:
        from products.board import server
        x = dossier.gather(conn, d, server.report_url())
    except Exception as e:                      # a dossier that cannot be gathered says so
        return "".join(out) + f'<p class="po-why">the dossier could not be read: {esc(error_line(e))}</p>'
    x = retitled(x)
    bar = tone_part(conn, x, d, qs, today) if x.get("kind") in ("entity", "row") else ""
    pane = here(dossier.pane(x))
    # the bar goes under the title and its one line, before the names (the pane's first h3)
    at = pane.find("<h3")
    pane = pane[:at] + bar + pane[at:] if at >= 0 and bar else pane + bar
    if x.get("kind") in ("entity", "row"):
        pane += news_part(conn, x, is_company(d, x))
    from products.board.panoptic import graph   # the graph reads nothing until the page loads (graph.json)
    if is_company(d, x):
        # a company opens on its beneficial ownership, the graph first (Arthur, 6 December 2026: "for companies,
        # default to the beneficial ownership view and put the graph at the top")
        out.append(graph.section(one(qs, "d"), "ownership"))
        out.append(f'<div class="pp-dossier">{pane}</div>')
    else:
        out.append(f'<div class="pp-dossier">{pane}</div>')
        out.append(graph.section(one(qs, "d")))
    return "".join(out)


def news_part(conn, x: dict, company: bool = None) -> str:
    """In the news on a dossier (Arthur, 8 December 2026: "let's use the in the news section for all
    inspectors/dossiers"): its name, a person's only beside one of their companies (in_news.py)."""
    from products.board import panoptic
    from products.board.panoptic import in_news
    try:
        names, also = in_news.dossier_names(conn, x, True if company else None)
        lines, why = in_news.find(conn, names, also=also) if names else ([], "no name to search the news for")
    except Exception as e:                      # the section is said, never the page lost
        lines, why = [], f"the news search could not be read ({type(e).__name__})"
    return in_news.section_html(lines, why, lambda r: panoptic.href("news", {}, open=r))


_SEARCH_LINK = re.compile(r'href="/\?([^"]*)"')
#: a company's holding, director or role row: the company it sits under
_UNDER_COMPANY = re.compile(r"^(?:companies|directors|shareholders|company_lookups|company_lookup_holdings):"
                            r"(companies/\d{13})(?:/|$)")


def here(pane: str) -> str:
    """The board's dossier with its record links kept in Panoptic (Arthur, 8 December 2026: clicking "Director of CHD
    TRUSTEES NO. 21 LIMITED" "should open a dossier/inspector pane and give me all the information we have"): a
    company's own row, a director's or a shareholder's opens the company's dossier; any other record its own; a
    dossier link stays a dossier. A link the board's search alone can answer (a whole list) is left as it is."""
    def to(m):
        qs = urllib.parse.parse_qs(html.unescape(m.group(1)), keep_blank_values=True)
        d = one(qs, "d", 400)
        path = [x for x in one(qs, "p", 2000).split("|") if x]
        if not d and path and not one(qs, "all") and ":" in path[-1]:
            row = path[-1]
            c = _UNDER_COMPANY.match(row)
            d = f"companies:{c.group(1)}" if c else row
        return f'href="{esc(href(d))}"' if d else m.group(0)
    return _SEARCH_LINK.sub(to, pane)


#: a company's own record as the links lane names it (not a holding, a director or a role under it)
COMPANY_ROW = re.compile(r"^companies:companies/[^/]+$")


def is_company(d: str, x: dict) -> bool:
    """The dossier is a company's: opened on the company's own row, or an entity one of whose records is a company's
    own record."""
    if (d or "").startswith("companies:"):
        return True
    return any(COMPANY_ROW.match(str(r[0])) for r in x.get("rows") or ())
