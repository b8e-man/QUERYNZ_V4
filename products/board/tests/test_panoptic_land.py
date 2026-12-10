"""The land in the shared report (Arthur, 10 December 2026)."""
import datetime as dt

from products.board.panoptic import land as L


class Conn:
    """Two titles: T1 the party's own with a co-owner, T2 two of its people's with a trustee company."""
    OWNERS = [("T1", "Acme Farms Limited", "corporate"), ("T1", "Jane Mary Doe", "individual"),
              ("T2", "Jane Mary Doe", "individual"), ("T2", "John Peter Doe", "individual"),
              ("T2", "Rural Trustees Limited", "corporate"), ("T3", "John Peter Doe", "individual")]

    def execute(self, sql, params=()):
        class R:
            def __init__(self, rows):
                self.rows = rows

            def fetchall(self):
                return self.rows
        if "lower(o.name)" in sql:
            want = set(params[0])
            return R(sorted({(n.lower(), t) for t, n, _ in self.OWNERS if n.lower() in want}))
        if "FROM pub.linz_titles" in sql:
            return R([(t, "Otago", "Freehold", dt.date(2001, 1, 1), "Lot 1 DP 1") for t in params[0]])
        return R([(t, n, k) for t, n, k in self.OWNERS if t in params[0]])


def report():
    s = "companies:companies/1"
    it = lambda n: {"view": "directors", "via": s, "kind": "person", "title": n}  # noqa: E731
    return {"subject": {"ref": s, "title": "ACME FARMS LIMITED"},
            "sections": [{"items": [it("Jane Mary DOE"), it("John Peter DOE"), it("Bo DOE")]}]}


def test_the_party_s_titles_its_people_s_and_who_holds_them_with_them():
    g = L.gather(Conn(), report())
    assert [t["title_no"] for t in g["party"]] == ["T1"] and g["party_total"] == 1
    people = {p["name"]: p for p in g["people"]}
    assert "Bo DOE" not in people, "a name without a middle name is not looked up"
    t2 = [t for t in people["Jane Mary DOE"]["titles"] if t["title_no"] == "T2"][0]
    assert t2["trust"] and t2["with_people"] == ["Jane Mary DOE", "John Peter DOE"]
    h = L.html(g)
    assert "Titles held in the party's own name: 1" in h and "usually land held in a trust" in h
    assert "very likely theirs" in h and "Same name only" in h and "Rural Trustees Limited" in h
    assert [r[0] for r in L.parties(g)] == ["Jane Mary Doe"] and L.parties(g)[0][2] == "Co-owner of land"


def test_a_report_with_no_land_shows_no_section():
    class Empty(Conn):
        OWNERS = []
    assert L.html(L.gather(Empty(), report())) == ""
