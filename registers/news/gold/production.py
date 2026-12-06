"""The golden sample from the production read (Arthur, 7 December 2026: "news-gold-7 name-forms-1 give me new samples").
news-gold-7 asked of trial run 6 over tranche 7's articles; the production reader (registers.news.read, qv4-news-read)
has read hundreds of thousands of articles since. From tranche 8 the questions ask of what the live reader wrote.

    python -m registers.news.gold.production [--tranche 8] [--days 7] [--seed S]

Picks articles the current READER read in the last DAYS days, spread across sites (PER_SITE each at most, a fixed
order by a hash of the url key and the seed, the sites taken in turn: spread_key), never a register's notices (EXCLUDED_HOSTS), never a paywall stub or a
short text (news-sample-rules), never a title an earlier tranche or this one already holds. For each: the gated items
the read landed (pub.news_read_items, kept only: what the estate uses) and the entities of its stored reading (the
reader store, by its key; never a scan). The questions are questions.build2's for the kinds the production read
writes, in the same words, marks, choices (with "Bad question") and skip rules, so every question is answerable from
the text shown: job titles, who is speaking, tone. There is no claims pass in production (read.py), so no "who claims
what". Arthur's volume setting (questions.QUOTA, 18 November 2026): one question an article, 30 titles, 30 speakers,
50 tones; the scarcest kind chooses its articles first.

Read-only: the read login (pub views) and the reader store. Writes /home/user/querynzv4-work/live/review/
news-gold-<tranche>.json. Text is masked as the reader masked it (registers.news.read.text_of) before it reaches
the file; nothing here prints article text.
"""
from __future__ import annotations

import json
import math
import re
import sys
from collections import Counter
from pathlib import Path

from registers.news.gold import questions as Q
from registers.news.gold.sample import HERE, PAYWALL

#: Arthur, 18 November 2026: the volume setting, less the claims the production read does not make
QUOTA = {k: v for k, v in Q.QUOTA.items() if k != "claim"}
#: articles a site gives the pool at most; more are read than asked (one question an article)
PER_SITE = 40
#: a text shorter than this is a brief, a quiz or a teaser (Arthur's "skip an article whose text is short")
MIN_BODY = 1500
#: a register's notices and filings, not news; the Gazette holds suppressed notices (hard limit 16)
EXCLUDED_HOSTS = ("gazette.govt.nz", "disclosure.legislation.govt.nz", "elections.nz")
_PAYWALL = re.compile(PAYWALL, re.I)


def _fold(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()[:80]


def earlier_titles() -> set:
    out = set()
    for f in sorted(HERE.glob("tranche-*.json")):
        for a in json.loads(f.read_text()).get("articles") or []:
            out.add(_fold(a.get("title")))
    return out


def pool(conn, reader: str, days: int, seed: str) -> list:
    """[{url_key, url, host, title, author, published_at, read_at, reading_key, text}] from the pub views."""
    keys = conn.execute(
        "SELECT url_key, k, n FROM (SELECT url_key, row_number() OVER (PARTITION BY host ORDER BY md5(url_key || %s)) AS k, "
        "count(*) OVER (PARTITION BY host) AS n FROM pub.news_read WHERE reader = %s AND outcome IN ('read', 'replayed') AND read_at > now() - make_interval(days => %s) "
        "AND NOT (host = ANY(%s))) x WHERE k <= %s",
        (seed, reader, days, list(EXCLUDED_HOSTS), PER_SITE)).fetchall()
    order = {u: spread_key(k, n) for u, k, n in keys}
    keys = list(order)
    if not keys:
        return []
    cols = ("url_key", "url", "host", "title", "author", "published_at", "read_at", "reading_key", "text")
    rows = conn.execute(
        "SELECT r.url_key, r.url, r.host, r.title, r.author, r.published_at, r.read_at, r.reading_key, t.text "
        "FROM pub.news_read r JOIN pub.news_read_text t USING (url_key) WHERE r.url_key = ANY(%s)", (keys,)).fetchall()
    out = [dict(zip(cols, r)) for r in rows]
    out.sort(key=lambda a: (order[a["url_key"]], Q._qid(seed, a["url_key"])))
    return out


def spread_key(rank: int, n: int) -> float:
    """The pool's order: each site's articles in turn (its RANK in its own fixed order), a site that published more
    (N read in the window) a little more often, by the log of N: a site of 100,000 articles about three times as often
    as one of 30, never fifty times."""
    return rank / math.log10(10 + n)


def items_of(conn, url_key: str) -> dict:
    """The kept items the read landed for one article, by kind, in the reading's order."""
    out = {}
    for kind, item in conn.execute("SELECT kind, item FROM pub.news_read_items WHERE url_key = %s AND kept ORDER BY kind, n",
                                   (url_key,)).fetchall():
        out.setdefault(kind, []).append(item if isinstance(item, dict) else json.loads(item))
    return out


def questions_for(aid: str, art: dict, body: str, ents: dict, its: dict, site: str, qs: list, skipped: dict) -> None:
    """questions.build2's job titles, speakers and tones for one article's production items, into QS."""
    xe = ents or {}

    def bump(k):
        skipped[k] = skipped.get(k, 0) + 1

    def ask(kind, key, ask_parts, context, groups, choices, model, also=()):
        if not context:
            bump(kind)
            return
        marked = Q._marks(context, groups)
        # Arthur, 17 November 2026: text shown "irrelevant to the question" (questions.build2)
        if kind == "sentiment" and groups.get("who") and not any(p.get("mark") == "who" for p in marked):
            bump(f"{kind} (evidence names nobody asked about)")
            return
        need = {"quote": "quote"}.get(kind)
        if need and not any(p.get("mark") == need for p in marked):
            bump(kind)          # the words asked about are not in the text shown
            return
        qs.append({"id": Q._qid(kind, aid, key), "kind": kind, "label": Q.LABEL2[kind], "article": aid, "ask": ask_parts,
                   "context": marked, "choices": choices + ([{"key": "unsure", "label": "Can't tell from this text"}] if len(choices) < 9 else [])
                   + [Q.BAD],
                   "sides": {"model": model, **({"also": list(also)} if also else {})}})

    for r in its.get("roles") or []:
        if not r.get("of"):
            continue
        pf, of_f = Q._forms(xe, r["who"]), Q._forms(xe, r["of"])
        need = [pf[-1] if pf else "", r["role"], of_f[-1] if of_f else ""]      # the shortest forms: the likeliest printed
        ctx = Q._window(body, need, need_all=True, most=1)
        ask("role", (r["who"], r["role"], r["of"]),
            [{"text": "Does this text say "}, {"text": Q._name(xe, r["who"]), "mark": "who"}, {"text": " holds the title “"},
             {"text": r["role"], "mark": "role"}, {"text": "”"}]
            + ([{"text": " in the "}, {"text": r["unit"]}] if r.get("unit") else [])
            + [{"text": " at "}, {"text": Q._name(xe, r["of"]), "mark": "org"}, {"text": "?"}],
            ctx, {"who": pf, "role": [r["role"]], "org": of_f},
            [{"key": "yes", "label": "Yes"},
             {"key": "not_title", "label": "No: not a title (a verb, a description, a nickname)"},
             {"key": "not_org", "label": "No: wrong organisation, or not a proper name"},
             {"key": "unsaid", "label": "No: this text doesn't say so"}], "yes")

    risk = lambda q: (0 if not q.get("speaker") else 1 if q.get("channel") == "document" else
                      2 if q.get("form") in ("indirect", "mixed") else 3)
    quotes = sorted((q for q in its.get("quotes") or [] if isinstance(q, dict) and (q.get("text") or "").strip()), key=risk)
    short = [q for q in quotes if len(q["text"].split()) < Q.QUOTE_MIN_WORDS]
    if short:
        skipped["quote (a term, not speech)"] = skipped.get("quote (a term, not speech)", 0) + len(short)
    quotes = [q for q in quotes if len(q["text"].split()) >= Q.QUOTE_MIN_WORDS]
    for q in quotes[:Q.QUOTES_PER_ARTICLE]:
        t = q["text"].strip()
        spk = q.get("speaker")
        sname = Q._name(xe, spk) if spk else None
        ctx = Q._window(body, [t[:60]], most=1) or Q._window(body, [t[-60:]], most=1)
        also = ()
        if spk == "writer":
            model, spk, sname = "writer", None, None
        else:
            model = "yes" if spk else ("document" if q.get("channel") == "document" else "nobody")
            # Arthur, tranche 6: an organisation's written statement or a report "is a reference to a document and
            # the organisation speaking": both answers are right
            also = ("document",) if spk and q.get("channel") in ("statement", "document", "release") else ()
        ask("quote", ("quote", t[:80]),
            [{"text": "Who is speaking the marked words?"}],
            ctx, {"quote": [t[:300]], "who": Q._forms(xe, spk)[:3] if spk else []},
            ([{"key": "yes", "label": sname}] if sname else [])
            + [{"key": "other", "label": "Someone else in the article"},
               {"key": "writer", "label": "The writer: not a quote"},
               {"key": "document", "label": "A book, report or document" + (f" ({sname})" if sname else "")},
               {"key": "nobody", "label": "A quote, but nobody is named"},
               {"key": "span", "label": "A quote, but the marking takes in the speaker or misses words"}],
            model, also)

    for s in [s for s in its.get("sentiment") or [] if isinstance(s, dict)]:
        voice = "the writer" if s.get("from") in ("article", "own") else Q._name(xe, s.get("from"))
        ev_ = s.get("evidence") or ""
        ctx = Q._window(body, [ev_[:80]], most=1)
        if voice != "the writer":
            ctx = Q._named_before(body, ctx, Q._forms(xe, s.get("from")))
        why = Q._tone_misfire(s, xe, ctx, voice, site)
        if why:
            bump(f"sentiment ({why})")
            continue
        ask("sentiment", ("tone", s.get("toward"), s.get("from")),
            [{"text": "In this text, how does " + voice + " treat "}, {"text": Q._name(xe, s.get("toward")), "mark": "who"},
             {"text": "?"}],
            ctx, {"who": Q._forms(xe, s.get("toward"))[:3] + ([] if voice == "the writer" else Q._forms(xe, s.get("from"))[:2]),
                  "role": [ev_]},
            [{"key": k, "label": k} for k in ("negative", "mixed", "neutral", "positive")], s.get("value"))


def build(articles_in: list, reading_of, items: dict, reader: str, tranche: int = 8, days: int = 7,
          quota: dict = None) -> dict:
    """The set from ARTICLES_IN (pool's rows), READING_OF(reading_key) -> the stored reading's dict (or None) and
    ITEMS {url_key: {kind: [item]}}. No database or store here: the caller fetches."""
    from registers.news.read import text_of
    quota = QUOTA if quota is None else quota
    seen, qs, skipped, articles = earlier_titles(), [], {}, {}
    for a in articles_in:
        fold = _fold(a["title"])
        if fold in seen:
            skipped["article (an earlier tranche's or a twin's title)"] = skipped.get("article (an earlier tranche's or a twin's title)", 0) + 1
            continue
        text = text_of(a["title"], a.get("author"), a.get("text"))
        body = text.split("\n\n", 1)[1] if "\n\n" in text else text
        if _PAYWALL.search(body[-400:]):
            skipped["article (a paywall stub)"] = skipped.get("article (a paywall stub)", 0) + 1
            continue
        if len(body) < MIN_BODY:
            skipped["article (short text)"] = skipped.get("article (short text)", 0) + 1
            continue
        got = reading_of(a["reading_key"])
        if not isinstance(got, dict):
            skipped["article (no stored reading)"] = skipped.get("article (no stored reading)", 0) + 1
            continue
        seen.add(fold)
        aid = a["url_key"]
        art = got.get("article") or {}
        title = text.split("\n", 1)[0].removeprefix("HEADLINE: ")
        articles[aid] = {"title": title, "site": a["host"], "date": str(a.get("published_at") or "")[:10], "body": body,
                         "read_at": str(a.get("read_at") or "")[:16],
                         "tags": {"model_type": Q.TYPE_LABEL2.get(art.get("type"), art.get("type")),
                                  "model_themes": art.get("themes") or [], "model_wire": art.get("wire_credit"),
                                  "site_categories": [], "site_sections": Q._sections(a.get("url")),
                                  "site_type": Q.site_type(a["host"], [], a.get("url"), title, body)}}
        questions_for(aid, art, body, got.get("entities") or {}, items.get(aid) or {}, a["host"], qs, skipped)
    qs = Q._quota(qs, quota, skipped)
    qs.sort(key=lambda q: (Q.ORDER2.index(q["kind"]), q["article"]))
    used = {q["article"] for q in qs}
    articles = {k: v for k, v in articles.items() if k in used}
    read = sorted(v["read_at"] for v in articles.values())
    span = f"{read[0][:10]} to {read[-1][:10]}" if read else "none"
    return {"set": f"news-gold-{tranche}", "title": f"News golden sample, tranche {tranche} (the live reader)",
            "about": (f"Every question is about what the live reader ({reader}) wrote for an article it read from "
                      f"{span} (the last {days} days), and is judged on the text shown alone. If no answer fits, note "
                      f"it and pick the nearest."),
            "made_by": "registers.news.gold.production", "run": reader, "skipped": skipped, "articles": articles,
            "questions": qs}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    opt = lambda k, d: argv[argv.index(k) + 1] if k in argv else d
    tranche, days, seed = int(opt("--tranche", 8)), int(opt("--days", 7)), opt("--seed", f"tranche-{opt('--tranche', 8)}")
    from support import db, reader as rd
    from registers.news.read import READER
    store = rd.Store()

    def reading_of(key):
        try:
            r = store.get(key)
        except rd.MissingReading:
            return None
        return json.loads(r.text) if r.text else None

    with db.connect(db.READ_KEY) as c:
        c.execute("SET default_transaction_read_only = on")
        arts = pool(c, READER, days, seed)
        items = {a["url_key"]: items_of(c, a["url_key"]) for a in arts}
    out = build(arts, reading_of, items, READER, tranche, days)
    print("skipped:", out["skipped"])
    Q.OUT.mkdir(parents=True, exist_ok=True)
    f = Q.OUT / f"{out['set']}.json"
    f.write_text(json.dumps(out, ensure_ascii=False, indent=0) + "\n")
    print(f, len(out["questions"]), dict(Counter(q["kind"] for q in out["questions"])), len(out["articles"]), "articles;",
          out["about"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
