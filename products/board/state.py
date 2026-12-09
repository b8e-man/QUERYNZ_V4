"""Pins, saved paths, review answers and the reports' gaps: the only things the board writes, into its own
schema, and only ever added to."""
from __future__ import annotations

import contextlib
import os

from support import db as sdb
from products.board import db

HERE = os.path.dirname(os.path.abspath(__file__))


def tables_sql(schema: str) -> str:
    with open(os.path.join(HERE, "tables.sql"), encoding="utf-8") as f:
        return f.read().replace("{schema}", schema)


def apply():
    database, schema = db.state_target()
    with db.state_connect() as conn:
        conn.execute(tables_sql(schema))
        # the session reader lists pins and paths; in `board` support.db grants this already, in a scratch schema it is the owner's to give
        conn.execute(f"grant usage on schema {schema} to {sdb.ROLES['read']}; grant select on all tables in schema {schema} to {sdb.ROLES['read']};")
        conn.commit()
    return database, schema


def pin(view: str, key: str, title: str, note: str = "") -> int:
    _, schema = db.state_target()
    with db.state_connect() as conn:
        cur = conn.execute(f"insert into {schema}.pins (view, key, title, note) values (%s, %s, %s, %s) returning pin_id",
                           (view, key, title[:500], note[:2000]))
        pin_id = cur.fetchone()[0]
        conn.commit()
    return pin_id


def save_path(name: str, query: str, path: list, boxes: str = "") -> int:
    """A path saved, with `boxes`, the check boxes of its address as a query string (ruling 119: a fold by hand rides it)."""
    _, schema = db.state_target()
    with db.state_connect() as conn:
        cur = conn.execute(f"insert into {schema}.paths (name, query, path, boxes) values (%s, %s, %s, %s) returning path_id",
                           (name[:200] or "(unnamed)", query[:500], "\n".join(path), boxes[:16000]))
        path_id = cur.fetchone()[0]
        conn.commit()
    return path_id


#: the report lines recorded as gaps besides every blocked check: how far it reached, and its same-name holds
GAP_RULES = frozenset({"walk-coverage", "namesake-exposure"})


def gaps_of(report: dict) -> list:
    """(rule, status, severity, detail) for each gap of a built report: every check that could not run, and the reach
    and same-name lines that fired."""
    out = []
    for f in report.get("flags") or ():
        if f.get("status") == "blocked" or (f.get("status") == "fired" and f.get("rule") in GAP_RULES):
            out.append((f["rule"], f["status"], f.get("severity") or "", (f.get("text") or "")[:1000]))
    return out


def record_gaps(product: str, report: dict) -> int:
    """The report's gaps added to report_gaps (the Deep Search plan, step 0); the count written. A subject is a register
    row's ref, never an address: the detail is the check's own text, which names records, not where anyone lives."""
    rows = gaps_of(report)
    ref = (report.get("subject") or {}).get("ref") or ""
    if not rows or not ref:
        return 0
    _, schema = db.state_target()
    with db.state_connect() as conn:
        with conn.cursor() as cur:
            cur.executemany(f"insert into {schema}.report_gaps (product, subject_ref, rule, status, severity, detail) "
                            "values (%s, %s, %s, %s, %s, %s)", [(product, ref, *r) for r in rows])
        conn.commit()
    return len(rows)


@contextlib.contextmanager
def _reader(conn):
    """The page's session-reader connection when the state lives in the same
    database (the merged board); a build session's scratch state lives in
    the sample database, so a reader connection there is opened for the call."""
    database, _ = db.state_target()
    if database == db.READ_DB:
        yield conn
        return
    with sdb.connect(sdb.READ_KEY, database, autocommit=True) as c:
        yield c


def pins(conn) -> list:
    _, schema = db.state_target()
    with _reader(conn) as c:
        if not db.has_relation(c, schema, "pins"):
            return []
        return db.rows(c, f"select * from {schema}.pins order by made_at desc, pin_id desc limit 500")


def paths(conn) -> list:
    _, schema = db.state_target()
    with _reader(conn) as c:
        if not db.has_relation(c, schema, "paths"):
            return []
        return db.rows(c, f"select * from {schema}.paths order by made_at desc, path_id desc limit 500")


def answer(set_name: str, question_id: str, choice: str, note: str = "") -> int:
    """One review answer added (review.py); never an update: a newer answer is a newer row."""
    _, schema = db.state_target()
    with db.state_connect() as conn:
        cur = conn.execute(f"insert into {schema}.answers (set_name, question_id, choice, note) values (%s, %s, %s, %s) "
                           "returning answer_id", (set_name[:100], question_id[:100], choice[:100], note[:2000]))
        answer_id = cur.fetchone()[0]
        conn.commit()
    return answer_id


def answers(set_name: str) -> dict:
    """question id -> the newest answer to it in the set, {"choice", "note", "made_at"}."""
    _, schema = db.state_target()
    with db.state_connect() as conn:
        if not db.has_relation(conn, schema, "answers"):
            return {}
        got = conn.execute(f"select distinct on (question_id) question_id, choice, note, made_at from {schema}.answers "
                           "where set_name = %s order by question_id, made_at desc, answer_id desc", (set_name,)).fetchall()
    return {r[0]: {"choice": r[1], "note": r[2], "made_at": r[3]} for r in got}
