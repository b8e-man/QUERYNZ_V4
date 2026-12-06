"""Panoptic's feed: every domain's stories that carry a watched entity, role or subject (watch.py), newest first, each
saying why it is there (Arthur, 5 December 2026: "The feed section let's us monitor a feed of items which contain the
watched entities, roles and subjects").

WHAT LETS A STORY IN
  entity   a name of the story is the watched record, or a record the links table joins to it one step (pub.links):
           a confirmed link reads "names X", a near one "near match for X". A news article by its reading's tie to
           the record (pub.news_ties, status tied; a possible tie lets nothing in).
  role     a news article whose reading has the role at that organisation (pub.news_read_items, kind roles: the role's
           words, and the organisation by its tied record or its name); any other story whose headline has the role's
           words and names the organisation (a director appointed at that company).
  subject  a news article whose reading carries the subject (pub.news_subjects, the subject or its words); a Hansard
           section or a council meeting whose headline or summary has every word of it (Hansard and council minutes
           have no subject reading yet: the words are matched, not the subject). With the subject switch on
           (subject_match.py: QV4_SUBJECT_SEARCH, or match=search in the address), a news article by the estate's
           search over its own words, the subject's other words OR-ed, each hit with its snippet; no tag is read.
The window is the bar's (the last 30 days by default); each domain is read up to PER_DOMAIN stories of it.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import re

from products.board import db
from products.board.panoptic.domain import Story
from products.board.panoptic.watch import fold, lane_ref

PER_DOMAIN = 3000
DAYS = 30
WORD_DOMAINS = ("hansard", "councils")


@dataclasses.dataclass
class Hit:
    story: Story
    domain: str
    label: str              # the domain's name
    why: list               # [(the watched item's id, what was found)]


def _words(s: str) -> list:
    return [w for w in re.split(r"[^\w]+", fold(s)) if len(w) > 1]


def has_words(text: str, words: list) -> bool:
    hay = " " + " ".join(_words(text)) + " "
    return bool(words) and all(f" {w}" in hay for w in words)


def expand(conn, refs: list) -> dict:
    """{lane ref: (the watched ref it came from, "confirmed" | "near")}: each watched record itself, and every record
    one link from it."""
    out = {r: (r, "confirmed") for r in refs}
    if not refs:
        return out
    for r in db.rows(conn, "select row_a, row_b, grade from pub.links where grade in ('confirmed', 'near') "
                           "and (row_a = any(%s) or row_b = any(%s))", (refs, refs)):
        for me, other in ((r["row_a"], r["row_b"]), (r["row_b"], r["row_a"])):
            if me in refs and other not in refs:
                was = out.get(other)
                if was is None or (was[1] == "near" and r["grade"] == "confirmed"):
                    out[other] = (me, r["grade"])
    return out


def items_found(conn, ds: list, items: list, since: dt.date, until: dt.date, read=None, search: bool = False,
                notes: list = None) -> list:
    """[Hit] newest first. `read(d, since, until)` gives a domain's stories (the shell's, for a test a fake). `search`:
    a watched subject's news by subject_match (the switch), else by its tags; `notes` gathers what the page says about
    the search (a refused subject, a search that could not be read, none found)."""
    if not items:
        return []
    ents = [i for i in items if i["kind"] == "entity"]
    roles = [i for i in items if i["kind"] == "role"]
    subjects = [i for i in items if i["kind"] == "subject"]
    reach = expand(conn, [i["ref"] for i in ents])
    by_ref = {i["ref"]: i for i in ents}
    hits = {}

    def hit(d, s, item, what):
        h = hits.setdefault((d.key, s.key), Hit(s, d.key, d.label, []))
        if (item["id"], what) not in h.why:
            h.why.append((item["id"], what))

    for d in ds:
        if d.page is not None:                  # a drawn page (the diaries' grid) has no stories to follow
            continue
        try:
            got = read(d, since, until)
        except Exception:                       # noqa: BLE001 — a domain that cannot be read leaves the others standing
            continue
        if d.key == "news":
            if search:
                searched_hits(conn, d, got, subjects, since, until, hit, notes if notes is not None else [])
            news_hits(conn, d, got, ents, reach, by_ref, roles, [] if search else subjects, hit)
        for s in got:
            for n in s.names:
                r = lane_ref(n.ref) if n.ref else ""
                if r in reach:
                    src, grade = reach[r]
                    item = by_ref[src]
                    hit(d, s, item, f"names {item['label']}" if grade == "confirmed"
                        else f"near match for {item['label']}: {n.text}")
            text = f"{s.headline} {s.blurb}"
            for item in roles:
                org_ok = any((item.get("org_ref") and lane_ref(n.ref) == item["org_ref"]) or
                             (not item.get("org_ref") and fold(n.text) == fold(item["org"])) for n in s.names) \
                    or (not item.get("org_ref") and has_words(text, _words(item["org"])))
                if org_ok and has_words(text, _words(item["role"])):
                    hit(d, s, item, f"{item['role']} of {item['org']}")
            if d.key in WORD_DOMAINS:
                for item in subjects:
                    if has_words(text, _words(item["subject"])):
                        hit(d, s, item, f"about {item['subject']} (its words)")
    return sorted(hits.values(), key=lambda h: (h.story.on, h.domain), reverse=True)


def searched_hits(conn, d, got, subjects, since, until, hit, notes: list) -> None:
    """News about each watched subject by the search (subject_match): the hits among the stories read, each said with
    its snippet (the best subject_match.SNIPPETS of them read by key for it)."""
    from products.board.panoptic import subject_match as sm
    story = {s.key: s for s in got}
    for item in subjects:
        try:
            m = sm.match(conn, item, since, until)
        except Exception as e:                  # noqa: BLE001 — said on the page; the rest of the feed stands
            notes.append(f"{item['subject']}: the search could not be read ({type(e).__name__})")
            continue
        if m["refused"]:
            notes.append(f"{item['subject']}: {m['refused']}")
            continue
        if not m["hits"]:
            notes.append(f"{item['subject']}: {sm.EMPTY}")
        elif m["capped"]:
            notes.append(f"{item['subject']}: the best {len(m['hits']):,} articles by the search are followed")
        mine = [h for h in m["hits"] if h.url_key in story]
        try:
            sm.snippets(conn, item, mine)
        except Exception:                       # noqa: BLE001 — a hit without its words still stands
            pass
        for h in mine:
            hit(d, story[h.url_key], item, f"about {item['subject']} (search)" + (f": {h.snippet}" if h.snippet else ""))


def news_hits(conn, d, got, ents, reach, by_ref, roles, subjects, hit) -> None:
    """News by its reading: the tie of a name to a record, the roles, the subjects."""
    keys = [s.key for s in got]
    if not keys:
        return
    story = {s.key: s for s in got}
    if ents:
        for t in db.rows(conn, "select url_key, entity_id from pub.news_ties where status = 'tied' and "
                               "url_key = any(%s) and entity_id = any(%s)", (keys, list(reach))):
            src, grade = reach[t["entity_id"]]
            item = by_ref[src]
            hit(d, story[t["url_key"]], item, f"names {item['label']}" if grade == "confirmed"
                else f"near match for {item['label']}")
    for item in subjects:
        words = _words(item["subject"])
        for r in db.rows(conn, "select url_key, subject from pub.news_subjects where url_key = any(%s) and "
                               "lower(subject) like %s", (keys, "%" + "%".join(words) + "%")):
            if has_words(r["subject"], words):
                hit(d, story[r["url_key"]], item, f"about {item['subject']}")
    if roles:
        rows = db.rows(conn, "select i.url_key, i.item, t.entity_id from pub.news_read_items i left join pub.news_ties t "
                             "on t.url_key = i.url_key and t.entity = i.item->>'of' and t.status = 'tied' "
                             "where i.kind = 'roles' and i.kept and i.url_key = any(%s)", (keys,))
        names = {}
        for e in db.rows(conn, "select url_key, entity, name from pub.news_entities where url_key = any(%s)", (keys,)):
            names[(e["url_key"], e["entity"])] = e["name"]
        for r in rows:
            x = r["item"] or {}
            for item in roles:
                if not has_words(x.get("role") or "", _words(item["role"])):
                    continue
                org = names.get((r["url_key"], x.get("of")), x.get("of") or "")
                if (item.get("org_ref") and r["entity_id"] == item["org_ref"]) or \
                        (not item.get("org_ref") and fold(org) == fold(item["org"])):
                    hit(d, story[r["url_key"]], item, f"{item['role']} of {item['org']}")


def page(conn, ds: list, items: list, since: dt.date, until: dt.date, read, line, only: str = "",
         list_name: str = "", search: bool = False) -> str:
    """The feed's list: a line a story, its domain and why beneath; `only` one watched item's id; `list_name` the
    watchlist the items came from ("" for every watchlist); `ds` the types chosen."""
    from products.board.panes import esc
    if not items:
        return (f'<p class="why">Nothing is on {esc(list_name)} yet.</p>' if list_name else
                '<p class="why">Nothing is watched yet. Open a story, and in the inspector press Watch beside a person, '
                'an organisation, a role or a subject.</p>')
    if not ds:
        return '<p class="why">No type is chosen.</p>'
    chosen = [i for i in items if not only or i["id"] == only]
    notes = []
    hits = items_found(conn, ds, chosen, since, until, read, search=search, notes=notes)
    label = {i["id"]: i["label"] for i in items}
    head = (f'<p class="pp-filter">Following {esc(label.get(only, "an item no longer watched"))} only. '
            f'<a href="/panoptic/feed">Follow everything watched</a></p>') if only else ""
    head += "".join(f'<p class="po-why">{esc(n)}</p>' for n in notes)
    if not hits:
        return head + f'<p class="why">No story from {since:%-d %b} to {until:%-d %b %Y} carries what is watched.</p>'
    lines = []
    for h in hits:
        why = "; ".join(w for _, w in h.why)
        lines.append(line(h, f"{h.label} · {why}"))
    return (head + f'<section class="pp-sec"><h2><span>Newest first</span><span class="n">{len(hits)}</span></h2>'
            f'<ul class="pp-lines">{"".join(lines)}</ul></section>')
