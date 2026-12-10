"""Businesses that are not companies, in the shared report (Arthur, 10 December 2026)."""
import datetime as dt

from products.board.panoptic import business as B


def report():
    s = "companies:companies/1"
    it = lambda n: {"view": "directors", "via": s, "kind": "person", "title": n}  # noqa: E731
    return {"subject": {"ref": s, "title": "PAPARATA FARMS LIMITED"},
            "sections": [{"items": [it("Trevor Allen JOHNSON"), it("Bo SMITH")]}]}


def test_the_party_s_name_without_limited_and_its_people_s_full_names_are_asked():
    assert B.terms(report()) == [("PAPARATA FARMS", "party"), ("Trevor Allen JOHNSON", "person")]


def test_a_loose_match_is_dropped_and_a_person_s_partnership_under_their_surname_is_kept():
    keep = lambda t, k, n, typ="Sole Trader", tr=None: B.kept(t, k, {"name": n, "type_description": typ,  # noqa: E731
                                                                     "trading_names": tr})
    assert keep("Trevor Allen JOHNSON", "person", "Trevor Allen Johnson")
    assert keep("Trevor Allen JOHNSON", "person", "T A & P M JOHNSON", "Partnership")
    assert not keep("Trevor Allen JOHNSON", "person", "T A & P M JOHNSON", "Sole Trader")
    assert not keep("HAPPER", "party", "Maneesha Halahapperumage")
    assert keep("PAPARATA FARMS", "party", "J & K DOE", "Partnership", "Paparata Farms")


class Conn:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, params=()):
        class R:
            def __init__(self, rows):
                self.rows = rows

            def fetchall(self):
                return self.rows

            def __iter__(self):
                return iter(self.rows)
        if "DISTINCT term" in sql:
            return R(sorted({(r[0],) for r in self.rows}))
        return R(self.rows)


def test_the_section_lists_what_was_found_and_says_what_is_still_asked():
    rows = [("Trevor Allen JOHNSON", "9429000000002", "T A & P M JOHNSON", "Partnership", "Partnership", "Registered",
             dt.date(2015, 3, 1), "A014110 Sheep farming", "Paparata Station")]
    f = B.gather(Conn(rows), report())
    assert list(f["hits"]) == ["Trevor Allen JOHNSON"] and f["waiting"] == ["PAPARATA FARMS"]
    h = B.html(f)
    assert "T A &amp; P M JOHNSON" in h and "Sheep farming" in h and "2015" in h and "same name only" in h
    assert "answers arrive within about three hours" in h


def test_a_company_name_keeps_its_middle_and_loses_only_its_ending():
    from products.board.panoptic import in_news, tones
    assert in_news.core("FONTERRA CO-OPERATIVE GROUP LIMITED") == "FONTERRA CO-OPERATIVE GROUP"
    assert in_news.core("JONES & COOPER (1995) LIMITED") == "JONES & COOPER"
    assert "fonterra co-operative group" in tones.name_forms(["FONTERRA CO-OPERATIVE GROUP LIMITED"])


def test_a_brand_word_is_searched_alone_only_where_it_is_no_english_word_and_begins_few_names():
    from products.board.panoptic import products as P

    class C:
        def __init__(self, n):
            self.n = n

        def execute(self, sql, params=()):
            n = self.n

            class R:
                def fetchone(self):
                    return (n,)
            return R()
    P._COMMON.update({"warehouse", "spark"})
    assert P.brand_word(C(49), "FONTERRA CO-OPERATIVE GROUP LIMITED") == "Fonterra"
    assert P.brand_word(C(49), "THE WAREHOUSE LIMITED") == ""
    assert P.brand_word(C(500), "FONTERRA CO-OPERATIVE GROUP LIMITED") == ""
    assert P.brand_word(C(1), "FONTERRA LIMITED") == ""      # the name is the word: searched already
