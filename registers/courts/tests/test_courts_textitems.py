"""The text items by shape (registers/courts/textitems.py): what a court document's text cites and states, no model.
Every text here is made up."""
from registers.courts import textitems as T

TEXT = ("[12] The respondent is ordered to pay costs of $4,500 and $1.2 million in damages. Wages of $500 a week were owed.\n"
        "[13] See Smith v Jones [2019] NZSC 61 at [45], [2005] 3 NZLR 721 and [2019] NZSC 61 again; and 330 Taitokerau MB 128.\n"
        "[14] Under s 103(1)(a) of the Employment Relations Act 2000 and IN THE MATTER of the Sale and Supply of Alcohol Act 2012,"
        " the Criminal Proceeds (Recovery) Act 2009 and the High Court Rules and the Judicial Review Procedure Act 2016.\n"
        "[15] The hearing was on 14 March 2026. The applicant was born on 3 May 1990. Reparation of $2,000 is to be paid.")


def items(text=TEXT, kind=None):
    return [r for r in T.find({1: text}) if kind is None or r[0] == kind]


def test_cases_and_reports_cited_once_each_with_their_count():
    cases = {r[2]: r[6] for r in items(kind="case_cited")}
    assert cases == {"[2019] NZSC 61": 2, "330 Taitokerau MB 128": 1}
    assert [r[2] for r in items(kind="report_cited")] == ["[2005] 3 NZLR 721"]


def test_an_act_is_its_title_without_the_words_before_it():
    assert [r[2] for r in items(kind="statute")] == [
        "Employment Relations Act 2000", "Sale and Supply of Alcohol Act 2012", "Criminal Proceeds (Recovery) Act 2009",
        "Judicial Review Procedure Act 2016"]
    assert T.statute_title("the Act 2000") == ""


def test_a_section_carries_the_act_its_sentence_names():
    s = items(kind="section")
    assert [(r[2], r[3]) for r in s] == [("103(1)(a)", "Employment Relations Act 2000")]


def test_an_amount_has_its_sense_from_the_nearest_words_and_whether_it_is_ordered():
    got = {r[1]: (r[2], r[3], r[4]) for r in items(kind="amount")}
    assert got["$4,500"] == ("4500", "costs", True)
    assert got["$1.2 million"] == ("1200000", "damages", True)
    assert got["$500"] == ("500", "remuneration", False)
    assert got["$2,000"] == ("2000", "reparation", False)


def test_dates_in_words_but_never_a_date_of_birth():
    assert [r[2] for r in items(kind="date")] == ["2026-03-14"]


def test_rows_are_keyed_by_document_and_name_nobody():
    sha = "a" * 64
    rows = [dict(zip(T.COLUMNS, r)) for r in
            T.rows(sha, {1: TEXT, 2: "Costs of $4,500."}, "courts-nzhc-civil-judgment", 11, "text", "2026-12-04T00:00:00+13:00")]
    assert [r["key"] for r in rows] == [f"{sha}/item/{n}" for n in range(1, len(rows) + 1)]
    assert set(rows[0]) == set(T.COLUMNS)
    costs = next(r for r in rows if r["value"] == "$4,500")
    assert costs["times"] == 2 and costs["page"] == 1 and costs["reader"] == T.READER
    assert not any("Smith" in (r["value"] + r["normal"] + (r["detail"] or "")) for r in rows), "no party name is an item"
