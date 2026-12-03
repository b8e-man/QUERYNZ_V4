"""The lane's check against the world outside it (contract: the lane).

The Gazette counts its own notices twice, and both counts are printed in the
notices themselves:

  numbering   every notice number is <year>-<section><n>, one sequence a year
              across every section, so the highest number held for a closed
              year is the Gazette's own count of notices that year (a floor:
              a number never captured cannot raise it)
  celebrants  the Registrar-General's lists are titled "Marriage Celebrants
              for <year> Notice No. <n>" and "Civil Union Celebrants for
              <year> Notice No. <n>": the highest <n> is the Gazette's own
              count of celebrant notices in that series and year

Against the second, the lane's rows: every numbered celebrant notice held
must be recognised as a celebrant list (format `gazette-celebrant-list`).
A held notice the lane did not recognise fails the check, and so does a
lane with no celebrant lists, or a year whose notices the lane holds and
does not publish. The gaps (numbers the Gazette printed and the old estate
never captured) are reported, never failed: they are the capture's limit,
not the reading's.

The prohibitions are checked on the Gazette's own words twice: every held
notice the Gazette titles "Notice Prohibiting Person…" must be read as a
prohibition, and every notice a revocation, substitution or variation names
by its number must be held and read as one (its rows then carry what
superseded them).

The liquidations are checked against the Companies Office register (the
companies lane's `pub.companies`, joined at load by register.py): a share
of the company rows the register holds, and of the printed company numbers
whose register name agrees, below its floor fails, and so does a load that
did not join the register at all. The rows the register does not hold are
catch-log lines and are counted here, never failed one by one: the
register's own gaps (a company renamed after its liquidation, a name it
never held) are not the reading's.

Every text the lane publishes, every title and every other text column,
is searched for a street address or a property reference (cut.find, the
detector the load cuts by): one found fails the check, named by its notice,
never printed (hard limit 15).

The old lane's gate recorded a failure and still exited 0. This one exits 1.

    carried(values)     {table.column: [notices]} for the published texts that name a property, from
                        [(table, column, notice, value)]
    figures(rows, acted, marked, joined)  the counts from [(notice, title, format)],
                        [(notice, supersedes)], the notices whose rows say what superseded them,
                        and {register_match: rows} over the liquidation rows
    failed(f)           the reasons the check fails, empty when it passes
    python -m registers.gazette.check [--schema gazette | scratch_<session>] [--database querynz_v4]

Read-only.
"""
import hashlib
import os
import re
import sys
from collections import defaultdict

from registers.gazette import appointments, cut, dissolutions, notices, offices, possessions
from registers.gazette import register as R
from registers.gazette.read import NOT_READ, SUPPRESSED

CELEBRANT = "gazette-celebrant-list"
PROHIBITION = "gazette-director-prohibition"
LIQUIDATION = "gazette-liquidator-appointment"
PROHIBITION_TITLE = re.compile(r"^\s*Notice\s+Prohibiting\s+(?:a\s+)?Persons?\b", re.I)
SERIES = re.compile(r"^\s*(Marriage|Civil Union) Celebrants? for (\d{4})\s+Notice No\.?\s*(\d+)", re.I)
CLOSED_FROM, CLOSED_TO = 2000, 2025
#: measured 20 October 2026 on every row: 98.1% joined, 98.8% of held printed numbers agreeing by name
JOINED_FLOOR, NUMBER_FLOOR = 0.97, 0.98
#: the company-notice profiles: the Gazette's section, the profile every notice in it must be taken by, and the
#: floor of its company rows the register must hold (measured 20 October 2026: removals 96.7%, applications 96.0%,
#: receiverships 90.9%: a company sold out of receivership is often renamed, and the register holds the latest name)
#: the Registrar's other ot notices (gazette-5), measured 20 October 2026 on every notice: see the merge request
#: rectifications 2,869 of 2,877 rows joined (99.7%), 85.1% of printed numbers agreeing by name (renamed since, or a
#: bracket the register prints and the notice does not); amalgamations 73.1% (269 of the 1,000 rows unjoined, 210 of them
#: from 2000-2009: companies amalgamated away under names the register no longer holds); transfers out 95.8%; deeds 89.7%
RECT_FLOOR, AMAL_FLOOR, TRANSFER_FLOOR, DEED_FLOOR = 0.97, 0.70, 0.92, 0.85
COMPANY = {"removal": ("ds", "gazette-removal-notice", 0.95),
           "winding-up application": ("aw", "gazette-winding-up-application", 0.95),
           "receivership": ("ar", "gazette-receivership", 0.88),
           "notice to creditors": ("md", "gazette-creditors-notice", 0.90),          # measured 93.8%
           "administration": ("aa", "gazette-administration", 0.88),                # measured 91.9%
           "overseas company": ("cb", "gazette-overseas-company-ceasing", 0.92),    # measured 95.4% (gazette-4)
           "restoration": ("ot", "gazette-restoration-notice", 0.90),               # measured 93.1% (gazette-4)
           "dissolution": (("is", "ct"), "gazette-society-dissolution", 0.95),     # measured 98.7% (gazette-4)
           "rectification": ("ot", "gazette-register-rectification", RECT_FLOOR),
           "amalgamation": ("ot", "gazette-amalgamation-proposal", AMAL_FLOOR),
           "transfer out": ("ot", "gazette-transfer-out", TRANSFER_FLOOR),
           "deed of company arrangement": ("ot", "gazette-deed-of-company-arrangement", DEED_FLOOR)}
#: a section that holds other notices too: only those its title marks must be taken by the profile (ot holds
#: prohibitions, amalgamations and rectifications beside its restorations; is and ct, directions on surplus assets and
#: schemes beside their dissolutions)
#: where most rows print the register's own number, the share of those numbers whose name agrees: a join by number stays
#: right while the reader cuts names wrong (measured 20 October 2026: dissolutions 90.2%; lesson
#: a-join-by-number-hides-a-broken-name-read-the-agreement-share)
COMPANY_NUMBER_FLOOR = {"dissolution": 0.85, "rectification": 0.80}
TITLED = {"restoration": re.compile(r"\brestor", re.I).search, "dissolution": dissolutions.titled,
          "rectification": lambda t: bool(re.search(r"\bcorrect\s+(?:the\s+)?(?:New\s+Zealand\s+)?register|\brectif", t, re.I))
                                     and not re.search(r"\brestor", t, re.I),         # a restoration that corrects too is a restoration
          "amalgamation": re.compile(r"\bamalgamat", re.I).search,
          "transfer out": re.compile(r"\btransfer\w*\s+(?:of\s+)?(?:registration|incorporation)|other\s+jurisdiction", re.I).search,
          "deed of company arrangement": re.compile(r"deed\s+of\s+company\s+arrangement", re.I).search}
#: every notice in section ba is taken by one of these
BANKRUPTCY = ("gazette-bankruptcy-list", "gazette-no-asset-procedure-list", "gazette-bankruptcy-notice")
APPOINTMENT = "gazette-public-appointment"
#: an appointee styled "The Honourable", not a judge, in a notice from MEMBERS_FROM on, should be a Member of Parliament
#: (the house lane's pub.members) by surname: measured 20 October 2026 at 93% (125 of 134; by full name 101)
MEMBERS_FROM, MEMBERS_FLOOR = "2021", 0.85
#: a mortgagee's entry into possession (gn): every notice so titled taken by the profile; of those taken, the share
#: whose lender is named, whose day of entry is read, and of the lenders that are companies the share the register holds
#: (measured 20 October 2026 on every notice: 2,902 of 3,005 named, 96.6%; 2,952 days, 98.2%; 2,449 of 2,866
#: companies joined, 85.4%: lenders' custodian companies renamed or removed since, and building societies, which the
#: companies register does not hold)
POSSESSION = possessions.PROFILE
POSSESSION_NAMED_FLOOR, POSSESSION_DAY_FLOOR, POSSESSION_JOINED_FLOOR = 0.95, 0.95, 0.82
#: a printed celebrant table's person should be named by a delimited list too: measured 20 October 2026 at 79.7%
TABLE_FLOOR = 0.70
#: The ratchets (3 December 2026, Arthur: "we dont want to be a sieve ... durable and permanent"; plan
#: docs/research/gazette-plan-2026-12-03.md). Each section's share of notices a profile recognises, measured that day on
#: every published notice, less one point: a reader change or a capture that loses what is read today fails, and a new
#: reader raises the floor in the commit that adds it. A section with no floor here is read by no profile yet. Every
#: notice held for the closed years, measured that day: a notice once held is never lost (a re-capture that drops one
#: fails); the backfill only raises it. A notice in a section the lane has no family for fails: the Gazette has begun a
#: kind of notice no reader knows.
SECTION_FLOOR = {"aa": 1.0, "al": 1.0, "ar": 1.0, "aw": 1.0, "ba": 1.0, "cb": 1.0, "ds": 1.0, "md": 1.0,
                 "ot": 0.916, "is": 0.891, "gn": 0.801, "ct": 0.690, "go": 0.255, "ps": 0.492, "vr": 0.448,
                 "au": 0.001, "ln": 0.0}
CLOSED_HELD_FLOOR = 201_538     # distinct numbers: 11 numbers are held twice, under two sections
#: D2 (3 December 2026): every title form (notices.title_form, by section) a not-read notice carried when the list was
#: written, as a short hash so no title's words sit in the repository. A not-read notice whose form is not on it is a
#: new kind of notice: counted and named by number in the figures and the check's report, never a failure (a new kind
#: is news, not a fault). `python -m registers.gazette.check --known-forms` rewrites the list after a reader takes a kind.
KNOWN_FORMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "title_forms.txt")


def form_key(notice: str, title: str) -> str:
    code = (notices.number(notice) or (0, ""))[1]
    return hashlib.sha256(f"{code} {notices.title_form(title)}".encode()).hexdigest()[:16]


def known_forms(path: str = None) -> set:
    try:
        with open(path or KNOWN_FORMS, encoding="utf-8") as f:
            return {l.strip() for l in f if l.strip() and not l.startswith("#")}
    except OSError:
        return set()


def new_forms(rows, known=None) -> dict:
    """rows: [(notice, title, format)]. The not-read notices whose form is not known: {section: [notice numbers]}."""
    known = known_forms() if known is None else known
    out = defaultdict(list)
    for n, t, f in rows:
        if f == NOT_READ and form_key(n, t) not in known:
            out[(notices.number(n) or (0, "?"))[1]].append(n)
    return {k: sorted(v) for k, v in sorted(out.items())}


def write_known_forms(rows, path: str = None) -> int:
    keys = sorted({form_key(n, t) for n, t, f in rows if f == NOT_READ})
    with open(path or KNOWN_FORMS, "w", encoding="utf-8") as f:
        f.write("# the Gazette's not-read title forms (registers/gazette/check.py KNOWN_FORMS): a short hash a line\n")
        f.write("\n".join(keys) + "\n")
    return len(keys)


def codes(code) -> tuple:
    """A profile's sections: one code, or several."""
    return (code,) if isinstance(code, str) else tuple(code)


def _register(joined: dict) -> dict:
    total = sum(joined.values())
    numbered = joined.get(R.NUMBER, 0) + joined.get(R.NUMBER_NAME_DIFFERS, 0)
    return {"rows": total, "by": dict(joined), "not_joined": joined.get(None, 0),
            "joined": sum(v for k, v in joined.items() if k and k not in R.UNMATCHED),
            "numbered": numbered, "number_agrees": joined.get(R.NUMBER, 0)}


def _register_fails(what: str, r: dict, floor: float, number_floor: float = None) -> list:
    if r["not_joined"] or not r["rows"]:
        return [f"{r['not_joined']:,} {what} rows were never joined to the companies register (not in the database at load)"]
    why = []
    if r["joined"] < floor * r["rows"]:
        why.append(f"the companies register holds {r['joined']:,} of {r['rows']:,} {what} companies, below {floor:.0%}")
    if number_floor and r["numbered"] and r["number_agrees"] < number_floor * r["numbered"]:
        why.append(f"{r['number_agrees']:,} of {r['numbered']:,} printed company numbers carry the register's name, below {number_floor:.0%}")
    return why


def _words(s: str) -> list:
    return re.sub(r"[^a-z ]", "", (s or "").lower().replace("-", " ")).split()


def members_check(appointees, members) -> dict:
    """appointees: [(notice, name, role)]; members: [name] from pub.members ("Surname, Given" or natural order)."""
    surnames = set()
    for m in members:
        if "," in (m or ""):
            sur, given = m.split(",", 1)
            m = f"{given} {sur}"
        w = _words(m)
        if len(w) >= 2:
            surnames.add(w[-1])
    seen = held = 0
    for notice, name, role in appointees:
        if notice[:4] < MEMBERS_FROM or not re.match(r"(?:The\s+)?(?:Right\s+)?Hon", name or "") \
                or re.search(r"Judge|Justice|Court", f"{name} {role or ''}"):
            continue
        w = _words(re.sub(r"\s*\([^)]*\)", "", re.sub(r"^(?:(?:The|Right|Honourable|Hon\.?|Dr|Sir|Dame)\s+)+", "", name)))
        if len(w) >= 2:
            seen += 1
            held += w[-1] in surnames
    return {"honourable": seen, "members": held, "members_known": len(surnames)}


#: a reserve notice, by its title: a body appointed to control and manage a reserve (the profile reads the text to be sure)
RESERVE_TITLE = re.compile(r"appoint\w*.*control\s+and\s+manage|control\s+and\s+manage.*appoint", re.I)


def office_figures(rows) -> dict:
    """rows: [(notice, title, format)]. Every notice whose title puts it in an office family (offices.py) taken by that
    family's profile, read or set aside with its reason; a reserve notice so titled taken by the reserve profile."""
    out = {}
    for n, t, f in rows:
        code = (notices.number(n) or (0, ""))[1]
        fam = offices.family(code, t or "", "")
        if fam is None and code == "ln" and RESERVE_TITLE.search(t or ""):
            fam = offices.RESERVE
        if fam is None or appointments.recognise(code, t or "", ""):
            continue
        e = out.setdefault(fam, {"titled": 0, "taken": 0, "not_read": []})
        e["titled"] += 1
        if f == fam:
            e["taken"] += 1
        else:
            e["not_read"].append(n)
    return out


def possession_figures(rows, taken) -> dict:
    """rows: [(notice, title, format)]; taken: [(mortgagee_kind, mortgagee_register_match, entered, mortgagor_kind,
    mortgagor shown)] over the published possession rows."""
    gn = [(n, t, f) for n, t, f in rows if (notices.number(n) or (0, ""))[1] == possessions.CODE
          and possessions._TITLE.search(t or "") and not possessions._UNCLAIMED.search(t or "")
          and not possessions._APPOINTMENT.match(t or "")]
    companies = [m for k, m, e, b, s in taken if k == "company"]
    return {"titled": len(gn), "not_read": sorted(n for n, t, f in gn if f != POSSESSION),
            "titles_with_digits": sorted(n for n, t, f in rows if f == POSSESSION and re.search(r"\d", t or "")),
            "rows": len(taken), "named": sum(1 for k, *_ in taken if k != "not read"),
            "entered": sum(1 for k, m, e, b, s in taken if e), "companies": len(companies),
            "joined": sum(1 for m in companies if m and m not in R.UNMATCHED),
            "never_joined": sum(1 for m in companies if m is None),
            "person_shown": sum(1 for k, m, e, b, s in taken if b == "person" and s)}


def carried(values) -> dict:
    """values: [(table, column, notice, text)] over every published text column; the notices whose text there names a
    street address or a property reference, by table and column."""
    out = defaultdict(list)
    for t, col, notice, v in values:
        if v and cut.find(v):
            out[f"{t}.{col}"].append(notice)
    return {k: sorted(set(v)) for k, v in sorted(out.items())}


def figures(rows, acted=(), marked=(), joined=None, company_joined=None, annulled_shown=0, appointees=None, members=None,
            tables=None, taken=None, texts=None) -> dict:
    """rows: [(notice, title, format)] from the lane's published notices;
    acted: [(notice, supersedes)] for the notices that act on others; marked:
    the notices whose prohibition rows carry what superseded them."""
    by_year = defaultdict(set)
    series = defaultdict(dict)                      # (series, year) → {printed number: (notice, format)}
    for notice, title, fmt in rows:
        num = notices.number(notice)
        if num:
            by_year[num[0]].add(num[2])
        m = SERIES.match(title or "")
        if m:
            series[(m.group(1).title(), int(m.group(2)))][int(m.group(3))] = (notice, fmt)
    numbering = {y: (max(ns), len(ns)) for y, ns in sorted(by_year.items())}
    sections = defaultdict(lambda: [0, 0])          # code → [held, recognised by a profile]
    for notice, title, fmt in rows:
        num = notices.number(notice)
        if num:
            sections[num[1]][0] += 1
            sections[num[1]][1] += fmt != NOT_READ
    cel = {}
    for k, held in sorted(series.items()):
        cel[k] = {"printed": max(held), "held": len(held),
                  "recognised": sum(1 for n, f in held.values() if f == CELEBRANT),
                  "not_recognised": sorted(n for n, f in held.values() if f != CELEBRANT)}
    fmt = {n: f for n, t, f in rows}
    # a notice the Gazette suppresses is kept whole in gazette_private.suppressed_notices with its row flagged
    # `suppressed` (ruling 142): it is taken, by that flag, and no profile reads it (4 November 2026: two `ba` notices
    # held the load red as "not taken by a bankruptcy profile")
    rows = [r for r in rows if r[2] != SUPPRESSED]
    titled = sorted(n for n, t, f in rows if PROHIBITION_TITLE.match(t or ""))
    named = {}
    for n, supersedes in acted:
        for t in (supersedes or "").split(", "):
            if t:
                named[t] = (n, fmt.get(t))
    pro = {"titled": len(titled), "titled_not_read": [n for n in titled if fmt[n] != PROHIBITION],
           "read": sum(1 for f in fmt.values() if f == PROHIBITION), "named": named,
           "named_not_held_or_read": sorted(t for t, (n, f) in named.items() if f != PROHIBITION),
           "named_not_marked": sorted(t for t in named if t not in set(marked))}
    al = [(n, f) for n, t, f in rows if (notices.number(n) or (0, ""))[1] == "al"]
    liq = {"filed": len(al), "not_read": sorted(n for n, f in al if f != LIQUIDATION)}
    if joined is not None:
        liq["register"] = _register(joined)
    company = {}
    for kind, (code, profile, floor) in COMPANY.items():
        filed = [(n, f) for n, t, f in rows if (notices.number(n) or (0, ""))[1] in codes(code)
                 and (kind not in TITLED or TITLED[kind](t or ""))]
        company[kind] = {"code": "/".join(codes(code)), "filed": len(filed), "not_read": sorted(n for n, f in filed if f not in (profile, CELEBRANT))}
        if company_joined is not None:
            company[kind]["register"] = _register(company_joined.get(kind, {}))
    ba = [(n, f) for n, t, f in rows if (notices.number(n) or (0, ""))[1] == "ba"]
    bank = {"filed": len(ba), "by": {p: sum(1 for n, f in ba if f == p) for p in BANKRUPTCY},
            "not_read": sorted(n for n, f in ba if f not in BANKRUPTCY), "annulled_shown": annulled_shown}
    titled = [(n, f) for n, t, f in rows if (notices.number(n) or (0, ""))[1] in ("go", "vr", "au", "ps", "gn")
              and re.match(r"^\s*(?:Corrigendum\W*)?(?:Notice\s+of\s+)?(?:Re-?)?Appointments?\b", t or "", re.I)]
    app = {"titled": len(titled), "not_read": sorted(n for n, f in titled if f not in (APPOINTMENT, CELEBRANT)),
           "read": sum(1 for n, f in titled if f == APPOINTMENT)}
    if appointees is not None and members is not None:
        app["members"] = members_check(appointees, members)
    out = {"numbering": numbering, "sections": {k: tuple(v) for k, v in sorted(sections.items())}, "celebrants": cel, "prohibitions": pro, "liquidations": liq, "company": company,
           "bankruptcies": bank, "appointments": app, "offices": office_figures(rows), "new_forms": new_forms(rows)}
    if taken is not None:
        out["possessions"] = possession_figures(rows, taken)
    if tables is not None:
        out["tables"] = dict(tables)                    # {"rows": n, "named_elsewhere": n}
    if texts is not None:
        out["carried"] = carried(texts)
        out["published texts"] = len(texts)
    return out


def failed(f: dict) -> list:
    why = []
    if not f["celebrants"]:
        why.append("no numbered celebrant notice is published: the lane read nothing it can be checked on")
    for (s, y), c in f["celebrants"].items():
        for n in c["not_recognised"]:
            why.append(f"{s} celebrants {y}: notice {n} is held and the lane did not read it as a celebrant list")
    p = f.get("prohibitions")
    if p is not None:
        if not p["read"]:
            why.append("no prohibition notice is read")
        for n in p["titled_not_read"]:
            why.append(f"{n}: titled a prohibition by the Gazette and not read as one")
        for t in p["named_not_held_or_read"]:
            why.append(f"{t}: named by {p['named'][t][0]} as the notice it acts on, and not held or not read")
        for t in p["named_not_marked"]:
            why.append(f"{t}: acted on by {p['named'][t][0]}, and its rows do not say so")
    q = f.get("liquidations")
    if q is not None:
        if not q["filed"]:
            why.append("no notice under section al is published")
        for n in q["not_read"][:20]:
            why.append(f"{n}: filed by the Gazette under al and not read as a liquidator's appointment")
        if q.get("register") is not None:
            why += _register_fails("liquidation", q["register"], JOINED_FLOOR, NUMBER_FLOOR)
    for kind, c in f.get("company", {}).items():
        if not c["filed"] and not (c.get("register") or {}).get("rows"):     # a kind titled by its company names is seen by its rows
            why.append(f"no notice under section {c['code']} is published")
        for n in c["not_read"][:20]:
            why.append(f"{n}: filed by the Gazette under {c['code']} and not taken by the {kind} profile")
        if c.get("register") is not None:
            why += _register_fails(kind, c["register"], COMPANY[kind][2], COMPANY_NUMBER_FLOOR.get(kind))
    b = f.get("bankruptcies")
    if b is not None:
        if not b["filed"]:
            why.append("no notice under section ba is published")
        for n in b["not_read"][:20]:
            why.append(f"{n}: filed by the Gazette under ba and not taken by a bankruptcy profile")
        if b["annulled_shown"]:
            why.append(f"{b['annulled_shown']} people an annulment names are published by name")
    a = f.get("appointments")
    if a is not None:
        for n in a["not_read"][:20]:
            why.append(f"{n}: titled an appointment and not taken by the appointment profile")
        m = a.get("members")
        if m is not None:
            if not m["members_known"]:
                why.append("the house lane's pub.members holds no member: the appointments' outside check cannot run")
            elif m["honourable"] and m["members"] < MEMBERS_FLOOR * m["honourable"]:
                why.append(f"{m['members']} of {m['honourable']} 'Honourable' appointees since {MEMBERS_FROM} are Members of "
                           f"Parliament by surname, below {MEMBERS_FLOOR:.0%}")
    for fam, e in sorted((f.get("offices") or {}).items()):
        for n in e["not_read"][:20]:
            why.append(f"{n}: titled as the {fam} family and not taken by its profile")
    m = f.get("possessions")
    if m is not None:
        if not m["rows"]:
            why.append("no possession notice is read")
        for n in m["not_read"][:20]:
            why.append(f"{n}: titled a mortgagee's entry into possession under gn and not taken by its profile")
        for n in m["titles_with_digits"][:20]:
            why.append(f"{n}: a possession notice's published title carries a number (a property's address is never published)")
        if m["person_shown"]:
            why.append(f"{m['person_shown']} possession rows show a borrower who is a person")
        if m["rows"] and m["named"] < POSSESSION_NAMED_FLOOR * m["rows"]:
            why.append(f"{m['named']:,} of {m['rows']:,} possession notices name their lender, below {POSSESSION_NAMED_FLOOR:.0%}")
        if m["rows"] and m["entered"] < POSSESSION_DAY_FLOOR * m["rows"]:
            why.append(f"{m['entered']:,} of {m['rows']:,} possession notices give their day of entry, below {POSSESSION_DAY_FLOOR:.0%}")
        if m["never_joined"] or not m["companies"]:
            why.append(f"{m['never_joined']:,} possession lenders were never joined to the companies register (not in the database at load)")
        elif m["joined"] < POSSESSION_JOINED_FLOOR * m["companies"]:
            why.append(f"the companies register holds {m['joined']:,} of {m['companies']:,} possession lenders, below {POSSESSION_JOINED_FLOOR:.0%}")
    for where, ns in (f.get("carried") or {}).items():
        why.append(f"{where}: {len(ns):,} published values name a street address or a property reference "
                   f"(hard limit 15), the first in notice {ns[0]}")
    t = f.get("tables")
    if t and t["rows"] and t["named_elsewhere"] < TABLE_FLOOR * t["rows"]:
        why.append(f"{t['named_elsewhere']:,} of {t['rows']:,} people the printed celebrant tables name are named by a "
                   f"delimited list too, below {TABLE_FLOOR:.0%}")
    years = set(f["numbering"])
    for y in range(CLOSED_FROM, CLOSED_TO + 1):
        if y not in years:
            why.append(f"{y}: the lane publishes no notice for a closed year")
    for code, (held, _) in (f.get("sections") or {}).items():
        if code not in notices.FAMILY:
            why.append(f"section {code}: {held:,} notices in a section the lane has no family for (a new kind of notice)")
    return why


def ratchets(f: dict) -> list:
    """What fails against the floors measured on the whole lane (SECTION_FLOOR, CLOSED_HELD_FLOOR): run by the load and
    the command, never on a sample, whose few notices are no measure of the whole."""
    why = []
    for code, floor in SECTION_FLOOR.items():
        held, recognised = (f.get("sections") or {}).get(code, (0, 0))
        if held and recognised < floor * held:
            why.append(f"section {code}: {recognised:,} of {held:,} notices recognised by a profile, below its floor "
                       f"{floor:.1%} (a reader or the capture lost what it read before)")
    closed = sum(n for y, (_, n) in f["numbering"].items() if CLOSED_FROM <= y <= CLOSED_TO)
    if closed < CLOSED_HELD_FLOOR:
        why.append(f"{closed:,} notices held for {CLOSED_FROM}-{CLOSED_TO}, fewer than the {CLOSED_HELD_FLOOR:,} numbers held on "
                   f"3 December 2026: a notice once held was lost")
    return why


def published_texts(conn, schema: str, shared: bool) -> list:
    """[(table, column, notice, text)]: every distinct text in every text column of the lane's published tables."""
    from registers.gazette.load import COLUMNS, table
    out = []
    for t in cut.TABLES:
        name = table(schema, t, shared)
        sch, rel = name.split(".")
        typed = dict(conn.execute("SELECT column_name, data_type FROM information_schema.columns WHERE table_schema = %s "
                                  "AND table_name = %s", (sch, rel)).fetchall())
        for col in COLUMNS[t]:
            if col in cut.SKIP or typed.get(col) not in ("text", "ARRAY"):
                continue
            out += [(t, col, n, v) for n, v in conn.execute(
                f'SELECT min(notice), "{col}"::text FROM {name} WHERE "{col}" IS NOT NULL GROUP BY 2')]
    return out


def gather(conn, schema: str, members: list = None) -> tuple:
    """(rows, figures) of the lane's tables under `schema` on `conn`; the house lane's members from pub.members on the
    same connection unless given."""
    from registers.gazette.load import table
    # the sample's shared schema names the lane's tables `gazette_…`; a lane or staging schema does not
    shared = conn.execute("SELECT to_regclass(%s) IS NOT NULL", (table(schema, "notices", True),)).fetchone()[0]
    rows = conn.execute(f"SELECT notice, title, format FROM {table(schema, 'notices', shared)}").fetchall()
    acted = conn.execute(f"SELECT notice, supersedes FROM {table(schema, 'notices', shared)} WHERE supersedes IS NOT NULL").fetchall()
    marked = [n for (n,) in conn.execute(
        f"SELECT DISTINCT notice FROM {table(schema, 'prohibitions', shared)} WHERE superseded_by IS NOT NULL")]
    joined = dict(conn.execute(f"SELECT register_match, count(*) FROM {table(schema, 'liquidations', shared)} GROUP BY 1").fetchall())
    company_joined = defaultdict(dict)
    for kind, match, n in conn.execute(
            f"SELECT kind, register_match, count(*) FROM {table(schema, 'company_notices', shared)} GROUP BY 1, 2"):
        company_joined[kind][match] = n
    cel = table(schema, "celebrants", shared)
    tables = dict(zip(("rows", "named_elsewhere"), conn.execute(
        f"WITH o AS (SELECT DISTINCT lower(surname) AS s, lower(given_names) AS g FROM {cel} WHERE list_shape <> 'table') "
        f"SELECT count(*), count(o.s) FROM {cel} t LEFT JOIN o ON o.s = lower(t.surname) AND o.g = lower(t.given_names) "
        f"WHERE t.list_shape = 'table'").fetchone()))
    appointees = conn.execute(f"SELECT notice, name, role FROM {table(schema, 'appointments', shared)} "
                              f"WHERE profile = %s", (APPOINTMENT,)).fetchall()
    taken = conn.execute(f"SELECT mortgagee_kind, mortgagee_register_match, entered_on IS NOT NULL, mortgagor_kind, "
                         f"mortgagor IS NOT NULL FROM {table(schema, 'possessions', shared)}").fetchall()
    texts = published_texts(conn, schema, shared)
    annulled_shown = conn.execute(f"SELECT count(*) FROM {table(schema, 'bankruptcies', shared)} "
                                  f"WHERE kind = 'annulment' AND withheld_by IS NULL").fetchone()[0]
    if members is None:
        members = ([n for (n,) in conn.execute("SELECT name FROM pub.members")]
                   if conn.execute("SELECT to_regclass('pub.members') IS NOT NULL").fetchone()[0] else [])
    return rows, figures(rows, acted, marked, joined, company_joined, annulled_shown, appointees, members, tables, taken, texts)


def reading(conn, schema: str) -> list:
    """What fails, for the scheduled load: [] when the staged tables may be published."""
    f = gather(conn, schema)[1]
    return failed(f) + ratchets(f)


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    schema = argv[argv.index("--schema") + 1] if "--schema" in argv else "gazette"
    database = argv[argv.index("--database") + 1] if "--database" in argv else "querynz_v4"
    from support import db
    with db.connect(db.READ_KEY, "querynz_v4") as conn:       # the house lane's members, always from the published estate
        conn.execute("SET statement_timeout = '60s'")
        members = ([n for (n,) in conn.execute("SELECT name FROM pub.members")]
                   if conn.execute("SELECT to_regclass('pub.members') IS NOT NULL").fetchone()[0] else [])
    with db.connect(db.READ_KEY if database == "querynz_v4" else db.OWNER_KEY, database) as conn:
        conn.execute("SET statement_timeout = '60s'")
        rows, f = gather(conn, schema, members)
    if "--known-forms" in argv:
        print(f"{write_known_forms(rows)} title forms written to {KNOWN_FORMS}")
        return 0
    nf = f["new_forms"]
    print(f"New kinds of notice (a not-read title form not seen before, D2): {sum(map(len, nf.values())):,}"
          + "".join(f"; {k} {len(v)} ({', '.join(v[:5])})" for k, v in nf.items()))
    print(f"{len(rows)} notices published. The Gazette's own numbering, closed years "
          f"({CLOSED_FROM}-{CLOSED_TO}): highest number against numbers held")
    for y, (top, held) in f["numbering"].items():
        if CLOSED_FROM <= y <= CLOSED_TO:
            print(f"  {y}: {held:,} of {top:,} ({100 * held / top:.1f}%)")
    print("Each section's notices recognised by a profile (the rest held, typed, for a later reader), against its floor:")
    for code, (held, recognised) in f["sections"].items():
        floor = SECTION_FLOOR.get(code)
        print(f"  {code} ({notices.family(code)}): {recognised:,} of {held:,} ({100 * recognised / held:.1f}%)"
              + (f", floor {floor:.1%}" if floor is not None else ", no reader yet"))
    print("Celebrant notices, the Gazette's own 'Notice No.' against held and read as celebrant lists:")
    for (s, y), c in f["celebrants"].items():
        print(f"  {s} {y}: printed to No. {c['printed']}, held {c['held']}, read {c['recognised']}"
              + (f", {c['printed'] - c['held']} never captured" if c["printed"] > c["held"] else ""))
    p = f["prohibitions"]
    print(f"Prohibitions: {p['titled']:,} notices the Gazette titles 'Notice Prohibiting Person', "
          f"{p['titled'] - len(p['titled_not_read']):,} read as such; {p['read']:,} read in all; "
          f"{len(p['named'])} named by number by a later notice, "
          f"{len(p['named']) - len(p['named_not_held_or_read'])} held and read")
    q = f["liquidations"]
    print(f"Liquidator's appointments: {q['filed']:,} notices the Gazette files under al, "
          f"{q['filed'] - len(q['not_read']):,} taken by its profile (read, or set aside with a reason)")
    for what, c in [("liquidation", q)] + list(f["company"].items()):
        if what != "liquidation":
            plural = {"notice to creditors": "Notices to creditors", "overseas company": "Overseas companies",
                      "transfer out": "Transfers out", "deed of company arrangement": "Deeds of company arrangement"}.get(
                what, f"{what.capitalize()}s")
            titled = " and titles as its profile's" if what in TITLED else ""
            print(f"{plural}: {c['filed']:,} notices the Gazette files under {c['code']}{titled}, "
                  f"{c['filed'] - len(c['not_read']):,} taken by its profile (read, or set aside with a reason)")
        r = c.get("register")
        if r and r["rows"]:
            print(f"  against the companies register: {r['joined']:,} of {r['rows']:,} company rows joined "
                  f"({100 * r['joined'] / r['rows']:.1f}%); {r['number_agrees']:,} of {r['numbered']:,} held printed numbers agree by name")
            for k, v in sorted(r["by"].items(), key=lambda kv: -kv[1]):
                print(f"    {k or 'not joined'}: {v:,}")
    b = f["bankruptcies"]
    print(f"Bankruptcies: {b['filed']:,} notices the Gazette files under ba, "
          f"{b['filed'] - len(b['not_read']):,} taken by a profile ("
          + ", ".join(f"{p.split('gazette-')[1]} {v:,}" for p, v in b["by"].items()) + ")")
    t = f.get("tables")
    if t and t["rows"]:
        print(f"Printed celebrant tables: {t['rows']:,} people read, {t['named_elsewhere']:,} "
              f"({100 * t['named_elsewhere'] / t['rows']:.1f}%) named by a delimited list too")
    m = f["possessions"]
    print(f"Mortgagees' entries into possession: {m['titled']:,} notices so titled under gn, "
          f"{m['titled'] - len(m['not_read']):,} taken by the profile; of {m['rows']:,} read, {m['named']:,} name the lender and "
          f"{m['entered']:,} the day of entry; {m['joined']:,} of {m['companies']:,} company lenders joined to the register")
    a = f["appointments"]
    print(f"Appointments: {a['titled']:,} notices titled 'Appointment…' in the government sections, {a['read']:,} taken by "
          f"the appointment profile, the rest celebrant lists")
    m = a.get("members")
    if m:
        print(f"  against the house lane's members: {m['members']} of {m['honourable']} 'Honourable' appointees (not judges) "
              f"since {MEMBERS_FROM} are Members of Parliament by surname")
    for fam, e in sorted((f.get("offices") or {}).items()):
        print(f"Office notices, {fam}: {e['titled']:,} titled, {e['taken']:,} taken by the profile")
    print(f"Published text: {f.get('published texts', 0):,} distinct values in every text column, "
          f"{sum(len(v) for v in f['carried'].values()):,} notices naming a street address or a property reference")
    why = failed(f) + (ratchets(f) if schema == "gazette" else [])
    for w in why:
        print("FAILS " + w)
    return 1 if why else 0


if __name__ == "__main__":
    sys.exit(main())
