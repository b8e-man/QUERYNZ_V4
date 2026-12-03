"""Panoptic's Gazette domain (products/board/panoptic/gazette.py): stories from the published notices and their typed
tables, on a fake connection. Names are made up; a withheld name and an address carry a sentinel that must never reach
a story."""
from __future__ import annotations

import datetime as dt

from products.board.panoptic import gazette
from products.board.panoptic.domain import Domain, Story

D = dt.date(2026, 12, 1)
SINCE, UNTIL = dt.date(2026, 11, 27), dt.date(2026, 12, 4)
SECRET = "SENTINEL WITHHELD"
STREET = "12 Example Street"


class Cur:
    def __init__(self, rows):
        self.rows = rows
        self.description = [(c,) for c in (list(rows[0]) if rows else ["x"])]

    def __iter__(self):
        return iter([tuple(r.values()) for r in self.rows])


def notice(n, family, fmt="", title="A title", on=D, **kw):
    r = {"key": f"gazette/{n}", "notice": n, "section": n[5:7], "family": family, "format": fmt or "not read",
         "status": "read" if fmt else "not read", "records": 1, "title": title, "published_on": on,
         "url": f"https://gazette.example/notice/id/{n}"}
    r.update(kw)
    return r


class Conn:
    def __init__(self, notices=(), typed=None, links=()):
        self.notices, self.typed, self.links = list(notices), typed or {}, list(links)
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, list(params or ())))
        if "from pub.gazette_notices n" in sql:
            since, until = params[0], params[1]
            return Cur([n for n in self.notices if since <= n["published_on"] <= until])
        if "from pub.links" in sql:
            want, n = set(params[0]), {}
            for a, b in self.links:
                for r in (a, b):
                    if r in want:
                        n[r] = n.get(r, 0) + 1
            return Cur([{"r": r, "n": c} for r, c in n.items()])
        for view, _ in gazette.TYPED:
            if f"from pub.{view} where notice = any" in sql:
                return Cur([r for r in self.typed.get(view, []) if r["notice"] in params[0]])
        raise AssertionError(f"unexpected query: {sql}")


def everything(s: Story) -> str:
    return " ".join([s.headline, s.blurb, s.section, s.source, s.source_label] + [n.text + " " + n.ref for n in s.names])


def test_the_domain_keeps_the_contract():
    assert isinstance(gazette.DOMAIN, Domain) and gazette.DOMAIN.key == "gazette"
    assert gazette.DOMAIN.date_column.endswith("published_on") and gazette.DOMAIN.limits
    assert [f.key for f in gazette.DOMAIN.filters] == ["kind"]

    class Kinds:
        def execute(self, sql, params=()):
            return Cur([{"family": "bankruptcy", "n": 3}])
    assert gazette.DOMAIN.filters[0].choices(Kinds()) == [("bankruptcy", "Bankruptcy")]


def test_a_liquidation_reads_its_company_liquidators_source_and_connections():
    n = "2026-al1"
    conn = Conn([notice(n, "insolvency: liquidator appointed", "gazette-liquidator-appointment")],
                {"gazette_liquidations": [{"key": f"gazette/{n}/company/1", "notice": n, "company": "EXAMPLE TRADING LIMITED",
                                           "company_number": "1", "appointed_by": "shareholders", "ordinal": 1},
                                          {"key": f"gazette/{n}/company/2", "notice": n, "company": "EXAMPLE TWO LIMITED",
                                           "company_number": "2", "appointed_by": "shareholders", "ordinal": 2}],
                 "gazette_liquidators": [{"key": f"gazette/{n}/liquidator/1", "notice": n, "name": "SAM PRACTITIONER",
                                          "role": "liquidator", "ordinal": 1}]},
                links=[(f"gazette:gazette/{n}/company/1", "companies:1"), (f"gazette:gazette/{n}/liquidator/1", "x:1")])
    [s] = gazette.stories(conn, SINCE, UNTIL, {}, 120)
    assert s.headline == "Liquidator appointed: EXAMPLE TRADING LIMITED and 1 other company"
    assert s.section == "Insolvency: liquidator appointed" and s.on == D and s.key == n
    assert s.blurb.splitlines() == [f"Gazette notice {n} · Insolvency: liquidator appointed", "Liquidators: SAM PRACTITIONER"]
    assert s.source == f"https://gazette.example/notice/id/{n}" and s.source_label == f"Gazette notice {n}"
    assert [(x.text, x.kind) for x in s.names] == [("EXAMPLE TRADING LIMITED", "organisation"),
                                                   ("EXAMPLE TWO LIMITED", "organisation"), ("SAM PRACTITIONER", "person")]
    assert s.names[0].ref == f"gazette_liquidations:gazette/{n}/company/1"
    assert s.connections == 2 and s.tags == (("kind", "insolvency: liquidator appointed"),)
    assert sum("pub.links" in c[0] for c in conn.calls) == 1


def test_a_withheld_bankrupt_never_reaches_a_story_and_the_notice_offers_no_source():
    a, b = "2026-ba1", "2026-ba2"
    conn = Conn([notice(a, "bankruptcy", "gazette-bankruptcy-notice", title=f"Annulment {SECRET}"),
                 notice(b, "bankruptcy", "gazette-bankruptcy-notice", title=f"Discharge {SECRET}")],
                {"gazette_bankruptcies": [
                    {"key": f"gazette/{a}/person/1", "notice": a, "kind": "annulment", "surname": SECRET,
                     "given_names": SECRET, "withheld_by": "2026-ba9", "ordinal": 1},
                    {"key": f"gazette/{b}/person/1", "notice": b, "kind": "discharge", "surname": "Sample",
                     "given_names": "Alex", "withheld_by": None, "ordinal": 1}]},
                links=[(f"gazette:gazette/{a}/person/1", "x:1")])
    sa, sb = gazette.stories(conn, SINCE, UNTIL, {}, 120)
    assert SECRET not in everything(sa) and SECRET not in everything(sb), "nor the title of a person's notice"
    assert sa.headline == "Bankruptcy annulled: a name withheld here" and sa.names == ()
    assert sa.source == "" and sa.source_label == gazette.NO_SOURCE_WITHHELD and sa.connections == 0
    assert sb.headline == "Discharged from bankruptcy: Alex Sample" and sb.source


def test_a_revoked_prohibition_a_celebrant_list_and_a_person_borrower_are_not_named():
    p, c, m = "2026-ot1", "2026-go1", "2026-gn1"
    conn = Conn([notice(p, "companies: other", "gazette-director-prohibition"),
                 notice(c, "government", "gazette-celebrant-list", title=f"List {STREET}"),
                 notice(m, "general", "gazette-mortgagee-possession", title=f"Possession of {STREET}")],
                {"gazette_prohibitions": [{"key": f"gazette/{p}/prohibition/1", "notice": p, "action": "prohibition",
                                           "name": SECRET, "superseded_how": "revoked", "ordinal": 1}],
                 "gazette_celebrants": [{"key": f"gazette/{c}/celebrant/{i}", "notice": c, "statute": "Marriage Act 1955",
                                         "ordinal": 0} for i in range(3)],
                 "gazette_possessions": [{"key": f"gazette/{m}/possession", "notice": m, "action": "entry",
                                          "mortgagee": "EXAMPLE BANK LIMITED", "mortgagee_kind": "company",
                                          "mortgagor": SECRET, "mortgagor_kind": "person", "ordinal": 0}]},
                links=[(f"gazette:gazette/{c}/celebrant/0", "x:1")])
    sp, sc, sm = gazette.stories(conn, SINCE, UNTIL, {}, 120)
    for s in (sp, sc, sm):
        assert SECRET not in everything(s) and STREET not in everything(s)
    assert sp.headline == "Prohibited from managing companies: a name withheld here" and sp.source == ""
    assert sc.headline == "Celebrants list: 3 named" and sc.names == () and sc.connections == 0
    assert sm.headline == "Mortgagee possession: EXAMPLE BANK LIMITED" and [x.text for x in sm.names] == ["EXAMPLE BANK LIMITED"]


def test_an_unread_notice_shows_its_title_cut_before_a_street_address():
    a, b = "2026-ln1", "2026-ln2"
    conn = Conn([notice(a, "land", title=f"Land Acquired for a Road—{STREET}, Exampletown"),
                 notice(b, "land", title="Declaring Land Taken &amp; Vested")])
    sa, sb = gazette.stories(conn, SINCE, UNTIL, {}, 120)
    assert sa.headline == "Land Acquired for a Road" and STREET not in everything(sa)
    assert sb.headline == "Declaring Land Taken & Vested"
    assert gazette.cut_address(f"{STREET}") == "" and gazette.cut_address("PO Box 1 Example") == ""


def test_filters_narrow_the_query_with_parameters():
    conn = Conn()
    gazette.stories(conn, SINCE, UNTIL, {"kind": "bankruptcy", "name": "Exam%ple", "q": "road", "place": "Exampletown"}, 30)
    sql, params = conn.calls[0]
    assert "n.family = %s" in sql and "bankruptcy" in params
    assert "x.withheld_by is null" in sql and "'^revoked'" in sql, "a withheld name is never matched"
    assert params.count("%Exam\\%ple%") == sum(t.count("%s") for t in gazette.NAME_TESTS)
    assert "n.title ilike %s" in sql and "%road%" in params and "%Exampletown%" in params
    assert list(gazette.PERSONAL_FORMATS) in params, "a person's notice title is never searched"
    assert "bankruptcy'" not in sql and params[-1] == 30
    assert sql.count("%s") == len(params)


def test_the_date_window_is_honoured():
    conn = Conn([notice("2026-al1", "land", on=dt.date(2026, 12, 2)), notice("2026-al2", "land", on=dt.date(2026, 10, 1)),
                 notice("2026-al3", "land", on=UNTIL)])
    got = gazette.stories(conn, SINCE, UNTIL, {}, 120)
    assert {s.key for s in got} == {"2026-al1", "2026-al3"}
    sql, params = conn.calls[0]
    assert "n.published_on between %s and %s" in sql and params[:2] == [SINCE, UNTIL]


def test_an_empty_window_returns_nothing_and_asks_nothing_more():
    conn = Conn([notice("2020-al1", "land", on=dt.date(2020, 1, 1))])
    assert gazette.stories(conn, SINCE, UNTIL, {}, 120) == []
    assert len(conn.calls) == 1
