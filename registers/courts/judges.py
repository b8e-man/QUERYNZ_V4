"""The judges: a register of judges by their full names, made from the Gazette's appointment notices, and every judge a
judgment names joined to one of them (Arthur, 5 December 2026: "I see judges with last name only. why dont we have their
first names? can we get them? it would be good to be able to connect them accross cases"; "we dont need pre 2000
judges. yes let's build it").

A judgment prints its judges as the court's convention has it: "Glazebrook J", "Elias CJ", "Ellen France", "Judge P
Spiller", "Associate Judge Lester", "WOOLFORD J". It also names the judges of the courts below, so the citing court does
not say which bench a judge sat on; the printed title does:
    "X J", "X CJ", "X P", "X JA", "Justice X"   a judge of the High Court, Court of Appeal or Supreme Court (SENIOR)
    "Associate Judge X"                        an associate judge of the High Court (ASSOCIATE)
    "Judge X"                                  a District Court judge, in any of its divisions (Family, Youth,
                                               Environment), or an Employment or Māori Land Court judge (DISTRICT)
    a bare name ("Miller", "K J Phillips")      the citing court's bench: SENIOR or ASSOCIATE in the High Court, Court
                                               of Appeal and Supreme Court; DISTRICT in the others

The Gazette (`pub.gazette_appointments`, from 2000) names each appointment in full: "Ellen Dolour France", "The
Honourable Justice Geoffrey John Venning". A judge is one surname and one first given name; a mention is joined when
exactly one judge fits it: the same surname, a bench the judge was appointed to, a judgment dated no earlier than 120
days before the first notice of that bench (a notice can follow the warrant), and the printed initials or given names
agreeing. Two judges fitting is "ambiguous" and nothing is joined (never a guess); none is "no judge". A notice naming a
sitting judge by the way ("The Honourable Justice X, a member of the Council") says the judge sat, not since when: it
places the judge on the bench with no first date.

Nothing here reads a document: it matches rows two registers already hold. Rebuilt whole at every courts load, or alone:

    python -m registers.courts.judges --dry-run     the counts, nothing written
    python -m registers.courts.judges --publish     build courts.judges and courts.judge_mentions, publish the views
"""
from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import re
import sys
import unicodedata

SENIOR, ASSOCIATE, DISTRICT = "senior", "associate", "district"
LEAD = dt.timedelta(days=120)
SENIOR_COURTS = ("NZSC", "NZCA", "NZHC")
JUSTICE = re.compile(r"^(?:the\s+)?(?:right\s+)?(?:hon(?:ourable|\.)?\s+)?justice\s+", re.I)
TITLE_SUFFIX = re.compile(r"\s+(?:J|CJ|P|JA|ACJ)\.?$", re.I)
PARTICLES = {"van", "von", "de", "du", "da", "le", "la", "di", "der", "den", "te", "o"}
HONOURS = re.compile(r"^(?:the\s+)?(?:right\s+)?(?:hon(?:ourable|\.)?\s+)?(?:(?:dame|sir|justice|judge)\s+)*", re.I)


def fold(s: str) -> str:
    """Lower case, no accents or macrons, one kind of apostrophe gone: O’Regan, O'Regan and OREGAN meet."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"[’'ʼ‘`\-.]", "", s).lower().strip()


@dataclasses.dataclass(frozen=True)
class Printed:
    """A judge as a judgment prints it."""
    surname: str            # folded
    given: tuple            # folded given names printed whole ("ellen")
    initials: tuple         # folded initials ("p",)
    bench: tuple            # the benches the title allows
    head: str = ""          # printed as a court's head: "chief" ("Elias CJ"), "president" ("Cooke P"); only a judge a
                            # notice names so


def _surname_split(tokens: list) -> tuple:
    """(given tokens, surname) with a particle kept on the surname: "van Bohemen", "te Whata"."""
    if not tokens:
        return [], ""
    i = len(tokens) - 1
    while i > 0 and fold(tokens[i - 1]) in PARTICLES:
        i -= 1
    return tokens[:i], " ".join(tokens[i:])


def printed(name: str, court: str = "") -> Printed | None:
    """The judge a judgment prints, or None for what names nobody ("Chief Justice", "the Court")."""
    s = " ".join((name or "").replace(",", " ").split())
    if not s:
        return None
    low, head = s.lower(), ""
    if low.startswith("associate judge "):
        bench, s = (ASSOCIATE,), s[16:]
    elif JUSTICE.match(s):
        bench, s = (SENIOR,), JUSTICE.sub("", s)
    elif low.startswith("judge "):
        bench, s = (DISTRICT,), s[6:]
    elif TITLE_SUFFIX.search(s):
        suffix = TITLE_SUFFIX.search(s).group(0).strip().upper().rstrip(".")
        head = {"CJ": "chief", "ACJ": "chief", "P": "president"}.get(suffix, "")
        bench, s = ((SENIOR, DISTRICT) if head else (SENIOR,)), TITLE_SUFFIX.sub("", s)
    else:
        bench = (SENIOR, ASSOCIATE) if court in SENIOR_COURTS else (DISTRICT,)
    tokens = [t for t in s.split() if fold(t)]
    if not tokens or any(fold(t) in ("court", "justice", "chief", "tribunal", "registrar", "the") for t in tokens):
        return None
    given, surname = _surname_split(tokens)
    if not surname or len(fold(surname)) < 2:
        return None
    initials = tuple(fold(t) for t in given if len(fold(t)) == 1)
    whole = tuple(fold(t) for t in given if len(fold(t)) > 1)
    return Printed(fold(surname), whole, initials, bench, head)


@dataclasses.dataclass
class Judge:
    key: str
    name: str               # the fullest form the notices print
    surname: str            # folded
    given: tuple            # folded given names, in order
    since: dict             # bench → the first date it may be cited (None: on the bench, from no date known)
    notices: list           # the notices' keys
    heads: set = dataclasses.field(default_factory=set)   # "chief", "president": what a notice names the judge


def bench_of(text: str) -> tuple:
    """The benches an appointment notice's role and body name ("" for what is not a judge's)."""
    t = (text or "").lower()
    if "of the peace" in t or "court martial" in t or "courts martial" in t:
        return ()
    out = []
    if "associate judge" in t or "master of the high court" in t:
        out.append(ASSOCIATE)
    if re.search(r"supreme court|court of appeal|high court|\bjustice\b", t) and not re.search(
            r"associate judge|master of the high court", t):
        out.append(SENIOR)
    if re.search(r"district court|family court|youth court|environment (?:judge|court)|employment court|m[aā]ori land court"
                 r"|m[aā]ori appellate", t):
        out.append(DISTRICT)
    return tuple(out)


NEW_POST = re.compile(r"\b(?:to be|to an?|an? (?:acting |temporary |alternate )?(?:judge|member|associate|chair|president|"
                      r"permanent)|as an?)\b", re.I)


def prior(role: str) -> tuple:
    """The benches a notice's role says its appointee already holds: "High Court Judge a Judge of the Court of Appeal",
    "District Court Judge to a Judge of the High Court", "Retired Judge of the High Court an acting Judge"."""
    m = NEW_POST.search(role or "")
    lead = (role or "")[:m.start()] if m else ""
    if not re.search(r"judge|master|justice", lead, re.I):
        return ()
    return bench_of(lead)


def appointee(name: str) -> tuple:
    """(the name as printed, cleaned; given names; surname) of a notice's appointee, or () when it is no person's."""
    s = " ".join((name or "").replace(",", " ").split())
    s = HONOURS.sub("", s).strip()
    s = re.sub(r"\s+(?:QC|KC|Q\.C\.|K\.C\.|CNZM|DCNZM|KNZM|ONZM|MNZM)\b.*$", "", s, flags=re.I)
    tokens = s.split()
    if len(tokens) < 2 or not all(re.match(r"^[A-Za-zÀ-ž’'\-.]+$", t) for t in tokens):
        return ()
    given, surname = _surname_split(tokens)
    if not given:
        return ()
    return " ".join(tokens), tuple(fold(t) for t in given), fold(surname)


def judges_of(rows: list) -> list:
    """[Judge] from the appointment rows (dicts: key, name, role, body, on): one judge per surname and first given name."""
    by = {}
    for r in rows:
        bench = bench_of(f"{r.get('role') or ''} {r.get('body') or ''} {r.get('name') or ''}")
        who = appointee(r.get("name") or "")
        if not bench or not who:
            continue
        name, given, surname = who
        k = (surname, given[0])
        j = by.get(k)
        if j is None:
            j = by[k] = Judge(hashlib.sha256(f"{surname}|{given[0]}".encode()).hexdigest()[:12], name, surname, given, {}, [])
        if len(given) > len(j.given):
            j.name, j.given = name, given
        incidental = bool(re.match(r"^(?:the\s+)?(?:right\s+)?hon", r.get("name") or "", re.I)) and \
            "appointed" not in (r.get("action") or "")
        held = prior(r.get("role") or "")       # the benches the notice says the appointee already sat on
        on = None if incidental else r.get("on")
        for b in held:
            j.since[b] = None
        for b in bench:
            if b not in j.since:
                j.since[b] = on
            elif j.since[b] is not None and (on is None or on < j.since[b]):
                j.since[b] = on
        j.notices.append(r["key"])
        said = f"{r.get('role') or ''} {r.get('body') or ''}"
        if re.search(r"chief justice|chief (?:[a-z]+ )*judge", said, re.I):
            j.heads.add("chief")
        if re.search(r"president", said, re.I):
            j.heads.add("president")
    return list(by.values())


def fits(j: Judge, p: Printed, on: dt.date | None) -> bool:
    if j.surname != p.surname or (p.head and p.head not in j.heads):
        return False
    for b in p.bench:
        if b in j.since and (j.since[b] is None or on is None or on >= j.since[b] - LEAD):
            break
    else:
        return False
    if p.given and not (len(p.given) <= len(j.given) and all(g in j.given for g in p.given)
                        and p.given[0] == j.given[0]):
        return False
    if p.initials and tuple(g[:1] for g in j.given[:len(p.initials)]) != p.initials:
        return False
    return True


def index(judges: list) -> dict:
    out = {}
    for j in judges:
        out.setdefault(j.surname, []).append(j)
    return out


def match(idx: dict, name: str, court: str, on: dt.date | None) -> tuple:
    """(outcome, judge key or None, candidate keys): joined, ambiguous, no judge, not a judge's name."""
    p = printed(name, court)
    if p is None:
        return "not a name", None, ()
    got = [j for j in idx.get(p.surname, ()) if fits(j, p, on)]
    if len(got) == 1:
        return "joined", got[0].key, (got[0].key,)
    if got:
        return "ambiguous", None, tuple(sorted(j.key for j in got))
    return "no judge", None, ()


COURT = re.compile(r"\bNZ[A-Za-z]+\b")


def court_of(citation: str) -> str:
    m = COURT.search(citation or "")
    return m.group(0) if m else ""


# ── the database ──────────────────────────────────────────────────────────────────────────────────────────────────

APPOINTMENTS = ("select key, name, role, body, action, coalesce(starts_on, dated_on, published_on) as on "
                "from pub.gazette_appointments where (role ilike '%%judge%%' or body ilike '%%judge%%' "
                "or name ilike '%%justice %%' or role ilike '%%court%%' or body ilike '%%court%%')")
MENTIONS = "select key, name, citation, dated from courts.people where role = 'judge' and name is not null"


def read(conn) -> tuple:
    cur = conn.execute(APPOINTMENTS)
    cols = [d[0] for d in cur.description]
    rows = [dict(zip(cols, r)) for r in cur]
    judges = judges_of(rows)
    cur = conn.execute(MENTIONS)
    mentions = list(cur)
    return judges, mentions


def build(conn, log=print, write: bool = True) -> dict:
    judges, mentions = read(conn)
    idx = index(judges)
    counts, out = {}, []
    for key, name, citation, dated in mentions:
        outcome, judge, cands = match(idx, name, court_of(citation), dated)
        counts[outcome] = counts.get(outcome, 0) + 1
        out.append((key, judge, outcome, list(cands)))
    log(f"judges: {len(judges)} from the Gazette; mentions {len(mentions)}: "
        + ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda x: -x[1])))
    if write:
        import os
        here = os.path.dirname(os.path.abspath(__file__))
        conn.execute(open(os.path.join(here, "judges.sql"), encoding="utf-8").read())
        conn.execute("truncate courts.judges, courts.judge_mentions")
        with conn.cursor() as cur:
            with cur.copy("copy courts.judges (key, name, surname, given, benches, since, notices) from stdin") as cp:
                for j in judges:
                    benches = sorted(j.since)
                    cp.write_row((j.key, j.name, j.surname, list(j.given), benches,
                                  [j.since[b] for b in benches], j.notices))
            with cur.copy("copy courts.judge_mentions (person, judge, outcome, candidates) from stdin") as cp:
                for row in out:
                    cp.write_row(row)
    return counts


def refresh(conn, log=print) -> None:
    """The build and its views in one transaction, after a courts load; a failure is said and leaves the last build."""
    import os
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        with conn.transaction():
            build(conn, log)
            conn.execute(open(os.path.join(here, "judges_publish.sql"), encoding="utf-8").read())
    except Exception as e:                      # noqa: BLE001 — the judges never fail the courts load
        print(f"courts: the judges were not rebuilt: {type(e).__name__}: {e}", file=sys.stderr)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--publish", action="store_true")
    a = ap.parse_args(argv)
    from support import db
    with db.connect() as conn:
        if a.dry_run:
            build(conn, write=False)
            conn.rollback()
        elif a.publish:
            refresh(conn)
        else:
            ap.error("--dry-run or --publish")
    return 0


if __name__ == "__main__":
    sys.exit(main())
