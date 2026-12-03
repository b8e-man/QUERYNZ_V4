"""D2 (3 December 2026): a not-read notice whose title form was never seen is a new kind of notice: counted and named by
number, never a failure; the known list holds hashes, never a title's words."""
from registers.gazette import check, notices


def test_a_title_s_form_is_its_first_two_words_after_a_corrigendum_or_notice_of():
    assert notices.title_form("Corrigendum—Notice of Intention to Take Land") == "intention to"
    assert notices.title_form("Land Acquired for Road—Example Road, Exampleton") == "land acquired"
    assert notices.title_form("The 2019 Example Order") == "example order"
    assert notices.title_form("") == ""


def test_a_new_form_is_named_by_number_and_the_known_list_holds_no_words(tmp_path):
    rows = [("2019-ln1", "Land Acquired for Road", "not read"), ("2019-ln2", "Land Acquired for School", "not read"),
            ("2019-go3", "Appointment of Ann Example", "gazette-public-appointment")]
    p = str(tmp_path / "forms.txt")
    assert check.write_known_forms(rows, p) == 1, "one not-read form; a read notice's title is never listed"
    text = open(p, encoding="utf-8").read()
    assert "land" not in text.lower() and "example" not in text.lower()
    known = check.known_forms(p)
    later = rows + [("2026-ln9", "Notice of Example Kind Never Seen", "not read"), ("2026-go8", "Land Acquired", "not read")]
    assert check.new_forms(later, known) == {"go": ["2026-go8"], "ln": ["2026-ln9"]}, "a form is new within its section"
    assert check.new_forms(rows, known) == {}


def test_the_known_list_is_shipped():
    assert len(check.known_forms()) > 1000
