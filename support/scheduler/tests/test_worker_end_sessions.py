"""A run the worker stops leaves no query running in the database (the links build of 10 December 2026)."""
from support.scheduler import worker as W


class _Conn:
    def __init__(self, n):
        self.n, self.asked = n, []

    def execute(self, sql, params=None):
        self.asked.append((sql, params))
        n = self.n

        class _C:
            def fetchall(self_inner):
                return [(True,)] * n
        return _C()


def test_a_stopped_run_s_sessions_are_ended_by_their_job_and_run_name():
    w = W.Worker.__new__(W.Worker)
    said = []
    w.log = said.append
    conn = _Conn(1)
    assert W.Worker._end_sessions(w, conn, "qv4-links-build", "88867800bd6d4463") == 1
    sql, params = conn.asked[0]
    assert "pg_terminate_backend" in sql and params == ("qv4-links-build:88867800",)
    assert "1 database session(s)" in said[0]


def test_a_failure_to_end_them_is_said_not_raised():
    w = W.Worker.__new__(W.Worker)
    said = []
    w.log = said.append

    class _Bad:
        def execute(self, *a):
            raise RuntimeError("no")
    assert W.Worker._end_sessions(w, _Bad(), "j", "r") == 0 and "could not be ended" in said[0]
