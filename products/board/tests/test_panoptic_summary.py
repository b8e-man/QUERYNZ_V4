"""The summary a product's report opens with (Arthur, 9 December 2026)."""
from products.board.panoptic import summary as S


def flag(rule, status, severity, text="t"):
    return {"rule": rule, "status": status, "severity": severity, "text": text}


def report():
    return {"subject": {"title": "ACME LIMITED"},
            "flags": [flag("insolvency-notices", "fired", "red", "a liquidation"), flag("court-judgments", "fired", "amber"),
                      flag("securities-register", "blocked", "info"), flag("sanctions", "clear", "red"),
                      flag("walk-coverage", "fired", "amber", "the walk did not read every company")],
            "sections": [{"name": "officers", "items": [
                {"kind": "person", "title": "Ann SMITH", "dates": {"text": "from 2020"}},
                {"kind": "person", "title": "Bob JONES · Director", "dates": {"end": "2019-01-01", "text": "to 2019"}},
                {"kind": "person", "title": "[name suppressed]", "suppressed": True},
                {"kind": "place", "title": "1 Road"}]},
                {"name": "web", "items": [{"kind": "organisation", "title": "OTHER LIMITED", "rule": "through-officer"},
                                          {"kind": "person", "title": "Ann SMYTH", "rule": "name-only@1"}]}]}


def test_red_flags_come_first_then_the_unchecked_and_the_blind_spots_and_the_clear_last():
    h = S.html(report(), "legal")
    assert "Compare these names" not in h and "Conflict with your own clients" not in h   # removed, 9 December 2026
    order = [h.index(x) for x in ("Red flags", "Liquidation, receivership or administration notices", "Worth a look",
                                  )]
    assert "Checked and nothing found" not in h and "Checked and nothing found (1)" in S.clear_list(report())
    assert "Blind spots" not in h                                # removed from the summary, 9 December 2026
    assert "Could not be checked" not in h                       # removed from the summary, 9 December 2026
    assert order == sorted(order)
    assert "How much of its network was read" not in h          # the report's reach is no red flag, and no longer listed


def test_no_red_flag_is_never_called_a_clear():
    r = report()
    r["flags"] = [f for f in r["flags"] if f["severity"] != "red" or f["status"] != "fired"]
    h = S.html(r, "legal")
    assert "That is not a clear" in h and '<details class="sm-fold"><summary><h3 class="sm-red">Red flags' in h
    assert '<details class="sm-fold"><summary><h3 class="sm-red">' not in S.html(report(), "legal")   # red flags: open


def test_names_grouped_current_former_web_and_spelling_apart_and_a_suppressed_name_never_listed():
    groups = {g: [n for n, _ in rows] for g, rows, _ in S.names_to_compare(report())}
    assert groups["The party"] == ["ACME LIMITED"]
    assert groups["Its directors and shareholders now"] == ["Ann SMITH"]
    assert groups["Its former directors and shareholders"] == ["Bob JONES"]
    assert groups["Other companies its directors sit on"] == ["OTHER LIMITED"]
    assert groups["Only the name matches: probably someone else"] == ["Ann SMYTH"]
    assert "suppressed" not in S.html(report(), "legal")


def test_a_flag_folds_open_to_its_records_each_opening_its_dossier():
    from products.board.panoptic import summary as SM
    liq = {"ref": "gazette:gazette/2020-al1/company/1", "view": "gazette_liquidations", "title": "ACME LIMITED",
           "statement": "ACME LIMITED: liquidation", "dates": {"text": "appointed 13 July 2020"}, "suppressed": False}
    hid = dict(liq, ref="gazette:gazette/2020-al2/company/1", suppressed=True)
    rep = {"subject": {"ref": "companies:companies/1", "title": "ACME LIMITED", "kind": "organisation"},
           "sections": [{"name": "gazette", "items": [liq, hid]}],
           "flags": [{"rule": "insolvency-notices", "status": "fired", "severity": "red", "text": "1 notice: ACME LIMITED",
                      "citations": (liq["ref"], hid["ref"])}]}
    h = SM.html(rep, "legal", None, {}, {})
    assert '<details class="sm-x">' in h and "/panoptic/dossier?d=gazette%3Agazette%2F2020-al1%2Fcompany%2F1" in h
    assert "2020-al2" not in h and "ACME LIMITED: liquidation</a>" in h and "<th>Tied to the party</th>" in h
    assert "A company here has been put into liquidation" in h        # why it matters, in plain words


def test_red_flags_are_defined_under_their_heading():
    h = S.html(report(), "legal")
    assert h.index("A company in liquidation") > h.index("Red flags") and h.index("A company in liquidation") < h.index("Worth a look")


def test_dossier_links_open_in_layered_panes():
    """panoptic.js opens /panoptic/dossier?d=… in a side pane over the page, one on top of another (9 December 2026)."""
    import os
    js = open(os.path.join(os.path.dirname(os.path.dirname(__file__)), "static", "panoptic.js"), encoding="utf-8").read()
    assert 'className = "po-layer"' in js and '"/panoptic/dossier?"' in js and "closeTop" in js


def test_unanswered_checks_are_grouped_by_a_plain_reason_and_context_folds():
    assert S.unknown_why("the walk left 304 link(s) unread past its limit") .startswith("This party is linked to more records")
    assert S.unknown_why("no notice on the companies the walk read, but it stopped before reading every company").startswith("This party")
    assert S.unknown_why("the corpus holds a part of the courts' judgments").startswith("We hold only some court")
    assert S.reach({"rule": "walk-coverage", "text": "x; 157 past the walk's limit, not listed"}).startswith("The report reached more companies than it reads; 157")
    h = S.html(report(), "legal")
    assert "Grouped by the reason" not in h and "Could not be checked" not in h
    assert '<details class="sm-fold" open' not in h


def test_context_sits_in_worth_a_look_and_a_shared_office_is_its_address():
    r = report()
    r["flags"] = [flag("shared-office", "fired", "info", "Level 4, 4 Graham Street · Auckland (429 companies at it); a shared "
                       "office here is no connection between the companies"), flag("court-judgments", "fired", "amber")]
    h = S.html(r, "legal")
    assert "For context" not in h and 'Worth a look <span class="n">2</span>' in h
    assert "<li>Level 4, 4 Graham Street · Auckland (429 companies at it)</li>" in h


def test_a_register_behind_under_three_days_or_never_met_is_not_listed():
    import datetime as dt
    today = dt.date(2026, 12, 9)
    assert S.behind_since("nothing new since 1 Dec 23:13; provider's copy: newest 1 Dec 23:13", today) == dt.date(2026, 12, 1)
    assert S.behind_since("208,535 of 212,464 notices", today) is None
    assert S.behind_since("held since 28 Dec 10:00", today) == dt.date(2025, 12, 28)

    class R:
        def __init__(self, view): self.view = view

    class T:
        reads = (R("companies"), R("councillor_interests"), R("gazette_notices"))
    from products.board import catalogue as cat
    regs = {v: getattr(cat.BY_NAME.get(v), "register", None) for v in ("companies", "councillor_interests", "gazette_notices")}
    lights = {regs["companies"]: ("red", "the fetch gate holds a host since 9 Dec 10:06"),
              regs["councillor_interests"]: ("red", "has not run since 1 Dec 13:04"),
              regs["gazette_notices"]: ("orange", "208,535 of 212,464 notices")}
    got = [r for r, _, _ in S.stale_registers(T(), lights, {}, {"sections": []}, today)]
    assert got == [regs["gazette_notices"]], got           # a day behind: no flag; councillors: none met
    met = {"sections": [{"items": [{"view": "councillor_interests"}]}]}
    assert regs["councillor_interests"] in [r for r, _, _ in S.stale_registers(T(), lights, {}, met, today)]
    assert "banned and disqualified" not in S.html(report(), "legal")


def test_who_runs_it_leads_the_box_and_no_summary_title():
    h = S.html(report(), "legal", lead='<section class="rs-about">Who runs and owns it</section>')
    assert h.startswith('<section class="sm"><h3') and "<h2>Summary</h2>" not in h
    assert h.index("Red flags") < h.index("Worth a look") < h.index("Who runs and owns it")     # flags first, 9 December
    assert "The full report, with every record" not in h


def test_failed_companies_fold_open_to_their_directors_then_their_shareholders():
    # Arthur, 10 December 2026: "list the failed companies and make them expandable to show the people involved.
    # directors first, then shareholders"
    import datetime as dt
    cos = [{"ref": "companies:companies/1", "name": "FAILED ONE LIMITED", "status": "In Liquidation", "removed_on": None,
            "through": ["Jane DOE"],
            "directors": [{"key": "d1", "full_name": "Jane DOE", "role_type": "Director", "appointed_on": dt.date(2013, 1, 9),
                           "ended_on": None, "in_latest": True, "suppressed": False}],
            "shareholders": [{"key": "h1", "name": "HOLDCO LIMITED", "shares": 100, "in_latest": True, "suppressed": False}]}]
    h = S.failed_html(cos)
    assert '<details class="sm-co">' in h and "FAILED ONE LIMITED" in h and "In Liquidation" in h
    assert h.index("Directors") < h.index("Jane DOE</a>") < h.index("Shareholders") < h.index("HOLDCO LIMITED")
    assert "from 9 Jan 2013" in h and "Through Jane DOE" in h


def test_a_report_s_gaps_are_its_blocked_checks_and_its_reach_and_same_name_lines():
    # the Deep Search plan, step 0 (Arthur, 10 December 2026: "as long as the checks are being run that's fine")
    from products.board import state
    r = {"subject": {"ref": "companies:companies/1"}, "flags": [
        {"rule": "repeat-insolvency", "status": "blocked", "severity": "red", "text": "past officers not held"},
        {"rule": "walk-coverage", "status": "fired", "severity": "amber", "text": "157 past this report's limit"},
        {"rule": "namesake-exposure", "status": "fired", "severity": "amber", "text": "3 near records"},
        {"rule": "liquidation", "status": "fired", "severity": "red", "text": "a red flag is not a gap"},
        {"rule": "prohibition", "status": "clear", "severity": "red", "text": "clear"}]}
    got = state.gaps_of(r)
    assert [g[0] for g in got] == ["repeat-insolvency", "walk-coverage", "namesake-exposure"]
    assert got[0][1] == "blocked" and got[1][1] == "fired"
