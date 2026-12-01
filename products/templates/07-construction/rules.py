"""The subcontractor vetting and phoenix detection rules (plan 5.2, use case
7). Pure functions over the built report, each returning one flag. A head
contractor's procurement lead asks "is this the failed firm again under a
new name". The rules stand for the old estate's construction checks (its
requirements, section 2.4: MC-C1 the phoenix signature, MC-C2 the officer
web, MC-C3 liquidation history) and its company rules (data-layer/flags/
flags/entity_rules.py, entity-0.1: group-receivership, practitioner-repeat,
partnership-dissolved; person_rules.py, person-0.2: liquidation-history,
prohibition, young-entity, namesake-exposure), taken as ideas and tests, not
code, where the held registers can support them:

  phoenix-signature      every company that failed, dated from its Gazette notice, beside each going company's start with the gap
                         in days, signed, nearest first, whatever the gap (ruling 65: the window is the reader's setting); raised only
                         on a shared person (from a person) or a shared registered office (from a company, with a company of the
                         same name), never on a name alone
  same-name-failed       a company that only shares a going company's name and failed: names only, near, never the signature
  shared-office          a failed and a going company at one registered office that is not a hub
  entity-status          the company's own register status
  insolvency-notices     Gazette liquidations (by the shareholders or the court), receiverships, administrations, winding-up
                         applications, creditors' notices and deeds of company arrangement, on the company or the person's companies
  repeat-failure         two or more of the person's companies failed (group-receivership, liquidation-history)
  register-events        removals, dissolutions, restorations, rectifications, amalgamations: not insolvency
  other-current-companies  the person's going companies and their states
  officers-of-record     started from a company: its current directors, or none in the latest file
  young-entity           registered under 24 months: the shape a new firm in a failed one's place takes
  prohibition, bankruptcy  on the person, confirmed or near; blocked from a company
  practitioner-roles     the person named as liquidator: an insolvency practitioner, not a director of the failed company
  practitioner-repeat    blocked: a liquidator row does not name its company
  society-roles          incorporated society roles, confirmed; charity officer rows that carry the person's name (near: no link
                         joins the Charities Register yet); from a company, its charity by business number and the rows on it
  namesake-exposure      the report's own uncertainty
  walk-coverage          how many companies reached had their notices and officers read
  subject-hub            the person is a professional director, a nominee or the Crown
  past-roles, change-history  blocked: current roles only; the change history is not held before 16 August 2026
  public-contracts       government contract award notices (GETS) naming the firm as a supplier: listed, info, never a finding
  building-practitioners, insolvency-register, court-judgments, employment-determinations, securities-register,
  mortgagee-possession   blocked: not held, or published and not reachable

The builder adds its common rules for every template (group-standing,
hubs-met, replaced-return); this file carries no copy of them.

Every rule branches on the start: a person, a company, or anything else.
From a company the walk lists the officers and holders and follows each officer one step (2 November 2026): the
officer's own records, other companies and notices are read beside the
officer, the officer's and never the company's, and a check clears only when
every officer was followed and every link read; an officer not followed
(suppressed, past the walk's limit) blocks it, saying how many. It also reads the companies that
share the company's name (the links lane's company-name rule, near), their
officers, offices and notices. Evidence on confirmed rows is red or amber;
the same evidence reached only through a near link is amber at most and
says it is a namesake's until confirmed. A check the walk could not have
seen is blocked, never clear. Dates sit side by side; no flag joins two
facts with a word of cause, none calls a holder an owner, and none prints an
address: the office section shows it.

Imports nothing of products.report: the one-way test holds a template folder
to its own code. The shape loads this file by path and binds the name
`contract` (products/report/contract.py) before it runs."""
from __future__ import annotations

import datetime as dt
import re

V = "0.2"
#: the phoenix window is the reader's setting, not the template's (ruling 65, 21 October 2026): every dated failure is set beside
#: every going company whatever the gap, nearest first, and a window cuts only when the reader passes one as the report's
#: `window_days` (days either side of the failure), a parameter template.toml declares (`--set window_days=365`).
WINDOW_KEY = "window_days"
#: the gaps a flag counts its pairs within, so a reader sees the old defaults without losing the rest: the old estate's MC-C1 used 90
#: days after, construction-1 365 either side. Measured 2026-10-21 on the confirmed groups: 476 going companies at 90 days, 1,191 at
#: 365, 1,858 at 730 (of 784,993 registered).
OLD_WINDOWS = (90, 365)
YOUNG_DAYS = 730          # under 24 months registered (the old young-entity rule)
NAMESAKE_NOTE_AT = 5      # namesakes set apart at which the report's caveat fires
NAMESAKE_PARTIAL_AT = 50  # past this many namesakes the report is declared partial
EXAMPLES = 3              # dated examples a fired flag states in its text
#: whether a published view holds past roles with their end dates. It does not (measured 2026-10-20 by banking-1): the companies file
#: lists current roles only. While False, a check over a person's companies fires on what it sees and never clears.
HISTORY = False
PAST_NOT_HELD = ("the companies file lists current roles only: a company the person left, or that was struck off with them on it, is not "
                 "seen, nor its failure")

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
OFFICE_HUBS = ("busy-address", "thousand-address")
#: the words a fired flag must not carry, the shape's own (rules 3 and 4): a register's name that holds one is not quoted in a flag
UNSAFE = re.compile(contract.CAUSE.pattern + "|" + contract.OWNER.pattern, re.I)   # noqa: F821  (bound by the loader)

GAZETTE_HELD = "New Zealand Gazette liquidation and company notices (pub.gazette_liquidations, pub.gazette_company_notices)"
NOTICES_HELD = "New Zealand Gazette company notices (pub.gazette_company_notices)"
COMPANIES_HELD = "Companies register (pub.companies, pub.directors, pub.shareholders)"
OFFICES_HELD = "Companies register addresses (pub.company_addresses)"
INSOLVENCY_REGISTER = "the Official Assignee's Insolvency Register (interface awaited since 19 September 2026)"
NOT_HELD_INSOLVENCY = (INSOLVENCY_REGISTER, "court judgments (step 5.4)")
CHANGE_HISTORY = "the companies change history: not held before 16 August 2026, held and unread since (former names, trading names, earlier directors)"
LIQUIDATOR_OFFICE = ("a failed company's registered office from before its failure, where the file no longer holds it: a liquidated "
                     "company's office is its liquidator's from the day of the appointment (4,735 of 4,945 measured 2026-10-21), and the "
                     "office it traded from is in the change history")
OFFICE_NEIGHBOURS = "the companies that share a registered office with the entity and neither its name nor a person (counted by the walk, not listed)"
BUILDING = ("the licensed building practitioners register (licence, class and discipline)",)
EMPLOYMENT = ("the Employment Relations Authority's determinations, and the Employment Court's judgments",)
COURTS = ("court judgments: the OpenLaw case-law lane and the courts register (step 5.4)",)
SECURITIES = "the Personal Property Securities Register (interface awaited since 19 September 2026)"
POSSESSIONS = ("a mortgagee's entry into possession (pub.gazette_possessions: published, not in the report's catalogue)",)
LIQUIDATOR_COMPANY = ("the company a Gazette liquidator row was appointed to (pub.gazette_liquidators names its notice, not its company)",)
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
#: the views whose rows the walk looks a person's name up from in the Charities Register (the shape's NAME_JOIN_FROM)
NAME_LOOKED_UP = ("directors", "society_officers", "members", "candidates", "mp_interest_returns", "promoter_people", "gazette_appointments")
CHARITY_HELD = "Charities Register officers (pub.charity_officers), looked up by the person's name"
CHARITY_BY_NAME = "each is matched by name alone and is a namesake's until a rule confirms it"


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


def _removal(it) -> bool:
    r = it["row"]
    action = (r.get("action") or "").lower()
    return it["view"] == "gazette_company_notices" and r.get("kind") == "removal" and "restor" not in action and "revocation" not in action


def _event(it) -> bool:
    return it["view"] == "gazette_company_notices" and not _insolvency(it) and (it["row"].get("kind") or "") not in INSOLVENCY_KINDS


def _event_kind(it) -> str:
    r = it["row"]
    kind, action = r.get("kind") or "", (r.get("action") or "").lower()
    if "restor" in action or "revocation" in action:
        return "restoration"
    return EVENT_KIND.get(kind, kind or "notice")


def _failure_date(it):
    """The day a failure notice dates it from: a liquidator's or receiver's appointment where the Gazette states one, otherwise the
    day the notice was published (a winding-up application's own date is its hearing, a removal's the last day for objections, and
    neither is the day the company failed)."""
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


def _companies(report, grades=("confirmed",)):
    """The companies the walk reached, other than the one the report starts from."""
    return [it for it in items(report, ("companies",), grades) if it["ref"] != report["subject"]["ref"]]


def _same_name(it) -> bool:
    """A company reached by the links lane's company-name rule: it shares a name and nothing else."""
    return bool(SAME_NAME.match(it.get("rule") or ""))


def _role_on(report, company_ref: str) -> list:
    """The subject's own confirmed roles and holdings on a company."""
    return [it for it in all_items(report).values()
            if it["view"] in ("directors", "shareholders") and it["grade"] == "confirmed" and _company_of(it) == company_ref]


def _fold(name: str) -> str:
    return " ".join((name or "").lower().translate(str.maketrans("āēīōū", "aeiou")).split())


def _clear_or_past(rule, severity, text, **kw):
    """A clear over the person's companies, or, while past roles are not
    held, a blocked flag saying what was seen and what cannot be."""
    if HISTORY:
        return flag(rule, V, "clear", severity, text, **kw)
    kw.pop("sources_held", None)
    return flag(rule, V, "blocked", severity, f"{text}; but {PAST_NOT_HELD}: no clear is given", **kw)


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


# ── failures and the going companies beside them ────────────────────────────

def _failures(report, companies: list, grades=("confirmed",)) -> dict:
    """{company ref: {'company', 'date', 'kind', 'evidence', 'notice'}} for each company that failed: an insolvency (a notice, or
    the status alone, undated) or a removal (not an intention that lapsed). 'date' is the earliest failure date a notice gives; an insolvency outranks a removal."""
    by_ref = {it["ref"]: it for it in companies}
    out = {}
    for it in companies:
        if _ending(it) == "insolvent":
            out[it["ref"]] = {"company": it, "date": None, "kind": "insolvency", "evidence": [it["ref"]], "notice": None}
    for n in _notices(report, grades):
        c = n.get("via") or _company_of(n)
        if c not in by_ref:
            continue
        # an intention to remove a company the file still calls going lapsed (it filed, or someone objected): it is no failure
        kind = "insolvency" if _insolvency(n) else "removal" if _removal(n) and _ending(by_ref[c]) != "going" else None
        if not kind:
            continue
        e = out.setdefault(c, {"company": by_ref[c], "date": None, "kind": kind, "evidence": [c], "notice": None})
        if kind == "removal" and e["kind"] == "insolvency":
            continue
        if kind == "insolvency" and e["kind"] == "removal":
            e.update(kind="insolvency", date=None, notice=None)
        e["evidence"].append(n["ref"])
        d = _failure_date(n)
        if d and (e["date"] is None or d < e["date"]):
            e["date"], e["notice"] = d, n
    return out


def _how(f) -> str:
    """'liquidator appointed by the court, 13 July 2020' as the notice dates it; the status alone when no notice is reached."""
    n = f["notice"]
    if n is None:
        return f"status {_status(f['company'])!r}, no dated Gazette notice reached"
    by = n["row"].get("appointed_by")
    what = f"liquidation (liquidator appointed by the {by})" if _liq_view(n) and by else _kind(n)
    return f"{what}, {n['dates']['text']}"


def _window_days(report):
    """The reader's window in days, or None: no cut. A value that is not a whole number of days, zero or more, is no window, and
    _window says so."""
    w = report.get(WINDOW_KEY)
    if w is None or w == "" or isinstance(w, bool):
        return None
    try:
        w = int(str(w).strip())
    except ValueError:
        return None
    return w if w >= 0 else None


def _pairs(failed: dict, going: list, window=None) -> list:
    """(failure, going company, days from the failure to the going company's start, within the reader's window): every dated failure
    beside every going company with a start, nearest first, whatever the gap; with no window every pair is within."""
    out = []
    for f in failed.values():
        for g in going:
            if g["ref"] == f["company"]["ref"]:
                continue
            start = _date(g["row"].get("registered_on"))
            if f["date"] is None or start is None:
                continue
            days = (start - f["date"]).days
            out.append((f, g, days, window is None or abs(days) <= window))
    out.sort(key=lambda p: (abs(p[2]), p[1]["ref"], p[0]["company"]["ref"]))
    return out


def _side(p) -> str:
    """'FAILED LTD: liquidation, appointed 13 July 2020 | GOING LTD: registered 2020-09-01, 50 days after': two dates, no word between."""
    f, g, days = p[:3]
    when = f"{abs(days)} days {'after' if days >= 0 else 'before'}"
    return f"{_name(f['company'])}: {_how(f)} | {_name(g)}: registered {_iso(_date(g['row'].get('registered_on')))}, {when}"


def _window(report, pairs=()) -> str:
    """What the flag's pairs span: how many fall within 90 and 365 days, and the reader's window, if one is set, with what it
    leaves out."""
    gaps = [abs(p[2]) for p in pairs]
    counts = " and ".join(f"{sum(1 for g in gaps if g <= d)} within {d} days" for d in OLD_WINDOWS)
    text = f"of {len(gaps)} pair(s), nearest first, {counts}" if gaps else "no pair"
    w, raw = _window_days(report), report.get(WINDOW_KEY)
    if w is not None:
        out = sum(1 for p in pairs if not p[3])
        text += f"; the reader's window is {w} days either side of the failure's Gazette date" + (f", and {out} of them fall outside it and are not listed" if out else "")
    elif raw not in (None, ""):
        text += f"; the window asked for ({str(raw)[:20]!r}) is not a whole number of days, so no cut is applied"
    else:
        text += "; no window is set, so every gap is shown"
    return text


def _going(report, grades=("confirmed",)) -> list:
    return [it for it in _companies(report, grades) if _ending(it) == "going" and not _same_name(it)]


def _offices(report) -> dict:
    """{company ref: [(office key, address item, its start)]} for every registered-office row the walk listed, in the latest file
    or not; the key is the folded first line and postcode, never printed."""
    out = {}
    for it in items(report, ("company_addresses",)):
        r = it["row"]
        if "regist" not in (r.get("kind") or "registered office").lower():
            continue
        key = (_fold(r.get("line_1")), _fold(r.get("postcode")))
        if key[0]:
            out.setdefault(_company_of(it), []).append((key, it, _date(r.get("started_on"))))
    return out


def _office_hub(report, company_ref: str, office_item) -> bool:
    hubs = {h["ref"] for h in report.get("hubs", []) if h["kind"] in OFFICE_HUBS}
    return company_ref in hubs or office_item["ref"] in hubs or any(f.get("kind") in OFFICE_HUBS for f in office_item.get("flags", []))


def _office_pairs(report, failed: dict, going: list) -> list:
    """The pairs of _pairs whose two companies shared a registered office: the failed company's office from before its failure (the
    office a company takes at its liquidation is its liquidator's, so it is never compared) and the going company's office in the
    latest file, which is not a hub. Each pair carries the two address items."""
    offices = _offices(report)
    out = []
    for p in _pairs(failed, going, _window_days(report)):
        f, g, fdate = p[0]["company"]["ref"], p[1]["ref"], p[0]["date"]
        before = {k: it for k, it, st in offices.get(f, []) if st and st < fdate and not _office_hub(report, f, it)}
        now = [(k, it) for k, it, _ in offices.get(g, []) if it["row"].get("in_latest", True) and not _office_hub(report, g, it)]
        hit = next(((before[k], it) for k, it in now if k in before), None)
        if hit:
            out.append(p + hit)
    return out


# ── the phoenix signature ───────────────────────────────────────────────────

def _phoenix_signature_own(report):
    """MC-C1. From a person: each of the person's companies that failed, dated from its Gazette notice, beside each of the person's
    going companies with its start, whatever the gap, nearest first, counted within 90 and 365 days and cut only by the reader's
    window; red on a confirmed insolvency, amber through a hub, a removal or a near link. From a company: a company of the same name
    that failed and shares the entity's registered office, beside the entity's start; and (2 November 2026) a failure on another
    current company a director of the entity sits on, beside the entity's registration, amber: the shared person is the director's
    own confirmed rows, followed one step, and the failed company is the director's, never the entity's."""
    if _other_start(report):
        return flag("phoenix-signature", V, "blocked", "red", _other_start(report), sources_not_held=NOT_HELD_INSOLVENCY, scope="officer-group")
    if _company_start(report):
        s = report["subject"]
        same = [it for it in _companies(report, ("near",)) if _same_name(it)]
        failed = _failures(report, same, ("confirmed", "near"))
        by_office = _office_pairs(report, failed, [s]) if _ending(s) == "going" else []
        inside = [p for p in by_office if p[3]]
        if inside:
            return flag("phoenix-signature", V, "fired", "red",
                        f"{len(inside)} company(ies) of the same name carry a failure notice in the Gazette and had, before the failure, the "
                        f"registered office the entity has now, not a hub; each failure beside the entity's start: "
                        + " ; ".join(_side(p) for p in inside[:EXAMPLES]) + (f"; and {len(inside) - EXAMPLES} more" if len(inside) > EXAMPLES else "")
                        + f"; {_window(report, by_office)}; the shared office and the dated failure are each "
                        f"filed by a register; whether one firm's people stand in both is not read from a company: start a report from each "
                        f"director listed", citations=tuple(dict.fromkeys(r for p in inside for r in p[0]["evidence"] + [p[4]["ref"], p[5]["ref"]])),
                        sources_not_held=NOT_HELD_INSOLVENCY + (CHANGE_HISTORY,), scope="office")
        cut = f" ({_window(report, by_office)})" if by_office else ""
        fails = sorted((it for it in _of_through(report) if _insolvency(it)), key=_of_when, reverse=True) if _ending(s) == "going" else []
        if fails:
            reg = _date(s["row"].get("registered_on"))

            def gap(it):
                d = _of_when(it)
                return (f"the entity registered {(reg - d).days:+,} days from the failure" if reg and d != dt.date.min
                        else "a date is not filed")
            short = _of_short(report)
            return flag("phoenix-signature", V, "fired", "amber",
                        f"{len(fails)} Gazette insolvency notice(s) on {len({it.get('via') for it in fails})} other company(ies) a director of the "
                        f"entity sits on, the entity going; each failure beside the entity's registration "
                        f"({reg.isoformat() if reg else 'not filed'}): " + _of_lines(report, fails, lambda it: f"{it['title']}, {it['dates']['text']}; {gap(it)}")
                        + "; a shared director and a dated failure, side by side: the failed company is the director's, near, and nothing here "
                        "joins the two" + (f"; {short}" if short else ""),
                        citations=_of_cite(fails), sources_not_held=NOT_HELD_INSOLVENCY + (CHANGE_HISTORY,), scope="officer-group")
        none = f"no Gazette insolvency notice on the other current companies of {_of_followed(report)}"
        gap_ = _of_gap(report)
        return flag("phoenix-signature", V, "blocked", "red",
                    f"{none}" + (f", and {gap_}" if gap_ else "") + "; a company a director left, or that was removed with the director on it, "
                    f"is not seen (the companies file lists current roles only); of the companies "
                    f"that share its name, {len(failed)} failed and none listed had the entity's registered office before its failure{cut}"
                    + (" (see same-name-failed)" if failed else "") + f"; {OFFICE_NEIGHBOURS} are not read either",
                    sources_not_held=(OFFICE_NEIGHBOURS, LIQUIDATOR_OFFICE, CHANGE_HISTORY) + NOT_HELD_INSOLVENCY, scope="officer-group")
    conf = _companies(report)
    failed = _failures(report, conf)
    going = _going(report)
    pairs = _pairs(failed, going, _window_days(report))
    inside = [p for p in pairs if p[3]]
    hub = _subject_hub(report)
    if inside:
        insolvent = [p for p in inside if p[0]["kind"] == "insolvency"]
        pick = insolvent or inside
        basis = [p for p in pairs if (p[0]["kind"] == "insolvency") == bool(insolvent)]
        red = bool(insolvent) and not hub
        why = f"; the person is a hub ({hub[0]['kind']}): {hub[0]['text']}" if hub else ""
        what = "an insolvency" if insolvent else "a removal from the register (not an insolvency)"
        return flag("phoenix-signature", V, "fired", "red" if red else "amber",
                    f"{len({p[0]['company']['ref'] for p in pick})} of the person's companies carry {what} in the Gazette, each set beside "
                    f"the start of {len({p[1]['ref'] for p in pick})} going company(ies) the person sits on or holds, whatever the gap: "
                    + " ; ".join(_side(p) for p in pick[:EXAMPLES])
                    + (f"; and {len(pick) - EXAMPLES} more pair(s)" if len(pick) > EXAMPLES else "") + f"; {_window(report, basis)}; the person's "
                    f"confirmed rows on both are in the officers section{why}",
                    citations=tuple(dict.fromkeys([r for p in pick for r in p[0]["evidence"]] + [p[1]["ref"] for p in pick])),
                    sources_not_held=NOT_HELD_INSOLVENCY + (CHANGE_HISTORY,), scope="officer-group")
    near_c = _companies(report, ("near",))
    near_failed = _failures(report, [it for it in near_c if not _same_name(it)], ("confirmed", "near"))
    near_all = [p for p in _pairs({**near_failed, **failed}, going + [it for it in near_c if _ending(it) == "going" and not _same_name(it)],
                                  _window_days(report)) if p[0]["kind"] == "insolvency"]
    near_pairs = [p for p in near_all if p[3]]
    if near_pairs:
        return flag("phoenix-signature", V, "fired", "amber",
                    f"{len(near_pairs)} failure(s) beside a going company's start, one side of each reached only through a "
                    f"near link: a namesake's companies, not the person's until confirmed: " + " ; ".join(_side(p) for p in near_pairs[:EXAMPLES])
                    + f"; {_window(report, near_all)}", citations=tuple(dict.fromkeys([r for p in near_pairs for r in p[0]["evidence"]] + [p[1]["ref"] for p in near_pairs])),
                    sources_not_held=NOT_HELD_INSOLVENCY, scope="near")
    if _walk_short(report):
        return flag("phoenix-signature", V, "blocked", "red", "the walk stopped before reading every company the person has a row on; a "
                    "failure among those left out cannot be set beside the going companies: start a report from each company left out",
                    scope="officer-group")
    undated = [f for f in failed.values() if f["date"] is None]
    seen = (f"of {len(conf)} company(ies) the person has a confirmed row on, {len(failed)} failed and {len(going)} are going; "
            + (f"no pair is listed ({_window(report, pairs)})" if pairs else "no dated failure has a going company to set beside it"))
    if undated:
        seen += f"; {len(undated)} failed by status with no dated Gazette notice reached, so no gap can be measured for them"
    return _clear_or_past("phoenix-signature", "red", seen, sources_held=(GAZETTE_HELD, COMPANIES_HELD),
                          sources_not_held=NOT_HELD_INSOLVENCY + (CHANGE_HISTORY,), scope="officer-group")


def same_name_failed(report):
    """A company that only shares the name of the entity, or of one of the person's going companies, and failed. Names only: a name
    is never the signature, so this is amber at most and says so; the officers' names beside each are compared as names."""
    if _other_start(report):
        return flag("same-name-failed", V, "blocked", "amber", _other_start(report), scope="near")
    same = [it for it in _companies(report, ("near", "confirmed")) if _same_name(it)]
    failed = _failures(report, same, ("confirmed", "near"))
    live = [report["subject"]] if _company_start(report) else _going(report)
    by_via = {}
    for f in failed.values():
        by_via.setdefault(f["company"].get("via") or "", []).append(f)
    pairs = []
    for g in live:
        mine = {f["company"]["ref"]: f for f in by_via.get(g["ref"], [])}
        pairs += _pairs(mine, [g], _window_days(report))
    pairs.sort(key=lambda p: (abs(p[2]), p[1]["ref"], p[0]["company"]["ref"]))
    inside = [p for p in pairs if p[3]]
    if inside:
        names = {}
        for it in items(report, ("directors", "shareholders")):
            if not it.get("suppressed"):
                names.setdefault(_company_of(it), set()).add(_fold(it["title"]))
        shared = [p for p in inside if names.get(p[0]["company"]["ref"], set()) & names.get(p[1]["ref"], set())]
        pick = shared or inside
        bits = []
        for p in pick[:EXAMPLES]:
            k = len(names.get(p[0]["company"]["ref"], set()) & names.get(p[1]["ref"], set()))
            bits.append(_side(p) + (f"; {k} officer name(s) on both, names only" if k else ""))
        return flag("same-name-failed", V, "fired", "amber" if shared else "info",
                    f"{len(failed)} company(ies) that only share a name with "
                    f"{'the entity' if _company_start(report) else 'a going company the person sits on'} failed; "
                    f"{len(shared)} with an officer of the same name on both: " + " ; ".join(bits)
                    + f"; {_window(report, pairs)}; a company name and a person's name are names, never one firm or one person: the phoenix flag is not "
                    f"raised on them", citations=tuple(dict.fromkeys([r for p in pick for r in p[0]["evidence"]] + [p[1]["ref"] for p in pick])),
                    scope="near")
    if failed:
        return flag("same-name-failed", V, "fired", "info", f"{len(failed)} company(ies) that only share a name failed, with no date or start to "
                    "set beside" + (f" listed ({_window(report, pairs)})" if pairs else "") + ": " + "; ".join(f"{_name(f['company'])} ({_how(f)})" for f in list(failed.values())[:EXAMPLES]),
                    citations=tuple(r for f in failed.values() for r in f["evidence"]), scope="near")
    if _walk_short(report) or (report.get("walk") or {}).get("links_omitted"):
        return flag("same-name-failed", V, "blocked", "amber", "the walk left links or companies unread past its limit; a company of the same "
                    "name could be among them", scope="near")
    whose = "the entity" if _company_start(report) else "a going company the person sits on"
    return flag("same-name-failed", V, "clear", "amber", f"no company that shares a name with {whose} has failed, among the companies of the "
                "same name the links lane joins", sources_held=("pub.links (company-name rule)", GAZETTE_HELD),
                sources_not_held=(CHANGE_HISTORY,), scope="near")


def shared_office(report):
    """A failed company and a going one at one registered office that is not a hub, with the failure's date and the start beside.
    From a company, the companies at its office that share neither its name nor a person are counted, not listed: blocked, never clear."""
    if _other_start(report):
        return flag("shared-office", V, "blocked", "amber", _other_start(report), scope="office")
    hubs = {}
    for h in report.get("hubs", []):
        if h["kind"] in OFFICE_HUBS:
            m = re.match(r"^companies:companies/[^/]+", h["ref"])
            hubs.setdefault(m.group(0) if m else h["ref"], h)
    hub_text = (f"; {len(hubs)} company(ies) met have an office that fifty or more companies share, a hub that joins nothing: "
                + "; ".join(_name(h) for h in list(hubs.values())[:EXAMPLES])) if hubs else ""
    if _company_start(report):
        s = report["subject"]
        same = [it for it in _companies(report, ("near",)) if _same_name(it)]
        every = _office_pairs(report, _failures(report, same, ("confirmed", "near")), [s])
    else:
        conf = _companies(report)
        every = _office_pairs(report, _failures(report, conf), _going(report))
    pairs = [p for p in every if p[3]]
    if pairs:
        return flag("shared-office", V, "fired", "amber",
                    f"{len(pairs)} failed and going company pair(s): the failed company's registered office before its failure is the going "
                    f"company's office now, not a hub, as the companies file states them: "
                    + " ; ".join(_side(p) for p in pairs[:EXAMPLES]) + f"; {_window(report, every)}; the office is in the office section" + hub_text,
                    citations=tuple(dict.fromkeys(r for p in pairs for r in [p[0]["company"]["ref"], p[1]["ref"], p[4]["ref"], p[5]["ref"]])),
                    sources_not_held=(OFFICE_NEIGHBOURS, LIQUIDATOR_OFFICE), scope="office")
    return flag("shared-office", V, "blocked", "amber",
                "no failed company met on the walk had, before its failure, the registered office a going one has"
                + (f" among the pairs listed ({_window(report, every)})" if every else "") + hub_text
                + f"; but {OFFICE_NEIGHBOURS} are not read, and {LIQUIDATOR_OFFICE}, so no clear is given",
                sources_not_held=(OFFICE_NEIGHBOURS, LIQUIDATOR_OFFICE), scope="office")


# ── the entity's standing and the Gazette on it ─────────────────────────────

def entity_status(report):
    if _other_start(report):
        return flag("entity-status", V, "blocked", "red", _other_start(report), scope="entity")
    if not _company_start(report):
        return flag("entity-status", V, "clear", "info", "the start is a person: how each of the person's companies stands is in the phoenix "
                    "section and the flags other-current-companies and repeat-failure", sources_held=(COMPANIES_HELD,), scope="entity")
    s = report["subject"]
    r = s["row"]
    status, kind = _status(s), r.get("entity_type") or "entity"
    nh = (LP_PARTNERS,) if "partnership" in kind.lower() else ()
    reg, removed = _date(r.get("registered_on")), _date(r.get("removed_on"))
    when = f"registered {reg.isoformat()}" if reg else "registration date not stated"
    if removed:
        when += f", removed {removed.isoformat()}"
    if _ending(s) == "insolvent":
        return flag("entity-status", V, "fired", "red", f"the companies file gives the entity the status {status!r} ({kind}; {when}): it is "
                    "itself a failed firm", citations=(s["ref"],), sources_not_held=nh + NOT_HELD_INSOLVENCY, scope="entity")
    if _ending(s) == "ended":
        return flag("entity-status", V, "fired", "red", f"the entity is no longer a registered company: status {status!r} ({kind}; {when})",
                    citations=(s["ref"],), sources_not_held=nh, scope="entity")
    if not r.get("in_latest", True):
        return flag("entity-status", V, "fired", "amber", f"the entity is not in the latest companies file; its last status was {status!r} "
                    f"({kind}; {when}); the interface check of step 5.5 would date the change", citations=(s["ref"],), sources_not_held=nh,
                    scope="entity")
    return flag("entity-status", V, "clear", "red", f"registered ({kind}; {when}) in the latest companies file",
                sources_held=("Companies register status (pub.companies)",), sources_not_held=nh, scope="entity")


def insolvency_notices(report):
    """MC-C3. Gazette insolvency notices on the company started from, or on every company the person has a row on, each with the
    person's own dates on the company beside it."""
    if _other_start(report):
        return flag("insolvency-notices", V, "blocked", "red", _other_start(report), sources_not_held=NOT_HELD_INSOLVENCY)
    if _company_start(report):
        own = [it for it in _notices(report) if _insolvency(it) and _on_subject(report, it)]
        if own:
            return flag("insolvency-notices", V, "fired", "red", f"{len(own)} Gazette insolvency notice(s) on the entity ({_counted(own, _kind)}): "
                        + "; ".join(f"{_kind(it)}, {it['dates']['text']}" for it in own[:EXAMPLES]),
                        citations=tuple(it["ref"] for it in own), sources_not_held=NOT_HELD_INSOLVENCY, scope="entity")
        if set(section(report, "gazette").get("omitted_views") or ()) & {"gazette_liquidations", "gazette_company_notices", "company_insolvencies"}:
            return flag("insolvency-notices", V, "blocked", "red", "the entity has more Gazette notices than the walk lists; an insolvency could "
                        "be among those left out", scope="entity")
        return flag("insolvency-notices", V, "clear", "red",
                    "no Gazette liquidation, receivership, administration, winding-up application, creditors' notice or deed of company "
                    "arrangement on the entity; its officers' other companies are not read (see phoenix-signature)",
                    sources_held=(GAZETTE_HELD + ", joined to the company by its number",), sources_not_held=NOT_HELD_INSOLVENCY, scope="entity")
    conf = [it for it in _notices(report) if _insolvency(it)]
    nearby = [it for it in _notices(report, ("near",)) if _insolvency(it)]
    if conf:
        bits = []
        for it in conf[:EXAMPLES]:
            roles = _role_on(report, it.get("via") or _company_of(it))
            mine = "; ".join(f"the person's row: {r['row'].get('role_type') or 'shareholder of record'}, {r['dates']['text']}" for r in roles[:1]) \
                or "the person's row on it is in the officers section"
            bits.append(f"{_name(it)}: {_kind(it)}, {it['dates']['text']}; {mine}")
        return flag("insolvency-notices", V, "fired", "red",
                    f"{len(conf)} Gazette insolvency notice(s) on {len({it.get('via') for it in conf})} company(ies) the person has a row on: "
                    + " | ".join(bits) + _short_text(report), citations=tuple(it["ref"] for it in conf), sources_not_held=NOT_HELD_INSOLVENCY,
                    scope="officer-group")
    if nearby:
        return flag("insolvency-notices", V, "fired", "amber",
                    f"{len(nearby)} Gazette insolvency notice(s) on companies reached only through a near link: a namesake's companies, "
                    f"not the person's until confirmed{_short_text(report)}", citations=tuple(it["ref"] for it in nearby),
                    sources_not_held=NOT_HELD_INSOLVENCY, scope="near")
    if _walk_short(report):
        return flag("insolvency-notices", V, "blocked", "red", "no Gazette insolvency notice on the companies the walk read, but it stopped "
                    "before reading every company the person has a row on", scope="officer-group")
    return _clear_or_past("insolvency-notices", "red", "no Gazette liquidation, receivership, administration, winding-up application, "
                          "creditors' notice or deed of company arrangement on any company the person has a row on",
                          sources_held=(GAZETTE_HELD,), sources_not_held=NOT_HELD_INSOLVENCY, scope="officer-group")


def repeat_failure(report):
    """Two or more of the person's companies failed (an insolvency status or notice), each with its date. Side by side."""
    if _company_start(report):   # the officers the walk followed (2 November 2026)
        return _of_failed(report, "repeat-failure", "red", fire="amber")
    if _other_start(report):
        return flag("repeat-failure", V, "blocked", "red", _other_start(report), scope="officer-group")
    bad = {c: f for c, f in _failures(report, _companies(report)).items() if f["kind"] == "insolvency"}
    nearby = {c: f for c, f in _failures(report, [it for it in _companies(report, ("near",)) if not _same_name(it)], ("confirmed", "near")).items()
              if f["kind"] == "insolvency" and c not in bad}
    if len(bad) >= 2:
        ordered = sorted(bad.values(), key=lambda f: (f["date"] is None, f["date"] or dt.date.min))
        return flag("repeat-failure", V, "fired", "red", f"{len(bad)} of the person's companies have an insolvency status or notice: "
                    + " | ".join(f"{_name(f['company'])} ({_how(f)})" for f in ordered[:EXAMPLES + 1]),
                    citations=tuple(dict.fromkeys(r for f in ordered for r in f["evidence"])), sources_not_held=NOT_HELD_INSOLVENCY,
                    scope="officer-group")
    if len(bad) + len(nearby) >= 2:
        return flag("repeat-failure", V, "fired", "amber", f"{len(bad)} confirmed company(ies) of the person's and {len(nearby)} reached only "
                    "through a near link have an insolvency status or notice: a namesake's companies, not the person's until confirmed: "
                    + "; ".join(f"{_name(f['company'])} ({_how(f)})" for f in list(nearby.values())[:EXAMPLES]),
                    citations=tuple(dict.fromkeys(r for f in list(bad.values()) + list(nearby.values()) for r in f["evidence"])),
                    sources_not_held=NOT_HELD_INSOLVENCY, scope="near")
    if _walk_short(report):
        return flag("repeat-failure", V, "blocked", "red", f"{len(bad)} company(ies) with an insolvency on the companies the walk read, but it "
                    "stopped before reading every company the person has a row on", scope="officer-group")
    return _clear_or_past("repeat-failure", "red", f"{'one' if bad else 'no'} company the person has a confirmed row on has an insolvency "
                          "status or notice; no repeat", sources_held=(GAZETTE_HELD, "Companies register status (pub.companies)"),
                          sources_not_held=NOT_HELD_INSOLVENCY, scope="officer-group")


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


def other_current_companies(report):
    """The person's going companies and their states, each with its start: the firms a failed one's people now run."""
    if _company_start(report):   # the officers the walk followed (2 November 2026)
        return _of_roles(report, "other-current-companies", "amber")
    if _other_start(report):
        return flag("other-current-companies", V, "blocked", "amber", _other_start(report), scope="officer-group")
    conf = _companies(report)
    going = _going(report)
    if conf:
        by = _counted(conf, lambda it: {"going": "registered", "insolvent": "in an insolvency", "ended": "removed or ended"}[_ending(it)])
        return flag("other-current-companies", V, "fired", "info", f"the person has a confirmed row on {len(conf)} company(ies) ({by}); the going "
                    f"ones, newest first: " + "; ".join(f"{_name(it)} (registered {_iso(_date(it['row'].get('registered_on')))})"
                                                        for it in sorted(going, key=lambda x: str(x['row'].get('registered_on') or ''),
                                                                         reverse=True)[:EXAMPLES]) + _short_text(report),
                    citations=tuple(it["ref"] for it in conf), scope="officer-group")
    if _walk_short(report):
        return flag("other-current-companies", V, "blocked", "amber", "the walk stopped before reading every company the person has a row on",
                    scope="officer-group")
    return _clear_or_past("other-current-companies", "amber", "the person has no confirmed company row", sources_held=(COMPANIES_HELD,),
                          scope="officer-group")


def _current(it) -> bool:
    return bool(it["row"].get("in_latest")) and not it["row"].get("ended_on")


def officers_of_record(report):
    if _other_start(report):
        return flag("officers-of-record", V, "blocked", "info", _other_start(report), scope="entity")
    if not _company_start(report):
        return flag("officers-of-record", V, "clear", "info", "the start is a person: its own roles are listed in the officers section",
                    sources_held=(COMPANIES_HELD,), scope="entity")
    r = report["subject"]["row"]
    if "partnership" in (r.get("entity_type") or "").lower():
        return _general_partners(report, "officers-of-record", "amber")
    sec = [it for it in section(report, "officers")["items"] if it.get("via") == report["subject"]["ref"]]
    dirs = [it for it in sec if it["view"] == "directors"]
    holders = [it for it in sec if it["view"] == "shareholders"]
    now = [it for it in dirs if _current(it)]
    omitted = section(report, "officers").get("omitted") or 0
    tail = f"; {omitted:,} row(s) past the walk's limit, not listed" if omitted else ""
    text = (f"{len(now)} current director(s) and {len(dirs) - len(now)} past or not in the latest file; {len(holders)} holder(s) of record"
            f"{tail}; start a report from each director to read the companies they sit on")
    reg = [it for it in items(report, ("company_lookup_roles",), ("confirmed",))
           if it.get("via") == report["subject"]["ref"] and not it.get("suppressed")]
    if reg:   # the business-number register's roles no monthly file holds (read since 1 November 2026): listed, never a clear's evidence
        ended = sum(1 for it in reg if (it.get("row") or {}).get("ended_on"))
        text += (f"; the business-number register states {len(reg)} role(s) no monthly file holds, {len(reg) - ended} with no end "
                 f"date and {ended} ended, each listed with the register's dates")
    going = GOING_STATUS.match(_status(report["subject"])) and r.get("in_latest", True)
    if not now and not omitted and going:
        return flag("officers-of-record", V, "fired", "amber", f"the companies file names no current director of the entity: {text}",
                    citations=tuple(it["ref"] for it in dirs) or (report["subject"]["ref"],), scope="entity")
    return flag("officers-of-record", V, "clear", "info", text, sources_held=(COMPANIES_HELD,), scope="entity")


def young_entity(report):
    """Registered under 24 months: the shape a firm set up in a failed one's place takes. Amber on the entity, info on the person's
    companies (the phoenix signature is where a young one meets a failure)."""
    as_of = _as_of(report)
    if _other_start(report):
        return flag("young-entity", V, "blocked", "info", _other_start(report))
    pool = [report["subject"]] if _company_start(report) else _going(report)
    young = [(it, _date(it["row"].get("registered_on"))) for it in pool]
    young = [(it, reg) for it, reg in young if reg and (as_of - reg).days < YOUNG_DAYS]
    if young:
        who = "the entity was" if _company_start(report) else f"{len(young)} going company(ies) the person has a confirmed row on were"
        return flag("young-entity", V, "fired", "amber" if _company_start(report) else "info",
                    f"{who} registered under 24 months before {as_of.isoformat()}: "
                    + "; ".join(f"{_name(it)} (registered {reg.isoformat()})" for it, reg in young[:EXAMPLES]),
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


# ── its people ──────────────────────────────────────────────────────────────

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
    one of its directors."""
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


def practitioner_repeat(report):
    """The old entity-0.1 rule: one insolvency practitioner across several of a group's failed companies. A liquidation notice
    carries a count of its liquidators and their rows name the notice, not the company, so the walk cannot set them side by side."""
    return flag("practitioner-repeat", V, "blocked", "amber",
                "whether one liquidator recurs across the failed companies cannot be read: a Gazette liquidation notice publishes a count of "
                "its liquidators, and a liquidator's row names its notice, not its company, which the walk does not reach from a company; "
                "this check cannot run", sources_not_held=LIQUIDATOR_COMPANY, scope="officer-group")


def _charity_unread(report):
    """Why a charity officer row under the subject's name could not have been seen, or None: the template reads
    pub.charity_officers, the walk did not skip it, the subject's row is one the walk looks the name up from, and no row of that
    name was left past the walk's limit."""
    reads = {r["view"] for r in (report.get("template") or {}).get("reads", [])}
    if report.get("template") and "charity_officers" not in reads:
        return "the template does not read pub.charity_officers"
    if "charity_officers" in ((report.get("walk") or {}).get("skipped") or ()):
        return "pub.charity_officers is not published where this report was built"
    s = report["subject"]
    if s.get("suppressed") or s["view"] not in NAME_LOOKED_UP:
        return (f"a charity officer row is looked for under the name a {', '.join(sorted(NAME_LOOKED_UP))} row carries; the report "
                f"starts from pub.{s['view']}, so no name was looked for")
    left = sum(x.get("omitted", 0) for x in report["sections"] if "charity_officers" in (x.get("omitted_views") or ()))
    if left:
        return f"the walk left {left:,} charity officer row(s) of the same name past its limit"
    return None


def _charity_roles(report) -> list:
    """The charity officer rows that are the subject's: joined by a person rule (confirmed on a full name or a shared associate, near
    on a name alone) or matched by name (rule same-name, near). A row reached through a charity is another person's on that
    charity, and one reached through an officer is the officer's: neither is the subject's. A suppressed name is never counted."""
    return [it for it in items(report, ("charity_officers",)) if not it.get("suppressed") and not it.get("through")
            and not re.fullmatch(r"charities:charities/CC\d+", str(it.get("via") or ""))]


def _company_charities(report) -> list:
    """Started from a company, its charity by business number (confirmed, rule official-number), with the officer rows on it."""
    if not _company_start(report):
        return []
    out = []
    for c in items(report, ("charities",), ("confirmed",)):
        officers = [it for it in items(report, ("charity_officers",), ("confirmed",)) if it.get("via") == c["ref"]]
        out.append((c, officers))
    return out


def society_roles(report):
    if _company_start(report):   # the officers the walk followed (2 November 2026)
        return _of_charity(report, "society-roles", "info")
    # the officers of a society the report starts from are that society's, not the subject's roles
    conf = [it for it in items(report, ("society_officers",), ("confirmed",)) if it.get("via") != report["subject"]["ref"]]
    by_name, own = _charity_roles(report), _company_charities(report)
    if conf or by_name or own:
        bits = [f"officer of {len({it.get('via') or _company_of(it) for it in conf})} incorporated society(ies): "
                + "; ".join(f"{it['statement']} ({it['dates']['text']})" for it in conf[:EXAMPLES])] if conf else []
        joined, by_name = [it for it in by_name if it["grade"] == "confirmed"], [it for it in by_name if it["grade"] != "confirmed"]
        bits += [f"{len(joined)} charity officer row(s) confirmed to the person by the link rules: "
                 + "; ".join(f"{it['statement']} ({it['dates']['text']})" for it in joined[:EXAMPLES])] if joined else []
        bits += [f"{len(by_name)} charity officer row(s) carry the person's name, near: {CHARITY_BY_NAME}: "
                 + "; ".join(f"{it['statement']} ({it['dates']['text']})" for it in by_name[:EXAMPLES])] if by_name else []
        bits += [f"the company's charity by its business number: {c['statement']} ({c['dates']['text']}), {len(o)} officer row(s) on it"
                 for c, o in own[:EXAMPLES]]
        return flag("society-roles", V, "fired", "info", " | ".join(bits),
                    citations=tuple(dict.fromkeys([it["ref"] for it in conf + joined + by_name] + [c["ref"] for c, _ in own])),
                    scope="subject" if conf or joined or own else "near")
    if _other_start(report):
        return flag("society-roles", V, "blocked", "info", _other_start(report))
    why = _charity_unread(report)
    if why:
        return flag("society-roles", V, "blocked", "info", f"no incorporated society officer role is confirmed to the person, but {why}, "
                    "so no clear is given")
    return flag("society-roles", V, "clear", "info", "no incorporated society officer role confirmed to the person, and no charity "
                "officer row carries the person's name", sources_held=("Incorporated Societies Register officers (pub.society_officers)", CHARITY_HELD))


# ── the report's own reach ──────────────────────────────────────────────────

def namesake_exposure(report):
    names = list(section(report, "identity")["items"])
    nearby_elsewhere = [it for s in report["sections"] if s["name"] not in ("identity", "people") for it in s["items"] if it["grade"] == "near"]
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
        return flag("subject-hub", V, "fired", "amber", f"the start is itself a hub ({', '.join(kinds)}): {mine[0]['text']}; a failure beside a "
                    "going company among its many is shown and never raised red", citations=tuple(sorted({h["ref"] for h in mine})))
    return flag("subject-hub", V, "clear", "info", "the start is not a professional director, a nominee or the Crown on the rows held",
                sources_held=("pub.directors", "pub.groups"))


def past_roles(report):
    if HISTORY:
        return flag("past-roles", V, "clear", "info", "past roles and holdings are published with their filed end dates", sources_held=(COMPANIES_HELD,))
    left = [it for it in all_items(report).values() if it["view"] in ("directors", "shareholders") and it["grade"] == "confirmed"
            and not it["row"].get("in_latest", True)]
    seen = f"; {len(left)} of the rows listed left the file since July 2026 and carry no end date" if left else ""
    whose = "the entity's past officers and holders" if _company_start(report) else "the person's past directorships and holdings"
    return flag("past-roles", V, "blocked", "amber", f"{whose} are not held: {PAST_NOT_HELD}{seen}; a phoenix whose people left the failed "
                "company before it failed, or were struck off with it, cannot be seen here", sources_not_held=("past directorships and "
                                                                                                             "shareholdings with their end dates",))


def change_history(report):
    return flag("change-history", V, "blocked", "amber",
                "a company's earlier names, trading names, directors and offices are in the companies change history, which is not held before "
                "16 August 2026 and is held but not published since: a firm that failed under one name and trades under another, or whose "
                "office moved, cannot be seen by its history; this check cannot run", sources_not_held=(CHANGE_HISTORY,))


# ── what is not held ────────────────────────────────────────────────────────

def building_practitioners(report):
    """The Building Practitioners Board's decisions, read since 1 November 2026 (pub.building_practitioner_decisions, the Board's
    three-year window); the licence register itself is not held, so whether the people hold a licence is never cleared."""
    rows = [it for it in items(report, ("building_practitioner_decisions",)) if not it.get("suppressed")]
    upheld = [it for it in rows if (it.get("row") or {}).get("upheld") is True]
    other = len(rows) - len(upheld)
    held = ("the Building Practitioners Board's decisions for three years from each (pub.building_practitioner_decisions)",)
    tail = f"; {other} decision(s) under the name were not upheld" if other else ""
    conf = [it for it in upheld if it["grade"] == "confirmed"]
    if conf:
        shown = "; ".join(f"{it['statement']} ({it['dates']['text']})" for it in conf[:3])
        return flag("building-practitioners", V, "fired", "amber", f"{len(conf)} upheld Board decision(s) against a person the rules confirm "
                    f"is the subject: {shown}{tail}; a decision states the Board's finding, never a cause", citations=tuple(it["ref"] for it in conf),
                    sources_held=held, sources_not_held=BUILDING)
    if upheld:
        off = sum(1 for it in upheld if it.get("through"))   # reached by an officer's name: the officer's namesake (2 November 2026)
        who = "the subject" if not off else (f"an officer the walk followed ({off}), never the entity" if off == len(upheld)
                                             else f"the subject or an officer the walk followed ({off} through an officer)")
        return flag("building-practitioners", V, "fired", "info", f"{len(upheld)} upheld Board decision(s) against a practitioner who shares a "
                    f"name with {who}: {'; '.join(it['statement'] for it in upheld[:3])}{tail}; nothing in a namesake's decision is the "
                    "subject's until the licence number is checked", citations=tuple(it["ref"] for it in upheld), sources_held=held,
                    sources_not_held=BUILDING)
    return flag("building-practitioners", V, "blocked", "amber", f"no upheld Board decision in the three years the Board publishes names "
                f"the subject or a namesake{tail}; but whether the people hold a building practitioner's licence, and of which class, is in "
                "the licensed building practitioners register, which is not held, so no clear is given", sources_held=held, sources_not_held=BUILDING)


def insolvency_register(report):
    return flag("insolvency-register", V, "blocked", "red",
                "the Official Assignee's Insolvency Register (a bankruptcy's discharge, a no-asset procedure, a summary instalment order, and the "
                "removals it records daily) is not held; the Gazette's own notices are read above; this check cannot run",
                sources_not_held=(INSOLVENCY_REGISTER,))




def employment_determinations(report):
    return _tribunal(report, ("NZERA", "NZEmpC"), "employment-determinations", "amber", "the Employment Relations Authority and the "
                     "Employment Court", "a firm that left its workers unpaid (unpaid wages and holiday pay, arrears orders, penalties)", ())


def securities_register(report):
    return flag("securities-register", V, "blocked", "info",
                "who has registered security over the firm's assets, and when, is in the Personal Property Securities Register, which is not "
                "held; this check cannot run", sources_not_held=(SECURITIES,))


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


def phoenix_signature(report):
    """phoenix-signature, with a namesake's past role at a failed company as an amber warning (option b, 2 November 2026)."""
    return _with_past_failures(_phoenix_signature_own(report), report)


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


# ── government contracts awarded, as GETS publishes them (into the report 2 November 2026) ──────────────────────────

CONTRACTS_HELD = ("government contract award notices as GETS publishes them, 2014 on (pub.award_notices, pub.award_suppliers)",)
CONTRACTS_NOT_HELD = ("contracts awarded without a GETS award notice: under the thresholds, direct awards, and most councils' and "
                      "private clients' contracts",)


def public_contracts(report):
    """Award notices naming the subject, or a person the rules confirm is the subject, as a supplier: info, with the count, the newest
    and the agencies; a namesake's: info, said for what it is; none: clear as GETS publishes them. A track record, never a finding."""
    conf = [it for it in items(report, ("award_suppliers",), ("confirmed",)) if not it.get("suppressed")]
    near = [it for it in items(report, ("award_suppliers",), ("near",)) if not it.get("suppressed")]
    if conf:
        conf.sort(key=lambda it: str((it.get("row") or {}).get("awarded_on") or ""), reverse=True)
        agencies = sorted({(it.get("row") or {}).get("posting_agency") for it in conf} - {None, ""})
        return flag("public-contracts", V, "fired", "info", f"{len(conf)} government contract award notice(s) name the subject as a "
                    f"supplier, from {len(agencies)} agency(ies); newest: " + "; ".join(f"{it['statement']} ({it['dates']['text']})" for it in conf[:3])
                    + "; a notice's value is the whole award's", citations=tuple(it["ref"] for it in conf),
                    sources_held=CONTRACTS_HELD, sources_not_held=CONTRACTS_NOT_HELD)
    if near:
        return flag("public-contracts", V, "fired", "info", f"{len(near)} government contract award notice(s) name a supplier the rules "
                    f"do not confirm is the subject: {'; '.join(it['statement'] for it in near[:3])}; nothing in a namesake's is the subject's",
                    citations=tuple(it["ref"] for it in near), sources_held=CONTRACTS_HELD, sources_not_held=CONTRACTS_NOT_HELD)
    return flag("public-contracts", V, "clear", "info", "no government contract award notice, as GETS publishes them, names the subject "
                "as a supplier", sources_held=CONTRACTS_HELD, sources_not_held=CONTRACTS_NOT_HELD)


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


RULES = (phoenix_signature, same_name_failed, shared_office, entity_status, insolvency_notices, repeat_failure, register_events,
         other_current_companies, officers_of_record, young_entity, prohibition, bankruptcy, practitioner_roles, practitioner_repeat,
         society_roles, namesake_exposure, walk_coverage, subject_hub, past_roles, change_history, building_practitioners,
         insolvency_register, court_judgments, employment_determinations, securities_register, mortgagee_possession, public_contracts)
