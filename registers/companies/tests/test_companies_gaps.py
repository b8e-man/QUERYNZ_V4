"""The checks that keep the register's known gaps from coming back (3 December 2026,
docs/research/companies-plan-2026-12-03.md): every holding of the latest package carries its allocation and the day it
was filed; the past-roles backfill keeps moving; a company's issued shares count each allocation once. Invented rows in
a scratch schema of the sample database, rolled back."""
import datetime as dt
import os
import re

import pytest

from registers.companies import check, load
from registers.companies import monitor as M
from support import db

NOV = "companies-2026-11"
DOC = "0" * 64


@pytest.fixture()
def conn():
    if os.environ.get("QV4_NO_DB") or not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no sample database environment here (QV4_NO_DB, or no credential file)")
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as c:
        c.execute("CREATE SCHEMA scratch_gaps")
        c.execute("CREATE SCHEMA scratch_gaps_private")
        c.execute(load.sql("tables.sql", "scratch_gaps"))
        yield c
        c.rollback()


def t(name):
    return f"scratch_gaps.{name}"


def _holding(c, key, parcel, assignment="1", shares=100, started="2019-01-01", kind="individual", entity="companies/9429000000001",
             latest=True, last=NOV, extensive=False):
    c.execute(f"INSERT INTO {t('shareholders')} (key, entity_key, nzbn, shareholder_type, name, shares, allocation_status, "
              f"parcel, assignment, started_on, extensive, in_latest, first_file, last_file, source_note, document, place, "
              f"read_from, reader, profile, profile_version, loaded_at) VALUES (%s, %s, %s, %s, 'A Holder', %s, 'active', %s, "
              f"%s, %s, %s, %s, %s, %s, 'n', %s, 'line 1', 'text', 'r', 'p', 1, now())",
              (key, entity, entity.rsplit("/", 1)[1], kind, shares, parcel, assignment, started, extensive, latest, last, last,
               DOC))


def test_the_holdings_check_passes_when_every_latest_holding_carries_its_allocation_and_its_day(conn):
    _holding(conn, "a", "1")
    _holding(conn, "b", "1", "2")
    _holding(conn, "c", "2", kind="other")
    _holding(conn, "old", None, latest=False, last="companies-2026-08")       # only the export lists it: not counted
    lines, why = check.holdings_failed(conn, t)
    assert why == []
    assert "with their allocation 3" in lines[0] and "('other') 1" in lines[0]


def test_the_holdings_check_fails_on_a_holding_with_no_allocation_or_an_allocation_twice(conn):
    _holding(conn, "a", "1")
    _holding(conn, "b", None)
    _holding(conn, "c", "1")                    # parcel 1, assignment 1 again
    why = check.holdings_failed(conn, t)[1]
    assert any("1 holding(s)" in w and "no allocation" in w for w in why)
    assert any("allocation(s)" in w and "more than one row" in w for w in why)


def test_the_holdings_check_fails_when_the_filing_day_is_not_read(conn):
    for i in range(3):
        _holding(conn, f"k{i}", str(i), started=None)
    assert any("carry the day they were filed" in w for w in check.holdings_failed(conn, t)[1])


def test_the_holdings_check_fails_on_a_table_loaded_before_the_allocation_was_read(conn):
    conn.execute(f"ALTER TABLE {t('shareholders')} DROP COLUMN parcel CASCADE")
    lines, why = check.holdings_failed(conn, t)
    assert lines == [] and len(why) == 1 and "the load is owed" in why[0]


def test_issued_shares_count_a_joint_allocation_once(conn):
    view = re.search(r"CREATE OR REPLACE VIEW pub\.company_share_allocations AS(.*?);", load.sql("publish.sql"), re.S).group(1)
    conn.execute(f"CREATE VIEW scratch_gaps.alloc AS {view.replace('companies.shareholders', t('shareholders'))}")
    _holding(conn, "trustee", "1", "1", shares=200)
    _holding(conn, "person1", "1", "2", shares=200)        # held jointly: 200, not 400
    _holding(conn, "person2", "2", "1", shares=300)
    _holding(conn, "gone", "3", "1", shares=999, latest=False)
    got = conn.execute("SELECT allocations, holdings, issued_shares FROM scratch_gaps.alloc").fetchall()
    assert [tuple(int(x) for x in r) for r in got] == [(2, 3, 500)]


def _history_tables(c):
    c.execute(M.HISTORY_DDL.format(t=t("history_wanted"), i="scratch_gaps_hw_rank"))     # calls: tables.sql
    for n, status in (("9429000000001", "Registered"), ("9429000000002", "Registered"), ("9429000000003", "Removed")):
        c.execute(f"INSERT INTO {t('entities')} (key, register, nzbn, name, entity_type, status, in_latest, first_file, "
                  f"last_file, source_note, document, place, read_from, reader, profile, profile_version, loaded_at) "
                  f"VALUES (%s, 'companies', %s, 'X LIMITED', 'LTD', %s, true, %s, %s, 'n', %s, 'l', 'text', 'r', 'p', 1, now())",
                  (f"companies/{n}", n, status, NOV, NOV, DOC))
        c.execute(f"INSERT INTO {t('history_wanted')} (nzbn, rank, reason) VALUES (%s, %s, 'x')", (n, int(n[-1])))


def test_the_backfill_check_says_how_many_registered_companies_are_answered_and_when_the_queue_ends(conn):
    _history_tables(conn)
    now = dt.datetime(2026, 12, 3, 12, tzinfo=M.NZ)
    conn.execute(f"INSERT INTO {t('calls')} (nzbn, at, day, status, document, why) VALUES "
                 f"('9429000000001', %s, %s, 200, %s, 'history')", (now - dt.timedelta(hours=2), now.date(), DOC))
    lines, why = check.history_failed(conn, t, now=now)
    assert why == []
    assert lines[0].startswith("Past roles: 1 of 2 registered companies answered") and "2 queued entities" in lines[0]
    assert "the queue ends about" in lines[1]


def test_the_backfill_check_fails_when_no_call_is_made_for_two_days_with_work_queued(conn):
    _history_tables(conn)
    now = dt.datetime(2026, 12, 3, 12, tzinfo=M.NZ)
    conn.execute(f"INSERT INTO {t('calls')} (nzbn, at, day, status, document, why) VALUES "
                 f"('9429000000001', %s, %s, 200, %s, 'history')", (now - dt.timedelta(days=3), now.date(), DOC))
    why = check.history_failed(conn, t, now=now)[1]
    assert len(why) == 1 and "has made no call since" in why[0] and "2 entities waiting" in why[0]


def test_the_backfill_check_is_skipped_where_the_monitor_s_tables_are_not_held(conn):
    assert check.history_failed(conn, t) == ([], [])
