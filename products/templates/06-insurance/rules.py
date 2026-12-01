"""The insurance underwriting rules (plan 5.2, use case 6). Pure functions
over the built report, each returning one flag. A commercial underwriter asks
"what stands against this business and its people" before pricing the risk.
The rules stand for the old estate's insurance checks (its requirements,
section 2.7: MC-I2 the Gazette events, the sister-company receivership
through the Gazette and shared directors, the industry-classification
change; WorkSafe's prosecution facts, absent from the official interface)
and its company and person rules (data-layer/flags/flags/entity_rules.py,
entity-0.1: group-receivership; person_rules.py, person-0.2:
liquidation-history, prohibition, young-entity, namesake-exposure), taken as
ideas and tests, not code, where the held registers can support them:

  entity-status            the company's own register status
  young-entity             registered under 24 months
  insolvency-event         Gazette liquidations, winding-up applications, receiverships, administrations, creditors' notices
                           and deeds of company arrangement on the entity, each dated from its notice
  register-events          removals, restorations, dissolutions, rectifications, amalgamations: not insolvency
  officer-churn            started from a company: directors appointed in the last twelve months, or rows that left the file;
                           never clear, because a director who left before July 2026 is not seen
  sister-company-failure   started from a person: each of the person's companies that failed, the failure dated from its Gazette
                           notice and the person's own role on that company dated beside it
  other-current-companies  the person's going companies and their states
  prohibition, bankruptcy  on the person, confirmed or near; blocked from a company
  practitioner-roles       the person named as liquidator: an insolvency practitioner, not an officer of the failed company
  namesake-exposure        the report's own uncertainty
  walk-coverage            how many companies reached had their notices and officers read
  subject-hub              the person is a professional director, a nominee or the Crown
  past-roles               blocked: current roles only
  safety-record            fired on a WorkSafe listing naming the subject; never clear: Fire and Emergency's notices are not held
  regulator-actions, court-judgments, tribunals, change-history, status-history, mortgagee-possession, insolvency-register,
  securities-register      blocked: not held, or published and not reachable

The builder adds its common rules for every template (group-standing,
hubs-met, replaced-return); this file carries no copy of them.

Every rule branches on the start: a person, a company, or anything else.
From a company the walk lists the officers and holders and follows each officer one step (2 November 2026): the
officer's own records, other companies and notices are read beside the
officer, the officer's and never the company's, and a check clears only when
every officer was followed and every link read; an officer not followed
(suppressed, past the walk's limit) blocks it, saying how many. Evidence on confirmed rows is red
or amber; the same evidence reached only through a near link is amber at
most and says it is a namesake's until confirmed. A check the walk could not
have seen is blocked, never clear. Dates sit side by side; no flag joins two
facts with a word of cause, none calls a holder an owner, and none prints an
address: the standing section shows it.

Imports nothing of products.report: the one-way test holds a template folder
to its own code. The shape loads this file by path and binds the name
`contract` (products/report/contract.py) before it runs."""
from __future__ import annotations

import datetime as dt
import re

V = "0.1"
YOUNG_DAYS = 730          # under 24 months registered (the old young-entity rule)
#: officer churn: this many current directors appointed within CHURN_DAYS of the report's day, not counting those appointed within
#: AT_START_DAYS of the company's registration (a new company's first board is not churn). Settings, not findings.
CHURN_DAYS = 365
CHURN_AT = 2
AT_START_DAYS = 30
NAMESAKE_NOTE_AT = 5      # namesakes set apart at which the report's caveat fires
NAMESAKE_PARTIAL_AT = 50  # past this many namesakes the report is declared partial
EXAMPLES = 3              # dated examples a fired flag states in its text
#: whether a published view holds past roles with their end dates. It does not (measured 2026-10-20 by banking-1): the companies file
#: lists current roles only. While False, a check over a person's companies, or over a board's departures, fires on what it sees and
#: never clears.
HISTORY = False
PAST_NOT_HELD = ("the companies file lists current roles only: a company the person left, or that was struck off with them on it, is not "
                 "seen, nor its failure")
DEPARTED_NOT_HELD = ("the companies file lists current roles only: a director who left the board before July 2026 is not seen, and one who "
                     "left since carries no end date")

#: the company notices that are an insolvency; a receiver's ceasing to act ends one and dates nothing
INSOLVENCY_KINDS = ("winding-up application", "receivership", "administration", "notice to creditors", "deed of company arrangement")
#: what a register event records, by the lane's kind; a removal whose action is a restoration is a restoration
EVENT_KIND = {"removal": "removal", "dissolution": "dissolution", "restoration": "restoration", "overseas company": "an overseas company ceasing",
              "rectification": "the Registrar's rectification", "transfer out": "a transfer out of New Zealand", "amalgamation": "amalgamation"}
INSOLVENT_STATUS = re.compile(r"liquidation|receiv|administration|statutory management", re.I)
ENDED_STATUS = re.compile(r"^(removed|deregistered|dissolved|closed|cancelled|inactive|suspended)$", re.I)
GOING_STATUS = re.compile(r"^registered$", re.I)
SAME_NAME = re.compile(r"^company-name")
HUB_KINDS = ("professional-director", "nominee", "crown")
#: the words a fired flag must not carry, the shape's own (rules 3 and 4): a register's name that holds one is not quoted in a flag
UNSAFE = re.compile(contract.CAUSE.pattern + "|" + contract.OWNER.pattern, re.I)   # noqa: F821  (bound by the loader)

GAZETTE_HELD = "New Zealand Gazette liquidation and company notices (pub.gazette_liquidations, pub.gazette_company_notices)"
NOTICES_HELD = "New Zealand Gazette company notices (pub.gazette_company_notices)"
COMPANIES_HELD = "Companies register (pub.companies, pub.directors, pub.shareholders)"
INSOLVENCY_REGISTER = "the Official Assignee's Insolvency Register (interface awaited since 19 September 2026)"
COURTS = "court judgments: the OpenLaw case-law lane and the courts register (step 5.4)"
NOT_HELD_INSOLVENCY = (INSOLVENCY_REGISTER, COURTS)
CHANGE_HISTORY = ("the companies change history: not held before 16 August 2026, held and unread since (former names, trading names, "
                  "industry classification, earlier directors)")
WORKSAFE = "WorkSafe New Zealand's prosecutions and enforceable undertakings (the release texts are held and not yet read into a register)"
FIRE = "Fire and Emergency New Zealand's notices"
REGULATORS = ("the Commerce Commission's cases (held and not yet read into a register)",
              "the Financial Markets Authority's warnings and actions (held and not yet read into a register)")
TRIBUNALS = ("the Employment Relations Authority's determinations, and the Employment Court's judgments", "the Disputes Tribunal's decisions")
SECURITIES = "the Personal Property Securities Register (interface awaited since 19 September 2026)"
FSP = "the financial service providers register (interface awaited since 19 September 2026)"
POSSESSIONS = "a mortgagee's entry into possession (pub.gazette_possessions: published, not in the report's catalogue)"
STATES = "a company's dated status history (pub.company_states: published, not in the report's catalogue)"
LP_PARTNERS = "a limited partnership's general and limited partners (the limited partnerships register)"

LP_HELD = "the general partners, current and past, the business-number register states for a limited partnership (pub.limited_partnership_partners)"
LP_LIMITED = "a limited partnership's limited partners: the register publishes its general partners only"


def _general_partners(report, rule, severity):
    """A limited partnership start: its general partners as the register states them (read since 1 November 2026, through the
    partnership's row by business number); the limited partners are not public, so they are never counted."""
    gp = [it for it in items(report, ("limited_partnership_partners",), ("confirmed",))
          if not it.get("suppressed") and (it.get("via") or "").startswith("limited_partnerships:")]   # its own partners, not those it is one of
    if not gp:
        return flag(rule, V, "blocked", severity, "a limited partnership has general and limited partners, not directors; the walk reached no "
                    "general partner the register states for it, and the limited partners are not public", sources_held=(LP_HELD,),
                    sources_not_held=(LP_LIMITED,), scope="entity")
    now = [it for it in gp if (it.get("row") or {}).get("current")]
    names = "; ".join(it["statement"] for it in now[:3])
    text = (f"{len(now)} current general partner(s) and {len(gp) - len(now)} past, as the register states them"
            f"{': ' + names if names else ''}; the limited partners are not public")
    if not now:
        return flag(rule, V, "fired", "amber", f"the register names no current general partner: {text}",
                    citations=tuple(it["ref"] for it in gp), sources_held=(LP_HELD,), sources_not_held=(LP_LIMITED,), scope="entity")
    return flag(rule, V, "clear", "info", text, sources_held=(LP_HELD,), sources_not_held=(LP_LIMITED,), scope="entity")


flag, items, section, all_items = contract.flag, contract.items, contract.section, contract.all_items   # noqa: F821  (bound by the loader)

#: the companies file's insolvency appointments (pub.company_insolvencies; the October 2026 package, read 2 November 2026) beside
#: the Gazette's liquidation notices: a liquidator's, receiver's or administrator's appointment as the Companies Office lists it
COMPANY_INSOLVENCY = "company_insolvencies"


def _liq_view(it) -> bool:
    """An insolvency practitioner's appointment: a Gazette liquidation notice, or an appointment the companies file lists that
    follows no resolution of solvency (a solvent winding-up is no failure)."""
    return it["view"] == "gazette_liquidations" or (it["view"] == COMPANY_INSOLVENCY and not (it.get("row") or {}).get("resolution_of_solvency")
                                                  and (it.get("row") or {}).get("in_latest", True))


def _liq_kind(it) -> str:
    if it["view"] == COMPANY_INSOLVENCY:
        return f"{((it.get('row') or {}).get('insolvency_type') or 'insolvency').lower()} (the companies file)"
    return "liquidation"



# ── reading the built report ────────────────────────────────────────────────

def _as_of(report) -> dt.date:
    try:
        return dt.date.fromisoformat(report.get("as_of") or "")
    except ValueError:
        return dt.date.today()


def _date(x):
    if isinstance(x, dt.datetime):
        return x.date()
    if isinstance(x, dt.date):
        return x
    try:
        return dt.date.fromisoformat(str(x)[:10]) if x else None
    except ValueError:
        return None


def _company_start(report) -> bool:
    return report["subject"]["view"] == "companies"


def _person_start(report) -> bool:
    """A person row, or a filed row that takes the group of the person row a
    confirmed link names: the walk reads that person's record."""
    return report["subject"]["kind"] == "person" or bool((report.get("group") or {}).get("via"))


def _other_start(report):
    """A start row that is neither a company nor a person (a society, a
    notice): the record these checks read is not walked from it."""
    if _company_start(report) or _person_start(report):
        return None
    s = report["subject"]
    article = "an" if s["kind"][:1] in "aeiou" else "a"
    return (f"the report starts from {article} {s['kind']} row (pub.{s['view']}), not a person or a company: the record these checks read is not "
            f"walked from it, so no clear is given; start the report from a person row or from the company")


def _subject_key(report) -> str:
    return report["subject"]["ref"].split(":", 1)[1]


def _on_subject(report, it) -> bool:
    return it.get("via") == report["subject"]["ref"] or (it["row"].get("register_key") or "") == _subject_key(report)


def _walk_short(report) -> bool:
    w = report.get("walk") or {}
    return bool(w.get("entities_not_expanded") or w.get("entities_omitted"))


def _short_text(report) -> str:
    w = report.get("walk") or {}
    n = (w.get("entities_not_expanded") or 0) + (w.get("entities_omitted") or 0)
    return f"; the walk did not read the notices on {n:,} further company(ies)" if n else ""


def _name(it) -> str:
    """A row's title for a flag's text; a register name that carries a word
    the shape reads as cause or ownership is not quoted (the section lists it)."""
    t = it.get("title") or it["ref"]
    return f"the company cited ({it['ref']})" if UNSAFE.search(t) else t


def _status(it) -> str:
    return (it["row"].get("status") or "").strip()


def _ending(it) -> str:
    """A company's standing as its register status files it: insolvent, ended or going."""
    st = _status(it)
    if INSOLVENT_STATUS.search(st):
        return "insolvent"
    if ENDED_STATUS.match(st) or _date(it["row"].get("removed_on")):
        return "ended"
    return "going" if GOING_STATUS.match(st) or not st else "ended"


def _notices(report, grades=("confirmed",)):
    return list(items(report, ("gazette_liquidations", "gazette_company_notices", "company_insolvencies"), grades))


def _kind(it) -> str:
    return _liq_kind(it) if _liq_view(it) else (it["row"].get("kind") or "notice")


def _insolvency(it) -> bool:
    """A notice that is an insolvency: a liquidator's appointment, or a company notice of an insolvency kind that is not a receiver
    ceasing to act."""
    if _liq_view(it):
        return True
    r = it["row"]
    return it["view"] == "gazette_company_notices" and r.get("kind") in INSOLVENCY_KINDS and "ceas" not in (r.get("action") or "").lower()


def _event(it) -> bool:
    return it["view"] == "gazette_company_notices" and (it["row"].get("kind") or "") not in INSOLVENCY_KINDS


def _event_kind(it) -> str:
    r = it["row"]
    kind, action = r.get("kind") or "", (r.get("action") or "").lower()
    if "restor" in action or "revocation" in action:
        return "restoration"
    return EVENT_KIND.get(kind, kind or "notice")


def _failure_date(it):
    """The day a failure notice dates it from: a liquidator's or receiver's appointment where the Gazette states one, otherwise the
    day the notice was published (a winding-up application's own date is its hearing, and that is not the day the company failed)."""
    r = it["row"]
    if _liq_view(it):
        return _date(r.get("appointed_on")) or _date(r.get("published_on"))
    if (r.get("event_basis") or "") == "appointment":
        return _date(r.get("event_on")) or _date(r.get("published_on"))
    return _date(r.get("published_on")) or _date(r.get("filed_on"))


def _company_of(it) -> str:
    """The company a role, holding, office or notice sits on, as a ref."""
    if it.get("entity"):
        return it["entity"]["ref"]
    key = it["row"].get("entity_key") or it["row"].get("register_key")
    if key:
        return f"companies:{key}"
    return it.get("via") or ""


def _start_company(report) -> str:
    """The company the start row itself sits on (a role or a holding): the person's own by definition, whatever grade a contested
    group gives it (the shape can file it near when another row of the group reaches it first)."""
    s = report["subject"]
    return _company_of(s) if s["view"] in ("directors", "shareholders") else ""


def _companies(report, grades=("confirmed",)):
    """The companies the walk reached, other than the one the report starts from; the start row's own company is confirmed."""
    own = _start_company(report)
    return [it for it in items(report, ("companies",), ("confirmed", "near"))
            if it["ref"] != report["subject"]["ref"] and ("confirmed" if it["ref"] == own else it["grade"]) in grades]


def _same_name(it) -> bool:
    """A company reached by the links lane's company-name rule: it shares a name and nothing else."""
    return bool(SAME_NAME.match(it.get("rule") or ""))


def _roles_on(report, company_ref: str) -> list:
    """The subject's own confirmed roles and holdings on a company: the start row, its group's rows and confirmed links (the other
    people on the person's companies are near by the walk's default, so a confirmed role is the person's own)."""
    return [it for it in all_items(report).values()
            if it["view"] in ("directors", "shareholders") and it["grade"] == "confirmed" and _company_of(it) == company_ref]


def _clear_or_past(rule, severity, text, not_held=PAST_NOT_HELD, **kw):
    """A clear, or, while past roles are not held, a blocked flag saying what was seen and what cannot be."""
    if HISTORY:
        return flag(rule, V, "clear", severity, text, **kw)
    kw.pop("sources_held", None)
    return flag(rule, V, "blocked", severity, f"{text}; but {not_held}: no clear is given", **kw)


def _counted(xs, label) -> str:
    counts = {}
    for it in xs:
        counts[label(it)] = counts.get(label(it), 0) + 1
    return ", ".join(f"{n} {k}" for k, n in sorted(counts.items()))


def _iso(d) -> str:
    return d.isoformat() if d else "undated"


def _subject_hub(report) -> list:
    own = {report["subject"]["ref"]} | {m["ref"] for m in report.get("members", [])}
    return [h for h in report.get("hubs", []) if h["ref"] in own and h["kind"] in HUB_KINDS]


def _current(it) -> bool:
    return bool(it["row"].get("in_latest", True)) and not it["row"].get("ended_on")


# ── failures ────────────────────────────────────────────────────────────────

def _failures(report, companies: list) -> dict:
    """{company ref: {'company', 'date', 'evidence', 'notice'}} for each company that is in an insolvency: by its register status
    (undated) or by a Gazette insolvency notice on it (joined by the company's number, so it is the company's whatever the walk's grade
    of the company). 'date' is the earliest appointment a notice dates (a liquidator, a receiver, an administrator); only where no
    notice dates one, the earliest other insolvency notice (a winding-up application, which may be dismissed). A removal is not a
    failure here."""
    by_ref = {it["ref"]: it for it in companies}
    out = {}
    for it in companies:
        if _ending(it) == "insolvent":
            out[it["ref"]] = {"company": it, "date": None, "evidence": [it["ref"]], "notice": None}
    for n in _notices(report, ("confirmed", "near")):
        c = n.get("via") or _company_of(n)
        if c not in by_ref or not _insolvency(n):
            continue
        e = out.setdefault(c, {"company": by_ref[c], "date": None, "evidence": [c], "notice": None, "rank": None})
        e["evidence"].append(n["ref"])
        d = _failure_date(n)
        rank = (0 if _appointment(n) else 1, d) if d else None
        if rank and (e.get("rank") is None or rank < e["rank"]):
            e["date"], e["notice"], e["rank"] = d, n, rank
    return out


def _appointment(n) -> bool:
    """A notice that dates an appointment: a liquidator's, or a receiver's or administrator's appointment."""
    return _liq_view(n) or (n["row"].get("event_basis") or "") == "appointment"


def _how(f) -> str:
    """'liquidation (liquidator appointed by the court), appointed 13 July 2020' as the notice dates it; the status alone when no
    notice is reached."""
    n = f["notice"]
    if n is None:
        return f"status {_status(f['company'])!r}, no dated Gazette notice reached"
    by = n["row"].get("appointed_by")
    what = f"liquidation (liquidator appointed by the {by})" if _liq_view(n) and by else _kind(n)
    return f"{what}, {n['dates']['text']}"


def _held_at(f, roles: list) -> tuple:
    """How the person's own rows on a failed company stand beside its failure date, by the dates the companies file states:
    ('on', role) a role that began on or before the failure and is still listed; ('after', role) one that began after it;
    ('undated', role or None) where either date is missing (a holding of record carries no start)."""
    best = None
    for r in roles:
        start = _date(r["row"].get("appointed_on"))
        if f["date"] and start and start <= f["date"] and _current(r):
            return ("on", r)
        if f["date"] and start and start > f["date"]:
            best = best or ("after", r)
    return best or ("undated", roles[0] if roles else None)


def _beside(f, how) -> str:
    """'FAILED LTD: liquidation, appointed 13 July 2020 | the person's row: DIRECTOR, from 3 March 2011': two dates, no word between."""
    stand, r = how
    if r is None:
        mine = "no role or holding of the person's on it is among the rows listed"
    else:
        start = _date(r["row"].get("appointed_on"))
        role = r["row"].get("role_type") or "shareholder of record"
        mine = f"the person's row: {role}, {'from ' + start.isoformat() if start else 'no start filed'}"
        if stand == "on":
            mine += ", on or before the failure date and still listed"
        elif stand == "after":
            mine += ", after the failure date"
    return f"{_name(f['company'])}: {_how(f)} | {mine}"


# ── the entity's standing and the Gazette on it ─────────────────────────────

def entity_status(report):
    if _other_start(report):
        return flag("entity-status", V, "blocked", "red", _other_start(report), scope="entity")
    if not _company_start(report):
        return flag("entity-status", V, "clear", "info", "the start is a person: how each of the person's companies stands is in the companies "
                    "section and the flags sister-company-failure and other-current-companies", sources_held=(COMPANIES_HELD,), scope="entity")
    s = report["subject"]
    r = s["row"]
    status, kind = _status(s), r.get("entity_type") or "entity"
    nh = (LP_PARTNERS,) if "partnership" in kind.lower() else ()
    reg, removed = _date(r.get("registered_on")), _date(r.get("removed_on"))
    when = f"registered {reg.isoformat()}" if reg else "registration date not stated"
    if removed:
        when += f", removed {removed.isoformat()}"
    if _ending(s) == "insolvent":
        return flag("entity-status", V, "fired", "red", f"the companies file gives the entity the status {status!r} ({kind}; {when})",
                    citations=(s["ref"],), sources_not_held=nh + (STATES,) + NOT_HELD_INSOLVENCY, scope="entity")
    if _ending(s) == "ended":
        return flag("entity-status", V, "fired", "red", f"the entity is no longer a registered company: status {status!r} ({kind}; {when})",
                    citations=(s["ref"],), sources_not_held=nh + (STATES,), scope="entity")
    if not r.get("in_latest", True):
        return flag("entity-status", V, "fired", "amber", f"the entity is not in the latest companies file; its last status was {status!r} "
                    f"({kind}; {when}); the interface check of step 5.5 would date the change", citations=(s["ref"],),
                    sources_not_held=nh + (STATES,), scope="entity")
    return flag("entity-status", V, "clear", "red", f"registered ({kind}; {when}) in the latest companies file",
                sources_held=("Companies register status (pub.companies)",), sources_not_held=nh + (STATES,), scope="entity")


def young_entity(report):
    """Registered under 24 months: a short record to price. Amber on the entity, info on the person's going companies."""
    as_of = _as_of(report)
    if _other_start(report):
        return flag("young-entity", V, "blocked", "info", _other_start(report))
    pool = [report["subject"]] if _company_start(report) else [it for it in _companies(report) if _ending(it) == "going"]
    young = [(it, _date(it["row"].get("registered_on"))) for it in pool]
    young = [(it, reg) for it, reg in young if reg and (as_of - reg).days < YOUNG_DAYS]
    if young:
        who = "the entity was" if _company_start(report) else f"{len(young)} going company(ies) the person has a confirmed row on were"
        return flag("young-entity", V, "fired", "amber" if _company_start(report) else "info",
                    f"{who} registered under 24 months before {as_of.isoformat()}: "
                    + "; ".join(f"{_name(it)} (registered {reg.isoformat()})" for it, reg in young[:EXAMPLES])
                    + "; a short record is a short record, not a finding",
                    citations=tuple(it["ref"] for it, _ in young), scope="entity" if _company_start(report) else "officer-group")
    if _company_start(report):
        if not _date(report["subject"]["row"].get("registered_on")):
            return flag("young-entity", V, "blocked", "amber", "the companies file states no registration date for the entity", scope="entity")
        return flag("young-entity", V, "clear", "amber", "registered 24 months ago or more", sources_held=("Companies register registration dates "
                    "(pub.companies)",), scope="entity")
    if (report.get("walk") or {}).get("entities_omitted"):
        return flag("young-entity", V, "blocked", "info", f"the walk left {report['walk']['entities_omitted']:,} company(ies) past its limit, and "
                    "their registration dates are not read")
    return flag("young-entity", V, "clear", "info", "no going company the person has a confirmed row on was registered under 24 months ago",
                sources_held=("Companies register registration dates (pub.companies)",))


def insolvency_event(report):
    """MC-I2. Gazette insolvency notices on the company started from, each dated from its notice. From a person the notices on the
    person's companies are read by sister-company-failure."""
    if _other_start(report):
        return flag("insolvency-event", V, "blocked", "red", _other_start(report), sources_not_held=NOT_HELD_INSOLVENCY, scope="entity")
    if not _company_start(report):
        return flag("insolvency-event", V, "clear", "info", "the start is a person: the Gazette on each of the person's companies is read by "
                    "sister-company-failure, and on the person by bankruptcy", sources_held=(GAZETTE_HELD,), scope="entity")
    own = [it for it in _notices(report) if _insolvency(it) and _on_subject(report, it)]
    if own:
        own.sort(key=lambda it: (_failure_date(it) is None, _failure_date(it) or dt.date.min))
        return flag("insolvency-event", V, "fired", "red", f"{len(own)} Gazette insolvency notice(s) on the entity ({_counted(own, _kind)}), "
                    "earliest first: " + "; ".join(f"{_kind(it)}, {it['dates']['text']}" for it in own[:EXAMPLES])
                    + (f"; and {len(own) - EXAMPLES} more" if len(own) > EXAMPLES else ""),
                    citations=tuple(it["ref"] for it in own), sources_not_held=NOT_HELD_INSOLVENCY + (SECURITIES, POSSESSIONS), scope="entity")
    if set(section(report, "solvency").get("omitted_views") or ()) & {"gazette_liquidations", "gazette_company_notices", "company_insolvencies"}:
        return flag("insolvency-event", V, "blocked", "red", "the entity has more Gazette notices than the walk lists; an insolvency could be "
                    "among those left out", scope="entity")
    if _ending(report["subject"]) == "insolvent":
        return flag("insolvency-event", V, "fired", "red", f"the companies file gives the entity the status {_status(report['subject'])!r} and "
                    "no Gazette insolvency notice on it is held: the status is undated here", citations=(report["subject"]["ref"],),
                    sources_not_held=NOT_HELD_INSOLVENCY + (STATES,), scope="entity")
    return flag("insolvency-event", V, "clear", "red",
                "no Gazette liquidation, winding-up application, receivership, administration, creditors' notice or deed of company "
                "arrangement on the entity; its people's other companies are not read from a company (see sister-company-failure)",
                sources_held=(GAZETTE_HELD + ", joined to the company by its number",),
                sources_not_held=NOT_HELD_INSOLVENCY + (SECURITIES, POSSESSIONS), scope="entity")


def register_events(report):
    """Removals, dissolutions, restorations, rectifications, amalgamations, transfers out. Not insolvency; on the entity amber, on the
    person's companies info."""
    if _other_start(report):
        return flag("register-events", V, "blocked", "info", _other_start(report))
    conf = [it for it in _notices(report) if _event(it)]
    if _company_start(report):
        own = [it for it in conf if _on_subject(report, it)]
        if own:
            return flag("register-events", V, "fired", "amber", f"{len(own)} Gazette notice(s) on the entity ({_counted(own, _event_kind)}): "
                        + "; ".join(f"{_event_kind(it)}, {it['dates']['text']}" for it in own[:EXAMPLES]) + "; none is an insolvency",
                        citations=tuple(it["ref"] for it in own), scope="entity")
        return flag("register-events", V, "clear", "amber", "no Gazette removal, dissolution, restoration, rectification, amalgamation or "
                    "transfer notice on the entity", sources_held=(NOTICES_HELD,), scope="entity")
    if conf:
        return flag("register-events", V, "fired", "info",
                    f"{len(conf)} Gazette notice(s) ({_counted(conf, _event_kind)}) on {len({it.get('via') for it in conf})} company(ies) the "
                    "person has a row on: " + "; ".join(f"{_name(it)}, {it['dates']['text']}" for it in conf[:EXAMPLES]) + "; none is an insolvency",
                    citations=tuple(it["ref"] for it in conf), scope="officer-group")
    if _walk_short(report):
        return flag("register-events", V, "blocked", "info", "the walk stopped before reading every company the person has a row on",
                    scope="officer-group")
    return _clear_or_past("register-events", "info", "no Gazette removal, dissolution, restoration, rectification, amalgamation or transfer "
                          "notice on a company the person has a confirmed row on", sources_held=(NOTICES_HELD,), scope="officer-group")


def officer_churn(report):
    """Started from a company: its current directors appointed in the last twelve months (not counting the first board), and director
    rows that left the latest file. Arrivals are seen; departures before July 2026 are not, so this fires or blocks and never clears."""
    if _other_start(report):
        return flag("officer-churn", V, "blocked", "amber", _other_start(report), scope="entity")
    if not _company_start(report):
        return flag("officer-churn", V, "blocked", "amber", "a board's churn is read from the company: start a report from each company in the "
                    "companies section", scope="entity")
    s = report["subject"]
    r = s["row"]
    if "partnership" in (r.get("entity_type") or "").lower():
        return flag("officer-churn", V, "blocked", "amber", "a limited partnership has general partners, not directors, and the register "
                    "states a general partner's start date for few of them, so churn is not read; the partners are listed in the people "
                    "section", sources_held=(LP_HELD,), sources_not_held=(LP_LIMITED,), scope="entity")
    as_of, reg = _as_of(report), _date(r.get("registered_on"))
    dirs = [it for it in section(report, "people")["items"] if it["view"] == "directors" and it.get("via") == s["ref"]]
    now = [it for it in dirs if _current(it)]
    left = [it for it in dirs if not _current(it)]
    recent = []
    for it in now:
        start = _date(it["row"].get("appointed_on"))
        if start and (as_of - start).days <= CHURN_DAYS and not (reg and (start - reg).days <= AT_START_DAYS):
            recent.append((it, start))
    omitted = section(report, "people").get("omitted") or 0
    tail = f"; {omitted:,} row(s) past the walk's limit, not listed" if omitted else ""
    going = GOING_STATUS.match(_status(s)) and r.get("in_latest", True)
    if not now and not omitted and going:
        return flag("officer-churn", V, "fired", "amber", f"the companies file names no current director of the entity ({len(left)} row(s) that "
                    "left the file)", citations=tuple(it["ref"] for it in dirs) or (s["ref"],), sources_not_held=(CHANGE_HISTORY,), scope="entity")
    if len(recent) >= CHURN_AT or left:
        bits = []
        if recent:
            bits.append(f"{len(recent)} of {len(now)} current director(s) appointed in the {CHURN_DAYS} days before {as_of.isoformat()}: "
                        + "; ".join(f"{it['title'] if not it.get('suppressed') else 'name suppressed'} (from {d.isoformat()})"
                                    for it, d in sorted(recent, key=lambda x: x[1])[:EXAMPLES]))
        if left:
            bits.append(f"{len(left)} director row(s) left the companies file since July 2026, with no end date filed")
        return flag("officer-churn", V, "fired", "amber", "; ".join(bits) + tail + f"; {DEPARTED_NOT_HELD}",
                    citations=tuple(it["ref"] for it, _ in recent) + tuple(it["ref"] for it in left), sources_not_held=(CHANGE_HISTORY,),
                    scope="entity")
    return _clear_or_past("officer-churn", "amber", f"{len(recent)} of {len(now)} current director(s) appointed in the {CHURN_DAYS} days before "
                          f"{as_of.isoformat()}, after the first board{tail}", not_held=DEPARTED_NOT_HELD, sources_held=(COMPANIES_HELD,),
                          sources_not_held=(CHANGE_HISTORY,), scope="entity")


# ── its people ──────────────────────────────────────────────────────────────

def _sister_company_failure_own(report):
    """Group receivership, liquidation history. From a person: each of the person's companies that failed, the failure dated from its
    Gazette notice and the person's own role on that company dated beside it; red where a confirmed role began on or before the failure
    date and is still listed, the person not a hub. From a company: blocked, the people not being followed."""
    if _company_start(report):   # the officers the walk followed (2 November 2026)
        return _of_failed(report, "sister-company-failure", "red", fire="amber")
    if _other_start(report):
        return flag("sister-company-failure", V, "blocked", "red", _other_start(report), scope="officer-group")
    failed = _failures(report, [it for it in _companies(report) if not _same_name(it)])
    hub = _subject_hub(report)
    if failed:
        pairs = [(f, _held_at(f, _roles_on(report, ref))) for ref, f in failed.items()]
        order = {"on": 0, "after": 1, "undated": 2}
        pairs.sort(key=lambda p: (order[p[1][0]], p[0]["date"] is None, p[0]["date"] or dt.date.min))
        on = [p for p in pairs if p[1][0] == "on"]
        red = bool(on) and not hub
        why = f"; the person is a hub ({hub[0]['kind']}): {hub[0]['text']}" if hub else ""
        return flag("sister-company-failure", V, "fired", "red" if red else "amber",
                    f"{len(failed)} company(ies) the person has a confirmed row on are in an insolvency, {len(on)} with the person's role "
                    f"starting on or before the failure date: " + " ; ".join(_beside(f, how) for f, how in pairs[:EXAMPLES])
                    + (f"; and {len(pairs) - EXAMPLES} more" if len(pairs) > EXAMPLES else "") + _short_text(report) + why,
                    citations=tuple(dict.fromkeys(r for f, how in pairs for r in f["evidence"] + ([how[1]["ref"]] if how[1] else []))),
                    sources_not_held=NOT_HELD_INSOLVENCY + (CHANGE_HISTORY,), scope="officer-group")
    nearby = _failures(report, [it for it in _companies(report, ("near",)) if not _same_name(it)])
    if nearby:
        return flag("sister-company-failure", V, "fired", "amber",
                    f"{len(nearby)} company(ies) reached only through a near link are in an insolvency: a namesake's companies, not the person's "
                    "until confirmed: " + "; ".join(f"{_name(f['company'])} ({_how(f)})" for f in list(nearby.values())[:EXAMPLES]),
                    citations=tuple(dict.fromkeys(r for f in nearby.values() for r in f["evidence"])), sources_not_held=NOT_HELD_INSOLVENCY,
                    scope="near")
    if _walk_short(report):
        return flag("sister-company-failure", V, "blocked", "red", "no insolvency on the companies the walk read, but it stopped before reading "
                    "every company the person has a row on", scope="officer-group")
    return _clear_or_past("sister-company-failure", "red", f"none of the {len(_companies(report))} company(ies) the person has a confirmed row "
                          "on has an insolvency status or Gazette insolvency notice", sources_held=(GAZETTE_HELD, COMPANIES_HELD),
                          sources_not_held=NOT_HELD_INSOLVENCY + (CHANGE_HISTORY,), scope="officer-group")


def other_current_companies(report):
    """The person's companies and their states, the going ones newest first."""
    if _company_start(report):   # the officers the walk followed (2 November 2026)
        return _of_roles(report, "other-current-companies", "amber")
    if _other_start(report):
        return flag("other-current-companies", V, "blocked", "amber", _other_start(report), scope="officer-group")
    conf = [it for it in _companies(report) if not _same_name(it)]
    going = [it for it in conf if _ending(it) == "going"]
    if conf:
        by = _counted(conf, lambda it: {"going": "registered", "insolvent": "in an insolvency", "ended": "removed or ended"}[_ending(it)])
        return flag("other-current-companies", V, "fired", "info", f"the person has a confirmed row on {len(conf)} company(ies) ({by}); the going "
                    f"ones, newest first: " + ("; ".join(f"{_name(it)} (registered {_iso(_date(it['row'].get('registered_on')))})"
                                                         for it in sorted(going, key=lambda x: str(x['row'].get('registered_on') or ''),
                                                                          reverse=True)[:EXAMPLES]) or "none") + _short_text(report),
                    citations=tuple(it["ref"] for it in conf), scope="officer-group")
    if _walk_short(report):
        return flag("other-current-companies", V, "blocked", "amber", "the walk stopped before reading every company the person has a row on",
                    scope="officer-group")
    return _clear_or_past("other-current-companies", "amber", "the person has no confirmed company row", sources_held=(COMPANIES_HELD,),
                          scope="officer-group")


def _in_force(report, it) -> str:
    as_of = _as_of(report)
    end = _date(it["row"].get("ends_on"))
    if it["row"].get("permanent"):
        return f"permanent; in force on {as_of.isoformat()}"
    if not end:
        return "no end filed"
    return f"in force on {as_of.isoformat()}" if end >= as_of else f"ended before {as_of.isoformat()}"


def _person_notice(report, rule, view, noun, severity, extra_clear="", not_held=()):
    """A Gazette notice the link rules join to the person by name: confirmed red, near amber, never a suppressed or withheld row;
    blocked from a company, or where the walk left a link unread."""
    if _company_start(report):   # the officers the walk followed (2 November 2026)
        return _of_notice(report, rule, (view,), f"Gazette {noun} notice", severity)
    live = [it for it in items(report, (view,)) if not it.get("suppressed")]
    conf = [it for it in live if it["grade"] == "confirmed"]
    nearby = [it for it in live if it["grade"] == "near"]
    show = (lambda it: f"{it['dates']['text']}; {_in_force(report, it)}") if view == "gazette_prohibitions" else (lambda it: it["dates"]["text"])
    if conf:
        return flag(rule, V, "fired", severity, f"{len(conf)} Gazette {noun} notice(s) confirmed to the person: "
                    + "; ".join(f"{it['title']} ({show(it)})" for it in conf[:EXAMPLES]), citations=tuple(it["ref"] for it in conf),
                    sources_not_held=not_held)
    if nearby:
        return flag(rule, V, "fired", "amber", f"{len(nearby)} Gazette {noun} notice(s) under a name near the person's; a namesake's until "
                    f"confirmed: " + "; ".join(f"{it['title']} ({show(it)}; near: {it.get('reason')})" for it in nearby[:EXAMPLES]),
                    citations=tuple(it["ref"] for it in nearby), sources_not_held=not_held, scope="near")
    if _other_start(report):
        return flag(rule, V, "blocked", severity, _other_start(report), sources_not_held=not_held)
    w = report.get("walk") or {}
    if not w.get("links_built"):
        return flag(rule, V, "blocked", severity, f"no links are published, so a {noun} notice under the person's name cannot be reached",
                    sources_not_held=not_held)
    if w.get("links_omitted"):
        return flag(rule, V, "blocked", severity, f"the walk left {w['links_omitted']:,} link(s) unread past its limit; a {noun} notice could be "
                    "among them, so no clear is given", sources_not_held=not_held)
    return flag(rule, V, "clear", severity, f"no Gazette {noun} notice confirmed or near the person: the link rules join every such notice by "
                f"name, and every link from the person's rows was read{extra_clear}",
                sources_held=(f"New Zealand Gazette {noun} notices (pub.{view}), joined by name in pub.links",), sources_not_held=not_held)


def prohibition(report):
    return _person_notice(report, "prohibition", "gazette_prohibitions", "director prohibition", "red")


def bankruptcy(report):
    return _person_notice(report, "bankruptcy", "gazette_bankruptcies", "bankruptcy", "red",
                          "; a name the Gazette later withheld (an annulment) makes no row and is never shown",
                          not_held=(INSOLVENCY_REGISTER + ": a discharge, a no-asset procedure or a summary instalment order",))


def practitioner_roles(report):
    """The person named as liquidator in Gazette notices: an insolvency practitioner, who is appointed to a failed company and is not
    one of its officers."""
    if _company_start(report):   # the officers the walk followed (2 November 2026)
        return _of_practitioner(report, "practitioner-roles", "info")
    live = [it for it in items(report, ("gazette_liquidators",)) if not it.get("suppressed")]
    conf = [it for it in live if it["grade"] == "confirmed"]
    nearby = [it for it in live if it["grade"] == "near"]
    if conf:
        return flag("practitioner-roles", V, "fired", "info", f"named as liquidator in {len(conf)} Gazette notice(s): "
                    + "; ".join(f"{it['title']} ({it['dates']['text']})" for it in conf[:EXAMPLES])
                    + "; a practitioner is appointed to a failed company and is not one of its officers", citations=tuple(it["ref"] for it in conf))
    if nearby:
        return flag("practitioner-roles", V, "fired", "info", f"{len(nearby)} Gazette liquidator appointment(s) under a name near the person's; "
                    "a namesake's until confirmed", citations=tuple(it["ref"] for it in nearby), scope="near")
    if _other_start(report):
        return flag("practitioner-roles", V, "blocked", "info", _other_start(report))
    if (report.get("walk") or {}).get("links_omitted"):
        return flag("practitioner-roles", V, "blocked", "info", "the walk left links unread past its limit; an appointment could be among them")
    return flag("practitioner-roles", V, "clear", "info", "not named as liquidator in a Gazette notice the link rules join to the person",
                sources_held=("New Zealand Gazette liquidators (pub.gazette_liquidators), joined by name in pub.links",))


# ── the report's own reach ──────────────────────────────────────────────────

def namesake_exposure(report):
    names = list(section(report, "identity")["items"])
    nearby_elsewhere = [it for s in report["sections"] if s["name"] not in ("identity", "beside") for it in s["items"] if it["grade"] == "near"]
    w = report.get("walk") or {}
    g = report.get("group") or {}
    bits = []
    if len(names) >= NAMESAKE_PARTIAL_AT:
        bits.append(f"{len(names)} namesake row(s) set apart: the name is common, and this report is partial; confirm the entity by a second "
                    "fact (a business number, a date of appointment) before relying on any row")
    elif len(names) >= NAMESAKE_NOTE_AT:
        bits.append(f"{len(names)} namesake row(s) set apart")
    if nearby_elsewhere:
        bits.append(f"{len(nearby_elsewhere)} near row(s) in the record sections, each with its reason")
    if w.get("links_omitted"):
        bits.append(f"{w['links_omitted']:,} link(s) past the walk's limit, not read")
    if g.get("omitted"):
        bits.append(f"{g['omitted']:,} row(s) of the group past the walk's limit, not listed")
    if g.get("contested"):
        bits.append("the group is contested as a whole")
    if bits:
        cites = tuple(it["ref"] for it in names + nearby_elsewhere) or (report["subject"]["ref"],)
        partial = len(names) >= NAMESAKE_PARTIAL_AT or g.get("contested")
        return flag("namesake-exposure", V, "fired", "amber" if partial else "info", "the report's own uncertainty: " + "; ".join(bits), citations=cites)
    return flag("namesake-exposure", V, "clear", "info", f"low namesake exposure: {len(names)} namesake row(s) set apart and every link read",
                sources_held=("pub.links", "pub.groups"))


def walk_coverage(report):
    w = report.get("walk") or {}
    ne, om = w.get("entities_not_expanded") or 0, w.get("entities_omitted") or 0
    if ne or om:
        bits = []
        if ne:
            bits.append(f"{ne:,} company(ies) listed with their status, their Gazette notices, offices and officers not read")
        if om:
            bits.append(f"{om:,} past the walk's limit, not listed")
        return flag("walk-coverage", V, "fired", "amber", "the walk did not read every company it reached: " + "; ".join(bits)
                    + "; start a report from each company left out", citations=(report["subject"]["ref"],))
    return flag("walk-coverage", V, "clear", "info", "every company the walk reached was read for its notices, office and officers",
                sources_held=("pub.companies", "pub.gazette_liquidations", "pub.gazette_company_notices", "pub.company_addresses", "pub.directors"))


def subject_hub(report):
    if _other_start(report):
        return flag("subject-hub", V, "blocked", "info", _other_start(report))
    mine = _subject_hub(report)
    if mine:
        kinds = sorted({h["kind"] for h in mine})
        return flag("subject-hub", V, "fired", "amber", f"the start is itself a hub ({', '.join(kinds)}): {mine[0]['text']}; a failure among its "
                    "many companies is shown and never raised red", citations=tuple(sorted({h["ref"] for h in mine})))
    return flag("subject-hub", V, "clear", "info", "the start is not a professional director, a nominee or the Crown on the rows held",
                sources_held=("pub.directors", "pub.groups"))


def past_roles(report):
    if HISTORY:
        return flag("past-roles", V, "clear", "info", "past roles and holdings are published with their filed end dates", sources_held=(COMPANIES_HELD,))
    left = [it for it in all_items(report).values() if it["view"] in ("directors", "shareholders") and it["grade"] == "confirmed"
            and not it["row"].get("in_latest", True)]
    seen = f"; {len(left)} of the rows listed left the file since July 2026 and carry no end date" if left else ""
    if _company_start(report):
        text = f"the entity's past officers and holders are not held: {DEPARTED_NOT_HELD}{seen}"
    else:
        text = (f"the person's past directorships and holdings are not held: {PAST_NOT_HELD}{seen}; a sister company that failed after "
                "the person left it cannot be seen here")
    return flag("past-roles", V, "blocked", "amber", text,
                sources_not_held=("past directorships and shareholdings with their end dates",))


# ── the safety record, and what else is not held ────────────────────────────

def safety_record(report):
    """The heart of use case 6: WorkSafe's listings, read since 1 November 2026; Fire and Emergency's notices are not held, so it never
    clears."""
    return _listed(report, ("worksafe_parties",), "safety-record", "red", "WorkSafe", not_held=(FIRE,), clears=False)


def regulator_actions(report):
    return _listed(report, ("commerce_commission_parties", "fma_parties"), "regulator-actions", "amber",
                   "the Commerce Commission or the Financial Markets Authority", not_held=(FSP,))

# ── the regulators' listings (WorkSafe, the Commerce Commission, the FMA; into the report 1 November 2026) ─────────

REG_HELD = {"worksafe_parties": "WorkSafe New Zealand's court summaries and enforceable undertakings as it lists them today (pub.worksafe_parties)",
            "commerce_commission_parties": "the Commerce Commission's cases as it lists them today (pub.commerce_commission_parties)",
            "fma_parties": "the Financial Markets Authority's warnings and actions as it lists them today (pub.fma_parties)"}
REG_EXAMPLES = 3


def _through_officer(rows) -> str:
    """How many of the rows an officer's name reached (an officer the walk followed one step): the officer's namesake, never the entity's."""
    n = sum(1 for it in rows if it.get("through"))
    return f" ({n} under the name of an officer the walk followed: the officer's namesake)" if n else ""


def _listed(report, views, flag_id, severity, what, not_held=(), clears=True):
    """A regulator's listing that names the entity or a person the rules confirm is the subject (fired at `severity`), one that
    names only a namesake (amber: nothing in it is the entity's), or none: clear as the listings stand today, or blocked where a
    register the check also needs is not held."""
    conf = [it for it in items(report, views, ("confirmed",)) if not it.get("suppressed")]
    near = [it for it in items(report, views, ("near",)) if not it.get("suppressed")]
    held = tuple(REG_HELD[v] for v in views)
    if conf:
        shown = "; ".join(f"{it['statement']} ({it['dates']['text']})" for it in conf[:REG_EXAMPLES])
        more = f"; and {len(conf) - REG_EXAMPLES} more, each in the section" if len(conf) > REG_EXAMPLES else ""
        return flag(flag_id, V, "fired", severity, f"{len(conf)} listing(s) by {what} name the entity or a person the rules confirm "
                    f"is the subject: {shown}{more}; a listing states what the regulator published, never a cause",
                    citations=tuple(it["ref"] for it in conf), sources_held=held, sources_not_held=tuple(not_held))
    if near:
        return flag(flag_id, V, "fired", "amber", f"{len(near)} listing(s) by {what} name a namesake the rules do not confirm is the "
                    f"subject{_through_officer(near)}: {'; '.join(it['statement'] for it in near[:REG_EXAMPLES])}; nothing in a namesake's listing is the entity's",
                    citations=tuple(it["ref"] for it in near), sources_held=held, sources_not_held=tuple(not_held))
    text = f"no listing by {what}, as it lists them today, names the entity or a person the rules confirm is the subject"
    if clears:
        return flag(flag_id, V, "clear", severity, text, sources_held=held, sources_not_held=tuple(not_held))
    return flag(flag_id, V, "blocked", severity, f"{text}; but {'; '.join(not_held)} is not held, so no clear is given",
                sources_held=held, sources_not_held=tuple(not_held))





def tribunals(report):
    return _tribunal(report, ("NZERA", "NZEmpC"), "tribunals", "amber", "the Employment Relations Authority and the Employment Court",
                     "a claim history against the firm (unpaid wages, arrears, penalties; the Disputes Tribunal's decisions)", TRIBUNALS[1:])


def change_history(report):
    return flag("change-history", V, "blocked", "amber",
                "a company's earlier names, trading names, industry classification, directors and offices are in the companies change history, "
                "which is not held before 16 August 2026 and is held but not published since: a change of trade before a proposal, or a "
                "firm that failed under one name and trades under another, cannot be seen by its history; this check cannot run",
                sources_not_held=(CHANGE_HISTORY,))


STATES_HELD = ("the earlier state a later monthly companies file changed, file by file (pub.company_states)",)
STATES_NOT_HELD = ("a company's status before the earliest monthly file held (July 2026); the day of a change between two files",)
TROUBLED = re.compile(r"liquidation|receivership|administration|removed|dissolved", re.I)


def status_history(report):
    """The entity's earlier states, as a later monthly file changed them (pub.company_states): an earlier liquidation, receivership,
    administration or removal fires amber; another change (a name, a type, a status) info; none is blocked, the files held beginning
    July 2026."""
    if not _company_start(report):
        return flag("status-history", V, "blocked", "info", "started from a person: the status history is read from a company start "
                    "(pub.company_states); start a report from each company listed", sources_held=STATES_HELD, sources_not_held=STATES_NOT_HELD)
    key = (report["subject"].get("row") or {}).get("key")
    now = (report["subject"].get("row") or {}).get("status") or "not stated"
    earlier = [it for it in items(report, ("company_states",)) if key and (it.get("row") or {}).get("entity_key") == key
               and not it.get("suppressed")]
    if earlier:
        bits = "; ".join(f"{(it.get('row') or {}).get('status') or 'not stated'} in the file {(it.get('row') or {}).get('file') or 'not stated'}" for it in earlier[:3])
        troubled = [it for it in earlier if TROUBLED.search(str((it.get("row") or {}).get("status") or ""))]
        return flag("status-history", V, "fired", "amber" if troubled else "info", f"{len(earlier)} earlier state(s) a later monthly file "
                    f"changed: {bits}; the status today is {now}; a change is dated to the file, a month and not a day",
                    citations=tuple(it["ref"] for it in earlier), sources_held=STATES_HELD, sources_not_held=STATES_NOT_HELD)
    return flag("status-history", V, "blocked", "info", "no status or name change between the monthly files held (pub.company_states); "
                "the files held begin July 2026 and a change before then is not seen, so no clear is given",
                sources_held=STATES_HELD, sources_not_held=STATES_NOT_HELD)


POSSESSIONS_HELD = ("a mortgagee's entry into possession as the Gazette states it, the company mortgagor and lender by register key "
                    "(pub.gazette_possessions)",)
POSSESSIONS_NOT_HELD = ("a mortgagee possession whose mortgagor is a person (the name and the property stay in the gazette lane's private "
                        "tables)", "the Personal Property Securities Register (interface awaited since 19 September 2026)")


def mortgagee_possession(report):
    """A mortgagee's entry into possession, as the Gazette states it (pub.gazette_possessions), where the mortgagor is the entity or a
    company the rules confirm the person is on: amber; where a company here is the lender, or the row is near: info. From a company,
    none is clear as the Gazette states them; from a person, none is blocked: a person mortgagor's name stays in the lane's private
    tables. The property is never shown."""
    if _other_start(report):
        return flag("mortgagee-possession", V, "blocked", "amber", _other_start(report), sources_not_held=POSSESSIONS_NOT_HELD)
    subject = report["subject"]["ref"]
    mine = ({subject} | {it["ref"] for it in items(report, ("companies",), ("confirmed",))}
            | {it.get("via") for it in items(report, None, ("confirmed",)) if it.get("via")})
    def key_of(it, col):
        k = (it.get("row") or {}).get(col)
        return f"companies:{k}" if k else None
    ps = [it for it in items(report, ("gazette_possessions",)) if not it.get("suppressed")]
    own = [it for it in ps if it["grade"] == "confirmed" and (key_of(it, "mortgagor_register_key") == subject
                                                               or (_person_start(report) and key_of(it, "mortgagor_register_key") in mine))]
    lender = [it for it in ps if it not in own and key_of(it, "mortgagee_register_key") in mine]
    near = [it for it in ps if it not in own and it not in lender]
    if own:
        return flag("mortgagee-possession", V, "fired", "amber", f"{len(own)} mortgagee entry(ies) into possession where the mortgagor is "
                    + ("the entity" if _company_start(report) else "a company the person is confirmed on") + ": "
                    + "; ".join(f"{it['statement']} ({it['dates']['text']})" for it in own[:3]) + "; the property is not shown",
                    citations=tuple(it["ref"] for it in own), sources_held=POSSESSIONS_HELD, sources_not_held=POSSESSIONS_NOT_HELD)
    if lender or near:
        rows = lender + near
        return flag("mortgagee-possession", V, "fired", "info", f"{len(rows)} mortgagee entry(ies) into possession reached, none on the "
                    f"entity or the person's own companies as mortgagor ({len(lender)} with a company here as the lender, {len(near)} near): "
                    + "; ".join(f"{it['statement']} ({it['dates']['text']})" for it in rows[:3]),
                    citations=tuple(it["ref"] for it in rows), sources_held=POSSESSIONS_HELD, sources_not_held=POSSESSIONS_NOT_HELD)
    if _company_start(report):
        return flag("mortgagee-possession", V, "clear", "amber", "no mortgagee entry into possession in the Gazette names the entity as "
                    "mortgagor", sources_held=POSSESSIONS_HELD, sources_not_held=POSSESSIONS_NOT_HELD)
    return flag("mortgagee-possession", V, "blocked", "amber", "no mortgagee entry into possession in the Gazette names a company the "
                "person is confirmed on as mortgagor; one naming the person as mortgagor is not shown (the name stays in the gazette lane's "
                "private tables), so no clear is given", sources_held=POSSESSIONS_HELD, sources_not_held=POSSESSIONS_NOT_HELD)


def insolvency_register(report):
    return flag("insolvency-register", V, "blocked", "red",
                "the Official Assignee's Insolvency Register (a bankruptcy's discharge, a no-asset procedure, a summary instalment order, and the "
                "removals it records daily) is not held; the Gazette's own notices are read above; this check cannot run",
                sources_not_held=(INSOLVENCY_REGISTER,))


def securities_register(report):
    return flag("securities-register", V, "blocked", "info",
                "who has registered security over the firm's assets, and when, is in the Personal Property Securities Register, which is not "
                "held; this check cannot run", sources_not_held=(SECURITIES,))



# ── a namesake's past role at a failed company (Arthur, 2 November 2026: option b) ───────────────────────────────

PAST_ROLES_HELD = ("the roles and past holdings the business-number register states and no monthly file held (pub.company_lookup_roles, "
                   "pub.company_lookup_holdings), read company by company")
PAST_EXAMPLES = 3


def _namesake_past_failures(report):
    """The register roles under the subject's or a principal's name, near, at a company that later failed (an insolvent status or a
    Gazette liquidation notice, as the walk attaches it); each once."""
    seen, out = set(), []
    for it in items(report, ("company_lookup_roles", "company_lookup_holdings"), ("near",)):   # holdings: Arthur, 2 November 2026
        if it.get("failure") and not it.get("suppressed") and it["ref"] not in seen:
            seen.add(it["ref"])
            out.append(it)
    return out


def _failed_text(it):
    f = it["failure"]
    if f.get("notice"):
        return f"named in a Gazette liquidation notice{' published ' + f['on'] if f.get('on') else ''}"
    return f"{f['status']} in the latest companies file"


def _with_past_failures(f, report, alone=1):
    """Adds the namesake past roles at failed companies to a failure check: appended to a fired flag; otherwise the flag fires amber,
    its own finding kept after it, when they are on at least `alone` failed companies (2 for a check that counts repeats). Never red:
    nothing confirms the namesake is the subject."""
    hit = _namesake_past_failures(report)
    if not hit or (f["status"] != "fired" and len({(it.get("row") or {}).get("entity_key") or it["ref"] for it in hit}) < alone):
        return f
    bits = "; ".join(f"{it['statement']} ({it['dates']['text']}), {_failed_text(it)}" for it in hit[:PAST_EXAMPLES])
    more = f"; and {len(hit) - PAST_EXAMPLES} more, each listed" if len(hit) > PAST_EXAMPLES else ""
    note = (f"{len(hit)} past role(s) or holding(s) the business-number register states under the name, at a company that later failed: {bits}{more}; "
            "a person with this name, not confirmed to be the subject")
    cites = tuple(it["ref"] for it in hit) + tuple(it["failure"]["notice"] for it in hit if it["failure"].get("notice"))
    if f["status"] == "fired":
        return dict(f, text=f"{f['text']} || {note}", citations=tuple(dict.fromkeys(tuple(f["citations"]) + cites)),
                    sources_held=tuple(dict.fromkeys(tuple(f["sources_held"]) + (PAST_ROLES_HELD,))))
    return flag(f["rule"], f["version"], "fired", "amber", f"{note}; on its own finding, {f['status']}: {f['text']}", citations=cites,
                sources_held=tuple(f["sources_held"]) + (PAST_ROLES_HELD,), sources_not_held=f["sources_not_held"], scope=f["scope"])


def sister_company_failure(report):
    """sister-company-failure, with a namesake's past role at a failed company as an amber warning (option b, 2 November 2026)."""
    return _with_past_failures(_sister_company_failure_own(report), report)


COURT_V = "1"

# ── the courts corpus held (into the report 2 November 2026) ──────────────────────────────────────────────────────

COURT_VIEWS = ("court_judgment_parties", "court_people")
COURT_HELD = ("the courts corpus held: the judgments' parties as each heading names them (pub.court_judgment_parties) and the people "
              "and bodies the text reader found in a court document (pub.court_people)",)
COURT_NOT_HELD = ("Court judgments the corpus held does not carry: most of the High Court's, the Court of Appeal's and the District "
                  "Court's, and most tribunals'",)
COURT_EXAMPLES = 3


def _court_parties(report, grades):
    """A party to a judgment the corpus holds: every row of a judgment's heading, and a court document's person or body read as a
    party or a company (never its judge, counsel or a witness); withheld and suppressed names never counted; each once."""
    seen, out = set(), []
    for it in items(report, COURT_VIEWS, grades):
        row = it.get("row") or {}
        if it.get("suppressed") or row.get("withheld") or row.get("anonymised") or it["ref"] in seen:
            continue
        if it["ref"].split("/")[-2] == "person" and row.get("role") not in ("party", "company"):
            continue
        seen.add(it["ref"])
        out.append(it)
    return out


def court_judgments(report):
    """A party the rules confirm is the subject, in a judgment the corpus holds: amber (being a party is not a finding against
    anyone); a namesake's: info; none: blocked, because the corpus holds a part of the courts' judgments and none is not a finding."""
    conf = _court_parties(report, ("confirmed",))
    near = [it for it in _court_parties(report, ("near",)) if it["ref"] not in {c["ref"] for c in conf}]
    if conf:
        named = "; ".join(f"{it['statement']} ({it['dates']['text']})" for it in conf[:COURT_EXAMPLES])
        more = f"; and {len(conf) - COURT_EXAMPLES} more, each in the section" if len(conf) > COURT_EXAMPLES else ""
        return flag("court-judgments", COURT_V, "fired", "amber", f"{len(conf)} party row(s) in a judgment the corpus holds name the "
                    f"subject or a person the rules confirm is the subject: {named}{more}; being a party is not a finding against anyone",
                    citations=tuple(it["ref"] for it in conf), sources_held=COURT_HELD, sources_not_held=COURT_NOT_HELD)
    officers = [it for it in near if it.get("rule") == "through-officer"]
    namesakes = [it for it in near if it.get("rule") != "through-officer"]
    if near:
        bits = []
        if officers:
            bits.append(f"{len(officers)} name a person on the subject (an officer or holder of record): "
                        f"{'; '.join(it['statement'] for it in officers[:COURT_EXAMPLES])}; an officer's case is the officer's, not the entity's")
        if namesakes:
            bits.append(f"{len(namesakes)} name a namesake the rules do not confirm is the subject: "
                        f"{'; '.join(it['statement'] for it in namesakes[:COURT_EXAMPLES])}; nothing in a namesake's case is the subject's")
        return flag("court-judgments", COURT_V, "fired", "info", f"{len(near)} party row(s) in a judgment the corpus holds, near: "
                    + " || ".join(bits), citations=tuple(it["ref"] for it in near), sources_held=COURT_HELD, sources_not_held=COURT_NOT_HELD)
    return flag("court-judgments", COURT_V, "blocked", "amber", "no party row in a judgment the corpus holds names the subject or a "
                "person the rules confirm is the subject; the corpus holds a part of the courts' judgments, so no clear is given",
                sources_held=COURT_HELD, sources_not_held=COURT_NOT_HELD)


COURT_CODE = re.compile(r"\[\d{4}\]\s*(NZ[A-Za-z]+)")


def _court_of(it):
    """The court or tribunal code of a party row: the heading's own column, or the citation's ([2024] NZERA 484 is NZERA)."""
    row = it.get("row") or {}
    if row.get("court"):
        return row["court"]
    m = COURT_CODE.search(str(row.get("citation") or it.get("entity_title") or it.get("statement") or ""))
    return m.group(1) if m else None


def _tribunal(report, codes, rule_id, severity, who, what, not_held):
    """A tribunal's decisions as the courts corpus holds them (`codes`): a party the rules confirm is the subject fires at `severity`;
    an officer's or a namesake's fires info; none is blocked, as the corpus holds a part of them and `not_held` is not held."""
    held = (f"the decisions of {who} as the courts corpus holds them (pub.court_judgment_parties, pub.court_people)",)
    not_held = tuple(not_held) + (f"the decisions of {who} the courts corpus does not carry",)
    conf = [it for it in _court_parties(report, ("confirmed",)) if _court_of(it) in codes]
    near = [it for it in _court_parties(report, ("near",)) if _court_of(it) in codes and it["ref"] not in {c["ref"] for c in conf}]
    if conf:
        named = "; ".join(f"{it['statement']} ({it['dates']['text']})" for it in conf[:COURT_EXAMPLES])
        return flag(rule_id, COURT_V, "fired", severity, f"{len(conf)} party row(s) in the decisions of {who} the corpus holds name the subject "
                    f"or a person the rules confirm is the subject: {named}; being a party is not a finding against anyone",
                    citations=tuple(it["ref"] for it in conf), sources_held=held, sources_not_held=not_held)
    if near:
        return flag(rule_id, COURT_V, "fired", "info", f"{len(near)} party row(s) in the decisions of {who} the corpus holds, near, name an officer "
                    f"on the subject or a namesake, not the subject: {'; '.join(it['statement'] for it in near[:COURT_EXAMPLES])}",
                    citations=tuple(it["ref"] for it in near), sources_held=held, sources_not_held=not_held)
    return flag(rule_id, COURT_V, "blocked", severity, f"no party row in the decisions of {who} the corpus holds names the subject or a person "
                f"the rules confirm is the subject; {what} cannot all be seen: the corpus holds a part of them, so no clear is given",
                sources_held=held, sources_not_held=not_held)


# ── started from a company: the officers the walk followed (2 November 2026) ────────────────────────────────────────────────
# The walk follows each current officer of a company start one step (walk.follow_officers): the rows of the officer's group (a
# confirmed link's), role rows only when current, the companies and societies those sit on and the Gazette notices on them, every
# one near by the through-people default and carrying `through` (the officer's row on the start); beside them the rows an
# officer's near link or name alone reaches (`near_link`: a namesake's until a rule confirms it, counted apart). A row reached
# through an officer is the officer's, never the company's: amber at most, scope officer-group. An officer not followed (a
# suppressed name, one past the walk's limit) leaves the check blocked and says how many; a check over the officers' companies
# also waits on past roles (the companies file lists current roles only), as the same check from a person does.

OF_OFFICER_VIEWS = ("directors", "society_officers", "charity_officers")
OF_ROLE_VIEWS = ("directors", "shareholders", "society_officers", "charity_officers")
OF_TROUBLED = ("liquidat", "receiver", "administration", "insolv")
OF_GROUPS = "pub.groups: each officer's confirmed rows, followed one step"


def _of_walk(report) -> dict:
    return report.get("walk") or {}


def _of_officers(report) -> dict:
    """{ref: item} the officers listed on the company the report starts from (its directors; a society's or charity's officers)."""
    s = report["subject"]["ref"]
    return {it["ref"]: it for it in items(report, OF_OFFICER_VIEWS, ("confirmed", "near")) if it.get("via") == s
            and not it.get("through") and it.get("kind", "person") == "person"}


def _of_short(report):
    """Why the walk did not follow every officer of the company, or None when it followed them all."""
    w = _of_walk(report)
    if "officers" not in (w.get("buckets") or ()):
        return "the walk did not follow the company's officers (the officers reach did not run)"
    hidden = w["officers_suppressed"] if w.get("officers_listed") is not None else sum(1 for o in _of_officers(report).values() if o.get("suppressed"))
    bits = ([f"{w['officers_omitted']:,} past the walk's limit"] if w.get("officers_omitted") else []) + \
           ([f"{hidden} whose name is suppressed"] if hidden else [])
    if not bits:
        return None
    return f"the walk followed {w.get('officers_followed', 0)} of the company's officer(s) one step and not {' and '.join(bits)}"


def _of_gap(report):
    """The reason a check over the company's officers cannot clear, or None."""
    listed = _of_walk(report).get("officers_listed")
    if (listed == 0) if listed is not None else not _of_officers(report):
        return "the companies file lists no current officer on the company, so no check over its officers can be given as clear"
    w = _of_walk(report)
    if not w.get("links_built"):
        return "no links are published, so an officer's own rows cannot be reached"
    if w.get("links_omitted"):
        return f"the walk left {w['links_omitted']:,} link(s) unread past its limit"
    return _of_short(report)


def _of_through(report, views=None) -> list:
    """Rows reached through an officer's own confirmed rows: the officer's record, near by the through-people default."""
    return [it for it in items(report, views, ("confirmed", "near"))
            if it.get("through") and not it.get("near_link") and not it.get("above") and not it.get("suppressed")]


def _of_apart(report, views=None) -> list:
    """Rows only an officer's near link or name reaches: a namesake's until a rule confirms it, never the officer's own."""
    return [it for it in items(report, views, ("confirmed", "near"))
            if it.get("through") and it.get("near_link") and not it.get("above") and not it.get("suppressed")]


def _of_current(it) -> bool:
    return bool(it["row"].get("in_latest", True)) and not it["row"].get("ended_on")


def _of_who(report, it) -> str:
    o = _of_officers(report).get(it.get("through"))
    if not o:
        return "an officer"
    return f"{o['title']} ({o['row'].get('role_type') or 'officer'} of the company, {o['dates']['text']})"


def _of_on(it) -> str:
    return it.get("entity_title") or it["title"]


def _of_lines(report, rows, label) -> str:
    bits = [f"{_of_who(report, it)} | {label(it)}" for it in rows[:EXAMPLES]]
    return " ; ".join(bits) + (f"; and {len(rows) - EXAMPLES} more" if len(rows) > EXAMPLES else "")


def _of_set_apart(rows, noun) -> str:
    if not rows:
        return ""
    ex = "; ".join(f"{_of_on(r)} ({r['dates']['text']}; {r.get('rule') or 'near'})" for r in rows[:EXAMPLES])
    return (f"; and {len(rows)} {noun} only an officer's near link or name reaches, set apart (a namesake's until a rule confirms it, "
            f"never the officer's own): {ex}")


def _of_followed(report) -> str:
    return f"the {_of_walk(report).get('officers_followed', 0)} officer(s) the walk followed one step"


def _of_cite(*groups) -> tuple:
    return tuple(dict.fromkeys(it["ref"] for g in groups for it in g))


def _of_when(it):
    r = it["row"]
    return _date(r.get("event_on")) or _date(r.get("appointed_on")) or _date(r.get("published_on")) or _date(r.get("decided_on")) \
        or _date(r.get("started_on")) or _date(r.get("appointed_on")) or dt.date.min


def _of_none(rule, severity, text, past, held, report, apart, apart_noun, **kw):
    """What a check over the officers says when nothing was found on their own records: blocked while an officer was not
    followed, or while past roles are not held for a check over their companies; a namesake's rows only, info; else clear."""
    also = _of_set_apart(apart, apart_noun)
    gap = _of_gap(report)
    if gap:
        return flag(rule, V, "blocked", severity, f"{text}; but {gap}: no clear is given" + also, scope="officer-group", **kw)
    if apart:
        return flag(rule, V, "fired", "info", text + also, citations=_of_cite(apart), scope="near", **kw)
    if past and not globals().get("HISTORY", False):
        return flag(rule, V, "blocked", severity, f"{text}; but the companies file lists current roles only, so a company an officer left, "
                    "or that was removed with the officer on it, is not seen: no clear is given", scope="officer-group", **kw)
    return flag(rule, V, "clear", severity, text, sources_held=held + (OF_GROUPS,), scope="officer-group", **kw)


def _of_failed(report, rule, severity="red", fire="amber"):
    """The other companies the company's officers sit on that have a Gazette insolvency notice or a status that reads as one,
    each beside the officer it came through; amber at most: the company is the officer's."""
    notices = sorted((it for it in _of_through(report) if _insolvency(it)), key=_of_when, reverse=True)
    status = [it for it in _of_through(report, ("companies",)) if it["ref"] != report["subject"]["ref"]
              and any(w in (it["row"].get("status") or "").lower() for w in OF_TROUBLED)]
    apart = [it for it in _of_apart(report) if _insolvency(it)]
    if notices or status:
        on = {it.get("via") for it in notices} | {it["ref"] for it in status}
        text = (f"{len(notices)} Gazette insolvency notice(s) and {len(status)} insolvent status(es) on {len(on)} other company(ies) the "
                "company's officers sit on, newest first: "
                + _of_lines(report, notices + status, lambda it: f"{it['title']}, {it['dates']['text']}"
                            + (f", status {it['row'].get('status')}" if it in status else ""))
                + "; each company is the officer's, not the company's; two dated facts side by side, nothing joins them")
        short = _of_short(report)
        return flag(rule, V, "fired", fire, text + (f"; {short}" if short else "") + _of_set_apart(apart, "insolvency notice(s)"),
                    citations=_of_cite(notices, status, apart), scope="officer-group")
    return _of_none(rule, severity, f"no Gazette insolvency notice and no insolvent status on the other current companies of "
                    f"{_of_followed(report)}", True, ("New Zealand Gazette notices, joined to each company by its number",),
                    report, apart, "insolvency notice(s)")


def _of_notice(report, rule, views, noun, severity="red", never_clear=None):
    """A notice on an officer's own record (a director prohibition, a bankruptcy): red on an officer's confirmed rows, amber on
    a row only a near link or name reaches; blocked while an officer was not followed; `never_clear` keeps it blocked when the
    link rules do not reach the notice at all."""
    own = sorted(_of_through(report, views), key=_of_when, reverse=True)
    apart = _of_apart(report, views)
    if own:
        return flag(rule, V, "fired", severity, f"{len(own)} {noun}(s) on the record of an officer of the company: "
                    + _of_lines(report, own, lambda it: f"{it['title']}, {it['dates']['text']}")
                    + _of_set_apart(apart, f"{noun}(s)"), citations=_of_cite(own, apart), scope="officer-group")
    if never_clear:
        return flag(rule, V, "blocked", severity, never_clear + _of_set_apart(apart, f"{noun}(s)"), scope="officer-group")
    return _of_none(rule, severity, f"no {noun} on the records of {_of_followed(report)}", False,
                    (f"New Zealand Gazette (pub.{views[0]}), joined by name in pub.links",), report, apart, f"{noun}(s)")


def _of_roles(report, rule, severity="amber", noun="other current role(s)", fire=None):
    """The officers' other current roles: the companies and societies each also sits on, dated, beside the officer."""
    roles = [it for it in _of_through(report, OF_ROLE_VIEWS) if _of_current(it)]
    apart = [it for it in _of_apart(report, OF_ROLE_VIEWS) if _of_current(it)]
    if roles:
        by = {}
        for it in roles:
            by.setdefault(it["through"], []).append(it)
        return flag(rule, V, "fired", fire or severity, f"{len(by)} of the company's officer(s) hold {len(roles)} {noun} on "
                    f"{len({_of_on(it) for it in roles})} other organisation(s): "
                    + _of_lines(report, roles, lambda it: f"{it['row'].get('role_type') or it['view'].replace('_', ' ')[:-1]} of {_of_on(it)}, "
                                                          f"{it['dates']['text']}")
                    + "; each role is the officer's, not the company's" + _of_set_apart(apart, "role(s)"),
                    citations=_of_cite(roles, apart), scope="officer-group")
    return _of_none(rule, severity, f"none of {_of_followed(report)} holds another current role in the registers read", False,
                    ("Companies Office companies file (pub.directors, pub.shareholders)", "Incorporated Societies Register officers"),
                    report, apart, "role(s)")


def _of_practitioner(report, rule, severity="info"):
    """An officer named as liquidator in Gazette notices, joined to the officer by the link rules."""
    return _of_notice(report, rule, ("gazette_liquidators",), "Gazette liquidator appointment", severity)


def _of_charity(report, rule, severity="info"):
    """The officers' society roles (their confirmed rows) and the charity officer rows that carry an officer's name (set apart);
    the company's own charity by its business number, with its officer rows."""
    own = [(c, [it for it in items(report, ("charity_officers",), ("confirmed",)) if it.get("via") == c["ref"]])
           for c in items(report, ("charities",), ("confirmed",)) if not c.get("through")]
    roles = [it for it in _of_through(report, ("society_officers", "charity_officers")) if _of_current(it)]
    apart = _of_apart(report, ("society_officers", "charity_officers"))
    if roles or own:
        bits = ([f"the company's charity by its business number: " + "; ".join(f"{c['statement']} ({c['dates']['text']}), {len(o)} officer "
                                                                              "row(s) on it" for c, o in own[:EXAMPLES])] if own else []) + \
               ([f"{len(roles)} society or charity role(s) on an officer's own record: "
                 + _of_lines(report, roles, lambda it: f"{it['statement']} ({it['dates']['text']})")] if roles else [])
        return flag(rule, V, "fired", severity, " | ".join(bits) + _of_set_apart(apart, "society or charity officer row(s)"),
                    citations=_of_cite(roles, apart, [c for c, _ in own]), scope="officer-group" if roles else "entity")
    return _of_none(rule, severity, f"no society or charity officer role on the records of {_of_followed(report)}, and the company has no "
                    "charity row by its business number", False, ("Incorporated Societies Register officers (pub.society_officers)",
                    "Charities Register (pub.charities, pub.charity_officers)"), report, apart, "society or charity officer row(s)")


def _of_marks(report, rule, severity):
    """The Charities Register's disqualified mark: on an officer row of the company's own charity (the company's own record), or on
    a charity officer row reached through an officer (an officer's own, or set apart where only the name meets)."""
    def marked(it):
        return it["row"].get("disqualified") is True and not it.get("suppressed")
    on_charity = [it for it in items(report, ("charity_officers",), ("confirmed",)) if not it.get("through") and not it.get("suppressed")]
    own = [it for it in on_charity if marked(it)]
    through = [it for it in _of_through(report, ("charity_officers",)) if marked(it)]
    apart = [it for it in _of_apart(report, ("charity_officers",)) if marked(it)]
    if own or through:
        return flag(rule, V, "fired", severity, f"{len(own)} officer row(s) on the company's own charity and {len(through)} on an officer's "
                    "own record carry the register's disqualified mark: "
                    + "; ".join(f"{it['statement']} ({it['dates']['text']})" for it in (own + through)[:EXAMPLES])
                    + _of_set_apart(apart, "marked charity officer row(s)"),
                    citations=_of_cite(own, through, apart), scope="entity" if own else "officer-group")
    return _of_none(rule, severity, (f"the {len(on_charity)} officer row(s) on the company's charity carry no disqualified mark; " if on_charity
                                     else "") + f"no charity officer row on the company's own charity or on the records of "
                    f"{_of_followed(report)} carries the register's disqualified mark", False, ("Charities Register officers (pub.charity_officers)",),
                    report, apart, "marked charity officer row(s)")


def _of_companies(report, rule, severity="info", fire=None):
    """The other companies the company's officers sit on, each beside the officer; the people on those companies are not read."""
    cos = [it for it in _of_through(report, ("companies",)) if it["ref"] != report["subject"]["ref"]]
    apart = [it for it in _of_apart(report, ("companies",)) if it["ref"] != report["subject"]["ref"]]
    if cos:
        return flag(rule, V, "fired", fire or severity, f"{len(cos)} other company(ies) the company's officers sit on: "
                    + _of_lines(report, cos, lambda it: f"{it['title']} ({(it['row'].get('status') or 'status not filed')}; {it['dates']['text']})")
                    + "; each is the officer's, not the company's; the other people on them are not read (the walk follows an officer one "
                      "step)" + _of_set_apart(apart, "company(ies)"), citations=_of_cite(cos, apart), scope="officer-group")
    return _of_none(rule, severity, f"none of {_of_followed(report)} sits on another current company", True,
                    ("Companies Office companies file (pub.directors, pub.companies)",), report, apart, "company(ies)")


def _of_beside(rule, severity):
    """Who sat beside the officers on their other companies is a second step the walk does not take."""
    return flag(rule, V, "blocked", severity, "the walk follows each officer of the company one step, to the officer's other companies, "
                "and not on to the people on those: who sat beside the officers elsewhere is not read; start a report from an officer for it",
                scope="officer-group")


RULES = (entity_status, young_entity, insolvency_event, register_events, officer_churn, sister_company_failure, other_current_companies,
         prohibition, bankruptcy, practitioner_roles, namesake_exposure, walk_coverage, subject_hub, past_roles, safety_record,
         regulator_actions, court_judgments, tribunals, change_history, status_history, mortgagee_possession, insolvency_register,
         securities_register)
