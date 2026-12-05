"""Panoptic's ministers' diaries domain (panoptic/diaries.py) on a fake connection: flagged texts, filters, window, empty."""
from __future__ import annotations

import datetime as dt
import re

from products.board.panoptic import diaries as M
from products.board.panoptic.domain import Domain, Story

D = dt.date
SINCE, UNTIL = D(2026, 8, 24), D(2026, 8, 31)
ADDRESS = "12 Hidden Street"


class Col:
    def __init__(self, n):
        self.name = n


class Conn:
    def __init__(self, tables: dict):
        self.tables, self.calls = tables, []

    def execute(self, sql, params=None):
        self.calls.append((sql, list(params or [])))
        view = re.search(r"FROM pub\.(\w+)", sql).group(1)
        if view == "minister_diary_releases" and "max(last_on)" in sql:
            rows = [{"last_on": self.tables.get("newest")}]
        elif view == "minister_diary_releases":
            rows = [{"minister": m} for m in sorted({e["minister"] for e in self.tables.get("entries", [])})]
        else:
            rows = self.tables.get("entries" if view == "minister_diary_entries" else "attendees", [])
        cols = list(rows[0]) if rows else ["key"]
        return type("Cur", (), {"description": [Col(c) for c in cols],
                                "fetchall": lambda _s: [tuple(r.get(c) for c in cols) for r in rows]})()


def entry(key, on, minister="Hon Test Minister", portfolio="Housing", meeting="MEET: Example Trust",
          attendees="Example Trust", m_addr=False, a_addr=False, withheld=None):
    return {"key": key, "release": "rel1", "minister": minister, "portfolio": portfolio, "entry_on": on,
            "time": "9:00 am", "meeting": meeting, "attendees": attendees, "withheld": withheld or [],
            "meeting_names_address": m_addr, "attendees_names_address": a_addr, "entry_document": "a" * 64,
            "document": "b" * 64, "page": 3, "month": "2026-08", "file_name": "Hon Test Minister - August 2026.pdf"}


def att(entry_key, pos, name, kind="organisation", crown=False, a_addr=False):
    return {"entry": entry_key, "position": pos, "attendee": name, "kind": kind, "crown": crown,
            "attendees_names_address": a_addr}


def tables():
    return {
        "newest": D(2026, 8, 31),
        "entries": [entry("e1", D(2026, 8, 28), meeting="Housing supply", attendees="Example Trust, Officials"),
                    entry("e2", D(2026, 8, 27), minister="Hon Other Minister", portfolio="Associate Transport",
                          meeting="Visit at " + ADDRESS, attendees="Carrier Ltd", m_addr=True),
                    entry("e3", D(2026, 8, 26), meeting="Catch-up", attendees="Pat Person, " + ADDRESS, a_addr=True),
                    entry("e4", D(2026, 8, 25), meeting="MEET: Sample Group", attendees="-", withheld=["attendees"])],
        "attendees": [att("e1", 1, "Example Trust"), att("e1", 2, "Officials", kind="group"),
                      att("e1", 3, "Ministry of Testing", kind="crown", crown=True),
                      att("e2", 1, "Carrier Ltd"),
                      att("e3", 1, "Pat Person", kind="person", a_addr=True)],
    }


def run(f=None, t=None, since=SINCE, until=UNTIL, limit=120):
    conn = Conn(tables() if t is None else t)
    return M.stories(conn, since, until, f or {}, limit), conn


def text(s: Story) -> str:
    return " ".join([s.headline, s.blurb, s.source_label, s.section] + [n.text for n in s.names] + [v for _, v in s.tags])


def test_domain_is_a_domain():
    assert isinstance(M.DIARY, Domain) and M.DIARY.key == "diaries"      # the Diary tab (5 December 2026)
    assert [f.key for f in M.DIARY.filters] == ["minister", "portfolio"]
    assert "arrears" in M.DIARY.limits and "arrears" in M.DOMAIN.limits


def test_a_meeting_with_who_attended_from_the_release():
    out, _ = run()
    s = next(s for s in out if s.key == "e1")
    assert s.headline == "Hon Test Minister met Example Trust, Ministry of Testing about Housing supply"
    assert s.section == "Hon Test Minister" and s.on == D(2026, 8, 28)
    assert s.source == "/doc/" + "b" * 64 + "#page=3" and s.source_label.startswith("diary release, 2026-08")
    assert [n.text for n in s.names] == ["Hon Test Minister", "Example Trust", "Ministry of Testing"]
    assert ("portfolio", "Housing") in s.tags
    assert [x.on for x in out] == sorted((x.on for x in out), reverse=True)


def test_a_flagged_address_never_reaches_a_story():
    out, conn = run()
    assert not any(ADDRESS in text(s) for s in out)
    e2 = next(s for s in out if s.key == "e2")
    assert e2.headline == "Hon Other Minister met Carrier Ltd about " + M.WITHHELD_MEETING
    e3 = next(s for s in out if s.key == "e3")
    assert e3.headline == "Hon Test Minister: Catch-up" and [n.text for n in e3.names] == ["Hon Test Minister"]
    # the attendees of a flagged entry are never even asked for
    asked = next(p for s, p in conn.calls if "minister_diary_attendees" in s)[0]
    assert "e3" not in asked
    assert "location" not in next(s for s, _ in conn.calls if "minister_diary_entries" in s).split("WHERE")[0]


def test_withheld_fields_are_said():
    out, _ = run()
    e4 = next(s for s in out if s.key == "e4")
    assert e4.headline == "Hon Test Minister: MEET: Sample Group" and "withholds: attendees" in e4.blurb


def test_minister_and_portfolio_filters():
    out, conn = run({"minister": "Hon Other Minister"})
    assert [s.key for s in out] == ["e2"]
    assert "Hon Other Minister" in conn.calls[0][1]
    out, conn = run({"portfolio": "transport"})
    assert [s.key for s in out] == ["e2"] and "%transport%" in conn.calls[0][1]
    assert M.ministers(Conn(tables())) == [("Hon Other Minister", "Hon Other Minister"), ("Hon Test Minister", "Hon Test Minister")]


def test_name_and_word_filters_never_match_a_flagged_text():
    assert [s.key for s in run({"q": "hidden street"})[0]] == []
    assert [s.key for s in run({"name": "pat person"})[0]] == []
    assert [s.key for s in run({"name": "carrier"})[0]] == ["e2"]
    assert [s.key for s in run({"q": "housing supply"})[0]] == ["e1"]
    sql = run({"q": "x"})[1].calls[0][0]
    assert "NOT coalesce(e.meeting_names_address, false)" in sql and "NOT coalesce(e.attendees_names_address, false)" in sql


def test_window():
    out, conn = run(since=D(2026, 8, 27), until=D(2026, 8, 28))
    assert {s.key for s in out} == {"e1", "e2"}
    assert conn.calls[0][1][:2] == [D(2026, 8, 27), D(2026, 8, 28)]


def test_empty_window_says_what_the_newest_release_covers():
    t = tables()
    t["entries"], t["attendees"] = [], []
    out, conn = run(t=t, since=D(2026, 11, 27), until=D(2026, 12, 4))
    assert out == []
    assert M.empty(conn) == "No meetings in this window: the newest release covers to 31 August 2026."
    assert M.newest(conn) == D(2026, 8, 31)
    t["newest"] = None
    assert M.empty(Conn(t)) == "No diary release is held."


def test_the_default_page_is_every_ministers_meetings_a_day_a_section_by_start_time():
    t = tables()
    t["entries"] = [dict(entry("a", D(2026, 8, 27), minister="Hon Zed Minister"), time="2.30 pm"),
                    dict(entry("b", D(2026, 8, 28)), time="10:00am - 11am"),
                    dict(entry("c", D(2026, 8, 27), minister="Hon Ann Minister"), time="9:15am"),
                    dict(entry("d", D(2026, 8, 27)), time="all day"),
                    dict(entry("e", D(2026, 8, 27), minister="Hon Bob Minister"), time="09:15")]
    got = M.by_day(Conn(t), SINCE, UNTIL, {}, 120)
    assert [s.key for s in got] == ["b", "c", "e", "a", "d"], "newest day first; by start time, then the minister"
    assert got[0].section == "Friday 28 August 2026" and got[1].section == "Thursday 27 August 2026"
    assert M.minutes("12:30pm") == 750 and M.minutes("12 am") == 0 and M.minutes("") == 1440
    assert M.minutes("0800 - 0830") == 480 and M.minutes("1200 - 1400") == 720 and M.minutes("all day") == 1440
    assert M.DOMAIN.stories is M.by_day and M.DOMAIN.default_window is M.day_window
