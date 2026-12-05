"""Panoptic's Parliament domain (products/board/panoptic/parliament.py) on a fake connection: invented members, no real
names. The fake answers each query the domain sends from fixture rows, applying the window the domain passes."""
import datetime as dt
import re

from products.board.panoptic import domain, hansard as P

D1, D2, OLD = dt.date(2026, 9, 22), dt.date(2026, 9, 23), dt.date(2026, 8, 1)
SINCE, UNTIL = dt.date(2026, 9, 16), dt.date(2026, 9, 23)

SECTIONS = [
    dict(key="2026-09-23/0", sitting_on=D2, section_index=0, proceeding="", subject="Wednesday", bill_title="", turns=0, url="u"),
    dict(key="2026-09-23/1", sitting_on=D2, section_index=1, proceeding="Start of Sitting Day", subject="Karakia/Prayers",
         bill_title="", turns=0, url="u"),
    dict(key="2026-09-23/2", sitting_on=D2, section_index=2, proceeding="Bills", subject="Widget Levy Bill",
         bill_title="Widget Levy Bill", turns=3, url="u"),
    dict(key="2026-09-23/3", sitting_on=D2, section_index=3, proceeding="Oral Questions to Ministers", subject="Finance",
         bill_title="", turns=4, url="u"),
    dict(key="2026-09-22/1", sitting_on=D1, section_index=1, proceeding="Debates", subject="Weather Report",
         bill_title="", turns=1, url="https://hansard.example/2026-09-22"),
    dict(key="2026-09-22/2", sitting_on=D1, section_index=2, proceeding="Presentation", subject="Petitions",
         bill_title="", turns=2, url="u"),
    dict(key="2026-08-01/1", sitting_on=OLD, section_index=1, proceeding="Bills", subject="Old Bill", bill_title="Old Bill",
         turns=2, url="u"),
]
SPEECHES = [
    dict(key="2026-09-23/2/1", sitting_on=D2, section_index=2, ordinal=1, member_name="Alpha, Hon Ann"),
    dict(key="2026-09-23/2/2", sitting_on=D2, section_index=2, ordinal=2, member_name="Beta, Bob"),
    dict(key="2026-09-23/2/3", sitting_on=D2, section_index=2, ordinal=3, member_name="Alpha, Hon Ann"),
    dict(key="2026-09-23/3/1", sitting_on=D2, section_index=3, ordinal=1, member_name="Beta, Bob"),
    dict(key="2026-09-23/3/2", sitting_on=D2, section_index=3, ordinal=2, member_name="Gamma, Hon Cy"),
    dict(key="2026-09-22/2/1", sitting_on=D1, section_index=2, ordinal=1, member_name="Gamma, Hon Cy"),
]
DAYS = [dict(sitting_on=D2, document="a" * 64)]
QUESTIONS = [
    dict(key="q1", title="101 (2026). Bob Beta to the Minister of Widgets", minister_name="Hon Cy Gamma",
         ministerial_display_name="Minister of Widgets", question_number=101, question_year=2026, question_released_on=D2,
         reply_present=True, question_text="How many widgets were levied?", question_text_names_address=False,
         document="b" * 64, citation_url=""),
    dict(key="q2", title="102 (2026). Ann Alpha to the Minister for Lanes", minister_name="Hon Cy Gamma",
         ministerial_display_name="Minister for Lanes", question_number=102, question_year=2026, question_released_on=D1,
         reply_present=False, question_text="Who lives at 1 Example Street?", question_text_names_address=True,
         document="", citation_url=""),
    dict(key="q0", title="100 (2026). Ann Alpha to the Minister for Lanes", minister_name="Hon Cy Gamma",
         ministerial_display_name="Minister for Lanes", question_number=100, question_year=2026, question_released_on=OLD,
         reply_present=True, question_text="Old.", question_text_names_address=False, document="", citation_url=""),
]
SEAT = {"Alpha, Hon Ann": "ge-2023/seat/alpha", "Beta, Bob": "ge-2023/seat/beta", "Gamma, Hon Cy": "ge-2023/seat/gamma"}
#: the links lane's member-on-the-day links join the old copy's turns, whose keys the split reuses for other turns: each
#: speech key here links to another member's seat, and the page must still name the member the roster prints
WRONG = {"Alpha, Hon Ann": "ge-2023/seat/gamma", "Beta, Bob": "ge-2023/seat/alpha", "Gamma, Hon Cy": "ge-2023/seat/beta"}
LINKS = [dict(row_a=f"hansard:{s['key']}", row_b=f"house:{WRONG[s['member_name']]}", rule="member-on-the-day@1",
              grade="confirmed") for s in SPEECHES]
LINKS += [dict(row_a="house:ge-2023/seat/beta", row_b="parliament:q1#asker", rule="member-on-the-day@1", grade="confirmed"),
          dict(row_a="house:ge-2023/seat/gamma", row_b="parliament:q1#minister", rule="member-on-the-day@1", grade="confirmed"),
          dict(row_a="house:ge-2023/seat/alpha", row_b="parliament:q2#asker", rule="member-on-the-day@1", grade="confirmed"),
          # links to other registers: Gamma 3, Beta 1; one to parliament never counts
          *[dict(row_a="companies:c%d" % i, row_b="house:ge-2023/seat/gamma", rule="r", grade="confirmed") for i in range(3)],
          dict(row_a="expenses:e1", row_b="house:ge-2023/seat/beta", rule="r", grade="confirmed"),
          dict(row_a="beehive:x", row_b="house:ge-2023/seat/beta", rule="r", grade="near")]
TERM = dt.date(2023, 10, 14)
MEMBERS = [dict(key="ge-2023/seat/alpha", name="ALPHA, Ann Maree", display_name="Ann ALPHA", name_key="ann alpha",
                party="Orange Party", route="electorate", electorate="ge-2023/riverside", from_on=TERM, to_by=None,
                ended_on=None),
           dict(key="ge-2023/seat/beta", name="BETA, Bob", display_name="Bob BETA", name_key="bob beta", party="Teal Party",
                route="electorate", electorate="ge-2023/hilltop", from_on=TERM, to_by=None, ended_on=None),
           dict(key="ge-2023/seat/gamma", name="GAMMA, Cy", display_name="Cy GAMMA", name_key="cy gamma",
                party="Orange Party", route="list", electorate="", from_on=TERM, to_by=None, ended_on=None)]
ELECTORATES = {"ge-2023/riverside": "Riverside", "ge-2023/hilltop": "Hilltop"}


class Cur:
    def __init__(self, rows, cols):
        self.description = [(c,) for c in cols]
        self._rows = [tuple(r.get(c) for c in cols) for r in rows]

    def __iter__(self):
        return iter(self._rows)


class Fake:
    def __init__(self, sections=SECTIONS, questions=QUESTIONS):
        self.sections, self.questions, self.sql = sections, questions, []

    def execute(self, sql, params=()):
        self.sql.append(sql)
        if "left join pub.electorates" in sql:              # members.labels: the seats asked and those sitting
            cols = ["key", "name", "display_name", "route", "from_on", "to_by", "ended_on", "electorate_name"]
            rows = [dict(m, electorate_name=ELECTORATES.get(m["electorate"])) for m in MEMBERS]
            return Cur(rows, cols)
        if sql.startswith("select office, holder, n from ("):   # members.offices_on: the newest holder of each office
            lo, hi = params
            got: dict = {}
            for q in sorted(self.questions, key=lambda q: q["question_released_on"]):
                if lo < q["question_released_on"] <= hi:
                    got[q["ministerial_display_name"]] = q["minister_name"]
            return Cur([{"office": o, "holder": h, "n": 1} for o, h in got.items()], ["office", "holder", "n"])
        cols =[c.split(" as ")[-1].strip() for c in re.match(r"select (?:distinct )?(.*?) from ", sql, re.S).group(1).split(", ")] \
            if not sql.startswith("select ref") and "as sitting" not in sql else None
        if "from pub.hansard_day_sections" in sql and "max(" not in sql:
            rows = [s for s in self.sections if params[0] <= s["sitting_on"] <= params[1]]
            return Cur(rows, cols)
        if "from pub.hansard_day_turns" in sql:
            return Cur([s for s in SPEECHES if s["sitting_on"] in params[0]], cols)
        if "from pub.hansard_days" in sql:
            return Cur([d for d in DAYS if d["sitting_on"] in params[0]], cols)
        if "from pub.parliament_written_questions" in sql and "max(" not in sql:
            return Cur([q for q in self.questions if params[0] <= q["question_released_on"] <= params[1]], cols)
        if sql.startswith("select row_a, row_b from pub.links"):
            refs = set(params[1])
            return Cur([l for l in LINKS if l["grade"] == "confirmed" and l["rule"].startswith("member-on-the-day")
                        and (l["row_a"] in refs or l["row_b"] in refs)], cols)
        if sql.startswith("select ref"):
            refs, own = set(params[0]), set(params[1])
            n = {}
            for l in LINKS:
                if l["grade"] != "confirmed":
                    continue
                for me, other in ((l["row_a"], l["row_b"]), (l["row_b"], l["row_a"])):
                    if me in refs and other.split(":")[0] not in own:
                        n[me] = n.get(me, 0) + 1
            return Cur([{"ref": k, "n": v} for k, v in n.items()], ["ref", "n"])
        if "from pub.members" in sql and "key = any" in sql:
            return Cur([m for m in MEMBERS if m["key"] in params[0]], cols)
        if "from pub.members" in sql:
            return Cur(MEMBERS, cols)
        if "as sitting" in sql:
            return Cur([{"sitting": max((s["sitting_on"] for s in self.sections), default=None),
                         "written": max((q["question_released_on"] for q in self.questions), default=None)}],
                       ["sitting", "written"])
        raise AssertionError(sql)


def run(f=None, since=SINCE, until=UNTIL, limit=domain.LIMIT, conn=None):
    return P.stories(conn or Fake(), since, until, f or {}, limit)


def test_contract():
    assert isinstance(P.DOMAIN, domain.Domain) and P.DOMAIN.key == "hansard"
    assert {x.key for x in P.DOMAIN.filters} == {"member", "party", "kind"}
    assert P.DOMAIN.sections == () and P.DOMAIN.lead is False and P.DOMAIN.ordered is True
    assert "23 September 2026" in P.DOMAIN.limits


def test_window_and_stories():
    got = run()
    keys = {s.key for s in got}
    assert "hansard:2026-08-01/1" not in keys and "parliament:q0" not in keys          # outside the window
    assert "hansard:2026-09-23/0" not in keys and "hansard:2026-09-23/1" not in keys    # a heading, the karakia
    assert "hansard:2026-09-22/1" in keys                                               # a debate with the chair's turn
    sat = [s for s in got if dict(s.tags)["kind"] != "written"]
    assert [s.on for s in sat] == sorted((s.on for s in sat), reverse=True)
    bill = next(s for s in got if s.key == "hansard:2026-09-23/2")
    assert bill.headline == "Widget Levy Bill" and bill.section == "Wednesday 23 September 2026"
    assert ("kind", "bills") in bill.tags
    assert "2 members spoke in 3 turns" in bill.blurb
    assert [n.text for n in bill.names] == ["Ann Alpha · Riverside", "Bob Beta · Hilltop"], "name · electorate"
    assert bill.names[0].ref == "house:ge-2023/seat/alpha"
    assert bill.source == "/doc/" + "a" * 64 and "daily PDF" in bill.source_label
    debate = next(s for s in got if s.key == "hansard:2026-09-22/1")
    assert debate.source.startswith("https://hansard.example") and debate.section == "Tuesday 22 September 2026"
    oral = next(s for s in got if s.key == "hansard:2026-09-23/3")
    assert oral.headline == "Bob Beta asked an oral question: Finance" and oral.section == "Wednesday 23 September 2026"
    assert oral.connections == 4                         # Beta 1 + Gamma 3; the near link and the House's own never count
    assert bill.connections == 1


def test_written_questions():
    got = {s.key: s for s in run()}
    q1 = got["parliament:q1"]
    assert q1.headline == "Bob Beta asked the Minister of Widgets: How many widgets were levied?"
    assert q1.section == "Written questions" and "101 (2026)" in q1.blurb and "reply is held" in q1.blurb
    assert [(n.text, n.ref) for n in q1.names] == [("Bob Beta · Hilltop", "house:ge-2023/seat/beta"),
                                                   ("Cy Gamma · Minister for Lanes, Widgets · list", "house:ge-2023/seat/gamma")]
    assert q1.source == "/doc/" + "b" * 64
    q2 = got["parliament:q2"]
    assert "Example Street" not in q2.headline + q2.blurb and P.NOT_SHOWN in q2.headline
    assert q2.source == "" and q2.source_label == "not held"


def test_filters():
    assert {s.section for s in run({"kind": "written"})} == {"Written questions"}
    assert {s.key for s in run({"kind": "bills"})} == {"hansard:2026-09-23/2"}
    assert {s.key for s in run({"member": "ann alpha"})} == {"hansard:2026-09-23/2", "parliament:q2"}
    teal = run({"party": "Teal Party"})
    assert {s.key for s in teal} == {"hansard:2026-09-23/2", "hansard:2026-09-23/3", "parliament:q1"}
    assert all(("party", "Teal Party") in s.tags for s in teal)
    assert {s.key for s in run({"name": "gamma"})} == {"hansard:2026-09-23/3", "hansard:2026-09-22/2", "parliament:q1",
                                                       "parliament:q2"}
    assert {s.key for s in run({"q": "widgets"})} == {"parliament:q1"}
    assert {s.key for s in run({"place": "riverside"})} == {"hansard:2026-09-23/2", "parliament:q2"}


def test_empty_window():
    conn = Fake()
    assert run(since=dt.date(2026, 11, 27), until=dt.date(2026, 12, 4), conn=conn) == []
    assert not any("pub.links" in s for s in conn.sql)          # nothing read past the empty window
    assert P.newest(conn) == {"sitting": D2, "written": D2}


def test_limit_shares_sections():
    got = run(limit=3)
    assert len(got) == 3 and {dict(s.tags)["kind"] for s in got} == {"bills", "oral", "debates"}
    assert len(run(limit=200)) == 6


def test_section_order_and_business():
    assert P.business("Bills", "") == "bills" and P.business("Presentation", "A Bill") == "bills"
    assert P.business("Oral Questions to Ministers", "") == "oral" and P.business("Oral Questions", "") == "oral"
    assert P.business("Valedictory Statements", "") == "debates" and P.business("General Debate", "") == "debates"
    assert P.business("Petitions, Papers, Select Committee Reports, and Introduction of Bills", "") == "house"
    assert P.business("Points of Order", "") == "house"
    got = run()
    sections = list(dict.fromkeys(s.section for s in got))
    assert sections == ["Wednesday 23 September 2026", "Tuesday 22 September 2026", "Written questions"]
    day = [s.key for s in got if s.section == "Wednesday 23 September 2026"]
    assert day == ["hansard:2026-09-23/2", "hansard:2026-09-23/3"], "a day in the House's own order"


def test_choices():
    conn = Fake()
    assert ("ann alpha", "Ann ALPHA (Orange Party)") in P.members_choice(conn)
    assert {v for v, _ in P.parties_choice(conn)} == {"Orange Party", "Teal Party"}
    assert [v for v, _ in P.kinds_choice(conn)] == ["bills", "oral", "debates", "house", "written"]


def test_sql_is_parameterised():
    conn = Fake()
    run({"q": "x'; drop table y; --", "member": "o'brien"}, conn=conn)
    assert not any("drop table" in s or "o'brien" in s for s in conn.sql)


def test_a_stage_takes_its_bill_from_the_section_before_it_on_the_same_day():
    """Arthur, 5 December 2026: the daily PDF prints a bill once, over its first stage."""
    rows = [dict(key="d/24", sitting_on=D1, section_index=24, subject="PLANNING BILL — Legislative Statement",
                 bill_title="PLANNING BILL"),
            dict(key="d/25", sitting_on=D1, section_index=25, subject="Third Reading", bill_title=None),
            dict(key="d/26", sitting_on=D1, section_index=26, subject="Valedictory", bill_title=None),
            dict(key="e/1", sitting_on=D2, section_index=1, subject="Third Reading", bill_title=None)]
    got = {r["key"]: r["bill_title"] for r in P.carried(rows)}
    assert got == {"d/24": "PLANNING BILL", "d/25": "PLANNING BILL", "d/26": None, "e/1": None}, "never across a day"
    assert P.headline_of("bills", "Bills", "Third Reading", "PLANNING BILL") == "PLANNING BILL — Third Reading"
    assert P.headline_of("bills", "Bills", "PLANNING BILL — Legislative Statement", "PLANNING BILL") == \
        "PLANNING BILL — Legislative Statement"
    assert P.headline_of("bills", "Bills", "Widget Levy Bill", "Widget Levy Bill") == "Widget Levy Bill"


def test_a_section_opens_its_own_inspector():
    s = next(s for s in run() if s.key == "hansard:2026-09-23/2")
    assert s.inspect == "hansard_day:2026-09-23/2" and P.DOMAIN.inspect is P.inspect
    assert P.inspect(Fake(), "court_judgments:x") is None


def test_the_text_is_cut_into_paragraphs():
    assert P._paragraphs(["  Hon ANN ALPHA (Party): Mr  Speaker,", "  I move.", "", "", "BOB BETA: No."]) == \
        ["Hon ANN ALPHA (Party): Mr Speaker, I move.", "BOB BETA: No."]


class SeatConn:
    """pub.members for seats_on_day: two terms of one member, a namesake with another first name, one who left."""
    ROWS = [dict(key="ge-2020/seat/list/x/jones-sam", name="JONES, Sam Geoffrey", from_on=dt.date(2020, 10, 17), ended_on=None),
            dict(key="ge-2023/seat/list/x/jones-sam", name="JONES, Sam Geoffrey", from_on=dt.date(2023, 10, 14), ended_on=None),
            dict(key="ge-2023/seat/hilltop", name="JONES, Kim", from_on=dt.date(2023, 10, 14), ended_on=None),
            dict(key="ge-2023/seat/gone", name="GONE, Al", from_on=dt.date(2023, 10, 14), ended_on=dt.date(2024, 1, 1))]

    def execute(self, sql, params=()):
        assert "from pub.members" in sql
        day = params[0]
        rows = [r for r in self.ROWS if r["from_on"] <= day and (r["ended_on"] is None or r["ended_on"] >= day)]
        cols = ["key", "name", "from_on", "ended_on"]
        return Cur(rows, cols)


def test_a_speaker_is_the_seat_held_that_day_by_surname_and_first_name():
    got = P.seats_on_day(SeatConn(), ["Jones, Hon Sam", "Jones, Kim", "Gone, Al", "Nobody, Dr Lee"], dt.date(2026, 9, 22))
    assert got == {"Jones, Hon Sam": "ge-2023/seat/list/x/jones-sam", "Jones, Kim": "ge-2023/seat/hilltop"}
    assert P.seats_on_day(SeatConn(), ["Jones, Hon Sam"], dt.date(2021, 5, 1)) == {"Jones, Hon Sam": "ge-2020/seat/list/x/jones-sam"}
    assert P.seats_on_day(SeatConn(), ["Jones, Hon Sam"], dt.date(2019, 5, 1)) == {}, "before the register's Parliaments"
