"""In the news: the news articles that name a record's people and organisations, in every Panoptic inspector and
dossier (Arthur, 8 December 2026: "let's use the in the news section for all inspectors/dossiers"; first built for
GETS's suppliers the same day).

How an article is found and kept. Each name is asked of the estate's search (support.search, news only; around the
record's own date when it has one: a year before to two after); a hit is kept only where the article's text holds the
name whole. An organisation's name may stand alone. A person's may not: most people the news names are not the
register people who share their name (measured 8 December 2026, cards/a-subject-register-the-news-reader-chooses-from
.md), so a person's article is kept only where it also names another of the record's things (their company, the other
party, the agency): a corroborator, said on the line. And where the record names two things or more, every article
must name two of them (an agency alone found a Tennessee prison story for a Corrections tender). At most EACH a name,
MOST in all; the search's own order within that. A suppressed name is never searched (the news lane withheld it before
the text was indexed; hard limit 16), and the lines carry titles only, never a text.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import re
import time

from products.board.panoptic.domain import Inspection, Line

HEADING = "In the news"
BEFORE, AFTER = 365, 730
ASK, EACH, MOST, NAMES = 10, 3, 10, 4
MIN_NAME = 6
_BRACKET = re.compile(r"\((?:[^)]*)\)")
_ENDING = re.compile(r"[\s,]+(limited|ltd|incorporated|inc|trust board|co-operative|cooperative|company|nz)\.?$", re.I)
#: a name's search hits, kept an hour in this board's memory (an agency recurs across its notices): keys only, no text
_CACHE: dict = {}
CACHE_SECONDS, CACHE_MOST = 3600, 2000
_SUPPRESSED = re.compile(r"suppress|name not published|withheld", re.I)


def core(name: str) -> str:
    """An organisation's name as the news writes it: no bracketed year, no legal ending ("JONES & COOPER (1995) LIMITED"
    → "JONES & COOPER")."""
    n = " ".join(_BRACKET.sub(" ", name or "").replace(" ,", ",").split()).strip(" ,&-")
    while True:                         # only a trailing ending: "FONTERRA CO-OPERATIVE GROUP" keeps its middle (11 Dec 2026)
        m = _ENDING.search(n)
        if not m or m.start() == 0:
            return n
        n = n[:m.start()].strip(" ,&-")


def person_form(name: str) -> str:
    """A person's name as the news writes it: first and family name ("COOPER, Peter John" → "Peter COOPER")."""
    name = " ".join((name or "").split())
    if "," in name:
        family, _, given = name.partition(",")
        words = given.split()
        return f"{words[0]} {family.strip()}" if words else family.strip()
    words = name.split()
    return f"{words[0]} {words[-1]}" if len(words) >= 2 else ""


def _whole(s: str):
    return re.compile(r"(?<!\w)" + re.escape(s) + r"(?!\w)", re.I)


def find(conn, names: list, around: dt.date = None, search=None, read=None, also: tuple = ()) -> tuple:
    """([Line], why none). `names` [(name, kind)] (kind person | organisation): each one searched in turn, the others
    its corroborators; `also` more corroborators that are not searched themselves (a person's companies on their
    dossier)."""
    asked = []
    for name, kind in names:
        if not name or _SUPPRESSED.search(name):
            continue
        form = person_form(name) if kind == "person" else core(name)
        if len(form) >= MIN_NAME and form.lower() not in {f.lower() for f, _ in asked}:
            asked.append((form, kind))
    asked = asked[:NAMES]
    extra = [c for c in dict.fromkeys(core(a) for a in also or ()) if len(c) >= MIN_NAME
             and c.lower() not in {f.lower() for f, _ in asked}][:20]
    if not asked:
        return [], "no name here long enough to search the news for"
    if search is None:
        from support.search import query as sq
        many = ASK * max(1, NAMES // len(asked))    # one name asked: more of its hits read, as many kept

        def search(name, since, until):
            key = (name.lower(), since, until, many)
            got = _CACHE.get(key)
            if got is None or time.monotonic() - got[0] > CACHE_SECONDS:
                hits = [{"item_key": h["item_key"]} for h in sq.search(
                    conn, sq.Query(name, lanes=("news",), date_from=since, date_to=until, limit=many), "search")["hits"]]
                if len(_CACHE) >= CACHE_MOST:
                    _CACHE.clear()
                got = _CACHE[key] = (time.monotonic(), hits)
            return got[1]
    alone_not_enough = len(asked) + len(extra) >= 2
    since = around - dt.timedelta(days=BEFORE) if around else None
    until = around + dt.timedelta(days=AFTER) if around else None
    found, seen = [], set()
    try:
        for form, kind in asked:
            others = [(f, _whole(f)) for f, _ in asked if f != form] + [(f, _whole(f)) for f in extra]
            hits = [h for h in search(form, since, until) if h.get("item_key") not in seen]
            got = (read or texts)(conn, [h["item_key"] for h in hits])
            me, mine = _whole(form), []
            for h in hits:
                a = got.get(h["item_key"])
                body = (a or {}).get("text") or ""
                if not a or not me.search(body):
                    continue
                also = [f for f, rx in others if rx.search(body)]
                if not also and (kind == "person" or alone_not_enough):
                    continue                    # a person's name alone is most likely a namesake; and where the
                    #                             record names two things or more, an article names two of them
                mine.append((not also, len(mine), h, a, also))
            for _, _, h, a, also in sorted(mine, key=lambda x: x[:2])[:(MOST if len(asked) == 1 else EACH)]:
                if len(found) >= MOST:
                    break
                seen.add(h["item_key"])
                said = f"names {form}" + (f" and {', '.join(also[:2])}" if also else "")
                found.append(Line(text=a.get("title") or h["item_key"],
                                  note=" · ".join(x for x in (str(a.get("published") or "")[:10], a.get("host"), said) if x),
                                  ref=f"news_read:{h['item_key']}", watch=("none",)))
            if len(found) >= MOST:
                break
    except Exception as e:      # the search store unreadable: said, the rest stands
        return [], f"the news search could not be read ({type(e).__name__})"
    if found:
        return found, ""
    people_only = all(k == "person" for _, k in asked)
    return [], ("no news article names a person here beside another of the record's names" if people_only
                else "no news article in the search names this record's people or organisations")


def texts(conn, keys: list) -> dict:
    """{url_key: {title, host, published, text}} for the hits, by key (never a scan)."""
    if not keys:
        return {}
    cur = conn.execute("SELECT r.url_key, r.title, r.host, r.published_at, t.text FROM pub.news_read r "
                       "JOIN pub.news_read_text t USING (url_key) WHERE r.url_key = ANY(%s)", (list(keys),))
    return {r[0]: {"title": r[1], "host": r[2], "published": r[3], "text": r[4]} for r in cur.fetchall()}


def names_of(x: Inspection) -> list:
    """[(name, kind)] of an inspection's people and organisations, in the order its sections give them."""
    out = []
    for _, lines in x.sections:
        for ln in lines:
            if ln.kind in ("person", "organisation") and ln.text and (ln.text, ln.kind) not in out:
                out.append((ln.text, ln.kind))
    return out


def add(conn, x: Inspection, around: dt.date = None, names: list = None, **kw) -> Inspection:
    """The inspection with its In the news section, before "Where this comes from" where it has one; as it was when it
    already carries one or is a refusal."""
    if x is None or x.why or any(h.startswith(HEADING) for h, _ in x.sections):
        return x
    names = names if names is not None else names_of(x)
    lines, why = (find(conn, names, around or x.on, **kw) if names
                  else ([], "this record names no person or organisation to search the news for"))
    section = (f"{HEADING} ({len(lines)})" if lines else HEADING, tuple(lines) or (Line(text=why, watch=("none",)),))
    secs = list(x.sections)
    at = next((i for i, (h, _) in enumerate(secs) if h.lower().startswith("where this comes from")), len(secs))
    secs.insert(at, section)
    return dataclasses.replace(x, sections=tuple(secs))


def section_html(lines: list, why: str, href_of) -> str:
    """The section as the dossier shows it: `href_of(ref)` opens an article in Panoptic's News."""
    import html as h
    if not lines:
        return f'<section class="pp-news"><h3>{HEADING}</h3><p class="note">{h.escape(why)}</p></section>'
    items = "".join(f'<li><a href="{h.escape(href_of(ln.ref))}">{h.escape(ln.text)}</a> '
                    f'<span class="note">{h.escape(ln.note)}</span></li>' for ln in lines)
    return f'<section class="pp-news"><h3>{HEADING} <span class="n">{len(lines)}</span></h3><ul>{items}</ul></section>'


COMPANY = re.compile(r"^companies:(companies/\d{13})")


def dossier_names(conn, x: dict, organisation: bool = None) -> tuple:
    """([(name, kind)], also) of a gathered dossier: its most-filed name and the kind its records mostly are, and as
    corroborators the companies its records sit in (a director's, a shareholder's), by name."""
    names = [n for n, _ in (x.get("names") or [])]
    if not names:
        return [], ()
    if organisation is None:
        kinds = [getattr(r[1], "kind", "") for r in x.get("rows") or () if len(r) > 1]
        organisation = not ("person" in kinds and kinds.count("person") >= kinds.count("organisation"))
    kind = "organisation" if organisation else "person"
    if organisation:                    # an organisation's name stands alone; its holdings are not its corroborators
        first = next((n for n in names if "," not in n), names[0])
        return [(first, kind)], ()
    keys = sorted({m.group(1) for r in x.get("rows") or () for m in [COMPANY.match(str(r[0]))] if m})[:40]
    also = ()
    if keys:
        cur = conn.execute("SELECT name FROM pub.companies WHERE key = ANY(%s)", (keys,))
        also = tuple(r[0] for r in cur.fetchall() if r[0])
    first = next((n for n in names if "," not in n), names[0])
    return [(first, kind)], also
