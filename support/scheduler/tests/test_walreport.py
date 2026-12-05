import datetime as dt
import json
import os

import pytest

from support import db
from support.scheduler import walreport as W


def test_the_report_sums_each_job_s_wal_and_sets_it_beside_the_server_s(tmp_path):
    now = dt.datetime(2026, 12, 6, 12, tzinfo=dt.timezone.utc)
    led, rd = tmp_path / "wal.jsonl", tmp_path / "readings.jsonl"
    rows = [("qv4-linz-load", "a", 30e9, 2), ("qv4-linz-load", "a", 5e9, 2), ("qv4-news-read", "b", 2e9, 3),
            ("qv4-old", "c", 99e9, 30)]
    led.write_text("".join(json.dumps({"at": (now - dt.timedelta(hours=h)).isoformat(), "job": j, "run_id": r,
                                       "wal_bytes": int(b)}) + "\n" for j, r, b, h in rows))
    rd.write_text("".join(json.dumps({"at": (now - dt.timedelta(hours=h)).isoformat(), "bytes": int(v)}) + "\n"
                          for h, v in ((30, 0), (20, 100e9), (1, 160e9))))
    r = W.report(24, now=now, ledger=str(led), readings=str(rd))
    assert list(r["by_job"]) == ["qv4-linz-load", "qv4-news-read"], "most first; older than the window left out"
    assert r["by_job"]["qv4-linz-load"] == 35e9 and r["jobs_total"] == 37e9
    assert r["server_total"] == 60e9
    one = W.report(24, job="qv4-linz-load", now=now, ledger=str(led), readings=str(rd))
    assert one["runs"] == {"qv4-linz-load a": 35e9}


def test_a_job_connection_is_named_for_its_job_and_writes_its_wal_as_it_closes(monkeypatch, tmp_path):
    led = tmp_path / "wal.jsonl"
    monkeypatch.setenv(db.WAL_LEDGER_VAR, str(led))
    monkeypatch.setenv("QV4_JOB", "qv4-test-job")
    monkeypatch.setenv("QV4_RUN_ID", "abcdef0123456789")
    cls = db._job_connection_class()

    from psycopg.pq import TransactionStatus
    asked = []

    class Fake(cls):                       # no server: the close path alone
        def __init__(self):
            pass
        closed = False
        info = type("I", (), {"dbname": "querynz_v4_sample", "transaction_status": TransactionStatus.INTRANS})()
        autocommit = property(lambda s: False, lambda s, v: asked.append(("autocommit", v)))

        def rollback(self):
            asked.append("rollback")

        def execute(self, sql, params=None):
            asked.append(sql)
            return type("R", (), {"fetchone": lambda s: (12345,)})()
    called = []
    monkeypatch.setattr(cls.__mro__[1], "close", lambda self: called.append(True))
    Fake().close()
    got = [json.loads(x) for x in led.read_text().splitlines()]
    assert got[0]["job"] == "qv4-test-job" and got[0]["run_id"] == "abcdef0123456789" and got[0]["wal_bytes"] == 12345
    assert called, "the real close still runs"
    assert asked[0] == "rollback" and ("autocommit", True) in asked, "an open transaction ends as a close ends it"
    assert asked.index("SELECT pg_stat_force_next_flush()") < asked.index(
        "SELECT (pg_stat_get_backend_wal(pg_backend_pid())).wal_bytes"), "flushed before it is read"


def test_a_failed_read_never_stops_the_close(monkeypatch, tmp_path):
    monkeypatch.setenv(db.WAL_LEDGER_VAR, str(tmp_path / "w.jsonl"))
    cls = db._job_connection_class()

    class Fake(cls):
        def __init__(self):
            pass
        closed = False
        info = property(lambda s: (_ for _ in ()).throw(RuntimeError("gone")))

        def execute(self, sql, params=None):
            raise RuntimeError("transaction aborted")
    called = []
    monkeypatch.setattr(cls.__mro__[1], "close", lambda self: called.append(True))
    Fake().close()
    assert called and not os.path.exists(tmp_path / "w.jsonl")
