"""A news name resolved by its article's context: connections read from an article, kept apart from the register's links
(cards/a-subject-register-the-news-reader-chooses-from.md, step 3; Arthur, 8 December 2026: "let's adopt a
conservative approach ... we need to be able to turn it off and we want a conservative version and a more aggressive
version"; "we just dont want to conflate these connections with registry entries").

    python -m links.context build [--mode conservative] [--limit N]   the mode's rows again, wiped and rebuilt
    python -m links.context switch off|conservative|aggressive          what pub.context_ties shows (default off)
    python -m links.context counts

What it is not. A row here is an inference from one article ("the article names this person beside two of the
companies they direct"), never a register entry, never a link: it is written to `links.context_ties` alone, never to
`pub.links`, `pub.groups` or `links.news_ties`, and nothing it decides feeds a links build or another context build
(no loop). Readers see it only through `pub.context_ties`, which is empty while the switch is off; every row there
carries `basis = 'article context'`, its mode and rule, and its evidence, so no surface can show it as a register fact.

conservative@2, the one mode built so far. For a person the news ties hold as "possible" (several register people of
the name):
  - the evidence for a candidate is a company the candidate is a director or shareholder of (their own rows in the
    companies register, current or ended within ten years before the article) that the same article names, tied by
    name to that company, or through a person the same article names, tied, who directs or holds the same company;
  - pieces are counted by the thing the article names: a company named is one piece, a person named is one piece
    however many of the candidate's companies they share, and a company named beside its director is one piece;
  - a candidate wins only with two or more pieces, while no other candidate of that name has any;
  - never on an article whose broad subjects are about crime, police, courts, law or justice (a wrong name there is
    the worst harm, and context makes a wrong tie look convincing); never a suppressed or unnamed person (only printed
    names are in the news ties at all);
  - it only turns a "possible" into "context-tied"; it never overrides a tie and never removes a candidate.
The rows of other modes are kept beside it, by mode, so the two can be compared before Arthur rules which may stand.
"""
from __future__ import annotations

import json
import sys
import time

MODES = ("conservative", "aggressive")
SWITCH = ("off",) + MODES
RULES = {"conservative": "conservative@2"}   # @2: pieces by the thing the article names, not by company
BASIS = "article context"
YEARS = 10
#: broad subjects that mark an allegation article (links.news_subjects, broad): none of these is ever resolved
ALLEGATION = r"(crime|police|court|justice|law\M)"
MIN_PIECES = {"conservative": 2}

DDL = """
CREATE UNLOGGED TABLE IF NOT EXISTS links.context_ties (
    url_key    text NOT NULL,
    entity     text NOT NULL,          -- the reading's own id, as in links.news_ties
    entity_id  text NOT NULL,          -- the candidate it settled on (one of the name's news_ties candidates)
    mode       text NOT NULL,          -- conservative | aggressive
    rule       text NOT NULL,          -- conservative@1 ...
    basis      text NOT NULL DEFAULT 'article context',
    pieces     integer NOT NULL,       -- independent pieces (things the article names)
    evidence   jsonb NOT NULL,         -- [{"company": entity_id, "via": "organisation" | person entity_id}]
    candidates integer NOT NULL,       -- how many the name had
    built_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (mode, url_key, entity)
);
CREATE TABLE IF NOT EXISTS links.context_switch (
    one   boolean PRIMARY KEY DEFAULT true CHECK (one),
    mode  text NOT NULL DEFAULT 'off' CHECK (mode IN ('off', 'conservative', 'aggressive')),
    set_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO links.context_switch (one) VALUES (true) ON CONFLICT DO NOTHING;
"""

#: the one door: empty while the switch is off, else the switched-on mode's rows only
PUBLISH = """
CREATE OR REPLACE VIEW pub.context_ties AS
SELECT t.url_key, t.entity, t.entity_id, t.mode, t.rule, t.basis, t.pieces, t.evidence, t.candidates, t.built_at
FROM links.context_ties t JOIN links.context_switch s ON s.mode = t.mode;
"""


def sources(pieces: dict) -> set:
    """The independent pieces: one per thing the article names. A company named counts once; a person named counts
    once however many of the candidate's companies they share (a mayor and the council's two companies are one piece,
    not two)."""
    return {company if via == "organisation" else via for company, via in pieces.items()}


def decide(evidence: dict, candidates: list, mode: str = "conservative") -> tuple | None:
    """The candidate a name settles on, or None. `evidence` is {candidate: {company: via}} for one name in one
    article; `candidates` every candidate of the name. conservative: exactly one candidate has any evidence, and it
    has MIN_PIECES independent pieces or more (sources)."""
    if mode != "conservative":
        raise ValueError(f"mode not built: {mode}")
    having = [c for c in candidates if evidence.get(c)]
    if len(having) != 1:
        return None
    won = having[0]
    pieces = evidence[won]
    if len(sources(pieces)) < MIN_PIECES[mode]:
        return None
    return won, [{"company": k, "via": v} for k, v in sorted(pieces.items())]


GATHER = """
-- the names to settle: a person the news ties hold as possible, in an article that is no allegation article
CREATE TEMP TABLE cx_names AS
SELECT t.url_key, t.entity, t.entity_id, e.published_at
FROM links.news_ties t JOIN links.news_entities e USING (url_key, entity)
WHERE t.status = 'possible' AND e.kind = 'person'
  AND t.url_key IN (SELECT url_key FROM links.news_subjects WHERE broad GROUP BY 1
                    HAVING bool_and(subject !~ %(alleg)s))
  {limit};
CREATE INDEX ON cx_names (entity_id);
CREATE INDEX ON cx_names (url_key);
ANALYZE cx_names;
-- every candidate's companies: their own director and shareholder rows, by the company's group (else its own ref)
CREATE TEMP TABLE cx_assoc AS
SELECT DISTINCT g.group_id::text AS entity_id, coalesce(cg.group_id::text, r.entity_ref) AS company, r.ended_on
FROM (SELECT DISTINCT entity_id FROM cx_names) c
JOIN pub.groups g ON g.group_id::text = c.entity_id
JOIN links.rows r ON r.ref = g.row_key AND r.view IN ('directors', 'shareholders') AND r.entity_ref LIKE 'companies:companies/%%'
LEFT JOIN pub.groups cg ON cg.row_key = r.entity_ref;
CREATE INDEX ON cx_assoc (entity_id);
CREATE INDEX ON cx_assoc (company);
ANALYZE cx_assoc;
-- the article's other names, tied (by name or by office) to one entity
CREATE TEMP TABLE cx_ctx AS
SELECT t.url_key, t.entity, t.entity_id, e.kind
FROM links.news_ties t JOIN links.news_entities e USING (url_key, entity)
WHERE t.status = 'tied' AND t.url_key IN (SELECT DISTINCT url_key FROM cx_names);
CREATE INDEX ON cx_ctx (url_key, entity_id);
ANALYZE cx_ctx;
-- the pieces: a company of the candidate the article names, or one a tied person of the article directs or holds
CREATE TEMP TABLE cx_pieces AS
SELECT n.url_key, n.entity, n.entity_id AS candidate, a.company, 'organisation' AS via
FROM cx_names n JOIN cx_assoc a ON a.entity_id = n.entity_id
JOIN cx_ctx x ON x.url_key = n.url_key AND x.entity_id = a.company AND x.kind = 'organisation'
WHERE a.ended_on IS NULL OR n.published_at IS NULL OR a.ended_on >= (n.published_at - make_interval(years => %(years)s))::date
UNION
SELECT n.url_key, n.entity, n.entity_id, a.company, x.entity_id
FROM cx_names n JOIN cx_assoc a ON a.entity_id = n.entity_id
JOIN cx_assoc b ON b.company = a.company AND b.entity_id <> n.entity_id
JOIN cx_ctx x ON x.url_key = n.url_key AND x.entity_id = b.entity_id AND x.kind = 'person' AND x.entity <> n.entity
WHERE (a.ended_on IS NULL OR n.published_at IS NULL OR a.ended_on >= (n.published_at - make_interval(years => %(years)s))::date)
  AND (b.ended_on IS NULL OR n.published_at IS NULL OR b.ended_on >= (n.published_at - make_interval(years => %(years)s))::date);
"""


def build(mode: str = "conservative", limit: int = None, log=print) -> dict:
    """The mode's rows again: wipes that mode's rows, gathers the pieces, decides each name. Reads links.news_ties,
    links.news_entities, links.news_subjects, links.rows and pub.groups; writes links.context_ties alone."""
    from support import db
    if mode not in RULES:
        raise SystemExit(f"mode not built yet: {mode}")
    t0 = time.monotonic()
    with db.connect(db.OWNER_KEY, "querynz_v4") as conn:
        conn.execute("SET statement_timeout = 0")
        conn.execute(DDL)
        for stmt in GATHER.replace("{limit}", f"LIMIT {int(limit)}" if limit else "").split(";\n"):
            if stmt.strip() and not all(x.strip().startswith("--") for x in stmt.strip().splitlines()):
                t1 = time.monotonic()
                conn.execute(stmt, {"alleg": ALLEGATION, "years": YEARS})
                log(f"  {stmt.strip().splitlines()[-1][:60] if stmt.strip().startswith('--') else stmt.strip()[:60]} "
                    f"{time.monotonic() - t1:.0f} s")
        names = conn.execute("SELECT count(DISTINCT (url_key, entity)) FROM cx_names").fetchone()[0]
        cands: dict = {}
        for u, e, c in conn.execute("SELECT url_key, entity, entity_id FROM links.news_ties WHERE status = 'possible' "
                                    "AND (url_key, entity) IN (SELECT DISTINCT url_key, entity FROM cx_pieces)").fetchall():
            cands.setdefault((u, e), []).append(c)
        ev: dict = {}
        for u, e, c, company, via in conn.execute("SELECT url_key, entity, candidate, company, via FROM cx_pieces").fetchall():
            ev.setdefault((u, e), {}).setdefault(c, {})
            ev[(u, e)][c].setdefault(company, via)
        out, one_piece, contested = [], 0, 0
        for k, evidence in ev.items():
            got = decide(evidence, cands.get(k, []), mode)
            if got:
                won, pieces = got
                out.append((k[0], k[1], won, mode, RULES[mode], BASIS,
                            len(sources({p["company"]: p["via"] for p in pieces})), json.dumps(pieces), len(cands[k])))
            elif sum(1 for c in evidence if evidence[c]) > 1:
                contested += 1
            else:
                one_piece += 1
        conn.execute("DELETE FROM links.context_ties WHERE mode = %s", (mode,))
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO links.context_ties (url_key, entity, entity_id, mode, rule, basis, pieces, evidence, "
                            "candidates) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)", out)
        conn.execute(PUBLISH)
        conn.commit()
    res = {"mode": mode, "names": names, "with_any_piece": len(ev), "settled": len(out), "one_piece_only": one_piece,
           "evidence_for_two_or_more": contested, "seconds": round(time.monotonic() - t0, 1)}
    log(json.dumps(res))
    return res


def switch(mode: str) -> str:
    from support import db
    if mode not in SWITCH:
        raise SystemExit(f"switch: one of {', '.join(SWITCH)}")
    with db.connect(db.OWNER_KEY, "querynz_v4") as conn:
        conn.execute(DDL)
        conn.execute("UPDATE links.context_switch SET mode = %s, set_at = now()", (mode,))
        conn.execute(PUBLISH)
        conn.commit()
    return mode


def counts() -> dict:
    from support import db
    with db.connect(db.OWNER_KEY, "querynz_v4") as conn:
        conn.execute(DDL)
        by = dict(conn.execute("SELECT mode, count(*) FROM links.context_ties GROUP BY 1").fetchall())
        on = conn.execute("SELECT mode FROM links.context_switch").fetchone()[0]
        conn.commit()
    return {"switch": on, "rows": by}


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] == ["build"]:
        mode = argv[argv.index("--mode") + 1] if "--mode" in argv else "conservative"
        build(mode, int(argv[argv.index("--limit") + 1]) if "--limit" in argv else None)
        return 0
    if argv[:1] == ["switch"] and len(argv) == 2:
        print(switch(argv[1]))
        return 0
    if argv[:1] == ["counts"]:
        print(json.dumps(counts()))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
