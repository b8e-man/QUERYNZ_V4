"""Panoptic's courts domain: a story is one judgment or decision (docs/research/panoptic-plan-2026-12-04.md).

Reads `pub.court_judgments` (one row per judgment document), its parties (`pub.court_judgment_parties`), the case page
where the Supreme Court publishes one (`pub.court_cases`, for a case name) and, for the connections count only, the
people the text reader found in the document (`pub.court_people`). A story is placed by `judgment_date`, the date the
document states (else the provider's), measured on 4 December 2026 as the one date the view fills for nearly every row
(about 1.6% blank, none after today).

Suppression (hard limit 16): the lane publishes a name a suppression covers as NULL and flags the row (`withheld` on a
party, `suppressed` on a text-reader name, `names_withheld` on the judgment, `suppression` on a case page). A withheld
party reads "[name suppressed]" in the headline and is never a `Name`; an anonymised party (the court's own "[A]") is
printed as the court printed it but is not a `Name` either (the names register marks it suppressed). A judgment that
withholds names offers no source link (as `panes.source_link`), and its heading is neither shown nor searched. No
courts view carries an address (hard limit 15: the lane keeps identifiers in `courts_private`)."""
from __future__ import annotations

import datetime as dt
import re

from products.board import db
from products.board.panoptic.domain import Domain, Filter, Inspection, Line, Name, Story

#: the court codes the neutral citations use, and the heading each takes on the front page; a code missing here
#: shows the view's own court name, else the code
COURTS = (
    ("NZSC", "Supreme Court"), ("NZCA", "Court of Appeal"), ("NZHC", "High Court"),
    ("NZEmpC", "Employment Court"), ("NZDC", "District Court"), ("NZFC", "Family Court"), ("NZYC", "Youth Court"),
    ("NZEnvC", "Environment Court"), ("NZACC", "District Court (ACC appeals)"), ("NZCorC", "Coroners Court"),
    ("NZERA", "Employment Relations Authority"), ("NZIPT", "Immigration and Protection Tribunal"),
    ("NZARLA", "Alcohol Regulatory and Licensing Authority"), ("NZTT", "Tenancy Tribunal"), ("NZDT", "Disputes Tribunal"),
    ("NZHRRT", "Human Rights Review Tribunal"), ("NZREADT", "Real Estate Agents Disciplinary Tribunal"),
    ("NZTDT", "Teachers Disciplinary Tribunal"), ("NZHPDT", "Health Practitioners Disciplinary Tribunal"),
    ("NZLCDT", "Lawyers and Conveyancers Disciplinary Tribunal"),
    ("NZIACDT", "Immigration Advisers Complaints and Disciplinary Tribunal"),
    ("NZLCRO", "Legal Complaints Review Officer"), ("NZPSPLA", "Private Security Personnel Licensing Authority"),
    ("NZSSAA", "Social Security Appeal Authority"), ("NZSAAA", "Student Allowance Appeal Authority"),
    ("NZLVT", "Land Valuation Tribunal"), ("NZWHT", "Weathertight Homes Tribunal"), ("NZRA", "Review Authority"),
)
COURT_NAME = {c.upper(): n for c, n in COURTS}

#: the kind of case: a criminal number (CRI-) or a sentence or conviction in the outcome; an employment court's or
#: authority's; a civil number (CIV-); else not stated (an appellate number, CA123/2026 or SC 12/2026, does not say)
KINDS = (("criminal", "Criminal"), ("employment", "Employment"), ("civil", "Civil"), ("not stated", "Kind not stated"))
KIND_SQL = ("(case when exists (select 1 from unnest(j.case_numbers) n where n ~* '^CRI')"
            " or exists (select 1 from unnest(j.outcome) o where o ~* '^(sentence|convict)') then 'criminal'"
            " when upper(j.court) in ('NZERA', 'NZEMPC') then 'employment'"
            " when exists (select 1 from unnest(j.case_numbers) n where n ~* '^CIV') then 'civil'"
            " else 'not stated' end)")

SUPPRESSED_NAME = "[name suppressed]"
NO_SOURCE_WITHHELD = "source not opened: the judgment withholds names it prints"

CLAIMANT = re.compile(r"appellant|applicant|plaintiff|prosecutor|claimant|informant|complainant|petitioner", re.I)
ANSWERING = re.compile(r"respondent|defendant|accused|opponent", re.I)
ORGANISATION = re.compile(r"\b(limited|ltd|incorporated|inc|trust|trustees?|council|ministry|department|commissioner|"
                          r"authority|board|bank|company|corporation|society|union|crown|police|attorney-general|"
                          r"chief executive|registrar|tribunal|agency|commission|group|holdings|partnership|lp)\b", re.I)


def court_label(code: str, name: str = "", citation: str = "") -> str:
    code = (code or "").strip()
    if not code and not (name or "").strip() and re.search(r"\bMB\b", citation or ""):
        return "Māori Land Court"        # a minute book citation ("Taitokerau MB"): the view states no court
    if code.upper() in COURT_NAME:
        return COURT_NAME[code.upper()]
    name = (name or "").strip()
    return name.title() if name else (code or "Court not stated")


def like(text: str) -> str:
    """A LIKE pattern matching `text` anywhere, its own wildcards taken literally."""
    return "%" + re.sub(r"([\\%_])", r"\\\1", text.strip()) + "%"


def query(since, until, f: dict, limit: int) -> tuple[str, list]:
    """The judgments in the window, filtered; every value a parameter."""
    where, params = ["j.judgment_date between %s and %s"], [since, until]
    court = (f.get("court") or "").strip()
    if court:
        where.append("upper(j.court) = upper(%s)")
        params.append(court)
    kind = (f.get("kind") or "").strip()
    if kind:
        where.append(KIND_SQL + " = %s")
        params.append(kind)
    name = (f.get("name") or "").strip()
    if name:
        where.append("exists (select 1 from pub.court_judgment_parties p where p.judgment = j.key"
                     " and not coalesce(p.withheld, false) and not coalesce(p.anonymised, false) and p.name ilike %s)")
        params.append(like(name))
    counsel = (f.get("counsel") or "").strip()
    if counsel:
        # counsel as the judgment prints them ("M J Lillico"): no register of lawyers is held yet
        where.append("exists (select 1 from pub.court_people cp where cp.document = j.document and cp.role = 'counsel'"
                     " and not coalesce(cp.suppressed, false) and cp.name ilike %s)")
        params.append(like(counsel))
    judge = (f.get("judge") or "").strip()
    if judge:
        # a judge the judgments register joined (registers/courts/judges.py) who sat on the judgment: the judgment
        # names the judge and its own list of judges prints the judge's surname, as the inspector's "sat on"
        where.append("exists (select 1 from pub.court_judge_mentions m join pub.court_people jp on jp.key = m.person"
                     " join pub.court_judges cj on cj.key = m.judge where m.judge = %s and m.outcome = 'joined'"
                     " and jp.role = 'judge' and jp.document = j.document"
                     " and j.judges ilike '%%' || regexp_replace(cj.name, '^.*\\s', '') || '%%')")
        params.append(judge)
    place = (f.get("place") or "").strip()
    if place:
        where.append("j.registry ilike %s")
        params.append(like(place))
    word = (f.get("q") or "").strip()
    if word:
        # a heading is searched only where the judgment withholds no name: a match would point at a hidden one
        where.append("(j.citation ilike %s or array_to_string(j.outcome, ' ') ilike %s"
                     " or (not coalesce(j.names_withheld, false) and j.heading ilike %s))")
        params += [like(word)] * 3
    # one story per citation: a judgment the court reissued is held as two documents (about 6% of 2026's citations)
    sql = ("select * from (select distinct on (coalesce(j.citation, j.key))"
           " j.key, j.citation, j.court, j.court_name, j.case_numbers, j.judgment_date, j.judges, j.heading,"
           " j.outcome, j.names_withheld, j.suppression, j.document, j.page, j.source_url, j.case_slug, "
           + KIND_SQL + " as kind,"
           " c.case_name, c.suppression as case_suppressed"
           " from pub.court_judgments j"
           " left join lateral (select cc.case_name, cc.suppression from pub.court_cases cc"
           " where j.case_slug is not null and cc.case_slug = j.case_slug limit 1) c on true"
           " where " + " and ".join(where) +
           " order by coalesce(j.citation, j.key), j.names_withheld desc nulls last, j.judgment_date desc, j.key) s"
           " order by s.judgment_date desc, s.key limit %s")
    params.append(int(limit))
    return sql, params


def side(role: str) -> int:
    role = role or ""
    if ANSWERING.search(role):
        return 2
    return 1 if CLAIMANT.search(role) else 0


def shown_name(p: dict) -> str:
    """The name as the headline prints it: a withheld (or blank) name never."""
    if p.get("withheld") or not (p.get("name") or "").strip():
        return SUPPRESSED_NAME
    return " ".join(str(p["name"]).split())[:90]


def versus(parties: list) -> str:
    """'A v B' from the parties in caption order: the first claimant against the first answering party, 'and others'
    where a side has more; without roles that sort, the first two in order."""
    if not parties:
        return ""
    one = [p for p in parties if side(p.get("role")) == 1]
    two = [p for p in parties if side(p.get("role")) == 2]
    if not one or not two:
        one, two = parties[:1], parties[1:2]

    def part(group):
        if not group:
            return ""
        names = []
        for p in group:
            n = shown_name(p)
            if n not in names:
                names.append(n)
        return names[0] + (" and others" if len(names) > 1 else "")
    a, b = part(one), part(two)
    return f"{a} v {b}" if a and b else a or b


def headline(j: dict, parties: list) -> str:
    v = versus(parties)
    if v:
        return v
    if j.get("case_name") and not j.get("case_suppressed"):
        return " ".join(str(j["case_name"]).split())[:160]
    if j.get("heading") and not j.get("names_withheld") and not j.get("suppression"):
        return " ".join(str(j["heading"]).split())[:160]
    return f"Judgment {j['citation']}" if j.get("citation") else "Judgment (no citation read)"


def blurb(j: dict) -> str:
    section = court_label(j.get("court"), j.get("court_name"), j.get("citation"))
    kind = j.get("kind") if j.get("kind") != "not stated" else ""
    outcome = "; ".join(o for o in (j.get("outcome") or []) if o)
    first = " · ".join(x for x in (section, kind, outcome or "outcome not read") if x)
    judges = " ".join(str(j.get("judges") or "").split())[:120]
    second = " · ".join(x for x in (j.get("citation") or "citation not read", judges) if x)
    return first + "\n" + second


def names_of(parties: list) -> tuple:
    out = []
    for p in parties:
        if p.get("withheld") or p.get("anonymised") or not (p.get("name") or "").strip():
            continue
        text = " ".join(str(p["name"]).split())
        if any(n.text == text for n in out):
            continue
        kind = "organisation" if p.get("crown") or ORGANISATION.search(text) else "person"
        out.append(Name(text, kind, f"court_judgment_parties:{p['key']}"))
        if len(out) == 8:
            break
    return tuple(out)


def judges_named(conn, shas: list) -> list:
    """The judges each document names that are joined to one judge (registers/courts/judges.py): document, judge,
    judge_name, the name as printed; [] before the lane publishes them."""
    if not shas or not db.has_relation(conn, "pub", "court_judge_mentions"):
        return []
    return db.rows(conn, "select p.document, p.key as person, p.name as printed, m.judge, m.judge_name, m.outcome, "
                         "m.candidates from pub.court_people p join pub.court_judge_mentions m on m.person = p.key "
                         "where p.document = any(%s) and p.role = 'judge'", (list(shas),))


def judge_names(rows: list, bench=None) -> tuple:
    """The judges who sat on the judgment (its caption's judges print them), joined, as names, once each, by their full
    names: a watched judge finds the judgments they sat on, not every one that cites them."""
    out, seen = [], set()
    for r in rows:
        if r.get("judge") and r["judge"] not in seen and sat_on({"printed": r.get("printed"), "judges": bench}):
            seen.add(r["judge"])
            out.append(Name(r["judge_name"], "person", f"court_judges:{r['judge']}"))
    return tuple(out)


def _documents(conn, shas) -> dict:
    """{sha: status} from the store's own reader (document.statuses); {} when it cannot be read here."""
    try:
        from products.board import document
        return document.statuses(conn, shas)
    except Exception:  # noqa: BLE001 — a closed store leaves every source to the publisher's address
        return {}


def source(j: dict, docs: dict) -> tuple[str, str]:
    """(link, label): the captured judgment on the board, else the publisher's copy; none where names are withheld."""
    if j.get("names_withheld"):
        return "", NO_SOURCE_WITHHELD
    st = docs.get(j.get("document") or "")
    if st and st.get("state") == "served":
        from products.board import document
        return document.href(j["document"], st.get("kind"), j.get("page")), "judgment (captured copy)"
    if j.get("source_url"):
        return str(j["source_url"]), "judgment (the publisher's copy)"
    return "", (st or {}).get("why") or "document not held here"


def connections(conn, refs: list) -> dict:
    """{ref: confirmed links} for every ref, in one query."""
    refs = sorted(set(refs))
    if not refs:
        return {}
    got = db.rows(conn, "select r, count(*) as n from ("
                        "select row_a as r from pub.links where grade = 'confirmed' and row_a = any(%s)"
                        " union all select row_b from pub.links where grade = 'confirmed' and row_b = any(%s)) x group by r",
                  (refs, refs))
    return {g["r"]: int(g["n"]) for g in got}


def stories(conn, since, until, f: dict, limit: int) -> list:
    f = f or {}
    sql, params = query(since, until, f, limit)
    judgments = db.rows(conn, sql, params)
    if not judgments:
        return []
    keys = [j["key"] for j in judgments]
    parties: dict = {}
    for p in db.rows(conn, "select key, judgment, position, role, name, withheld, anonymised, crown"
                           " from pub.court_judgment_parties where judgment = any(%s) order by judgment, position", (keys,)):
        parties.setdefault(p["judgment"], []).append(p)
    shas = [j["document"] for j in judgments if j.get("document")]
    people: dict = {}
    judges: dict = {}
    if shas:
        for p in db.rows(conn, "select key, document from pub.court_people where document = any(%s)"
                               " and not coalesce(suppressed, false)", (shas,)):
            people.setdefault(p["document"], []).append(p["key"])
        for p in judges_named(conn, shas):
            judges.setdefault(p["document"], []).append(p)
    refs_of = {j["key"]: [f"courts:{p['key']}" for p in parties.get(j["key"], []) if not p.get("withheld")]
               + [f"courts:{k}" for k in people.get(j.get("document"), [])] for j in judgments}
    counts = connections(conn, [r for rs in refs_of.values() for r in rs])
    docs = _documents(conn, shas)
    out = []
    for j in judgments:
        ps = parties.get(j["key"], [])
        link, label = source(j, docs)
        out.append(Story(
            key=j["key"], on=j["judgment_date"], headline=headline(j, ps), blurb=blurb(j),
            section=court_label(j.get("court"), j.get("court_name"), j.get("citation")),
            names=names_of(ps) + judge_names(judges.get(j.get("document"), []), j.get("judges")),
            source=link, source_label=label, connections=sum(counts.get(r, 0) for r in refs_of[j["key"]]),
            tags=tuple(t for t in (("court", j.get("court") or ""), ("kind", j.get("kind") or "")) if t[1]),
            inspect=f"court_judgments:{j['key']}"))
    return out


#: the text reader's roles, in the inspector's order, each with its heading
ROLES = (("judge", "Judges"), ("party", "Parties named"), ("counsel", "Counsel"), ("witness", "Witnesses"),
         ("company", "Companies"), ("agency", "Agencies and public bodies"), ("other", "Others named"))
#: what the courts profiles list for a judgment that no reader extracts yet (docs/research/what-each-profile-extracts.md)
NOT_READ = ("Subjects, quotes, charges, sentences, and who was awarded what are not extracted from court documents yet: "
            "the amounts above are found by their shape with the words beside them, not tied to a party. The text "
            "reader reads the people and bodies named, their roles and a summary.")


SENSE_ORDER = ("damages", "compensation", "reparation", "fine", "penalty", "remuneration", "costs", "disbursements",
               "interest", "debt", "price", "security")


def _dollars(normal: str) -> str:
    n = float(normal)
    return f"${n:,.2f}".replace(".00", "") if n != int(n) else f"${int(n):,}"


def cited_and_stated(conn, sha: str, own: str) -> list:
    """The text items by shape (pub.court_text_items, textitems.py): the money first (ordered or awarded, then the
    rest, by sense), the Acts with the sections the text ties to each, the cases cited (each opening the judgment
    where the lane holds it; the judgment's own citation left out) and the law reports. No model, no name."""
    if not sha:
        return []
    if not db.has_relation(conn, "pub", "court_text_items"):     # published at the courts load after the release
        return [("What it cites and states", (Line("not read yet: the next load of the courts lane reads it"),))]
    rows = db.rows(conn, "select kind, value, normal, detail, ordered, times, page from pub.court_text_items "
                         "where document = %s order by key", (sha,))
    if not rows:
        return [("What it cites and states", (Line("not read yet: the next load of the courts lane reads it"),))]
    by: dict = {}
    for r in rows:
        by.setdefault(r["kind"], []).append(r)
    out = []
    money = sorted(by.get("amount", []), key=lambda r: (not r["ordered"], SENSE_ORDER.index(r["detail"])
                                                       if r["detail"] in SENSE_ORDER else len(SENSE_ORDER), -float(r["normal"])))
    if money:
        out.append(("Amounts", tuple(Line(_dollars(r["normal"]), " · ".join(x for x in (
            ("ordered or awarded" if r["ordered"] else ""), r["detail"] or "sense not stated",
            f"p. {r['page']}" + (f", {r['times']} times" if r["times"] > 1 else "")) if x)) for r in money)))
    acts = by.get("statute", [])
    sections: dict = {}
    for r in by.get("section", []):
        sections.setdefault(r["detail"], []).append(r["normal"])
    if acts or sections:
        lines = [Line(r["normal"], (f"s {', '.join(sections.pop(r['normal']))} · " if r["normal"] in sections else "")
                      + f"{r['times']} mention{'s' if r['times'] != 1 else ''}") for r in sorted(acts, key=lambda r: -r["times"])]
        for act, secs in sections.items():
            lines.append(Line(act or "sections, the Act not named in the sentence", "s " + ", ".join(secs[:30])
                              + (f" and {len(secs) - 30} more" if len(secs) > 30 else "")))
        out.append(("Acts and sections", tuple(lines)))
    cases = [r for r in by.get("case_cited", []) if r["normal"] != own]
    if cases:
        held = {r["citation"]: r["key"] for r in db.rows(
            conn, "select distinct on (citation) citation, key from pub.court_judgments where citation = any(%s) "
                  "and not names_withheld order by citation, key", ([r["normal"] for r in cases],))}
        out.append(("Cases cited", tuple(Line(r["normal"], (f"{r['times']} times" if r["times"] > 1 else "")
                                              + ("" if r["normal"] in held else (" · " if r["times"] > 1 else "") + "not held"),
                                              ref=f"court_judgments:{held[r['normal']]}" if r["normal"] in held else "")
                                         for r in sorted(cases, key=lambda r: -r["times"]))))
    reports = by.get("report_cited", [])
    if reports:
        out.append(("Law reports cited", tuple(Line(r["normal"], f"{r['times']} times" if r["times"] > 1 else "")
                                               for r in sorted(reports, key=lambda r: -r["times"]))))
    dates = by.get("date", [])
    if dates:
        span = sorted(r["normal"] for r in dates)
        out.append(("Dates stated", (Line(f"{len(dates)} dates, {span[0]} to {span[-1]}"),)))
    return out


def _when(d) -> str:
    return f"{d.day} {d:%B %Y}" if d else ""


def inspect(conn, ref: str) -> Inspection | None:
    """The judgment as a document: what it decided, who it names and in what role (the text reader's people, each
    opening its row), the parties as captioned, the case page, what is not read yet and how it was read. A withheld
    name is "[name suppressed]" and opens nothing (hard limit 16); no identifier is shown (they stay private)."""
    view, _, key = ref.partition(":")
    if view == "court_judges":
        return judge_inspection(conn, key)
    if view != "court_judgments":
        return None                             # any other row (a party, a case page) opens whole: record.inspect
    got = db.rows(conn, "select key, citation, court, court_name, case_numbers, judgment_date, judges, heading, outcome, "
                        "paragraphs, suppression, suppression_kinds, names_withheld, case_slug, document, page, source_url, "
                        "read_from, reader, profile, profile_version from pub.court_judgments where key = %s", (key,))
    if not got:
        return Inspection(title=ref, why="no judgment with this key in pub.court_judgments: it has moved or been withdrawn")
    j = got[0]
    parties = db.rows(conn, "select key, position, role, name, withheld, anonymised, crown, capacity "
                            "from pub.court_judgment_parties where judgment = %s order by position", (key,))
    title = headline(j, parties)
    sha = j.get("document") or ""
    doc = (db.rows(conn, "select kind, summary, pages, text_chars, model, model_reader, profile, profile_version, read_from "
                         "from pub.court_documents where document = %s order by loaded_at desc limit 1", (sha,)) or [{}])[0] if sha else {}
    people = db.rows(conn, "select key, name, kind, role, role_text, for_party, page, suppressed from pub.court_people "
                           "where document = %s order by page, key", (sha,)) if sha else []
    case = (db.rows(conn, "select key, url, case_name, summary, result, date_of_hearing, suppression from pub.court_cases "
                          "where case_slug = %s limit 1", (j["case_slug"],)) or [None])[0] if j.get("case_slug") else None
    counts = connections(conn, [f"courts:{p['key']}" for p in people if not p.get("suppressed")]
                         + [f"courts:{p['key']}" for p in parties if not p.get("withheld")])

    def linked(n: int) -> str:
        return f" · {n} confirmed link{'s' if n != 1 else ''}" if n else ""

    decided = []
    if doc.get("summary") and not j.get("names_withheld"):
        decided.append(Line(doc["summary"], "the text reader's summary"))
    elif doc.get("summary"):                    # a model's sentence may carry a name the judgment withholds (limit 16)
        decided.append(Line("summary not shown: the judgment withholds names"))
    decided += [Line(o, "outcome") for o in (j.get("outcome") or []) if o]
    if j.get("judges"):                         # each judge a line of their own, opening as a name (8 December 2026)
        decided += [Line(x, "judge", kind="person") for x in
                    (j["judges"] if isinstance(j["judges"], list) else [str(j["judges"])]) if x]
    if j.get("case_numbers"):
        decided.append(Line(", ".join(j["case_numbers"]), "case numbers"))
    sup = j.get("suppression")
    kinds = [k for k in (j.get("suppression_kinds") or []) if k]
    decided.append(Line(("suppression: " + (", ".join(kinds) if kinds else "yes")) if sup else "no suppression stated",
                        "names withheld in this view" if j.get("names_withheld") else ""))
    size = [x for x in (f"{j['paragraphs']} paragraphs" if j.get("paragraphs") else "",
                        f"{doc['pages']} pages" if doc.get("pages") else "") if x]
    if size:
        decided.append(Line(", ".join(size)))

    capt = []
    for p in parties:
        name = SUPPRESSED_NAME if p.get("withheld") else (p.get("name") or "")
        note = (p.get("role") or "") + (f", {p['capacity']}" if p.get("capacity") else "")
        note += linked(counts.get(f"courts:{p['key']}", 0))
        capt.append(Line(name, note, ref="" if p.get("withheld") or p.get("anonymised") else f"court_judgment_parties:{p['key']}"))

    sections = [("What it decided", tuple(decided)), ("Parties as captioned", tuple(capt))]
    joined = {r["person"]: r for r in judges_named(conn, [sha])} if sha else {}
    by_role: dict = {}
    for p in people:
        role = p.get("role") if p.get("role") in dict(ROLES) else "other"
        name = SUPPRESSED_NAME if p.get("suppressed") else (p.get("name") or "")
        note = (p.get("role_text") or "") + (f" (for {p['for_party']})" if p.get("for_party") else "")
        note += (" · " if note else "") + f"p. {p['page']}" + linked(counts.get(f"courts:{p['key']}", 0))
        jm = joined.get(p["key"])
        if role == "judge" and jm and jm.get("judge"):   # the judge by full name, opening every judgment it names
            by_role.setdefault(role, []).append(Line(jm["judge_name"], f"printed as {name} · {note}",
                                                     ref=f"court_judges:{jm['judge']}"))
            continue
        if role == "judge" and jm and jm.get("outcome") == "ambiguous":
            note += f" · {len(jm['candidates'])} judges of this name fit; not joined"
        by_role.setdefault(role, []).append(Line(name, note, ref="" if p.get("suppressed") else f"court_people:{p['key']}"))
    if people:
        sections += [(f"Named in the judgment: {label.lower()}", tuple(by_role[r])) for r, label in ROLES if r in by_role]
    else:
        sections.append(("Named in the judgment", (Line("not read yet: the text reader has no reading of this document"),)))

    if case:
        lines = [Line(x, what) for x, what in ((case.get("case_name"), "case name"), (case.get("result"), "result"),
                                               (case.get("summary"), "the case page's summary"),
                                               (_when(case.get("date_of_hearing")), "hearing")) if x]
        lines += [Line(l["label"] or l["href"], l.get("section") or "", href=l["href"] or "")
                  for l in db.rows(conn, "select label, section, href from pub.court_case_links where \"case\" = %s "
                                         "order by position", (case["key"],))]
        sections.append(("The case page", tuple(lines)))
    sections += cited_and_stated(conn, sha, j.get("citation") or "")
    sections.append(("Not extracted yet", (Line(NOT_READ),)))

    link, label = source(j, _documents(conn, [sha] if sha else []))
    links = ((label, link),) + ((("the case page (the court's site)", case["url"]),) if case and case.get("url") else ())
    return Inspection(title=title, when=" · ".join(x for x in (_when(j.get("judgment_date")), j.get("citation") or "",
                                                               court_label(j.get("court"), j.get("court_name"), j.get("citation"))) if x),
                      links=links, sections=tuple(sections))


JUDGE_LIMIT = 300


def judge_inspection(conn, key: str) -> Inspection:
    """A judge: the full name, the benches and their first notices, the Gazette notices, and the judgments that name
    the judge, newest first (registers/courts/judges.py; Arthur, 5 December 2026)."""
    got = db.rows(conn, "select key, name, benches, since, notices, mentions from pub.court_judges where key = %s", (key,))
    if not got:
        return Inspection(title=f"court_judges:{key}", why="no judge with this key: the judges are rebuilt at each courts load")
    jd = got[0]
    bench_word = {"senior": "High Court, Court of Appeal or Supreme Court", "associate": "associate judge of the High Court",
                  "district": "District Court (and its divisions), Employment or Māori Land Court"}
    benches = tuple(Line(bench_word.get(b, b), f"first notice {_when(d)}" if d else "already sitting when a notice named them")
                    for b, d in zip(jd["benches"] or [], jd["since"] or []))
    notices = tuple(Line(n["role"] or n["body"] or "a notice", _when(n["on"]), ref=f"gazette_appointments:{n['key']}")
                    for n in db.rows(conn, "select key, role, body, coalesce(starts_on, dated_on, published_on) as on "
                                           "from pub.gazette_appointments where key = any(%s) order by 4", (jd["notices"] or [],)))
    rows = db.rows(conn, "select distinct on (coalesce(j.citation, j.key)) j.key, j.citation, j.judgment_date, j.court, "
                         "j.court_name, j.heading, j.names_withheld, j.judges, p.name as printed "
                         "from pub.court_judge_mentions m join pub.court_people p on p.key = m.person "
                         "join pub.court_judgments j on j.document = p.document "
                         "where m.judge = %s order by coalesce(j.citation, j.key), j.judgment_date desc", (key,))
    rows.sort(key=lambda r: (r["judgment_date"] or dt.date.min), reverse=True)
    sat = [r for r in rows if sat_on(r)]
    cited = [r for r in rows if not sat_on(r)]

    def listed(group):
        lines = tuple(Line(r["citation"] or "citation not read",
                           " · ".join(x for x in (_when(r["judgment_date"]), court_label(r.get("court"), r.get("court_name"),
                                                                                         r.get("citation")),
                                                  f"printed as {r['printed']}") if x),
                           ref=f"court_judgments:{r['key']}", watch=("none",)) for r in group[:JUDGE_LIMIT])
        return lines + ((Line(f"and {len(group) - JUDGE_LIMIT} older"),) if len(group) > JUDGE_LIMIT else ())
    me = (Line(jd["name"], "watch the judge: the feed then follows the judgments they sat on",
               ref=f"court_judges:{key}"),)
    sections = (("The judge", me), ("Benches", benches),
                ("Judgments the judge sat on", listed(sat) or (Line("none held"),)),
                ("Judgments that cite or mention the judge", listed(cited) or (Line("none held"),)),
                ("The Gazette's notices", notices))
    return Inspection(title=jd["name"], when=f"sat on {len(sat)} judgments held · cited or mentioned in {len(cited)}",
                      sections=sections)


def sat_on(r: dict) -> bool:
    """The judge sat on the judgment when its own list of judges (the caption's coram) prints the name's surname."""
    words = re.sub(r"\s+(?:J|CJ|P|JA|ACJ)\.?$", "", " ".join((r.get("printed") or "").split()), flags=re.I).split()
    if not words:
        return False
    bench = r.get("judges")
    bench = " ".join(bench) if isinstance(bench, list) else str(bench or "")
    return re.search(rf"\b{re.escape(_fold(words[-1]))}\b", _fold(bench)) is not None


def _fold(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "")
    return re.sub(r"[’'ʼ‘`.]", "", "".join(c for c in s if not unicodedata.combining(c))).lower()


def court_choices(conn=None) -> list:
    return list(COURTS)


def judge_choices(conn=None) -> list:
    """[(key, "Full Name")] for each judge the register joined to at least one judgment, by surname; [] before the
    judges register is published. The view prints no surname: the name's last word sorts."""
    if conn is None or not db.has_relation(conn, "pub", "court_judges"):
        return []
    got = db.rows(conn, "select key, name from pub.court_judges where mentions > 0")
    return [(r["key"], r["name"]) for r in sorted(got, key=lambda r: ((r["name"] or "").split()[-1:], r["name"]))]


def kind_choices(conn=None) -> list:
    return list(KINDS)


LIMITS = ("Placed by the date the judgment states (judgment_date), else the provider's; about 1.6% of judgments state "
          "none and never appear. Judgments reach the estate days to weeks after they are given, so the newest week "
          "is thin (4 December 2026: 13 judgments dated the week of 30 November against about 100 a week in "
          "October); the courts' own publishing is incomplete (the District Court and the tribunals publish a "
          "fraction of their decisions); a judgment reissued as a second document is one story. The kind of case is "
          "read from the case number (CRI-, CIV-), a sentence in the outcome, or the employment court or authority; an appellate number does not say, so many Court of Appeal and Supreme Court judgments are "
          "'kind not stated'. A suppressed name reads [name suppressed] and a judgment that withholds names offers "
          "no source link. Connections count confirmed links of the parties and of the names the text reader found.")

DOMAIN = Domain(
    key="courts", label="Courts", inspect=inspect, group=False, date_column="pub.court_judgments.judgment_date", stories=stories,
    filters=(Filter("court", "Court", "choice", court_choices), Filter("kind", "Kind of case", "choice", kind_choices),
             Filter("judge", "Judge", "choice", judge_choices), Filter("counsel", "Counsel", "text")),
    limits=LIMITS, sections=tuple(n for _, n in COURTS) + ("Māori Land Court",))
