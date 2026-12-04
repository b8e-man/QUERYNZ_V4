"""The Gazette split (Arthur, 5 December 2026): the company notices on the Companies page's Gazette tab, the rest on the
Gazette page; each notice on exactly one."""
import datetime as dt

from products.board.panoptic import companies, gazette as G

D = dt.date(2026, 12, 1)


def test_the_gazette_page_leaves_out_the_company_notices_and_the_tab_takes_only_them():
    rest, p1 = G.query(D, D, {}, 10)
    comp, p2 = G.query(D, D, {}, 10, G.COMPANIES)
    assert f"not {G.COMPANY}" in rest and f"not {G.COMPANY}" not in comp and G.COMPANY in comp
    assert list(G.COMPANY_FAMILIES) in p1 and list(G.COMPANY_FAMILIES) in p2
    assert "gazette-director-prohibition" in G.COMPANY and "insolvency:" in G.COMPANY


def test_companies_has_a_gazette_tab_drawing_the_company_notices():
    (key, label, tab), = companies.DOMAIN.tabs
    assert (key, label, companies.DOMAIN.tab_label) == ("gazette", "Gazette", "Register")
    assert tab is G.COMPANY_TAB and tab.key == "companies"
    assert all(s.startswith("Insolvency:") or s in ("Companies: other", "Overseas company", "General", "Government")
               for s in tab.sections)
    assert not any(s.startswith("Insolvency:") or s in ("Companies: other", "Overseas company") for s in G.DOMAIN.sections)
