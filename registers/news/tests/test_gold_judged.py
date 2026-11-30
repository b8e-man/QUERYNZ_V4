from registers.news.gold import judged as J


def card(qid, kind="role", model="yes", **kw):
    return {"id": qid, "kind": kind, "article": "a1", "ask": [{"text": qid}], "context": [], "sides": {"model": model}, **kw}


def test_right_is_the_models_own_answer_and_a_note_keeps_it_out():
    qs = {"news-gold-9": {"q1": card("q1"), "q2": card("q2"), "q3": card("q3", kind="sentiment", model="negative"),
                          "q4": card("q4")}}
    ans = {"news-gold-9": {"q1": {"choice": "yes", "note": ""}, "q2": {"choice": "yes", "note": "the judge said it"},
                           "q3": {"choice": "negative", "note": ""}, "q4": {"choice": "unsaid", "note": ""},
                           "gone": {"choice": "yes", "note": ""}}}
    items, counts = J.build(qs, ans)
    assert [i["id"] for i in items] == ["q1", "q3"]
    c = counts["news-gold-9"]
    assert c["answered"] == 5 and c["right"] == 3 and c["card not found"] == 1 and c["kept"] == 2


def test_a_carried_office_claim_is_one_item_under_its_newest_set():
    qs = {s: {"c-1": card("c-1", kind="office")} for s in ("news-offices-o3", "news-offices-o4")}
    qs["news-offices-o3"]["c-1"]["sides"] = qs["news-offices-o4"]["c-1"]["sides"] = {"model": "right"}
    ans = {"news-offices-o3": {"c-1": {"choice": "right", "note": ""}},
           "news-offices-o4": {"c-1": {"choice": "right", "note": "carried from news-offices-o3 (2026-11-30 03:44)"}}}
    items, _ = J.build(qs, ans)
    assert [(i["set"], i["id"]) for i in items] == [("news-offices-o4", "c-1")]


def test_a_rule_card_is_right_on_yes():
    qs = {"office-rule-1": {"01": {"id": "01", "kind": "office", "sides": {"rule": "yes"}}}}
    items, _ = J.build(qs, {"office-rule-1": {"01": {"choice": "yes", "note": ""}}})
    assert items[0]["model"] == "yes"
    items, _ = J.build(qs, {"office-rule-1": {"01": {"choice": "no", "note": ""}}})
    assert items == []
