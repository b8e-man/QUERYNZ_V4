"""A watchlist's related subjects (Arthur, 6 December 2026: "a button that opens a panel in the same style as the
inspector ... that has "related subjects". these subjects are in a list with checkmarks. there is a select all
option"): the subjects the news reader gave the articles that carry the list's people and organisations (tied by the
news lane, a possible tie, or the name as a register files it, as the tone bars find them) and the articles about the
list's own subjects, over the last year, the most articles first. A subject already on the list is left out. The
ticked ones go onto the list as subjects (watch.take, do=subjects).

The articles about the list's own subjects are those the reader tagged with the subject, or, with the subject switch
on (subject_match.py: QV4_SUBJECT_SEARCH, or match=search in the address), those the estate's search finds for the
subject and its other words (at most SEARCH_MOST a subject, the best by the search); the panel and the article page
alike. The subjects listed are still the reader's tags of those articles: they are what can be watched next."""
from __future__ import annotations

import datetime as dt
import html
import urllib.parse

from products.board import db
from products.board.panoptic import tones

DAYS = 365
MOST = 40       # specific subjects
BROAD = 12      # the reader's broad ones (politics, government): a few, after the specific
SEARCH_MOST = 1000      # a watched subject's articles by the search over the year, the best first

#: how the articles about the list's own subjects are found: by the reader's tags, or by the search (the switch)
TAGGED = "select s.url_key from pub.news_subjects s where lower(s.subject) = any(%(subjects)s)"
SEARCHED = "select unnest(%(searched)s::text[])"

BASE = """
with want_ref(k, ref) as (
    select k, g.row_key from unnest(%(gk)s::text[], %(gid)s::text[]) as w(k, gid) join pub.groups g on g.group_id = w.gid
    union select * from unnest(%(rk)s::text[], %(ref)s::text[])),
  want_name(k, name) as (select * from unnest(%(nk)s::text[], %(name)s::text[])),
  arts as (select url_key from pub.news_read where published_at >= %(since)s),
  found as (
    select t.url_key from want_ref w join pub.news_ties t on t.entity_id = w.ref and t.status in ('tied', 'possible')
    union
    select e.url_key from want_name w join pub.news_entities e on lower(regexp_replace(e.name, '\\s+', ' ', 'g')) = w.name
    union
    /*subjects*/),
  mine as (select f.url_key from found f join arts a on a.url_key = f.url_key),
"""

SQL = BASE + """  got as (select s.subject, bool_or(s.broad) as broad, count(distinct s.url_key) as n
             from mine m join pub.news_subjects s on s.url_key = m.url_key
            where not (lower(s.subject) = any(%(subjects)s)) group by 1),
  ranked as (select *, row_number() over (partition by broad order by n desc, subject) as place from got)
select subject, broad, n from ranked where place <= (case when broad then %(broad)s else %(most)s end)
 order by broad, n desc, subject"""


def params(targets: dict) -> dict:
    gk, gid, rk, ref, nk, name = [], [], [], [], [], []
    for k, (g, refs, names) in targets.items():
        if g:
            gk.append(k)
            gid.append(g)
        for r in refs or ():
            rk.append(k)
            ref.append(r)
        for n in tones.name_forms(names):
            nk.append(k)
            name.append(n)
    return {"gk": gk, "gid": gid, "rk": rk, "ref": ref, "nk": nk, "name": name}


def searched(conn, items: list, since: dt.date, until: dt.date) -> list:
    """The url_keys the search finds for the list's subjects, `since` to `until` inclusive (subject_match), each
    subject's best SEARCH_MOST. A refused subject finds none."""
    from products.board.panoptic import subject_match as sm
    keys = set()
    for i in items:
        if i.get("kind") == "subject" and sm.subject_of(i):
            keys |= {h.url_key for h in sm.match(conn, i, since, until, SEARCH_MOST)["hits"]}
    return sorted(keys)


def sql_for(template: str, search: bool) -> str:
    return template.replace("/*subjects*/", SEARCHED if search else TAGGED)


def _ask(conn, items: list, today: dt.date, search: bool) -> tuple:
    """(the statement's parameters, the subjects on the list folded), or None when the list holds nothing to ask by."""
    ents = [i for i in items if i.get("kind") == "entity" and i.get("ref")]
    subs = sorted({" ".join((i.get("subject") or i.get("label") or "").lower().split())
                   for i in items if i.get("kind") == "subject"} - {""})
    if not ents and not subs:
        return None
    today = today or dt.date.today()
    p = params(tones.watched_targets(conn, ents) if ents else {})
    p.update(subjects=subs, since=today - dt.timedelta(days=DAYS))
    if search:
        p["searched"] = searched(conn, items, p["since"], today)
    return p


def related(conn, items: list, today: dt.date = None, most: int = MOST, search: bool = False) -> list:
    """[(subject, articles, broad)]: the subjects of the news about the list's things, the specific ones first (the
    reader marks a subject broad: politics, government), each part the most articles first. `search`: the list's own
    subjects' articles by the search (the switch), else by the reader's tags."""
    p = _ask(conn, items, today, search)
    if p is None:
        return []
    p.update(most=most, broad=BROAD)
    return [(r["subject"], int(r["n"]), bool(r["broad"])) for r in db.rows(conn, sql_for(SQL, search), p)]


ARTICLES = BASE + """  hit as (select distinct m.url_key from mine m join pub.news_subjects s on s.url_key = m.url_key
             where lower(s.subject) = %(about)s)
select n.url_key, n.title, n.host, n.url, n.published_at from hit h join pub.news_read n on n.url_key = h.url_key
 order by n.published_at desc nulls last, n.url_key limit %(most)s"""

SHOWN = 300


def articles(conn, items: list, about: str, today: dt.date = None, search: bool = False) -> list:
    """The articles a related subject's count counts (Arthur, 6 December 2026: "make this clickable and open a new
    page that lists the articles"): the news about the list's things in the last DAYS carrying `about`, newest first,
    at most SHOWN. [{url_key, title, host, url, published_at}]. `search` as related()."""
    about = " ".join((about or "").lower().split())
    if not about:
        return []
    p = _ask(conn, items, today, search)
    if p is None:
        return []
    p.update(about=about, most=SHOWN)
    return db.rows(conn, sql_for(ARTICLES, search), p)


def about_href(list_id: str, subject: str, **more) -> str:
    return "/panoptic/watchlist?" + urllib.parse.urlencode({"l": list_id, "about": subject, **more})


def esc(s) -> str:
    return html.escape(str(s if s is not None else ""), quote=True)


def panel(list_id: str, name: str, found: list, close: str, why: str = "", keep: dict = None,
          search: bool = False) -> str:
    """The pane: a tick per related subject, Select all over them, and a button that adds the ticked to the list.
    `keep`: the page's own settings carried into each subject's link (match=); `search`: the switch was on."""
    keep = keep or {}
    by = " (its subjects' articles found by search)" if search else ""
    head = (f'<a class="close" href="{esc(close)}" title="close">×</a><h2>Related subjects</h2>'
            f'<p class="meta">for {esc(name)}: the subjects of the news about its people, organisations and subjects'
            f'{by}, the last {DAYS} days, the most articles first</p>')
    if why:
        return f'<aside class="pp-insp wl-rel">{head}<p class="po-why">{esc(why)}</p></aside>'
    if not found:
        return (f'<aside class="pp-insp wl-rel">{head}<p class="note">No related subject: the news read in the last '
                f'{DAYS} days names none of this list\'s things.</p></aside>')
    def part(rows):
        return "".join(f'<li><label><input type="checkbox" name="subject" value="{esc(s)}"> {esc(s)} '
                       f'</label><a class="n" href="{esc(about_href(list_id, s, **keep))}" title="the articles">'
                       f'{n:,} {"article" if n == 1 else "articles"}</a></li>' for s, n, _ in rows)
    specific = [r for r in found if not r[2]]
    broad = [r for r in found if r[2]]
    ticks = (f'<ul class="wl-ticks">{part(specific)}</ul>' if specific else "")
    if broad:
        ticks += f'<h3>Broad subjects</h3><ul class="wl-ticks">{part(broad)}</ul>'
    return (f'<aside class="pp-insp wl-rel">{head}'
            f'<form method="post" action="/panoptic/watch"><input type="hidden" name="do" value="subjects">'
            f'<input type="hidden" name="list" value="{esc(list_id)}">'
            f'<label class="wl-all"><input type="checkbox" data-all="subject"> Select all</label>'
            f'{ticks}'
            f'<button type="submit">Add the ticked subjects to this watchlist</button></form></aside>')


def href(list_id: str, **more) -> str:
    return "/panoptic/watchlist?" + urllib.parse.urlencode({"l": list_id, "rel": "1", **more})


def article_page(list_id: str, name: str, about: str, rows: list, opened: str = "", pane: str = "",
                 keep: dict = None) -> str:
    """A related subject's articles, newest first: each one's day, headline (opening it in the inspector beside the
    list, which links the article itself) and site. `keep` as panel()."""
    keep = keep or {}
    back = f'<a href="{esc(href(list_id, **keep))}">back to the related subjects</a>'
    top = (f'<div class="wl-tools">{back}<a href="/panoptic/watchlist?l={esc(urllib.parse.quote(list_id))}">'
           f'{esc(name)}</a></div>')
    if not rows:
        return top + '<p class="why">No article: the news about this list in the last year carries no such subject.</p>'
    lines = []
    for r in rows:
        ref = f'news_read:{r["url_key"]}'
        day = r["published_at"].strftime("%Y-%m-%d") if r.get("published_at") else ""
        on = " on" if ref == opened else ""
        lines.append(f'<li class="pp-line{on}"><time>{esc(day)}</time><span class="hb">'
                     f'<a class="h" href="{esc(about_href(list_id, about, open=ref, **keep))}">{esc(r["title"] or r["url_key"])}</a>'
                     f'<span class="org">{esc(r["host"] or "")}</span></span></li>')    # the article's link: in the inspector
    more = (f'<p class="note">the newest {SHOWN:,} shown</p>' if len(rows) >= SHOWN else "")
    body = (top + f'<section class="pp-sec"><h2><span>{esc(about)}</span><span class="n">{len(rows):,}</span></h2>'
            f'<ul class="pp-lines">{"".join(lines)}</ul>{more}</section>')
    return f'<div class="pp-split open"><div>{body}</div>{pane}</div>' if pane else body
