"""Panoptic's companies domain (panoptic/companies.py) on a fake connection: sections, suppression, filters, window."""
from __future__ import annotations

import datetime as dt
import re

from products.board.panoptic import companies as C
from products.board.panoptic.domain import Domain, Story

D = dt.date
SINCE, UNTIL = D(2026, 11, 27), D(2026, 12, 4)
SECRET = "Hidden Person"


class Col:
    def __init__(self, n):
        self.name = n


class Conn:
    """Answers each query by its first `FROM pub.<view>` with that view's canned rows; records every call."""

    def __init__(self, tables: dict):
        self.tables, self.calls = tables, []

    def execute(self, sql, params=None):
        self.calls.append((sql, list(params or [])))
        view = re.search(r"FROM pub\.(\w+)", sql).group(1)
        if view == "company_changes":
            view = "status" if "kind = 'status'" in sql else "director_appointed"
        rows = self.tables.get(view, [])
        cols = list(rows[0]) if rows else ["key"]
        return type("Cur", (), {"description": [Col(c) for c in cols],
                                "fetchall": lambda _s: [tuple(r.get(c) for c in cols) for r in rows]})()


def director(key, on, subject="Alex Example", company="ALPHA TESTING LIMITED", suppressed=False, seen=None, ek="companies/1"):
    return {"key": key, "entity_key": ek, "subject": subject, "on_": on, "seen_on": seen or UNTIL,
            "document": "a" * 64, "suppressed": suppressed, "company": company}


def tables():
    return {
        "director_appointed": [director("d1", D(2026, 12, 2)), director("d2", D(2026, 11, 30), subject="", company="BLANK LIMITED"),
                               director("d3", D(2026, 12, 1), subject=SECRET, suppressed=True),
                               director("d4", D(2026, 12, 1), subject="Sam Sample", company="BETA HOLDINGS LIMITED", ek="companies/2")],
        "gazette_liquidations": [{"key": "g1", "notice": "2026-al0001", "on_": D(2026, 12, 2), "company": "GAMMA TRADING LIMITED",
                                  "company_number": None, "appointed_by": "shareholders", "appointed_on": D(2026, 11, 28),
                                  "corrigendum": False, "entity_key": "companies/3", "document": "b" * 64}],
        "status": [{"key": "s1", "entity_key": "companies/3", "before": "Registered", "after": "In Liquidation",
                    "on_": D(2026, 12, 3), "document": "c" * 64, "company": "GAMMA TRADING LIMITED"},
                   {"key": "s2", "entity_key": "companies/4", "before": "Registered", "after": "Voluntary Administration",
                    "on_": D(2026, 12, 3), "document": "c" * 64, "company": "DELTA BUILDERS LIMITED"}],
        "insolvency_companies": [{"key": "i1", "entity_key": "companies/3", "company": "GAMMA TRADING LIMITED",
                                  "insolvency_type": "Court Liquidation", "status": "Currently In Liquidation",
                                  "on_": D(2026, 12, 1), "document": "d" * 64, "suppressed": False},
                                 {"key": "i2", "entity_key": None, "company": "EPSILON FOODS LIMITED",
                                  "insolvency_type": "Voluntary Liquidation", "status": "Currently In Liquidation",
                                  "on_": D(2026, 11, 29), "document": "d" * 64, "suppressed": False},
                                 {"key": "i3", "entity_key": None, "company": SECRET, "insolvency_type": "Court Liquidation",
                                  "status": "", "on_": D(2026, 11, 29), "document": "d" * 64, "suppressed": True}],
        "company_insolvencies": [{"key": "f1", "entity_key": "companies/5", "company": "ZETA RETAIL LIMITED",
                                  "insolvency_type": "Receivership", "appointment_type": "", "on_": D(2026, 11, 28),
                                  "organisation": "A Firm", "document": "e" * 64, "place": "companies_insolvency.csv line 9"}],
    }


def run(f=None, limit=120, t=None):
    conn = Conn(tables() if t is None else t)
    return C.stories(conn, SINCE, UNTIL, f or {}, limit), conn


def text(s: Story) -> str:
    return " ".join([s.headline, s.blurb, s.source_label] + [n.text for n in s.names])


def test_domain_is_a_domain():
    assert isinstance(C.DOMAIN, Domain) and C.DOMAIN.key == "companies"
    assert C.DOMAIN.sections == ("New directors", "Liquidations", "Insolvencies")
    assert "region" in C.DOMAIN.limits and C.DOMAIN.date_column


def test_three_sections_newest_first_each_with_a_source():
    out, _ = run()
    assert {s.section for s in out} == {"New directors", "Liquidations", "Insolvencies"}
    assert [s.on for s in out] == sorted((s.on for s in out), reverse=True)
    assert all(s.source.startswith("/doc/") and s.source_label for s in out)
    lead = next(s for s in out if s.key == "director:d1")
    assert lead.headline == "Alex Example appointed director of ALPHA TESTING LIMITED"
    assert ("event", "director") in lead.tags and lead.names[1].ref == "companies:companies/1"


def test_a_suppressed_or_blank_name_never_reaches_a_story():
    out, _ = run()
    assert not any(SECRET in text(s) for s in out)
    assert not any(s.key in ("director:d2", "director:d3", "its:i3") for s in out)
    # the query itself excludes them too
    _, conn = run()
    sql = next(s for s, _ in conn.calls if "director_appointed" in s)
    assert "NOT coalesce(c.suppressed, false)" in sql and "coalesce(c.subject, '') <> ''" in sql


def test_one_story_per_company_the_gazette_first():
    out, _ = run()
    gamma = [s for s in out if any(n.text == "GAMMA TRADING LIMITED" for n in s.names)]
    assert [s.key for s in gamma] == ["gazette:g1"]
    va = next(s for s in out if s.key == "status:s2")
    assert va.section == "Insolvencies" and "Voluntary Administration" in va.headline
    assert any(s.key == "file:f1" and "A Firm" in s.blurb for s in out)
    assert any(s.key == "its:i2" for s in out)


def test_event_filter():
    for kind, section in (("director", "New directors"), ("liquidation", "Liquidations"), ("insolvency", "Insolvencies")):
        out, _ = run({"event": kind})
        assert out and {s.section for s in out} == {section}
    out, conn = run({"event": "director"})
    assert all("company_changes" in s for s, _ in conn.calls)
    assert run({"event": "nothing"})[0] == []


def test_name_and_word_filters_read_names_in_sql_and_again_here():
    out, conn = run({"name": "beta"})
    assert [s.key for s in out] == ["director:d4"]
    assert all("%beta%" in p for _, p in conn.calls)
    out, _ = run({"q": "zeta"})
    assert [s.key for s in out] == ["file:f1"]


def test_window_and_a_change_dated_after_it_was_seen():
    t = tables()
    t["director_appointed"] += [director("old", D(1987, 11, 4)), director("late", D(2026, 12, 3), seen=D(2026, 12, 1))]
    out, conn = run(t=t)
    assert not any(s.key in ("director:old", "director:late") for s in out)
    assert all(SINCE in p and UNTIL in p for _, p in conn.calls)


def test_empty_window():
    assert run(t={})[0] == []


def test_every_section_gets_a_share_of_the_limit():
    t = tables()
    t["director_appointed"] = [director(f"d{i}", D(2026, 12, 3), subject=f"Person {i}") for i in range(50)]
    out, _ = run(limit=9, t=t)
    assert len(out) == 9 and {s.section for s in out} == {"New directors", "Liquidations", "Insolvencies"}
