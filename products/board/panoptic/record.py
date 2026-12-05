"""The inspector for any record or document a Panoptic story opens (Arthur, 4 December 2026: "for panoptic when we look
at any record/document we want an inspector to open that has all the data we have about the record/document").

A story's `inspect` is the board row it stands on (`view:key`, a catalogued view). Where its domain has no inspector of
its own (courts has: the judgment's contents by role), this one shows the row whole, as the published view holds it:

  - every catalogued field, under its label, then every other column the view publishes, under its column name;
  - each long text whole, a line a paragraph (a withheld text says so);
  - the dates as filed, and the source's own address as a link;
  - the row it belongs to (its parent) and every row of the same register beneath it (the view's joins), each opening
    in this inspector;
  - the captured document: the board's copy and every name the store has seen it under;
  - its links to other registers by grade, each opening the other row in this inspector where the board can place it.

A suppressed row (hard limit 16) shows its catalogued fields only, its name columns as "[name suppressed]"; no other
column of it is shown, so no uncatalogued column can carry the name through.
"""
from __future__ import annotations

import datetime as dt
import decimal
from typing import Callable

from products.board.panoptic.domain import Inspection, Line

#: columns that are the row's machinery, not its data: never shown (Arthur, 5 December 2026: no "How it was read")
MACHINERY = ("key", "reader", "model", "model_reader", "profile", "profile_version", "loaded_at", "read_from", "place",
             "rule", "reading_key", "gates", "seconds")
#: rows beneath a row, per join, and links per grade, at most
CHILD_ROWS = 200
LINK_ROWS = 60
#: links_view.links_of reads this many links of a row at most
LINKS_READ = 500


def plain(value) -> str:
    """One value as text: a date in words, a list joined, a number as written; "" for none."""
    if value is None or value == "":
        return ""
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, dt.datetime):
        return value.strftime("%-d %B %Y %H:%M")
    if isinstance(value, dt.date):
        return value.strftime("%-d %B %Y")
    if isinstance(value, decimal.Decimal):
        return f"{value:,}"
    if isinstance(value, (list, tuple)):
        return "; ".join(plain(x) for x in value if plain(x))
    if isinstance(value, dict):
        return "; ".join(f"{k}: {plain(x)}" for k, x in value.items() if plain(x))
    return str(value)


def _paragraphs(text: str) -> tuple:
    parts = [p.strip() for p in str(text).replace("\r\n", "\n").split("\n\n")]
    return tuple(Line(p) for p in parts if p)


def inspect(conn, ref: str, open_href: Callable[[str], str]) -> Inspection:
    """The row `ref` (`view:key`) whole; `open_href(view:key)` is the address that opens another row in this inspector."""
    from products.board import catalogue as cat, db, links_view, panes, search
    from products.board.panoptic import centre_of
    view, _, key = (ref or "").partition(":")
    v = cat.BY_NAME.get(view)
    if v is None or not key:
        return Inspection(title=ref or "", why="not a published view's row: nothing to inspect")
    r = search.row(conn, view, key)
    if r is None:
        return Inspection(title=ref, why=f"no row with this key in pub.{view}: it has moved or been withdrawn")
    hidden = panes.is_suppressed(v, r)
    title = panes.title_of(v, r)
    if panes.is_withdrawn(v, r):
        title += f" ({panes.WITHDRAWN})"
    when = " · ".join(x for x in (f"{label} {plain(r.get(c))}" for label, c in v.dates if plain(r.get(c)))
                      if x) or ""
    links = tuple((f"the source's own copy ({c})", str(r[c])) for c in v.urls if r.get(c) and not hidden)
    if r.get("document"):
        links = (("the captured document", f"/doc/{r['document']}"),) + links
    sections = []
    if hidden:
        sections.append(("Suppressed", (Line(f"{panes.SUPPRESSED}: the row and its figures stay (hard limit 16); only "
                                              "its catalogued fields are shown"),)))
    says = panes.says_of(v, r)
    if v.note or says:
        sections.append(("What this row is", tuple(Line(x) for x in ([v.note] if v.note else []) + says)))

    def note(c):
        return "; ".join(words for col, flag, words in v.flags if col == c and r.get(flag))

    shown_cols = set()
    fields = []
    for label, c in v.fields:
        if c in r:
            shown_cols.add(c)
            fields.append(Line(f"{label}: {plain(panes.shown(v, r, c)) or panes.NOT_STATED}", note(c)))
    if fields:
        sections.append(("Fields", tuple(fields)))
    for label, c, empty in v.text:
        shown_cols.add(c)
        x = panes.shown(v, r, c)
        sections.append((label + (f" ({note(c)})" if note(c) else ""), _paragraphs(x) if plain(x) else (Line(empty),)))
    shown_cols |= {c for _, c in v.dates} | set(v.urls) | {"document", "total"}
    if not hidden:
        rest = [Line(f"{c}: {plain(r[c])}") for c in r if c not in shown_cols and c not in MACHINERY and plain(r[c])]
        if rest:
            sections.append(("Everything else the view holds", tuple(rest)))
    if v.parent:
        label, pview, col = v.parent
        prow = search.row(conn, pview, str(r[col])) if r.get(col) not in (None, "") else None
        pv = cat.BY_NAME.get(pview)
        sections.append((label, (Line(panes.title_of(pv, prow), href=open_href(f"{pview}:{prow['key']}")),) if prow
                         else (Line("not held: the row it points at is not in the published view"),)))
    for j, total, rows in search.children(conn, v, r, CHILD_ROWS):
        cv = cat.BY_NAME[j.view]
        lines = tuple(Line(panes.title_of(cv, c), href=open_href(f"{cv.name}:{c['key']}")) for c in rows)
        if total > len(rows):
            lines += (Line(f"and {total - len(rows):,} more on the board"),)
        if lines:                               # an empty list is left out: the inspector shows what is held
            sections.append((j.label, lines))
    joined = {(j.view, j.column) for j in v.joins}
    for cv in cat.VIEWS:                        # the rows that name this one as their parent and no join lists
        if not cv.parent or cv.parent[1] != v.name or (cv.name, cv.parent[2]) in joined:
            continue
        col = cv.parent[2]
        rows = db.rows(conn, f"select *, {cv.key_col} as key, count(*) over () as total from pub.{cv.name} "
                             f"where {col} = %s order by {cv.key_col} limit %s", (str(r["key"]), CHILD_ROWS))
        total = int(rows[0]["total"]) if rows else 0
        lines = tuple(Line(panes.title_of(cv, c), href=open_href(f"{cv.name}:{c['key']}")) for c in rows)
        if total > len(rows):
            lines += (Line(f"and {total - len(rows):,} more on the board"),)
        if lines:
            sections.append((f"{cv.name.replace('_', ' ')} under it", lines))
    if not hidden:
        got = links_view.links_of(conn, links_view.ref(v, r["key"]))
        if not got["built"]:
            sections.append(("Links to other registers", (Line(got["why"]),)))
        if got["confirmed"]:                    # a count and the dossier, not the list (Arthur, 5 December 2026)
            from products.board.panoptic import dossier_href
            n = len(got["confirmed"])
            if n >= LINKS_READ:                 # links_of reads 500 at most: past it, counted by the two indexes
                me = links_view.ref(v, r["key"])
                n = sum(int(x["n"]) for x in db.rows(
                    conn, "select count(*) as n from pub.links where grade = 'confirmed' and row_a = %s union all "
                          "select count(*) from pub.links where grade = 'confirmed' and row_b = %s and row_a <> %s",
                    (me, me, me))) or n
            sections.append(("Confirmed links to other registers",
                             (Line(f"{n:,} confirmed link{'s' if n != 1 else ''}: open the dossier",
                                   "everything the estate holds on this entity, on one page",
                                   href=dossier_href(f"{v.name}:{r['key']}")),)))
        for grade, heading in (("related", "Related rows"), ("near", "Near links (not confirmed)")):
            ls = got[grade]
            if not ls:
                continue
            lines = []
            for l in ls[:LINK_ROWS]:
                centre = centre_of(conn, l["other"])
                lines.append(Line(l["other"], f"{l['register']} · {l['rule']}" + (f" · {l['relation']}" if l.get("relation") else ""),
                                  href=open_href(centre) if centre and not centre.startswith("entity:") else ""))
            if len(ls) > LINK_ROWS:
                lines.append(Line(f"and {len(ls) - LINK_ROWS} more on the board"))
            sections.append((heading, tuple(lines)))
    return Inspection(title=title, when=when, links=links, sections=tuple(sections))
