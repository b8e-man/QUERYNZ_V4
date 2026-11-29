from registers.news import offices as O

TEXT = "Labour finance spokesperson Barbara Edmonds said the caretaker Health Minister Simeon Brown was wrong."


def test_the_gate_keeps_an_office_whose_words_and_fields_are_printed():
    good = {"who": "e1", "office": "spokesperson", "words": "Labour finance spokesperson", "portfolio": "finance",
            "body": "Labour", "party": "Labour", "electorate": None, "list": None, "qualifier": "current"}
    made = {**good, "words": "Caretaker Health Minister", "electorate": "Hamilton West"}
    stranger = {**good, "who": "e9"}
    kept, dropped = O.gate([good, made, stranger], TEXT, {"e1", "e2"})
    assert kept == [good]
    assert [d["rule"] for d in dropped] == ["electorate not in the text", "not a person of the article"]


def test_independent_is_a_party_the_text_need_not_print():
    o = {"who": "e1", "office": "member of parliament", "words": "Barbara Edmonds", "portfolio": None, "body": None,
         "party": "independent", "electorate": None, "list": None, "qualifier": "current"}
    assert O.gate([o], TEXT, {"e1"})[0] == [o]


def test_an_office_reads_as_one_line():
    o = {"who": "e2", "office": "minister", "words": "caretaker Health Minister", "portfolio": "Health", "body": None,
         "party": None, "electorate": None, "list": None, "qualifier": "caretaker"}
    assert O.describe(o, {"e2": "Simeon Brown"}) == "Simeon Brown: caretaker minister · portfolio Health"


def test_the_sample_is_the_sentences_that_hold_the_offices_marked():
    text = "HEADLINE: H\n\nA first line. Labour finance spokesperson Barbara Edmonds spoke. Nothing here. The caretaker Health Minister replied."
    runs = O.context_runs(text, [{"words": "caretaker Health Minister"}, {"words": "Labour finance spokesperson"}])
    assert [r["text"] for r in runs if r.get("mark")] == ["Labour finance spokesperson", "caretaker Health Minister"]
    assert "Nothing here" not in "".join(r["text"] for r in runs) and "A first line" not in "".join(r["text"] for r in runs)


def test_the_sample_finds_words_however_quoted_in_the_headline_and_names_the_holder():
    # Arthur, 29 November 2026: "regenerate the sample texts where it does not contain the information required"
    text = ("HEADLINE: Green Party co-leader keen\n\nThe Prime Minister says she is on leave. Christopher Luxon said so. "
            "New Zealand’s first   female Prime Minister spoke.")
    runs = O.context_runs(text, [{"words": "Green Party co-leader"}, {"who": "e1", "words": "the Prime Minister"},
                                 {"words": "New Zealand's first female Prime Minister"}, {"words": "Minister for Nothing"}],
                          {"e1": "Christopher Luxon"})
    out = "".join(r["text"] for r in runs)
    marked = [r["text"] for r in runs if r.get("mark")]
    assert out.startswith("Headline: ") and "Green Party co-leader" in marked
    assert "Christopher Luxon" in marked and "The Prime Minister" in marked            # the holder's sentence comes too
    assert "New Zealand’s first   female Prime Minister" in marked                 # the article's own characters
    assert "(not in the text: “Minister for Nothing”)" in out


def test_the_read_s_text_has_no_headline_line_so_its_first_paragraph_is_the_article():
    text = "Minister for Women Nicola Grigg is taking leave.\n\nLuxon confirmed it."
    runs = O.context_runs(text, [{"words": "Minister for Women"}, {"words": "Grigg reveals"}], title="Grigg reveals diagnosis")
    out = "".join(r["text"] for r in runs)
    assert "Minister for Women Nicola Grigg is taking leave." in out and out.startswith("Headline: ")


def test_a_claim_is_shown_in_its_office_s_fields():
    # Arthur, 30 November 2026, on o2: "we have minister. we have a portfolio, but we have a new modifier: associate";
    # "\"minister (Trade Minister)\" just minister"; "\"Minister\": portfolio, party, time frame"
    base = {"who": "e1", "body": None, "party": None, "electorate": None, "list": None, "qualifier": "current"}
    assoc = {**base, "office": "associate minister", "title": "Associate Minister of Finance", "portfolio": "Finance"}
    assert O.shape(assoc) == {"office": "minister", "modifier": "associate", "portfolio": "Finance", "party": None, "when": "current"}
    trade = {**base, "office": "minister", "title": "Trade Minister", "portfolio": "Trade"}
    assert "title" not in O.shape(trade)
    sport = {**base, "office": "minister", "title": "sport minister", "portfolio": None, "party": "Labour", "qualifier": "former"}
    assert O.shape(sport) == {"office": "minister", "modifier": None, "portfolio": "sport", "party": "Labour", "when": "former"}
    care = {**trade, "qualifier": "caretaker"}
    assert O.shape(care)["modifier"] == "caretaker" and O.shape(care)["when"] == "current"
    leader = {**base, "office": "party leader", "title": "Opposition leader", "qualifier": "former"}
    assert O.shape(leader) == {"office": "party leader", "title": "Opposition leader", "party": None, "when": "former"}
    out = "".join(r["text"] for r in O.claim_lines(sport, "Grant Robertson"))
    assert "party: Labour" in out and "start and end dates not read" in out


def test_sentences_break_at_ends_not_at_titles_or_initials():
    b = "In Parliament.“Kāwanatanga was never,” said Dr. J. Smith at 1.5 p.m. today. “[MBIE] cannot.” Next!"
    assert [b[a:c] for a, c in O.sentences(b)] == ["In Parliament.", "“Kāwanatanga was never,” said Dr. J. Smith at 1.5 p.m. today.",
                                                  "“[MBIE] cannot.”", "Next!"]


def test_the_evidence_is_the_sentence_that_names_the_holder_with_the_office():
    text = ("HEADLINE: H\n\nThe National MP spoke first. National MP Penny Simmonds said no. "
            "Labour's Ruth Ngā Āhua is the finance minister. She said yes. Nothing. Nothing. Nothing. Nothing. Kiri Tane spoke.")
    o = lambda **k: {"who": "e1", "office": "member of parliament", "title": "MP", "words": "National MP", "portfolio": None,
                     "body": None, "party": "National", "electorate": None, "list": None, "qualifier": "current", **k}
    ev = O.evidence(text, o(), "Penny Simmonds")             # the words' second place, the one beside the holder
    assert ev["how"] == "same sentence" and "".join(r["text"] for r in ev["runs"]).startswith("National MP Penny Simmonds said no.")
    fin = o(office="minister", title="Minister of Finance", words="Minister of Finance", portfolio="Finance", party="Labour")
    ev = O.evidence(text.replace("finance minister", "Minister of Finance"), fin, "Ruth Nga Ahua")      # folded: macrons
    assert ev["how"] == "same sentence"
    ev = O.evidence(text + " The Minister of Finance left.", {**fin, "words": "The Minister of Finance"}, "Ruth Ngā Āhua")
    assert ev["how"] == "same sentence"                         # another form of the office, in the holder's sentence
    ev = O.evidence(text, o(words="Kiri Tane spoke", party=None), "Kiri Tane")
    assert ev["how"] == "same sentence"
    ev = O.evidence(text + " The MP was absent.", o(words="The MP was absent", party=None), "Mere Tui")
    assert ev["how"] == "none" and ev["runs"][0]["text"].startswith("No sentence in the article supports this")


def test_a_card_id_is_its_article_and_claim():
    o = {"who": "e1", "office": "mayor", "title": "Mayor", "words": "Mayor X", "portfolio": None, "body": "Nelson",
         "party": None, "electorate": None, "list": None, "qualifier": "current"}
    assert O.claim_id("a", o, "X") == O.claim_id("a", {**o, "who": "e7"}, "X") != O.claim_id("a", {**o, "body": "Tasman"}, "X")
