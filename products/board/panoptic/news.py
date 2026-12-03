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
    stories=stories,
    filters=(Filter("publisher", "Publisher", "choice", _publishers), Filter("desk", "Desk", "choice", _desks),
             Filter("subject", "Subject", "text")),
    limits=("Only articles the news reader has finished are shown, so the newest hours are thin until the read catches "
            "up. Names are the reading's own, not yet linked to the registers, so none opens on the board; a place is "
            "looked for among those names. A name, place or word is looked for among the newest 800 articles of the "
            "window."),
    sections=tuple(d for d, _ in paper.DESKS) + (paper.MORE,),
)
