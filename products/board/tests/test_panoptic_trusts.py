"""Panoptic's Trusts (panoptic/trusts.py) on a fake connection: the list, the kinds, the inspector, suppression, the
shell's registration. Names are invented."""
from __future__ import annotations

import datetime as dt
import re

from products.board import panoptic
from products.board.panoptic import trusts as T
from products.board.panoptic.domain import Domain

D = dt.date
SECRET = "Hidden Person"


class Col:
    def __init__(self, n):
        self.name = n


class Conn:
    """Answers each query by its first `FROM pub.<view>` with that view's canned rows; records every call."""

    def __init__(self, tables: dict):
        self.tables, self.calls = tables, []

    def execute(self, sql, params=None):
        self.calls.append((sql, list(params or [])))
        view = re.search(r"FROM pub\.(\w+)", sql).group(1)
        rows = self.tables.get(view, [])
        if "count(*)" in sql:
            rows = [{"n": len(rows)}]
        cols = list(rows[0]) if rows else ["key"]
        return type("Cur", (), {"description": [Col(c) for c in cols],
                                "fetchall": lambda _s: [tuple(r.get(c) for c in cols) for r in rows]})()


PARCEL = {"key": "companies/1/p1", "entity_key": "companies/1", "company": "ALPHA EXAMPLE LIMITED", "company_number": "11",
          "nzbn": "94", "parcel": "p1", "shares": 30, "issued": 100, "holders": 3, "joint": True, "trustee": True,
          "name": "KOWHAI TRUSTEE LIMITED", "started_on": D(2026, 10, 1), "candidate": "g1", "candidate_ruling": "unruled",
          "holder_names": ["KOWHAI TRUSTEE LIMITED", "Aroha EXAMPLE", "[name suppressed]"], "document": "a" * 64}


def tables():
    return {
        "trust_candidate_groups": [{"key": "g1", "holder_names": ["Ana EXAMPLE", "Ben EXAMPLE"], "parcels": 12,
                                    "companies": 12, "ruling": "unruled", "note": None}],
        "trust_parcels": [PARCEL],
        "trust_holdings": [
            {"key": "s1", "position": 1, "name": "KOWHAI TRUSTEE LIMITED", "suppressed": False, "holder_type": "company",
             "word": "trustee", "holder_key": "companies/7", "basis": "register nzbn", "shares": 30,
             "holder_company": "KOWHAI TRUSTEE LIMITED"},
            {"key": "s2", "position": 2, "name": "Aroha EXAMPLE", "suppressed": False, "holder_type": "individual",
             "word": None, "holder_key": None, "basis": None, "shares": 30, "holder_company": None},
            {"key": "s3", "position": 3, "name": "[name suppressed]", "suppressed": True, "holder_type": "individual",
             "word": None, "holder_key": None, "basis": None, "shares": 30, "holder_company": None}],
        "trust_holder_people": [{"director_key": "dir1", "name": "Bruce SAMPLE", "suppressed": False,
                                 "appointed_on": D(2020, 1, 2)},
                                {"director_key": "dir2", "name": "[name suppressed]", "suppressed": True,
                                 "appointed_on": None}],
        "trust_declared": [{"key": "dk", "source": "mp", "body": "Parliament", "member": "Hon Invented Member",
                            "declared": "Kowhai Trustee Limited", "capacity": "trustee", "first_as_at": "2025-01-31",
                            "last_as_at": "2026-01-31", "years": 2, "rows": ["m1"], "holder_key": "companies/7",
                            "holder_company": "KOWHAI TRUSTEE LIMITED", "holdings": 1}],
    }


def href(**more):
    return "/panoptic/trusts?" + "&".join(f"{k}={v}" for k, v in more.items())


def test_the_list_shows_parcels_and_declared_trusts_with_the_line_on_who_a_trust_is_for():
    html = T.page(Conn(tables()), D(2026, 11, 29), D(2026, 12, 6), {}, href)
    assert "Every shareholding held in trust" in html and "Trusts members declared" in html
    assert html.index("Not a feed, a list of packaged holdings") < html.index("Packages of holdings, the most holdings first")
    assert html.index("Packages of holdings") < html.index("Every shareholding held in trust")
    assert "12 holdings in 12 companies" in html and "open=trust:g/g1" in html
    assert "KOWHAI TRUSTEE LIMITED" in html and "30 of 100 shares (30.0%)" in html
    assert "same holders elsewhere (unruled)" in html
    assert "open=trust:p/companies/1/p1" in html and "open=trust:d/dk" in html
    assert T.FOR_WHOM in html


def test_the_kind_filter_and_the_search_reach_the_sql_and_the_window_only_when_set():
    c = Conn(tables())
    T.page(c, D(2026, 11, 29), D(2026, 12, 6), {"kind": "joint", "name": "kow", "holder": "aro"}, href)
    pk, _ = c.calls[0]          # the packages first, the most holdings first (Arthur, 8 December 2026)
    assert "trust_candidate_groups" in pk and "ORDER BY g.parcels DESC" in pk and "p.joint" in pk
    sql, params = next(x for x in c.calls if x[0].startswith("SELECT p.key"))
    assert "p.joint" in sql and "p.name ILIKE" in sql and "h.name ILIKE" in sql and "started_on BETWEEN" not in sql
    assert "%kow%" in params and "%aro%" in params
    assert not any("trust_declared" in s for s, _ in c.calls)        # the joint kind lists no declared trust
    c = Conn(tables())
    T.page(c, D(2026, 11, 29), D(2026, 12, 6), {"kind": "declared", "since": "2026-11-29"}, href)
    assert all("trust_parcels" not in s for s, _ in c.calls)
    c = Conn(tables())
    T.page(c, D(2026, 11, 29), D(2026, 12, 6), {"kind": "trustee", "since": "2026-11-29"}, href)
    parcels = next(x[0] for x in c.calls if x[0].startswith("SELECT p.key"))
    assert "p.trustee" in parcels and "started_on BETWEEN" in parcels
    assert "started_on" not in c.calls[0][0]       # a package is not dated: the window never narrows it


def test_the_parcel_inspector_holders_company_people_candidates_declarations_and_for_whom():
    x = T.inspect(Conn(tables()), "trust:p/companies/1/p1")
    heads = [h for h, _ in x.sections]
    assert heads[:3] == ["Holders, as filed", "The company and its shares",
                         "The people behind KOWHAI TRUSTEE LIMITED: its directors"]
    assert "Same holders in other companies (candidate, unruled)" in heads
    assert "Declarations naming it" in heads and heads[-1] == "Who it is for"
    lines = dict(x.sections)
    holders = lines["Holders, as filed"]
    assert holders[0].ref == "companies:companies/7" and holders[1].ref == "shareholders:s2"
    assert holders[2].ref == "" and holders[2].watch == ("none",)        # a suppressed holder opens and watches nothing
    people = lines["The people behind KOWHAI TRUSTEE LIMITED: its directors"]
    assert people[0].ref == "directors:dir1" and people[1].ref == ""
    assert lines["The company and its shares"][0].ref == "companies:companies/1"
    assert "not ruled" in lines["Same holders in other companies (candidate, unruled)"][0].text
    assert lines["Declarations naming it"][0].text.startswith("Hon Invented Member")
    assert lines["Who it is for"][0].text == T.FOR_WHOM


def test_the_declared_inspector_and_other_refs_left_to_the_record_inspector():
    x = T.inspect(Conn(tables()), "trust:d/dk")
    assert x.title == "Kowhai Trustee Limited" and "Hon Invented Member" in x.when
    assert any(h.startswith("Held as KOWHAI TRUSTEE LIMITED") for h, _ in x.sections)
    assert T.inspect(Conn(tables()), "companies:companies/1") is None
    assert T.inspect(Conn({}), "trust:p/nothing").why


def test_a_suppressed_name_never_reaches_a_story():
    t = tables()
    t["trust_parcels"] = [dict(PARCEL, holder_names=["Aroha EXAMPLE", "[name suppressed]"])]
    got = T.stories(Conn(t), D(2026, 9, 1), D(2026, 12, 6), {}, 50)
    assert len(got) == 1 and got[0].inspect == "trust:p/companies/1/p1"
    assert all(n.text != "[name suppressed]" for n in got[0].names)
    assert got[0].names[0].ref == "companies:companies/1"


def test_the_shell_registers_trusts_in_the_row_and_its_inspector_ref():
    assert "trusts" in panoptic.ORDER and "trust" in panoptic.OWN_REFS
    assert isinstance(T.DOMAIN, Domain) and T.DOMAIN.page is T.page and T.DOMAIN.inspect is T.inspect
    assert panoptic.opened({"open": ["trust:p/companies/1/p1"]}) == "trust:p/companies/1/p1"


def test_the_module_reads_no_address_column_and_published_views_only():
    src = open(T.__file__, encoding="utf-8").read()
    assert "address" not in " ".join(re.findall(r'"(?:SELECT|WHERE|ORDER)[^"]*"', src)).lower()
    assert not re.search(r"FROM (?!pub\.)\w+\.", src)


def test_a_package_opens_its_holders_and_every_holding():
    x = T.inspect(Conn(tables()), "trust:g/g1")
    heads = [h for h, _ in x.sections]
    assert heads[0] == "Holders, as filed on its first holding" and heads[1].startswith("Holdings (")
    assert x.when.startswith("12 holdings in 12 companies")
