"""The trusts build on invented rows: no database. Names here are invented."""
import datetime as dt
import os
import re

from registers.trusts import build as B

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def h(key, entity, parcel, name, kind="individual", shares=100, suppressed=False, line=1, on=dt.date(2020, 1, 1)):
    return {"key": key, "entity_key": entity, "parcel": parcel, "name": name, "suppressed": suppressed,
            "holder_type": kind, "shares": shares, "started_on": on, "document": "d" * 64,
            "place": f"companies_shareholder.csv line {line}", "company_number": "1", "nzbn": "9"}


ROWS = [
    # one trust's trustees in two companies
    h("1", "co-a", "p1", "Aroha Example", line=2), h("2", "co-a", "p1", "Bruce Sample", line=1),
    h("3", "co-b", "p9", "BRUCE  SAMPLE", line=5), h("4", "co-b", "p9", "aroha example", line=6),
    # a trustee company alone
    h("5", "co-c", "p2", "Kowhai Trustee Limited", "company"),
    # a joint parcel with a suppressed holder: never grouped, never named
    h("6", "co-d", "p3", "name suppressed", suppressed=True), h("7", "co-d", "p3", "Carla Invented"),
    # the same set as co-a but within one company twice: one company is no group
    h("8", "co-e", "p4", "Dina Made", line=1), h("9", "co-e", "p4", "Evan Made", line=2),
    h("10", "co-e", "p5", "Dina Made", line=3), h("11", "co-e", "p5", "Evan Made", line=4),
]


def test_fold_meets_case_punctuation_macrons_and_ampersand():
    assert B.fold("O’Brien & Sons Ltd.") == B.fold("OBRIEN AND SONS LTD") == "OBRIEN AND SONS LTD"
    assert B.fold("Māui  Trust") == "MAUI TRUST"


def test_the_word_a_holder_name_says():
    assert B.word_of("Kowhai Trustees Limited") == "trustee"
    assert B.word_of("XYZ Nominees Ltd") == "nominee"
    assert B.word_of("ABC Custodian Services") == "custodian"
    assert B.word_of("Trusted Holdings Limited") is None       # a word, not a part of one
    assert B.word_of("Example Trust Limited") is None


def test_listed_names():
    assert B.listed(["A"]) == "A" and B.listed(["A", "B"]) == "A and B" and B.listed(["A", "B", "C"]) == "A, B and C"
    assert B.listed(["A", "B", "C", "D", "E"]) == "A, B, C and 2 others"


def test_parcels_in_file_order_with_the_suppressed_name_hidden():
    by = B.parcels_of(ROWS)
    assert [x["name"] for x in by["co-a/p1"]] == ["Bruce Sample", "Aroha Example"]     # line 1 before line 2
    sup = by["co-d/p3"][0]
    assert sup["name"] == B.SUPPRESSED and sup["folded"] is None and sup["word"] is None


def test_parcel_rows_name_kind_and_candidate_groups():
    by = B.parcels_of(ROWS)
    ps = {p["key"]: p for p in B.parcel_rows(by, {"co-a": {"name": "Alpha Limited", "number": "11", "nzbn": "94"}}, {})}
    assert ps["co-c/p2"]["name"] == "Kowhai Trustee Limited" and ps["co-c/p2"]["trustee"] and not ps["co-c/p2"]["joint"]
    assert ps["co-a/p1"]["name"] == "a parcel held by Bruce Sample and Aroha Example" and ps["co-a/p1"]["joint"]
    assert ps["co-a/p1"]["company"] == "Alpha Limited"
    assert ps["co-d/p3"]["holder_set"] is None                    # a suppressed holder: no set
    assert ps["co-c/p2"]["holder_set"] is None                    # one holder: no set
    assert ps["co-a/p1"]["holder_set"] == ps["co-b/p9"]["holder_set"]
    groups = B.candidates(list(ps.values()), by)
    assert len(groups) == 1                                       # co-e's two parcels are one company: no group
    g = groups[0]
    assert g["companies"] == 2 and g["parcels"] == 2 and g["ruling"] == "unruled"
    assert ps["co-a/p1"]["candidate"] == ps["co-b/p9"]["candidate"] == g["key"] and ps["co-e/p4"]["candidate"] is None
    assert B.SUPPRESSED not in " ".join(g["holder_names"])


def test_a_company_holder_joins_by_the_registers_nzbn_else_one_registered_name():
    rows = [h("20", "co-x", "p1", "Kowhai Trustee Limited", "company"),
            h("21", "co-x", "p2", "Twin Name Limited", "company"),
            h("22", "co-x", "p3", "Matai Nominees Limited", "company"),
            h("23", "co-x", "p4", "A Person", "individual")]
    by = B.parcels_of(rows)
    registered = [{"key": "k-kowhai", "name": "KOWHAI TRUSTEE LIMITED"}, {"key": "t1", "name": "Twin Name Limited"},
                  {"key": "t2", "name": "TWIN NAME LIMITED"}, {"key": "k-person", "name": "A Person"}]
    lookup = [{"entity_key": "co-x", "name": "Matai Nominees Limited", "holder_nzbn": "9429"}]
    got = B.holder_companies(by, lookup, {"9429": "k-matai"}, registered)
    assert got["20"] == ("k-kowhai", "one registered company of this exact name")
    assert got["22"] == ("k-matai", "register nzbn")
    assert "21" not in got                                        # two registered companies of the name: none
    assert "23" not in got                                        # a person is never joined to a company


def test_the_capacity_is_cut_from_the_declared_name():
    assert B.split_capacity("Valley Example Family Trust (trustee and beneficiary).") == (
        "Valley Example Family Trust", "trustee and beneficiary")
    assert B.split_capacity("WJ Example Trust (Beneficiary & Trustee)") == ("WJ Example Trust", "beneficiary and trustee")
    assert B.split_capacity("DK Example (1991) Family Trust") == ("DK Example (1991) Family Trust", "")


def test_declared_rows_fold_years_and_drop_nil_lines():
    mp = [{"key": "m1", "as_at": dt.date(2025, 1, 31), "member": "Hon Invented Member", "text": "Kauri Trust (trustee)"},
          {"key": "m2", "as_at": dt.date(2026, 1, 31), "member": "Hon Invented Member", "text": "KAURI TRUST"},
          {"key": "m3", "as_at": dt.date(2026, 1, 31), "member": "Hon Invented Member", "text": "Nil"}]
    council = [{"key": "c1", "council": "Example District Council", "member": "Fay Invented", "as_at": "March 2026",
                "of_partner": True, "entries": ["Rimu Trust (beneficiary)", "N/A"]}]
    d = {x["declared"].upper(): x for x in B.declared_rows(mp, council)}
    assert set(d) == {"KAURI TRUST", "RIMU TRUST"}
    k = d["KAURI TRUST"]
    assert k["years"] == 2 and k["first_as_at"] == "2025-01-31" and k["last_as_at"] == "2026-01-31"
    assert k["capacity"] == "trustee" and k["rows"] == ["m1", "m2"] and k["body"] == "Parliament"
    assert d["RIMU TRUST"]["capacity"] == "partner's beneficiary" and d["RIMU TRUST"]["source"] == "councillor"


def test_a_declared_trust_joins_only_an_exact_company_holder_name():
    rows = [h("30", "co-y", "p1", "Totara Trustees Limited", "company"), h("31", "co-y", "p2", "Totara Trust", "individual")]
    by = B.parcels_of(rows)
    holders = {"30": ("k-totara", "one registered company of this exact name")}
    declared = B.declared_rows([{"key": "m", "as_at": None, "member": "M", "text": "Totara Trustees Limited (trustee)"},
                                {"key": "n", "as_at": None, "member": "M", "text": "Totara Trust"}], [])
    assert B.join_declared(declared, by, holders) == 1
    got = {d["declared"]: d for d in declared}
    assert got["Totara Trustees Limited"]["holder_key"] == "k-totara" and got["Totara Trustees Limited"]["holdings"] == 1
    assert got["Totara Trust"]["holder_key"] is None             # a person holder named like it is never a join


def test_pairs_name_two_companies_and_never_a_suppressed_holder():
    by = B.parcels_of(ROWS)
    ps = B.parcel_rows(by, {"co-a": {"name": "Alpha Limited"}, "co-b": {"name": "Beta Limited"}}, {})
    g = {"by": by, "parcels": ps, "groups": B.candidates(ps, by)}
    got = B.pairs(g)
    assert len(got) == 1 and {got[0]["a"][0], got[0]["b"][0]} == {"Alpha Limited", "Beta Limited"}
    text = B.pairs_text(got, {"parcels in candidate groups": 2, "companies in candidate groups": 2,
                              "candidate groups": 1, "joint": 5})
    assert B.SUPPRESSED not in text and "Carla Invented" not in text


def test_the_sql_makes_tables_if_absent_and_reads_no_address():
    tables = open(os.path.join(HERE, "trusts.sql"), encoding="utf-8").read()
    assert "CREATE SCHEMA IF NOT EXISTS trusts" in tables
    assert all(s.startswith("CREATE TABLE IF NOT EXISTS") for s in re.findall(r"CREATE TABLE[^(]*", tables))
    code = open(os.path.join(HERE, "build.py"), encoding="utf-8").read()
    selects = " ".join(re.findall(r'"SELECT[^"]*"', code) + re.findall(r'"WITH[^"]*"', code))
    assert "address" not in selects.lower() and "real_property" not in selects and "private_entries" not in selects
    pub = open(os.path.join(HERE, "publish.sql"), encoding="utf-8").read()
    assert "address" not in re.sub(r"--[^\n]*", "", pub).lower()
    assert "_private" not in pub
