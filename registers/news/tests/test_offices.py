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


# ── an office's time (o4; Arthur, 30 November 2026: "former indicates that this was in the past and is no longer ...";
# "yes. but this is a field that may require updating over time as the information will mostly come in piecemeal") ──

def test_dates_are_read_from_the_words_only_as_precisely_as_they_say():
    assert O.resolve("appointed in March 2023", "2026-11-25") == {"date": "2023-03", "precision": "month"}
    assert O.resolve("since 2017") == {"date": "2017", "precision": "year"}
    assert O.resolve("sworn in on 27 November 2023") == {"date": "2023-11-27", "precision": "day"}
    assert O.resolve("between 2006 and 2010", side="start")["date"] == "2006"
    assert O.resolve("between 2006 and 2010", side="end")["date"] == "2010"
    assert O.resolve("2017-2023", side="end")["date"] == "2023"
    assert O.resolve("resigned last year", "2026-11-25", "end") == {"date": "2025", "precision": "year"}
    assert O.resolve("in March", "2026-11-25") == {"date": "2026-03", "precision": "month"}
    assert O.resolve("in December", "2026-11-25") == {"date": "2025-12", "precision": "month"}
    assert O.resolve("two years ago", "2026-11-25") == {"date": "2024", "precision": "year"}
    assert O.resolve("resigned last year")["date"] is None             # a relative phrase needs the article's date
    assert O.resolve("newly appointed", "2026-11-25")["date"] is None  # nothing guessed beyond the words
    assert O.resolve("on Monday", "2026-11-25")["date"] is None


def test_time_words_not_in_the_text_lose_the_time_and_keep_the_office():
    o = {"who": "e1", "words": "Health Minister", "start": "appointed in 2023", "start_date": "2023", "end": None, "end_date": None}
    got = O.gate_time([o, {**o, "start": "since 2017"}], "Health Minister X was appointed in 2023.")
    assert got[0]["start"] == "appointed in 2023" and "time_dropped" not in got[0]
    assert got[1]["start"] is None and got[1]["time_dropped"][0]["rule"] == "start words not in the text"


def _ob(article, published, status="current", start=None, end=None, **ident):
    o = {"office": "minister", "title": "Health Minister", "words": "Health Minister", "portfolio": "Health", "body": None,
         "party": None, "electorate": None, "list": None, "qualifier": status, "start": start, "end": end, **ident}
    return O.observation(o, "Simeon Brown", article, published, "t")


def test_a_term_comes_together_piecemeal():
    one = O.term([_ob("a", "2026-03-01")])
    assert one["status"] == "current" and one["start"]["kind"] == "by" and one["start"]["date"] == "2026-03-01"
    assert one["end"]["not_before"]["date"] == "2026-03-01" and "by" not in one["end"]
    two = O.term([_ob("a", "2026-03-01"), _ob("b", "2026-06-01"), _ob("c", "2026-02-01", start="appointed in March 2023")])
    assert two["start"] == {"kind": "stated", "date": "2023-03", "precision": "month", "words": ["appointed in March 2023"], "articles": 1}
    assert two["end"]["not_before"]["date"] == "2026-06-01" and two["end"]["not_before"]["articles"] == 1
    assert two["articles"] == 3


def test_conflicting_starts_are_all_kept_and_agreeing_ones_refine():
    t = O.term([_ob("a", "2026-01-01", start="since 2023"), _ob("b", "2026-02-01", start="appointed in March 2023"),
                _ob("c", "2026-03-01", start="appointed in May 2023"), _ob("d", "2026-03-02", start="appointed in May 2023"),
                _ob("e", "2026-03-03", start="appointed in May 2023")])
    assert t["start"]["date"] == "2023-05" and t["start"]["articles"] == 3      # the best supported first
    assert [(c["date"], c["words"]) for c in t["start"]["conflicts"]] == [("2023-03", ["since 2023", "appointed in March 2023"])]
    assert "conflicts" not in O.term([_ob("a", "2026-01-01", start="since 2023"), _ob("b", "2026-01-02", start="in March 2023")])["start"]


def test_former_at_a_date_after_held_dates_bounds_the_end_both_ways():
    t = O.term([_ob("a", "2026-03-01"), _ob("b", "2026-06-01"), _ob("c", "2026-11-25", "former"), _ob("d", "2026-11-28", "former")])
    assert t["status"] == "former" and t["status_as_of"] == "2026-11-28"
    assert t["end"]["kind"] == "bounds" and t["end"]["not_before"]["date"] == "2026-06-01"
    assert t["end"]["by"]["date"] == "2026-11-25" and t["end"]["by"]["articles"] == 1
    assert t["start"]["kind"] == "by" and t["start"]["date"] == "2026-03-01"
    later = O.term([_ob("a", "2026-03-01", "former"), _ob("b", "2026-06-01")])       # former, then held again
    assert "by" not in later["end"] and later["end"]["former_before_held"][0]["date"] == "2026-03-01"
    stated = O.term([_ob("a", "2026-11-25", "former", end="resigned last year")])
    assert stated["end"] == {"kind": "stated", "date": "2025", "precision": "year", "words": ["resigned last year"], "articles": 1}
    assert stated["start"]["kind"] == "by" and (stated["start"]["date"], stated["start"]["precision"]) == ("2025", "year")
    since = O.term([_ob("a", "2026-11-27", "former", start="since 2020")])
    assert (since["end"]["not_before"]["date"], since["end"]["not_before"]["precision"]) == ("2020", "year")
    assert since["end"]["by"]["date"] == "2026-11-27"


def test_precision_is_kept_and_an_undated_start_is_kept_as_words():
    t = O.term([_ob("a", "2026-11-25", start="since 2017")])
    assert t["start"]["date"] == "2017" and t["start"]["precision"] == "year"
    n = O.term([_ob("a", "2026-11-25", start="newly appointed")])
    assert n["start"]["kind"] == "by" and n["start"]["undated"] == ["newly appointed"]
    assert "newly appointed" in O.show_side(n, "start") and "held by 2026-11-25" in O.show_side(n, "start")


def test_observations_are_stored_and_never_rewritten(tmp_path):
    p = tmp_path / "obs.jsonl"
    a, b = _ob("a", "2026-03-01"), _ob("b", "2026-06-01")
    assert O.store(p, [a]) == 1
    before = p.read_text()
    assert O.store(p, [a, b]) == 1 and p.read_text().startswith(before)
    assert len(p.read_text().splitlines()) == 2


def test_an_office_s_identity_is_its_fields_not_the_minister_s_party():
    a = _ob("a", "2026-03-01", party="National")["identity"]
    b = _ob("b", "2026-03-01")["identity"]
    assert O.identity_key(a) == O.identity_key(b)
    assert O.identity_key(a) != O.identity_key(_ob("c", "2026-03-01", portfolio="Finance")["identity"])
    lead = lambda p: O.identity({"office": "party leader", "party": p, "body": p, "qualifier": "current"}, "X")
    assert O.identity_key(lead("Labour")) != O.identity_key(lead("National"))


def test_the_card_shows_the_sentence_that_gives_the_date():
    text = ("HEADLINE: H\n\nHealth Minister Simeon Brown spoke on Monday. Nothing here. "
            "Brown was appointed in March 2023, after the reshuffle.")
    o = {"who": "e1", "office": "minister", "title": "Health Minister", "words": "Health Minister", "portfolio": "Health",
         "body": None, "party": None, "electorate": None, "list": None, "qualifier": "current",
         "start": "appointed in March 2023", "end": None}
    ev = O.evidence(text, o, "Simeon Brown")
    runs = O.time_evidence(text, o, "Simeon Brown", ev["runs"])
    assert O.shows(runs, "appointed in March 2023") and "appointed in March 2023" in [r["text"] for r in runs if r.get("mark") == "quote"]
    ob = O.observation(o, "Simeon Brown", "a", "2026-11-25", "t")
    out = "".join(r["text"] for r in O.claim_lines(o, "Simeon Brown", {"own": O.term([ob]), "across": None}))
    assert "start: 2023-03 (month), stated: “appointed in March 2023”" in out and "as of the article's date, 2026-11-25" in out
    assert "end: not stated; not before 2026-11-25" in out
