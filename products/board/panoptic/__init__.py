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
import re
import urllib.parse
from typing import Callable

from products.board import panes
from products.board.panes import esc
from products.board.panoptic import case, in_news
from products.board.panoptic import page as front
from products.board.panoptic.domain import COMMON, LIMIT, Domain, Name, Story, window

TAB = "panoptic"
PATH = "/panoptic"
#: an old domain key and the domain it is now (Parliament became Hansard, 4 December 2026): a link to the old one opens the new
MOVED = {"parliament": "hansard"}
#: Panoptic's own pages in the row after the domains: the watchlist and the feed of what it watches (watch.py, feed.py)
OWN_PAGES = (("watchlist", "Watchlist"), ("feed", "Feed"), ("dossier", "Dossier"))
ORDER = ("courts", "hansard", "councils", "diaries", "gazette", "companies", "trusts", "linz", "gets", "news")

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
.po-row:not(.big){display:flex;width:100%}
.po-row:not(.big)>a,.po-row:not(.big)>.po-feeds{flex:0 0 auto}
.po-row:not(.big)>.po-feeds+a.own{margin-left:auto}
.po-row:not(.big) .t{white-space:nowrap}
.po-feeds{position:relative}
.po-feeds summary{list-style:none;cursor:pointer;display:flex;align-items:center;gap:.35rem;border:1px solid #5d594f;
  border-radius:4px;padding:.55rem .7rem;color:#e8e4da;background:#24221e}
.po-feeds summary::-webkit-details-marker{display:none}
.po-feeds.on summary{border-color:#d9c9a3;background:#3a362f}
.po-feeds .po-menu{position:absolute;z-index:30;top:calc(100% + .25rem);left:0;min-width:15rem;display:flex;
  flex-direction:column;gap:.15rem;padding:.35rem;background:#24221e;border:1px solid #5d594f;border-radius:6px;
  box-shadow:0 6px 18px rgba(0,0,0,.35)}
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
    `note` saying how many the last DAYS held. An undated domain: its newest records, `since` and `until` their span."""
    if not d.dated:
        f = {k: v for k, v in f.items() if k not in ("since", "until")}
        stories, error = fetch(d, conn, f, today)
        if error or not stories:
            return stories, error, *window(f, today), ""
        return stories, error, min(s.on for s in stories), max(s.on for s in stories), ""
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
    own = [f'<a class="own{" on" if key == on else ""}" data-d="{key}" href="{esc(href(key))}">'
           f'<div class="t">{esc(label)}</div></a>' for key, label in OWN_PAGES]
    if not on:                                  # the big tiles (a page with no domain): every feed laid out
        return f'<nav class="po-row big">{"".join(tiles + own)}</nav>'
    # the feeds in one drop-down, then Watchlist, Feed and Dossier (Arthur, 8 December 2026: "a new nav bar item
    # called "feeds" that is a drop down and allows the selection of any of the otions other than watchlist, feed,
    # and dossier")
    current = next((d.label for d in ds if d.key == on), "")
    feeds = (f'<details class="po-feeds{" on" if current else ""}"><summary><span class="t">Feeds'
             f'{(" · " + esc(current)) if current else ""}</span> <span class="caret">▾</span></summary>'
             f'<div class="po-menu">{"".join(tiles)}</div></details>')
    # the products (the use cases) in a second drop-down (Arthur, 9 December 2026: "new dropdown. "Products"")
    from products.board.panoptic import products
    pon = on[len("products/"):] if on.startswith("products/") else ""
    plabel = products.short_of(pon)
    prods = (f'<details class="po-feeds{" on" if on.startswith("products") else ""}"><summary><span class="t">Products'
             f'{(" · " + esc(plabel)) if plabel else ""}</span> <span class="caret">▾</span></summary>'
             f'<div class="po-menu">{"".join(products.menu_items(pon))}</div></details>')
    # Home, Feeds and Products on the left, Watchlist, Feed and Dossier on the right, each its own width (Arthur, 10
    # December 2026: "aligh the items left and right ... they dont need the padding of full width boxes")
    # Home first: Panoptic's front page (Arthur, 8 December 2026: "lets get a home button in the panoptic nav bar")
    home = f'<a class="own home{" on" if on == "-" else ""}" data-d="home" href="{esc(PATH)}"><div class="t">Home</div></a>'
    return f'<nav class="po-row">{home}{feeds}{prods}{"".join(own)}</nav>'


def bar(d: Domain, conn, f: dict, today: dt.date = None, shown: tuple = None) -> str:
    """The filter bar: the window (`shown`, the edition's, when given), the COMMON filters, the domain's own; a choice
    filter's choices from its function."""
    since, until = shown or window(f, today)
    out = [f'<form class="po-bar" method="get" action="{esc(PATH + "/" + d.key)}">']
    if d.dated:
        out += [f'<label>since<input type="date" name="since" value="{since.isoformat()}"></label>',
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


def line(d: Domain, s: Story, f: dict, origin: bool = False) -> str:
    """One story as one line: its day, its headline (opening the inspector, else its source); with `origin`, where it
    came from (its source's label, linking the source) under the headline: a group's lines (Arthur, 5 December 2026:
    "when we expand them, lets show where they originate")."""
    to = href(d.key, f, open=s.inspect) if s.inspect else (s.source or "")
    out = ' target="_blank" rel="noopener noreferrer"' if to and not s.inspect else ""
    head = (f'<a class="h" href="{esc(to)}"{out}>{esc(case.display(s.headline))}</a>' if to
            else f'<span class="h">{esc(case.display(s.headline))}</span>')
    src = ""
    if origin and (s.source_label or s.source):
        label = esc(s.source_label or "the source")
        src = (f'<a class="org" href="{esc(s.source)}" target="_blank" rel="noopener noreferrer">{label}</a>'
               if s.source else f'<span class="org">{label}</span>')
    body = f'<span class="hb">{head}{src}</span>' if src else head
    return (f'<li class="pp-line" data-key="{esc(s.key)}"><time datetime="{s.on.isoformat()}">'
            f'{s.on:%-d %b}</time>{body}</li>')


def group_line(d: Domain, items: list, f: dict) -> str:
    """Several stories about one organisation as one line that opens to them."""
    org = next((n.text for n in reversed(items[0].names) if n.kind == "organisation" and (n.text or "").strip()), "")
    days = [x.on for x in items]
    return (f'<li class="pp-line grp"><details><summary><time>{_span(min(days), max(days))}</time>'
            f'<span class="h">{esc(case.display(org))}</span><span class="n">{len(items)} stories</span></summary>'
            f'<ul class="pp-lines">{"".join(line(d, x, f, origin=True) for x in items)}</ul></details></li>')


def anchor(name: str) -> str:
    return "sec-" + "-".join("".join(c if c.isalnum() else " " for c in name.lower()).split())


def section(d: Domain, name: str, items: list, f: dict, link=None, also=None) -> str:
    """A section: its heading and count, then its stories one line each, repeats about one organisation folded into
    one line that opens to them (Arthur, 5 December 2026: no features, no hierarchy, "just use the lists")."""
    rest = "".join(group_line(d, u[1], f) if len(u[1]) > 1 else line(d, u[1][0], f) for u in units(items, d.group))
    return (f'<section class="pp-sec" id="{esc(anchor(name))}"><h2><span>{esc(name)}</span>'
            f'<span class="n">{len(items)}</span></h2>'
            + (f'<ul class="pp-lines">{rest}</ul>' if rest else "") + "</section>")


def body_of(d: Domain, stories: list, f: dict, link=None, also=None) -> str:
    """The page's stories, each section a list (a domain drawn in columns keeps its columns); no lead story."""
    groups = arrange(dataclasses.replace(d, lead=False), stories)
    if d.columns:                               # side by side; an empty one says so
        return '<div class="pp-cols">' + "".join(
            section(d, name, items, f) if items else
            f'<section class="pp-sec" id="{esc(anchor(name))}"><h2><span>{esc(name)}</span></h2>'
            f'<p class="none">none in this window</p></section>' for name, items in groups) + "</div>"
    return "".join(section(d, name, items, f) for name, items in groups)


#: under the bar: the keys. The page is always the compact view (Arthur, 5 December 2026: "get rid of full and compact
#: view and just default to compact"): no switch
TOOLS = ('<div class="pp-tools"><span class="keys"><kbd>j</kbd> <kbd>k</kbd> move between stories, <kbd>Enter</kbd> opens, '
         '<kbd>Esc</kbd> closes the inspector</span></div>')


#: refs a domain's own inspector reads that are not a catalogued view's row (news: an article by its url key)
OWN_REFS = ("news_read", "diary_party", "hansard_day", "trust", "linz", "gets")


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


def with_names(x, names) -> object:
    """The Inspection with the story's people and organisations that have a record and are not already a line of it,
    each one watchable (Arthur, 5 December 2026: "entities ... can be added to watchlists in the inspector")."""
    from products.board.panoptic.domain import Line
    have = {ln.ref for _, lines in x.sections for ln in lines if ln.ref}
    extra, seen = [], set()
    for n in names or ():
        if n.ref and n.ref not in have and n.ref not in seen and n.kind in ("person", "organisation", ""):
            seen.add(n.ref)
            extra.append(Line(case.display(n.text), n.kind, ref=n.ref,
                              kind=n.kind if n.kind in ("person", "organisation") else ""))
    if not extra:
        return x
    return dataclasses.replace(x, sections=(("People and organisations in this story", tuple(extra)),) + tuple(x.sections))


def news_names(conn, x) -> list:
    """[(name, kind)] of an inspection's people and organisations for In the news: a line marked person or
    organisation, or one whose record is a person's or an organisation's (is_entity), never a suppressed one."""
    from products.board import catalogue as cat
    out = []
    for _, lines in x.sections:
        for ln in lines:
            kind = ln.kind
            if not kind and ln.ref and ln.ref.partition(":")[0] not in OWN_REFS:   # a document of a tab is no name
                c = centre_of(conn, ln.ref)
                v = cat.BY_NAME.get(c.partition(":")[0]) if c else None
                kind = v.kind if v is not None and v.kind in ("person", "organisation") else ""
            if kind and ln.text and (ln.text, kind) not in out:
                out.append((ln.text, kind))
    return out


def inspector(d: Domain, conn, ref: str, f: dict, names=()) -> str:
    """The pane beside the page for one record or document (Arthur, 4 December 2026: "an inspector ... that has all
    the data we have about the record/document"): the domain's own Inspection where it reads that row (a court
    judgment's contents by role), else the row whole (record.inspect); every row it names opens here too. A close,
    and the row opened on the board with its graph, always."""
    from products.board.panoptic import record
    close = f'<a class="close" href="{esc(href(d.key, f))}" title="close">×</a>'
    board = ("" if ref.partition(":")[0] in OWN_REFS
             else f'<a href="{esc(panes.dossier_href(ref))}">open on the board, with its graph</a>')
    board = " · ".join(x for x in (dossier_link(ref), board) if x)
    try:
        x = d.inspect(conn, ref) if d.inspect is not None else None
        if x is None:
            x = record.inspect(conn, ref, lambda r: href(d.key, f, open=r))
        x = with_names(x, names)
        x = in_news.add(conn, x, names=news_names(conn, x)) if d.key != "news" else x   # every inspector but an article's own
        body = inspection(conn, x, board, lambda r: href(d.key, f, open=r), back=href(d.key, f, open=ref))
    except Exception as e:                      # an inspector that cannot be read is said, never a blank pane
        body = f'<p class="po-why">the inspector could not be read: {esc(error_line(e))}</p>'
    return f'<aside class="pp-insp">{close}{body}</aside>'


def watch_of(ln, back: str, on_now: set) -> str:
    """A line's Watch button (watch.py), or "": a line naming a record watches that person or organisation; a role or a
    subject says so in `watch`."""
    from products.board.panoptic import watch
    w = tuple(ln.watch or ())
    if w[:1] == ("none",):
        return ""
    if w[:1] == ("role",) and len(w) >= 3:
        return watch.button("role", back, on_now, role=w[1], org=w[2], org_ref=w[3] if len(w) > 3 else "")
    if w[:1] == ("subject",) and len(w) >= 2:
        return watch.button("subject", back, on_now, subject=w[1])
    if ln.ref and not ln.ref.startswith("entity:"):
        return watch.button("entity", back, on_now, ref=ln.ref, label=ln.text)
    return ""


def is_entity(ln, centre: str) -> bool:
    """A line naming a person or organisation: the domain said so (`kind`), or its row is a person's or an
    organisation's in the catalogue, or it is a group already."""
    from products.board import catalogue as cat
    if ln.kind or centre.startswith("entity:"):
        return True
    v = cat.BY_NAME.get(centre.partition(":")[0])
    return v is not None and v.kind in ("person", "organisation")


def entity_href(conn, ln, centre: str) -> str:
    """The entity's dossier (Arthur, 8 December 2026: "I want it to open the entities dossier"): the group the row is
    in where links/ built one; else the board's search for the name, which lists every row of that name; never the
    row's own record (a supplier's row reads as its award notice). Panoptic's own Dossier page, never the board's
    (Arthur, 8 December 2026: "when i said dossier I meant it should open in the panoptic dossier")."""
    from products.board import catalogue as cat, links_view, people
    if centre.startswith("entity:"):
        return dossier_href(centre)
    view, _, key = centre.partition(":")
    v = cat.BY_NAME.get(view)
    if v is not None and key:
        ref = links_view.ref(v, key)
        hit = people.groups_of(conn, [ref]).get(ref) if conn is not None else None
        if hit:
            return dossier_href(f"entity:{hit[0]}")
        if v.kind in ("person", "organisation") and view != "award_suppliers":
            return dossier_href(centre)         # a register's own person or organisation: its dossier
    return dossier_search_href(ln.text)


def dossier_search_href(name: str) -> str:
    """Panoptic's Dossier search for a name with no record of its own."""
    return f"{PATH}/dossier?" + urllib.parse.urlencode({"s": name})


def inspection(conn, x, board: str, open_href: Callable = None, back: str = "") -> str:
    """An Inspection as the pane: title, date, links, then each section's lines; a line's ref opens its row in this
    inspector (`open_href(view:key)`) where the board can place it, else on the board."""
    to = linker(conn)

    def opens(ln) -> str:
        if open_href is not None and ln.ref.partition(":")[0] in OWN_REFS:
            return open_href(ln.ref)            # a domain's own row (a diary party whole): opens in this inspector
        c = centre_of(conn, ln.ref) if open_href is not None else ""
        if is_entity(ln, c):                    # a person or organisation opens its dossier (Arthur, 8 December 2026)
            return entity_href(conn, ln, c)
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
    on_now = set()
    if back:
        from products.board.panoptic import watch
        on_now = watch.state()
    for heading, lines in x.sections:
        items = []
        for ln in lines:
            where = ln.href or (opens(ln) if ln.ref else (dossier_search_href(ln.text) if ln.kind else ""))
            text = f'<a href="{esc(where)}">{esc(ln.text)}</a>' if where else esc(ln.text)
            items.append(f'<li>{text}' + (f' <span class="note">{esc(ln.note)}</span>' if ln.note else "")
                         + (watch_of(ln, back, on_now) if back else "") + "</li>")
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
        say = (f"no {d.label.lower()} record with these filters" if not d.dated else
               f"no {d.label.lower()} story from {since:%-d %b %Y} to {until:%-d %b %Y} with these filters")
        if d.empty is not None:
            try:
                say = str(d.empty(conn, since, until, dict(f)) or "") or say
            except Exception:                   # the domain's own line failed: the default line stands
                pass
        body = f'<p class="why">{esc(say)}</p>'
    else:
        try:
            body = (f'<p class="pp-filter">{esc(note)}</p>' if note else "") + body_of(d, stories, f)
        except Exception as e:                  # a story off the contract (no date, say) is the domain's line too
            body = f'<p class="po-why">{esc(d.label)} could not be set: {esc(error_line(e))}</p>'
    say = [f"{k} {v}" for k, v in f.items() if k not in ("since", "until", "tab")]
    line = ("newest first" if not d.dated else f"{since:%-d %b} to {until:%-d %b %Y}", f"{len(stories)}{'+' if len(stories) >= LIMIT else ''} "
            f"{'story' if len(stories) == 1 else 'stories'}" + (f" · {'; '.join(say)}" if say else ""), "QueryNZ")
    limits = (f'<p class="po-limits">Known limits: {esc(d.limits or "none recorded")} '
              f'Stories are placed by {esc(d.date_column)}.</p>')
    if open_ref:
        names = next((s.names for s in stories if s.inspect == open_ref), ())
        body = (f'<div class="pp-split open"><div>{body}{limits}</div>{inspector(d, conn, open_ref, f, names)}</div>')
        limits = ""
    return front.mast(f"Panoptic · {d.label}", *line) + bar(d, conn, f, today, (since, until)) + TOOLS + body + limits


TOP = 5        # a domain's lines on the index: its newest five, whatever the window (Arthur, 7 December 2026)


def index_page(ds: list, conn, f: dict, today: dt.date = None) -> str:
    """Every domain's newest TOP stories as lines, in the window (Arthur, 5 December 2026: "just use the lists"; design study
    item 3: the front page shows stories, not counts). A domain with nothing in the window shows its newest within
    LOOKBACK days and says so; a domain with its own window (the diaries' released months) uses it."""
    since, until = window(f, today)
    dated = bool(f.get("since") or f.get("until"))
    blocks = []
    for d in ds:
        thin, n_window = "", None
        src = next((t for k, _, t in d.tabs if k == d.home), d) if d.home else d   # whose stories the home lists
        if d.default_window is not None and not dated:
            got, error, s0, u0, _ = edition(d, conn, f, today)
            if src is not d and not error:
                got, error = fetch(src, conn, {**f, "since": s0.isoformat(), "until": u0.isoformat()}, today)
            thin = f"Released to {u0:%-d %B %Y}" if not error and got else ""
        else:
            got, error = fetch(d, conn, f, today)
            n_window = len(got)
            if not error and len(got) < TOP and not dated:        # fewer than five in the window: the newest five
                wide, e2 = fetch(d, conn, {**f, "since": (until - dt.timedelta(days=LOOKBACK)).isoformat(),
                                           "until": until.isoformat()}, today)
                if not e2 and wide and len(wide) > len(got):
                    if not got:
                        thin = f"Nothing from {since:%-d %b} to {until:%-d %b}. The newest is from {max(x.on for x in wide):%-d %B}."
                    got = wide
        blocks.append(block(d, got, error, thin, f, n_window))
    return (front.mast("Panoptic", f"{since:%-d %b} to {until:%-d %b %Y}", f"{len(ds)} domains", "QueryNZ")
            + f'<div class="pp-index">{"".join(blocks)}</div>')


def block(d: Domain, got: list, error: str, thin: str, f: dict, n: int = None) -> str:
    """One domain on the index: its name and count in the window (`n`, else the stories given), its newest TOP stories
    as lines; the name opens the domain (Arthur, 7 December 2026: no Open button)."""
    to = href(d.key)
    n = len(got) if n is None else n
    count = f"{n}{'+' if n >= LIMIT else ''} {'story' if n == 1 else 'stories'}"
    head = f'<h2><a href="{esc(to)}">{esc(d.label)}</a><span class="n">{esc(count) if not error else ""}</span></h2>'
    if error:
        return f'<section class="pp-dom" data-d="{esc(d.key)}">{head}<p class="po-why">Could not be read: {esc(error)}</p></section>'
    if not got:
        return f'<section class="pp-dom" data-d="{esc(d.key)}">{head}<p class="why">Nothing in this window.</p></section>'
    lines = "".join(line(d, x, {}) for x in newest_first(got)[:TOP])
    return (f'<section class="pp-dom" data-d="{esc(d.key)}">{head}' + (f'<p class="thin">{esc(thin)}</p>' if thin else "")
            + (f'<ul class="pp-lines">{lines}</ul>' if lines else "") + "</section>")


def feed_line(h, f: dict) -> str:
    """One feed hit as a line: its day, its headline opening the inspector beside the feed, its domain and why."""
    s = h.story
    to = front.query(f"{PATH}/feed", {**f, "open": s.inspect, "in": h.domain}) if s.inspect else (s.source or "")
    out = ' target="_blank" rel="noopener noreferrer"' if to and not s.inspect else ""
    title = esc(case.display(s.headline))
    head = f'<a class="h" href="{esc(to)}"{out}>{title}</a>' if to else f'<span class="h">{title}</span>'
    why = "; ".join(w for _, w in h.why)
    return (f'<li class="pp-line" data-key="{esc(s.key)}" data-d="{esc(h.domain)}"><time datetime="{s.on.isoformat()}">'
            f'{s.on:%-d %b}</time><span class="hb">{head}<span class="org">{esc(h.label)} · {esc(why)}</span></span></li>')


def dossier_href(ref: str) -> str:
    """The Dossier page of a row (`view:key`) or an entity (`entity:<group>`): panoptic/dossier.py."""
    return f"{PATH}/dossier?" + urllib.parse.urlencode({"d": ref})


def dossier_link(ref: str) -> str:
    """"open the dossier" for an inspector's header, where the row is a person or an organisation; else ""."""
    from products.board import catalogue as cat
    v = cat.BY_NAME.get((ref or "").partition(":")[0])
    if v is None or v.kind not in ("person", "organisation"):
        return ""
    return f'<a href="{esc(dossier_href(ref))}">open the dossier</a>'


WATCH_FOUND = 12
WATCH_SCAN = 100       # rows a view offers the search before they are ranked by closeness
#: the views whose row is the thing itself, offered first
WATCH_FIRST = ("companies", "members", "candidates", "charities", "court_judges", "directors")


def _hits(got: dict) -> tuple:
    """([(view, row)], how many rows the views hold in all) from a board search, the company lookups left out."""
    keep = [(v, total, rows) for k, xs in got.items() if k not in ("held", "hidden", "tabs") for v, total, rows in xs
            if not v.name.startswith("company_lookup")]
    return ([(v, r) for v, _, rows in keep for r in rows if r.get("key") is not None],
            sum(int(total or 0) for v, total, _ in keep))


def _closeness(label: str, want: str) -> int:
    """0 the name is the term, 1 it begins with it as whole words, 2 it holds it as whole words, 3 only as the
    beginnings of words (rank in RANKIN), 4 its name holds neither (the row matched on another of its columns: those
    are counted, and the board's search shows them)."""
    from products.board import search
    name = " ".join(search.words_of(label.split(" · ")[0])).lower()      # the name, not what follows it
    bare = " ".join(re.sub(r"\b(limited|ltd|incorporated|inc)\b", "", name).split())
    if want in (name, bare):
        return 0
    if re.match(rf"{re.escape(want)}\b", name):
        return 1
    if re.search(rf"\b{re.escape(want)}\b", name):
        return 2
    return 3 if re.search(rf"\b{re.escape(want)}", name) else 4      # 4: the row matched on another column, not its name


def possessive_forms(term: str) -> list:
    """The term as typed, and with each word's possessive written the other way: TALLEY'S is filed with the
    apostrophe, a search types talleys (Arthur, 6 December 2026: "when i search talleys i dont get the result");
    talley's finds TALLEYS too. Words of three letters or fewer are left alone (bus, gas)."""
    def other(w: str) -> str:
        bare = w.replace("\u2019", "'")
        if bare.lower().endswith("'s"):
            return bare[:-2] + "s"
        if len(bare) > 3 and bare.lower().endswith("s") and "'" not in bare \
                and not bare.lower().endswith(("ies", "ss", "us", "is")):      # fisheries, holdings stay
            if bare.lower().endswith("ings"):
                return w
            return bare[:-1] + "'s"
        return w
    words = term.split()
    alt = " ".join(other(w) for w in words)
    return [term] if alt == term else [term, alt]


def _search_term(term: str) -> str:
    """The term for the board's search, each word with its other possessive form as an alternative ("a|b")."""
    forms = [f.split() for f in possessive_forms(term)]
    if len(forms) == 1:
        return term
    return " ".join(a if a == b else f"{a}|{b}" for a, b in zip(*forms))


def _ranked(hits: list, term: str, keep) -> list:
    """[(ref, label, what)]: the closest name first; then a register's own record (a company, a member, a charity)
    before the rows that name one (a shareholder); among those alike the shorter name (RANK GROUP LIMITED before RANK
    GROUP CAPTIVE ...); one line a name a view (DB Breweries as shareholder x5; Hipkins a candidate in three
    elections); a suppressed row never (its name is not shown, so it is not offered). `keep(closeness)` chooses."""
    from products.board import panes, search
    wants = [" ".join(search.words_of(f)).lower() for f in possessive_forms(term)]
    rows = []
    for i, (v, r) in enumerate(hits):
        t = panes.title_of(v, r)
        c = min(_closeness(t, w) for w in wants)
        if keep(c):
            rows.append((c, 0 if v.name in WATCH_FIRST else 1, WATCH_FIRST.index(v.name) if v.name in WATCH_FIRST else 0,
                         len(search.words_of(t.split(" · ")[0])), i, v, r, t))
    out, seen = [], set()
    for *_, v, r, label in sorted(rows, key=lambda x: x[:5]):
        if panes.is_suppressed(v, r):
            continue
        same = (v.name, " ".join(label.split(" · ")[0].lower().split()))
        if same in seen:
            continue
        seen.add(same)
        out.append((f"{v.name}:{r['key']}", label, f"{v.kind} · {v.name.replace('_', ' ')}"))
    return out


def watch_registers() -> list:
    """[(register, label)] the Dossier's search can be narrowed to: every register with a searched person or
    organisation view, in the catalogue's order (Arthur, 6 December 2026: "a dropdown ... to select the register")."""
    from products.board import catalogue as cat
    has = {v.register for v in cat.VIEWS if v.kind in ("person", "organisation") and v.searched
           and not v.name.startswith("company_lookup")}
    return [(r, label) for r, label in cat.REGISTERS if r in has]


def is_removed(v, r: dict) -> bool:
    """A company no longer on the register (ruling 93: its status, folded, in catalogue.REMOVED_STATUS); a row of a
    view with no status column never is."""
    from products.board import catalogue as cat
    col = cat.REMOVED_OF.get(v.name)
    return bool(col) and (r.get(col) or "").strip().lower() in cat.REMOVED_STATUS


def watch_found(conn, term: str, register: str = "") -> dict:
    """The search of the Dossier and of a watchlist, in parts so nothing is out of sight (Arthur, 6 December 2026:
    "I want to make sure I am not missing anything"; "divide the results between current and removed companies"):
    `whole`, the names holding the term as whole words, closest first, a removed company never, and `whole_rows`, how
    many rows match so in all, the removed companies not counted; `whole_removed` and `whole_removed_rows`, the
    removed companies that match so; `part`, `part_rows`, `part_removed`, `part_removed_rows` the same for the names
    holding it only as the beginnings of words (rank in RANKIN). At most WATCH_FOUND a list; `failed` when the search
    could not run. `register`, when given, searches that register's views only."""
    from products.board import catalogue as cat
    from products.board import search
    views = [v for v in cat.VIEWS if v.kind in ("person", "organisation") and v.searched
             and (not register or v.register == register)]
    statused = [v for v in views if v.name in cat.REMOVED_OF]
    empty = {"whole": [], "whole_rows": 0, "whole_removed": [], "whole_removed_rows": 0,
             "part": [], "part_rows": 0, "part_removed": [], "part_removed_rows": 0}
    try:
        asked = _search_term(term)

        def run(whole: bool) -> tuple:
            """(rows of every view, rows in all, removed rows in all): the views with a status asked a second time
            for their current rows alone, so a page of removed companies cannot crowd the current ones out."""
            rows, n = _hits(search.search(conn, asked, limit=WATCH_SCAN, views=views, whole=whole))
            gone = 0
            if statused:
                got = search.search(conn, asked, limit=WATCH_SCAN, views=statused, whole=whole, removed=False)
                cur, _ = _hits(got)
                have = {(v.name, r.get("key")) for v, r in rows}
                rows += [(v, r) for v, r in cur if (v.name, r.get("key")) not in have]
                gone = sum(int(x) for x in (got.get("hidden") or {}).values())
            return rows, n, gone
        whole, n_whole, gone_whole = run(True)
        part, n_any, gone_any = run(False)
    except Exception:                           # a failed search is an empty one, said by the page
        return {**empty, "failed": True}
    here = lambda vr: not is_removed(*vr)       # noqa: E731
    gone = lambda vr: is_removed(*vr)           # noqa: E731
    return {"whole": _ranked([x for x in whole if here(x)], term, lambda c: c < 3)[:WATCH_FOUND],
            "whole_rows": max(0, n_whole - gone_whole),
            "whole_removed": _ranked([x for x in whole if gone(x)], term, lambda c: c < 3)[:WATCH_FOUND],
            "whole_removed_rows": gone_whole,
            "part": _ranked([x for x in part if here(x)], term, lambda c: c == 3)[:WATCH_FOUND],
            "part_rows": max(0, (n_any - gone_any) - (n_whole - gone_whole)),
            "part_removed": _ranked([x for x in part if gone(x)], term, lambda c: c == 3)[:WATCH_FOUND],
            "part_removed_rows": max(0, gone_any - gone_whole), "failed": False}


def watch_search(conn, term: str) -> list:
    """[(ref, label, what)], at most WATCH_FOUND: the whole-word names, then the beginnings of words to fill."""
    f = watch_found(conn, term)
    return (f["whole"] + f["part"])[:WATCH_FOUND]


def own_page(key: str, ds: list, conn, qs: dict, today: dt.date = None) -> str:
    """The Watchlist, or the Feed with its window and, opened, the inspector of the story's own domain."""
    from products.board.panoptic import feed, subject_match, watch
    # the subject switch (track S4): a watched subject's news by the search, or by the reader's tags; the address's
    # match= is carried on every link of these pages so a comparison stays on one matcher
    by_search = subject_match.on(qs)
    asked_match = ((qs.get("match") or [""])[0] or "").strip().lower()
    mkeep = {"match": asked_match} if asked_match in ("search", "tags") else {}
    if key == "watchlist":
        lid = ((qs.get("l") or [""])[0] or "").strip()[:40]
        name = watch.name_of(lid) if lid else ""
        term = ((qs.get("s") or [""])[0] or "").strip()[:200] if name else ""
        found = watch_search(conn, term) if term else None
        # no tone bars here: the feed draws them (Arthur, 6 December 2026: "remove this section from the watchlist
        # interface as we have it in feed")
        out = (front.mast(f"Panoptic · {name or 'Watchlists'}", "a watchlist" if name else "what the feed follows",
                          "QueryNZ") + watch.page(href("watchlist", l=lid), lid, term=term, found=found))
        about = ((qs.get("about") or [""])[0] or "").strip()[:200] if name else ""
        if about:                                   # a related subject's articles, each opening in the inspector
            from products.board.panoptic import related
            ref = ((qs.get("open") or [""])[0] or "").strip()[:400]
            ref = ref if ref.startswith("news_read:") else ""
            pane = ""
            if ref:
                d = next((x for x in ds if x.key == "news"), None)
                close = f'<a class="close" href="{esc(related.about_href(lid, about, **mkeep))}" title="close">×</a>'
                try:
                    x = d.inspect(conn, ref) if d is not None and d.inspect is not None else None
                    pane = (f'<aside class="pp-insp">{close}'
                            + (inspection(conn, x, "", None) if x is not None else '<p class="po-why">no such article</p>')
                            + '</aside>')
                except Exception as e:
                    pane = f'<aside class="pp-insp">{close}<p class="po-why">the article could not be read: {esc(error_line(e))}</p></aside>'
            try:
                rows = related.articles(conn, watch.watched(list_id=lid), about, today, search=by_search)
                body = related.article_page(lid, name, about, rows, ref, pane, keep=mkeep)
            except Exception as e:
                body = f'<p class="po-why">the articles could not be read: {esc(error_line(e))}</p>'
            switch = subject_match.switch(lambda v: related.about_href(lid, about, match=v), by_search)
            return front.mast(f"Panoptic · {about}", f"news about {name}, the last year", "QueryNZ") + switch + body
        if name and (qs.get("rel") or [""])[0] == "1":      # the related-subjects panel, as the inspector opens
            from products.board.panoptic import related
            close = "/panoptic/watchlist?l=" + urllib.parse.quote(lid)
            try:
                pane = related.panel(lid, name, related.related(conn, watch.watched(list_id=lid), today, search=by_search),
                                     close, keep=mkeep, search=by_search)
            except Exception as e:
                pane = related.panel(lid, name, [], close, why=f"the related subjects could not be read: {error_line(e)}")
            switch = subject_match.switch(lambda v: related.href(lid, match=v), by_search)
            out = f'<div class="pp-split open"><div>{switch}{out}</div>{pane}</div>'
        return out
    today = today or dt.date.today()
    f = asked(qs)
    if not f.get("since"):
        f["since"] = (today - dt.timedelta(days=feed.DAYS)).isoformat()
    since, until = window(f, today)
    only = ((qs.get("w") or [""])[0] or "").strip()[:40]
    lists = watch.lists()
    lid = ((qs.get("l") or [""])[0] or "").strip()[:40]
    lid = lid if any(x["list"] == lid for x in lists) else ""
    readable = [d for d in ds if d.page is None]          # a drawn page (the diaries' grid) has no stories to follow
    asked_types = {t for v in (qs.get("t") or []) for t in v.split(",") if t}
    types = [d.key for d in readable if d.key in asked_types] or [d.key for d in readable]
    partial = len(types) < len(readable)
    keep = {**f, **({"w": only} if only else {}), **({"l": lid} if lid else {}),
            **({"t": ",".join(types)} if partial else {}), **mkeep}
    pick = "".join(f'<option value="{esc(x["list"])}"{" selected" if x["list"] == lid else ""}>{esc(x["name"])}</option>'
                   for x in lists)
    ticks = "".join(f'<label class="tick"><input type="checkbox" name="t" value="{esc(d.key)}"'
                    f'{" checked" if d.key in types else ""}> {esc(d.label)}</label>' for d in readable)
    form = (f'<form class="po-bar feed-bar" method="get" action="{PATH}/feed">'
            f'<label>watchlist<select name="l"><option value="">every watchlist</option>{pick}</select></label>'
            f'<label>since<input type="date" name="since" value="{since.isoformat()}"></label>'
            f'<label>until<input type="date" name="until" value="{until.isoformat()}"></label>'
            + (f'<input type="hidden" name="w" value="{esc(only)}">' if only else "")
            + (f'<input type="hidden" name="match" value="{esc(mkeep["match"])}">' if mkeep else "")
            + f'<fieldset class="types"><legend>types</legend>{ticks}</fieldset>'
            + '<button type="submit">show</button></form>')

    def read(d, a, b):
        return list(d.stories(conn, a, b, {}, feed.PER_DOMAIN))
    drawn = {}                                  # the stories drawn, by their inspector address: the inspector's names

    def draw(h, _):
        drawn[h.story.inspect] = h.story.names
        return feed_line(h, keep)
    from products.board.panoptic import tones
    followed = [i for i in watch.watched(list_id=lid) if not only or i["id"] == only]
    # the tones toward each watched person or organisation over the window (Arthur, 5 December 2026: "a sentiment
    # bar ... in a feed based on the selected display period"): the news tones already read, no new reading
    toned = tones.feed_part(conn, followed, since, until, search=by_search) if followed else ""
    if any(i.get("kind") == "subject" for i in followed):
        toned = subject_match.switch(lambda v: front.query(f"{PATH}/feed", {**keep, "match": v}), by_search) + toned
    try:
        chosen = [d for d in readable if d.key in types]
        # one list, newest first, no lead and no sections (Arthur, 5 December 2026: "I like the list format in the
        # feed but i dont like the lead story ... let's not categorise. let's show all records in order of recency")
        body = feed.page(conn, chosen, watch.watched(list_id=lid), since, until, read, draw, only,
                         list_name=watch.name_of(lid) if lid else "", search=by_search)
    except Exception as e:                      # the feed that cannot be read says so
        body = f'<p class="po-why">the feed could not be read: {esc(error_line(e))}</p>'
    ref = opened(qs)
    d = next((x for x in ds if x.key == ((qs.get("in") or [""])[0] or "")), None)
    if ref and d is not None:
        body = f'<div class="pp-split open"><div>{body}</div>{feed_inspector(d, conn, ref, keep, drawn.get(ref, ()))}</div>'
    return (front.mast("Panoptic · Feed", f"{since:%-d %b} to {until:%-d %b %Y}", "QueryNZ") + form + toned + body
            + '<p class="po-limits">Known limits: Ministers\' diaries are a weekly grid, not stories, and are not followed; a domain is read to its newest 3,000 stories in the window; Hansard and '
              'council minutes are matched on their headlines\' words, not a subject reading; a news article by its '
              'reading only' + (', except a watched subject, found by search over the articles\' own words' if by_search
                                else '') + '.</p>')


def feed_inspector(d: Domain, conn, ref: str, f: dict, names=()) -> str:
    """The inspector beside the feed: the story's own domain's, its close and its Watch buttons back on the feed."""
    from products.board.panoptic import record
    back = front.query(f"{PATH}/feed", {**f, "open": ref, "in": d.key})
    close = f'<a class="close" href="{esc(front.query(f"{PATH}/feed", f))}" title="close">×</a>'
    try:
        x = d.inspect(conn, ref) if d.inspect is not None else None
        if x is None:
            x = record.inspect(conn, ref, lambda r: front.query(f"{PATH}/feed", {**f, "open": r, "in": d.key}))
        x = with_names(x, names)
        x = in_news.add(conn, x, names=news_names(conn, x)) if d.key != "news" else x
        body = inspection(conn, x, dossier_link(ref), lambda r: front.query(f"{PATH}/feed", {**f, "open": r, "in": d.key}),
                          back=back)
    except Exception as e:
        body = f'<p class="po-why">the inspector could not be read: {esc(error_line(e))}</p>'
    return f'<aside class="pp-insp">{close}{body}</aside>'


def render(conn, path: str, qs: dict, today: dt.date = None) -> str:
    """GET /panoptic or /panoptic/<key>: the whole board page."""
    from products.board import assets
    ds, broken = domains()
    key = path[len(PATH):].strip("/")
    key = MOVED.get(key, key)
    d = next((x for x in ds if x.key == key), None)
    if not key:
        inner = row(ds, "-") + index_page(ds, conn, asked(qs), today)
    elif key == "dossier":
        from products.board.panoptic import dossier
        inner = row(ds, key) + dossier.page(conn, qs, today)
    elif key in dict(OWN_PAGES):
        inner = row(ds, key) + own_page(key, ds, conn, qs, today)
    elif key == "products" or key.startswith("products/"):
        from products.board.panoptic import products
        inner = row(ds, key) + products.page(conn, key.partition("/")[2], qs)
    elif key == "graph":                        # the dossier's graph alone, for testing it (graph.py; the JSON: server.py)
        from products.board.panoptic import graph
        inner = row(ds) + front.mast("Panoptic · Graph", "the dossier's graph, alone", "QueryNZ") + graph.page(qs)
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
    return panes.page("", [], [f'<style>{front.CSS}{CSS}{theme.css()}</style><div class="paper civic dense"{dom}>{inner}{ask}</div>{script}'],
                      tab=TAB)
