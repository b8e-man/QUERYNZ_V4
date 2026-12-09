"""The legal counterparty and conflict check on fixtures: it loads on the
shape, names only published views with their licences, runs its sections in
the order a conflicts clerk reads them, and its rules keep the flag contract:
no flag ever clears a conflict (the firm's client list is not an input); the
party's own notices are red, a namesake's amber at most; a check the walk
could not have seen is blocked (from a company its officers are not followed;
a short walk; past roles not held); a removal or an amalgamation is not an
insolvency, and a deed of company arrangement is one; a suppressed name is
never counted; dates side by side and no word of cause or of ownership. A
mutant check breaks the rules file on purpose, eleven ways, and requires
these properties to catch every break.

Imports nothing of products.report (the one-way test): the shape is reached
through its command line, and the rules file is loaded by path as the shape
loads it, with the name `contract` bound to the shape's contract file
(products/report/contract.py, read by path) before it runs."""
import importlib.util
import inspect
import os
import re
import subprocess
import sys
import tomllib

import pytest

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))
ORDER = ["identity", "officers", "web", "gazette", "money", "insolvency", "discipline", "sanctions", "regulators", "past-roles", "possessions",
         "courts", "not-held"]
COMMON = ("group-standing", "hubs-met", "replaced-return")
#: words that would join two facts as cause or call a holder an owner (the shape's rules 3 and 4 hold the full list on every report)
CAUSE = re.compile(r"\b(because|therefore|due to|as a result|led to|linked to|connected to|associated with|controls?|behind|owners?|owns|owned|"
                   r"beneficial)\b", re.I)
#: words that would say there is no conflict: absence is not a finding
NO_CONFLICT = re.compile(r"\b(no conflict|conflict[- ]free|not conflicted|cleared to act|safe to act)\b", re.I)
GAZETTE = {"gazette_liquidations", "gazette_company_notices", "gazette_liquidators", "gazette_prohibitions", "gazette_bankruptcies"}
HISTORY_CHECKS = ("company_status", "insolvency_notices", "repeat_insolvency", "amalgamation", "register_events")
PEOPLE_CHECKS = ("conflict_web", "shared_boards", "repeat_insolvency", "prohibition", "practitioner_roles", "charity_officer_roles", "bankruptcy")
ALWAYS_BLOCKED = ("client_overlap", "court_judgments", "disciplinary_findings")   # securities_register retired 9 December 2026


def toml():
    with open(os.path.join(HERE, "template.toml"), "rb") as f:
        return tomllib.load(f)


def by_path(name, path, **bound):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    mod.__dict__.update(bound)
    spec.loader.exec_module(mod)
    return mod


CONTRACT = by_path("qv4_test_report_contract_legal", os.path.join(REPO, "products", "report", "contract.py"))


def rules_module(source: str = None):
    """As the shape's loader does: `contract` bound, then the file run; a
    mutant's source is run the same way."""
    if source is None:
        return by_path("qv4_test_legal_rules", os.path.join(HERE, "rules.py"), contract=CONTRACT)
    mod = type(sys)("qv4_test_legal_mutant")
    mod.contract = CONTRACT
    exec(compile(source, "rules.py (mutant)", "exec"), mod.__dict__)
    return mod


R = rules_module()


def rule(name, mod=None):
    for r in (mod or R).RULES:
        if r.__name__ == name:
            return r
    raise KeyError(name)


# ── the template ────────────────────────────────────────────────────────────

def test_the_shape_loads_it_by_name_with_every_view_known_and_every_rule():
    out = subprocess.run([sys.executable, "-m", "products.report", "templates"], cwd=REPO, capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    line = [x for x in out.stdout.splitlines() if x.startswith("legal ")]
    assert line and HERE in line[0], out.stdout
    t = toml()
    assert f"{len(t['reads'])} views, {len(t['sections'])} sections, {len(R.RULES)} rules" in line[0]


def test_it_names_each_view_once_with_its_licence_and_fewer_than_the_shape():
    t = toml()
    views = [r["view"] for r in t["reads"]]
    assert len(views) == len(set(views)) and t["depth"] == 2, "depth 2: the people on the person's companies are the conflict web"
    assert all(r.get("licence") and r.get("attribution") and r.get("refresh") for r in t["reads"])
    # the menu is the diagnostic template's, which reads every catalogued view (9 November 2026); a product chooses from it (ruling 146)
    with open(os.path.join(REPO, "products", "report", "templates", "diagnostic", "template.toml"), "rb") as f:
        shape = {r["view"] for r in tomllib.load(f)["reads"]}
    assert set(views) < shape, "a use-case template names fewer views than the shape's"
    # read since 9 November 2026 (Arthur: "add those all too"); the views that are not significant for a conflict check stay out
    assert {"insolvency_people", "insolvency_companies", "rea_parties", "building_practitioner_decisions", "building_practitioners",
            "sanctions_listings", "worksafe_parties", "overseas_investment_parties"} <= set(views)
    assert not {"linz_title_owners", "linz_titles", "minister_diary_attendees", "hansard_people", "beehive_people", "parliament_people"} & set(views)
    assert "gazette_practitioners" not in views, "no link reaches it: reading it would print a blank that is not a clear"
    # the Gazette's appointments are looked up by name since 2 November 2026 (walk.NAME_JOIN_TO): near, a namesake's until confirmed
    walk_src = open(os.path.join(REPO, "products", "report", "walk.py"), encoding="utf-8").read()   # read by path: imports run one way
    join_to = walk_src[walk_src.index("NAME_JOIN_TO = "):].split("\n\n", 1)[0]
    assert "gazette_appointments" in views and '"gazette_appointments"' in join_to
    assert "gazette_liquidators" in views, "a liquidator's row is joined to a director's by the link rules: a practitioner's own appointments"


def test_its_sections_run_in_the_conflicts_clerks_order():
    t = toml()
    assert [s["name"] for s in t["sections"]] == ORDER
    s = {x["name"]: x for x in t["sections"]}
    assert s["identity"]["sources"] == ["near"], "the first section holds the namesakes and nothing confirmed"
    assert not set(s["identity"]["views"]) & GAZETTE, "a near Gazette notice stays in its own section"
    assert "roles" in s["officers"]["sources"] and "companies" not in s["officers"]["views"], "the officers of record, then the companies"
    assert s["web"]["views"][0] == "companies" and "second" in s["web"]["sources"], "each company of the web heads the people on it"
    assert "second" not in {x for sec in t["sections"] if sec["name"] != "web" for x in sec.get("sources", [])}
    # the companies file's insolvency appointments and the Gazette's appointments by name read beside the Gazette's notices (2 November 2026)
    assert set(s["gazette"]["views"]) == GAZETTE | {"company_insolvencies", "gazette_appointments"} and "pointing" in s["gazette"]["sources"]
    assert "named" in s["gazette"]["sources"] and "beside" in s["web"]["sources"]
    for kind in ("liquidations", "receiverships", "administrations", "winding-up", "creditors' notices", "deeds of company arrangement", "removals",
                 "restorations", "amalgamations", "rectifications", "transfers out", "prohibitions"):
        assert kind in s["gazette"]["text"].lower(), kind
    assert {"charities", "charity_officers", "charity_returns"} <= set(s["money"]["views"]) and "named" in s["money"]["sources"]
    assert not any("charities" in x.get("not_held", []) for x in t["sections"]), "the Charities Register is published and read"
    assert {"court_coverage", "fsp"} <= set(s["not-held"]["not_held"]) and "securities" not in s["not-held"]["not_held"] and s["not-held"]["views"] == []
    assert not {"insolvency", "sanctions", "linz"} & set(s["not-held"]["not_held"]), "published since: read, or left out as not significant (9 November 2026)"
    assert "Disciplinary Tribunal" in s["not-held"]["text"] and "client and matter list" in s["not-held"]["text"]
    views = {r["view"] for r in t["reads"]}
    for x in t["sections"]:
        assert set(x["views"]) <= views
        assert not CAUSE.search(x["text"]) and not CAUSE.search(x["heading"]), x["name"]
        assert not NO_CONFLICT.search(x["text"]), x["name"]


def test_the_known_limits_page_and_the_checkpoint_list_exist():
    with open(os.path.join(HERE, "limits.md"), encoding="utf-8") as f:
        page = f.read()
    assert "namesake" in page and "not a clear" in page and "checkpoint" in page.lower() and "client" in page
    lim = toml()["limits"]
    assert any("namesake" in x for x in lim) and any("not a clear" in x for x in lim) and any("follows each current officer one step" in x for x in lim)
    assert any("client and matter list" in x for x in lim)
    with open(os.path.join(HERE, "checkpoint.list"), encoding="utf-8") as f:
        keys = [x.strip() for x in f if x.strip() and not x.startswith("#")]
    assert len(keys) == 12 and len(set(keys)) == 12 and all(re.match(r"^[a-z_]+:\S+$", k) for k in keys), "twelve register keys, one a line"


# ── fixtures ────────────────────────────────────────────────────────────────

KIND = {"court_judgment_parties": "person", "court_people": "person", "court_judgments": "event", "company_lookup_roles": "person", "worksafe_parties": "organisation", "commerce_commission_parties": "organisation", "fma_parties": "organisation", "directors": "person", "shareholders": "person", "society_officers": "person", "gazette_prohibitions": "person",
        "gazette_bankruptcies": "person", "gazette_liquidators": "person", "companies": "organisation", "societies": "organisation",
        "company_addresses": "place", "gazette_company_notices": "organisation", "gazette_liquidations": "organisation",
        "party_return_donors": "figure", "charities": "organisation", "charity_officers": "person", "charity_returns": "figure"}
THROUGH = "a connection that passes through more than one person is listed as near, never confirmed (the design's default)"


def it(ref, view, grade="confirmed", title="X", statement=None, dates="from 1 January 2020", row=None, via=None, reason=None, suppressed=False,
       kind=None, entity_title=None, flags=()):
    return {"ref": ref, "view": view, "register": ref.split(":", 1)[0], "kind": kind or KIND[view], "title": title,
            "statement": statement or f"{title}: a row", "dates": {"undated": dates == "undated", "text": dates},
            "citation": {"view": view, "key": ref.split(":", 1)[1]}, "cite": 1, "grade": grade,
            "reason": reason if grade == "confirmed" else (reason or "the two rows share a first and last name"),
            "suppressed": suppressed, "row": row or {}, "via": via, "flags": list(flags), "replaced_by": None, "entity_title": entity_title}


ACME = it("companies:companies/1", "companies", title="ACME TRADING LIMITED", statement="ACME TRADING LIMITED: In Liquidation LTD, NZBN 1",
          dates="from 3 March 2011; no end filed (in the latest file)",
          row={"key": "companies/1", "nzbn": "1", "status": "In Liquidation", "entity_type": "LTD", "registered_on": "2011-03-03", "in_latest": True})
GAMMA = it("companies:companies/3", "companies", title="GAMMA BUILD LIMITED", dates="from 1 May 2015; no end filed (in the latest file)",
           row={"key": "companies/3", "status": "In Receivership", "registered_on": "2015-05-01", "in_latest": True})
GOING = it("companies:companies/4", "companies", title="DELTA LIMITED", dates="from 1 May 2001; no end filed (in the latest file)",
           row={"key": "companies/4", "status": "Registered", "registered_on": "2001-05-01", "in_latest": True})
PERSON = it("companies:companies/1/director/a", "directors", title="Jane Mary DOE", statement="Jane Mary DOE: DIRECTOR of ACME TRADING LIMITED",
            dates="from 3 March 2011; no end filed (in the latest file)",
            row={"entity_key": "companies/1", "role_type": "DIRECTOR", "appointed_on": "2011-03-03", "in_latest": True})
ON_GAMMA = it("companies:companies/3/director/a", "directors", title="Jane Mary DOE", statement="Jane Mary DOE: DIRECTOR of GAMMA BUILD LIMITED",
              dates="from 1 May 2015; no end filed (in the latest file)", row={"entity_key": "companies/3", "role_type": "DIRECTOR", "in_latest": True})
LIQ = it("gazette:gazette/2020-al1/company/1", "gazette_liquidations", title="ACME TRADING LIMITED", dates="appointed 13 July 2020",
         row={"register_key": "companies/1", "appointed_on": "2020-07-13", "published_on": "2020-07-15"}, via=ACME["ref"])
RECEIVER = it("gazette:gazette/2023-ar1/company/1", "gazette_company_notices", title="GAMMA BUILD LIMITED · receivership", dates="appointed 23 July 2023",
              row={"kind": "receivership", "action": "appointment", "register_key": "companies/3", "event_on": "2023-07-23"}, via=GAMMA["ref"])
DOCA = it("gazette:gazette/2024-ot5/company/1", "gazette_company_notices", title="DELTA LIMITED · deed of company arrangement",
          dates="published 2 February 2024", row={"kind": "deed of company arrangement", "action": "deed executed", "register_key": "companies/4"},
          via=GOING["ref"])
REMOVAL = it("gazette:gazette/2019-ds1/company/9", "gazette_company_notices", title="DELTA LIMITED · removal",
             dates="objections by 17 April 2019", row={"kind": "removal", "action": "intention to remove", "statute": "Companies Act 1993 s 318(1)(b)",
                                                       "register_key": "companies/4", "event_on": "2019-04-17"}, via=GOING["ref"])
RECTIFY = it("gazette:gazette/2025-ot9/company/2", "gazette_company_notices", title="DELTA LIMITED · rectification", dates="published 1 May 2025",
             row={"kind": "rectification", "action": "intention to rectify the register", "register_key": "companies/4", "people_named": "J M DOE"},
             via=GOING["ref"])
AMALG = it("gazette:gazette/2022-ot3/company/1", "gazette_company_notices", title="DELTA LIMITED · amalgamation", dates="published 9 June 2022",
           row={"kind": "amalgamation", "action": "amalgamation proposal", "role": "amalgamating company", "register_key": "companies/4"},
           via=GOING["ref"])
PROHIB = it("gazette:gazette/2022-ot1/prohibition/1", "gazette_prohibitions", title="Jane Mary Doe · prohibition",
            dates="from 22 September 2022; to 22 September 2027", row={"ends_on": "2027-09-22"})
LIQUIDATOR = it("gazette:gazette/2021-al9/liquidator/1", "gazette_liquidators", title="Jane Mary DOE · Liquidator", dates="published 3 March 2021",
                row={"role": "Liquidator", "published_on": "2021-03-03"})
CO_A = it("companies:companies/1/director/z", "directors", grade="near", title="John SMITH", via=ACME["ref"], entity_title="ACME TRADING LIMITED",
          reason=THROUGH, row={"entity_key": "companies/1", "in_latest": True})
CO_G = dict(CO_A, ref="companies:companies/3/director/z", via=GAMMA["ref"], entity_title="GAMMA BUILD LIMITED", row={"entity_key": "companies/3"})
CO_HOLDER = it("companies:companies/3/shareholder/h", "shareholders", grade="near", title="DOE HOLDINGS LIMITED", via=GAMMA["ref"], reason=THROUGH,
               dates="undated", row={"entity_key": "companies/3", "shareholder_type": "company", "in_latest": True})
NOMINEE = it("companies:companies/1/shareholder/n", "shareholders", title="ACME NOMINEES LIMITED", via=ACME["ref"], dates="undated",
             row={"entity_key": "companies/1", "shareholder_type": "person", "in_latest": True},
             flags=[{"kind": "nominee", "text": "a nominee or trustee holder", "evidence": "ACME NOMINEES LIMITED"}])
NAMESAKE = it("companies:companies/77/director/q", "directors", grade="near", title="Jane DOE")


def report(subject=PERSON, hubs=(), **sections):
    out = {"found": True, "as_of": "2026-10-21", "subject": subject, "members": [], "flags": [], "hubs": list(hubs),
           "group": {"built": True, "size": 1, "contested": False, "omitted": 0},
           "walk": {"links_built": True, "links_omitted": 0, "entities_omitted": 0, "entities_not_expanded": 0}, "sections": []}
    for name in ORDER:
        items = sections.get(name.replace("-", "_"), [])
        out["sections"].append({"name": name, "heading": name, "items": items, "omitted": 0, "blank": None if items else "none found"})
    return out


def person():
    """A person on two failed companies with a co-director on both and a company co-holder; one more company with a deed of company
    arrangement, a removal, a rectification and an amalgamation; a near prohibition-free record."""
    return report(officers=[ON_GAMMA], web=[ACME, CO_A, GAMMA, CO_G, CO_HOLDER, GOING],
                  gazette=[LIQ, RECEIVER, DOCA, REMOVAL, RECTIFY, AMALG])


def company(**sections):
    return report(subject=dict(ACME, via=None), **sections)


def short(r):
    r["walk"]["entities_not_expanded"] = 3
    return r


def nearly(*xs):
    return [dict(x, grade="near", reason="reached through a near link: the two rows share a first and last name") for x in xs]


def flags_of(mod, r):
    return [fn(r) for fn in mod.RULES]


# ── the properties, each a list of what broke (empty when they hold) ────────

def properties(mod) -> list:
    """What a conflicts clerk relies on, checked on fixtures; the mutant check
    runs it on each broken copy of the rules and needs it to say something.
    First with the past roles not held (as published today), then held."""
    bad = []
    mod.HISTORY = False
    for name in HISTORY_CHECKS:
        for r in (report(web=[GOING]), report()):
            if rule(name, mod)(r)["status"] == "clear":
                bad.append(f"past roles not held: {name} cleared a person whose past companies it cannot see")
    mod.HISTORY = True
    rl = lambda n: rule(n, mod)   # noqa: E731
    starts = {"person": person(), "company": company(officers=[dict(PERSON, via=ACME["ref"])], gazette=[LIQ]),
              "other": report(subject=it("party_returns:x/A/1", "party_return_donors", title="ACME TRADING LTD · $5,000")),
              "empty": report()}
    for start, r in starts.items():
        for f in flags_of(mod, r):
            if CAUSE.search(f["text"]):
                bad.append(f"{start}: {f['rule']} says a word of cause or ownership: {f['text'][:120]}")
            if NO_CONFLICT.search(f["text"]):
                bad.append(f"{start}: {f['rule']} says there is no conflict: {f['text'][:120]}")
        if rl("client_overlap")(r)["status"] != "blocked":
            bad.append(f"{start}: client-overlap did not block: the firm's list is not an input, so no overlap is ever cleared")
    for name in PEOPLE_CHECKS:
        if rl(name)(starts["company"])["status"] == "clear":
            bad.append(f"company start: {name} cleared the people it never followed")
    # the officers the walk followed (2 November 2026): an officer's record is the officer's, never the company's own
    on_officer = followed(through(ON_GAMMA), through(GAMMA, via=ON_GAMMA["ref"]), through(RECEIVER), through(PROHIB))
    for name in PEOPLE_CHECKS:
        f = rl(name)(on_officer)
        if f["status"] == "fired" and f["scope"] not in ("officer-group", "near"):
            bad.append(f"followed officers: {name} gave an officer's record as the company's own ({f['scope']})")
        if f["status"] == "fired" and f["severity"] == "red" and name != "prohibition":
            bad.append(f"followed officers: {name} is red on an officer's other company")
    if rl("prohibition")(on_officer)["status"] != "fired":
        bad.append("followed officers: a prohibition on an officer's own record did not fire")
        if rl(name)(starts["other"])["status"] == "clear":
            bad.append(f"filed-row start: {name} cleared what it never walked")
    near_only = report(web=nearly(ACME, GAMMA), gazette=nearly(LIQ, RECEIVER))
    for name in ("insolvency_notices", "repeat_insolvency", "company_status"):
        f = rl(name)(near_only)
        if f["status"] == "fired" and f["severity"] == "red":
            bad.append(f"near only: {name} is red on a namesake's companies")
        if f["status"] == "clear":
            bad.append(f"near only: {name} cleared what a namesake's companies show")
    if rl("insolvency_notices")(report(web=[GOING], gazette=[REMOVAL, RECTIFY, AMALG]))["status"] == "fired":
        bad.append("a removal, rectification or amalgamation fired insolvency-notices: none is an insolvency")
    if rl("insolvency_notices")(report(web=[GOING], gazette=[DOCA]))["status"] != "fired":
        bad.append("a deed of company arrangement did not fire insolvency-notices")
    if rl("register_events")(report(web=[GOING], gazette=[AMALG]))["status"] == "fired":
        bad.append("an amalgamation was counted as a register event: it is its own flag")
    if rl("amalgamation")(report(web=[GOING], gazette=[AMALG]))["status"] != "fired":
        bad.append("an amalgamation proposal on the person's company did not fire amalgamation")
    for name in ("insolvency_notices", "repeat_insolvency", "register_events", "amalgamation", "shared_boards", "conflict_web"):
        if rl(name)(short(report(web=[GOING])))["status"] == "clear":
            bad.append(f"short walk: {name} cleared companies it never read")
    if rl("prohibition")(report(gazette=[dict(PROHIB, suppressed=True)]))["status"] == "fired":
        bad.append("a revoked prohibition was counted")
    hidden = [dict(CO_A, suppressed=True), dict(CO_G, suppressed=True)]
    if rl("shared_boards")(report(web=[ACME, GAMMA] + hidden))["status"] == "fired":
        bad.append("a suppressed name was counted on two boards, so shown")
    if rl("shared_boards")(report(web=[ACME, CO_A]))["status"] == "fired":
        bad.append("shared-boards fired on a name seen on one company")
    if rl("repeat_insolvency")(person())["status"] != "fired":
        bad.append("repeat-insolvency did not fire on two failed companies")
    f = rl("holders_of_record")(company(officers=[NOMINEE]))
    if f["status"] != "fired" or "holder of record" not in f["text"]:
        bad.append("a nominee holder was not shown as a holder of record")
    f = rl("charity_integrity_marks")(report(money=[BY_NAME_BANNED]))
    if f["status"] == "fired" and f["severity"] == "red":
        bad.append("a disqualified mark on a charity officer row matched only by name is red")
    if rl("charity_integrity_marks")(report(subject=it("companies:companies/1/shareholder/a", "shareholders", title="Jane DOE")))["status"] == "clear":
        bad.append("charity-integrity-marks cleared a holder's name it never looked up")
    return bad


def test_the_properties_hold_on_the_rules_as_written(held):
    assert properties(R) == []


#: (what the mutant breaks, the text replaced, its replacement): each must be unique in rules.py and caught by properties()
MUTANTS = (
    ("a by-name charity mark is red", 'MARK_SEVERITY if conf else "amber"', '"red"'),
    ("a name never looked up clears", 's.get("suppressed") or s["view"] not in NAME_LOOKED_UP', 'False'),
    ("a namesake's notices are red", 'return flag("insolvency-notices", V, "fired", "amber",', 'return flag("insolvency-notices", V, "fired", "red",'),
    ("a removal counts as insolvency", '"notice to creditors", "deed of company arrangement")\n',
     '"notice to creditors", "deed of company arrangement", "removal")\n'),
    ("a deed of company arrangement is not insolvency", '"notice to creditors", "deed of company arrangement")\n', '"notice to creditors")\n'),
    ("a short walk is never short", 'return bool(w.get("entities_not_expanded") or w.get("entities_omitted"))', "return False"),
    ("a prohibition clears from a company", '    if _company_start(report):   # the officers the walk followed (2 November 2026)\n        return _of_notice(report, "prohibition"',
     '    if False:\n        return _of_notice(report, "prohibition"'),
    ("an officer's prohibition is the company's own", 'citations=_of_cite(own, apart), scope="officer-group")', 'citations=_of_cite(own, apart), scope="entity")'),
    ("a revoked prohibition is counted", 'live = [it for it in items(report, ("gazette_prohibitions",)) if not it.get("suppressed")]',
     'live = list(items(report, ("gazette_prohibitions",)))'),
    ("a flag joins two facts", '"; each is a set of rows that share a name, near, never confirmed one person"', '"; each linked to the person"'),
    ("one shared company is a shared board", "if len(cos) >= 2)", "if len(cos) >= 1)"),
    ("a clear is given though past roles are not held", "    if HISTORY:\n        return flag(rule, V, \"clear\"",
     "    if True:\n        return flag(rule, V, \"clear\""),
    ("the client list is taken as checked", 'return flag("client-overlap", V, "blocked", "red",\n                f"the firm',
     'return flag("client-overlap", V, "clear", "red", sources_held=("pub.links",), text=\n                f"no conflict: the firm'),
    ("an amalgamation is a register event", "    return it[\"view\"] == \"gazette_company_notices\" and not _insolvency(it) and not _amalgamation(it)",
     "    return it[\"view\"] == \"gazette_company_notices\" and not _insolvency(it)"),
    ("a suppressed name is counted on the boards", 'beside = [it for it in section(report, "web")["items"] if it["view"] != "companies" and not it.get("suppressed")]',
     'beside = [it for it in section(report, "web")["items"] if it["view"] != "companies"]'),
)


@pytest.mark.parametrize("what,old,new", MUTANTS, ids=[m[0] for m in MUTANTS])
def test_a_mutant_of_the_rules_is_caught(what, old, new):
    with open(os.path.join(HERE, "rules.py"), encoding="utf-8") as f:
        src = f.read()
    assert src.count(old) == 1, f"the mutant's target is not unique in rules.py: {old!r}"
    caught = properties(rules_module(src.replace(old, new)))
    assert caught, f"the mutant '{what}' passed every property: a check that cannot fail"


# ── each rule, on fixtures ──────────────────────────────────────────────────

@pytest.fixture
def held():
    """The setting a lane publishing past roles would allow: HISTORY on."""
    R.HISTORY = True
    yield
    R.HISTORY = False


def test_while_past_roles_are_not_held_the_history_checks_fire_or_block_and_never_clear():
    R.HISTORY = False
    assert "HISTORY = False" in open(os.path.join(HERE, "rules.py"), encoding="utf-8").read()
    for name in HISTORY_CHECKS:
        f = rule(name)(report(web=[GOING]))
        assert f["status"] == "blocked" and "current roles only" in f["text"], (name, f)
    assert rule("insolvency_notices")(person())["status"] == "fired", "what is seen still fires"
    assert rule("conflict_web")(report())["status"] == "blocked", "no company row is not a clear while past roles are not held"
    p = rule("past_roles")(report(subject=dict(PERSON, row=dict(PERSON["row"], in_latest=False))))
    assert p["status"] == "blocked" and "1 of the rows listed left the file" in p["text"]


def test_every_rule_runs_from_each_start_once_and_carries_no_common_rules_name():
    society = it("societies:societies/9", "societies", title="A CLUB INCORPORATED")
    for r in (report(), person(), company(), company(officers=[dict(PERSON, via=ACME["ref"])], gazette=[LIQ]), report(subject=society)):
        flags = flags_of(R, r)
        assert len({f["rule"] for f in flags}) == len(flags) == len(R.RULES)
        assert not {f["rule"] for f in flags} & set(COMMON), "the builder runs the common rules; no copy here"
    assert R.flag is CONTRACT.flag and R.items is CONTRACT.items and R.section is CONTRACT.section and R.all_items is CONTRACT.all_items
    assert "common_rules" not in toml(), "the template keeps the builder's common rules"


def test_the_flag_contract_is_the_shapes():
    with pytest.raises(ValueError, match="cite"):
        R.flag("r", "0.1", "fired", "red", "x")
    with pytest.raises(ValueError, match="sources"):
        R.flag("r", "0.1", "clear", "red", "x")


def test_the_client_overlap_is_always_blocked_and_counts_the_names_to_compare():
    f = rule("client_overlap")(person())
    assert f["status"] == "blocked" and f["severity"] == "red" and "none is ruled out" in f["text"]
    # the party, two companies' worth of web: ACME, GAMMA, DELTA, two co-directors and a company holder, and the party's own role
    assert "compare the 8 name(s) listed" in f["text"] and "client and matter list" in f["sources_not_held"][0]
    hidden = report(web=[ACME, dict(CO_A, suppressed=True)])
    assert "compare the 2 name(s)" in rule("client_overlap")(hidden)["text"], "a suppressed name is never counted"


# ── started from a company: the officers the walk followed one step (2 November 2026) ──────────────────────────────────────

OFFICER = dict(PERSON, via=ACME["ref"])
THROUGH_OFFICER = "reached through a person on the subject (Jane Mary DOE): an officer's other role is the officer's connection, not the subject's"


def through(x, **kw):
    return {**x, "grade": "near", "reason": THROUGH_OFFICER, "rule": "through-officer", "through": OFFICER["ref"], "depth": 1, **kw}


def followed(*rows, omitted=0, buckets=("officers",)):
    r = company(officers=[OFFICER] + list(rows))
    r["walk"].update(buckets=list(buckets), officers_followed=1, officers_omitted=omitted)
    return r


def test_from_a_company_the_checks_read_the_officers_the_walk_followed(held):
    r = followed(through(ON_GAMMA), through(GAMMA, via=ON_GAMMA["ref"]), through(RECEIVER), through(PROHIB), through(LIQUIDATOR))
    web = rule("conflict_web")(r)       # GAMMA is in receivership: not an active company, so not listed (9 December 2026)
    assert web["status"] != "fired" and GAMMA["ref"] not in (web.get("citations") or ())
    live = followed(through(ON_GAMMA), through(GOING, via=ON_GAMMA["ref"]))
    web = rule("conflict_web")(live)
    assert web["status"] == "fired" and web["severity"] == "info" and "DELTA LIMITED" in web["text"] and GOING["ref"] in web["citations"]
    assert "Jane Mary DOE (DIRECTOR of the company" in web["text"] and "the officer's, not the company's" in web["text"]
    rep = rule("repeat_insolvency")(r)
    assert rep["status"] == "fired" and rep["severity"] == "amber" and RECEIVER["ref"] in rep["citations"], rep
    p = rule("prohibition")(r)
    assert p["status"] == "fired" and p["severity"] == "red" and p["scope"] == "officer-group" and p["citations"] == (PROHIB["ref"],)
    assert rule("practitioner_roles")(r)["status"] == "fired"
    assert rule("shared_boards")(r)["status"] == "blocked" and "one step" in rule("shared_boards")(r)["text"]
    for fn in ("conflict_web", "repeat_insolvency", "prohibition", "shared_boards", "practitioner_roles"):
        assert "start a report from each person" not in rule(fn)(r)["text"], fn
        assert not CAUSE.search(rule(fn)(r)["text"]), fn


def test_from_a_company_a_clear_needs_every_officer_followed_and_a_namesake_is_set_apart():
    none = followed()
    assert rule("prohibition")(none)["status"] == "clear", "nothing on the officer's own record: clear"
    assert rule("conflict_web")(none)["status"] == "blocked" and "current roles only" in rule("conflict_web")(none)["text"], \
        "a company an officer left is not seen while past roles are not held"
    R.HISTORY = True
    try:
        assert rule("conflict_web")(none)["status"] == "clear", "with past roles held, no other company is a clear"
    finally:
        R.HISTORY = False
    left = followed(omitted=2)
    assert rule("prohibition")(left)["status"] == "blocked" and "2 past the walk's limit" in rule("prohibition")(left)["text"]
    hidden = company(officers=[OFFICER, dict(OFFICER, ref="companies:companies/1/director/s", suppressed=True)])
    hidden["walk"].update(buckets=["officers"], officers_followed=1, officers_omitted=0)
    assert "1 whose name is suppressed" in rule("prohibition")(hidden)["text"]
    apart = followed(through(PROHIB, near_link=True, rule="name-only@1"))
    f = rule("prohibition")(apart)
    assert f["status"] == "fired" and f["severity"] == "info" and f["scope"] == "near" and "set apart" in f["text"]
    assert rule("prohibition")(followed(buckets=()))["status"] == "blocked"


def test_the_conflict_web_dates_each_company_and_counts_the_undated(held):
    f = rule("conflict_web")(person())
    assert f["status"] == "fired" and f["severity"] == "info" and f["scope"] == "officer-group"
    # registered companies only (Arthur, 9 December 2026): ACME in liquidation and GAMMA in receivership are not listed
    assert "1 company(ies) (1 confirmed, 0 through a near link)" in f["text"] and "3 other director(s) and holder(s)" in f["text"]
    assert "1 undated, marked so" in f["text"] and "DELTA LIMITED (Registered" in f["text"] and "from 3 March 2011" not in f["text"]
    assert set(f["citations"]) == {GOING["ref"], CO_A["ref"], CO_G["ref"], CO_HOLDER["ref"]}
    # a company whose officers the walk did not follow (the fake carries no officers reach) is blocked and says why (2 November 2026)
    assert rule("conflict_web")(company())["status"] == "blocked" and "no clear is given" in rule("conflict_web")(company())["text"]
    assert rule("conflict_web")(report())["status"] == "clear"


def test_insolvency_notices_on_the_company_and_on_the_persons_companies(held):
    f = rule("insolvency_notices")(person())
    assert f["status"] == "fired" and f["severity"] == "red" and set(f["citations"]) == {LIQ["ref"], RECEIVER["ref"], DOCA["ref"]}
    assert "appointed 13 July 2020" in f["text"] and "from 1 May 2015" in f["text"]
    on_co = rule("insolvency_notices")(company(gazette=[LIQ]))
    assert on_co["status"] == "fired" and on_co["scope"] == "entity" and "1 liquidation" in on_co["text"]
    assert rule("insolvency_notices")(company(gazette=[]))["status"] == "clear"
    assert rule("insolvency_notices")(short(report(web=[GOING])))["status"] == "blocked"


def test_amalgamation_and_register_events_are_apart_and_neither_is_insolvency(held):
    a = rule("amalgamation")(person())
    assert a["status"] == "fired" and "amalgamating company" in a["text"] and "not reached" in a["text"] and a["citations"] == (AMALG["ref"],)
    on_co = rule("amalgamation")(report(subject=dict(GOING, via=None), gazette=[AMALG]))
    assert on_co["status"] == "fired" and on_co["severity"] == "amber" and on_co["scope"] == "entity"
    e = rule("register_events")(person())
    assert e["status"] == "fired" and set(e["citations"]) == {REMOVAL["ref"], RECTIFY["ref"]}
    assert "1 removal" in e["text"] and "1 the Registrar's rectification" in e["text"]
    restored = dict(REMOVAL, ref="gazette:gazette/2021-ds2/company/9", row=dict(REMOVAL["row"], action="restoration"))
    assert "1 restoration" in rule("register_events")(report(web=[GOING], gazette=[restored]))["text"]
    assert "J M DOE" not in e["text"], "a person a rectification names is never printed by a flag"


def test_a_prohibition_confirmed_is_red_near_amber_revoked_never_counted():
    f = rule("prohibition")(report(gazette=[PROHIB]))
    assert f["status"] == "fired" and f["severity"] == "red" and "in force on 2026-10-21" in f["text"]
    assert rule("prohibition")(report(gazette=nearly(PROHIB)))["severity"] == "amber"
    assert rule("prohibition")(report(gazette=[dict(PROHIB, suppressed=True)]))["status"] == "clear"
    r = report()
    r["walk"]["links_omitted"] = 4
    assert rule("prohibition")(r)["status"] == "blocked"


def test_a_practitioners_own_appointments_are_named_and_blocked_from_a_company():
    f = rule("practitioner_roles")(report(gazette=[LIQUIDATOR]))
    assert f["status"] == "fired" and f["citations"] == (LIQUIDATOR["ref"],) and "liquidator in 1" in f["text"]
    assert "a company the notice cited names" in f["text"]
    named = rule("practitioner_roles")(report(gazette=[dict(LIQUIDATOR, entity_title="ACME LIMITED; BETA LIMITED")]))
    assert "of ACME LIMITED; BETA LIMITED (published 3 March 2021)" in named["text"]
    assert rule("practitioner_roles")(report(gazette=nearly(LIQUIDATOR)))["scope"] == "near"
    assert rule("practitioner_roles")(report())["status"] == "clear"
    assert rule("practitioner_roles")(company())["status"] == "blocked"


def test_shared_boards_counts_names_never_people():
    f = rule("shared_boards")(person())
    assert f["status"] == "fired" and f["scope"] == "near" and "John SMITH on 2 of the companies reached, 2 of them the person's confirmed" in f["text"]
    assert "never confirmed one person" in f["text"] and set(f["citations"]) == {CO_A["ref"], CO_G["ref"]}


def test_holders_of_record_show_a_company_or_nominee_holder_as_a_holder_of_record():
    f = rule("holders_of_record")(person())
    assert f["status"] == "fired" and f["citations"] == (CO_HOLDER["ref"],) and "start a report from it" in f["text"]
    n = rule("holders_of_record")(company(officers=[NOMINEE]))
    assert n["status"] == "fired" and n["severity"] == "amber" and "nominee or trustee" in n["text"] and not CAUSE.search(n["text"])
    plain = dict(NOMINEE, title="Jane DOE", flags=[])
    assert rule("holders_of_record")(company(officers=[plain]))["status"] == "clear"
    assert rule("holders_of_record")(company())["status"] == "blocked", "no holder listed on a company is not a clear"


def test_a_busy_registered_office_is_a_hub_counted_once_per_company():
    hubs = [{"ref": ACME["ref"], "title": ACME["title"], "kind": "busy-address", "text": "a busy address: 392 companies", "evidence": {"companies": 392}},
            {"ref": ACME["ref"] + "/registered_office/1", "title": "Level 1", "kind": "busy-address", "text": "a busy address: 392 companies",
             "evidence": {"companies": 392}}]
    f = rule("shared_office")(company(hubs=hubs))
    assert f["status"] == "fired" and "1 company(ies)" in f["text"] and "392 companies at it" in f["text"] and "no connection" in f["text"]
    office = it("companies:companies/1/registered_office/1", "company_addresses", title="Level 1", via=ACME["ref"])
    assert rule("shared_office")(company(officers=[office]))["status"] == "clear"
    assert rule("shared_office")(company())["status"] == "blocked"


def test_company_status_reads_the_companys_own_status():
    own = rule("company_status")(company())
    assert own["status"] == "fired" and own["severity"] == "red" and own["scope"] == "entity" and own["citations"] == (ACME["ref"],)
    assert rule("company_status")(report(subject=dict(GOING, via=None)))["status"] == "clear"
    lp = dict(GOING, row=dict(GOING["row"], entity_type="NZ Limited Partnership"))
    assert "limited partners" in rule("company_status")(report(subject=dict(lp, via=None)))["sources_not_held"][0]
    assert rule("officers_of_record")(report(subject=dict(lp, via=None)))["status"] == "blocked"


def test_a_filed_row_that_takes_a_persons_group_is_read_as_that_person():
    don = it("party_returns:x/A/1", "party_return_donors", title="Jane DOE · $5,000")
    adopted = report(subject=don, web=[GOING, CO_A], gazette=[LIQ])
    adopted["group"] = {"built": True, "size": 3, "contested": False, "omitted": 0, "via": PERSON["ref"]}
    assert rule("insolvency_notices")(adopted)["status"] == "fired" and rule("conflict_web")(adopted)["status"] == "fired"
    assert "compare the 3 name(s)" in rule("client_overlap")(adopted)["text"]
    alone = report(subject=don, web=[ACME, CO_A], gazette=[LIQ])
    assert rule("conflict_web")(alone)["status"] == "blocked" and "figure row" in rule("conflict_web")(alone)["text"]


def test_the_registers_not_held_block_and_never_clear():
    for name in ALWAYS_BLOCKED:
        for r in (person(), company(), report()):
            assert rule(name)(r)["status"] == "blocked", name
    assert "the corpus holds a part" in rule("court_judgments")(person())["text"]
    assert any("Disciplinary Tribunal" in x for x in rule("disciplinary_findings")(person())["sources_not_held"])
    assert "pub.gazette_possessions" in rule("mortgagee_possession")(person())["sources_held"][0]


def test_namesake_exposure_declares_the_report_partial_past_fifty():
    r = report(identity=[dict(NAMESAKE, ref=f"companies:companies/{i}/director/q") for i in range(55)])
    f = rule("namesake_exposure")(r)
    assert f["status"] == "fired" and f["severity"] == "amber" and "partial" in f["text"] and "conflict search" in f["text"]
    assert rule("namesake_exposure")(report())["status"] == "clear"


# the Charities Register (card the-legal-template-can-now-read-the-charities-register)
CHARITY = it("charities:charities/CC1", "charities", title="ACME TRUST", statement="ACME TRUST: registered charity CC1, Registered; Trust",
             row={"key": "charities/CC1", "status": "Registered", "nzbn": "1"}, via=ACME["ref"])
TRUSTEE = it("charities:charities/CC1/officer/1", "charity_officers", title="John SMITH", via=CHARITY["ref"],
             statement="John SMITH: Trustee of ACME TRUST (Qualified; disqualified as the register states it: False)",
             row={"charity_key": "charities/CC1", "status": "Qualified", "disqualified": False})
BANNED = dict(TRUSTEE, ref="charities:charities/CC1/officer/2", title="Ann BLOGGS", row=dict(TRUSTEE["row"], status="Disqualified", disqualified=True),
              statement="Ann BLOGGS: Trustee of ACME TRUST (Disqualified; disqualified as the register states it: True)")
BY_NAME = it("charities:charities/CC9/officer/7", "charity_officers", grade="near", title="Jane Mary DOE", via=PERSON["ref"],
             reason="no link joins the Charities Register's officers to any other row yet, so this officer row is matched to the subject by name",
             statement="Jane Mary DOE: Treasurer of A CLUB TRUST (Past; disqualified as the register states it: False)",
             row={"charity_key": "charities/CC9", "status": "Past", "disqualified": False})
BY_NAME["rule"] = "same-name"
BY_NAME_BANNED = dict(BY_NAME, ref="charities:charities/CC9/officer/8", row=dict(BY_NAME["row"], status="Removed as Disqualified", disqualified=True),
                      statement="Jane Mary DOE: Treasurer of A CLUB TRUST (Removed as Disqualified; disqualified as the register states it: True)")
READS = {"reads": [{"view": v} for v in ("companies", "directors", "society_officers", "charities", "charity_officers", "charity_returns")]}


def test_the_charity_flags_read_the_register_by_name_and_by_number():
    marks, roles = rule("charity_integrity_marks"), rule("charity_officer_roles")
    assert "CHARITIES_NOT_HELD" not in open(os.path.join(HERE, "rules.py"), encoding="utf-8").read()
    # a person: the rows carrying the person's name are near, so a mark on one is amber, never red
    f = marks(dict(report(money=[BY_NAME_BANNED]), template=READS))
    assert f["status"] == "fired" and f["severity"] == "amber" and f["scope"] == "near" and BY_NAME_BANNED["ref"] in f["citations"], f
    assert "Removed as Disqualified" in f["text"] and "a namesake's until a rule confirms it" in f["text"]
    f = roles(dict(report(money=[BY_NAME]), template=READS))
    assert f["status"] == "fired" and f["severity"] == "info" and "carry the person's name, near" in f["text"] and BY_NAME["ref"] in f["citations"]
    # a row a person rule joins (no item rule, confirmed, from the subject's own row) is the person's, never a false clear; a row met on a charity is not
    joined = dict(BY_NAME, grade="confirmed", rule=None, reason=None)
    f = roles(dict(report(money=[joined]), template=READS))
    assert f["status"] == "fired" and f["scope"] == "subject" and "confirmed to the person" in f["text"] and joined["ref"] in f["citations"], f
    beside = dict(BY_NAME, rule=None, via="charities:charities/CC9")
    assert roles(dict(report(money=[beside]), template=READS))["status"] == "clear"
    # nothing found under the person's name: clear, naming the register it was read in
    f = marks(dict(report(), template=READS))
    assert f["status"] == "clear" and any("pub.charity_officers" in x for x in f["sources_held"]), f
    assert roles(dict(report(), template=READS))["status"] == "clear"
    # a clear needs the name looked up: a holder's row is not looked up, a skipped view or rows past the limit are not read
    holder = it("companies:companies/1/shareholder/a", "shareholders", title="Jane Mary DOE")
    assert marks(dict(report(subject=holder), template=READS))["status"] == "blocked"
    skipped = dict(report(), template=READS)
    skipped["walk"] = dict(skipped["walk"], skipped=["charity_officers"])
    assert marks(skipped)["status"] == "blocked" and roles(skipped)["status"] == "blocked"
    left = dict(report(), template=READS)
    left["sections"][ORDER.index("money")].update(omitted=4, omitted_views=["charity_officers"])
    assert marks(left)["status"] == "blocked"
    # a company: its charity by business number is confirmed, and a mark on an officer of it is amber
    f = marks(dict(company(money=[CHARITY, TRUSTEE, BANNED]), template=READS))
    assert f["status"] == "fired" and f["severity"] == "amber" and f["citations"] == (BANNED["ref"],), f
    f = roles(dict(company(money=[CHARITY, TRUSTEE]), template=READS))
    assert f["status"] == "fired" and "the company's charity by its business number" in f["text"] and "1 officer row(s) on it" in f["text"]
    assert CHARITY["ref"] in f["citations"]
    f = marks(dict(company(money=[CHARITY, TRUSTEE]), template=READS))
    assert f["status"] == "blocked" and "carry no disqualified mark" in f["text"], "no clear while the officers were not followed"
    for r in (company(money=[CHARITY, TRUSTEE, BANNED]), report(money=[BY_NAME_BANNED])):
        for fn in (marks, roles):
            assert not CAUSE.search(fn(dict(r, template=READS))["text"])


def test_money_reads_only_confirmed_rows():
    don = it("party_returns:x/A/1", "party_return_donors", grade="near", title="ACME TRADING LTD · $5,000")
    f = rule("political_money")(report(identity=[don]))
    assert f["status"] == "clear" and "namesakes" in f["text"]
    assert rule("political_money")(report(money=[dict(don, grade="confirmed")]))["status"] == "fired"


def test_the_presentation_rules_hold_on_every_flag_from_every_start(held):
    """The shape's own check (rule 9 and rule 3 on fired flags), run on the
    flags each start produces, as the builder runs it on a finished report."""
    for r in (person(), company(gazette=[LIQ]), report(), report(subject=it("societies:societies/9", "societies", title="A CLUB"))):
        r["flags"] = flags_of(R, r)
        for s in r["sections"]:
            for x in s["items"]:
                x.setdefault("cite", 1)
        problems = [p for p in CONTRACT.presentation_problems(r) if p.startswith("flag ")]
        assert problems == [], problems


def test_the_rules_file_imports_nothing_of_the_shape():
    src = inspect.getsource(R)
    assert not re.search(r"^\s*(from|import) products", src, re.M)



def test_a_regulators_listing_naming_the_subject_fires_and_a_namesakes_is_amber_never_the_subjects():
    conf = it("commerce_commission:commerce_commission/1/party/1", "commerce_commission_parties", title="ACME TRADING LIMITED",
              statement="ACME TRADING LIMITED: a party named in a listing", dates="listed 3 March 2024")
    f = rule("comcom_coverage")(report(regulators=[conf]))
    assert f["status"] == "fired" and f["severity"] == "amber" and "listed 3 March 2024" in f["text"] and f["citations"] == (conf["ref"],)
    assert "never a cause" in f["text"]
    n = rule("comcom_coverage")(report(regulators=[dict(conf, grade="near")]))
    assert n["status"] == "fired" and n["severity"] == "amber" and "nothing in a namesake's listing is the entity's" in n["text"]
    hidden = rule("comcom_coverage")(report(regulators=[dict(conf, suppressed=True)]))
    assert hidden["status"] != "fired" and "ACME" not in hidden["text"], "a name the regulator withheld is never shown or counted"
    assert rule("comcom_coverage")(person())["status"] == "clear" and "as it lists them today" in rule("comcom_coverage")(person())["text"]


def test_officers_of_record_counts_the_business_number_registers_roles_no_file_holds_and_never_clears_on_them():
    me = dict(ACME, via=None)
    past = it("companies:companies/1/role/2/aa", "company_lookup_roles", title="John ROE · Director", via=ACME["ref"],
              dates="from 16 May 2002; to 14 November 2016", row={"ended_on": "2016-11-14", "role_type": "Director"})
    still = it("companies:companies/1/role/3/aa", "company_lookup_roles", title="Ann POE · Director", via=ACME["ref"], row={"ended_on": None})
    f = rule("officers_of_record")(report(subject=me, officers=[past, still]))
    assert "the business-number register states 2 role(s) no monthly file holds, 1 with no end date and 1 ended" in f["text"]
    other = rule("officers_of_record")(report(subject=me, officers=[dict(past, via="companies:companies/99")]))
    assert "business-number register" not in other["text"], "another company's register roles are not the subject's"
    hidden = rule("officers_of_record")(report(subject=me, officers=[dict(past, suppressed=True)]))
    assert "business-number register" not in hidden["text"]


def _past(n, company, suppressed=False):
    return it(f"companies:companies/{company}/role/{n}/aa", "company_lookup_roles", grade="near", title="Jane DOE · Director",
              statement=f"Jane DOE · Director: Director of FAILED {company} LIMITED (INACTIVE), as the business-number register states it",
              dates="from 2 July 2013; to 27 November 2013", via=PERSON["ref"], suppressed=suppressed,
              row={"entity_key": f"companies/{company}", "ended_on": "2013-11-27"}) | {
        "failure": {"status": None, "notice": f"gazette:gazette/2020-x{company}/company/1", "on": "2020-04-24"}}


def test_a_namesakes_past_roles_at_failed_companies_warn_amber_and_a_repeat_needs_two():
    """Arthur, 2 November 2026, option (b)."""
    base = rule("repeat_insolvency")(report())
    one = rule("repeat_insolvency")(report(past_roles=[_past(1, 11)]))
    assert one["status"] == base["status"] and "past role(s)" not in one["text"], "one failed company is not a repeat on its own"
    two = rule("repeat_insolvency")(report(past_roles=[_past(1, 11), _past(2, 12), _past(2, 12)]))
    assert two["status"] == "fired" and two["severity"] == "amber" and two["text"].startswith("2 past role(s)")
    assert "not confirmed to be the subject" in two["text"] and "published 2020-04-24" in two["text"]
    assert "gazette:gazette/2020-x11/company/1" in two["citations"] and f"on its own finding, {base['status']}" in two["text"]
    hidden = rule("repeat_insolvency")(report(past_roles=[_past(1, 11), _past(2, 12, suppressed=True)]))
    assert "past role(s)" not in hidden["text"], "a suppressed name is never counted"


def test_court_judgments_reads_the_corpus_held_and_never_clears():
    """Confirmed party: amber, cited; an officer's case or a namesake's: info, each said for what it is; a judge, counsel, a withheld or
    suppressed name never counts; none: blocked, because the corpus holds a part of the courts' judgments (2 November 2026)."""
    party = it("courts:j1/party/1", "court_judgment_parties", title="Jane Mary DOE", statement="Jane Mary DOE: Applicant in [2024] NZERA 1",
               row={"role": "Applicant"})
    judge = it("courts:j1/person/2", "court_people", title="Jane Mary DOE", statement="Jane Mary DOE: judge", row={"role": "judge"})
    withheld = it("courts:j1/party/3", "court_judgment_parties", title="Jane Mary DOE", row={"withheld": True})
    hidden = it("courts:j1/party/4", "court_judgment_parties", title="Jane Mary DOE", suppressed=True)
    f = rule("court_judgments")(report(courts=[party, judge, withheld, hidden]))
    assert f["status"] == "fired" and f["severity"] == "amber" and f["citations"] == ("courts:j1/party/1",) and "not a finding" in f["text"]
    officer = dict(party, grade="near", rule="through-officer")
    namesake = dict(party, ref="courts:j2/party/1", grade="near")
    f = rule("court_judgments")(company(courts=[officer, namesake]))
    assert f["status"] == "fired" and f["severity"] == "info" and "the officer's, not the entity's" in f["text"] and "namesake" in f["text"]
    for r in (report(courts=[judge, withheld, hidden]), person(), company()):
        g = rule("court_judgments")(r)
        assert g["status"] == "blocked" and "no clear is given" in g["text"] and g["sources_held"] and g["sources_not_held"]


# ── step 8.1 (2 November 2026): the companies file's insolvency appointments, the beside step, the Gazette's appointments ──

#: the companies file's appointments on DELTA: a liquidator after no resolution of solvency, and a solvent winding-up's
FILE_LIQ = it("companies:company_insolvencies/4/1", "company_insolvencies", title="DELTA LIMITED", kind="organisation", via=GOING["ref"],
              dates="appointed 2 March 2024", row={"entity_key": "companies/4", "insolvency_type": "Liquidation", "appointment_type": "Liquidator",
                                                   "appointed_on": "2024-03-02", "resolution_of_solvency": False})
FILE_SOLVENT = dict(FILE_LIQ, ref="companies:company_insolvencies/4/2", row=dict(FILE_LIQ["row"], resolution_of_solvency=True))


def test_the_companies_files_insolvency_appointment_counts_and_a_solvent_winding_up_never_does():
    assert R._liq_view(FILE_LIQ) and not R._liq_view(FILE_SOLVENT) and R._liq_view(LIQ)
    assert R._liq_kind(FILE_LIQ) == "liquidation (the companies file)" and R._liq_kind(LIQ) == "liquidation"
    f = rule("insolvency_notices")(report(web=[GOING], gazette=[FILE_LIQ]))
    assert f["status"] == "fired" and f["citations"] == (FILE_LIQ["ref"],) and "appointed 2 March 2024" in f["text"]
    assert rule("insolvency_notices")(report(web=[GOING], gazette=[FILE_SOLVENT]))["status"] != "fired", "a solvent winding-up is no failure"


def beside(name, company, letter):
    return it(f"{company['ref']}/director/{letter}", "directors", grade="near", title=name, via=company["ref"], entity_title=company["title"],
              reason="a director beside Jane Mary DOE on a company of the officer's", row={"entity_key": company["ref"].split(":", 1)[1]})


def test_from_a_company_shared_boards_reads_who_sat_beside_the_officers_on_their_other_companies():
    two = [through(GAMMA, via=ON_GAMMA["ref"]), through(GOING, via=OFFICER["ref"])]
    on_both = [dict(beside("John SMITH", GAMMA, "z"), beside=True), dict(beside("John SMITH", GOING, "y"), beside=True),
               dict(beside("Mere TAMA", GAMMA, "x"), beside=True)]
    f = rule("shared_boards")(followed(*two, *on_both, buckets=("officers", "beside")))
    assert f["status"] == "fired" and f["scope"] == "near" and "John SMITH on 2 of the officers' other companies" in f["text"]
    assert set(f["citations"]) == {on_both[0]["ref"], on_both[1]["ref"]} and "never confirmed one person" in f["text"]
    c = rule("shared_boards")(followed(*two, on_both[0], on_both[2], buckets=("officers", "beside")))
    assert c["status"] == "clear" and "of 2 name(s)" in c["text"]
    hidden = [dict(x, suppressed=True) for x in on_both[:2]]
    assert rule("shared_boards")(followed(*two, *hidden, buckets=("officers", "beside")))["status"] == "clear", "a suppressed name never counts"
    plain = [dict(x, beside=False) for x in on_both[:2]]
    assert rule("shared_boards")(followed(*two, *plain, buckets=("officers", "beside")))["status"] == "clear", "only the beside step's rows"
    b = rule("shared_boards")(followed(*two, *on_both, omitted=2, buckets=("officers", "beside")))
    assert b["status"] == "fired", "a name seen twice is seen, however many officers were left out"
    assert rule("shared_boards")(followed(*two, on_both[0], omitted=2, buckets=("officers", "beside")))["status"] == "blocked"
    selves = [dict(beside("Jane Mary DOE", GAMMA, "w"), beside=True), dict(beside("Jane Mary DOE", GOING, "v"), beside=True)]
    assert rule("shared_boards")(followed(*two, *selves, buckets=("officers", "beside")))["status"] == "clear", \
        "the company's own officer beside a co-officer elsewhere is the company's own, never a name beside them"


def test_the_registers_read_since_9_november_fire_on_the_subject_amber_on_a_namesake_and_clear_or_block_on_none():
    """Arthur, 9 November 2026: "add those all too". The Insolvency Register and the sanctions lists fire red on the subject; a
    namesake's is amber, nothing in it the subject's; none clears as the register stands. Professional discipline never clears:
    the lawyers' tribunal beyond the courts corpus and the other bodies are not held. An annulled or withheld name is not counted."""
    est = it("insolvency:insolvency/7", "insolvency_people", kind="person", title="Jane DOE", statement="Jane DOE: bankrupt",
             dates="from 3 March 2024")
    f = rule("insolvency_register")(report(insolvency=[est]))
    assert f["status"] == "fired" and f["severity"] == "red" and f["citations"] == (est["ref"],)
    n = rule("insolvency_register")(report(insolvency=[dict(est, grade="near")]))
    assert n["status"] == "fired" and n["severity"] == "amber" and "namesake" in n["text"]
    assert rule("insolvency_register")(report(insolvency=[dict(est, suppressed=True)]))["status"] == "clear"   # annulled: withheld
    assert rule("insolvency_register")(person())["status"] == "clear"
    sl = it("sanctions:sanctions/1", "sanctions_listings", kind="person", grade="near", title="Jane DOE", dates="designated 1 May 2022")
    s = rule("sanctions")(report(sanctions=[sl]))
    assert s["status"] == "fired" and s["severity"] == "amber" and rule("sanctions")(person())["status"] == "clear"
    d = rule("professional_discipline")(person())
    assert d["status"] == "blocked" and any("Disciplinary Tribunal" in x for x in d["sources_not_held"])
    bpb = it("building_practitioners:bpb/1", "building_practitioner_decisions", kind="person", title="Jane DOE", dates="decided 2 June 2025")
    assert rule("professional_discipline")(report(discipline=[bpb]))["status"] == "fired"
    ws = it("worksafe:worksafe/1/party/1", "worksafe_parties", title="ACME TRADING LIMITED", dates="listed 3 March 2024")
    assert rule("other_regulators")(report(regulators=[ws]))["status"] == "fired" and rule("other_regulators")(person())["status"] == "clear"


def test_bankruptcy_clears_only_when_the_links_are_built_and_every_link_was_read():
    r = person()
    assert rule("bankruptcy")(dict(r, walk=dict(r["walk"], links_built=True, links_omitted=0)))["status"] == "clear"
    assert rule("bankruptcy")(dict(r, walk=dict(r["walk"], links_built=False)))["status"] == "blocked"
    assert rule("bankruptcy")(dict(r, walk=dict(r["walk"], links_built=True, links_omitted=3)))["status"] == "blocked"
    near = it("gazette:gazette/2019-ba1/person/1", "gazette_bankruptcies", grade="near", title="SMITH John Alan", reason="the same name")
    f = rule("bankruptcy")(dict(r, sections=[dict(s, items=list(s["items"]) + [near]) if i == 0 else s for i, s in enumerate(r["sections"])]))
    assert (f["status"], f["severity"], f["scope"]) == ("fired", "amber", "near")
    f = rule("bankruptcy")(dict(r, sections=[dict(s, items=list(s["items"]) + [dict(near, grade="confirmed")]) if i == 0 else s
                                             for i, s in enumerate(r["sections"])]))
    assert (f["status"], f["severity"]) == ("fired", "red")


def test_practitioner_repeat_names_one_liquidator_across_the_groups_companies():
    """Folded from agriculture (9 December 2026): one liquidator on two of the group's companies fires amber with each
    company, its date and who appointed them; the Official Assignee never counts; none named on a short walk blocks."""
    a = dict(LIQ, row=dict(LIQ["row"], liquidator_names=["Peter Paul LIQUIDATOR"], appointed_by="shareholders"))
    g = it("gazette:gazette/2023-al2/company/1", "gazette_liquidations", title="GAMMA BUILD LIMITED", dates="appointed 1 August 2023",
           row={"register_key": "companies/3", "liquidator_names": ["PETER PAUL  LIQUIDATOR"], "appointed_by": "court"}, via=GAMMA["ref"])
    f = rule("practitioner_repeat")(report(officers=[ON_GAMMA], web=[ACME, GAMMA], gazette=[a, g]))
    assert f["status"] == "fired" and f["severity"] == "amber" and "on 2 companies" in f["text"]
    assert "appointed by the shareholders" in f["text"] and "appointed by the court" in f["text"]
    oa = [dict(x, row=dict(x["row"], liquidator_names=["Official Assignee"])) for x in (a, g)]
    assert rule("practitioner_repeat")(report(web=[ACME, GAMMA], gazette=oa))["status"] == "clear"
    assert rule("practitioner_repeat")(short(report(web=[ACME, GAMMA], gazette=[LIQ])))["status"] == "blocked"


def test_agency_prosecutions_is_red_only_for_the_defendant_and_never_clears():
    """Folded from agriculture (9 December 2026): MPI on the other side of a judgment; red when the party was the defendant,
    amber when it brought the case, amber for a namesake; none: blocked, because the District Court is held in part."""
    accused = it("courts:j9/party/1", "court_judgment_parties", title="Jane Mary DOE", statement="Jane Mary DOE: Defendant in [2024] NZDC 1",
                 row={"role": "Defendant", "prosecutors": ["Ministry for Primary Industries"]})
    f = rule("agency_prosecutions")(report(courts=[accused]))
    assert f["status"] == "fired" and f["severity"] == "red" and "prosecuted the party" in f["text"]
    applicant = dict(accused, row={"role": "Applicant", "prosecutors": ["Ministry for Primary Industries"]})
    f = rule("agency_prosecutions")(report(courts=[applicant]))
    assert f["severity"] == "amber" and "not the defendant" in f["text"]
    assert rule("agency_prosecutions")(report(courts=[dict(accused, grade="near")]))["severity"] == "amber"
    plain = dict(accused, row={"role": "Defendant"})
    assert rule("agency_prosecutions")(report(courts=[plain]))["status"] == "blocked"
