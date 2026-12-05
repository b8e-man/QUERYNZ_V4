"""A politician as Panoptic names them (products/board/panoptic/members.py): name · ministry · electorate or "list".
Invented members and offices; a fake db.rows answering the roll and the questions register."""
import datetime as dt

import pytest

from products.board import db
from products.board.panoptic import diary_views as V, hansard as H, members as M

TERM, OLD_TERM = dt.date(2023, 10, 14), dt.date(2020, 10, 17)
DAY = dt.date(2026, 9, 22)
ROLL = [
    dict(key="ge-2023/seat/riverside", name="QUILL, Ada Maree", display_name="Ada Maree QUILL", route="electorate",
         electorate_name="Riverside", from_on=TERM, to_by=None, ended_on=None),
    dict(key="ge-2023/seat/list/x/marsh-bo", name="MARSH, Bo", display_name="Bo MARSH", route="list",
         electorate_name=None, from_on=TERM, to_by=None, ended_on=None),
    dict(key="ge-2023/seat/hilltop", name="van DORN, Cleo", display_name="Cleo van DORN", route="by-election",
         electorate_name="Hilltop", from_on=dt.date(2025, 3, 1), to_by=None, ended_on=None),
    dict(key="ge-2023/seat/list/x/quill-dan", name="QUILL, Dan", display_name="Dan QUILL", route="list",
         electorate_name=None, from_on=TERM, to_by=None, ended_on=None),
    dict(key="ge-2020/seat/list/x/marsh-bo", name="MARSH, Bo", display_name="Bo MARSH", route="list",
         electorate_name=None, from_on=OLD_TERM, to_by=TERM, ended_on=None),
]
#: (released, office, holder): the Lanes office moves from Bo Marsh to Ada Quill on 1 September
QUESTIONS = [
    (dt.date(2026, 8, 1), "Minister for Lanes", "Hon Bo Marsh"),
    (dt.date(2026, 9, 1), "Minister for Lanes", "Hon Ada Quill"),
    (dt.date(2026, 9, 2), "Minister of Widgets", "Hon Ada Quill"),
    (dt.date(2026, 9, 2), "Minister of Widgets", "Hon Ada Quill"),
    (dt.date(2026, 9, 3), "Associate Minister of Gears", "Hon Ada Quill"),
    (dt.date(2026, 9, 4), "Prime Minister", "Rt Hon Bo Marsh"),
    (dt.date(2026, 9, 5), "Minister of Sprockets", "Hon Cleo van Dorn"),
    (dt.date(2026, 1, 5), "Minister for Kites", "Hon Dan Quill"),            # too old for the window
]


@pytest.fixture
def fake(monkeypatch):
    sql_seen = []

    def rows(conn, sql, params=()):
        sql_seen.append(sql)
        if "from pub.members m left join pub.electorates" in sql:
            seats, day = params[0], params[1]
            return [r for r in ROLL if r["key"] in seats or M.holds_day(r, day)]
        if sql.startswith("select office, holder, n from ("):
            lo, hi = params
            n, last = {}, {}
            for on, office, holder in sorted(QUESTIONS):
                if lo < on <= hi:
                    n[(office, holder)] = n.get((office, holder), 0) + 1
                    last[office] = holder
            return [{"office": o, "holder": h, "n": n[(o, h)]} for o, h in last.items()]
        if "select from_on, to_by, ended_on from pub.members where key" in sql:
            return [{k: r[k] for k in ("from_on", "to_by", "ended_on")} for r in ROLL if r["key"] == params[0]]
        raise AssertionError(sql)
    monkeypatch.setattr(db, "rows", rows)
    return sql_seen


def test_the_ministry_reads_minister_of_then_the_areas():
    assert M.ministry(["Minister of Widgets", "Minister for Lanes"]) == "Minister of Widgets, Lanes"
    assert M.ministry(["Prime Minister", "Minister responsible for Kites", "Associate Minister of Gears"]) == \
        "Prime Minister; Minister responsible for Kites; Associate Minister of Gears"
    assert M.ministry(["Minister of State for Widgets", "Minister for Lanes"]) == \
        "Minister of State for Widgets; Minister for Lanes", "a Minister of State is a title whole"
    assert M.ministry(["Minister of A", "Minister of B", "Minister of C", "Minister of D", "Minister of E",
                       "Minister of F"]) == "Minister of A, B, C, D and 2 more"
    assert M.ministry([]) == ""


def test_the_label_is_name_ministry_electorate_or_list():
    assert M.compose("Ada Quill", ["Minister of Widgets"], "Riverside") == "Ada Quill · Minister of Widgets · Riverside"
    assert M.compose("Bo Marsh", ["Minister of Widgets"], "") == "Bo Marsh · Minister of Widgets · list"
    assert M.compose("Bo Marsh", [], "") == "Bo Marsh · list", "no ministry, no empty part"


def test_names_lose_their_honours_and_the_rolls_capitals():
    assert M.printed_name("Rt Hon Bo Marsh") == "Bo Marsh"
    assert M.printed_name("Quill, Hon Dr Ada") == "Ada Quill"
    assert M.roll_name("QUILL, Ada Maree") == "Ada Quill", "the first given name"
    assert M.roll_name("McDORN, Cleo") == "Cleo McDorn"
    assert M.roll_name("van DORN, Cleo") == "Cleo van Dorn"
    assert M.roll_name("ORR-QUILL, Ada") == "Ada Orr-Quill"


def test_a_printed_name_matches_one_seat_by_first_name_and_surname():
    roll = [(r["key"], r["name"]) for r in ROLL if M.holds_day(r, DAY)]
    assert M.match("Hon Cleo van Dorn", roll) == "ge-2023/seat/hilltop"
    assert M.match("Hon Ada Quill", roll) == "ge-2023/seat/riverside"
    assert M.match("Hon Dan Quill", roll) == "ge-2023/seat/list/x/quill-dan", "a namesake surname is not the seat"
    assert M.match("Quill", roll) == "" and M.match("Hon Eve Quill", roll) == ""
    two = roll + [("other", "QUILL, Ada")]
    assert M.match("Ada Quill", two) == "", "never a guess between two"


def test_a_seat_ends_the_day_before_the_next_parliament():
    old = ROLL[4]
    assert M.holds_day(old, TERM - dt.timedelta(days=1)) and not M.holds_day(old, TERM)
    assert M.last_day(old, DAY) == TERM - dt.timedelta(days=1) and M.last_day(ROLL[0], DAY) == DAY


def test_labels_on_a_day_follow_the_newest_question_to_each_office(fake):
    got = M.labels(None, [r["key"] for r in ROLL], DAY, {"ge-2023/seat/riverside": "Quill, Hon Ada"})
    assert got["ge-2023/seat/riverside"] == \
        "Ada Quill · Minister of Widgets, Lanes; Associate Minister of Gears · Riverside", "the busiest office first"
    assert got["ge-2023/seat/list/x/marsh-bo"] == "Bo Marsh · Prime Minister · list", "Lanes moved to Ada Quill"
    assert got["ge-2023/seat/hilltop"] == "Cleo van Dorn · Minister of Sprockets · Hilltop", "a by-election seat"
    assert got["ge-2023/seat/list/x/quill-dan"] == "Dan Quill · list", "an office older than the window is not held"
    assert got["ge-2020/seat/list/x/marsh-bo"] == "Bo Marsh · list", "a seat not held on the day holds no office"
    assert len(fake) == 2, "one read of the roll and one of the questions, whatever the number of seats"
    before = M.labels(None, ["ge-2023/seat/list/x/marsh-bo"], dt.date(2026, 8, 20))
    assert before["ge-2023/seat/list/x/marsh-bo"] == "Bo Marsh · Minister for Lanes · list", "before the move"
    assert M.labels(None, ["nobody"], DAY) == {} and M.labels(None, [], DAY) == {}


def test_by_name_places_the_diaries_minister(fake):
    got = M.by_name(None, ["Hon Ada Quill", "Hon Cleo van Dorn", "Hon Eve Nobody"], DAY)
    assert got == {"Hon Ada Quill": "Ada Quill · Minister of Widgets, Lanes; Associate Minister of Gears · Riverside",
                   "Hon Cleo van Dorn": "Cleo van Dorn · Minister of Sprockets · Hilltop"}


def test_the_hansard_inspector_names_a_speaker_with_ministry_and_electorate(fake, monkeypatch):
    section = dict(key="2026-09-22/3", sitting_on=DAY, section_index=3, heading="", proceeding="Oral Questions",
                   subject="Widgets", bill_title="", turns=2, url="", document="")
    turns = [dict(key="t1", ordinal=1, member_name="Marsh, Bo", label_as_read="BO MARSH", role_text="Orange—Hilltop"),
             dict(key="t2", ordinal=2, member_name="Quill, Hon Ada", label_as_read="Hon ADA QUILL",
                  role_text="Minister of Widgets")]
    real = db.rows

    def rows(conn, sql, params=()):
        if "from pub.hansard_day_sections where key = %s" in sql:
            return [section]
        if "from pub.hansard_day_sections" in sql:
            return [section]
        if "from pub.hansard_day_turns" in sql:
            return turns
        if "select key, name, from_on, ended_on from pub.members" in sql:
            return [r for r in ROLL if M.holds_day(r, DAY)]
        return real(conn, sql, params)
    monkeypatch.setattr(db, "rows", rows)
    x = H.inspect(None, "hansard_day:2026-09-22/3")
    lines = dict(x.sections)["Speakers, in order"]
    assert [ln.text for ln in lines] == ["Bo Marsh · Prime Minister · list",
                                         "Ada Quill · Minister of Widgets, Lanes; Associate Minister of Gears · Riverside"]
    assert lines[1].note == "as printed: Minister of Widgets · 1 turn" and lines[1].ref == "house:ge-2023/seat/riverside"


def test_a_house_seats_own_inspector_is_titled_by_its_label(fake, monkeypatch):
    from products.board.panoptic import domain, record
    monkeypatch.setattr(record, "inspect", lambda conn, ref, open_href: domain.Inspection(title="Ada Maree QUILL · electorate"))
    x = H.inspect(None, "members:ge-2023/seat/riverside")
    assert x.title.startswith("Ada Quill · ") and x.title.endswith(" · Riverside")


def test_the_diaries_grid_names_each_minister_by_their_label(fake, monkeypatch):
    real = db.rows
    wk = dt.date(2026, 9, 14)

    def rows(conn, sql, params=()):
        if "from pub.minister_diary_meetings m" in sql:
            return [{"minister": "Hon Ada Quill", "wk": wk, "total": 3, "outside": 2, "media": 0},
                    {"minister": "Hon Eve Nobody", "wk": wk, "total": 1, "outside": 1, "media": 0}]
        if "select minister, portfolio, count(*) as n" in sql:
            return [{"minister": "Hon Eve Nobody", "portfolio": "Kites", "n": 3},
                    {"minister": "Hon Ada Quill", "portfolio": "Widgets", "n": 5}]
        if "max(entry_on) as last from pub.minister_diary_entries group by 1" in sql:
            return [{"minister": "Hon Ada Quill", "last": DAY}, {"minister": "Hon Eve Nobody", "last": DAY}]
        return real(conn, sql, params)
    monkeypatch.setattr(db, "rows", rows)
    html = V.grid(None, dt.date(2026, 8, 31), DAY, {}, lambda **k: "/x")
    assert ('Ada Quill<span class="dg-port">Minister of Widgets, Lanes; Associate Minister of Gears · Riverside</span>'
            in html)
    assert 'Eve Nobody<span class="dg-port">Kites</span>' in html, "a minister the roll cannot place keeps the diaries'"


def test_a_long_title_is_cut_at_a_word():
    long = "Lead Coordination Minister for the Response to the Inquiry into the Widget Works of the Northern Coast"
    got = M.ministry([long, "Minister of Widgets"])
    assert got.startswith("Lead Coordination Minister for the Response to the Inquiry…; ") and len(got) < 100
    assert got.endswith("; Minister of Widgets")


def test_speakers_on_several_days_are_placed_in_one_read(monkeypatch):
    seen = []

    def rows(conn, sql, params=()):
        seen.append(params)
        return [dict(key="ge-2020/seat/list/x/marsh-bo", name="MARSH, Bo", from_on=OLD_TERM, ended_on=None),
                dict(key="ge-2023/seat/list/x/marsh-bo", name="MARSH, Bo", from_on=TERM, ended_on=None)]
    monkeypatch.setattr(db, "rows", rows)
    got = H.seats_on_days(None, {dt.date(2023, 5, 1): ["Marsh, Hon Bo"], DAY: ["Marsh, Hon Bo", "Nobody, Al"]})
    assert got == {(dt.date(2023, 5, 1), "Marsh, Hon Bo"): "ge-2020/seat/list/x/marsh-bo",
                   (DAY, "Marsh, Hon Bo"): "ge-2023/seat/list/x/marsh-bo"}
    assert seen == [(DAY, dt.date(2023, 5, 1))], "one query for every day"
