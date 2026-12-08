"""Panoptic's contract between the shell and its domains (docs/research/panoptic-plan-2026-12-04.md).

A DOMAIN is one module in this package (courts.py, gazette.py, ...) exporting `DOMAIN = Domain(...)`. The shell
(`__init__.py`) lists them in `ORDER`, draws the domain row, the filter bar and the front page, and never knows how a
domain finds its stories. A domain never draws HTML: it returns `Story` rows and declares its filters.

Rules every domain keeps (the product rules, docs/plan/design.md §4):
- It reads published views only (`pub.*`), through the board's read-only connection, with a statement timeout.
- Every story links to its document (`source`); a blank is "none found" or "not held", never silent.
- No home address and no suppressed name in any field: a column the lane flags as address-shaped or suppressed is
  never put in `headline`, `blurb` or `names`.
- Ordering is the shell's: newest first, the lead by `connections`; never by fame (prominence never scores).
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from typing import Callable


@dataclass(frozen=True)
class Name:
    """A person, organisation or place a story names; `ref` is the row the board opens, `view:key` (the shell links
    it as `/?q=<text>&d=<ref>`, panes.dossier_href), or ""."""
    text: str
    kind: str = ""          # person | organisation | place
    ref: str = ""


@dataclass(frozen=True)
class Story:
    key: str                 # unique within the domain, stable across loads (the row's key)
    on: dt.date              # the story's date: the one the domain's `date_column` holds
    headline: str
    blurb: str = ""          # two lines at most
    section: str = ""        # the front page's section heading within the domain ("High Court", "Liquidations")
    names: tuple = ()        # Name, at most eight
    source: str = ""         # the document link: the board's document route or the publisher's address
    source_label: str = ""   # what the link is ("judgment PDF", "Gazette notice 2026-ln1234")
    connections: int = 0     # how many confirmed links its names have to other registers; the lead is the highest
    picture: str = ""        # an image address, news only
    tags: tuple = ()         # (filter key, value) pairs: what a click on a tag filters by
    inspect: str = ""        # the board row (`view:key`) the headline opens in the inspector beside the page; "" opens
    #                          `source` (Arthur, 4 December 2026: "clicking a court case ... should open an inspector")


@dataclass(frozen=True)
class Line:
    """One line of an inspector section: `text`, a `note` beside it, an address it opens (`href`) or a board row its
    text opens (`ref`, resolved as a Name's). `watch` is what its Watch button adds to the watchlist (watch.py):
    ("role", role, organisation, organisation's record) or ("subject", subject); a line with a `ref` and no `watch` is
    watched as the person or organisation that record is, unless `watch` is ("none",)."""
    text: str
    note: str = ""
    href: str = ""
    ref: str = ""
    watch: tuple = ()
    kind: str = ""          # person | organisation: a name with no record of its own still opens, as a board search for
    #                         it (Arthur, 8 December 2026: "all entities in all inspectors are clickable")


@dataclass(frozen=True)
class Inspection:
    """What the inspector beside the page shows for one story: the document's own contents, not its dossier (Arthur,
    4 December 2026: "court cases are both entities and documents ... subjects, mentions, quotes, and other things
    contained in documents ... are what should show in the inspector"). `links` [(label, href)]; `sections`
    [(heading, (Line, ...))], in order; `why` a refusal in one line (a row not found, a name suppressed)."""
    title: str
    when: str = ""
    links: tuple = ()
    sections: tuple = ()
    why: str = ""
    on: object = None       # the record's own date (datetime.date), where it has one: In the news searches around it


@dataclass(frozen=True)
class Filter:
    key: str                 # the query-string key
    label: str
    kind: str = "choice"     # choice | text | date
    choices: Callable | None = None   # (conn) -> list[(value, label)], for kind choice


@dataclass(frozen=True)
class Domain:
    key: str                 # url key: /panoptic/<key>
    label: str
    date_column: str         # documented, for the known-limits line: which date a story is placed by
    stories: Callable        # (conn, since: date, until: date, f: dict[str, str], limit: int) -> list[Story]
    filters: tuple = ()      # Filter, the domain's own; the shell adds the window and the COMMON ones in `common`
    limits: str = ""         # one paragraph: what this domain cannot see (its known-limits line)
    sections: tuple = ()     # the section order on the front page; others after, alphabetically
    empty: Callable | None = None   # (conn, since, until, f) -> str: what an empty window says (e.g. "the newest
    #                                 release covers to 31 August 2026"); None: the shell's default line
    common: tuple = ("name", "place", "q")   # the COMMON filters this domain applies; the shell shows only these
    inspect: Callable | None = None   # (conn, story.inspect) -> Inspection: the inspector's contents; None: the
    #                                   board's dossier of the row
    lead: bool = True        # False: no lead story; every story sits in its section
    ordered: bool = False    # True: sections, and the stories in each, in the order `stories` returns them (Hansard's
    #                          sitting days, newest first, each day in the House's own order); `sections` then unused
    tabs: tuple = ()         # (key, label, Domain): tabs under this domain's tile, each its own stories, sections, filters
    #                          and inspector, on this domain's address with `tab=<key>`; the first tab, unnamed, is this
    #                          domain itself, labelled `tab_label` (Arthur, 5 December 2026: companies' Gazette tab)
    tab_label: str = ""
    group: bool = True       # stories of a section about one organisation fold into one line (companies, councils);
    #                          False where a shared party is not a subject (courts: the Crown is a party to every case)
    default_window: Callable | None = None   # (conn, today) -> (since, until): the window when none is asked (a
    #                          diary's newest released months, not the last week); None: the last DAYS to today
    page: Callable | None = None   # (conn, since, until, f, open_href) -> html: a page that is not stories (the
    #                          diaries' grid of ministers by week); None: the stories, arranged
    dated: bool = True       # False: no date window, no since/until in the bar, the newest records whatever their date
    #                          (Arthur, 7 December 2026, of Land: "remove the date selection and dont apply any date
    #                          filtering to records")
    home: str = ""           # the tab whose stories the Panoptic home lists for this domain, when this domain's own
    #                          are not stories (Arthur, 7 December 2026: the diaries' newest five entries, not the grid)
    columns: bool = False    # True: the sections side by side, one column each, every one of `sections` drawn (Arthur,
    #                          4 December 2026: councils as a column of agendas and a column of minutes)


#: the filters the shell gives every domain; a domain's `stories` receives them in `f` and applies those it can
COMMON = (Filter("name", "Person or organisation", "text"), Filter("place", "Place", "text"),
          Filter("q", "Word", "text"))

#: the window the front page opens on, and the most stories a domain returns for one page
DAYS, LIMIT = 7, 120


def window(f: dict, today: dt.date | None = None) -> tuple[dt.date, dt.date]:
    """The edition: `until` (default today) and `since` (default until less DAYS), from ?since=&until= (ISO dates)."""
    today = today or dt.date.today()

    def day(x, d):
        try:
            return dt.date.fromisoformat((x or "").strip()) if x else d
        except ValueError:
            return d
    until = day(f.get("until"), today)
    since = day(f.get("since"), until - dt.timedelta(days=DAYS))
    return (since, until) if since <= until else (until, since)
