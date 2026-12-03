"""One light per funder (registers/grants/coverage.py): the newest period held against the one due, rows per year.
Every row here is invented."""
import datetime as dt

from registers.grants import coverage as cv

DEC = dt.date(2026, 12, 3)
SOC = {"invented-trust": "Invented Gaming Trust Limited"}


def rows(*extra):
    base = [("invented-trust", "Invented Gaming Trust Limited", None, cv.NATIONAL, "2024", 10),
            ("invented-trust", "Invented Gaming Trust Limited", None, cv.NATIONAL, "2025", 12),
            ("dia", "Community and Volunteering Capability Fund", "Sector", cv.FUND, "2025", 6),
            ("dia", "Community-led Development Programme", None, cv.FUND, "2025/26", 15)]
    base += [("lottery-grants-board", f"Lottery {n} Committee", f"{n} Committee", cv.LOTTERY, "2026/27", 100)
             for n in cv.LOTTERY_COMMITTEES.values()]
    return base + list(extra)


def by(lights):
    return {x["funder"]: x for x in lights}


def test_every_funder_current_is_green_and_the_unread_are_grey_never_red():
    lights = cv.funders(rows(), DEC, SOC)
    assert not cv.problems(lights)
    assert {x["light"] for x in lights if x["kind"] == "not read yet"} == {"grey"}
    assert by(lights)["Invented Gaming Trust Limited"]["by_year"] == {"2024": 10, "2025": 12}


def test_a_committee_with_no_record_of_the_year_is_red():
    r = [x for x in rows() if "Eastern" not in (x[2] or "")]
    lights = cv.funders(r, DEC, SOC)
    assert [x["funder"] for x in lights if x["light"] == "red"] == ["Lottery Eastern North Island Committee"]
    assert "2026/27 expected" in cv.problems(lights)[0]


def test_a_committee_held_only_for_an_older_year_is_red():
    r = [x for x in rows() if "National" not in (x[2] or "")]
    r.append(("lottery-grants-board", "Lottery National Committee", "National Committee", cv.LOTTERY, "2025/26", 80))
    lights = by(cv.funders(r, DEC, SOC))
    assert lights["Lottery National Committee"]["light"] == "red"
    assert lights["Lottery National Committee"]["newest"] == "2025/26"


def test_the_national_file_and_a_society_behind_are_red():
    r = [x for x in rows() if x[4] != "2025"]
    lights = by(cv.funders(r, DEC, SOC))
    assert lights["The Department's national file of class 4 grants"]["light"] == "red"
    assert lights["Invented Gaming Trust Limited"]["light"] == "red"
    assert lights["Community and Volunteering Capability Fund"]["light"] == "red"


def test_a_society_s_own_list_counts_by_its_calendar_year():
    r = [x for x in rows() if x[4] != "2025" or x[3] != cv.NATIONAL]
    r.append(("invented-trust", "Invented Gaming Trust Limited", None, "society-invented-pdf", "2025-10-01/2025-12-31", 4))
    lights = by(cv.funders(r, DEC, SOC))
    assert lights["Invented Gaming Trust Limited"]["light"] == "green"
    assert lights["Invented Gaming Trust Limited"]["by_year"]["2025"] == 4


def test_the_year_due_moves_with_the_clock():
    assert cv.financial_year(dt.date(2026, 12, 3)) == "2026/27"
    assert cv.financial_year(dt.date(2026, 9, 1)) == "2025/26"       # round 1 not out before December
    assert cv.financial_year(dt.date(2027, 3, 1)) == "2026/27"
    assert cv.calendar_year(dt.date(2026, 12, 3)) == "2025"
    assert cv.calendar_year(dt.date(2026, 6, 1)) == "2024"


def test_committee_names_as_printed_key_to_one_committee():
    for printed, key in (("Lower North Island Fund Committee", "lower north island"),
                         ("Canterbury, Kaikōura and Chatham Islands Committee", "canterbury kaikoura and chatham islands"),
                         ("Central and Western North Island Committee", "central and western north island")):
        assert cv.committee_key(printed) == key


def test_an_old_structure_committee_is_shown_and_never_red():
    r = rows(("lottery-grants-board", "Lottery Community Wellington", "Community Wellington", cv.LOTTERY, "2017/18", 50))
    lights = cv.funders(r, DEC, SOC)
    old = [x for x in lights if "old structure" in x["funder"]]
    assert len(old) == 1 and old[0]["light"] == "green" and not cv.problems(lights)


# ── held unread (ruling 195, Arthur, 3 December 2026: Kānoa's CC BY-NC files landed and held unread) ──────────────────

def test_a_held_funder_shows_held_with_its_documents_never_missing_or_red():
    addresses = ["https://www.growregions.govt.nz/assets/all-kanoa-managed-projects.xlsx",
                 "https://www.growregions.govt.nz/copyright"]
    lights = cv.funders(rows(), DEC, SOC, {"kanoa": addresses})
    k = [x for x in lights if x["funder"].startswith("Kānoa")]
    assert len(k) == 1 and k[0]["light"] == "held" and k[0]["documents"] == 2 and "held unread" in k[0]["why"]
    assert not cv.problems(lights)


def test_a_held_funder_with_nothing_landed_says_so_and_is_not_red():
    k = [x for x in cv.funders(rows(), DEC, SOC) if x["funder"].startswith("Kānoa")][0]
    assert k["light"] == "held" and k["documents"] == 0 and "nothing landed" in k["why"]


def test_a_held_host_s_documents_are_never_listed_for_reading():
    from registers.grants import read
    assert read.held_unread("https://www.growregions.govt.nz/assets/projects.xlsx")
    assert read.held_unread("https://growregions.govt.nz/x")
    assert read.held_unread("https://notgrowregions.govt.nz/x") is None
    assert read.held_unread("https://www.communitymatters.govt.nz/lottery-fund") is None


class _Listing:
    """grants.capture_docs as load.listing asks it: one file on a held host among ordinary ones."""

    def __init__(self):
        self.rows = {"dia-file": [("https://catalogue.data.govt.nz/x.csv", "a" * 64)],
                     "lottery-page": [("https://www.communitymatters.govt.nz/x-record-of-grants", "b" * 64,
                                       "lottery-record-of-grants-page")],
                     "society-file": [("https://www.growregions.govt.nz/assets/projects.xlsx", "c" * 64),
                                      ("https://www.agt.nz/a.pdf", "d" * 64)]}

    def execute(self, sql, params=None):
        import types
        rows = self.rows[next(k for k in self.rows if f"'{k}'" in sql)]
        return types.SimpleNamespace(fetchone=lambda: rows[0] if rows else None, fetchall=lambda: rows)


def test_the_load_never_lists_a_held_document():
    from registers.grants import load
    assert [u for _, u, _ in load.listing(_Listing())] == ["https://catalogue.data.govt.nz/x.csv",
                                                          "https://www.communitymatters.govt.nz/x-record-of-grants",
                                                          "https://www.agt.nz/a.pdf"]
