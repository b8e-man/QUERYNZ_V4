"""Panoptic's news domain: the paper tab's stories (paper.stories, the read news, `pub.news_read`) on the shell's
contract. The paper's own conversion (paper.to_story) makes each story, so the two tabs show one story one way."""
from __future__ import annotations

from products.board import paper
from products.board.panoptic.domain import Domain, Filter, LIMIT


def _publishers(conn) -> list:
    cur = conn.execute("SELECT host, count(*) FROM pub.news_read WHERE outcome IN ('read', 'replayed') AND title IS NOT NULL "
                       "AND published_at > now() - interval '90 days' GROUP BY host ORDER BY 2 DESC, 1 LIMIT 80")
    return [(h, f"{h} ({n})") for h, n in cur.fetchall() if h]


def _desks(conn) -> list:
    return [(d, d) for d, _ in paper.DESKS] + [(paper.MORE, paper.MORE)]


def stories(conn, since, until, f: dict, limit: int = LIMIT, store=None) -> list:
    """The read articles published in the window, narrowed by publisher, desk and subject as the paper narrows, and by
    the shell's name, place and word: a name or place among the names the reading gave, a word in the headline or
    opening. A narrowing the database cannot do is done among the newest paper.WINDOW of the window."""
    a = {"desk": f.get("desk", ""), "site": (f.get("publisher") or "").lower(), "name": "", "subject": f.get("subject", "")}
    name, place, word = ((f.get(k) or "").strip().lower() for k in ("name", "place", "q"))
    rows = paper.stories(conn, store, a, since=since, until=until,
                         limit=paper.WINDOW if (name or place or word) else limit)
    if name:
        rows = [r for r in rows if any(name in n.lower() for n in r["names"])]
    if place:
        rows = [r for r in rows if any(place in n.lower() for n in r["names"])]
    if word:
        rows = [r for r in rows if word in f'{r["title"]} {r.get("opening") or ""}'.lower()]
    return [paper.to_story(r) for r in rows[:limit]]


DOMAIN = Domain(
    key="news", label="News", date_column="pub.news_read.published_at (the publisher's own date)",
    stories=stories, inspect=lambda conn, ref: inspect(conn, ref),
    filters=(Filter("publisher", "Publisher", "choice", _publishers), Filter("desk", "Desk", "choice", _desks),
             Filter("subject", "Subject", "text")),
    limits=("Only articles the news reader has finished are shown, so the newest hours are thin until the read catches "
            "up. Names are the reading's own; in an article's inspector a name the news lane tied to a register opens "
            "that register's row, the rest are plain text. A place is looked for among those names. A name, place or word is looked for among the newest 800 articles of the "
            "window."),
    sections=tuple(d for d, _ in paper.DESKS) + (paper.MORE,),
)


def inspect(conn, ref: str):
    """An article whole, as the news reader read it (Arthur, 4 December 2026: "an inspector ... that has all the data we
    have about the record/document"): the names it found with their kind, mentions and ties to the registers (a tie
    opens the register's row), the quotes by speaker, the roles, the tones, the subjects, the text as captured, and how
    it was read. `ref` is `news_read:<url_key>`."""
    from products.board import db
    from products.board.panoptic.domain import Inspection, Line
    from products.board.panoptic.record import plain
    view, _, key = ref.partition(":")
    if view != "news_read":
        return None
    got = db.rows(conn, "select * from pub.news_read where url_key = %s", (key,))
    if not got:
        return Inspection(title=ref, why="no article with this key in pub.news_read: it has moved or been withdrawn")
    a = got[0]
    ents = db.rows(conn, "select entity, name, kind, mentions, in_headline, quoted, in_role, office from pub.news_entities "
                         "where url_key = %s order by mentions desc nulls last, entity", (key,))
    ties = {}
    for t in db.rows(conn, "select entity, entity_id, status, candidates, rule from pub.news_ties where url_key = %s", (key,)):
        ties.setdefault(t["entity"], []).append(t)
    who = {e["entity"]: e["name"] for e in ents}
    items = db.rows(conn, "select kind, n, item, kept, rule from pub.news_read_items where url_key = %s order by kind, n", (key,))
    subjects = db.rows(conn, "select subject, said, broad from pub.news_subjects where url_key = %s order by broad desc, subject", (key,))
    text = db.rows(conn, "select text from pub.news_read_text where url_key = %s limit 1", (key,))
    sections = []
    if a.get("opening"):
        sections.append(("Opening", (Line(a["opening"]),)))
    lines = []
    for e in ents:
        flags = [x for x, on in (("in the headline", e["in_headline"]), ("quoted", e["quoted"]), ("in a role", e["in_role"]),
                                 ("an office", e.get("office"))) if on]
        tie = [t for t in ties.get(e["entity"], []) if t["status"] == "tied"]
        possible = [t for t in ties.get(e["entity"], []) if t["status"] == "possible"]
        note = " · ".join([e["kind"] or "", f"{e['mentions']} mentions" if e.get("mentions") else ""] + flags
                          + ([f"{len(possible)} possible register matches"] if possible and not tie else []))
        lines.append(Line(e["name"], note.strip(" ·"), ref=tie[0]["entity_id"] if tie else "",
                          kind="organisation" if (e.get("kind") or "").startswith("org") else "person"))
    sections.append(("Named in the article", tuple(lines) or (Line("no name read"),)))
    by: dict = {}
    for i in items:
        by.setdefault(i["kind"], []).append(i)
    q = []
    for i in by.get("quotes", []):
        x = i["item"] or {}
        speaker = who.get(x.get("speaker")) or x.get("speaker_as_printed") or "unnamed"
        about = ", ".join(who.get(e, e) for e in x.get("about") or [])
        q.append(Line(f"{speaker}: “{x.get('text', '')}”", " · ".join(y for y in (
            x.get("form"), x.get("channel"), f"about {about}" if about else "", "" if i["kept"] else "not kept: " + (i["rule"] or "")) if y)))
    sections.append(("Quotes", tuple(q) or (Line("none read"),)))
    roles = []
    for i in by.get("roles", []):
        x = i["item"] or {}
        org = who.get(x.get("of"), x.get("of")) if x.get("of") else ""
        org_tie = [t["entity_id"] for t in ties.get(x.get("of"), []) if t["status"] == "tied"]
        roles.append(Line(f"{who.get(x.get('who'), x.get('who'))}: {x.get('role') or ''}" + (f" of {org}" if org else ""),
                          " · ".join(y for y in (x.get("tense"), "" if i["kept"] else "not kept: " + (i["rule"] or "")) if y),
                          watch=("role", x.get("role") or "", org or "", org_tie[0] if org_tie else "")))
    if roles:
        sections.append(("Roles", tuple(roles)))
    tones = []
    for i in by.get("sentiment", []):
        x = i["item"] or {}
        tones.append(Line(f"{who.get(x.get('from'), x.get('from') or 'the article')} toward {who.get(x.get('toward'), x.get('toward'))}: "
                          f"{x.get('value')}", x.get("evidence") or ""))
    if tones:
        sections.append(("Tones", tuple(tones)))
    if subjects:
        sections.append(("Subjects", tuple(Line(s["said"] or s["subject"], "broad" if s["broad"] else "",
                                                watch=("subject", s["subject"])) for s in subjects)))
    if text and text[0]["text"]:
        sections.append(("The text, as captured", tuple(Line(p.strip()) for p in text[0]["text"].split("\n") if p.strip())))
    links = ((f"the article ({a['host']})", a["url"]),) + (
        (("the captured page", f"/doc/{a['capture_sha256']}"),) if a.get("capture_sha256") else ())
    when = " · ".join(x for x in (a.get("author") or "", plain(a.get("published_at")), a.get("host") or "") if x)
    return Inspection(title=a.get("title") or key, when=when, links=links, sections=tuple(sections))
