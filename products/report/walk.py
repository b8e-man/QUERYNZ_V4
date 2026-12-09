"""The walk outward from one row (plan 5.1): the group the row belongs to
(`pub.groups`), the confirmed links that make it and the near links beside
them with their reasons (`pub.links`), the entities the group's rows sit on
(a company, a society, a return, a promoter), the register's own rows on
each entity (its directors, shareholders, registered office, donors), and
one step further: the other people on those entities, listed as near,
never confirmed, because a connection through more than one person is near
by the design's default. Every item is a published row with its own dates;
a hop is dated by the role row that makes it, or marked undated.

Hubs are flagged as the walk meets them: a person whose group holds many
directorships (a professional director), a holder whose name says nominee
or trustee, the Crown, and a registered office shared by a busy or a
thousand companies. A hub is still walked; the flag tells the reader why
what it joins means little.

Three reaches a template asks for, because each costs queries and most
templates want only some: from an organisation start its officers are
followed one step (the `officers` bucket: each officer's other current
roles and the companies they sit on, with the notices on those, near by
the through-people default); the other companies at the start's registered
office are listed when the office is not a hub (the `office` bucket,
near: an office is not a person); and a company holder of record is
followed up the chain to its own holders (the `chain` bucket, to the
template's `chain_depth`, at most LIMITS["chain"]; a hop by business
number is confirmed, a hop by a name only one company carries is near, a
company met twice is listed once, a chain cut at the depth says it goes
on, and the shares are carried as filed, never as a fraction; on each company above, the notices pointing at it and
its current directors, with the company's grade). A bucket no section of
the template draws on is not walked (`buckets`).

Nothing here reads a view the template did not name: `allowed` is the
template's list and a view outside it is skipped, with the skip recorded.
Limits are declared in the result, never silent: what the walk left out is
counted (lesson L708 of the old estate: a cut-off chain must say it goes on).
Reads `pub.*` only, on the product reader."""
from __future__ import annotations

import datetime as dt
import re

from products.report import catalogue as cat
from products.report import db, rows
from products.report import fold as kn

LIMITS = {"members": 300, "links": 400, "star": 400, "related_people": 20, "roles": 200, "entities": 40, "second": 300, "expand": 12,
          "officers": 12, "officer_rows": 40, "office": 20, "chain": 4, "chain_holders": 25, "chain_companies": 40,
          "beside": 12}   # the people beside a followed officer on each of the officer's other companies (2 November 2026)
#: the limits a template may raise, each with its ceiling (template.toml `[walk]`). Measured 30 November 2026 on the banking
#: template's two busiest checkpoint directors: 5 s and 33 s at 40/12, 20 s and 50 s at 160/40
RAISABLE = {"entities": 160, "expand": 40}
SETTINGS = {"hub_roles": 50, "hub_holdings": 50, "busy_address": 50, "thousand_address": 1000,
            "through_people": "near"}   # design: a connection through more than one person is near, never confirmed
BUCKETS = ("members", "confirmed", "near", "roles", "pointing", "second", "named", "officers", "office", "chain", "beside",
           "stage1")   # stage1: the confirmed web the one report's first stage adds (products/report/stage1.py)
#: the third grade of `pub.links` (ruling 106 (2)): two entities and what the one is to the other. Never an identity and never
#: near: the other company is listed as itself under its own heading (build.RELATED_SECTION), never walked, never an entity of the walk
RELATED = "related"
RELATION_UNSTATED = "related (the link states no relation)"

NEAR_THROUGH_PEOPLE = "a connection that passes through more than one person is listed as near, never confirmed (the design's default)"
NEAR_CONTESTED_GROUP = "the group this row belongs to is contested as a whole: the watch flagged it"
NEAR_THROUGH_NEAR = "reached through a near link: {reason}"
NEAR_NAMESAKE = "shares the subject's first and last name and no rule joins the two: a namesake, near, never confirmed"
#: the near rule the links lane draws as a star, one link per pair of name-sharing components, from the centre's anchor to every other
#: component's anchor (links/spec.md, the contract for readers); the walk reads every star through its centre, so what it shows never
#: depends on which row the lane made the centre
NAME_ONLY = "name-only@1"
NEAR_BY_NAME = "the release prints a name only, so these rows are matched to the subject by name: near, never confirmed"
NO_GROUP_FOR_FILED = "a filed row ({view}): no confirmed link names a person row, so there is no group to take; every same name elsewhere is a namesake, apart"
ADOPTED_GROUP = "a filed row ({view}): the group shown is that of the person row a confirmed link names, {via}"
NEAR_THROUGH_OFFICER = "reached through a person on the subject ({who}): an officer's other role is the officer's connection, not the subject's; near, never confirmed"
NEAR_BESIDE = ("a director beside {who} on {company}, a company of the officer's: a connection through two people, the officer's and "
               "then the company's; near, never confirmed")
NEAR_OFFICER_LINK = "{officer}; and the officer's own link to this row is near: {link}"
NEAR_OFFICER_NAMED = "{officer}; and the row only carries the officer's name: {reason}"
NEAR_SHARED_OFFICE = "shares the registered office with the subject; an office is not a person, and a shared office is no connection on its own"
NEAR_HOLDER_BY_NAME = "the holder of record is matched to its own register row by name only ({n} company carries the name; the file gives no business number for a holder): near, never confirmed"
NEAR_CHARITY_OFFICER_BY_NAME = "no link pairs this officer row of the Charities Register with the subject's row, so it is matched to the subject by name: near, never confirmed"
NEAR_REGULATOR_BY_NAME = "no link joins {who} to any other row yet, so this row is matched to the subject by name: near, never confirmed"
CHAIN_GOES_ON = "a company holder at the chain's depth limit: its own holders are not listed; the chain goes on"
NOMINEE = re.compile(r"\b(nominees?|trustees?|custodians?|custodial)\b", re.I)
CROWN = re.compile(r"\b(her majesty|his majesty|the crown|the sovereign|minister (of|for)|crown entity)\b", re.I)
LEGAL_ENDING = re.compile(r"\s+(limited|ltd\.?|tapui \(limited\)|incorporated|inc\.?)$", re.I)
#: the bodies the Crown holds through, named as the register names them (folded, legal ending off): the Crown entities of the
#: Crown Entities Act 2004 schedules 1 and 2, the Crown Research Institutes of its schedule 4, and the State enterprises of the
#: State-Owned Enterprises Act 1986 schedule 2, as read on 21 October 2026; a name pattern catches "the Crown" and a Minister
CROWN_BODIES = frozenset(cat.fold(x) for x in (
    # Crown agents and autonomous and independent Crown entities (schedule 1)
    "Accident Compensation Corporation", "Callaghan Innovation", "Civil Aviation Authority of New Zealand", "Earthquake Commission",
    "Natural Hazards Commission", "Toka Tu Ake", "Education New Zealand", "Energy Efficiency and Conservation Authority",
    "Environmental Protection Authority", "Fire and Emergency New Zealand", "Health New Zealand", "Te Whatu Ora",
    "Health Quality and Safety Commission", "Health Research Council of New Zealand", "Kainga Ora", "Kainga Ora-Homes and Communities",
    "Kāinga Ora–Homes and Communities", "Maritime New Zealand", "New Zealand Antarctic Institute", "New Zealand Blood and Organ Service",
    "New Zealand Blood Service", "New Zealand Qualifications Authority", "New Zealand Tourism Board", "Tourism New Zealand",
    "New Zealand Trade and Enterprise", "New Zealand Transport Agency", "Waka Kotahi", "Pharmaceutical Management Agency", "Pharmac",
    "Real Estate Agents Authority", "Social Workers Registration Board", "Sport and Recreation New Zealand", "Sport New Zealand",
    "Tertiary Education Commission", "WorkSafe New Zealand", "Arts Council of New Zealand Toi Aotearoa", "Creative New Zealand",
    "Broadcasting Standards Authority", "Commerce Commission", "Drug Free Sport New Zealand", "Electricity Authority",
    "External Reporting Board", "Financial Markets Authority", "Government Superannuation Fund Authority", "Guardians of New Zealand Superannuation",
    "Heritage New Zealand Pouhere Taonga", "Human Rights Commission", "Independent Police Conduct Authority", "Law Commission",
    "Museum of New Zealand Te Papa Tongarewa", "New Zealand Artificial Limb Service", "New Zealand Film Commission",
    "New Zealand Infrastructure Commission", "New Zealand Lotteries Commission", "Lotto New Zealand", "New Zealand Productivity Commission",
    "New Zealand Symphony Orchestra", "New Zealand Walking Access Commission", "Office of Film and Literature Classification",
    "Classification Office", "Privacy Commissioner", "Public Trust", "Retirement Commissioner", "Standards New Zealand",
    "Takeovers Panel", "Te Reo Whakapuaki Irirangi", "Te Mangai Paho", "Te Taura Whiri i te Reo Maori", "Maori Language Commission",
    "Transport Accident Investigation Commission", "Children's Commissioner", "Electoral Commission", "Health and Disability Commissioner",
    "Mental Health and Wellbeing Commission", "Climate Change Commission", "Criminal Cases Review Commission", "Maori Health Authority",
    "Te Aka Whai Ora", "Te Pukenga", "New Zealand Institute of Skills and Technology", "Accreditation Council",
    # Crown entity companies (schedule 2)
    "Crown Irrigation Investments", "New Zealand Growth Capital Partners", "New Zealand Venture Investment Fund", "Radio New Zealand",
    "Television New Zealand", "Crown Infrastructure Partners", "Network for Learning", "Education Payroll", "Tamaki Redevelopment Company",
    "New Zealand Green Investment Finance", "Predator Free 2050", "Research and Education Advanced Network New Zealand",
    # Crown Research Institutes (schedule 4), and the public research organisations they became in 2025
    "AgResearch", "Institute of Environmental Science and Research", "Institute of Geological and Nuclear Sciences", "GNS Science",
    "Landcare Research New Zealand", "Manaaki Whenua", "National Institute of Water and Atmospheric Research", "NIWA",
    "New Zealand Forest Research Institute", "Scion", "New Zealand Institute for Plant and Food Research", "Plant and Food Research",
    "New Zealand Institute for Bioeconomy Science", "New Zealand Institute for Earth Science", "New Zealand Institute for Public Health and Forensic Science",
    # State enterprises (State-Owned Enterprises Act 1986, schedule 2)
    "Airways Corporation of New Zealand", "Animal Control Products", "AsureQuality", "Electricity Corporation of New Zealand",
    "Kiwirail Holdings", "KiwiRail", "Kordia Group", "Landcorp Farming", "Pamu", "Meteorological Service of New Zealand", "MetService",
    "New Zealand Post", "New Zealand Railways Corporation", "Quotable Value", "Transpower New Zealand", "Learning Media", "Solid Energy New Zealand",
    # mixed-ownership companies the Crown holds a majority of, and the Reserve Bank
    "Genesis Energy", "Mercury NZ", "Meridian Energy", "Air New Zealand", "Reserve Bank of New Zealand",
))

#: the register's own rows on an entity: (child view, column holding the entity's key, order[, the entity's column joined, when not its key])
ROLES_ON = {
    "companies": (("directors", "entity_key", "appointed_on"), ("shareholders", "entity_key", "name"),
                  ("company_addresses", "entity_key", "started_on"), ("company_states", "entity_key", "file"),
                  ("company_lookup_roles", "entity_key", "ended_on desc"), ("company_lookup_holdings", "entity_key", "ended_on desc"),
                  # the partnerships the company is a general partner of, by its business number; each row titled by its own partnership
                  ("limited_partnership_partners", "body_nzbn", "started_on", "nzbn", True),
                  # the grants a funder published to the company, by the business number the funder printed (2 November 2026)
                  ("grants", "nzbn", "decided_on desc", "nzbn"),
                  # the retirement villages the company operates, and a village's own row (the villages file, 2 November 2026)
                  ("retirement_villages", "operator_key", "name"), ("retirement_villages", "entity_key", "name")),
    "societies": (("society_officers", "society_key", "started_on"), ("society_states", "society_key", "file")),
    "charities": (("charity_officers", "charity_key", "started_on"), ("charity_returns", "charity_key", "period_end desc"),
                  # the grants to the charity, by the registration number the funder printed (2 November 2026)
                  ("grants", "charity_number", "decided_on desc", "number")),
    "gazette_liquidations": (("gazette_liquidators", "notice", "ordinal", "notice"),),
    "gazette_company_notices": (("gazette_liquidators", "notice", "ordinal", "notice"),),
    "party_return_totals": (("party_return_donors", "return_key", "ordinal"), ("party_return_loans", "return_key", "ordinal")),
    "candidate_return_totals": (("candidate_return_donors", "return_key", "ordinal"),),
    "disclosures": (("disclosure_items", "declaration", "ordinal"),),
    "promoters": (("promoter_people", "promoter_key", "role"),),
    "mp_interest_returns": (("mp_interests", "member_return", "key"),),
    "limited_partnerships": (("limited_partnership_partners", "partnership_key", "started_on"),),
}
#: rows of a view that another view already lists: {view: column}; a row with the column set is skipped (a business-number register
#: role whose `held_key` names the monthly file's own director row is that row, listed once, from the file)
ALREADY_LISTED = {"company_lookup_roles": "held_key", "company_lookup_holdings": "current"}   # a current holding is the file's holder
#: name-joined rows that carry their company's failure, if any: {view: the company key column}; a failure is an insolvent status or a
#: Gazette liquidation notice on the company (Arthur, 2 November 2026: a namesake's past role at a failed company is an amber warning)
FAILURE_OF = {"company_lookup_roles": "entity_key", "company_lookup_holdings": "entity_key"}   # holdings: Arthur, 2 November 2026
INSOLVENT_STATUS = re.compile(r"liquidation|receiv|administration|statutory management", re.I)
#: entities expanded only when they are the start row: a return's other donors are not the subject's connections
EXPAND_ONLY_AS_START = frozenset({"party_return_totals", "candidate_return_totals", "disclosures", "mp_interest_returns"})
#: rows of other views that point at a company by its register key (a possession points twice: as lender and as borrower)
POINTING_AT = {"companies": (("gazette_liquidations", "register_key", "published_on"),
                             ("company_insolvencies", "entity_key", "appointed_on"),   # the companies file's appointments (2 November 2026)
                             ("gazette_company_notices", "register_key", "published_on"),
                             ("gazette_possessions", "mortgagee_register_key", "published_on"),
                             ("gazette_possessions", "mortgagor_register_key", "published_on"))}
#: rows of another register that are the same entity by an official number, listed as an entity of the walk with the parent's grade:
#: (child view, child column, parent column); a company's business number is the Charities Register's `nzbn`
NUMBER_JOINS = {"companies": (("charities", "nzbn", "nzbn"), ("limited_partnerships", "nzbn", "nzbn"))}
#: a person row's name looked for in a view no link reaches yet, as near by name: {person view: its name column}; the rows found go to
#: `named` for a member of the group and to `officers` for a followed officer
NAME_JOIN_FROM = {"directors": "full_name", "society_officers": "full_name", "members": "display_name", "candidates": "display_name",
                  "mp_interest_returns": "name", "promoter_people": "name", "gazette_appointments": "name"}
NAME_JOIN_TO = (("charity_officers", "full_name", "started_on", NEAR_CHARITY_OFFICER_BY_NAME),
                ("building_practitioner_decisions", "name", "decided_on",
                 NEAR_REGULATOR_BY_NAME.format(who="the Building Practitioners Board's decisions (a name and a licence number)")),
                ("worksafe_parties", "name", "action_on", NEAR_REGULATOR_BY_NAME.format(who="WorkSafe's listed parties")),
                ("commerce_commission_parties", "name", "action_on", NEAR_REGULATOR_BY_NAME.format(who="the Commerce Commission's listed parties")),
                ("fma_parties", "name", "action_on", NEAR_REGULATOR_BY_NAME.format(who="the Financial Markets Authority's listed parties")),
                ("overseas_investment_parties", "name", "decided_on",
                 NEAR_REGULATOR_BY_NAME.format(who="the Overseas Investment Office's applicants and vendors")),
                ("company_lookup_roles", "full_name", "ended_on",
                 NEAR_REGULATOR_BY_NAME.format(who="the roles the business-number register states and no monthly file held")),
                ("company_lookup_holdings", "name", "ended_on",
                 NEAR_REGULATOR_BY_NAME.format(who="the past holdings the business-number register states")),
                ("rea_parties", "name", "decided_on",
                 NEAR_REGULATOR_BY_NAME.format(who="the Real Estate Authority's decisions (a licensee's name and licence number)")),
                ("councillor_interests", "member", "as_at",
                 NEAR_REGULATOR_BY_NAME.format(who="the councillors' registers of interests (a member's name)")),
                ("gazette_appointments", "name", "published_on",
                 NEAR_REGULATOR_BY_NAME.format(who="the Gazette's appointments (a judge, a Justice of the Peace, a statutory "
                                                   "manager, an office holder: a name and the office)")))
#: an organisation start's own registered name looked for among rows that name a body by name only (2 November 2026): (view, name
#: column, kind column, the kinds that are bodies, order, reason); folded, a trailing "limited" or "ltd" off both sides, whole name only
ORG_NAME_JOIN = {"companies": (("rea_parties", "name", "kind", ("agency", "organisation"), "decided_on",
                                NEAR_REGULATOR_BY_NAME.format(who="the Real Estate Authority's decisions (an agency's name and licence number)")),)}
ORG_SUFFIX = re.compile(r"[\s,.]+(limited|ltd)\.?$")
#: the views an officer is a row of, followed one step from an organisation start
OFFICER_VIEWS = frozenset({"directors", "society_officers", "charity_officers"})
#: the role views of a person's group that count as "other current companies": kept only when current
ROLE_VIEWS = frozenset({"directors", "shareholders", "society_officers", "charity_officers"})
#: the holders of record an organisation start's walk follows after its officers (9 December 2026)
HOLDER_VIEWS = frozenset({"shareholders"})
#: the expense views carry a printed name and per-category lines: reached by link or by name, only the totals and money outside them are listed
EXPENSE_VIEWS = frozenset({"mp_expenses", "minister_expenses"})
EXPENSE_ROLES = ("total", "outside")
#: rows that carry a printed name and no key to a person row (the expense releases), reached from a person's row by name, as near:
#: (child view, its name column, the name column of the person row, the rows wanted)
NAMED_ROWS = {"members": (("mp_expenses", "name", "display_name", ("total", "outside")), ("minister_expenses", "name", "display_name", ("total", "outside"))),
              "mp_interest_returns": (("mp_expenses", "name", "name", ("total", "outside")), ("minister_expenses", "name", "name", ("total", "outside")))}
ADOPT_FROM = 10   # confirmed links from a filed row looked at for a person row whose group to take


# ── items ───────────────────────────────────────────────────────────────────

def item(v: cat.View, r: dict, entity_title: str = None, **extra) -> dict:
    """One row as the report carries it: ref, title, statement, dates,
    citation, grade and reason, flags. The row itself is kept for the
    template's rules; the memo never prints it whole."""
    it = {"ref": rows.ref_of(v, str(r.get(v.key_col))), "view": v.name, "register": v.register, "kind": cat.kind_of(v, r),
          "title": rows.title(v, r), "statement": rows.statement(v, r, entity_title), "dates": rows.dates(v, r),
          "citation": rows.citation(v, r), "suppressed": rows.is_suppressed(v, r),
          "note": (r.get(v.row_note) if v.row_note and r.get(v.row_note) else
                   v.note if not (v.name in ("directors", "society_officers") and r.get("in_latest", True)) else ""),
          "grade": "confirmed", "reason": None, "rule": None, "via": None, "flags": [], "row": r, "entity_title": entity_title,
          "replaced_by": r.get("replaced_by") or None}
    it.update(extra)
    return it


def near(it: dict, reason: str, rule: str = None) -> dict:
    it["grade"], it["reason"] = "near", reason
    if rule:
        it["rule"] = rule
    return it


def flag(kind: str, text: str, evidence=None) -> dict:
    return {"kind": kind, "text": text, "evidence": evidence}


# ── reading the links tables ────────────────────────────────────────────────

def links_built(conn) -> bool:
    return db.has_relation(conn, "pub", "links")


def group_of(conn, ref: str) -> dict:
    """{'built', 'why', 'group_id', 'contested', 'settings', 'rows', 'size', 'omitted'}."""
    if not db.has_relation(conn, "pub", "groups"):
        return {"built": False, "why": "no groups built yet: links/ has published nothing", "rows": [ref], "size": 1,
                "contested": False, "omitted": 0, "group_id": None, "settings": None}
    mine = db.rows(conn, "select * from pub.groups where row_key = %s", (ref,))
    if not mine:
        return {"built": True, "why": "this row is in no group: no confirmed link reaches it", "rows": [ref], "size": 1,
                "contested": False, "omitted": 0, "group_id": None, "settings": None}
    g = mine[0]
    # the group's id first, then byte order (the database's collation need not put the id first, and the limit would drop it)
    got = db.rows(conn, "select row_key, count(*) over () as total from pub.groups where group_id = %s "
                        'order by row_key = group_id desc, row_key collate "C" limit %s', (g["group_id"], LIMITS["members"]))
    size = got[0]["total"] if got else 1
    return {"built": True, "why": "", "group_id": g["group_id"], "contested": bool(g.get("contested")), "settings": g.get("settings"),
            "rows": [x["row_key"] for x in got], "size": size, "omitted": max(0, size - len(got))}


def links_of(conn, refs: list) -> dict:
    """{'built', 'confirmed': [...], 'near': [...], 'related': [...], 'omitted'}:
    every link touching any of the refs; each: this, other, rule, evidence,
    grade, reason, watch, decision, relation. A related link (ruling 106 (2))
    is kept apart, never with the near: two entities, never perhaps one. A
    grade this reader does not know is near, never confirmed."""
    if not links_built(conn) or not refs:
        return {"built": links_built(conn), "confirmed": [], "near": [], "related": [], "omitted": 0}
    got = db.rows(conn, "select *, count(*) over () as total from pub.links where row_a = any(%s) or row_b = any(%s) "
                        "order by grade, rule, row_a, row_b limit %s", (refs, refs, LIMITS["links"]))
    total = got[0]["total"] if got else 0
    mine = set(refs)
    out = {"built": True, "confirmed": [], "near": [], "related": [], "omitted": max(0, total - len(got))}
    for l in got:
        this, other = (l["row_a"], l["row_b"]) if l["row_a"] in mine else (l["row_b"], l["row_a"])
        grade = l["grade"] if l["grade"] in ("confirmed", "near", RELATED) else "near"
        ev = l.get("evidence") or {}
        out[grade].append({"this": this, "other": other, "rule": l["rule"], "evidence": l.get("evidence"), "grade": grade,
                           "reason": l.get("reason"), "watch": l.get("watch") or [], "decision": l.get("decision"),
                           "relation": l.get("relation") or (ev.get("relation") if isinstance(ev, dict) else None)})
    star, star_omitted = star_links(conn, out["near"], mine | {l["other"] for g in ("confirmed", "near", "related") for l in out[g]})
    out["near"] += star
    out["omitted"] += star_omitted
    return out


def _star_key(evidence) -> str | None:
    return evidence.get("first_last") if isinstance(evidence, dict) else None


def star_links(conn, near: list, seen: set) -> tuple:
    """The rest of each name-only star a row of the refs is a spoke of: for
    every `name-only@1` link the refs carry, the other end's own
    `name-only@1` links of the same name key (the evidence's `first_last`;
    an anchor row carries one name, so a link with no key is of its star),
    each other end once, near with NEAR_NAMESAKE, the hop through the centre
    in `path` (the subject's row, the centre, the namesake). When a row of
    the refs is itself the centre, its spokes are already in `near` and
    each answers with its one link back, which is skipped. Returns
    (links, links past LIMITS["star"])."""
    hops = {}
    for l in near:
        if l["rule"] == NAME_ONLY:
            hops.setdefault(l["other"], l)
    if not hops:
        return [], 0
    ends = sorted(hops)
    got = db.rows(conn, "select *, count(*) over () as total from pub.links where rule = %s and (row_a = any(%s) or row_b = any(%s)) "
                        'order by row_a collate "C", row_b collate "C" limit %s', (NAME_ONLY, ends, ends, LIMITS["star"]))
    total = got[0]["total"] if got else 0
    seen = set(seen) | set(hops)
    out = []
    for m in got:
        if m["row_a"] in hops and m["row_b"] in hops:
            continue
        centre, other = (m["row_a"], m["row_b"]) if m["row_a"] in hops else (m["row_b"], m["row_a"])
        if other in seen:
            continue
        first = hops[centre]
        k1, k2 = _star_key(first.get("evidence")), _star_key(m.get("evidence"))
        if k1 and k2 and k1 != k2:
            continue
        seen.add(other)
        path = [first["this"], centre, other]
        out.append({"this": first["this"], "other": other, "rule": NAME_ONLY, "evidence": dict(m.get("evidence") or {}, path=path),
                    "grade": "near", "reason": NEAR_NAMESAKE, "watch": m.get("watch") or [], "decision": m.get("decision"),
                    "relation": None, "path": path})
    return out, max(0, total - len(got))


def resolve(conn, ref: str, cache: dict):
    """(view, row) for a ref, cached across the walk, or None."""
    if ref not in cache:
        v, r = rows.locate(conn, ref)
        cache[ref] = (v, r) if r else None
    return cache[ref]


# ── hubs ────────────────────────────────────────────────────────────────────

def crown_body(name: str) -> bool:
    """True when the name, legal ending off, is a Crown entity, a Crown research
    institute or a State enterprise by its register name (CROWN_BODIES)."""
    return cat.fold(LEGAL_ENDING.sub("", (name or "").strip())) in CROWN_BODIES


def name_hub(name: str) -> dict | None:
    if not name:
        return None
    if CROWN.search(name):
        return flag("crown", "the Crown: a hub that joins thousands of rows; a connection through it means little on its own", name)
    if crown_body(name):
        return flag("crown", "a Crown entity or State enterprise, held by the Crown: a hub that joins thousands of rows; "
                             "a connection through it means little on its own", name)
    if NOMINEE.search(name):
        return flag("nominee", "a nominee or trustee holder: it holds as the register states, for others; it is shown as a "
                               "holder of record and never as an owner", name)
    return None


def role_counts(conn, refs: list) -> dict:
    """{ref: (group_id, directorships in that group, holdings in that group)}
    for person rows, in two queries: a lone row counts its own row (one or none)."""
    if not refs or not db.has_relation(conn, "pub", "names"):
        return {}
    got = db.rows(conn, "select n.ref, n.view, g.group_id from pub.names n left join pub.groups g on g.row_key = n.ref where n.ref = any(%s)", (refs,))
    groups = sorted({x["group_id"] for x in got if x["group_id"]})
    counts = {}
    if groups:
        for x in db.rows(conn, "select g.group_id, n.view, count(*) as n from pub.groups g join pub.names n on n.ref = g.row_key "
                               "where g.group_id = any(%s) and n.view in ('directors', 'shareholders') group by 1, 2", (groups,)):
            counts[(x["group_id"], x["view"])] = x["n"]
    out = {}
    for x in got:
        gid = x["group_id"]
        out[x["ref"]] = (gid, counts.get((gid, "directors"), 1 if x["view"] == "directors" else 0),
                         counts.get((gid, "shareholders"), 1 if x["view"] == "shareholders" else 0))
    return out


def holding_counts(conn, names: list) -> dict:
    """{name: companies held in the latest file} for company holders of record,
    counted on the name because the file gives a holder no business number
    (`a-company-holder-carries-no-business-number`); one query."""
    names = sorted({n for n in names if n})
    if not names:
        return {}
    return {x["name"]: x["n"] for x in db.rows(conn, "select name, count(distinct entity_key) as n from pub.shareholders "
                                                     "where in_latest and name = any(%s) group by 1", (names,))}


def company_holder(r: dict) -> bool:
    """A holder of record that is a company: the file says `company` or
    `individual` (`shareholder_type`); anything not an individual is followed."""
    return (r.get("shareholder_type") or "").strip().lower() not in ("individual", "person")


def holder_item_name(it: dict) -> str:
    return it["row"].get("name") or it["row"].get("full_name") or ""


def flag_people(conn, items: list) -> None:
    """Flags a professional director (a group with `hub_roles` directorships
    or more), a holder of record in `hub_holdings` companies or more (a
    company holder counted on its name, a person on its group), and a name
    that says nominee or trustee, the Crown or a Crown body."""
    counts = role_counts(conn, [it["ref"] for it in items if it["kind"] == "person"])
    company_holders = [holder_item_name(it) for it in items if it["view"] == "shareholders" and not it["suppressed"] and company_holder(it["row"])]
    held = holding_counts(conn, company_holders)
    for it in items:
        gid, n, held_in_group = counts.get(it["ref"], (None, 0, 0))
        if n >= SETTINGS["hub_roles"]:
            it["flags"].append(flag("professional-director", f"a professional director: this person's group holds {n:,} directorships; "
                                                             f"a shared board with them joins little", {"group": gid, "directorships": n}))
        h = name_hub(holder_item_name(it)) if not it["suppressed"] else None
        if h:
            it["flags"].append(h)
        if it["view"] == "shareholders" and not it["suppressed"]:
            name = holder_item_name(it)
            m = held.get(name, 0) if name in held else held_in_group
            it["holdings"] = m
            if m >= SETTINGS["hub_holdings"]:
                it["flags"].append(flag("holding-hub", f"a holder of record in {m:,} companies in the latest file: it holds as the register states, "
                                                       f"for many; a shared holder here joins little", {"holdings": m,
                                                       "counted_on": "name" if name in held else "group"}))


def address_hub(conn, office: dict) -> dict | None:
    """A registered office shared by a busy (50) or a thousand companies in the latest file."""
    if not office.get("in_latest"):
        return None
    n = db.rows(conn, "select count(distinct entity_key) as n from pub.company_addresses where in_latest and line_1 = %s "
                      "and coalesce(line_2, '') = %s and coalesce(postcode, '') = %s",
                (office.get("line_1"), office.get("line_2") or "", office.get("postcode") or ""))[0]["n"]
    if n >= SETTINGS["thousand_address"]:
        return flag("thousand-address", f"an address with a thousand companies: {n:,} companies have their registered office here; "
                                        f"a shared address here is no connection", {"companies": n})
    if n >= SETTINGS["busy_address"]:
        return flag("busy-address", f"a busy address: {n:,} companies have their registered office here", {"companies": n})
    return None


# ── the register's own rows on an entity ────────────────────────────────────

def roles_on(conn, ev: cat.View, e: dict, allowed: set, skipped: list) -> list:
    out = []
    for entry in ROLES_ON.get(ev.name, ()):
        child, column, order = entry[:3]
        parent_col = entry[3] if len(entry) > 3 else ev.key_col
        own_entity = len(entry) > 4 and entry[4]   # the row names its own entity (a partnership), not the row it was reached from
        if child not in allowed:
            skipped.append(child)
            continue
        cv = cat.BY_NAME[child]
        if e.get(parent_col) in (None, ""):
            continue
        total, got = rows_where(conn, child, column, e[parent_col], order)
        titles = {}
        if own_entity and got:
            xv = cat.BY_NAME[cv.entity[0]]
            keys = sorted({str(r.get(cv.entity[1])) for r in got if r.get(cv.entity[1])})
            titles = {str(x["key"]): rows.title(xv, x) for x in
                      db.rows(conn, f"select *, {xv.key_col} as key from pub.{xv.name} where {xv.key_col} = any(%s)", (keys,))}
        for r in got:
            if ALREADY_LISTED.get(child) and r.get(ALREADY_LISTED[child]):
                continue
            title = titles.get(str(r.get(cv.entity[1]))) if own_entity else rows.title(ev, e)
            out.append(item(cv, r, title, via=rows.ref_of(ev, str(e[ev.key_col]))))
        if total > len(got):
            out.append({"omitted": total - len(got), "view": child, "via": rows.ref_of(ev, str(e[ev.key_col]))})
    return out


def pointing_at(conn, ev: cat.View, e: dict, allowed: set, skipped: list) -> list:
    out = []
    for child, column, order in POINTING_AT.get(ev.name, ()):
        if child not in allowed:
            skipped.append(child)
            continue
        cv = cat.BY_NAME[child]
        total, got = rows_where(conn, child, column, e[ev.key_col], order)
        if child == "gazette_liquidations" and got:
            with_liquidators(conn, got)
        for r in got:
            out.append(item(cv, r, rows.title(ev, e), via=rows.ref_of(ev, str(e[ev.key_col]))))
        if total > len(got):
            out.append({"omitted": total - len(got), "view": child, "via": rows.ref_of(ev, str(e[ev.key_col]))})
    return out


def with_liquidators(conn, notices: list) -> None:
    """Each Gazette liquidation notice row given `liquidator_names`, the liquidators the notice names
    (pub.gazette_liquidators, joined by the Gazette's notice number), so a rule can see one practitioner across a group's
    companies (Arthur, 9 December 2026, the agriculture use case folded into Deep Search). One query for the lot."""
    ids = sorted({r["notice"] for r in notices if r.get("notice")})
    names = {}
    if ids:
        for x in db.rows(conn, "select notice, name from pub.gazette_liquidators where notice = any(%s) order by notice, ordinal",
                         (ids,)):
            names.setdefault(x["notice"], []).append(x["name"])
    for r in notices:
        r["liquidator_names"] = names.get(r.get("notice"), [])


def rows_where(conn, view: str, column: str, value, order: str) -> tuple:
    return rows.rows_where(conn, view, column, value, LIMITS["roles"], order)


def key_fold(s: str) -> str:
    """The fold pub.names' fl_key and full_key are written in (links/rows.py `fold`; products do not import links/): diacritics
    decomposed and dropped, lower, apostrophes out, spaces squashed."""
    return " ".join(kn.fold_diacritics(s or "").lower().replace("'", "").replace("\u2019", "").split())


def name_keys(name: str) -> tuple:
    """(whole, first and last) for a filed name, read by keys.names.person_name as the links lane reads it: honorifics and
    post-nominals off, 'Family, Given' turned round, a one-word name a family name. Every source's order is read the one way."""
    n = kn.person_name(name or "")
    whole = key_fold(n.full)
    fl = key_fold(f"{n.given} {n.family}") if n.given and n.family else key_fold(n.family)
    return whole, fl


def first_last(name: str) -> str:
    return name_keys(name)[1]


#: the words of a name column, order-free, for the query that narrows the candidates; keys.names decides the match in Python
WORDS_SQL = "regexp_split_to_array(translate(lower(replace(replace({col}, '''', ''), '’', '')), 'āēīōū', 'aeiou'), '[^[:alnum:]]+')"
#: candidates read for each join before keys.names decides: past this many the count is said, never hidden
CANDIDATES = 2000


def name_words(fl: str) -> list:
    """The words of a first-and-last key the query looks for, macrons folded as WORDS_SQL folds them."""
    return [w for w in fl.split() if w]


def words_clause(col: str, word_lists: list) -> tuple:
    """(sql, params): rows whose name holds every word of one of the lists, in any order and with any punctuation."""
    expr = WORDS_SQL.format(col=col)
    lists = [ws for ws in dict.fromkeys(tuple(w) for w in word_lists) if ws]
    return "(" + " or ".join(f"{expr} @> %s::text[]" for _ in lists) + ")", [list(ws) for ws in lists]


def named_rows(conn, pv: cat.View, p: dict, allowed: set, skipped: list, via: str) -> list:
    """The rows of NAMED_ROWS views whose printed name is the person row's
    (folded whole, or first and last word), graded near by name."""
    out = []
    for child, col, person_col, roles in NAMED_ROWS.get(pv.name, ()):
        if child not in allowed:
            skipped.append(child)
            continue
        name = p.get(person_col) or ""
        if not name or rows.is_suppressed(pv, p):
            continue
        cv = cat.BY_NAME[child]
        whole, fl = name_keys(name)
        if not fl:
            continue
        clause, params = words_clause(col, [name_words(fl)])
        got = db.rows(conn, f"select *, {cv.key_col} as key from pub.{cv.name} where role = any(%s) and {clause} "
                            f"order by period_start desc nulls last, {cv.key_col} limit %s", [list(roles)] + params + [CANDIDATES])
        hits = [r for r in got if set(name_keys(r.get(col))) & {whole, fl}]
        for r in hits[:LIMITS["roles"]]:
            out.append(near(item(cv, r, via=via), NEAR_BY_NAME, "printed-name"))
        if len(hits) > LIMITS["roles"] or len(got) == CANDIDATES:
            out.append({"omitted": max(1, len(hits) - LIMITS["roles"]), "view": child, "via": via})
    return out


def number_joined(conn, entities: list, allowed: set, skipped: list) -> list:
    """The rows of other registers that are the same entity as an entity of
    the walk by an official number (NUMBER_JOINS): a company's charity row by
    business number. Each is an entity item in its own right, via the row it
    joins, with that row's grade and reason, rule `official-number`; one
    query per (parent view, child view)."""
    out = []
    for pv, joins in NUMBER_JOINS.items():
        parents = [e for e in entities if e["view"] == pv and "omitted" not in e]
        for child, child_col, parent_col in joins:
            if not parents:
                continue
            if child not in allowed:
                skipped.append(child)
                continue
            cv = cat.BY_NAME[child]
            by_number = {}
            for e in parents:
                n = (e["row"] or {}).get(parent_col)
                if n:
                    by_number.setdefault(str(n), e)
            if not by_number:
                continue
            got = db.rows(conn, f"select *, {cv.key_col} as key from pub.{cv.name} where {child_col} = any(%s) order by {cv.key_col}", (sorted(by_number),))
            for r in got:
                parent = by_number.get(str(r.get(child_col)))
                if parent is None:
                    continue
                it = item(cv, r, via=parent["ref"], rule="official-number", hop=None)
                it["hop"] = it["dates"]
                if parent["grade"] == "near":
                    near(it, parent["reason"], parent.get("rule") or "official-number")
                out.append(it)
    return out


def name_joined(conn, people: list, allowed: set, skipped: list) -> tuple:
    """The rows of NAME_JOIN_TO views whose name is a person item's (folded
    whole, or first and last word), for every person item at once, graded
    near by name with the view's reason: a view no link reaches yet prints a
    namesake set apart rather than a blank that reads as a clear. `people`:
    items of NAME_JOIN_FROM views. Returns ({person ref: [items]}, omitted). Both sides are read by keys.names, whatever
    order a source files a name in ('MCINDOE, Johanna Maria' meets 'Johanna Maria MCINDOE')."""
    wanted, words = {}, []
    for p in people:
        col = NAME_JOIN_FROM.get(p["view"])
        name = (p.get("row") or {}).get(col) if col else None
        if not name or p.get("suppressed"):
            continue
        whole, fl = name_keys(name)
        if whole:
            wanted.setdefault(whole, []).append(p["ref"])
        if fl and fl != whole:
            wanted.setdefault(fl, []).append(p["ref"])
            words.append(name_words(fl))
        elif fl:
            words.append(name_words(fl))
    out, omitted = {}, 0
    if not wanted:
        return out, omitted
    for child, col, order, reason in NAME_JOIN_TO:
        if child not in allowed:
            skipped.append(child)
            continue
        cv = cat.BY_NAME[child]
        clause, params = words_clause(col, words)
        if not params:
            continue
        found = db.rows(conn, f"select *, {cv.key_col} as key from pub.{cv.name} where {clause} "
                              f"order by {order} desc nulls last, {cv.key_col} limit %s", params + [CANDIDATES])
        hits = [r for r in found if any(k in wanted for k in name_keys(r.get(col)))]
        got = hits[:LIMITS["roles"]]
        omitted += max(0, len(hits) - len(got)) + (1 if len(found) == CANDIDATES else 0)
        titles = {}
        if cv.entity and got:
            ev = cat.BY_NAME[cv.entity[0]]
            keys = sorted({str(r.get(cv.entity[1])) for r in got if r.get(cv.entity[1])})
            if keys:
                titles = {str(e["key"]): rows.title(ev, e) for e in db.rows(conn, f"select *, {ev.key_col} as key from pub.{ev.name} where {ev.key_col} = any(%s)", (keys,))}
        failures = {}
        if child in FAILURE_OF and got:
            failures = company_failures(conn, sorted({str(r.get(FAILURE_OF[child])) for r in got if r.get(FAILURE_OF[child])}))
        for r in got:
            if ALREADY_LISTED.get(child) and r.get(ALREADY_LISTED[child]):
                continue
            refs = {ref for k in name_keys(r.get(col)) for ref in wanted.get(k, ())} - {rows.ref_of(cv, str(r.get(cv.key_col)))}
            for ref in sorted(refs):
                it = near(item(cv, r, titles.get(str(r.get(cv.entity[1]))) if cv.entity else None, via=ref), reason, "same-name")
                if child in FAILURE_OF:
                    it["failure"] = failures.get(str(r.get(FAILURE_OF[child])))
                out.setdefault(ref, []).append(it)
    return out, omitted


def company_failures(conn, keys: list) -> dict:
    """{company key: {"status", "notice", "on"}} for the companies among `keys` that failed: an insolvent status in the latest
    file, or a Gazette liquidation notice on it (its earliest, with the notice's ref and date). Two queries."""
    out = {}
    if not keys:
        return out
    for c in db.rows(conn, "select key, status from pub.companies where key = any(%s)", (keys,)):
        if INSOLVENT_STATUS.search(c.get("status") or ""):
            out[str(c["key"])] = {"status": c["status"], "notice": None, "on": None}
    lv = cat.BY_NAME["gazette_liquidations"]
    for n in db.rows(conn, f"select distinct on (register_key) register_key, {lv.key_col} as key, published_on from pub.gazette_liquidations "
                           f"where register_key = any(%s) order by register_key, published_on", (keys,)):
        f = out.setdefault(str(n["register_key"]), {"status": None})
        f.update(notice=rows.ref_of(lv, str(n["key"])), on=str(n["published_on"]) if n.get("published_on") else None)
    # the companies file's insolvency appointments (2 November 2026): its earliest that follows no resolution of solvency, where the
    # Gazette gave none, or where the file's is earlier
    iv = cat.BY_NAME["company_insolvencies"]
    for n in db.rows(conn, f"select distinct on (entity_key) entity_key, {iv.key_col} as key, appointed_on from pub.company_insolvencies v "
                           f"where entity_key = any(%s) and not coalesce(resolution_of_solvency, false) "
                           f"and coalesce((to_jsonb(v)->>'in_latest')::boolean, true) order by entity_key, appointed_on",
                     (keys,)):
        f = out.setdefault(str(n["entity_key"]), {"status": None})
        on = str(n["appointed_on"]) if n.get("appointed_on") else None
        if not f.get("notice") or (on and f.get("on") and on < f["on"]):
            f.update(notice=rows.ref_of(iv, str(n["key"])), on=on)
    return out


def listable(v: cat.View, r: dict) -> bool:
    """False for a row the report never lists however it is reached: an
    expense release's per-category line (the totals and the money outside
    them are listed; the lines behind them are in the view, not the memo)."""
    return not (v.name in EXPENSE_VIEWS and (r.get("role") or "") not in EXPENSE_ROLES)


def adopted_group(conn, ref: str, sv: cat.View, cache: dict) -> dict:
    """The group a filed row (a donation, a loan, a disclosure, an interest)
    takes: that of the person row a confirmed link names, the first by ref
    when several; how many groups those person rows fall in is counted."""
    none = {"built": True, "why": NO_GROUP_FOR_FILED.format(view=sv.name), "rows": [ref], "size": 1, "contested": False, "omitted": 0,
            "group_id": None, "settings": None, "via": None, "via_groups": 0}
    L = links_of(conn, [ref])
    people = []
    for l in L["confirmed"]:
        hit = resolve(conn, l["other"], cache)
        if hit and hit[0].kind == "person":
            people.append(l["other"])
    if not people:
        return none
    people = sorted(set(people))[:ADOPT_FROM]
    groups = {}
    for pref in people:
        g = group_of(conn, pref)
        groups.setdefault(g.get("group_id") or pref, (pref, g))
    via, g = groups[min(groups, key=lambda k: groups[k][0])]
    g = dict(g, via=via, via_groups=len(groups), why=ADOPTED_GROUP.format(view=sv.name, via=via)
             + (f"; confirmed links name person rows in {len(groups)} groups, and the first by ref is walked" if len(groups) > 1 else ""))
    g["rows"] = [ref] + [r for r in g["rows"] if r != ref]
    g["size"] = g["size"] + (0 if ref in group_of(conn, via)["rows"] else 1)
    return g


# ── the walk ────────────────────────────────────────────────────────────────

def link_item(conn, l: dict, cache: dict, allowed: set, skipped: list, via: str = None) -> dict | None:
    hit = resolve(conn, l["other"], cache)
    if not hit:
        return {"ref": l["other"], "missing": True, "rule": l["rule"], "grade": l["grade"], "reason": l.get("reason"), "via": via or l["this"],
                "statement": f"{l['other']}: row not found in the published views (its key has moved or it was withdrawn)", "flags": [],
                "dates": {"undated": True, "text": rows.UNDATED}, "citation": {"view": "", "key": l["other"]}, "kind": "", "view": "",
                "register": rows.split_ref(l["other"])[0], "title": l["other"], "suppressed": False, "row": {}, "note": ""}
    v, r = hit
    if v.name not in allowed:
        skipped.append(v.name)
        return None
    if not listable(v, r):
        return None   # a per-category expense line: the named route's filter holds for a link too (totals and money outside the total only)
    sits_on = rows.entities_of(conn, v, r)
    ev, e = sits_on[0] if sits_on else (None, None)
    it = item(v, r, rows.entities_title(sits_on), via=via or l["this"], rule=l["rule"], evidence=l.get("evidence"),
              watch=l.get("watch") or [], decision=l.get("decision"), **({"path": l["path"]} if l.get("path") else {}))
    if e:
        it["entity"] = item(ev, e)
    if l["grade"] == "near":
        near(it, l.get("reason") or "the rule that joined these rows grades the link near", l["rule"])
    return it


def related_item(conn, l: dict, cache: dict, allowed: set, skipped: list) -> dict | None:
    """A related link (ruling 106 (2)) as the report states it: the other
    company as itself, graded `related`, never confirmed and never near (no
    reason: nothing says the two may be one). The statement is the relation
    in words with the two companies in the evidence's date order
    (`evidence.earlier`, then `evidence.later`; by registration date, then
    key, where the evidence names no order), and `people` the persons the
    links lane confirmed on both (`evidence.shared_rows`, one per group),
    each by their own row on this side, cited; a row suppressed, not found or
    outside the template is counted in `people_hidden`, never named, and no
    name is taken from the evidence. The other company is not walked: its
    rows are its own report's."""
    hit, here = resolve(conn, l["other"], cache), resolve(conn, l["this"], cache)
    if not hit or not here:
        return None
    (v, r), (hv, hr) = hit, here
    if v.name not in allowed:
        skipped.append(v.name)
        return None
    ev = l.get("evidence") if isinstance(l.get("evidence"), dict) else {}
    relation = l.get("relation") or RELATION_UNSTATED
    pair = {l["this"]: (hv, hr), l["other"]: (v, r)}
    if {ev.get("earlier"), ev.get("later")} == set(pair):
        earlier, later = ev["earlier"], ev["later"]
    else:
        def when(x):
            pv, pr = pair[x]
            return (pr.get(pv.start) or dt.date.max if pv.start else dt.date.max, x)
        earlier, later = sorted(pair, key=when)
    def named(x):
        pv, pr = pair[x]
        d = pr.get(pv.start) if pv.start else None
        return f"{rows.title(pv, pr)} (registered {rows.fmt(d, pv.start)})" if d else f"{rows.title(pv, pr)} (registration date not stated)"
    it = item(v, r, rows.title(hv, hr), via=l["this"], rule=l["rule"], evidence=ev, watch=l.get("watch") or [], decision=l.get("decision"))
    it.update(grade=RELATED, reason=None, relation=relation, earlier=earlier, later=later, this_is_earlier=earlier == l["this"],
              order=ev.get("order"), statement=f"{named(earlier)} {relation} {named(later)}")
    side = "earlier" if earlier == l["this"] else "later"
    people, hidden, groups = [], 0, set()
    shared = [p for p in (ev.get("shared_rows") or []) if isinstance(p, dict)]
    for p in shared[:LIMITS["related_people"]]:
        g = p.get("group") or p.get(side)
        if g in groups:
            continue
        groups.add(g)
        phit = resolve(conn, p.get(side) or "", cache)
        if not phit or phit[0].name not in allowed or rows.is_suppressed(*phit):
            hidden += 1
            continue
        pv, pr = phit
        people.append(item(pv, pr, rows.title(hv, hr), via=l["this"], rule=l["rule"]))
    it["people"], it["people_hidden"] = people, hidden
    it["shared_people"] = max(int(ev.get("shared_people") or 0), len(people) + hidden)
    return it


def current_role(r: dict) -> bool:
    """A role row still in the latest file with no end filed."""
    return bool(r.get("in_latest", True)) and not r.get("ended_on")


def officers_in_order(officers: list) -> list:
    """The unsuppressed officers, current ones first (a role in the latest file with no end filed), each part in the order listed,
    so the limit cuts a past officer before a current one."""
    return sorted((o for o in officers if not o["suppressed"]), key=lambda o: not current_role(o["row"]))


def officers_left_current(officers: list) -> int:
    """How many current officers are past the limit: those follow_officers does not read."""
    return sum(1 for o in officers_in_order(officers)[LIMITS["officers"]:] if current_role(o["row"]))


def holdings_of_company(conn, o: dict) -> list:
    """The current shareholdings filed under a company holder's exact name, as row refs; [] for a person."""
    name = (o.get("title") or "").split(" · ")[0].strip()
    if not name or o.get("kind") != "organisation":
        return []
    got = db.rows(conn, "SELECT key FROM pub.shareholders WHERE lower(name) = lower(%s) AND in_latest "
                        "AND shareholder_type = 'company' AND NOT suppressed LIMIT %s", (name, LIMITS["officer_rows"] + 1))
    return [f"shareholders:{r['key']}" for r in got]


def follow_officers(conn, ref: str, officers: list, allowed: set, skipped: list, cache: dict, near_links: bool = True,
                    aside: list | None = None) -> tuple:
    """From an organisation start, each officer on it one step: the rows of
    the officer's group (confirmed links) the template allows, and beside
    them the rows the officer's near links reach (a namesake's companies,
    set apart with the link's own reason), role rows only when current, the
    companies and societies they sit on, and the notices pointing at those;
    every item near by the through-people default (NEAR_THROUGH_OFFICER),
    via the officer's row on the start; a near-linked row carries the link's
    rule and, after the officer's reason, the link's (NEAR_OFFICER_LINK), so
    a reader sees a namesake's companies set apart rather than nothing.
    Both under the same officer limits, current officers before past ones. Returns (items, officers followed,
    officers past the limit, near links past the limit). With `near_links`
    off (the first stage, ruling 157), an officer's near links are counted into
    `aside` and never listed or followed."""
    out, seen = [], set()
    followed = officers_in_order(officers)[:LIMITS["officers"]]
    links_omitted = 0
    for o in followed:
        g = group_of(conn, o["ref"])
        reason = NEAR_THROUGH_OFFICER.format(who=o["title"])
        if g.get("contested"):
            reason = NEAR_CONTESTED_GROUP + "; " + reason
        count = {"rows": 0}
        for mref in g["rows"]:
            if mref != o["ref"]:
                _officer_row(conn, ref, o, mref, reason, "through-officer", None, allowed, skipped, cache, seen, count, out)
        if o.get("kind") == "organisation" and o["view"] in HOLDER_VIEWS:
            # a company that holds shares: its other holdings by its exact name, a company's name being unique on the
            # register (9 December 2026: the links lane joins no company holder's rows)
            for mref in holdings_of_company(conn, o):
                if mref not in g["rows"]:
                    _officer_row(conn, ref, o, mref, reason, "through-officer", None, allowed, skipped, cache, seen, count, out)
        L = links_of(conn, [o["ref"]])
        links_omitted += L["omitted"]
        if not near_links:
            if aside is not None:
                aside.append(len(L["near"]))
            L["near"] = []
        for l in L["near"]:
            if l["other"] in g["rows"] or l["other"] == o["ref"]:
                continue
            link = {"rule": l["rule"], "evidence": l.get("evidence"), "watch": l.get("watch") or [], "decision": l.get("decision")}
            why = NEAR_OFFICER_LINK.format(officer=reason, link=l.get("reason") or "the rule that joined these rows grades the link near")
            _officer_row(conn, ref, o, l["other"], why, l["rule"], link, allowed, skipped, cache, seen, count, out)
    # one omitted line per (view, officer), counted
    merged, counts = [], {}
    for it in out:
        if "omitted" in it:
            counts[(it["view"], it["via"])] = counts.get((it["view"], it["via"]), 0) + it["omitted"]
        else:
            merged.append(it)
    merged += [{"omitted": n, "view": v, "via": via} for (v, via), n in counts.items()]
    return merged, len(followed), max(0, len(officers_in_order(officers)) - len(followed)), links_omitted


def beside_officers(conn, ref: str, officers: list, allowed: set, skipped: list) -> list:
    """From an organisation start, the current directors of each company a followed officer sits on (the companies the walk reached
    through an officer's own rows, never through a near link), to LIMITS["beside"] a company, the officer's own row there left out:
    each near (NEAR_BESIDE), `through` the officer, `beside` set, `via` the company, depth 2 (2 November 2026: who sat beside the
    officers elsewhere, for shared-boards). A company over the limit says how many more."""
    if "directors" not in allowed:
        skipped.append("directors")
        return []
    dv, out = cat.BY_NAME["directors"], []
    titles = {it["ref"]: it["title"] for it in officers if "omitted" not in it}
    cos = [it for it in officers if "omitted" not in it and it["view"] == "companies" and it.get("through") and not it.get("near_link")
           and it["ref"] != ref]
    for c in cos:
        key = c["ref"].split(":", 1)[1]
        own = sorted(it["ref"].split(":", 1)[1] for it in officers if "omitted" not in it and it.get("through") == c["through"]
                     and it["view"] == "directors")
        got = db.rows(conn, f"select *, {dv.key_col} as key, count(*) over () as total from pub.directors where entity_key = %s "
                            f"and coalesce(in_latest, true) and ended_on is null and not ({dv.key_col} = any(%s)) "
                            f"order by appointed_on, {dv.key_col} limit %s", (key, own, LIMITS["beside"]))
        total = got[0]["total"] if got else 0
        why = NEAR_BESIDE.format(who=titles.get(c["through"], "an officer"), company=c["title"])
        for r in got:
            r.pop("total", None)
            out.append(near(item(dv, r, c["title"], via=c["ref"], through=c["through"], depth=2, beside=True), why, "beside-officer"))
        more = total - len(got)
        if more > 0:
            out.append({"omitted": more, "view": "directors", "via": c["ref"]})
    return out


def org_fold(name: str) -> str:
    """A body's name for a whole-name match: folded as the name keys are, a trailing "limited" or "ltd" off."""
    return ORG_SUFFIX.sub("", key_fold(name or "")).strip()


def organisation_named(conn, sv: cat.View, sr: dict, allowed: set, skipped: list) -> list:
    """The rows of ORG_NAME_JOIN views that name a body whose name is the start's own (whole, folded, the legal ending off), near by
    name with the view's reason; a name of one word is never looked for (too many bodies share it)."""
    out = []
    want = org_fold(rows.title(sv, sr))
    if len(want.split()) < 2:
        return out
    for child, col, kind_col, kinds, order, reason in ORG_NAME_JOIN.get(sv.name, ()):
        if child not in allowed:
            skipped.append(child)
            continue
        cv = cat.BY_NAME[child]
        expr = f"regexp_replace(lower(translate({col}, 'āēīōūĀĒĪŌŪ', 'aeiouAEIOU')), '[\\s,.]+(limited|ltd)\\.?$', '')"
        got = db.rows(conn, f"select *, {cv.key_col} as key from pub.{cv.name} where {kind_col} = any(%s) and {expr} = %s "
                            f"order by {order} desc nulls last, {cv.key_col} limit %s", (list(kinds), want, LIMITS["roles"] + 1))
        for r in got[:LIMITS["roles"]]:
            if org_fold(r.get(col)) == want:
                out.append(near(item(cv, r, None, via=rows.ref_of(sv, str(sr[sv.key_col]))), reason, "same-name"))
        if len(got) > LIMITS["roles"]:
            out.append({"omitted": 1, "view": child, "via": rows.ref_of(sv, str(sr[sv.key_col]))})
    return out


def officers_named(conn, officers: list, allowed: set, skipped: list) -> list:
    """From an organisation start, the rows of the views no link reaches yet (NAME_JOIN_TO: a charity officer row, a regulator's
    listed party, a past role the business-number register states) that carry a followed officer's name, the same way a person
    start's own name is looked for (2 November 2026): each near by name, `through` the officer, `near_link` set, so every rule
    reads it as a namesake's until a rule confirms it, never the officer's own. The officers followed are follow_officers' (the
    unsuppressed ones, to LIMITS["officers"]); the count past the limit is one omitted line."""
    followed = [o for o in officers_in_order(officers)[:LIMITS["officers"]] if o["view"] in NAME_JOIN_FROM]
    joined, omitted = name_joined(conn, followed, allowed, skipped)
    out = []
    for o in followed:
        for it in joined.get(o["ref"], ()):
            near(it, NEAR_OFFICER_NAMED.format(officer=NEAR_THROUGH_OFFICER.format(who=o["title"]), reason=it["reason"]), it["rule"])
            it["through"], it["depth"], it["near_link"] = o["ref"], 1, True
            out.append(it)
    if omitted:
        out.append({"omitted": omitted, "view": NAME_JOIN_TO[0][0], "via": followed[0]["ref"]})
    return out


def _officer_row(conn, ref: str, o: dict, mref: str, reason: str, rule: str, link: dict | None, allowed: set, skipped: list, cache: dict,
                 seen: set, count: dict, out: list) -> None:
    """One row reached from a followed officer (a row of the officer's group,
    or one a near link of the officer's reaches): the row, each entity it sits on once,
    and the notices on a company; all near with `reason` and `rule`; a
    near-linked row carries the link's evidence too."""
    hit = resolve(conn, mref, cache)
    if not hit:
        return
    mv, mr = hit
    if mv.name not in allowed:
        skipped.append(mv.name)
        return
    if (mv.name in ROLE_VIEWS and not current_role(mr)) or not listable(mv, mr):
        return
    sits_on = rows.entities_of(conn, mv, mr)
    ev, e = sits_on[0] if sits_on else (None, None)
    if e and rows.ref_of(ev, str(e[ev.key_col])) == ref:
        return   # the officer's row on the start itself is already listed
    if count["rows"] >= LIMITS["officer_rows"]:
        out.append({"omitted": 1, "view": mv.name, "via": o["ref"]})
        return
    count["rows"] += 1
    extra = dict(link, near_link=True) if link else {}
    it = near(item(mv, mr, rows.entities_title(sits_on), via=o["ref"], through=o["ref"], depth=1, **extra), reason, rule)
    out.append(it)
    for ev, e in sits_on:
        eref = rows.ref_of(ev, str(e[ev.key_col]))
        if eref in seen:
            continue
        seen.add(eref)
        eit = near(item(ev, e, via=it["ref"], through=o["ref"], hop=it["dates"], depth=1, **({"near_link": True} if link else {})), reason, rule)
        out.append(eit)
        if ev.name == "companies":
            for pit in pointing_at(conn, ev, e, allowed, skipped):
                if "omitted" not in pit:
                    near(pit, reason, rule)
                    pit["through"], pit["depth"] = o["ref"], 1
                    if link:
                        pit["near_link"] = True
                out.append(pit)


def office_companies(conn, ref: str, office: dict, allowed: set, skipped: list) -> tuple:
    """The other companies whose registered office in the latest file is the
    start's, when the office is not a hub (fewer than `busy_address`), near:
    an office is not a person. Returns (items, companies at the office, listed)."""
    if "companies" not in allowed:
        skipped.append("companies")
        return [], 0, 0
    cv = cat.BY_NAME["companies"]
    got = db.rows(conn, "select c.*, c.key as key, count(*) over () as total from pub.company_addresses a join pub.companies c on c.key = a.entity_key "
                        "where a.in_latest and a.line_1 = %s and coalesce(a.line_2, '') = %s and coalesce(a.postcode, '') = %s and a.entity_key <> %s "
                        "order by c.registered_on desc nulls last, c.key limit %s",
                  (office.get("line_1"), office.get("line_2") or "", office.get("postcode") or "", office["entity_key"], LIMITS["office"]))
    total = got[0]["total"] if got else 0
    if total + 1 >= SETTINGS["busy_address"]:
        return [], total + 1, 0   # a hub: flagged on the entity, and nobody at it is listed
    via = rows.ref_of(cat.BY_NAME["company_addresses"], str(office["key"]))
    out = []
    for r in got:
        r.pop("total", None)
        out.append(near(item(cv, r, via=via, through=ref), NEAR_SHARED_OFFICE, "shared-office"))
    if total > len(got):
        out.append({"omitted": total - len(got), "view": "companies", "via": via})
    return out, total + 1, len(got)


def resolve_holders(conn, holders: list) -> dict:
    """{holder row key: (company row, how, same-name count)} for company
    holders of record: by business number when the file carries one, else by
    the name, case ignored (Arthur, 2 November 2026: 1,107 of 1,397 holders
    named as a partnership differed from its register name only in case), when
    one company of that name is in the register; two queries for the lot."""
    out = {}
    by_nzbn = {h["key"]: h["holder_nzbn"] for h in holders if h.get("holder_nzbn")}
    by_name = {h["key"]: (h.get("name") or "").strip().upper() for h in holders if not h.get("holder_nzbn") and (h.get("name") or "").strip()}
    if by_nzbn:
        found = {r["nzbn"]: r for r in db.rows(conn, "select *, key as key from pub.companies where nzbn = any(%s)", (sorted(set(by_nzbn.values())),))}
        for k, n in by_nzbn.items():
            if n in found:
                out[k] = (found[n], "nzbn", 1)
    if by_name:
        found = {}
        for r in db.rows(conn, "select *, key as key from pub.companies where upper(name) = any(%s) order by key", (sorted(set(by_name.values())),)):
            found.setdefault((r["name"] or "").upper(), []).append(r)
        for k, n in by_name.items():
            rows_ = found.get(n, [])
            out[k] = (rows_[0] if len(rows_) == 1 else None, "name", len(rows_))
    return out


def chain(conn, start_ref: str, start_row: dict, allowed: set, skipped: list, chain_depth: int) -> tuple:
    """The holding chain above a company: its company holders of record
    resolved to their own register rows (depth 1), their holders, and so on
    to `chain_depth` (at most LIMITS["chain"]). Each company item carries its
    depth, the holder row it came through (`via`), that row's dates as the
    hop and the shares as filed; each holder row its depth and the company it
    is on. A hop by business number is confirmed; by a name one company
    carries, near; a name several carry, or none, is not followed and says
    so; a company met twice is listed once; at the depth limit a company
    holder says the chain goes on. On each company above, the notices
    pointing at it (a liquidation, a removal, a possession) and its current
    directors are listed with the company's grade, via the company, marked
    `above` with the company's depth. Returns (items, stats)."""
    stats = {"depth": 0, "companies": 0, "holders": 0, "cut": 0, "cycles": 0, "unresolved": 0, "omitted": 0, "above_notices": 0, "above_directors": 0}
    depth = min(int(chain_depth or 0), LIMITS["chain"])
    if depth < 1:
        return [], stats
    if "shareholders" not in allowed or "companies" not in allowed:
        skipped.append("shareholders" if "shareholders" not in allowed else "companies")
        return [], stats
    cv, sv = cat.BY_NAME["companies"], cat.BY_NAME["shareholders"]
    out = []
    seen = {start_row["key"]}
    frontier = [(start_row, 0, "confirmed", None)]   # (company row, depth, grade, reason)
    for d in range(1, depth + 1):
        if not frontier:
            break
        stats["depth"] = d
        keys = [c["key"] for c, *_ in frontier]
        below = {c["key"]: (c, g, why) for c, _, g, why in frontier}
        got = db.rows(conn, "select *, key as key, count(*) over (partition by entity_key) as total, "
                            "row_number() over (partition by entity_key order by shares desc nulls last, key) as rn "
                            "from pub.shareholders where entity_key = any(%s) and in_latest order by entity_key, rn", (keys,))
        holders = []
        for r in got:
            if r.pop("rn") > LIMITS["chain_holders"]:
                stats["omitted"] += 1
                continue
            r.pop("total", None)
            holders.append(r)
        company_holders = [r for r in holders if company_holder(r)]
        resolved = resolve_holders(conn, company_holders)
        next_frontier = []
        for r in holders:
            c, below_grade, below_why = below[r["entity_key"]]
            if d > 1:   # depth 1 holders are the start's own rows, listed in `roles` already; the chain lists the rest
                hit = near(item(sv, r, rows.title(cv, c), via=rows.ref_of(cv, str(c["key"])), depth=d - 1), below_why, "chain") \
                    if below_grade == "near" else item(sv, r, rows.title(cv, c), via=rows.ref_of(cv, str(c["key"])), depth=d - 1)
                out.append(hit)
                stats["holders"] += 1
            if r["key"] not in resolved:
                continue   # a person, or a holder with no name: the chain ends at a person
            crow, how, n = resolved[r["key"]]
            holder_ref = rows.ref_of(sv, str(r["key"]))
            if crow is None:
                stats["unresolved"] += 1
                out.append({"chain_note": f"{rows.title(sv, r)}: not followed; {n} companies of this name in the register" if n
                            else f"{rows.title(sv, r)}: not followed; no company of this name in the register (an overseas company, a trust or a body of another kind)",
                            "via": holder_ref, "depth": d})
                continue
            if crow["key"] in seen:
                stats["cycles"] += 1
                out.append({"chain_note": f"{rows.title(cv, crow)} is listed above: a company met twice (a cycle, or two paths)", "via": holder_ref, "depth": d})
                continue
            if stats["companies"] >= LIMITS["chain_companies"]:
                stats["omitted"] += 1
                continue
            seen.add(crow["key"])
            stats["companies"] += 1
            hop = rows.dates(sv, r)
            it = item(cv, crow, via=holder_ref, through=rows.ref_of(cv, str(c["key"])), hop=hop, depth=d,
                      hop_text=f"holds {rows.fmt(r.get('shares'), 'shares')} shares of record in {rows.title(cv, c)}, as filed ({hop['text']})")
            grade, why = below_grade, below_why
            if how == "name":
                grade, why = "near", NEAR_HOLDER_BY_NAME.format(n=n)
            if grade == "near":
                near(it, why, "chain")
            if d == depth:
                it["chain_goes_on"] = True
                it["note"] = CHAIN_GOES_ON
                stats["cut"] += 1
            out.append(it)
            out += above_company(conn, cv, crow, it, d, allowed, skipped, stats)
            next_frontier.append((crow, d, grade, why))
        frontier = next_frontier
    return out, stats


def above_company(conn, cv: cat.View, crow: dict, it: dict, d: int, allowed: set, skipped: list, stats: dict) -> list:
    """What is read on a company above in the chain: the notices pointing at
    it and its current directors, each via the company, with the company's
    grade and reason, marked `above` at the company's depth."""
    out = []
    cref = rows.ref_of(cv, str(crow["key"]))
    for pit in pointing_at(conn, cv, crow, allowed, skipped):
        if "omitted" in pit:
            out.append(pit)
            continue
        pit.update(above=True, depth=d, through=cref)
        if it["grade"] == "near":
            near(pit, it["reason"], "chain")
        out.append(pit)
        stats["above_notices"] += 1
    if "directors" not in allowed:
        skipped.append("directors")
        return out
    dv = cat.BY_NAME["directors"]
    total, got = rows.rows_where(conn, "directors", "entity_key", crow["key"], LIMITS["officer_rows"], "appointed_on")
    for r in got:
        if not current_role(r):
            continue
        dit = item(dv, r, rows.title(cv, crow), via=cref, above=True, depth=d, through=cref)
        if it["grade"] == "near":
            near(dit, it["reason"], "chain")
        out.append(dit)
        stats["above_directors"] += 1
    if total > len(got):
        out.append({"omitted": total - len(got), "view": "directors", "via": cref})
    # a limited partnership has general partners, not directors: its current ones, by its business number (read since 1 November 2026)
    if "partnership" in (crow.get("entity_type") or "").lower() and crow.get("nzbn"):
        if "limited_partnership_partners" not in allowed:
            skipped.append("limited_partnership_partners")
            return out
        lp = db.rows(conn, "select key from pub.limited_partnerships where nzbn = %s", (str(crow["nzbn"]),))
        if lp:
            pv = cat.BY_NAME["limited_partnership_partners"]
            total, got = rows.rows_where(conn, "limited_partnership_partners", "partnership_key", lp[0]["key"], LIMITS["officer_rows"], "started_on")
            for r in got:
                if not r.get("current"):
                    continue
                pit = item(pv, r, rows.title(cv, crow), via=cref, above=True, depth=d, through=cref)
                if it["grade"] == "near":
                    near(pit, it["reason"], "chain")
                out.append(pit)
                stats["above_partners"] = stats.get("above_partners", 0) + 1
            if total > len(got):
                out.append({"omitted": total - len(got), "view": "limited_partnership_partners", "via": cref})
    return out


def walk(conn, ref: str, allowed: set, depth: int = 2, buckets=None, chain_depth: int = 0, near_links: bool = True,
         limits: dict | None = None) -> dict:
    """The walk from one row. `allowed`: the published views the template
    names. `depth`: 1 = the group and the entities it sits on; 2 = also the
    other rows on those entities (near). `buckets`: the walk's buckets some
    section of the template draws on (all when None); the officers, office
    and chain reaches run only when asked for. `chain_depth`: how many
    company holders up the chain is followed from a company start.
    `near_links`: False for the one report's first stage (ruling 157): no
    near link is listed or followed, no row is matched by a name or an
    office, and no holder is resolved by name; each near link met is
    counted into `near_set_aside` (and `name_reads_skipped` says the name
    searches did not run), so the report can say what waits for stage 2.
    `limits`: the entities listed and expanded, where the template raises
    them (`RAISABLE`, its ceilings held when the template is loaded)."""
    lim = {**LIMITS, **{k: v for k, v in (limits or {}).items() if k in RAISABLE}}
    cache = {}
    aside = []
    wanted = set(BUCKETS if buckets is None else buckets)
    hit = resolve(conn, ref, cache)
    if not hit:
        return {"found": False, "why": f"{ref}: no published row has this ref"}
    sv, sr = hit
    skipped = []
    out = {"found": True, "start": item(sv, sr, rows.entities_title(rows.entities_of(conn, sv, sr))), "settings": dict(SETTINGS), "limits": dict(lim), "skipped": skipped,
           "members": [], "confirmed": [], "near": [], "entities": [], "roles": [], "pointing": [], "second": [], "named": [], "hubs": [],
           "officers": [], "office": [], "chain": [], "beside": [], "chain_stats": {}, "related": [],
           "officers_followed": 0, "officers_omitted": 0, "officers_omitted_current": 0, "officers_listed": None, "officers_suppressed": 0, "office_companies": 0, "office_listed": 0}
    if sv.name not in allowed:
        out["start_outside_template"] = True
    # 1. the group: a person's own; a filed row takes the group of the person row a confirmed link names; an organisation needs none
    sk = cat.kind_of(sv, sr)   # a body in a table of people and bodies is walked as a body (finding 16)
    if sk == "person":
        g = group_of(conn, ref)
    elif sk == "figure" and links_built(conn):
        g = adopted_group(conn, ref, sv, cache)
    else:
        g = {"built": links_built(conn), "why": "an organisation needs no group: its official number is the link",
             "rows": [ref], "size": 1, "contested": False, "omitted": 0, "group_id": None, "settings": None}
    out["group"] = {k: g.get(k) for k in ("built", "why", "group_id", "contested", "settings", "size", "omitted", "via", "via_groups")}
    subject_person = sk == "person" or bool(g.get("via"))   # a filed row walking a person's group is graded as a person's walk
    member_refs = [ref] + [r for r in g["rows"] if r != ref]      # the start first: its own entity is confirmed whatever other member reaches it
    members = set(member_refs)
    others = []
    for mref in member_refs:
        mhit = resolve(conn, mref, cache)
        if not mhit:
            continue
        mv, mr = mhit
        if mv.name not in allowed:
            skipped.append(mv.name)
            continue
        if mref != ref and not listable(mv, mr):
            continue
        sits_on = rows.entities_of(conn, mv, mr)
        it = item(mv, mr, rows.entities_title(sits_on), via=None if mref == ref else ref)
        if g["contested"] and mref != ref:
            near(it, NEAR_CONTESTED_GROUP)
        out["members"].append(it)
        for n, (ev, e) in enumerate(sits_on):
            eit = item(ev, e, via=mref, hop=it["dates"])
            if it["grade"] == "near":
                near(eit, it["reason"])
            # the other companies of one notice wait behind every member's own entity, so a notice of sixty takes no other's place
            (others if n else out["entities"]).append(eit)
        # a member row with child rows of its own (an interests return and its declarations) is its own entity: the subject's own filing
        if mv.name in ROLES_ON and mv.kind != "organisation":
            eit = item(mv, mr, via=None if mref == ref else ref, hop=it["dates"])
            if it["grade"] == "near":
                near(eit, it["reason"])
            out["entities"].append(eit)
        # rows that carry this person's printed name and no key (the expense releases): by name, near
        for nit in (named_rows(conn, mv, mr, allowed, skipped, mref) if near_links else ()):
            if "omitted" in nit:
                out["roles"].append(nit)
            elif it["grade"] == "near":
                out["named"].append(near(nit, NEAR_THROUGH_NEAR.format(reason=it["reason"]), nit["rule"]))
            else:
                out["named"].append(nit)
    # 2. the links, confirmed and near
    L = links_of(conn, member_refs)
    if not near_links:
        aside.append(len(L["near"]))
        L["near"] = []
    out["links_built"] = L["built"]
    out["links_omitted"] = L["omitted"]
    for l in L["confirmed"]:
        it = link_item(conn, l, cache, allowed, skipped)
        if it:
            it["in_group"] = l["other"] in members
            out["confirmed"].append(it)
            if not it.get("missing") and it["kind"] == "organisation" and l["other"] not in members:
                out["entities"].append(dict(it, hop=it["dates"]))
    for l in L["near"]:
        it = link_item(conn, l, cache, allowed, skipped)
        if it:
            out["near"].append(it)
            if not it.get("missing") and it["kind"] == "organisation":
                out["entities"].append(dict(it, hop=it["dates"]))
    related_pairs = set()

    def add_related(links):   # each pair once, whichever end the walk met it from; never an entity, never walked
        for l in links:
            pair = frozenset((l["this"], l["other"]))
            if pair in related_pairs:
                continue
            related_pairs.add(pair)
            it = related_item(conn, l, cache, allowed, skipped)
            if it:
                out["related"].append(it)
    add_related(L["related"])
    # an organisation start is its own entity (a person start with child rows was added with the members, above)
    if sv.kind == "organisation" and sv.name in allowed and sv.name in ROLES_ON:
        out["entities"].insert(0, item(sv, sr))
    # the rows of other registers that are the same entity by an official number (a company's charity row): entities too, with the parent's grade
    out["entities"] += number_joined(conn, out["entities"], allowed, skipped)
    # an organisation start's own name among the rows that name a body by name only: near (2 November 2026)
    if sk == "organisation" and near_links:
        out["named"] += organisation_named(conn, sv, sr, allowed, skipped)
    # the rows of views no link reaches yet that carry a member's name (a charity officer): near by name, listed with the member's grade
    joined, joined_omitted = name_joined(conn, [m for m in out["members"] if m["kind"] == "person"], allowed, skipped) if near_links else ({}, 0)
    for m in out["members"]:
        for nit in joined.get(m["ref"], ()):
            if m["grade"] == "near":
                near(nit, NEAR_THROUGH_NEAR.format(reason=m["reason"]), nit["rule"])
            out["named"].append(nit)
    if joined_omitted:
        out["roles"].append({"omitted": joined_omitted, "view": NAME_JOIN_TO[0][0], "via": ref})
    out["entities"] += others
    # 3. each entity: the register's own rows on it, rows pointing at it, its own links (one step)
    seen_entities, expanded = {}, 0
    for eit in out["entities"]:   # each once; a confirmed copy is kept over a near one, whichever member reached it first
        have = seen_entities.get(eit["ref"])
        if have is None or (have["grade"] == "near" and eit["grade"] == "confirmed"):
            seen_entities[eit["ref"]] = eit
    entities = list(seen_entities.values())
    out["entities"] = entities[:lim["entities"]]
    out["entities_omitted"] = max(0, len(entities) - lim["entities"])
    start_office = None
    for eit in out["entities"]:
        ev = cat.BY_NAME[eit["view"]]
        e = eit["row"]
        if ev.name == "companies":
            office = [r for r in rows.rows_where(conn, "company_addresses", "entity_key", e["key"], 5, "started_on")[1] if r.get("in_latest")] \
                if "company_addresses" in allowed else []
            for o in office[:1]:
                h = address_hub(conn, o)
                if h:
                    eit["flags"].append(h)
                if eit["ref"] == ref:
                    start_office = o
        h = name_hub(eit["title"]) if not eit["suppressed"] else None
        if h:
            eit["flags"].append(h)
        if ev.name in EXPAND_ONLY_AS_START and eit["ref"] not in members:   # the subject's own filing is expanded; one it is merely filed in is context
            eit["context_only"] = True
            continue
        if expanded >= lim["expand"]:
            eit["not_expanded"] = True
            continue
        expanded += 1
        through_near = eit["grade"] == "near"
        for it in roles_on(conn, ev, e, allowed, skipped):
            if "omitted" in it:
                out["roles"].append(it)
                continue
            if it["ref"] in members or it["ref"] == ref:
                continue
            if it["kind"] == "person" and subject_person:
                near(it, NEAR_THROUGH_PEOPLE)
            elif through_near:
                near(it, NEAR_THROUGH_NEAR.format(reason=eit["reason"]))
            if it["view"] == "company_addresses":
                h = address_hub(conn, it["row"])
                if h:
                    it["flags"].append(h)
            (out["second"] if it["kind"] == "person" and subject_person else out["roles"]).append(it)
        for it in pointing_at(conn, ev, e, allowed, skipped):
            if "omitted" not in it and through_near:
                near(it, NEAR_THROUGH_NEAR.format(reason=eit["reason"]))
            out["pointing"].append(it)
            # the practitioners a notice names: rows on the notice, with the notice's grade
            if "omitted" not in it and it["view"] in ROLES_ON:
                for pit in roles_on(conn, cat.BY_NAME[it["view"]], it["row"], allowed, skipped):
                    if "omitted" not in pit and it["grade"] == "near":
                        near(pit, it["reason"])
                    out["roles"].append(pit)
        if eit["ref"] != ref and ev.kind == "organisation":
            EL = links_of(conn, [eit["ref"]])
            if not near_links:
                aside.append(len(EL["near"]))
                EL["near"] = []
            for l in EL["confirmed"] + EL["near"]:
                if l["other"] in members or l["other"] == ref:
                    continue
                it = link_item(conn, l, cache, allowed, skipped, via=eit["ref"])
                if not it:
                    continue
                if through_near and it["grade"] == "confirmed":
                    near(it, NEAR_THROUGH_NEAR.format(reason=eit["reason"]))
                elif it["grade"] == "confirmed" and l["grade"] == "confirmed":
                    pass
                out["near" if it["grade"] == "near" else "confirmed"].append(it)
            add_related(EL["related"])
            out["links_omitted"] += EL["omitted"]
    if depth < 2:
        out["second"] = []
    # 3b. the reaches a template asks for: an organisation start's officers, the companies at its office, the chain above it
    if sv.kind == "organisation" and "officers" in wanted:
        officers = [it for it in out["roles"] if "omitted" not in it and it["view"] in OFFICER_VIEWS and it["via"] == ref and it["kind"] == "person"]
        # its current shareholders too, people and companies, after the officers (Arthur, 9 December 2026: "include
        # shareholders other companies"); a holder already followed as a director is not followed twice
        named = {(it.get("title") or "").split(" · ")[0].strip().lower() for it in officers}
        officers += [it for it in out["roles"] if "omitted" not in it and it["view"] in HOLDER_VIEWS and it["via"] == ref
                     and current_role(it["row"]) and (it.get("title") or "").split(" · ")[0].strip().lower() not in named]
        out["officers_listed"], out["officers_suppressed"] = len(officers), sum(1 for o in officers if o["suppressed"])   # 2 November 2026
        out["officers"], out["officers_followed"], out["officers_omitted"], more = follow_officers(conn, ref, officers, allowed, skipped, cache,
                                                                                                    near_links, aside)
        out["officers_omitted_current"] = officers_left_current(officers)
        out["links_omitted"] += more
        if near_links:
            out["officers"] += officers_named(conn, officers, allowed, skipped)
        if "beside" in wanted:
            out["beside"] = beside_officers(conn, ref, out["officers"], allowed, skipped)
    if sv.name == "companies" and "office" in wanted and start_office is not None and near_links:
        out["office"], out["office_companies"], out["office_listed"] = office_companies(conn, ref, start_office, allowed, skipped)
    if sv.name == "companies" and "chain" in wanted and chain_depth:
        out["chain"], out["chain_stats"] = chain(conn, ref, sr, allowed, skipped, chain_depth)
        if not near_links:   # a holder resolved by name, and everything read above it, waits for the second stage
            held = [it for it in out["chain"] if "omitted" in it or it.get("grade") != "near"]
            out["chain_stats"]["by_name_set_aside"] = sum(1 for it in out["chain"] if it.get("grade") == "near" and "omitted" not in it)
            out["chain"] = held
    # 4. hubs on every person met
    people = [it for k in ("members", "confirmed", "near", "second", "roles", "named", "officers", "chain") for it in out[k]
              if it.get("kind") == "person" and "omitted" not in it and "chain_note" not in it]
    flag_people(conn, people)
    for it in out["chain"] + out["officers"] + out["office"]:
        if "omitted" in it or "chain_note" in it or it["kind"] != "organisation" or it["suppressed"]:
            continue
        h = name_hub(it["title"])
        if h:
            it["flags"].append(h)
    out["hubs"] = [{"ref": it["ref"], "title": it["title"], **f} for k in ("start", ) for it in [out["start"]] for f in it["flags"]] + \
                  [{"ref": it["ref"], "title": it["title"], **f} for k in ("members", "entities", "confirmed", "near", "roles", "second", "named", "officers", "office", "chain")
                   for it in out[k] if "omitted" not in it and "chain_note" not in it for f in it["flags"]]
    out["skipped"] = sorted(set(skipped))
    out["near_links"] = near_links
    out["near_set_aside"] = sum(aside)
    out["entities_not_expanded"] = sum(1 for e in out["entities"] if e.get("not_expanded"))
    return out
