"""The legal report's officers and conflict-web sections, redrawn short (Arthur, 9 December 2026)."""
from products.board.panoptic import report_sections as R


def officer_items():
    return [
        {"view": "directors", "kind": "person", "title": "Ann SMITH", "ref": "companies:companies/9429000000001/director/a",
         "statement": "Ann SMITH: DIRECTOR of ACME LIMITED", "dates": {"start": "2020-05-01"}},
        {"view": "company_lookup_roles", "kind": "person", "title": "Bob JONES · Director", "ref": "r2",
         "statement": "Bob JONES · Director: Director of ACME LIMITED (INACTIVE), as the business-number register states it",
         "dates": {"start": "2010-01-01", "end": "2019-03-01"}},
        {"view": "shareholders", "kind": "organisation", "title": "HOLDCO LIMITED", "ref": "r3",
         "statement": "HOLDCO LIMITED: shareholder of record in ACME LIMITED, 1,000 shares, active", "dates": {}},
        {"view": "directors", "kind": "person", "title": "[name suppressed]", "suppressed": True, "dates": {}},
        {"view": "company_lookup_holdings", "kind": "organisation", "title": "ACME LIMITED", "ref": "companies:companies/9429000000009/holding/x",
         "statement": "ACME LIMITED: a past holder of record of SUB (NZ) LIMITED (entity), as the business-number register states it",
         "dates": {"start": "2001-04-01"}},
    ]


def test_officers_say_who_now_and_before_with_short_dates_and_never_a_suppressed_name():
    h = R.officers(officer_items(), "ACME LIMITED")
    assert h.index("Directors now") < h.index("Ann SMITH") < h.index("Shareholders now") < h.index("HOLDCO LIMITED")
    assert h.index("Former directors") < h.index("Bob JONES") and "Bob JONES · Director" not in h
    assert "May 2020" in h and "Jan 2010 – Mar 2019" in h and "1,000" in h
    assert "SUB (NZ) LIMITED" in h and "held in the past" in h and "suppressed" not in h
    assert 'href="/panoptic/dossier?d=companies%3Acompanies%2F9429000000009"' in h     # a company opens as the company


def test_the_web_groups_each_directors_companies_and_counts_shared_boards():
    items = [
        {"kind": "organisation", "title": "OTHER LIMITED", "ref": "companies:companies/9429000000002", "rule": "through-officer",
         "statement": "OTHER LIMITED: Registered LTD, NZBN 9429000000002", "dates": {"start": "2015-02-01"},
         "reason": "reached through a person on the subject (Ann SMITH): an officer's other role"},
        {"kind": "person", "title": "Cat LEE", "ref": "r5", "rule": "beside-officer", "statement": "Cat LEE: DIRECTOR of OTHER LIMITED"},
        {"kind": "person", "title": "Cat LEE", "ref": "r6", "rule": "beside-officer", "statement": "Cat LEE: DIRECTOR of THIRD (NZ) LIMITED"},
        {"kind": "person", "title": "Dan WU", "ref": "r7", "rule": "beside-officer", "statement": "Dan WU: DIRECTOR of OTHER LIMITED"},
        {"kind": "person", "title": "Ann SMYTH", "ref": "r8", "rule": "name-only@1", "dates": {}},
    ]
    h = R.web(items)
    assert "Ann SMITH is also on" in h and "OTHER LIMITED" in h and "Registered" in h and "Feb 2015" in h
    assert "Cat LEE" in h and "THIRD (NZ) LIMITED" in h and "Dan WU" not in h      # one shared board is not listed
    assert h.index("probably someone else") < h.index("Ann SMYTH")


def test_the_full_report_says_every_check_in_words_and_names_the_empty_registers_in_one_line():
    rep = {"subject": {"title": "ACME LIMITED", "statement": "ACME LIMITED: Registered LTD, NZBN 1", "dates": {}},
           "flags": [{"rule": "sanctions", "status": "clear", "severity": "red", "text": "no listing"},
                     {"rule": "insolvency-notices", "status": "fired", "severity": "red", "text": "a liquidation"}],
           "sections": [{"name": "officers", "heading": "h", "items": officer_items()},
                        {"name": "gazette", "heading": "g", "items": [
                            {"statement": "ACME LIMITED · removal: intention to remove", "grade": "confirmed",
                             "ref": "gazette:gazette/1", "dates": {"published": "2023-12-06"}}]},
                        {"name": "sanctions", "heading": "s", "items": []},
                        {"name": "courts", "heading": "c", "items": []}]}
    top = R.found(rep)
    assert top.startswith('<section class="rs-found"><h2 class="rs-h">Records found</h2>')
    h = top + R.body(rep, "<h3>Citations</h3><ol><li>src</li></ol>")
    assert "@0.1" not in h and "fired" not in h.lower().replace("res-fired", "")
    assert h.index("Records found") < h.index("Searched, nothing found") < h.index("Every check")
    assert '<details class="sm-fold"><summary><h3>Every check</h3></summary>' in h   # folded, 9 December 2026
    assert "Sanctions lists" in h and "Searched, nothing found" in h and "Court judgments" in h
    assert "ACME LIMITED · removal: intention to remove" in h and "published Dec 2023" in h and "the party&#x27;s own" in h
    assert "<summary>Sources</summary><ol><li>src</li></ol>" in h


def test_a_record_link_names_the_dossier_its_view_not_its_register():
    """The report names a record by register (charities:…); the dossier opens it by view (charity_officers:…)."""
    from products.board.panoptic import report_sections as RS
    RS.bind({"sections": [{"items": [{"ref": "charities:charities/officers/1", "view": "charity_officers"}]}],
             "subject": {"ref": "companies:companies/1", "view": "companies"}})
    assert "d=charity_officers%3Acharities%2Fofficers%2F1" in RS._link("X", "charities:charities/officers/1")
    assert "d=companies%3Acompanies%2F1" in RS._link("Y", "companies:companies/1")
