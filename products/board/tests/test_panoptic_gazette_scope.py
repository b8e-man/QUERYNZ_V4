"""The Gazette page carries every notice (Arthur, 7 December 2026: "get rid of the gazette tab of the companies view
and let that stuff display in the gazette view"); the Companies page has no Gazette tab."""
import datetime as dt

from products.board.panoptic import companies, gazette as G

D = dt.date(2026, 12, 1)


def test_the_gazette_page_takes_every_notice_the_company_ones_included():
    sql, params = G.query(D, D, {}, 10)
    assert G.COMPANY not in sql and list(G.COMPANY_FAMILIES) not in params
    comp, _ = G.query(D, D, {}, 10, G.COMPANIES)
    assert G.COMPANY in comp and f"not {G.COMPANY}" not in comp, "the companies scope still draws only theirs"
    assert any(s.startswith("Insolvency:") for s in G.DOMAIN.sections)


def test_companies_has_no_gazette_tab():
    assert companies.DOMAIN.tabs == () and not hasattr(G, "COMPANY_TAB")
