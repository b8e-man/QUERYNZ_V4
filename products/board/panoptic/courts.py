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

import re

from products.board import db
from products.board.panoptic.domain import Domain, Filter, Name, Story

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
    if shas:
        for p in db.rows(conn, "select key, document from pub.court_people where document = any(%s)"
                               " and not coalesce(suppressed, false)", (shas,)):
            people.setdefault(p["document"], []).append(p["key"])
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
            section=court_label(j.get("court"), j.get("court_name"), j.get("citation")), names=names_of(ps),
            source=link, source_label=label, connections=sum(counts.get(r, 0) for r in refs_of[j["key"]]),
            tags=tuple(t for t in (("court", j.get("court") or ""), ("kind", j.get("kind") or "")) if t[1]),
            inspect=f"court_judgments:{j['key']}"))
    return out


def court_choices(conn=None) -> list:
    return list(COURTS)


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
    key="courts", label="Courts", date_column="pub.court_judgments.judgment_date", stories=stories,
    filters=(Filter("court", "Court", "choice", court_choices), Filter("kind", "Kind of case", "choice", kind_choices)),
    limits=LIMITS, sections=tuple(n for _, n in COURTS) + ("Māori Land Court",))
