"""Panoptic: the board tab that opens a domain as a newspaper front page (Arthur, 4 December 2026;
docs/research/panoptic-plan-2026-12-04.md). The shell is built in tranche 1; domains live beside it, one module each,
on the contract in domain.py.

    GET /panoptic           the domain row: a tile per domain with its story count in the window
    GET /panoptic/<key>?since=&until=&name=&place=&q=&<the domain's own filters>
                            that domain's front page: the domain row, the filter bar, the lead story (the most
                            `connections`, ties the newest), then the sections in the domain's order, newest first;
                            the known-limits line at the foot

A domain module that is not there yet is skipped (the tab works while the others build); a domain whose `stories`
raises says so in one line on its page and its tile, and the tab stays up. The shell reads nothing itself: every
query is the domain's, on the board's read-only connection.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import importlib
import urllib.parse
from typing import Callable

from products.board import panes
from products.board.panes import esc
from products.board.panoptic import case
from products.board.panoptic import page as front
from products.board.panoptic.domain import COMMON, LIMIT, Domain, Name, Story, window

TAB = "panoptic"
PATH = "/panoptic"
#: an old domain key and the domain it is now (Parliament became Hansard, 4 December 2026): a link to the old one opens the new
MOVED = {"parliament": "hansard"}
ORDER = ("courts", "hansard", "councils", "diaries", "gazette", "companies", "news")

CSS = """
.po-row{display:grid;grid-template-columns:repeat(auto-fill,minmax(9.5rem,1fr));gap:.6rem;margin:.8rem 0 1rem;
  font-family:system-ui,sans-serif}
.po-row a{display:block;border:1px solid #5d594f;border-radius:4px;padding:.55rem .7rem;color:#e8e4da;text-decoration:none;
  background:#24221e}
.po-row a:hover{background:#3a362f}
.po-row a.on{border-color:#d9c9a3;background:#3a362f}
.po-row .t{font-size:16px;font-weight:600;letter-spacing:.02em}
.po-row .n{font-size:12px;color:#aaa497;margin-top:.2rem}
.po-row.big a{padding:1.2rem 1rem}
.po-row.big .t{font-size:24px;font-family:Georgia,serif}
.po-row.big .n{font-size:14px}
.po-bar{display:flex;flex-wrap:wrap;gap:.5rem .9rem;align-items:flex-end;font-family:system-ui,sans-serif;font-size:12px;
  color:#cfcabd;border-bottom:1px solid #5d594f;padding:.4rem 0 .7rem}
.po-bar label{display:flex;flex-direction:column;gap:.15rem}
.po-bar input,.po-bar select{font-size:13px;background:#1c1b18;color:#e8e4da;border:1px solid #5d594f;padding:.2rem .3rem}
.po-bar a{color:#d9c9a3}
.pp-tabs{display:flex;gap:.2rem;margin:.4rem 0 .6rem;border-bottom:1px solid #5d594f;font-family:system-ui,sans-serif;font-size:13px}
.pp-tabs a{padding:.3rem .8rem;color:#d9c9a3;text-decoration:none;border:1px solid transparent;border-bottom:none}
.pp-tabs a.on{color:#e8e4da;border-color:#5d594f;background:#1c1b18}
.po-why{font-family:system-ui,sans-serif;color:#e6b3a3}
.po-limits{font-family:system-ui,sans-serif;font-size:12px;color:#9c968a;border-top:1px solid #5d594f;margin-top:2rem;padding-top:.5rem}
"""


def domains() -> tuple[list, dict]:
    """The domains present, in ORDER, and {key: why} for a module that is there but would not load. A module not
    there yet is skipped silently (the tab works while the others build)."""
    out, broken = [], {}
    for key in ORDER:
        name = f"{__name__}.{key}"
        try:
            mod = importlib.import_module(name)
        except ModuleNotFoundError as e:
            if e.name == name:
                continue
            broken[key] = error_line(e)
            continue
        except Exception as e:                  # a domain that will not load is a line, never the tab's crash
            broken[key] = error_line(e)
            continue
        d = getattr(mod, "DOMAIN", None)
        if isinstance(d, Domain):
            out.append(d)
        else:
            broken[key] = "the module has no DOMAIN"
    return out, broken


def error_line(e: Exception) -> str:
    return f"{type(e).__name__}: {(str(e).splitlines() or [''])[0][:200]}"


def commons(d: Domain = None) -> tuple:
    """The COMMON filters a domain applies (`Domain.common`); all of them where no domain is open."""
    return tuple(x for x in COMMON if d is None or x.key in d.common)


def asked(qs: dict, d: Domain = None, tab: str = "") -> dict:
    """The query string as the filters' values: since, until, the COMMON filters the domain applies and its own;
    one value each; a key it does not declare is dropped. A tab (`tab`, already checked against the parent's tabs)
    is kept, so every address on its page stays on it."""
    keys = ["since", "until"] + [x.key for x in commons(d)] + ([x.key for x in d.filters] if d else [])
    out = {k: v for k in keys if (v := ((qs.get(k) or [""])[0] or "").strip()[:200])}
    return {**out, "tab": tab} if tab else out


def tab_of(d: Domain, qs: dict) -> tuple:
    """(the tab's key or "", the Domain that tab draws): an unknown tab is the domain itself."""
    want = ((qs.get("tab") or [""])[0] or "").strip()
    for key, _, sub in d.tabs:
        if key == want:
            return key, sub
    return "", d


def tabs_nav(d: Domain, on: str, f: dict) -> str:
    """The tabs under a domain's tile, the window and the shared filters kept; none for a domain without tabs."""
    if not d.tabs:
        return ""
    keep = {k: v for k, v in f.items() if k in ("since", "until", "name", "q", "place")}
    items = [("", d.tab_label or d.label)] + [(k, label) for k, label, _ in d.tabs]
    return '<nav class="pp-tabs">' + "".join(
        f'<a class="{"on" if k == on else ""}" href="{esc(href(d.key, {**keep, **({"tab": k} if k else {})}))}">{esc(label)}</a>'
        for k, label in items) + "</nav>"


def href(key: str, f: dict = None, **more) -> str:
    """A domain's page with these filters (a value of "" drops that filter)."""
    return front.query(f"{PATH}/{key}", {**(f or {}), **more})


def centre_of(conn, ref: str) -> str:
    """The board's centre (`view:key`, what `/?d=` opens) for a name's ref, or "" when it resolves to nothing.
    Two forms: the board's own `<view>:<key>` (chat.ref_of; dossier.parse accepts it), taken as it is; and a lane's
    pub.links ref (`house:<key>`, `courts:<sha>/party/1`), resolved as the board opens a link's other row
    (server.resolver): pub.names first, then the register's view holding that key."""
    from products.board import catalogue as cat, dossier, links_view
    ref = (ref or "").strip()[:300]
    view, _, key = ref.partition(":")
    if view in cat.BY_NAME and key:
        return dossier.parse(ref)
    if conn is None or not view or not key:
        return ""
    try:
        named = links_view.named_row(conn, ref)
        if named:
            return dossier.parse(f"{named[0]}:{named[1]}")
        v = links_view.view_for(conn, view, key)
        return dossier.parse(f"{v.name}:{key}") if v else ""
    except Exception:                           # a ref the registers cannot place is plain text, never a dead link
        return ""


def linker(conn):
    """name → its address on the board (`/?q=<name>&d=<centre>`), or "" (plain text); each ref resolved once a page."""
    seen: dict = {}

    def name_href(n) -> str:
        if n.ref not in seen:
            seen[n.ref] = centre_of(conn, n.ref)
        return panes.dossier_href(seen[n.ref], n.text) if seen[n.ref] else ""
    return name_href


def lead_of(stories: list):
    """The lead: the most connections, ties the newest (then the domain's own order). Never fame."""
    if not stories:
        return None
    return min(enumerate(stories), key=lambda t: (-(t[1].connections or 0), -t[1].on.toordinal(), t[0]))[1]


def newest_first(stories: list) -> list:
    """Newest day first; within a day the domain's own order."""
    return sorted(stories, key=lambda s: -s.on.toordinal())


def arrange(d: Domain, stories: list) -> list:
    """[(section, [Story])]: the lead alone first (unless the domain has none), then the sections in `d.sections`
    order, then any others alphabetically, each newest first (an `ordered` domain: as it returned them); a story with
    no section goes under "more". A domain
    drawn in columns keeps every one of its sections, an empty one too."""
    lead = lead_of(stories) if d.lead else None
    if not stories:
        return []
    by: dict = {x: [] for x in d.sections} if d.columns else {}
    rest = [s for s in stories if s is not lead]
    for s in (rest if d.ordered else newest_first(rest)):
        by.setdefault(s.section or "more", []).append(s)
    order = list(by) if d.ordered else [x for x in d.sections if x in by] + sorted(x for x in by if x not in d.sections)
    return ([("lead story", [lead])] if lead is not None else []) + [(x, by[x]) for x in order]


def fetch(d: Domain, conn, f: dict, today: dt.date = None) -> tuple[list, str]:
    """The domain's stories for the window and filters, or ([], the error in one line)."""
    since, until = window(f, today)
    try:
        return list(d.stories(conn, since, until, dict(f), LIMIT)), ""
    except Exception as e:                      # a domain's failure is a line on its page, never the tab's
        return [], error_line(e)


#: a front page opened without dates that finds fewer than FULL stories in the last DAYS shows the domain's newest
#: stories instead, looking back at most LOOKBACK days (Arthur, 4 December 2026: no empty or thin front pages; the
#: House not sitting, a diary release months behind, judgments published weeks after they are given)
FULL, LOOKBACK = 20, 400


def edition(d: Domain, conn, f: dict, today: dt.date = None) -> tuple[list, str, dt.date, dt.date, str]:
    """(stories, error, since, until, note): the window asked for; or, when no dates were asked and the last DAYS
    hold fewer than FULL, the newest stories within LOOKBACK days, `since` and `until` their first and last day and
    `note` saying how many the last DAYS held."""
    if d.default_window is not None and not (f.get("since") or f.get("until")):
        try:
            since, until = d.default_window(conn, today or dt.date.today())
            stories, error = fetch(d, conn, {**f, "since": since.isoformat(), "until": until.isoformat()}, today)
            return stories, error, since, until, ""
        except Exception as e:                  # the domain's own window failed: its line, the default window after
            return [], error_line(e), *window(f, today), ""
    since, until = window(f, today)
    stories, error = fetch(d, conn, f, today)
    if error or len(stories) >= FULL or f.get("since") or f.get("until"):
        return stories, error, since, until, ""
    wide, error2 = fetch(d, conn, {**f, "since": (until - dt.timedelta(days=LOOKBACK)).isoformat(),
                                   "until": until.isoformat()}, today)
    if error2 or len(wide) <= len(stories):
        return stories, error, since, until, ""
    first, last = min(s.on for s in wide), max(s.on for s in wide)
    held = f"{len(stories)} {'story' if len(stories) == 1 else 'stories'}" if stories else "nothing"
    note = f"The last {(until - since).days} days hold {held}"
    if not stories and d.empty is not None:
        try:
            why = str(d.empty(conn, since, until, dict(f)) or "")
            note += f" ({why})" if why else ""
        except Exception:                       # the domain's own line failed: the note stands without it
            pass
    note += (f". This page shows the newest {len(wide)}{'+' if len(wide) >= LIMIT else ''}, "
             f"from {first:%-d %b %Y} to {last:%-d %b %Y}.")
    return wide, "", first, last, note


def row(ds: list, on: str = "", counts: dict = None, newest: dict = None) -> str:
    """The domain row: a tile per domain; with `counts` (key → number or error) each tile says how many, and with
    `newest` (key → date) when a thin domain's newest story is."""
    tiles = []
    for d in ds:
        n = ""
        if counts is not None:
            c = counts.get(d.key)
            if isinstance(c, int):
                last = (newest or {}).get(d.key)
                more = f' · newest {last:%-d %b}' if last else ""
                n = f'<div class="n">{c}{"+" if c >= LIMIT else ""} {"story" if c == 1 else "stories"}{more}</div>'
            else:
                n = f'<div class="n" title="{esc(c)}">could not be read</div>'
        tiles.append(f'<a class="{"on" if d.key == on else ""}" data-d="{esc(d.key)}" href="{esc(href(d.key))}">'
                     f'<div class="t">{esc(d.label)}</div>{n}</a>')
    return f'<nav class="po-row{"" if on else " big"}">{"".join(tiles)}</nav>'


def bar(d: Domain, conn, f: dict, today: dt.date = None, shown: tuple = None) -> str:
    """The filter bar: the window (`shown`, the edition's, when given), the COMMON filters, the domain's own; a choice
    filter's choices from its function."""
    since, until = shown or window(f, today)
    out = [f'<form class="po-bar" method="get" action="{esc(PATH + "/" + d.key)}">',
           f'<label>since<input type="date" name="since" value="{since.isoformat()}"></label>',
           f'<label>until<input type="date" name="until" value="{until.isoformat()}"></label>']
    for x in commons(d) + tuple(d.filters):
        v = f.get(x.key, "")
        if x.kind == "choice":
            try:
                choices = list(x.choices(conn)) if x.choices else []
                why = ""
            except Exception as e:
                choices, why = [], error_line(e)
            if v and v not in [c[0] for c in choices]:
                choices = [(v, v)] + choices
            opts = ['<option value="">any</option>'] + [
                f'<option value="{esc(c)}"{" selected" if c == v else ""}>{esc(label)}</option>' for c, label in choices]
            title = f' title="choices could not be read: {esc(why)}"' if why else ""
            out.append(f'<label{title}>{esc(x.label)}<select name="{esc(x.key)}">{"".join(opts)}</select></label>')
        else:
            typ = "date" if x.kind == "date" else "text"
            out.append(f'<label>{esc(x.label)}<input type="{typ}" name="{esc(x.key)}" value="{esc(v)}" size="16"></label>')
    if f.get("tab"):
        out.append(f'<input type="hidden" name="tab" value="{esc(f["tab"])}">')
    out.append(f'<button>show</button> <a href="{esc(href(d.key, {"tab": f["tab"]} if f.get("tab") else None))}">clear</a></form>')
    return "".join(out)


def fold_name(text: str) -> str:
    return " ".join((text or "").lower().split())


#: names printed in each domain's stories this week, for "also named in": (since, until) → (when read, {folded: {key}})
_NAMED: dict = {}
NAMED_TTL = 600


def named_elsewhere(conn, today: dt.date = None) -> dict:
    """{folded name: {domain key}}: every person and organisation named in each domain's stories of the default week,
    read at most once every NAMED_TTL seconds by this board process. A domain that cannot be read adds nothing."""
    import time
    since, until = window({}, today)
    got = _NAMED.get((since, until))
    if got and time.time() - got[0] < NAMED_TTL:
        return got[1]
    out: dict = {}
    for d in domains()[0]:
        stories, error = fetch(d, conn, {"since": since.isoformat(), "until": until.isoformat()}, today)
        for x in stories:
            for n in x.names:
                if n.kind in ("organisation", "person") and len(fold_name(n.text)) > 4:
                    out.setdefault(fold_name(n.text), set()).add(d.key)
    _NAMED.clear()
    _NAMED[(since, until)] = (time.time(), out)
    return out


def also_of(d: Domain, named: dict):
    """Name → [(another domain's label, its page filtered to the name)] for a domain that applies the name filter."""
    labels = {x.key: x for x in domains()[0]}

    def also(n: Name) -> list:
        keys = sorted((named or {}).get(fold_name(n.text), set()) - {d.key})
        return [(labels[k].label, href(k, {"name": n.text})) for k in keys
                if k in labels and "name" in labels[k].common][:2]
    return also


def card(d: Domain, s: Story, f: dict, cls: str = "", name_href=None, also=None) -> str:
    """One story's card; a story with `inspect` opens the inspector beside the page (`open=`), its document stays in
    the by-line."""
    src = (f'<a href="{esc(s.source)}" target="_blank" rel="noopener noreferrer">{esc(s.source_label or "source")}</a>'
           if s.source else "no source held")
    by = f'{esc(s.on.strftime("%-d %b %Y"))} · {src}'
    s = shown(s)
    return front.card(s, cls, href_tag=lambda k, v: href(d.key, {**f, k: v}), by=by, href_name=name_href or linker(None),
                      href_open=lambda ref: href(d.key, f, open=ref),
                      pic_site=s.source_label, also=also)


def shown(s: Story) -> Story:
    """The story as Panoptic draws it: register capitals in ordinary case (case.py), display only; the inspector,
    filters and search keep the register's own form."""
    return dataclasses.replace(s, headline=case.display(s.headline),
                               names=tuple(dataclasses.replace(n, text=case.display(n.text)) for n in s.names))


#: a section's first FEATURED single stories are drawn as stories; the rest as one line each (Arthur, 5 December 2026:
#: "all of them", design study items 1 and 2)
FEATURED = 3


def group_key(s: Story) -> str:
    """The organisation a story is about (its last organisation name, folded), "" for none: stories in one section
    sharing it are one line that opens to them ("Ryman Healthcare Limited, 2 stories")."""
    orgs = [n.text for n in s.names if n.kind == "organisation" and (n.text or "").strip()]
    return " ".join(orgs[-1].lower().split()) if orgs else ""


#: parties that are never a story's subject, so never a group: the Crown and the Crown's prosecutors
NOT_A_GROUP = frozenset({"the king", "the queen", "r", "rex", "regina", "the crown", "crown", "police", "new zealand police",
                         "attorney-general", "solicitor-general", "commissioner of inland revenue"})


def units(items: list, group: bool = True) -> list:
    """[(key, [Story])] in the order each first appears: a story alone, or (where `group`) every story of a section
    about one organisation together."""
    out, by = [], {}
    for x in items:
        k = group_key(x) if group else ""
        if k in NOT_A_GROUP:
            k = ""
        if not k:
            out.append(("", [x]))
            continue
        if k not in by:
            by[k] = []
            out.append((k, by[k]))
        by[k].append(x)
    return out


def _span(a: dt.date, b: dt.date) -> str:
    if a == b:
        return f"{b:%-d %b}"
    return f"{a:%-d}–{b:%-d %b}" if (a.year, a.month) == (b.year, b.month) else f"{a:%-d %b}–{b:%-d %b}"


def line(d: Domain, s: Story, f: dict) -> str:
    """One story as one line: its day, its headline (opening the inspector, else its source), its source."""
    to = href(d.key, f, open=s.inspect) if s.inspect else (s.source or "")
    out = ' target="_blank" rel="noopener noreferrer"' if to and not s.inspect else ""
    head = (f'<a class="h" href="{esc(to)}"{out}>{esc(case.display(s.headline))}</a>' if to
            else f'<span class="h">{esc(case.display(s.headline))}</span>')
    return (f'<li class="pp-line" data-key="{esc(s.key)}"><time datetime="{s.on.isoformat()}">'
            f'{s.on:%-d %b}</time>{head}</li>')


def group_line(d: Domain, items: list, f: dict) -> str:
    """Several stories about one organisation as one line that opens to them."""
    org = next((n.text for n in reversed(items[0].names) if n.kind == "organisation" and (n.text or "").strip()), "")
    days = [x.on for x in items]
    return (f'<li class="pp-line grp"><details><summary><time>{_span(min(days), max(days))}</time>'
            f'<span class="h">{esc(case.display(org))}</span><span class="n">{len(items)} stories</span></summary>'
            f'<ul class="pp-lines">{"".join(line(d, x, f) for x in items)}</ul></details></li>')


def anchor(name: str) -> str:
    return "sec-" + "-".join("".join(c if c.isalnum() else " " for c in name.lower()).split())


def section(d: Domain, name: str, items: list, f: dict, link, also=None) -> str:
    """A section: its heading and count, its first FEATURED single stories drawn as stories, the rest one line each
    with repeats about one organisation folded together."""
    us = units(items, d.group)
    feat = [u for u in us if len(u[1]) == 1][:FEATURED]
    ids = {id(u) for u in feat}
    cards = "".join(card(d, u[1][0], f, "", link, also) for u in feat)
    rest = "".join(group_line(d, u[1], f) if len(u[1]) > 1 else line(d, u[1][0], f) for u in us if id(u) not in ids)
    return (f'<section class="pp-sec" id="{esc(anchor(name))}"><h2><span>{esc(name)}</span>'
            f'<span class="n">{len(items)}</span></h2>'
            + (f'<div class="pp-grid feat">{cards}</div>' if cards else "")
            + (f'<ul class="pp-lines">{rest}</ul>' if rest else "") + "</section>")


def contents(groups: list) -> str:
    """Beside the lead: the page's sections with their counts, each a jump to its section."""
    items = "".join(f'<li><a href="#{esc(anchor(n))}">{esc(n)}</a><span class="n">{len(xs)}</span></li>'
                    for n, xs in groups if n != "lead story")
    return f'<nav class="pp-contents" aria-label="sections on this page"><h2>On this page</h2><ul>{items}</ul></nav>' if items else ""


def body_of(d: Domain, stories: list, f: dict, link, also=None) -> str:
    """The page's stories: the lead with the sections beside it, then each section (a domain drawn in columns keeps
    its columns)."""
    groups = arrange(d, stories)
    if d.columns:                               # side by side, each column its stories then its lines; an empty one says so
        cols = "".join(section(d, name, items, f, link, also) if items else
                       f'<section class="pp-sec" id="{esc(anchor(name))}"><h2><span>{esc(name)}</span></h2>'
                       f'<p class="none">none in this window</p></section>'
                       for name, items in groups if name != "lead story")
        lead = next((items for name, items in groups if name == "lead story"), None)
        top = (f'<section class="pp-top"><div class="pp-grid">{card(d, lead[0], f, "lead", link, also)}</div>'
               f'{contents(groups)}</section>') if lead else ""
        return top + f'<div class="pp-cols">{cols}</div>'
    html = ""
    for name, items in groups:
        if name == "lead story":
            html += (f'<section class="pp-top"><div class="pp-grid">{card(d, items[0], f, "lead", link, also)}</div>'
                     f'{contents(groups)}</section>')
        else:
            html += section(d, name, items, f, link, also)
    return html


#: under the bar: the density switch and the keys (static/panoptic.js sets both; without script it is a line of text)
TOOLS = ('<div class="pp-tools"><button class="dense-toggle" type="button" aria-pressed="false">Compact view</button>'
         '<span class="keys"><kbd>j</kbd> <kbd>k</kbd> move between stories, <kbd>Enter</kbd> opens, '
         '<kbd>Esc</kbd> closes the inspector</span></div>')


#: refs a domain's own inspector reads that are not a catalogued view's row (news: an article by its url key)
OWN_REFS = ("news_read", "diary_party")


def opened(qs: dict) -> str:
    """The row the inspector opens (`open=view:key`), or "" for none or an address that is not a catalogued row (or
    one of OWN_REFS)."""
    from products.board import dossier
    raw = ((qs.get("open") or [""])[0] or "").strip()[:300]
    view, _, key = raw.partition(":")
    if view in OWN_REFS and key:
        return raw
    got = dossier.parse(raw)
    return got if got and not got.startswith(dossier.ENTITY) else ""


def inspector(d: Domain, conn, ref: str, f: dict) -> str:
    """The pane beside the page for one record or document (Arthur, 4 December 2026: "an inspector ... that has all
    the data we have about the record/document"): the domain's own Inspection where it reads that row (a court
    judgment's contents by role), else the row whole (record.inspect); every row it names opens here too. A close,
    and the row opened on the board with its graph, always."""
    from products.board.panoptic import record
    close = f'<a class="close" href="{esc(href(d.key, f))}" title="close">×</a>'
    board = ("" if ref.partition(":")[0] in OWN_REFS
             else f'<a href="{esc(panes.dossier_href(ref))}">open on the board, with its graph</a>')
    try:
        x = d.inspect(conn, ref) if d.inspect is not None else None
        if x is None:
            x = record.inspect(conn, ref, lambda r: href(d.key, f, open=r))
        body = inspection(conn, x, board, lambda r: href(d.key, f, open=r))
    except Exception as e:                      # an inspector that cannot be read is said, never a blank pane
        body = f'<p class="po-why">the inspector could not be read: {esc(error_line(e))}</p>'
    return f'<aside class="pp-insp">{close}{body}</aside>'


def inspection(conn, x, board: str, open_href: Callable = None) -> str:
    """An Inspection as the pane: title, date, links, then each section's lines; a line's ref opens its row in this
    inspector (`open_href(view:key)`) where the board can place it, else on the board."""
    to = linker(conn)

    def opens(ln) -> str:
        c = centre_of(conn, ln.ref) if open_href is not None else ""
        return open_href(c) if c and ":" in c and not c.startswith("entity:") else to(Name(ln.text, "", ln.ref))
    links = " · ".join([f'<a href="{esc(h)}" target="_blank" rel="noopener noreferrer">{esc(t)}</a>' for t, h in x.links
                        if h] + ([board] if board else []))
    first = next((h for _, h in x.links if h), "")
    cite = ". ".join(p for p in (x.title, x.when) if p)
    copy = (f'<button class="cite" type="button" data-cite="{esc(cite)}" data-href="{esc(first)}">Copy citation</button>'
            if cite else "")
    out = [f'<h2>{esc(case.display(x.title))}</h2>', f'<p class="meta">{esc(x.when)}</p>' if x.when else "", f'<p class="doc">{links}</p>',
           copy]
    if x.why:
        out.append(f'<p class="po-why">{esc(x.why)}</p>')
    for heading, lines in x.sections:
        items = []
        for ln in lines:
            where = ln.href or (opens(ln) if ln.ref else "")
            text = f'<a href="{esc(where)}">{esc(ln.text)}</a>' if where else esc(ln.text)
            items.append(f'<li>{text}' + (f' <span class="note">{esc(ln.note)}</span>' if ln.note else "") + "</li>")
        out.append(f'<h3>{esc(heading)} <span class="n">{len(lines)}</span></h3><ul>{"".join(items)}</ul>' if items
                   else f'<h3>{esc(heading)}</h3><p class="note">none</p>')
    return "".join(out)


def drawn_page(d: Domain, conn, f: dict, today: dt.date = None, open_ref: str = "") -> str:
    """A domain whose page is not stories (`d.page`): its window, its own body, the bar and limits as any other."""
    if d.default_window is not None and not (f.get("since") or f.get("until")):
        try:
            since, until = d.default_window(conn, today or dt.date.today())
        except Exception:                       # noqa: BLE001 — the default window stands
            since, until = window(f, today)
    else:
        since, until = window(f, today)
    try:
        body = d.page(conn, since, until, dict(f), lambda **more: href(d.key, {**f, **more}))
    except Exception as e:
        body = f'<p class="po-why">{esc(d.label)} could not be drawn: {esc(error_line(e))}</p>'
    limits = (f'<p class="po-limits">Known limits: {esc(d.limits or "none recorded")} '
              f'Placed by {esc(d.date_column)}.</p>')
    if open_ref:
        body = f'<div class="pp-split open"><div>{body}{limits}</div>{inspector(d, conn, open_ref, f)}</div>'
        limits = ""
    return (front.mast(f"Panoptic · {d.label}", f"{since:%-d %b} to {until:%-d %b %Y}", "QueryNZ")
            + bar(d, conn, f, today, (since, until)) + body + limits)


def domain_page(d: Domain, conn, f: dict, today: dt.date = None, open_ref: str = "") -> str:
    if d.page is not None:
        return drawn_page(d, conn, f, today, open_ref)
    stories, error, since, until, note = edition(d, conn, f, today)
    if error:
        body = f'<p class="po-why">{esc(d.label)} could not be read: {esc(error)}</p>'
    elif not stories:
        say = f"no {d.label.lower()} story from {since:%-d %b %Y} to {until:%-d %b %Y} with these filters"
        if d.empty is not None:
            try:
                say = str(d.empty(conn, since, until, dict(f)) or "") or say
            except Exception:                   # the domain's own line failed: the default line stands
                pass
        body = f'<p class="why">{esc(say)}</p>'
    else:
        try:
            try:
                also = also_of(d, named_elsewhere(conn, today))
            except Exception:                   # noqa: BLE001 — "also named in" is a help; the page stands without it
                also = None
            body = (f'<p class="pp-filter">{esc(note)}</p>' if note else "") + body_of(d, stories, f, linker(conn), also)
        except Exception as e:                  # a story off the contract (no date, say) is the domain's line too
            body = f'<p class="po-why">{esc(d.label)} could not be set: {esc(error_line(e))}</p>'
    say = [f"{k} {v}" for k, v in f.items() if k not in ("since", "until", "tab")]
    line = (f"{since:%-d %b} to {until:%-d %b %Y}", f"{len(stories)}{'+' if len(stories) >= LIMIT else ''} "
            f"{'story' if len(stories) == 1 else 'stories'}" + (f" · {'; '.join(say)}" if say else ""), "QueryNZ")
    limits = (f'<p class="po-limits">Known limits: {esc(d.limits or "none recorded")} '
              f'Stories are placed by {esc(d.date_column)}.</p>')
    if open_ref:
        body = (f'<div class="pp-split open"><div>{body}{limits}</div>{inspector(d, conn, open_ref, f)}</div>')
        limits = ""
    return front.mast(f"Panoptic · {d.label}", *line) + bar(d, conn, f, today, (since, until)) + TOOLS + body + limits


TOP = 3        # a domain's lines under its lead on the index


def index_page(ds: list, conn, f: dict, today: dt.date = None) -> str:
    """Every domain's lead story and its next TOP, in the window (Arthur, 5 December 2026: "all of them", design study
    item 3: the front page shows stories, not counts). A domain with nothing in the window shows its newest within
    LOOKBACK days and says so; a domain with its own window (the diaries' released months) uses it."""
    since, until = window(f, today)
    dated = bool(f.get("since") or f.get("until"))
    blocks = []
    for d in ds:
        thin = ""
        if d.default_window is not None and not dated:
            got, error, s0, u0, _ = edition(d, conn, f, today)
            thin = f"Released to {u0:%-d %B %Y}" if not error and got else ""
        else:
            got, error = fetch(d, conn, f, today)
            if not error and not got and not dated:
                wide, e2 = fetch(d, conn, {**f, "since": (until - dt.timedelta(days=LOOKBACK)).isoformat(),
                                           "until": until.isoformat()}, today)
                if not e2 and wide:
                    got = wide
                    thin = f"Nothing from {since:%-d %b} to {until:%-d %b}. The newest is from {max(x.on for x in wide):%-d %B}."
        blocks.append(block(d, got, error, thin, f))
    return (front.mast("Panoptic", f"{since:%-d %b} to {until:%-d %b %Y}", f"{len(ds)} domains", "QueryNZ")
            + f'<div class="pp-index">{"".join(blocks)}</div>')


def block(d: Domain, got: list, error: str, thin: str, f: dict) -> str:
    """One domain on the index: its name and count, its lead, its next TOP stories as lines, a way to all of them."""
    to = href(d.key)
    n = len(got)
    count = f"{n}{'+' if n >= LIMIT else ''} {'story' if n == 1 else 'stories'}"
    head = f'<h2><a href="{esc(to)}">{esc(d.label)}</a><span class="n">{esc(count) if not error else ""}</span></h2>'
    if error:
        return f'<section class="pp-dom" data-d="{esc(d.key)}">{head}<p class="po-why">Could not be read: {esc(error)}</p></section>'
    if not got:
        return f'<section class="pp-dom" data-d="{esc(d.key)}">{head}<p class="why">Nothing in this window.</p></section>'
    lead = lead_of(got) if d.lead else newest_first(got)[0]
    rest = [x for x in newest_first(got) if x is not lead][:TOP]
    s = shown(lead)
    go = href(d.key, {}, open=s.inspect) if s.inspect else (s.source or to)
    blurb = esc((s.blurb or "").split("\n")[0])
    lead_html = (f'<a class="lead" href="{esc(go)}"><h3>{esc(s.headline)}</h3>' + (f"<p>{blurb}</p>" if blurb else "")
                 + f'</a><div class="by"><time>{s.on:%-d %b %Y}</time>{(" " + esc(s.source_label)) if s.source_label else ""}</div>')
    lines = "".join(line(d, x, {}) for x in rest)
    more = f'<a class="all" href="{esc(to)}">Open {esc(d.label)}</a>'
    return (f'<section class="pp-dom" data-d="{esc(d.key)}">{head}' + (f'<p class="thin">{esc(thin)}</p>' if thin else "")
            + lead_html + (f'<ul class="pp-lines">{lines}</ul>' if lines else "") + more + "</section>")


def render(conn, path: str, qs: dict, today: dt.date = None) -> str:
    """GET /panoptic or /panoptic/<key>: the whole board page."""
    from products.board import assets
    ds, broken = domains()
    key = path[len(PATH):].strip("/")
    key = MOVED.get(key, key)
    d = next((x for x in ds if x.key == key), None)
    if not key:
        inner = index_page(ds, conn, asked(qs), today)
    elif d is None:
        inner = row(ds) + f'<p class="po-why">no domain called {esc(key)} yet</p>'
    else:
        tab, shown = tab_of(d, qs)
        f = asked(qs, shown, tab)
        inner = row(ds, d.key) + tabs_nav(d, tab, f) + domain_page(shown, conn, f, today, opened(qs))
    if broken:
        inner += "".join(f'<p class="po-why">the {esc(k)} domain could not be loaded: {esc(v)}</p>' for k, v in broken.items())
    script = (f'<script src="{esc(assets.url("paper.js"))}" defer></script>'
              f'<script src="{esc(assets.url("panoptic.js"))}" defer></script>')
    ask = '<button class="pp-ask" type="button" aria-controls="chat" aria-expanded="false">Ask the registers</button>'
    from products.board.panoptic import theme
    dom = f' data-domain="{esc(d.key)}"' if d is not None else ""
    return panes.page("", [], [f'<style>{front.CSS}{CSS}{theme.css()}</style><div class="paper civic"{dom}>{inner}{ask}</div>{script}'],
                      tab=TAB)
