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


def test_replace_swaps_each_section_from_its_heading_to_the_next():
    body = ("<h3>Subject</h3>x<h3>Its officers and holders of record, with their dates <span>1</span></h3>STALE1"
            "<h3>The companies those people share, with dates: the conflict web</h3>STALE2<h3>The Gazette</h3>g")
    rep = {"subject": {"title": "ACME LIMITED"}, "sections": [
        {"name": "officers", "heading": "Its officers and holders of record, with their dates", "items": officer_items()},
        {"name": "web", "heading": "The companies those people share, with dates: the conflict web", "items": []}]}
    out = R.replace(body, rep)
    assert "STALE" not in out and "Its directors and shareholders" in out and "<h3>The Gazette</h3>g" in out
