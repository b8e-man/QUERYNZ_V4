"""The agriculture counterparty template on fixtures: it loads on the shape,
names only published views with their licences, runs its sections in the
credit manager's order, and its rules keep the flag contract: the
counterparty's own register status and Gazette notices are red, a namesake's
amber, a check the walk could not have seen blocked (from a company, its
officers are not followed yet), a removal is not insolvency, dates side by
side and no word of cause or of ownership. Imports nothing of
products.report (the one-way test): the shape is reached through its
command line, and the rules file is loaded by path as the shape loads it."""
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
ORDER = ["identity", "officers", "gazette", "other-companies", "societies", "money", "past-roles", "courts", "not-held"]
#: words that would join two facts as cause or call a holder an owner (the shape's rules 3 and 4 hold the full list on every report)
CAUSE = re.compile(r"\b(because|therefore|due to|as a result|led to|linked to|connected to|associated with|controls?|behind|owners?|owns|owned|"
                   r"beneficial)\b", re.I)
GAZETTE = {"gazette_prohibitions", "gazette_bankruptcies", "gazette_liquidations", "gazette_company_notices"}


def toml():
    with open(os.path.join(HERE, "template.toml"), "rb") as f:
        return tomllib.load(f)


def rules_module():
    spec = importlib.util.spec_from_file_location("qv4_test_agriculture_rules", os.path.join(HERE, "rules.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


R = rules_module()


def rule(name):
    for r in R.RULES:
        if r.__name__ == name:
            return r
    raise KeyError(name)


# ── the template ────────────────────────────────────────────────────────────

def test_the_shape_loads_it_by_name_with_every_view_known_and_every_rule():
    out = subprocess.run([sys.executable, "-m", "products.report", "templates"], cwd=REPO, capture_output=True, text=True, timeout=20)
    assert out.returncode == 0, out.stderr
    line = [x for x in out.stdout.splitlines() if x.startswith("agriculture ")]
    assert line and HERE in line[0], out.stdout
    t = toml()
    assert f"{len(t['reads'])} views, {len(t['sections'])} sections, {len(R.RULES)} rules" in line[0]


def test_it_names_each_view_once_with_its_licence_and_fewer_than_the_shape():
    t = toml()
    views = [r["view"] for r in t["reads"]]
    assert len(views) == len(set(views)) and t["depth"] == 1
    assert all(r.get("licence") and r.get("attribution") and r.get("refresh") for r in t["reads"])
    with open(os.path.join(REPO, "products", "report", "templates", "subject", "template.toml"), "rb") as f:
        shape = {r["view"] for r in tomllib.load(f)["reads"]}
    assert set(views) < shape, "a use-case template names fewer views than the shape's"
    assert "gazette_appointments" not in views, "no link reaches an appointment: reading it would print a blank that is not a clear"


def test_its_sections_run_in_the_credit_managers_order():
    t = toml()
    assert [s["name"] for s in t["sections"]] == ORDER
    s = {x["name"]: x for x in t["sections"]}
    assert s["identity"]["sources"] == ["near"], "the first section holds the namesakes and nothing confirmed"
    assert not set(s["identity"]["views"]) & GAZETTE, "a near Gazette notice stays in the Gazette section"
    assert "roles" in s["officers"]["sources"], "from a company, its directors and holders are the walk's roles"
    assert "second" not in {x for sec in t["sections"] for x in sec.get("sources", [])}, "co-directors are not the counterparty's record"
    assert set(s["gazette"]["views"]) == GAZETTE | {"company_insolvencies"} and "pointing" in s["gazette"]["sources"]   # 2 November 2026
    assert {"insolvency", "court_coverage"} <= set(s["gazette"]["not_held"]) and {"charities", "charity_officers", "charity_returns"} <= set(s["societies"]["views"])
    assert "named" in s["societies"]["sources"] and not any("charities" in x.get("not_held", []) for x in t["sections"])
    assert {"securities", "linz"} <= set(s["not-held"]["not_held"]) and s["not-held"]["views"] == []
    views = {r["view"] for r in t["reads"]}
    for x in t["sections"]:
        assert set(x["views"]) <= views


def test_the_known_limits_page_exists_and_the_template_states_its_limits():
    with open(os.path.join(HERE, "limits.md"), encoding="utf-8") as f:
        page = f.read()
    assert "namesake" in page and "not a clear" in page and "checkpoint" in page.lower()
    lim = toml()["limits"]
    assert any("namesake" in x for x in lim) and any("not a clear" in x for x in lim) and any("follows each current officer one step" in x for x in lim)


# ── fixtures ────────────────────────────────────────────────────────────────

KIND = {"directors": "person", "shareholders": "person", "society_officers": "person", "gazette_prohibitions": "person",
        "gazette_bankruptcies": "person", "companies": "organisation", "societies": "organisation", "company_addresses": "place",
        "gazette_company_notices": "organisation", "gazette_liquidations": "organisation", "party_return_donors": "figure",
        "charities": "organisation", "charity_officers": "person", "charity_returns": "figure"}


def it(ref, view, grade="confirmed", title="X", statement=None, dates="from 1 January 2020", row=None, via=None, reason=None, suppressed=False,
       kind=None):
    return {"ref": ref, "view": view, "register": ref.split(":", 1)[0], "kind": kind or KIND[view], "title": title,
            "statement": statement or f"{title}: a row", "dates": {"undated": dates == "undated", "text": dates},
            "citation": {"view": view, "key": ref.split(":", 1)[1]}, "cite": 1, "grade": grade,
            "reason": reason if grade == "confirmed" else (reason or "the two rows share a first and last name"),
            "suppressed": suppressed, "row": row or {}, "via": via, "flags": [], "replaced_by": None}


FARM = it("companies:companies/1", "companies", title="HILL FARM LIMITED", statement="HILL FARM LIMITED: Registered LTD, NZBN 1",
          dates="from 3 March 2011; no end filed (in the latest file)",
          row={"key": "companies/1", "nzbn": "1", "status": "Registered", "entity_type": "LTD", "registered_on": "2011-03-03", "in_latest": True})
PERSON = it("companies:companies/1/director/a", "directors", title="Jane Mary DOE", statement="Jane Mary DOE: DIRECTOR of HILL FARM LIMITED",
            dates="from 3 March 2011; no end filed (in the latest file)",
            row={"entity_key": "companies/1", "role_type": "DIRECTOR", "in_latest": True})
DIRECTOR = dict(PERSON, via=FARM["ref"])
HOLDER = it("companies:companies/1/shareholder/b", "shareholders", title="DOE FAMILY TRUSTEE LIMITED", via=FARM["ref"], dates="undated",
            row={"entity_key": "companies/1", "shareholder_type": "company", "in_latest": True})
RECEIVER = it("gazette:gazette/2025-ar1/company/1", "gazette_company_notices", title="HILL FARM LIMITED · receivership", dates="23 July 2025",
              row={"kind": "receivership", "register_key": "companies/1"}, via=FARM["ref"])
REMOVAL = it("gazette:gazette/2024-ar2/company/1", "gazette_company_notices", title="HILL FARM LIMITED · removal", dates="17 December 2024",
             row={"kind": "removal", "register_key": "companies/1"}, via=FARM["ref"])
OTHER = it("companies:companies/2", "companies", title="OLD DAIRY LIMITED", dates="from 1 May 2005; to 2 June 2019",
           row={"key": "companies/2", "status": "In Liquidation", "registered_on": "2005-05-01", "in_latest": True}, via=PERSON["ref"])
OTHER_LIQ = it("gazette:gazette/2018-al1/company/1", "gazette_liquidations", title="Old Dairy Limited", dates="13 July 2018",
               row={"register_key": "companies/2"}, via=OTHER["ref"])
PROHIB = it("gazette:gazette/2022-ot1/prohibition/1", "gazette_prohibitions", title="Jane Mary Doe · prohibition",
            dates="from 22 September 2022; to 22 September 2026", row={"ends_on": "2026-09-22"})


def report(subject=FARM, **sections):
    out = {"found": True, "as_of": "2026-10-20", "subject": subject, "members": [], "flags": [], "hubs": [],
           "group": {"built": True, "size": 1, "contested": False, "omitted": 0},
           "walk": {"links_built": True, "links_omitted": 0, "entities_omitted": 0, "entities_not_expanded": 0}, "sections": []}
    for name in ORDER:
        items = sections.get(name.replace("-", "_"), [])
        out["sections"].append({"name": name, "heading": name, "items": items, "omitted": 0, "blank": None if items else "none found in Gazette notices"})
    return out


def full():
    return report(officers=[DIRECTOR, HOLDER], gazette=[RECEIVER, REMOVAL])


def person(**sections):
    return report(subject=PERSON, **sections)


def test_every_rule_runs_on_bare_and_full_reports_from_each_start_and_no_flag_says_cause_or_owner():
    society = it("societies:societies/9", "societies", title="A FARMERS CLUB INCORPORATED")
    for r in (report(), full(), person(), person(officers=[PERSON], gazette=[OTHER_LIQ, PROHIB], other_companies=[OTHER]), report(subject=society)):
        flags = [f(r) for f in R.RULES]
        assert len({f["rule"] for f in flags}) == len(flags) == len(R.RULES)
        for f in flags:
            assert not CAUSE.search(f["text"]), (f["rule"], f["text"])


def test_the_flag_contract_is_held_at_construction():
    with pytest.raises(ValueError, match="cite"):
        R.flag("r", "0.1", "fired", "red", "x")
    with pytest.raises(ValueError, match="sources"):
        R.flag("r", "0.1", "clear", "red", "x")
    with pytest.raises(ValueError, match="why"):
        R.flag("r", "0.1", "blocked", "red", "")


def test_register_status_reads_the_counterpartys_own_status():
    assert rule("register_status")(report())["status"] == "clear"
    for status, sev in (("In Receivership", "red"), ("Removed", "red"), ("In Liquidation and Receivership", "red"), ("deregistered", "red")):
        f = rule("register_status")(report(subject=dict(FARM, row=dict(FARM["row"], status=status))))
        assert f["status"] == "fired" and f["severity"] == sev and status in f["text"] and f["citations"] == (FARM["ref"],)
    gone = rule("register_status")(report(subject=dict(FARM, row=dict(FARM["row"], in_latest=False))))
    assert gone["status"] == "fired" and gone["severity"] == "amber"
    assert rule("register_status")(person())["status"] == "blocked", "a sole trader's business-number entry is not held"
    lp = rule("register_status")(report(subject=dict(FARM, row=dict(FARM["row"], entity_type="NZ Limited Partnership"))))
    assert lp["status"] == "clear" and any("partners" in x for x in lp["sources_not_held"])


def test_an_insolvency_notice_on_the_counterparty_is_red_and_a_removal_is_not_insolvency():
    f = rule("entity_insolvency")(full())
    assert f["status"] == "fired" and f["severity"] == "red" and f["citations"] == (RECEIVER["ref"],) and "23 July 2025" in f["text"]
    only_removal = report(officers=[DIRECTOR], gazette=[REMOVAL])
    assert rule("entity_insolvency")(only_removal)["status"] == "clear"
    rm = rule("register_removals")(only_removal)
    assert rm["status"] == "fired" and rm["severity"] == "amber" and "17 December 2024" in rm["text"]


def test_from_a_company_the_officers_checks_are_blocked_never_clear():
    r = full()
    for name in ("officer_group_insolvency", "prohibition", "other_companies", "charity_officer_roles", "practitioner_repeat", "bankruptcy"):
        f = rule(name)(r)
        assert f["status"] == "blocked", (name, f)
    assert "no clear is given" in rule("prohibition")(r)["text"]   # its officers not followed (2 November 2026)


def test_from_a_person_the_companies_notices_sit_beside_the_persons_dates_and_are_red():
    r = person(officers=[PERSON], gazette=[OTHER_LIQ], other_companies=[OTHER])
    f = rule("officer_group_insolvency")(r)
    assert f["status"] == "fired" and f["severity"] == "red" and "13 July 2018" in f["text"]
    assert rule("entity_insolvency")(r)["status"] == "clear"
    oc = rule("other_companies")(r)
    assert oc["status"] == "fired" and oc["severity"] == "amber" and "In Liquidation" in oc["text"] and oc["citations"] == (OTHER["ref"],)
    assert rule("practitioner_repeat")(r)["status"] == "blocked", "the practitioners' names are not reached from a notice"


def test_a_namesakes_notice_is_amber_and_says_so():
    near_liq = dict(OTHER_LIQ, grade="near", reason="reached through a near link: the two rows share a first and last name")
    f = rule("officer_group_insolvency")(person(gazette=[near_liq], other_companies=[dict(OTHER, grade="near")]))
    assert f["status"] == "fired" and f["severity"] == "amber" and f["scope"] == "near" and "namesake" in f["text"]


def test_a_walk_that_stopped_short_gives_no_clear_on_the_companies_it_did_not_read():
    r = person(other_companies=[dict(OTHER, row=dict(OTHER["row"], status="Registered"))])
    r["walk"]["entities_not_expanded"] = 3
    assert rule("officer_group_insolvency")(r)["status"] == "blocked"
    assert rule("other_companies")(r)["status"] == "blocked"
    assert rule("practitioner_repeat")(r)["status"] == "blocked"


def test_a_prohibition_confirmed_is_red_with_its_force_and_a_revoked_one_is_never_counted():
    f = rule("prohibition")(person(gazette=[PROHIB]))
    assert f["status"] == "fired" and f["severity"] == "red" and "ended before 2026-10-20" in f["text"]
    assert rule("prohibition")(person(gazette=[dict(PROHIB, grade="near")]))["severity"] == "amber"
    f = rule("prohibition")(person(gazette=[dict(PROHIB, suppressed=True)]))
    assert f["status"] == "clear" and PROHIB["ref"] not in f["citations"]
    r = person()
    r["walk"]["links_omitted"] = 4
    assert rule("prohibition")(r)["status"] == "blocked"


def test_officers_of_record_flags_a_going_company_with_no_current_director_but_not_a_partnership_or_a_removed_one():
    ended = dict(DIRECTOR, row=dict(DIRECTOR["row"], ended_on="2020-01-01"))
    f = rule("officers_of_record")(report(officers=[ended]))
    assert f["status"] == "fired" and f["severity"] == "amber"
    assert rule("officers_of_record")(report(officers=[DIRECTOR]))["status"] == "clear"
    lp = report(subject=dict(FARM, row=dict(FARM["row"], entity_type="NZ Limited Partnership")))
    assert rule("officers_of_record")(lp)["status"] == "blocked"
    removed = report(subject=dict(FARM, row=dict(FARM["row"], status="Removed")), officers=[ended])
    assert rule("officers_of_record")(removed)["status"] == "clear"


def test_a_company_holder_and_a_nominee_are_flagged_and_never_called_owners():
    f = rule("company_holders")(full())
    assert f["status"] == "fired" and f["citations"] == (HOLDER["ref"],) and not CAUSE.search(f["text"])
    r = full()
    r["hubs"] = [{"ref": HOLDER["ref"], "title": HOLDER["title"], "kind": "nominee", "text": "a nominee: never as an owner", "evidence": "x"},
                 {"ref": FARM["ref"], "title": FARM["title"], "kind": "busy-address", "text": "a busy address", "evidence": {"companies": 497}}]
    h = rule("hubs_met")(r)
    assert h["status"] == "fired" and "497" in h["text"] and "holder of record for others" in h["text"] and not CAUSE.search(h["text"])
    assert rule("hubs_met")(report())["status"] == "clear"


def test_young_entity_reads_the_counterpartys_own_registration_date():
    young = dict(FARM, row=dict(FARM["row"], registered_on="2025-06-27"))
    f = rule("young_entity")(report(subject=young))
    assert f["status"] == "fired" and "2025-06-27" in f["text"]
    assert rule("young_entity")(report())["status"] == "clear"


def test_a_society_start_does_not_count_its_own_officers_as_the_counterpartys_roles():
    soc = it("societies:societies/9", "societies", title="A FARMERS CLUB INCORPORATED")
    off = it("societies:societies/9/officer/1", "society_officers", via=soc["ref"])
    r = report(subject=soc, societies=[off])
    assert rule("charity_officer_roles")(r)["status"] == "blocked"
    assert rule("register_status")(r)["status"] == "blocked" and "an organisation row" in rule("register_status")(r)["text"]
    assert rule("charity_officer_roles")(person(societies=[dict(off, via=None)]))["status"] == "fired"


# the Charities Register (card the-agriculture-template-can-now-read-the-charities-register)
CHARITY = it("charities:charities/CC1", "charities", title="ACME TRUST", statement="ACME TRUST: registered charity CC1, Registered; Trust",
             row={"key": "charities/CC1", "status": "Registered", "nzbn": "1"}, via=FARM["ref"])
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
    f = marks(dict(person(societies=[BY_NAME_BANNED]), template=READS))
    assert f["status"] == "fired" and f["severity"] == "amber" and f["scope"] == "near" and BY_NAME_BANNED["ref"] in f["citations"], f
    assert "Removed as Disqualified" in f["text"] and "a namesake's until a rule confirms it" in f["text"]
    f = roles(dict(person(societies=[BY_NAME]), template=READS))
    assert f["status"] == "fired" and f["severity"] == "info" and "carry the person's name, near" in f["text"] and BY_NAME["ref"] in f["citations"]
    # a row a person rule joins (no item rule, confirmed, from the subject's own row) is the person's, never a false clear; a row met on a charity is not
    joined = dict(BY_NAME, grade="confirmed", rule=None, reason=None)
    f = roles(dict(person(societies=[joined]), template=READS))
    assert f["status"] == "fired" and f["scope"] == "subject" and "confirmed to the person" in f["text"] and joined["ref"] in f["citations"], f
    beside = dict(BY_NAME, rule=None, via="charities:charities/CC9")
    assert roles(dict(person(societies=[beside]), template=READS))["status"] == "clear"
    # nothing found under the person's name: clear, naming the register it was read in
    f = marks(dict(person(), template=READS))
    assert f["status"] == "clear" and any("pub.charity_officers" in x for x in f["sources_held"]), f
    assert roles(dict(person(), template=READS))["status"] == "clear"
    # a clear needs the name looked up: a holder's row is not looked up, a skipped view or rows past the limit are not read
    holder = it("companies:companies/1/shareholder/a", "shareholders", title="Jane Mary DOE")
    assert marks(dict(report(subject=holder), template=READS))["status"] == "blocked"
    skipped = dict(person(), template=READS)
    skipped["walk"] = dict(skipped["walk"], skipped=["charity_officers"])
    assert marks(skipped)["status"] == "blocked" and roles(skipped)["status"] == "blocked"
    left = dict(person(), template=READS)
    left["sections"][ORDER.index("societies")].update(omitted=4, omitted_views=["charity_officers"])
    assert marks(left)["status"] == "blocked"
    # a company: its charity by business number is confirmed, and a mark on an officer of it is red
    f = marks(dict(report(societies=[CHARITY, TRUSTEE, BANNED]), template=READS))
    assert f["status"] == "fired" and f["severity"] == "red" and f["citations"] == (BANNED["ref"],), f
    f = roles(dict(report(societies=[CHARITY, TRUSTEE]), template=READS))
    assert f["status"] == "fired" and "the company's charity by its business number" in f["text"] and "1 officer row(s) on it" in f["text"]
    assert CHARITY["ref"] in f["citations"]
    f = marks(dict(report(societies=[CHARITY, TRUSTEE]), template=READS))
    assert f["status"] == "blocked" and "carry no disqualified mark" in f["text"], "its directors' own charity rows are not read from a company"
    for r in (report(societies=[CHARITY, TRUSTEE, BANNED]), person(societies=[BY_NAME_BANNED])):
        for fn in (marks, roles):
            assert not CAUSE.search(fn(dict(r, template=READS))["text"])


def test_money_reads_only_confirmed_rows_and_names_the_namesakes():
    don = it("party_returns:x/A/1", "party_return_donors", grade="near", title="HILL FARM LTD · $5,000")
    f = rule("political_money")(report(identity=[don]))
    assert f["status"] == "clear" and "namesakes" in f["text"]
    assert rule("political_money")(report(money=[dict(don, grade="confirmed")]))["status"] == "fired"


def test_mpi_is_blocked_while_not_held():
    assert rule("mpi_coverage")(person())["status"] == "blocked"


def test_identity_is_amber_on_a_contested_group():
    r = person()
    r["group"].update(contested=True, size=7)
    assert rule("identity")(r)["severity"] == "amber"
    assert rule("identity")(report())["status"] == "clear" and "NZBN 1" in rule("identity")(report())["text"]


def test_the_rules_file_imports_nothing_of_the_shape():
    src = inspect.getsource(R)
    assert not re.search(r"^\s*(from|import) products", src, re.M)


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
