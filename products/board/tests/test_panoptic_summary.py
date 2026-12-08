"""The summary a product's report opens with (Arthur, 9 December 2026)."""
from products.board.panoptic import summary as S


def flag(rule, status, severity, text="t"):
    return {"rule": rule, "status": status, "severity": severity, "text": text}


def report():
    return {"subject": {"title": "ACME LIMITED"},
            "flags": [flag("insolvency-notices", "fired", "red", "a liquidation"), flag("court-judgments", "fired", "amber"),
                      flag("securities-register", "blocked", "info"), flag("sanctions", "clear", "red"),
                      flag("walk-coverage", "fired", "amber", "the walk did not read every company")],
            "sections": [{"name": "officers", "items": [
                {"kind": "person", "title": "Ann SMITH", "dates": {"text": "from 2020"}},
                {"kind": "person", "title": "Bob JONES · Director", "dates": {"end": "2019-01-01", "text": "to 2019"}},
                {"kind": "person", "title": "[name suppressed]", "suppressed": True},
                {"kind": "place", "title": "1 Road"}]},
                {"name": "web", "items": [{"kind": "organisation", "title": "OTHER LIMITED", "rule": "through-officer"},
                                          {"kind": "person", "title": "Ann SMYTH", "rule": "name-only@1"}]}]}


def test_red_flags_come_first_then_the_unchecked_then_the_names_and_the_blind_spots_and_the_clear_last():
    h = S.html(report(), "legal")
    order = [h.index(x) for x in ("Red flags", "a liquidation", "Worth a look", "Could not be checked",
                                  "Compare these names", "Blind spots", "Checked and nothing found")]
    assert order == sorted(order)
    assert h.index("the walk did not read every company") > h.index("Blind spots")   # the report's reach is no red flag


def test_no_red_flag_is_never_called_a_clear():
    r = report()
    r["flags"] = [f for f in r["flags"] if f["severity"] != "red" or f["status"] != "fired"]
    assert "That is not a clear" in S.html(r, "legal")


def test_names_grouped_current_former_web_and_spelling_apart_and_a_suppressed_name_never_listed():
    groups = {g: [n for n, _ in rows] for g, rows, _ in S.names_to_compare(report())}
    assert groups["The party"] == ["ACME LIMITED"]
    assert groups["Its directors and shareholders now"] == ["Ann SMITH"]
    assert groups["Its former directors and shareholders"] == ["Bob JONES"]
    assert groups["Other companies its directors sit on"] == ["OTHER LIMITED"]
    assert groups["Only the name matches: probably someone else"] == ["Ann SMYTH"]
    assert "suppressed" not in S.html(report(), "legal")
