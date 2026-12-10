"""Tones toward an entity in the news, as a bar (Arthur, 5 December 2026: "in the dossier show a sentiment bar and also
in a feed based on the selected display period"; item 4 answered: the tones already read, no new reading).

WHAT IS COUNTED. The news reader's tones pass (registers/news/read.py, 27B, 90% right on Arthur's sample) gives each
article's tones as items `{from, toward, value, evidence}` (pub.news_read_items, kind 'sentiment', kept), `toward` one
of the article's names (pub.news_entities). A tone counts for an entity when the name it is toward is that entity's:
  tied   the news lane tied the name to one of the entity's records (pub.news_ties, status tied or possible: a possible
         tie is a name that could be several records, one of them the entity's);
  named  the name, folded (case, spaces), is one the entity's records file, folded the same way with a leading
         honorific dropped and "Surname, Given" turned round; an office ("Prime Minister", "Minister of Finance") is
         never a name.
The article's own date (pub.news_read.published_at) puts it in the period. One statement for every entity on the page.
A common name gathers every bearer's articles: the bar says how many tones and articles it counts and how many of them
the news lane tied, so a reader can weigh it.
"""
from __future__ import annotations

import datetime as dt
import re

from products.board import db
from products.board.panes import esc

TONES = (("negative", "negative"), ("mixed", "mixed"), ("neutral", "neutral"), ("positive", "positive"))
NOTE = ("Tones are a model's reading of each article (the news reader's tones pass), 90% right on Arthur's sample; "
        "a tone counts where the news lane tied the name it is toward to these records, or the name is spelled as one "
        "they file.")
HONORIFIC = re.compile(r"^(the\s+)?((rt|right)\s+)?(hon|honourable|dr|sir|dame|mr|mrs|ms|miss)\s+", re.I)
OFFICE = re.compile(r"\b(minister|prime|mayor|speaker|councillor|spokesperson|whip|leader|president|governor|"
                    r"attorney|solicitor-general|chief executive|commissioner|chair|chairperson|ombudsman)\b", re.I)


def fold(name: str) -> str:
    """A name as the SQL side folds a news name: lower case, one space."""
    return " ".join((name or "").lower().split())


COMPANY_END = re.compile(r"[\s,]+(limited|ltd|incorporated|inc)\.?$", re.I)


def name_forms(filed) -> list:
    """The folded names a tone's name is matched against, from the names the entity's records file: each folded, and
    with a leading honorific dropped and "Surname, Given" turned round; an office, or a name under five letters, never."""
    out = set()
    for n in filed or ():
        n = " ".join((n or "").replace(".", " ").split())
        if not n or OFFICE.search(n):
            continue
        forms = {n}
        if n.count(",") == 1:
            a, _, b = n.partition(",")
            forms = {f"{b.strip()} {a.strip()}"}
        for f in list(forms):
            g = f
            while HONORIFIC.match(g):
                g = g[HONORIFIC.match(g).end():]
            forms.add(g)
        for f in list(forms):          # the news prints "Fonterra Co-operative Group", not "… LIMITED" (11 December 2026)
            bare = COMPANY_END.sub("", f).strip()
            if bare != f:
                forms.add(bare)
        out |= {fold(f) for f in forms if len(fold(f)) >= 5}
    return sorted(out)


SQL = """
with want_ref(k, ref) as (
    select k, g.row_key from unnest(%(gk)s::text[], %(gid)s::text[]) as w(k, gid) join pub.groups g on g.group_id = w.gid
    union select * from unnest(%(rk)s::text[], %(ref)s::text[])
    -- a tie names a group, not a row: a row's group found (11 December 2026: a company's own row matched no tie)
    union select w.k, g.group_id::text from unnest(%(rk)s::text[], %(ref)s::text[]) as w(k, ref)
      join pub.groups g on g.row_key = w.ref),
  want_name(k, name) as (select * from unnest(%(nk)s::text[], %(name)s::text[])),
  arts as (select url_key from pub.news_read where published_at >= %(since)s and published_at < %(until)s),
  pairs as (
    select w.k, t.url_key, t.entity, t.status = 'tied' as tied from want_ref w
      join pub.news_ties t on t.entity_id = w.ref and t.status in ('tied', 'possible')
      /*arts t*/
    union all
    select w.k, e.url_key, e.entity, false from want_name w
      join pub.news_entities e on lower(regexp_replace(e.name, '\\s+', ' ', 'g')) = w.name
      /*arts e*/),
  p as (select k, url_key, entity, bool_or(tied) as tied from pairs group by 1, 2, 3)
select p.k, i.item->>'value' as tone, count(*) as n, array_agg(distinct p.url_key) as arts,
       array_agg(distinct p.url_key) filter (where p.tied) as tied
  from p join pub.news_read_items i on i.url_key = p.url_key and i.kind = 'sentiment' and i.kept
   and i.item->>'toward' = p.entity
 group by 1, 2"""


def counted(conn, targets: dict, since: dt.date, until: dt.date) -> dict:
    """{key: {'tones': {value: n}, 'articles': n, 'tied': n}} for each target `key: (group id or "", [lane refs],
    [names filed])`, over articles published from `since` up to and not including `until` (None: no bound)."""
    gk, gid, rk, ref, nk, name = [], [], [], [], [], []
    for k, (g, refs, names) in targets.items():
        if g:
            gk.append(k)
            gid.append(g)
        for r in refs or ():
            rk.append(k)
            ref.append(r)
        for n in name_forms(names):
            nk.append(k)
            name.append(n)
    out = {k: {"tones": {}, "articles": 0, "tied": 0} for k in targets}
    if not targets:
        return out
    params = {"gk": gk, "gid": gid, "rk": rk, "ref": ref, "nk": nk, "name": name,
              "since": since or dt.date(1800, 1, 1), "until": until or dt.date(2200, 1, 1)}
    arts, tied = {}, {}
    sql = SQL
    if since is not None or until is not None:  # unbounded, no join: the planner scans the names once, not every article
        sql = sql.replace("/*arts t*/", "join arts a on a.url_key = t.url_key").replace(
            "/*arts e*/", "join arts a on a.url_key = e.url_key")
    for r in db.rows(conn, sql, params):
        o = out.setdefault(r["k"], {"tones": {}, "articles": 0, "tied": 0})
        o["tones"][r["tone"] or "unstated"] = o["tones"].get(r["tone"] or "unstated", 0) + int(r["n"])
        arts.setdefault(r["k"], set()).update(r["arts"] or ())
        tied.setdefault(r["k"], set()).update(r["tied"] or ())
    for k, o in out.items():
        o["articles"] = len(arts.get(k, ()))
        o["tied"] = len(tied.get(k, ()))
    return out


def words(n: int, one: str, many: str) -> str:
    return f"{n:,} {one if n == 1 else many}"


def bar(c: dict, label: str = "", period: str = "", note: bool = True) -> str:
    """One bar: negative, mixed, neutral, positive, each its share of the tones, its count in the legend beside it; what
    it counts (tones, articles, how many tied) and, with `note`, that tones are a model's reading."""
    tones = c.get("tones") or {}
    total = sum(tones.values())
    head = f'<span class="tb-who">{esc(label)}</span>' if label else ""
    found = " found by search" if c.get("search") else ""
    if c.get("why"):
        return f'<div class="tb tb-none">{head}<span class="tb-say">{esc(c["why"])}</span></div>'
    if not total:
        if c.get("subject"):
            return (f'<div class="tb tb-none">{head}<span class="tb-say">no tone in the news about it'
                    f'{" " + esc(period) if period else ""} ({words(c.get("articles", 0), "article", "articles")}'
                    f'{found} about it)</span></div>')
        return (f'<div class="tb tb-none">{head}<span class="tb-say">no tone toward '
                f'{"it" if label else "this entity"} in the news{" " + esc(period) if period else ""}</span></div>')
    segs, legend, said_all = [], [], []
    for value, said in TONES + tuple((v, v) for v in sorted(tones) if v not in dict(TONES)):
        n = tones.get(value, 0)
        if not n:
            continue
        segs.append(f'<span class="tb-s tb-{esc(value)}" style="flex:{n}" title="{esc(words(n, said + " tone", said + " tones"))}"></span>')
        legend.append(f'<span class="tb-k"><i class="tb-{esc(value)}"></i>{n:,} {esc(said)}</span>')
        said_all.append(f"{n:,} {said}")
    if c.get("subject"):
        what = (f'{words(total, "tone", "tones")} in {words(c.get("articles", 0), "article", "articles")}{found} '
                f'about it{" " + esc(period) if period else ""}, toward whoever each article names: the reading gives a '
                f'subject no tone of its own' + ("; the search's best only, more were found" if c.get("capped") else ""))
    else:
        what = (f'{words(total, "tone", "tones")} from {words(c.get("articles", 0), "article", "articles")}'
                f'{" " + esc(period) if period else ""}; {c.get("tied", 0):,} of the articles tied to these records by the '
                f'news lane, the rest by a possible tie or the name')
    return (f'<div class="tb">{head}<div class="tb-bar" role="img" aria-label="{esc("; ".join(said_all))}">'
            + "".join(segs) + f'</div><div class="tb-leg">{"".join(legend)}</div><p class="tb-say">{what}.'
            + (f' {esc(NOTE)}' if note else "") + "</p></div>")


CSS = """
.paper.civic .tb{margin:.5rem 0 .9rem;font:13px var(--body);color:var(--ink)}
.paper.civic .tb-who{display:block;font-weight:600;margin-bottom:.2rem}
.paper.civic .tb-bar{display:flex;gap:2px;height:12px;max-width:36rem;background:var(--paper)}
.paper.civic .tb-s{min-width:3px}
.paper.civic .tb-s:first-child{border-radius:4px 0 0 4px}.paper.civic .tb-s:last-child{border-radius:0 4px 4px 0}
.paper.civic .tb-s:only-child{border-radius:4px}
.paper.civic .tb-negative{background:#e34948}.paper.civic .tb-positive{background:#2a78d6}
.paper.civic .tb-neutral{background:#bdbcb7}
.paper.civic .tb-mixed{background:repeating-linear-gradient(135deg,#e34948 0 3px,#2a78d6 3px 6px)}
.paper.civic .tb-leg{display:flex;flex-wrap:wrap;gap:.9rem;margin-top:.3rem;font:12px var(--data);color:var(--ink)}
.paper.civic .tb-k i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:.3rem;vertical-align:-1px}
.paper.civic .tb-say{color:var(--mute);font-size:12px;margin:.25rem 0 0;max-width:48rem}
.paper.civic .tb-none .tb-say{margin:0}
.paper.civic .tb-list{display:grid;grid-template-columns:repeat(auto-fill,minmax(18rem,1fr));gap:.2rem 1.5rem}
.paper.civic .tb-period{display:flex;gap:.3rem;flex-wrap:wrap;margin:.2rem 0 .4rem;font-size:12px}
.paper.civic .tb-period a{padding:.15rem .55rem;border-radius:5px;color:var(--mute);text-decoration:none}
.paper.civic .tb-period a.on{background:var(--chip);color:var(--ink);font-weight:600}
"""


FEED_BARS = 12

SUBJECT_SQL = """
with arts as (select n.url_key from pub.news_read n join pub.news_subjects s on s.url_key = n.url_key
               where n.published_at >= %(since)s and n.published_at < %(until)s and lower(s.subject) like %(like)s
                 and lower(s.subject) ~ %(words)s
               group by 1),
  t as (select i.item->>'value' as tone, count(*) as n
          from arts a join pub.news_read_items i on i.url_key = a.url_key and i.kind = 'sentiment' and i.kept group by 1)
select (select count(*) from arts) as articles, t.tone, t.n from (select 1) as one left join t on true"""


SEARCHED_SQL = """
with arts as (select unnest(%(keys)s::text[]) as url_key),
  t as (select i.item->>'value' as tone, count(*) as n
          from arts a join pub.news_read_items i on i.url_key = a.url_key and i.kind = 'sentiment' and i.kept group by 1)
select (select count(*) from arts) as articles, t.tone, t.n from (select 1) as one left join t on true"""


def searched_counted(conn, item: dict, since: dt.date, until: dt.date) -> dict:
    """subject_counted's answer for a watched subject matched by the search (subject_match, the switch on): every kept
    tone in the articles the search finds for it (its name and its other words), dated `since` up to and not including
    `until`. 'capped' when the search's most was reached; 'why' when it found nothing or refused the subject."""
    from products.board.panoptic import subject_match as sm
    out = {"tones": {}, "articles": 0, "tied": 0, "subject": True, "search": True}
    m = sm.match(conn, item, since, until - dt.timedelta(days=1) if until else None)
    if m["refused"]:
        return {**out, "why": m["refused"]}
    keys = sorted({h.url_key for h in m["hits"]})
    if not keys:
        return {**out, "why": sm.EMPTY}
    out["capped"] = m["capped"]
    for r in db.rows(conn, SEARCHED_SQL, {"keys": keys}):
        out["articles"] = int(r["articles"] or 0)
        if r["tone"] is not None:
            out["tones"][r["tone"]] = out["tones"].get(r["tone"], 0) + int(r["n"])
    return out


def subject_counted(conn, subject: str, since: dt.date, until: dt.date) -> dict:
    """{'tones', 'articles', 'subject': True}: every kept tone in the articles the news reader gave this subject
    (pub.news_subjects, its words whole), published in the window (Arthur, 6 December 2026: "i dont see a sentiment
    analysis for the subject test watchlist"). A tone is aimed at someone an article names, never at a subject: the
    bar is the coverage's tone, said so."""
    import re as _re
    words = [w for w in _re.split(r"[^\w]+", fold(subject)) if len(w) > 1]
    out = {"tones": {}, "articles": 0, "tied": 0, "subject": True}
    if not words:
        return out
    params = {"since": since or dt.date(1800, 1, 1), "until": until or dt.date(2200, 1, 1),
              "like": "%" + "%".join(words) + "%",
              "words": "".join(f"(?=.*\\m{_re.escape(w)}\\M)" for w in words)}
    for r in db.rows(conn, SUBJECT_SQL, params):
        out["articles"] = int(r["articles"] or 0)
        if r["tone"] is not None:
            out["tones"][r["tone"]] = out["tones"].get(r["tone"], 0) + int(r["n"])
    return out


def watched_targets(conn, items: list) -> dict:
    """{item id: (group id or "", [lane ref], [names filed])} for the watched people and organisations: each record's
    group where the links lane has one (every row of it, and every name its rows file), else the record alone with
    its own filed name and the label it was watched under. Three statements for the lot."""
    from products.board import people
    ents = [i for i in items if i.get("kind") == "entity" and i.get("ref")][:FEED_BARS]
    groups = people.groups_of(conn, [i["ref"] for i in ents])
    gids = sorted({g[0] for g in groups.values()})
    by_group, by_ref = {}, {}
    if gids:
        for r in db.rows(conn, "select g.group_id, n.name_filed from pub.groups g join pub.names n on n.ref = g.row_key "
                               "where g.group_id = any(%s) group by 1, 2", (gids,)):
            by_group.setdefault(r["group_id"], []).append(r["name_filed"])
    lone = [i["ref"] for i in ents if i["ref"] not in groups]
    if lone:
        for r in db.rows(conn, "select ref, name_filed from pub.names where ref = any(%s)", (lone,)):
            by_ref.setdefault(r["ref"], []).append(r["name_filed"])
    out = {}
    for i in ents:
        g = groups.get(i["ref"])
        out[i["id"]] = ((g[0], [], by_group.get(g[0], []) + [i.get("label") or ""]) if g
                        else ("", [i["ref"]], by_ref.get(i["ref"], []) + [i.get("label") or ""]))
    return out


def _searched(conn, item: dict, since: dt.date, until: dt.date) -> dict:
    try:
        return searched_counted(conn, item, since, until)
    except Exception as e:                      # noqa: BLE001 — this bar says so; the others stand
        return {"tones": {}, "articles": 0, "subject": True, "why": f"the search could not be read ({type(e).__name__})"}


def feed_part(conn, items: list, since: dt.date, until: dt.date, search: bool = False) -> str:
    """The feed's tones: a bar for each watched person or organisation (at most FEED_BARS), over the feed's window
    (`until` the last day shown), most tones first; roles and subjects have none. One note for them all. `search`:
    a watched subject's articles by subject_match (the switch), else by its tags."""
    ents = {i["id"]: i for i in items if i.get("kind") == "entity" and i.get("ref")}
    subs = [i for i in items if i.get("kind") == "subject" and (i.get("subject") or i.get("label"))][:FEED_BARS]
    if not ents and not subs:
        return ""
    try:
        c = counted(conn, watched_targets(conn, list(ents.values())), since, until + dt.timedelta(days=1)) if ents else {}
        sc = {i["id"]: (_searched(conn, i, since, until + dt.timedelta(days=1)) if search else
                        subject_counted(conn, i.get("subject") or i["label"], since, until + dt.timedelta(days=1)))
              for i in subs}
    except Exception as e:                      # the bars that cannot be read are said; the feed stands
        return f'<p class="po-why">the tones could not be read: {esc(type(e).__name__)}</p>'
    order = sorted(c, key=lambda k: (-sum(c[k]["tones"].values()), (ents[k].get("label") or "").lower()))
    bars = "".join(bar(c[k], label=ents[k].get("label") or "", note=False) for k in order)
    bars += "".join(bar(sc[i["id"]], label=f'about {i.get("subject") or i["label"]}', note=False)
                    for i in sorted(subs, key=lambda i: -sum(sc[i["id"]]["tones"].values())))
    more = len(ents) - len(c)
    return (f'<section class="pp-feed-tones"><h3>Tone in the news toward each watched person or organisation, and '
            f'of the coverage of each watched subject, '
            f'{since:%-d %b} to {until:%-d %b %Y}</h3><div class="tb-list">{bars}</div>'
            + (f'<p class="tb-say">and {more} more watched, not counted here</p>' if more > 0 else "")
            + f'<p class="tb-say">{esc(NOTE if ents else NOTE.split(";")[0] + ".")}</p></section>')
