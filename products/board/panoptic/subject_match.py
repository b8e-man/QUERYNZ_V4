"""One matcher for a watched subject (track S4, 6 December 2026; card one-topic-goes-by-many-subject-names): the news
articles about it found by the estate's search (support.search.query.search), not by the reader's subject tags.

WHY. The three places that found a watched subject's articles (the feed, the subject tone bars, the related-subjects
panel and its article page) each matched the subject's words inside one of the reader's tags. One topic goes by many
tag names, so most articles were missed (tag recall 34% for mussel farming). The search reads the articles' own words.

WHAT IS ASKED. The subject's name is the question (web-search syntax: every word, a "quoted phrase", or, -not); the
other words Arthur adds to the watch (`also`, watch.py) are OR-ed with it. News only, the record's own date in the
window, current documents only. Two legs: words always; meaning only when an embedding of the question is to hand
(EMBED, below) and the store holds vectors. No model is called here: EMBED is None until the embedding step exists
(S3, on Arthur's word), and the matcher is words alone until then.

THE SWITCH. `QV4_SUBJECT_SEARCH` (environment, default off: the tag matchers stand) turns it on for the whole board;
`match=search` or `match=tags` in a page's address overrides it for that page, so the two can be compared side by
side. It becomes the default once the judged sets (S5) have measured recall and precision.

What a hit shows: its citation (lane, item_key = the article's url_key, sha256, reading_key, the passage n, page,
char_start, char_end) and a snippet of the cited passage (support.search.snippet.window, every address shape withheld:
hard limit 15), the text read by key from pub.news_read_text for the hits drawn only. A suppressed name was withheld by
the lane before the text was indexed (hard limit 16)."""
from __future__ import annotations

import dataclasses
import datetime as dt
import os
import re

from products.board import db
from support.search import query as sq
from support.search import snippet

ENV = "QV4_SUBJECT_SEARCH"
LANES = ("news",)
MOST = 500                      # articles a subject is asked for in one window; more is said, never hidden
SNIPPETS = 100                  # snippets read by key for one subject's hits: the ones drawn
ALSO_MOST, ALSO_LEN = 20, 100

#: the embedding hook: a callable (text) -> (vector, model_id) or None, made on the processor. None until the
#: embedding step (S3) runs on Arthur's word; set by whoever wires the processor's embedder. Never a cloud model.
EMBED = None


def on(qs: dict = None) -> bool:
    """Whether a watched subject is matched by search: the page's `match=` first, else the environment, else off."""
    asked = ((qs or {}).get("match") or [""])[0].strip().lower()
    if asked in ("search", "tags"):
        return asked == "search"
    return (os.environ.get(ENV) or "").strip().lower() in ("1", "on", "true", "yes", "search")


def also_words(text) -> list:
    """The other words of a watch, from what Arthur typed (a comma or a new line between them), or a list as stored:
    each folded to one space, at most ALSO_MOST of ALSO_LEN characters, none twice. An address-shaped one is refused
    (hard limit 15: the search never finds who lives at an address)."""
    parts = text if isinstance(text, (list, tuple)) else re.split(r"[,\n;]+", text or "")
    out = []
    for p in parts:
        p = " ".join(str(p or "").split())[:ALSO_LEN]
        if not p:
            continue
        if snippet.address_shaped(p):
            raise ValueError("an address-shaped word is not searched (hard limit 15); nothing was saved")
        if p.lower() not in {x.lower() for x in out}:
            out.append(p)
    return out[:ALSO_MOST]


@dataclasses.dataclass
class Match:
    url_key: str                    # the hit's item_key: the news lane's key
    on: dt.date | None              # the record's own date
    cite: dict                      # lane, item_key, sha256, reading_key, n, page, char_start, char_end
    score: float
    ranks: dict                     # leg -> rank
    snippet: str = ""


def subject_of(item: dict) -> str:
    return " ".join((item.get("subject") or item.get("label") or "").split())


def query_of(item: dict, since: dt.date = None, until: dt.date = None, most: int = MOST) -> sq.Query:
    """The watched subject as a search: its name, its other words OR-ed, news only, `since` to `until` inclusive."""
    subject = subject_of(item)
    try:
        also = tuple(also_words(item.get("also") or ()))
    except ValueError:              # a stored word that is address-shaped is passed over, never searched
        also = tuple(w for w in item.get("also") or () if not snippet.address_shaped(str(w)))
    vector = model_id = None
    if EMBED is not None:
        got = EMBED(" ".join((subject, *also)))
        if got:
            vector, model_id = got
    return sq.Query(subject, also=also, lanes=LANES, date_from=since, date_to=until, vector=vector,
                    model_id=model_id, limit=most, per_leg=max(sq.PER_LEG, most * 4))


def match(conn, item: dict, since: dt.date = None, until: dt.date = None, most: int = MOST,
          schema: str = "search") -> dict:
    """{"hits": [Match] best first, "legs": the legs run, "refused": why or None, "capped": bool}: the news articles
    about a watched subject, `since` to `until` inclusive (None: no bound). No snippet yet: snippets() reads them."""
    q = query_of(item, since, until, most)
    got = sq.search(conn, q, schema)
    hits = [Match(h["item_key"], h["doc_date"],
                  {k: h[k] for k in ("lane", "item_key", "sha256", "reading_key", "n", "page", "char_start", "char_end")},
                  h["score"], h["ranks"]) for h in got["hits"]]
    return {"hits": hits, "legs": got["legs"], "refused": got["refused"], "capped": len(hits) >= most}


def asked_words(item: dict) -> str:
    """The words a snippet is centred on: the subject's and its other words'."""
    return " ".join((subject_of(item), *(item.get("also") or ())))


def texts(conn, keys: list) -> dict:
    """{url_key: text} for the hits drawn, by key (never a scan): pub.news_read_text, the news lane's search view."""
    if not keys:
        return {}
    return {r["url_key"]: r["text"] for r in db.rows(conn, "select url_key, text from pub.news_read_text "
                                                           "where url_key = any(%s)", (list(keys),))}


def snippets(conn, item: dict, hits: list, most: int = SNIPPETS, read=None) -> list:
    """The hits, each of the first `most` given its snippet: the cited passage's window around the first asked word,
    every address shape withheld. `read(conn, keys)` gives the texts (texts(), or a test's)."""
    shown = hits[:most]
    text = (read or texts)(conn, [h.url_key for h in shown if h.cite.get("char_start") is not None])
    words = asked_words(item)
    for h in shown:
        t = text.get(h.url_key)
        if t is not None and h.cite.get("char_start") is not None:
            h.snippet = snippet.window(t, h.cite["char_start"], h.cite["char_end"], words)
    return hits


#: said wherever search finds nothing for a watched subject: the store is support.search's alone to read (the import
#: fence), so the board cannot ask whether it is empty; the backfill fills it lane by lane, news first (S6)
EMPTY = ("search found no article in this window. The search store is filled by its backfill, news first; until "
         "that has run it finds nothing")


def keys_of(conn, items: list, since: dt.date = None, until: dt.date = None, most: int = MOST) -> dict:
    """{item id: [url_key, ...] best first} for the watched subjects among `items`."""
    return {i["id"]: [h.url_key for h in match(conn, i, since, until, most)["hits"]]
            for i in items if i.get("kind") == "subject" and subject_of(i)}


def switch(href_of, now_on: bool) -> str:
    """The compare control: which matcher this page used, and a link to the other (href_of(value) builds the page's
    address with match=value)."""
    from products.board.panes import esc
    say = "search (the articles' own words" + (" and meaning" if EMBED is not None else "") + ")" if now_on \
        else "the reader's subject tags"
    other, other_say = ("tags", "the subject tags") if now_on else ("search", "search")
    return (f'<p class="pp-filter sm-switch">Watched subjects matched by {esc(say)}. '
            f'<a href="{esc(href_of(other))}">Compare: match by {esc(other_say)}</a></p>')
