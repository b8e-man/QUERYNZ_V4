"""Products: the use cases in Panoptic, use case 2 first (Arthur, 9 December 2026)."""
from products.board import panoptic as P
from products.board.panoptic import products as PR


def test_the_products_drop_down_follows_feeds_and_holds_use_case_2_first():
    ds, _ = P.domains()
    html = P.row(ds, "courts")
    assert html.index("po-feeds") < html.index(">Products") < html.index('data-d="watchlist"')
    assert PR.PRODUCTS[0][:2] == ("legal", "2 and 3")
    assert 'href="/panoptic/products/legal"' in html and "2 and 3 · Organisation Deep Search" in html
    assert "Products · use cases 2 and 3" in P.row(ds, "products/legal")


def test_the_reports_links_stay_on_the_product_page_without_the_template():
    body = ('<a href="/subject-report?ref=companies%3Acompanies%2F1&amp;template=legal&amp;since=2026-01-01">x</a>'
            '<form action="/subject-report">')
    out = PR.kept_here(body, "legal")
    assert 'href="/panoptic/products/legal?ref=companies%3Acompanies%2F1&amp;since=2026-01-01"' in out
    assert 'action="/panoptic/products/legal"' in out and "template" not in out


def test_an_empty_product_page_asks_for_a_name_and_reads_nothing():
    html = PR.page(None, "legal", {})
    assert "Panoptic · Organisation Deep Search" in html and "use cases 2 and 3" in html and "Type a name" in html


def test_the_page_opens_with_who_it_is_for_folded():
    html = PR.page(None, "legal", {})
    assert html.index('<details class="pr-about">') < html.index('<form class="pr-find"')
    assert "Who this is for, and the problem it solves" in html and "Law firms" in html and "Banks and other lenders" in html and "Rural suppliers" not in html and "never says there is no conflict" in html


def test_the_report_names_its_party_first():
    h = PR.subject_head({"ref": "companies:companies/9429000023795", "subject": {
        "title": "THE WAREHOUSE LIMITED", "kind": "organisation", "ref": "companies:companies/9429000023795",
        "statement": "THE WAREHOUSE LIMITED: Registered LTD, NZBN 9429000023795", "dates": {"start": "1982-12-08"}}})
    assert "This report is about" in h and "<h2>THE WAREHOUSE LIMITED</h2>" in h
    assert "Registered LTD, NZBN 9429000023795 · registered Dec 1982" in h and "its dossier" in h


def test_the_ppsr_is_a_mock_up_that_says_pending():
    h = PR.subject_head({"subject": {"title": "X LIMITED", "kind": "organisation", "ref": "companies:companies/1"}})
    assert '<details class="pr-ppsr"><summary>Search the Personal Property Securities Register</summary>' in h
    assert h.count("<p>Feature pending.</p>") == 2 and "Credit report" in h and "Criminal record check" in h
    assert h.count("that can be connected to this report") == 2   # the paid searches (Arthur, 10 December 2026)
    assert "watch-list screening" in h and "vehicle" not in h


def test_a_report_asks_for_its_company_and_its_people_s_own_companies_only():
    # Arthur, 10 December 2026: past directors asked for at report time
    from products.board.panoptic import products as P
    r = {"subject": {"ref": "companies:companies/9429047814448"}, "sections": [{"items": [
        {"view": "directors", "through": "directors:a", "row": {"entity_key": "companies/9429033790923"}},
        {"view": "shareholders", "through": "directors:a", "row": {"entity_key": "companies/9429033790923"}},
        {"view": "directors", "through": "directors:a", "near_link": True, "row": {"entity_key": "companies/1"}},
        {"view": "directors", "row": {"entity_key": "companies/9429000000002"}}]}]}
    assert P.history_nzbns(r) == ["9429047814448", "9429033790923"]


def test_the_connected_parties_csv_carries_names_roles_and_dates_and_no_address():
    # Arthur, 10 December 2026: "a csv of connected parties with only the information the law firm needs"
    import datetime as dt
    from products.board.panoptic import products as P
    s = "companies:companies/1"
    r = {"subject": {"ref": s, "title": "PARTY LIMITED"}, "sections": [{"items": [
        {"ref": "directors:a", "view": "directors", "via": s, "title": "Jane DOE", "entity_title": "PARTY LIMITED",
         "kind": "person", "grade": "confirmed", "row": {"appointed_on": dt.date(2013, 1, 9), "in_latest": True}},
        {"ref": "directors:b", "view": "directors", "via": "companies:companies/2", "through": "directors:a",
         "title": "Jane DOE", "entity_title": "OTHER LIMITED", "kind": "person", "grade": "confirmed",
         "row": {"appointed_on": dt.date(2010, 1, 1), "ended_on": dt.date(2015, 1, 1), "in_latest": False}},
        {"ref": "directors:c", "view": "directors", "through": "directors:a", "near_link": True, "title": "Jane DOE",
         "entity_title": "NAMESAKE LIMITED", "kind": "person", "row": {}},
        {"ref": "directors:d", "view": "directors", "via": s, "suppressed": True, "title": "", "row": {}},
        {"ref": "company_addresses:x", "view": "company_addresses", "title": "1 Some Street", "row": {}}]}]}
    text = P.parties_csv(r).decode("utf-8-sig")
    lines = text.strip().splitlines()
    assert lines[0].startswith("Name,Person or organisation,Role") and lines[1].startswith("PARTY LIMITED")
    assert "the party's own director,2013-01-09,,yes,confirmed" in text
    assert "OTHER LIMITED,\"through Jane DOE, an officer of the party\",2010-01-01,2015-01-01,no,confirmed" in text
    assert "NAMESAKE LIMITED" in text and "same name only" in text
    assert "Some Street" not in text and len(lines) == 5        # a header and four rows: no address, the suppressed name left out


def test_the_farm_business_search_is_its_own_product_and_leaves_the_organisation_search_alone():
    # Arthur, 10 December 2026: "carve this out as a second product" and "dont pollute the current interface"
    from products.board.panoptic import products as P
    assert P.BY_KEY["farm"][1:] == ("4", "Farm Business Deep Search", "agriculture")
    assert "farm" not in " ".join(P.ABOUT["legal"]["who"]).lower()
    assert any("trust" in x for x in P.ABOUT["farm"]["problem"])
    assert any("4 · Farm Business Deep Search" in x for x in P.menu_items())
