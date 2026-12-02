"""The outcome of a judgment with no orders under its heading (outcome.py; card high-court-outcomes-are-not-read)."""
from registers.courts import outcome as O
from registers.courts import read as R


def pages(*texts):
    return {i: t for i, t in enumerate(texts, 1)}


CIVIL = pages(
    "IN THE HIGH COURT OF NEW ZEALAND\nCIV-2024-404-1\nBETWEEN   A LIMITED\n          Plaintiff\nAND       B LIMITED\n"
    "          Defendant\nJUDGMENT OF SMITH J\n[1]   The defendant applies to strike out the claim. The application "
    "in Jones v Brown was declined.\n",
    "[2]   Discussion of the law.\nResult\n[30]  The application to strike out is dismissed.\n"
    "Costs\n[31]  Costs are reserved.\n\nSolicitors:\nX Lawyers, Auckland\n")


def test_result_section_read_and_recital_before_it_ignored():
    got, basis = O.read(CIVIL)
    assert basis == "result section"
    assert got == ["application dismissed"]


def test_no_heading_reads_the_last_paragraphs_only():
    p = pages("JUDGMENT OF SMITH J\n[1]   The District Court's application was declined.\n[2]   Background.\n"
              "[3]   More.\n[4]   More.\n[5]   For these reasons I dismiss the appeal.\n[6]   Costs lie where they fall.\n")
    got, basis = O.read(p)
    assert basis == "last paragraphs"
    assert got == ["appeal dismissed"]


def test_verdict_words_and_judgment_entered():
    p = pages("Conclusion\n[20]  The appeal succeeds. There will be judgment for the plaintiff in the sum claimed.\n")
    got, _ = O.read(p)
    assert got == ["appeal allowed", "judgment entered"]


def test_nothing_dispositive_reads_nothing():
    p = pages("MINUTE OF SMITH J\n[1]   The matter is adjourned to a date to be fixed.\n[2]   Counsel are to confer.\n")
    assert O.read(p) == ([], None)


def test_sentence_kind_from_the_imposing_words_not_the_discussion():
    p = pages("SENTENCING NOTES OF SMITH J\n[10]  I have considered whether home detention is available.\n[11]  It is not.\n",
              "[40]  A starting point of four years.\n[41]  Mr X, please stand.\n[42]  I sentence you to three years and two "
              "months' imprisonment.\n")
    got, basis = O.read(p, sentencing=True)
    assert basis == "sentence"
    assert got == ["sentence: imprisonment"]


def test_home_detention_and_discharge():
    p = pages("[1]  Facts.\n[2]  You are sentenced to six months' home detention.\n[3]  On the second charge you are "
              "convicted and discharged.\n")
    assert O.read(p, sentencing=True)[0] == ["sentence: home detention", "sentence: convicted and discharged"]


def test_sentencing_with_no_sentence_falls_back_to_the_result():
    p = pages("Result\n[9]  The appeal against sentence is dismissed.\n")
    assert O.read(p, sentencing=True) == (["appeal dismissed"], "result section")


def test_the_reader_reads_outcomes_for_the_court_profiles_only():
    assert R.OUTCOME_READ <= R.JUDGMENT_SLUGS
    assert R.ERA not in R.OUTCOME_READ and R.TRIBUNAL not in R.OUTCOME_READ
    assert O.VERSION in R.CAPTION_READER
