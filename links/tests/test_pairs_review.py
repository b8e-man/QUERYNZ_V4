"""The same-body and joint-line review sets (30 November 2026): which groups are doubtful, and what a card shows."""
import datetime as dt

from links import pairs_review as P


def row(number, name, reg, dereg=None):
    return {"number": number, "name": name, "status": "Registered", "registered_on": dt.date(reg, 1, 1),
            "deregistered_on": dt.date(dereg, 1, 1) if dereg else None, "legal_structure": None, "main_sector": None, "officers": 2}


def test_a_renewal_under_one_name_is_no_card_and_a_rename_or_an_overlap_is():
    assert P.doubtful([row("CC1", "Invented Trust", 2008, 2015), row("CC2", "Invented Trust", 2016)]) == ""
    assert P.doubtful([row("CC1", "Invented Trust", 2008, 2015), row("CC2", "Quite Another Society", 2016)]) == "the names differ"
    assert P.doubtful([row("CC1", "Invented Trust", 2008), row("CC2", "Invented Trust", 2016)]) == "registered at the same time"


def test_a_card_carries_its_rows_choices_and_the_live_rule_s_side():
    q = P.same_body_question(0, "9429000000001", [row("CC1", "A", 2008, 2015), row("CC2", "B", 2016)], 1, "the names differ")
    assert {c["key"] for c in q["choices"]} >= {"one", "two", "unsure"} and q["sides"] == {"rule": "one"}
    assert "CC1" in "".join(x["text"] for x in q["context"])
    j = P.joint_question(1, "worksafe_parties", "k", "Craig & Shayne Greenlees", ("Craig Greenlees", "Shayne Greenlees"), [("Role", None)])
    assert "Shayne Greenlees" in j["ask"][1]["text"] and not any("Role" in x["text"] for x in j["context"])
