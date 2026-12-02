"""The courts' numbering and the read share per profile (coverage.py; the courts plan, 3 December 2026)."""
from registers.courts import coverage as C


def test_numbering_counts_held_against_the_highest_number():
    cites = ["[2024] NZSC 1", "[2024] NZSC 2", "[2024] NZSC 10", "[2024] NZSC 2", None, "NZTDT 2024/6", "[2024] NZDC 500"]
    cells = C.numbering(cites, 2026)
    assert cells[("NZSC", 2024)] == {"held": 3, "top": 10, "share": 0.3, "short": True}
    # a court that publishes a selection is counted, never short
    assert cells[("NZDC", 2024)]["short"] is False
    assert len(cells) == 2


def test_the_running_year_and_a_mistyped_year_are_never_short():
    cells = C.numbering(["[2026] NZSC 1", "[2026] NZSC 100", "[2103] NZSC 5"], 2026)
    assert cells == {("NZSC", 2026): {"held": 2, "top": 100, "share": 0.02, "short": False}}


def test_by_court_sums_the_years_and_names_the_short_ones():
    cells = C.numbering(["[2023] NZSC 1", "[2023] NZSC 2", "[2024] NZSC 1", "[2024] NZSC 4"], 2026)
    got = C.by_court(cells)["NZSC"]
    assert (got["held"], got["top"], got["short years"], got["share"]) == (4, 6, [2024], 0.667)


def test_unread_share_per_profile_and_the_hosts_of_the_unrecognised():
    rows = [("courts-nzhc-civil-judgment", "read", "www.courtsofnz.govt.nz", 95),
            ("courts-nzhc-civil-judgment", "waiting: text reader", "www.courtsofnz.govt.nz", 5),
            ("courts-waitangi-report", "read", "waitangitribunal.govt.nz", 80),
            ("courts-waitangi-report", "set aside", "waitangitribunal.govt.nz", 20),
            (None, "set aside", "forms.justice.govt.nz", 7), (None, "caught", "x", 2)]
    got = C.unread(rows)
    assert got["courts-nzhc-civil-judgment"]["short"] is False and got["courts-nzhc-civil-judgment"]["waiting"] == 5
    assert got["courts-waitangi-report"]["short"] is True and got["courts-waitangi-report"]["share unread"] == 0.2
    assert got["(none)"]["hosts"] == {"forms.justice.govt.nz": 7} and got["(none)"]["caught"] == 2
    assert got["(none)"]["short"] is False


def test_lines_are_counts_and_words_only():
    acc = {"numbering": C.by_court(C.numbering(["[2024] NZSC 1", "[2024] NZSC 4", "[2024] NZHC 9"], 2026)),
           "unread": C.unread([(None, "set aside", "h", 3)])}
    out = C.lines(acc)
    assert out[:2] == ["numbering NZHC (selective): 1 of 9 numbers held (11%)", "numbering NZSC (publishes all): 2 of 4 numbers held (50%); short in 2024"]
    assert out[2].startswith("unread (none): 3 of 3 not read (100%;") and out[2].endswith("(h 3)")
