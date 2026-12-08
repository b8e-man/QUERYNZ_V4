"""The context ties Arthur judges: names the conservative mode settled, each asked as one question on the board's review
tab (cards/a-subject-register-the-news-reader-chooses-from.md, step 3: "judged on 100 pairs").

    python -m links.context_review build [--n 100] [--name SET]    context-ties-<k> (or SET, rewritten) into the review folder, from links.context_ties

Each question asks whether the person the article names is the register person the mode chose, stated by what the
registers file of them at the companies that decided it ("a director of A since 1995, a shareholder of B"), with the
article's own sentences that name the person and those companies marked, and the article behind a fold. It is
answered from the article alone. The mode's own choice rides in `sides` and is never shown. A question is made only
where the article's text holds the person's name; one name an article; spread over sites by a fixed hash.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
from pathlib import Path

REVIEW = Path("/home/user/querynzv4-work/live/review")
PREFIX = "context-ties-"
N = 100
CHOICES = [{"key": "yes", "label": "Yes: the article's person is this register person"},
           {"key": "no", "label": "No: the article means someone else"},
           {"key": "unsure", "label": "Can't tell from this article"},
           {"key": "bad", "label": "Bad question: the companies aren't really in the article, or I can't answer as asked"}]


def _qid(*parts) -> str:
    return hashlib.sha1("|".join(map(str, parts)).encode()).hexdigest()[:16]


def _role(view: str, started, ended) -> str:
    what = "a director" if view == "directors" else "a shareholder"
    if ended:
        return f"{what} until {ended:%Y}" + (f" (from {started:%Y})" if started else "")
    return f"{what}" + (f" since {started:%Y}" if started else "")


def _units(text: str) -> list:
    """Paragraphs, a long one cut to its sentences."""
    out = []
    for p in (" ".join(x.split()) for x in re.split(r"\n\s*\n|\n", text or "") if x.strip()):
        out += [p] if len(p) <= 600 else [u for u in re.split(r"(?<=[.!?])\s+(?=[A-Z\"“‘])", p) if u]
    return out


def window(text: str, needles: list, most: int = 3) -> str:
    """The paragraphs or sentences holding the most needles, most of them first, in the article's order."""
    low = [n.lower() for n in needles if n]
    units = _units(text)
    scored = [(sum(1 for n in low if n in u.lower()), i, u) for i, u in enumerate(units)]
    best = sorted((x for x in scored if x[0]), key=lambda x: (-x[0], len(x[2])))[:most]
    return " … ".join(u for _, _, u in sorted(best, key=lambda x: x[1]))


def marks(context: str, groups: dict) -> list:
    """[{"text", "mark"}] runs: each group's words marked where they fall (longest first, no overlap)."""
    spans = []
    for mark, words in groups.items():
        for w in sorted({w for w in words if w}, key=len, reverse=True):
            for m in re.finditer(r"(?<!\w)" + re.escape(w) + r"(?!\w)", context, re.I):
                if not any(a < m.end() and m.start() < b for a, b, _ in spans):
                    spans.append((m.start(), m.end(), mark))
    out, at = [], 0
    for a, b, mark in sorted(spans):
        if a > at:
            out.append({"text": context[at:a]})
        out.append({"text": context[a:b], "mark": mark})
        at = b
    if at < len(context):
        out.append({"text": context[at:]})
    return out


def next_name() -> str:
    k = 1
    while (REVIEW / f"{PREFIX}{k}.json").exists():
        k += 1
    return f"{PREFIX}{k}"


def build(n: int = N, set_name: str = None, log=print) -> dict:
    from support import db
    qs, articles, skipped = [], {}, {}

    def skip(why):
        skipped[why] = skipped.get(why, 0) + 1

    with db.connect(db.OWNER_KEY, "querynz_v4") as c:
        rows = c.execute("""SELECT t.url_key, t.entity, t.entity_id, t.evidence, t.candidates, e.name, r.host, r.title,
                                   r.author, r.published_at, x.text
                            FROM links.context_ties t JOIN links.news_entities e USING (url_key, entity)
                            JOIN pub.news_read r USING (url_key) JOIN pub.news_read_text x USING (url_key)
                            WHERE t.mode = 'conservative'
                            ORDER BY md5(t.url_key || t.entity)""").fetchall()
        per_host: dict = {}
        for url_key, entity, gid, evidence, cands, name, host, title, author, published, text in rows:
            if len(qs) >= n:
                break
            if url_key in articles:
                skip("not asked (one name an article)")
                continue
            if per_host.get(host, 0) >= max(3, n // 10):
                skip("not asked (the site's share is full)")
                continue
            body = text or ""
            if name.lower() not in body.lower():
                skip("the name is not in the article's text (headline only)")
                continue
            facts, marks_org = [], []
            for ev in evidence:
                company = ev["company"]
                crow = c.execute("""SELECT c.name FROM pub.groups g JOIN links.rows r ON r.ref = g.row_key
                                    LEFT JOIN pub.groups cg ON cg.row_key = r.entity_ref
                                    JOIN pub.companies c ON 'companies:' || c.key = r.entity_ref
                                    WHERE g.group_id = %s AND coalesce(cg.group_id::text, r.entity_ref) = %s LIMIT 1""",
                                 (gid, company)).fetchone()
                cname = crow[0] if crow else company
                roles = c.execute("""SELECT r.view, min(r.started_on), max(r.ended_on), bool_or(r.ended_on IS NULL)
                                     FROM pub.groups g JOIN links.rows r ON r.ref = g.row_key
                                     LEFT JOIN pub.groups cg ON cg.row_key = r.entity_ref
                                     WHERE g.group_id = %s AND r.view IN ('directors', 'shareholders')
                                       AND coalesce(cg.group_id::text, r.entity_ref) = %s GROUP BY 1 ORDER BY 1""",
                                  (gid, company)).fetchall()
                said = " and ".join(_role(v, s, None if current else e) for v, s, e, current in roles) or "on its register"
                via = ""
                if ev["via"] != "organisation":
                    p = c.execute("SELECT e.name FROM links.news_ties t JOIN links.news_entities e USING (url_key, entity) "
                                  "WHERE t.url_key = %s AND t.entity_id = %s AND t.status = 'tied' LIMIT 1",
                                  (url_key, ev["via"])).fetchone()
                    if p:
                        via = p[0]
                        marks_org.append(p[0])
                        said += f" (the article names {p[0]}, also of that company)"
                else:
                    o = c.execute("SELECT e.name FROM links.news_ties t JOIN links.news_entities e USING (url_key, entity) "
                                  "WHERE t.url_key = %s AND t.entity_id = %s AND t.status = 'tied' LIMIT 1",
                                  (url_key, company)).fetchone()
                    if o:
                        marks_org.append(o[0])
                marks_org.append(cname)
                facts.append((cname, said))
            ctx = window(body, [name] + marks_org, most=3)
            if not ctx:
                skip("no sentence holds the name or the companies")
                continue
            ask = [{"text": "Is "}, {"text": name, "mark": "who"},
                   {"text": f" in this article the {name} the registers file as "}]
            for i, (cname, said) in enumerate(facts):
                ask += ([{"text": "; and as "}] if i else []) + [{"text": said + " of "}, {"text": cname, "mark": "org"}]
            ask += [{"text": f"? ({cands} register people carry the name.)"}]
            articles[url_key] = {"title": title, "site": host, "date": str(published or "")[:10], "body": body}
            per_host[host] = per_host.get(host, 0) + 1
            qs.append({"id": _qid("context", url_key, entity), "kind": "context", "label": "Who the article means",
                       "article": url_key, "ask": ask,
                       "context": marks(ctx, {"who": [name], "org": marks_org}),
                       "choices": CHOICES, "sides": {"conservative@1": "yes", "entity_id": gid}})
    name = set_name or next_name()
    out = {"set": name, "title": f"Who the article means, list {name[len(PREFIX):]} (context ties, conservative)",
           "about": ("Each question is a name the conservative context rule settled: the article names the person beside "
                     "two or more companies the register person directs or holds. Answer from the article only. "
                     "Nothing here is shown anywhere until you rule."),
           "made_by": "links.context_review", "skipped": skipped, "articles": articles, "questions": qs}
    REVIEW.mkdir(parents=True, exist_ok=True)
    (REVIEW / f"{name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=0, default=str))
    res = {"set": name, "questions": len(qs), "skipped": skipped}
    log(json.dumps(res))
    return res


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["build"]:
        build(int(argv[argv.index("--n") + 1]) if "--n" in argv else N,
              argv[argv.index("--name") + 1] if "--name" in argv else None)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
