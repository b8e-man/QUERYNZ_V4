"""Register capitals set in ordinary case on Panoptic's stories (case.py). Display only."""
from products.board.panoptic.case import display as D


def test_register_capitals_read_in_ordinary_case_and_initialisms_stay():
    assert D("CWBR LIMITED: Registered to In Liquidation") == "CWBR Limited: Registered to In Liquidation"
    assert D("David John SAX appointed director of FRANKEL CONSULTANTS LIMITED") == \
        "David John Sax appointed director of Frankel Consultants Limited"
    assert D("Tim Benjamin DOYLE appointed director of GW SCOTT TRUSTEES 2016 LIMITED") == \
        "Tim Benjamin Doyle appointed director of GW Scott Trustees 2016 Limited"
    assert D("XXI LEARNING LIMITED") == "XXI Learning Limited"
    assert D("MAISEY HARRIS & CO LIMITED") == "Maisey Harris & Co Limited"
    assert D("PETER ALLAN WORK and others v IAG NEW ZEALAND LIMITED") == "Peter Allan Work and others v IAG New Zealand Limited"
    assert D("ANZ BANK NEW ZEALAND LIMITED") == "ANZ Bank New Zealand Limited"
    assert D("THE TRUSTEES OF THE SMITH FAMILY TRUST") == "The Trustees of the Smith Family Trust"
    assert D("SEAN O'BRIEN") == "Sean O'Brien"


def test_macrons_and_maori_small_words_and_mixed_case_untouched():
    assert D("TE RŪNANGA O NGĀI TAHU") == "Te Rūnanga o Ngāi Tahu"
    assert D("Newstalk ZB met 16 ministers") == "Newstalk ZB met 16 ministers"
    assert D("John A SMITH") == "John A Smith"
    assert D("") == ""


def test_a_lone_initialism_in_a_sentence_and_anonymised_initials_stay():
    assert D("Lan Pham asked the Minister responsible for RMA Reform about EAG members") == \
        "Lan Pham asked the Minister responsible for RMA Reform about EAG members"
    assert D("YXZ v WZZ") == "YXZ v WZZ"
    assert D("Hon Chris BISHOP") == "Hon Chris Bishop"
