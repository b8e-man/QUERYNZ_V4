"""The judges register and its joins (registers/courts/judges.py; Arthur, 5 December 2026). Invented names."""
import datetime as dt

from registers.courts import judges as J

D = dt.date


def rows():
    return [
        dict(key="g1", name="Anna Maree Kettle", role="barrister of Auckland a Judge of the High Court",
             body="Judge of the High Court", action="appointed", on=D(2012, 3, 1)),
        dict(key="g2", name="The Honourable Anna Maree Kettle", role="High Court Judge a Judge of the Court of Appeal",
             body="Judge of the Court of Appeal", action="appointed", on=D(2022, 4, 1)),
        dict(key="g3", name="Peter Robert Spoon", role="District Court Judge", body="District Court Judge",
             action="appointed", on=D(2009, 8, 1)),
        dict(key="g4", name="Paul Simon Spoon", role="Acting District Court Judge", body="District Court Judge",
             action="appointed", on=D(2015, 1, 1)),
        dict(key="g5", name="Hannah Ladle", role="solicitor of Auckland a Master of the High Court",
             body="Master of the High Court", action="appointed", on=D(2002, 6, 1)),
        dict(key="g6", name="Ivy Fork", role="District Court Judge to a Judge of the High Court",
             body="Judge of the High Court", action="appointed", on=D(2014, 1, 1)),
        dict(key="g7", name="Lena Grater", role="resigned as a Justice of the Peace", body="Justices of the Peace",
             action="resigned", on=D(2010, 1, 1)),
        dict(key="g8", name="Mark Sieve", role="a Judge of the Court of Appeal to be President of the Court of Appeal",
             body="President of Court of Appeal", action="appointed", on=D(2010, 6, 1)),
        dict(key="g9", name="Tom Sieve", role="Judge of the High Court", body="Judge of the High Court",
             action="appointed", on=D(2005, 1, 1)),
        dict(key="g10", name="Rua van Whisk", role="Judge of the High Court", body="Judge of the High Court",
             action="appointed", on=D(2016, 1, 1)),
    ]


IDX = J.index(J.judges_of(rows()))
NAME = {j.key: j.name for js in IDX.values() for j in js}


def joined(name, court="NZHC", on=D(2020, 1, 1)):
    o, k, _ = J.match(IDX, name, court, on)
    return NAME.get(k) if o == "joined" else o


def test_a_justice_of_the_peace_is_not_a_judge_and_one_person_is_one_judge():
    assert "grater" not in IDX
    assert [j.name for j in IDX["kettle"]] == ["Anna Maree Kettle"], "two notices, one judge, the fullest name"


def test_every_printed_form_finds_its_judge():
    for form in ("Kettle J", "KETTLE J", "Kettle", "Justice Kettle", "Anna Kettle J", "A M Kettle"):
        assert joined(form) == "Anna Maree Kettle", form
    assert joined("Kettle", "NZSC") == "Anna Maree Kettle", "a bare name in an appellate court is a senior judge"
    assert joined("van Whisk J") == "Rua van Whisk", "a particle stays with the surname"


def test_the_title_says_the_bench_not_the_citing_court():
    assert joined("Judge P R Spoon", "NZSC") == "Peter Robert Spoon", "a Supreme Court judgment names the judge below"
    assert joined("Judge Kettle") == "no judge", "Kettle sat on no District Court bench"
    assert joined("Associate Judge Ladle") == "Hannah Ladle", "a Master is an associate judge"
    assert joined("Ladle J") == "no judge"


def test_two_judges_that_fit_are_left_unjoined_and_initials_tell_them_apart():
    assert joined("Judge Spoon", "NZDC") == "ambiguous"
    assert joined("Judge P R Spoon", "NZDC") == "Peter Robert Spoon"
    assert joined("Judge Spoon", "NZDC", D(2012, 1, 1)) == "Peter Robert Spoon", "the other was not yet appointed"
    assert joined("Judge Q Spoon", "NZDC") == "no judge"


def test_a_judgment_before_the_appointment_is_not_the_judge_unless_a_notice_says_the_judge_already_sat():
    assert joined("Fork J", on=D(2013, 1, 1)) == "no judge"
    assert joined("Fork J", on=D(2013, 11, 1)) == "Ivy Fork", "120 days' lead: a notice can follow the warrant"
    assert joined("Kettle J", on=D(2015, 1, 1)) == "Anna Maree Kettle"
    assert joined("Judge Fork", "NZDC", D(2001, 1, 1)) == "Ivy Fork", "'District Court Judge to a Judge': already sat"


def test_a_chief_or_a_president_is_only_the_judge_a_notice_names_so():
    assert joined("Sieve P", "NZCA") == "Mark Sieve"
    assert joined("Sieve J") == "ambiguous"
    assert joined("Kettle CJ") == "no judge" and joined("Kettle P") == "no judge"


def test_what_names_nobody_is_said_so():
    for form in ("Chief Justice", "The Court", "", "J"):
        assert joined(form) == "not a name", form


def test_names_fold_apostrophes_accents_and_case():
    assert J.fold("O’Regan") == J.fold("OʼRegan") == J.fold("O'REGAN") == "oregan"
    assert J.fold("Kós") == "kos"
    assert J.court_of("[2020] NZHC 123") == "NZHC" and J.court_of("") == ""
