"""Panoptic's Gazette domain: a story is one notice (docs/research/panoptic-plan-2026-12-04.md).

Reads `pub.gazette_notices` and the typed tables the lane reads a notice into (liquidations and their liquidators,
company notices and their receivers or administrators, bankruptcies, prohibitions, appointments, board interventions,
celebrant lists, mortgagee possessions). A story is placed by `published_on`, the Gazette's own publication date.

What never reaches a story (hard limits 15 and 16; lessons on Gazette titles and celebrant lists):
- the notice text (no pub view carries it) and any field that can carry a place: a bankruptcy's `event_at`, an
  appointee's `locality`, a possession's `asset`, a company notice's `event_at`;
- a bankrupt's name where the lane withholds it (`withheld_by` set: a later annulment), and a prohibited person's where a
  later notice revoked the prohibition (`superseded_how` 'revoked…'): the headline says the name is withheld and such a
  notice offers no source link, as the board's own pane does;
- a celebrant's name: a celebrant list is counted, never named (its third field can be a home address);
- a lender or borrower who is a person (only a company's name is published as one);
- a notice's title where the notice is about a person (bankruptcy, celebrant list, prohibition, possession), and any
  title cut before a street address it prints (the lane flags no column as address-shaped, so the shape is tested here).
"""
from __future__ import annotations

import html
import re

from products.board import db
from products.board.panoptic.domain import Domain, Filter, Name, Story

#: formats and families whose title names a person or a property: the headline is built from typed fields, never the title
PERSONAL_FORMATS = ("gazette-bankruptcy-notice", "gazette-celebrant-list", "gazette-director-prohibition",
                    "gazette-mortgagee-possession", "gazette-jp-list")
PERSONAL_FAMILIES = ("bankruptcy",)
#: a street address: a number, up to four words, a street word (the lesson: a title can carry the property's address)
ADDRESS = re.compile(r"(\b(lot|unit|flat)\s+\d|\b\d+[a-z]?(\s*[/-]\s*\d+[a-z]?)?,?\s+([A-Za-zĀ-ū'’.-]+\s+){0,4}"
                     r"(street|st|road|rd|avenue|ave|drive|dr|place|pl|crescent|cres|terrace|tce|lane|way|grove|close|"
                     r"highway|hwy|parade|square|boulevard|esplanade|quay|rise|mews|heights|track)\b|\bp\.?\s?o\.?\s+box\b|"
                     r"\bprivate bag\b)", re.I)
ORGANISATION = re.compile(r"\b(limited|ltd|incorporated|inc|trust|council|ministry|department|commissioner|authority|"
                          r"board|bank|company|corporation|society|crown|inland revenue|registrar|agency|commission|"
                          r"partnership|lp)\b", re.I)
WITHHELD = "a name withheld here"
NO_SOURCE_WITHHELD = "source not opened: the notice prints a name withheld here"

#: the front page's section order (the notice kind, `family`); others after, alphabetically
SECTIONS = ("insolvency: liquidator appointed", "insolvency: winding-up application", "insolvency: receivership",
            "insolvency: administration", "insolvency: notice to creditors", "insolvency: liquidation and removal",
            "bankruptcy", "companies: other", "overseas company", "incorporated society", "charitable trust",
            "government", "vice-regal", "parliamentary", "authority", "land", "land transfer", "general",
            "secondary legislation", "standards")


def heading(family: str) -> str:
    family = (family or "").strip()
    return family[:1].upper() + family[1:] if family else "Notice kind not stated"


def like(text: str) -> str:
    return "%" + re.sub(r"([\\%_])", r"\\\1", text.strip()) + "%"


def clean(text, n: int = 120) -> str:
    return " ".join(html.unescape(str(text or "")).split())[:n]


def cut_address(title: str) -> str:
    """The title cut before the first street address it prints; '' where nothing useful is left."""
    m = ADDRESS.search(title or "")
    t = title[:m.start()] if m else (title or "")
    t = t.rstrip(" ,;:-–—(")
    return clean(t, 160) if len(t.strip()) >= 12 else ""


#: name-filter tests, one per typed table, each on a column that is published as a name and never a withheld one
NAME_TESTS = (
    "exists (select 1 from pub.gazette_liquidations x where x.notice = n.notice and x.company ilike %s)",
    "exists (select 1 from pub.gazette_liquidators x where x.notice = n.notice and x.name ilike %s)",
    "exists (select 1 from pub.gazette_company_notices x where x.notice = n.notice and x.company ilike %s)",
    "exists (select 1 from pub.gazette_practitioners x where x.notice = n.notice and x.name ilike %s)",
    "exists (select 1 from pub.gazette_appointments x where x.notice = n.notice and x.name ilike %s)",
    "exists (select 1 from pub.gazette_board_interventions x where x.notice = n.notice and x.board ilike %s)",
    "exists (select 1 from pub.gazette_bankruptcies x where x.notice = n.notice and x.withheld_by is null"
    " and (coalesce(x.given_names, '') || ' ' || coalesce(x.surname, '')) ilike %s)",
    "exists (select 1 from pub.gazette_prohibitions x where x.notice = n.notice"
    " and coalesce(x.superseded_how, '') !~* '^revoked' and x.name ilike %s)",
    "exists (select 1 from pub.gazette_possessions x where x.notice = n.notice and ((x.mortgagee_kind = 'company'"
    " and x.mortgagee ilike %s) or (x.mortgagor_kind = 'company' and x.mortgagor ilike %s)))",
)


#: the notices about companies (Arthur, 5 December 2026: "move company relevant notices out of 'gazette' and put them
#: in 'companies' but lets give them a gazette tab"): every insolvency notice, the companies' other notices, an overseas
#: company ceasing, and a prohibition from managing companies, whatever family the Gazette filed it under
COMPANY_FAMILIES = ("companies: other", "overseas company")
COMPANY = ("(coalesce(n.family, '') like 'insolvency:%%' or coalesce(n.family, '') = any(%s)"
           " or coalesce(n.format, '') = 'gazette-director-prohibition')")
#: the scopes a query takes: the Gazette page (every notice but the companies'), the Companies page's Gazette tab
REST, COMPANIES = "rest", "companies"


def query(since, until, f: dict, limit: int, scope: str = REST) -> tuple[str, list]:
    where, params = ["n.published_on between %s and %s"], [since, until]
    where.append(COMPANY if scope == COMPANIES else f"not {COMPANY}")
    params.append(list(COMPANY_FAMILIES))
    kind = (f.get("kind") or "").strip()
    if kind:
        where.append("n.family = %s")
        params.append(kind)
    personal = "(coalesce(n.format, '') = any(%s) or coalesce(n.family, '') = any(%s))"
    word = (f.get("q") or "").strip()
    if word:
        # a title is searched only where it may be shown: a person's notice is matched by its typed names alone
        where.append(f"(n.notice ilike %s or (not {personal} and n.title ilike %s))")
        params += [like(word), list(PERSONAL_FORMATS), list(PERSONAL_FAMILIES), like(word)]
    place = (f.get("place") or "").strip()
    if place:
        where.append(f"(not {personal} and n.title ilike %s)")
        params += [list(PERSONAL_FORMATS), list(PERSONAL_FAMILIES), like(place)]
    name = (f.get("name") or "").strip()
    if name:
        where.append("(" + " or ".join(NAME_TESTS) + ")")
        params += [like(name)] * sum(t.count("%s") for t in NAME_TESTS)
    sql = ("select n.key, n.notice, n.section, n.family, n.format, n.status, n.records, n.title, n.published_on, n.url"
           " from pub.gazette_notices n where " + " and ".join(where) +
           " order by n.published_on desc, n.notice desc limit %s")
    params.append(int(limit))
    return sql, params


#: the typed tables: (view, columns); every column a name or a closed-vocabulary field, never a place
TYPED = (
    ("gazette_liquidations", "key, notice, company, company_number, appointed_by, ordinal"),
    ("gazette_liquidators", "key, notice, name, role, ordinal"),
    ("gazette_company_notices", "key, notice, kind, action, company, company_number, party, ordinal"),
    ("gazette_practitioners", "key, notice, name, role, ordinal"),
    ("gazette_bankruptcies", "key, notice, kind, surname, given_names, withheld_by, ordinal"),
    ("gazette_prohibitions", "key, notice, action, name, superseded_how, ordinal"),
    ("gazette_appointments", "key, notice, action, name, role, body, appointee_kind, ordinal"),
    ("gazette_board_interventions", "key, notice, action, board, 0 as ordinal"),
    ("gazette_celebrants", "key, notice, statute, 0 as ordinal"),
    ("gazette_possessions", "key, notice, action, mortgagee, mortgagee_kind, mortgagor, mortgagor_kind, 0 as ordinal"),
)
#: rows the connections count leaves out: a celebrant list names thousands, and would lead every front page
UNCOUNTED = ("gazette_celebrants",)


def typed(conn, notices: list) -> dict:
    """{view: {notice: [rows]}}, one query per typed table for the page's notices."""
    out = {}
    for view, cols in TYPED:
        got = {}
        for r in db.rows(conn, f"select {cols} from pub.{view} where notice = any(%s) order by notice, ordinal, key",
                         (notices,)):
            got.setdefault(r["notice"], []).append(r)
        out[view] = got
    return out


def bankrupt_withheld(r: dict) -> bool:
    return bool(r.get("withheld_by"))


def prohibition_withheld(r: dict) -> bool:
    return bool(re.match(r"revoked", str(r.get("superseded_how") or ""), re.I))


def person_name(r: dict) -> str:
    return clean(" ".join(x for x in (r.get("given_names"), r.get("surname")) if x), 90)


PLURAL = {"company": "companies", "person": "people", "appointment": "appointments"}


def more(n: int, word: str) -> str:
    return f" and {n} other {PLURAL.get(word, word) if n > 1 else word}" if n > 0 else ""


def story_parts(n: dict, t: dict) -> tuple[str, str, list, bool]:
    """(headline, second line, names, withheld) for one notice from its typed rows; withheld: the notice prints a name
    this domain withholds, so it offers no source."""
    k = n["notice"]
    liq, liqrs = t["gazette_liquidations"].get(k, []), t["gazette_liquidators"].get(k, [])
    com, prac = t["gazette_company_notices"].get(k, []), t["gazette_practitioners"].get(k, [])
    bank, proh = t["gazette_bankruptcies"].get(k, []), t["gazette_prohibitions"].get(k, [])
    appt, board = t["gazette_appointments"].get(k, []), t["gazette_board_interventions"].get(k, [])
    cel, poss = t["gazette_celebrants"].get(k, []), t["gazette_possessions"].get(k, [])
    names: list = []

    def name(text, kind, ref):
        text = clean(text, 90)
        if text and not any(x.text == text for x in names):
            names.append(Name(text, kind, ref))

    if liq:
        first = clean(liq[0]["company"], 90) or "a company"
        by = " by the court" if (liq[0].get("appointed_by") or "") == "court" else ""
        line = "Liquidators: " + ", ".join(clean(r["name"], 60) for r in liqrs[:3]) if liqrs else ""
        for r in liq:
            name(r["company"], "organisation", f"gazette_liquidations:{r['key']}")
        for r in liqrs:
            name(r["name"], "person", f"gazette_liquidators:{r['key']}")
        return f"Liquidator appointed{by}: {first}{more(len(liq) - 1, 'company')}", line, names, False
    if com:
        c0 = com[0]
        what = clean(c0.get("action") or c0.get("kind") or "company notice", 60)
        first = clean(c0["company"], 90) or "a company"
        parties = [clean(r["party"], 80) for r in com if r.get("party") and ORGANISATION.search(str(r["party"]))]
        line = ("Applicant: " + parties[0]) if parties else (
            "Named: " + ", ".join(clean(r["name"], 60) for r in prac[:3]) if prac else "")
        for r in com:
            name(r["company"], "organisation", f"gazette_company_notices:{r['key']}")
        for p in dict.fromkeys(parties):
            name(p, "organisation", "")
        for r in prac:
            name(r["name"], "person", f"gazette_practitioners:{r['key']}")
        return f"{what[:1].upper() + what[1:]}: {first}{more(len(com) - 1, 'company')}", line, names, False
    if bank:
        b0 = bank[0]
        what = {"adjudication": "Adjudged bankrupt", "no asset procedure": "No asset procedure",
                "discharge": "Discharged from bankruptcy", "annulment": "Bankruptcy annulled",
                "meeting": "Creditors' meeting in a bankruptcy"}.get(b0.get("kind") or "", "Bankruptcy notice")
        withheld = any(bankrupt_withheld(r) for r in bank)
        first = WITHHELD if bankrupt_withheld(b0) else (person_name(b0) or "a person not read")
        for r in bank:
            if not bankrupt_withheld(r):
                name(person_name(r), "person", f"gazette_bankruptcies:{r['key']}")
        return f"{what}: {first}{more(len(bank) - 1, 'person')}", "", names, withheld
    if proh:
        p0 = proh[0]
        what = clean(p0.get("action") or "prohibition", 40)
        withheld = any(prohibition_withheld(r) for r in proh)
        first = WITHHELD if prohibition_withheld(p0) else (clean(p0["name"], 90) or "a person not read")
        for r in proh:
            if not prohibition_withheld(r):
                name(r["name"], "person", f"gazette_prohibitions:{r['key']}")
        head = {"prohibition": "Prohibited from managing companies"}.get(what, what[:1].upper() + what[1:])
        return f"{head}: {first}{more(len(proh) - 1, 'person')}", "", names, withheld
    if appt:
        a0 = appt[0]
        what = clean(a0.get("action") or "appointed", 30)
        body = clean(a0.get("body"), 80)
        line = " · ".join(x for x in (clean(a0.get("role"), 60), body) if x)
        for r in appt:
            name(r["name"], "organisation" if r.get("appointee_kind") == "body" else "person", f"gazette_appointments:{r['key']}")
        who = clean(a0["name"], 90) or "a person not read"
        return f"{what[:1].upper() + what[1:]}: {who}{more(len(appt) - 1, 'appointment')}", line, names, False
    if board:
        b0 = board[0]
        what = clean(b0.get("action") or "board intervention", 60)
        for r in board:
            name(r["board"], "organisation", f"gazette_board_interventions:{r['key']}")
        return f"{what[:1].upper() + what[1:]}: {clean(b0['board'], 90) or 'a school board'}", "", names, False
    if cel:
        return f"Celebrants list: {len(cel)} named", clean(cel[0].get("statute"), 80), [], False
    if poss:
        p0 = poss[0]
        lender = clean(p0["mortgagee"], 90) if p0.get("mortgagee_kind") == "company" and p0.get("mortgagee") else "a lender"
        borrower = clean(p0["mortgagor"], 90) if p0.get("mortgagor_kind") == "company" and p0.get("mortgagor") else ""
        if lender != "a lender":
            name(lender, "organisation", f"gazette_possessions:{p0['key']}")
        if borrower:
            name(borrower, "organisation", f"gazette_possessions:{p0['key']}")
        return f"Mortgagee possession: {lender}" + (f" against {borrower}" if borrower else ""), "", names, False
    personal = (n.get("format") or "") in PERSONAL_FORMATS or (n.get("family") or "") in PERSONAL_FAMILIES
    title = "" if personal else cut_address(n.get("title") or "")
    return title or f"{heading(n.get('family'))} notice {k}", "", names, False


def connections(conn, refs: list) -> dict:
    refs = sorted(set(refs))
    if not refs:
        return {}
    got = db.rows(conn, "select r, count(*) as n from ("
                        "select row_a as r from pub.links where grade = 'confirmed' and row_a = any(%s)"
                        " union all select row_b from pub.links where grade = 'confirmed' and row_b = any(%s)) x group by r",
                  (refs, refs))
    return {g["r"]: int(g["n"]) for g in got}


def shown_rows(view: str, rows: list) -> list:
    if view == "gazette_bankruptcies":
        return [r for r in rows if not bankrupt_withheld(r)]
    if view == "gazette_prohibitions":
        return [r for r in rows if not prohibition_withheld(r)]
    return rows


def stories(conn, since, until, f: dict, limit: int, scope: str = REST) -> list:
    f = f or {}
    sql, params = query(since, until, f, limit, scope)
    notices = db.rows(conn, sql, params)
    if not notices:
        return []
    t = typed(conn, [n["notice"] for n in notices])
    refs_of = {n["notice"]: [f"gazette:{r['key']}" for view, by in t.items() if view not in UNCOUNTED
                             for r in shown_rows(view, by.get(n["notice"], []))] for n in notices}
    counts = connections(conn, [r for rs in refs_of.values() for r in rs])
    out = []
    for n in notices:
        head, line, names, withheld = story_parts(n, t)
        first = " · ".join(x for x in (f"Gazette notice {n['notice']}", heading(n.get("family")),
                                        "not read" if (n.get("status") or "") == "not read" else "") if x)
        if withheld:
            link, label = "", NO_SOURCE_WITHHELD
        elif n.get("url"):
            link, label = str(n["url"]), f"Gazette notice {n['notice']}"
        else:
            link, label = "", "no Gazette address held"
        out.append(Story(
            key=n["notice"], on=n["published_on"], inspect=f"gazette_notices:{n['key']}", headline=clean(head, 200), blurb=first + ("\n" + line if line else ""),
            section=heading(n.get("family")), names=tuple(names[:8]), source=link, source_label=label,
            connections=sum(counts.get(r, 0) for r in refs_of[n["notice"]]),
            tags=(("kind", n.get("family") or ""),) if n.get("family") else ()))
    return out


def kind_choices(conn, scope: str = REST) -> list:
    """The notice kinds the Gazette has used in the last two years in this scope, most used first."""
    test = COMPANY if scope == COMPANIES else f"not {COMPANY}"
    try:
        got = db.rows(conn, "select n.family, count(*) as n from pub.gazette_notices n"
                            " where n.published_on >= current_date - 730 and n.family is not null and " + test
                            + " group by 1 order by 2 desc, 1", (list(COMPANY_FAMILIES),))
        return [(g["family"], heading(g["family"])) for g in got]
    except Exception:  # noqa: BLE001 — the filter falls back to the measured kinds
        return [(x, heading(x)) for x in SECTIONS if (x.startswith("insolvency:") or x in COMPANY_FAMILIES) == (scope == COMPANIES)]


LIMITS = ("Placed by the Gazette's publication date (published_on). The estate copies the Gazette through DigitalNZ, "
          "a day or more behind the Gazette (4 December 2026: newest notice 2 December). A notice the lane has not "
          "read (land, secondary legislation, most government notices) shows its title only, cut before any street "
          "address; notices about a person (bankruptcy, celebrant lists, prohibitions, mortgagee possessions) never "
          "show their title. A bankrupt whose bankruptcy was later annulled, and a person whose prohibition was "
          "revoked, are withheld and their notice offers no source link; a lender or borrower who is a person is "
          "never named; a celebrant list is counted, not named. Connections count confirmed links of the notice's "
          "named rows, celebrant lists left out.")

DOMAIN = Domain(
    key="gazette", label="Gazette", date_column="pub.gazette_notices.published_on", stories=stories,
    filters=(Filter("kind", "Notice kind", "choice", kind_choices),),
    limits=LIMITS + " The notices about companies (insolvency, the companies' other notices, overseas companies, "
                    "prohibitions from managing companies) are on the Companies page, under its Gazette tab.",
    sections=tuple(heading(s) for s in SECTIONS if not (s.startswith("insolvency:") or s in COMPANY_FAMILIES)))

#: the Companies page's Gazette tab: the same notices, stories and inspector, the company notices only
COMPANY_TAB = Domain(
    key="companies", label="Companies · Gazette", date_column="pub.gazette_notices.published_on",
    stories=lambda conn, since, until, f, limit: stories(conn, since, until, f, limit, COMPANIES),
    filters=(Filter("kind", "Notice kind", "choice", lambda conn: kind_choices(conn, COMPANIES)),),
    limits=("Every Gazette notice about a company: liquidator appointments, winding-up applications, receiverships, "
            "administrations, notices to creditors, removals, restorations, amalgamations, register rectifications, "
            "overseas companies ceasing, and prohibitions from managing companies. ") + LIMITS,
    sections=tuple(heading(s) for s in SECTIONS if s.startswith("insolvency:") or s in COMPANY_FAMILIES)
    + (heading("general"), heading("government")))
