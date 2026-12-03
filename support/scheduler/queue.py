"""THE ONE JOB QUEUE, in the database (plan step 2.1, 2.8, 2.12, 2.13).

Taken from the lease-and-token pattern of the old `ops/extract_queue.py`,
applied to jobs in general:

  1. LEASE. A claim carries `lease_until`; the worker renews it while the
     job runs. If its box dies the lease lapses and `reap()` re-offers the
     row, so the other worker takes the job (2.8). A worker that stops on
     purpose releases its leases first; a deliberate stop never alarms.
  2. FENCING TOKEN. Every claim carries a uuid. A renewal, a piece or a
     completion names it (`… WHERE id = %s AND lease_token = %s`); if a
     reclaimed zombie wakes and finishes, its rowcount is 0 and it knows it
     no longer owns the work. Duplicate completion is impossible, not merely
     unlikely.
  3. The claim is `FOR UPDATE SKIP LOCKED`: two workers never pick one row.

PIECES (rule 7). A long job is enqueued with a list of piece keys, or, since
31 October, with none when its job type names a `pieces_command`: the worker
runs that at the claim and the lines it prints are the pieces (`add_pieces`),
none meaning nothing waiting. A worker runs the pieces under the job's lease,
several at once (`in_flight`), each recording its own progress, so a worker
stopped mid-job loses at most the pieces in flight and the other worker
finishes the rest.

THEN (31 October). A job type may name `then`: when a row of it finishes,
`then_rows` queues one row of each named job, class whenever and no pieces,
unless one is already queued or leased (one in flight), and the finished
row's detail says which ("then: queued row N" / "then: qv4-x already queued
as row M"). So a lane's load queues its readers, and a load whose views a
scan reads queues the scan re-run, with no hand on it.

THE CLOCK BELONGS TO THE SCHEDULER (2.12). A timetabled job's next slot is
enqueued by whichever worker notices first; a unique index on (job, slot)
keeps two workers from enqueueing the same slot. A job new to the clock, or
whose timetable changed, takes its NEXT slot: the slot due when it appears
is marked served, so nothing runs the moment a catalogue is read. STANDING SERVICES (2.13)
carry a wanted count; a worker enqueues what is missing.

Every time here is UTC (`timestamptz`); both boxes' clocks hold local time
(trap: 13 hours ahead in summer). `now` is passed in so the policy can be
tested at any clock. Every function takes the connection and the schema,
so the fast tier runs it in a scratch schema of the sample database.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import uuid

from support.scheduler import SCHEMA
from support.scheduler import registry as reg
from support.scheduler.policy import Demand

HERE = os.path.dirname(os.path.abspath(__file__))
TABLES = os.path.join(HERE, "tables.sql")
QUEUED, LEASED, DONE, FAILED, CANCELLED = "queued", "leased", "done", "failed", "cancelled"
CLASS_RANK = {"waiting": 0, "due": 1, "whenever": 2}


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _now(now) -> dt.datetime:
    return now or utcnow()


def tables_sql(schema: str = SCHEMA) -> str:
    with open(TABLES, encoding="utf-8") as f:
        return f.read().replace("{s}", schema)


def tables(conn, schema: str = SCHEMA) -> None:
    """Create the tables under `schema` (idempotent). The schema itself is
    created here too, owned by the connection's role, and the session
    reader may read it: nothing here holds an address or a document's
    text, and a question session answers "what is queued" from it."""
    import support.db as db
    read = db.ROLES["read"]
    with conn.transaction():
        conn.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
        conn.execute(tables_sql(schema))
        conn.execute(f"GRANT USAGE ON SCHEMA {schema} TO {read}")
        conn.execute(f"GRANT SELECT ON ALL TABLES IN SCHEMA {schema} TO {read}")
        conn.execute(f"ALTER DEFAULT PRIVILEGES IN SCHEMA {schema} GRANT SELECT ON TABLES TO {read}")


# ── workers ──────────────────────────────────────────────────────────────────

def register(conn, schema: str, name: str, box: str, profile: dict, now=None) -> None:
    with conn.transaction():
        conn.execute(
            f"INSERT INTO {schema}.workers (name, box, started_at, last_seen, probed_at, profile, state) "
            f"VALUES (%s, %s, %s, %s, %s, %s::jsonb, 'up') "
            f"ON CONFLICT (name) DO UPDATE SET box = EXCLUDED.box, started_at = EXCLUDED.started_at, "
            f"last_seen = EXCLUDED.last_seen, probed_at = EXCLUDED.probed_at, profile = EXCLUDED.profile, "
            f"state = 'up', alarmed_at = NULL",
            (name, box, _now(now), _now(now), _now(now), json.dumps(profile)))


def heartbeat(conn, schema: str, name: str, now=None, profile: dict = None) -> None:
    with conn.transaction():
        if profile is not None:
            conn.execute(f"UPDATE {schema}.workers SET last_seen = %s, probed_at = %s, profile = %s::jsonb, "
                         f"state = 'up', alarmed_at = NULL WHERE name = %s",
                         (_now(now), _now(now), json.dumps(profile), name))
        else:
            conn.execute(f"UPDATE {schema}.workers SET last_seen = %s, state = 'up', alarmed_at = NULL WHERE name = %s",
                         (_now(now), name))


def stop_worker(conn, schema: str, name: str, now=None) -> int:
    """A deliberate stop: the worker's leases go back to the queue at once
    and its state says `stopped`, so the other worker's silence check never
    alarms for it. Returns the rows released."""
    with conn.transaction():
        cur = conn.execute(
            f"UPDATE {schema}.queue SET state = 'queued', lease_token = NULL, lease_owner = NULL, lease_until = NULL, "
            f"detail = concat_ws(' ', detail, 'released by a deliberate stop of ' || %s) "
            f"WHERE state = 'leased' AND lease_owner = %s", (name, name))
        n = cur.rowcount
        conn.execute(f"UPDATE {schema}.pieces SET state = 'todo', worker = NULL WHERE state = 'running' AND worker = %s", (name,))
        conn.execute(f"DELETE FROM {schema}.helpers WHERE worker = %s", (name,))
        conn.execute(f"UPDATE {schema}.workers SET state = 'stopped', last_seen = %s WHERE name = %s", (_now(now), name))
    return n


def workers(conn, schema: str) -> list[dict]:
    rows = conn.execute(f"SELECT name, box, started_at, last_seen, probed_at, profile, state, alarmed_at, note "
                        f"FROM {schema}.workers ORDER BY name").fetchall()
    keys = ("name", "box", "started_at", "last_seen", "probed_at", "profile", "state", "alarmed_at", "note")
    return [dict(zip(keys, r)) for r in rows]


def heard_from(conn, schema: str, clock_job: str = "qv4-boxes-check") -> dict:
    """For the drill's probe (checks.drill, 4 December 2026): each worker's box, state and seconds since its
    heartbeat, and the newest run of `clock_job` (a 15-minute job: which box the clock ran it on, how long ago)."""
    workers = {r[0]: {"box": r[1], "state": r[2], "age_s": round(r[3])} for r in conn.execute(
        f"SELECT name, box, state, extract(epoch FROM now() - last_seen) FROM {schema}.workers").fetchall()}
    row = conn.execute(f"SELECT box, extract(epoch FROM now() - started_at), outcome FROM {schema}.runs "
                       f"WHERE job = %s ORDER BY started_at DESC LIMIT 1", (clock_job,)).fetchone()
    return {"workers": workers, "clock": {"box": row[0], "age_s": round(row[1]), "outcome": row[2]} if row else None}


def silent_workers(conn, schema: str, *, after_s: int, me: str, now=None) -> list[dict]:
    """Workers that were up and have not been heard from for `after_s`
    seconds, not yet alarmed for (step 2.10). Marks them `silent` and
    `alarmed_at`, so the alarm is raised once; a heartbeat clears it."""
    cutoff = _now(now) - dt.timedelta(seconds=after_s)
    with conn.transaction():
        rows = conn.execute(
            f"UPDATE {schema}.workers SET state = 'silent', alarmed_at = %s "
            f"WHERE state = 'up' AND name <> %s AND last_seen < %s RETURNING name, box, last_seen",
            (_now(now), me, cutoff)).fetchall()
    return [{"name": r[0], "box": r[1], "last_seen": r[2]} for r in rows]


# ── enqueue, claim, renew, complete, reap ────────────────────────────────────

def pieces_source_for(jt, pieces: list) -> str | None:
    """Where a row's pieces come from: 'listed' when keys are given, 'command'
    when the job type names a pieces_command the worker runs at the claim,
    None for a job not cut into pieces. A pieced job with neither is refused:
    the row would be claimed and finish having done nothing."""
    if pieces:
        return "listed"
    if jt is None or not jt.pieces:
        return None
    if jt.pieces_command:
        return "command"
    raise ValueError(f"{jt.name} is cut into pieces and names no pieces_command: give the pieces at the enqueue "
                     f"(--pieces K ...) or add pieces_command to its jobs.toml block")


def enqueue(conn, schema: str, job: str, *, args: dict = None, cls: str = None, priority: int = None,
            due_at=None, not_before=None, pieces: list = None, created_by: str = "", standing: bool = False,
            timetable_slot=None, registry: dict = None, now=None, then_of: int = None) -> int | None:
    """Queue one instance of `job`. `pieces` is a list of piece keys (rule
    7); a pieced job may be queued with none when its type names a
    `pieces_command` (`pieces_source_for`). A timetabled instance names its
    `timetable_slot`; a second enqueue of the same slot returns None (the
    unique index: two workers, one slot). `then_of` is the finished row
    whose `then` queued this one."""
    registry = registry if registry is not None else reg.load()
    jt = registry.get(job)
    cls = cls or (jt.cls if jt else "whenever")
    priority = priority if priority is not None else (jt.priority if jt else 99)
    pieces = list(pieces or [])
    source = pieces_source_for(jt, pieces)
    with conn.transaction():
        row = conn.execute(
            f"INSERT INTO {schema}.queue (job, args, cls, priority, state, due_at, not_before, created_at, created_by, "
            f"pieces_total, standing, timetable_slot, pieces_source, then_of) "
            f"VALUES (%s, %s::jsonb, %s, %s, 'queued', %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            f"ON CONFLICT (job, timetable_slot) WHERE timetable_slot IS NOT NULL DO NOTHING RETURNING id",
            (job, json.dumps(args or {}), cls, priority, due_at, not_before, _now(now), created_by, len(pieces),
             standing, timetable_slot, source, then_of)).fetchone()
        if row is None:
            return None
        qid = row[0]
        for i, key in enumerate(pieces, 1):
            conn.execute(f"INSERT INTO {schema}.pieces (queue_id, piece, key) VALUES (%s, %s, %s)", (qid, i, str(key)))
    return qid


def claim(conn, schema: str, worker: str, eligible: list, *, lease_s: int, now=None, exclude_ids: list = None) -> dict | None:
    """The most urgent queued row this worker can run, leased to it. Order:
    class (someone waiting first), due time, priority, age. `eligible` is
    the job types the worker can run right now (programs present, memory
    fits, a card holding the profile); nothing else is offered."""
    if not eligible:
        return None
    t = _now(now)
    token = uuid.uuid4()
    with conn.transaction():
        row = conn.execute(
            f"WITH pick AS ("
            f"  SELECT id FROM {schema}.queue"
            f"  WHERE state = 'queued' AND job = ANY(%s) AND (not_before IS NULL OR not_before <= %s)"
            f"    AND NOT (id = ANY(%s))"
            f"  ORDER BY CASE cls WHEN 'waiting' THEN 0 WHEN 'due' THEN 1 ELSE 2 END, due_at NULLS LAST, priority, created_at"
            f"  FOR UPDATE SKIP LOCKED LIMIT 1)"
            f"UPDATE {schema}.queue q SET state = 'leased', lease_token = %s, lease_owner = %s, lease_until = %s,"
            f"  started_at = COALESCE(q.started_at, %s), attempts = attempts + 1"
            f" FROM pick WHERE q.id = pick.id"
            f" RETURNING q.id, q.job, q.args, q.cls, q.priority, q.due_at, q.attempts, q.pieces_total, q.pieces_done, "
            f" q.standing, q.timetable_slot, q.pieces_source",
            (list(eligible), t, list(exclude_ids or []), token, worker, t + dt.timedelta(seconds=lease_s), t)).fetchone()
    if row is None:
        return None
    keys = ("id", "job", "args", "cls", "priority", "due_at", "attempts", "pieces_total", "pieces_done", "standing", "timetable_slot",
            "pieces_source")
    out = dict(zip(keys, row))
    out["token"] = token
    return out


def renew(conn, schema: str, qid: int, token, *, lease_s: int, now=None) -> bool:
    """Extend the lease. False means the lease was lost: the worker must stop
    the work, because another worker may already hold it."""
    with conn.transaction():
        cur = conn.execute(f"UPDATE {schema}.queue SET lease_until = %s WHERE id = %s AND lease_token = %s AND state = 'leased'",
                           (_now(now) + dt.timedelta(seconds=lease_s), qid, token))
    return cur.rowcount == 1


def complete(conn, schema: str, qid: int, token, *, outcome: str, detail: str = "", now=None) -> bool:
    """Finish a leased row. `outcome` ok → done, else failed. False means
    the lease was lost first (the fence)."""
    state = DONE if outcome == "ok" else FAILED
    with conn.transaction():
        cur = conn.execute(
            f"UPDATE {schema}.queue SET state = %s, outcome = %s, detail = concat_ws(' | ', NULLIF(detail, ''), NULLIF(%s, '')), "
            f"finished_at = %s, lease_token = NULL, lease_until = NULL WHERE id = %s AND lease_token = %s AND state = 'leased'",
            (state, outcome, detail[:2000], _now(now), qid, token))
        if cur.rowcount == 1:
            conn.execute(f"UPDATE {schema}.timetable SET last_done = %s WHERE job = (SELECT job FROM {schema}.queue WHERE id = %s)",
                         (_now(now), qid))
    return cur.rowcount == 1


def requeue(conn, schema: str, qid: int, token, *, detail: str = "", not_before=None, now=None) -> bool:
    """Give a leased row back unfinished (a piece failed and will be retried,
    the worker is stopping). Pieces keep their progress."""
    with conn.transaction():
        cur = conn.execute(
            f"UPDATE {schema}.queue SET state = 'queued', lease_token = NULL, lease_owner = NULL, lease_until = NULL, "
            f"not_before = %s, detail = concat_ws(' | ', NULLIF(detail, ''), NULLIF(%s, '')) "
            f"WHERE id = %s AND lease_token = %s AND state = 'leased'",
            (not_before, detail[:2000], qid, token))
        if cur.rowcount == 1:
            conn.execute(f"UPDATE {schema}.pieces p SET state = 'todo' WHERE p.queue_id = %s AND p.state = 'running'"
                         f" AND NOT EXISTS (SELECT 1 FROM {schema}.helpers h WHERE h.queue_id = p.queue_id AND h.worker = p.worker)",
                         (qid,))
    return cur.rowcount == 1


def cancel(conn, schema: str, qid: int, why: str, now=None) -> bool:
    with conn.transaction():
        cur = conn.execute(f"UPDATE {schema}.queue SET state = 'cancelled', outcome = 'cancelled', detail = %s, finished_at = %s "
                           f"WHERE id = %s AND state IN ('queued', 'leased')", (why, _now(now), qid))
    return cur.rowcount == 1


def reap(conn, schema: str, now=None) -> list[dict]:
    """Rows whose lease lapsed: the worker's box died, or the worker hung.
    They go back to the queue with their pieces' progress kept; a piece that
    was running is the one piece lost. Returns what was reaped so the
    worker records it."""
    t = _now(now)
    with conn.transaction():
        rows = conn.execute(
            f"UPDATE {schema}.queue SET state = 'queued', lease_token = NULL, lease_owner = NULL, lease_until = NULL, "
            f"detail = 'lease lapsed from ' || COALESCE(lease_owner, '?') || ' at ' || %s "
            f"WHERE state = 'leased' AND lease_until < %s RETURNING id, job, pieces_done, pieces_total, old.lease_owner",
            (t.isoformat(timespec="seconds"), t)).fetchall()
        out = []
        for qid, job, done, total, owner in rows:
            # only the lapsed owner's pieces: a helper on another box that is still alive keeps its own (6 November 2026)
            lost = conn.execute(f"UPDATE {schema}.pieces p SET state = 'todo', worker = NULL, attempts = attempts "
                                f"WHERE p.queue_id = %s AND p.state = 'running' "
                                f"AND NOT EXISTS (SELECT 1 FROM {schema}.helpers h WHERE h.queue_id = p.queue_id "
                                f"AND h.worker = p.worker AND h.lease_until >= %s AND h.worker IS DISTINCT FROM %s) RETURNING p.piece",
                                (qid, t, owner)).fetchall()
            out.append({"id": qid, "job": job, "pieces_done": done, "pieces_total": total, "pieces_lost": [r[0] for r in lost]})
        for qid, worker in conn.execute(f"DELETE FROM {schema}.helpers WHERE lease_until < %s RETURNING queue_id, worker",
                                        (t,)).fetchall():
            lost = conn.execute(f"UPDATE {schema}.pieces SET state = 'todo', worker = NULL WHERE queue_id = %s "
                                f"AND state = 'running' AND worker = %s RETURNING piece", (qid, worker)).fetchall()
            out.append({"id": qid, "job": None, "helper": worker, "pieces_done": None, "pieces_total": None,
                        "pieces_lost": [r[0] for r in lost]})
    return out


# ── helpers (pooled capability, ruling 145) ────────────────────────────────────

def _holds(conn, schema: str, qid: int, token, now=None) -> bool:
    """The piece fence: the row is leased and `token` is its owner's, or a helper's whose lease runs."""
    return conn.execute(
        f"SELECT 1 FROM {schema}.queue q WHERE q.id = %s AND q.state = 'leased' AND (q.lease_token = %s OR EXISTS "
        f"(SELECT 1 FROM {schema}.helpers h WHERE h.queue_id = q.id AND h.token = %s AND h.lease_until >= %s))",
        (qid, token, token, _now(now))).fetchone() is not None


def join(conn, schema: str, worker: str, eligible: list, *, lease_s: int, now=None, exclude_ids: list = None) -> dict | None:
    """A row another worker holds, cut into pieces with some still to do, that `worker` may help with: it takes
    pieces from the same list under its own token. The owner keeps the row: its lease, its completion, its `then`.
    The same order as `claim`. None when there is nothing to help with."""
    if not eligible:
        return None
    t = _now(now)
    token = uuid.uuid4()
    with conn.transaction():
        row = conn.execute(
            f"SELECT q.id, q.job, q.args, q.cls, q.priority, q.due_at, q.attempts, q.pieces_total, q.pieces_done, "
            f"q.standing, q.timetable_slot, q.pieces_source FROM {schema}.queue q "
            f"WHERE q.state = 'leased' AND q.pieces_total > 0 AND q.job = ANY(%s) AND q.lease_owner IS DISTINCT FROM %s "
            f"  AND q.lease_until >= %s AND NOT (q.id = ANY(%s)) "
            f"  AND EXISTS (SELECT 1 FROM {schema}.pieces p WHERE p.queue_id = q.id AND p.state = 'todo') "
            f"  AND NOT EXISTS (SELECT 1 FROM {schema}.helpers h WHERE h.queue_id = q.id AND h.worker = %s) "
            f"ORDER BY CASE q.cls WHEN 'waiting' THEN 0 WHEN 'due' THEN 1 ELSE 2 END, q.due_at NULLS LAST, q.priority, q.created_at "
            f"LIMIT 1",
            (list(eligible), worker, t, list(exclude_ids or []), worker)).fetchone()
        if row is None:
            return None
        conn.execute(f"INSERT INTO {schema}.helpers (queue_id, worker, token, joined_at, lease_until) VALUES (%s, %s, %s, %s, %s) "
                     f"ON CONFLICT DO NOTHING", (row[0], worker, token, t, t + dt.timedelta(seconds=lease_s)))
    keys = ("id", "job", "args", "cls", "priority", "due_at", "attempts", "pieces_total", "pieces_done", "standing", "timetable_slot",
            "pieces_source")
    out = dict(zip(keys, row))
    out["token"], out["helper"] = token, True
    return out


def renew_helper(conn, schema: str, qid: int, token, *, lease_s: int, now=None) -> bool:
    """Extend a helper's lease. False when the row is no longer leased (its owner finished it or gave it back) or the
    helper's lease was reaped: the helper stops starting pieces and leaves."""
    t = _now(now)
    with conn.transaction():
        cur = conn.execute(
            f"UPDATE {schema}.helpers h SET lease_until = %s WHERE h.queue_id = %s AND h.token = %s "
            f"AND EXISTS (SELECT 1 FROM {schema}.queue q WHERE q.id = h.queue_id AND q.state = 'leased')",
            (t + dt.timedelta(seconds=lease_s), qid, token))
    return cur.rowcount == 1


def leave(conn, schema: str, qid: int, token, worker: str) -> int:
    """A helper is done with a row: its lease goes and any piece it still has running goes back to the list.
    Returns how many pieces went back."""
    with conn.transaction():
        conn.execute(f"DELETE FROM {schema}.helpers WHERE queue_id = %s AND token = %s", (qid, token))
        back = conn.execute(f"UPDATE {schema}.pieces SET state = 'todo', worker = NULL WHERE queue_id = %s "
                            f"AND state = 'running' AND worker = %s RETURNING piece", (qid, worker)).fetchall()
    return len(back)


def helpers(conn, schema: str, qid: int, now=None) -> list[dict]:
    rows = conn.execute(f"SELECT worker, joined_at, lease_until FROM {schema}.helpers WHERE queue_id = %s AND lease_until >= %s "
                        f"ORDER BY worker", (qid, _now(now))).fetchall()
    return [dict(zip(("worker", "joined_at", "lease_until"), r)) for r in rows]


# ── pieces (rule 7) ──────────────────────────────────────────────────────────

def next_piece(conn, schema: str, qid: int, token, worker: str, now=None) -> dict | None:
    """The next piece of a leased job, marked running. None when no piece is
    left, or when the lease is no longer this worker's (the fence)."""
    with conn.transaction():
        if not _holds(conn, schema, qid, token, now):
            return None
        row = conn.execute(
            f"WITH pick AS (SELECT piece FROM {schema}.pieces WHERE queue_id = %s AND state = 'todo' "
            f"ORDER BY piece FOR UPDATE SKIP LOCKED LIMIT 1) "
            f"UPDATE {schema}.pieces p SET state = 'running', worker = %s, started_at = %s, attempts = attempts + 1 "
            f"FROM pick WHERE p.queue_id = %s AND p.piece = pick.piece RETURNING p.piece, p.key, p.attempts",
            (qid, worker, _now(now), qid)).fetchone()
    return {"piece": row[0], "key": row[1], "attempts": row[2]} if row else None


def finish_piece(conn, schema: str, qid: int, token, piece: int, *, ok: bool, seconds: float, detail: str = "",
                 now=None) -> bool:
    """Record a piece's end under the job's lease. A failed piece goes back
    to `todo` for one more try; after three it stays failed."""
    with conn.transaction():
        if not _holds(conn, schema, qid, token, now):
            return False
        if ok:
            conn.execute(f"UPDATE {schema}.pieces SET state = 'done', done_at = %s, seconds = %s, detail = %s "
                         f"WHERE queue_id = %s AND piece = %s", (_now(now), seconds, detail[:500], qid, piece))
            conn.execute(f"UPDATE {schema}.queue SET pieces_done = pieces_done + 1 WHERE id = %s", (qid,))
        else:
            conn.execute(f"UPDATE {schema}.pieces SET state = CASE WHEN attempts >= 3 THEN 'failed' ELSE 'todo' END, "
                         f"done_at = %s, seconds = %s, detail = %s WHERE queue_id = %s AND piece = %s",
                         (_now(now), seconds, detail[:500], qid, piece))
    return True


def add_pieces(conn, schema: str, qid: int, token, keys: list, now=None) -> int:
    """The pieces a job's `pieces_command` printed, set on a leased row that
    has none (31 October), under the fence. Returns how many were set; -1
    when the lease is not this worker's, 0 when the row has pieces already
    (a row given back keeps its progress; the command is not run again)."""
    with conn.transaction():
        own = conn.execute(f"SELECT pieces_total FROM {schema}.queue WHERE id = %s AND lease_token = %s AND state = 'leased'",
                           (qid, token)).fetchone()
        if own is None:
            return -1
        if own[0]:
            return 0
        for i, key in enumerate(keys, 1):
            conn.execute(f"INSERT INTO {schema}.pieces (queue_id, piece, key) VALUES (%s, %s, %s)", (qid, i, str(key)))
        conn.execute(f"UPDATE {schema}.queue SET pieces_total = %s, pieces_source = 'command' WHERE id = %s", (len(keys), qid))
    return len(keys)


def set_in_flight(conn, schema: str, qid: int, n: int | None) -> None:
    """The pieces the runner keeps in flight on a leased row, for `status`."""
    with conn.transaction():
        conn.execute(f"UPDATE {schema}.queue SET in_flight = %s WHERE id = %s", (n, qid))


def jobs_leased(conn, jobs, schema: str = "scheduler") -> list[str]:
    """Which of these jobs a worker of either box holds now."""
    return [r[0] for r in conn.execute(f"SELECT DISTINCT job FROM {schema}.queue WHERE state = 'leased' AND job = ANY(%s)",
                                       (list(jobs),)).fetchall()]


def pieces_running(conn, schema: str, qid: int) -> list[dict]:
    rows = conn.execute(f"SELECT piece, key, worker, started_at FROM {schema}.pieces WHERE queue_id = %s AND state = 'running' "
                        f"ORDER BY piece", (qid,)).fetchall()
    return [dict(zip(("piece", "key", "worker", "started_at"), r)) for r in rows]


#: a follower `then_needs` holds back (nothing it reads moved) is queued all the same once it has not finished ok for
#: this long, so it still runs once a day: the pull comes every six hours, so the gap is at most 18 + 6 = 24 hours
THEN_AT_LEAST_S = 18 * 3600


def then_held(jt, name: str, moved, last_ok, now) -> tuple[bool, str]:
    """Whether `then_needs` holds follower `name` back, and the note.
    moved: the keys the finished run reported moved (None: it reported
    nothing, so every follower is queued as before); last_ok: when a row of
    `name` last finished ok (None: never). (True, line) means not queued;
    (False, suffix) means queued, the suffix added to the queued line."""
    needs = jt.needs_of(name)
    if moved is None or not needs or set(needs) & set(moved):
        return False, ""
    what = ", ".join(needs)
    if last_ok is None or (now - last_ok).total_seconds() >= THEN_AT_LEAST_S:
        since = "never" if last_ok is None else f"{(now - last_ok).total_seconds() / 3600:.0f} h ago"
        return False, f" (nothing new in {what}; its daily run, last ok {since})"
    return True, f"then: {name} not queued: nothing new in {what}"


def then_rows(conn, schema: str, qid: int, jt, *, registry: dict = None, now=None, created_by: str = "",
              moved=None) -> list[str]:
    """A row of `jt` has finished: queue one row of each job its `then`
    names, class whenever and no pieces (the job's pieces_command lists them
    at the claim), unless a row of that job is queued or leased already (one
    in flight). The lines say what happened and are appended to the finished
    row's detail; the new row's `then_of` is `qid`. A named job the catalogue
    lacks is a line, never an exception: `check` refuses the catalogue, the
    worker does not die on it.

    A job marked `until_empty` names itself too, when the finished row did
    at least one piece: the next row follows at once and lists what is left;
    a row that did nothing ends the chain (no loop of empty rows).

    `moved`, the keys the finished run reported moved (worker: the file at
    QV4_MOVED), holds back a follower the job's `then_needs` names when none
    of its keys moved (`then_held`); None queues every follower as before."""
    names = list(jt.then)
    if getattr(jt, "until_empty", False):
        done = pieces_left(conn, schema, qid)["done"]
        if done:
            names.append(jt.name)
        else:
            _detail(conn, schema, qid, "until_empty: the row did no piece; the chain ends here")
    if not names:
        return []
    registry = registry if registry is not None else reg.load()
    lines = []
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s::text))", ("scheduler.then",))
        for name in names:
            if name not in registry:
                lines.append(f"then: {name} is not in the catalogue; not queued")
                continue
            note = ""
            if moved is not None and jt.needs_of(name):
                last_ok = conn.execute(f"SELECT max(finished_at) FROM {schema}.queue WHERE job = %s AND state = 'done'",
                                       (name,)).fetchone()[0]
                held, note = then_held(jt, name, moved, last_ok, _now(now))
                if held:
                    lines.append(note)
                    continue
            have = conn.execute(f"SELECT id, state FROM {schema}.queue WHERE job = %s AND state IN ('queued', 'leased') "
                                f"ORDER BY id LIMIT 1", (name,)).fetchone()
            if have:
                lines.append(f"then: {name} already {'queued' if have[1] == QUEUED else 'running'} as row {have[0]}")
                continue
            try:
                new = enqueue(conn, schema, name, cls="whenever", created_by=created_by or f"then of row {qid}",
                              registry=registry, now=now, then_of=qid)
            except ValueError as exc:
                lines.append(f"then: {name} not queued: {exc}")
                continue
            lines.append((f"then: queued row {new}" if len(names) == 1 else f"then: {name} queued as row {new}") + note)
        if lines:
            conn.execute(f"UPDATE {schema}.queue SET detail = concat_ws(' | ', NULLIF(detail, ''), %s::text) WHERE id = %s",
                         (" | ".join(lines)[:2000], qid))
    return lines


def _detail(conn, schema: str, qid: int, line: str) -> None:
    conn.execute(f"UPDATE {schema}.queue SET detail = concat_ws(' | ', NULLIF(detail, ''), %s::text) WHERE id = %s",
                 (line[:2000], qid))


def pieces_left(conn, schema: str, qid: int) -> dict:
    row = conn.execute(f"SELECT count(*) FILTER (WHERE state = 'todo'), count(*) FILTER (WHERE state = 'running'), "
                       f"count(*) FILTER (WHERE state = 'done'), count(*) FILTER (WHERE state = 'failed') "
                       f"FROM {schema}.pieces WHERE queue_id = %s", (qid,)).fetchone()
    return {"todo": row[0], "running": row[1], "done": row[2], "failed": row[3]}


# ── the timetable (2.12) and the standing services (2.13) ────────────────────

def slot_for(jt: reg.JobType, now: dt.datetime) -> dt.datetime | None:
    """The timetable slot that is due at `now`, in UTC: the latest multiple
    of `every_s` since the epoch, or today's `at_utc` once the clock has
    passed it. None for a job with no timetable."""
    if jt.every_s:
        epoch = int(now.timestamp()) // jt.every_s * jt.every_s
        return dt.datetime.fromtimestamp(epoch, dt.timezone.utc)
    if jt.at_utc:
        # the latest of the day's times the clock has passed; before the first, yesterday's last
        times = sorted(tuple(int(x) for x in t.split(":")) for t in jt.at_utc)
        passed = [now.replace(hour=h, minute=m, second=0, microsecond=0) for h, m in times
                  if now >= now.replace(hour=h, minute=m, second=0, microsecond=0)]
        if passed:
            return passed[-1]
        h, m = times[-1]
        return now.replace(hour=h, minute=m, second=0, microsecond=0) - dt.timedelta(days=1)
    if jt.at_local:
        passed = [t for t in _local_slots(jt, now) if t <= now]
        return passed[-1]
    return None


def _local_slots(jt: reg.JobType, now: dt.datetime) -> list[dt.datetime]:
    """`at_local`'s times on the local days around `now` (yesterday, today, tomorrow), as UTC instants in order.
    Each is the wall-clock time in New Zealand that day, so the offset (+13 in summer, +12 in winter) is that day's.
    A time the spring change skips (02:00 to 03:00 on the last Sunday of September) lands an hour later in wall
    time, the same instant; a time the autumn change repeats is its first occurrence."""
    import zoneinfo
    zone = zoneinfo.ZoneInfo(reg.LOCAL_ZONE)
    today = now.astimezone(zone).date()
    times = sorted(tuple(int(x) for x in t.split(":")) for t in jt.at_local)
    return sorted({dt.datetime.combine(today + dt.timedelta(days=d), dt.time(h, m), tzinfo=zone).astimezone(dt.timezone.utc)
                   for d in (-1, 0, 1) for h, m in times})


def clock_of(jt: reg.JobType) -> str | None:
    """The timetable as one comparable string ("every 600s", "at 03:30,15:00");
    None for a job with no timetable. Stored on the job's timetable row, so a
    change to it is seen whichever worker, or whichever start, reads it."""
    if jt.every_s:
        return f"every {jt.every_s}s"
    if jt.at_utc:
        return "at " + ",".join(sorted(jt.at_utc))
    if jt.at_local:
        return "local " + ",".join(sorted(jt.at_local))
    return None


def next_slot(jt: reg.JobType, now: dt.datetime) -> dt.datetime | None:
    """The first slot after `now`: when a job new to the clock first runs."""
    if jt.every_s:
        return slot_for(jt, now) + dt.timedelta(seconds=jt.every_s)
    if jt.at_utc:
        times = sorted(tuple(int(x) for x in t.split(":")) for t in jt.at_utc)
        for day in (0, 1):
            for h, m in times:
                t = now.replace(hour=h, minute=m, second=0, microsecond=0) + dt.timedelta(days=day)
                if t > now:
                    return t
    if jt.at_local:
        return next(t for t in _local_slots(jt, now) if t > now)
    return None


def handover(conn, schema: str, job: str, *, registry: dict = None, now=None, by: str = "handover") -> dt.datetime | None:
    """A job moving from a timer on one box onto the queue's clock (2.12):
    the slot due at `now` is marked served, because the timer served it, so
    the queue's first instance is the NEXT slot and nothing runs twice at
    the handover. Returns the slot marked, None for a job with no timetable."""
    registry = registry if registry is not None else reg.load()
    jt = registry.get(job)
    if jt is None:
        return None
    slot = slot_for(jt, _now(now))
    if slot is None:
        return None
    _mark_served(conn, schema, job, slot, clock_of(jt), by)
    return slot


def _mark_served(conn, schema: str, job: str, slot: dt.datetime, clock: str | None, by: str) -> None:
    """Mark `slot` served under `clock`, never moving an existing clock back."""
    conn.execute(f"INSERT INTO {schema}.timetable (job, last_slot, last_by, clock) VALUES (%s, %s, %s, %s) "
                 f"ON CONFLICT (job) DO UPDATE SET last_slot = GREATEST({schema}.timetable.last_slot, EXCLUDED.last_slot), "
                 f"last_by = EXCLUDED.last_by, clock = EXCLUDED.clock", (job, slot, by, clock))


def enqueue_due(conn, schema: str, registry: dict = None, *, now=None, created_by: str = "timetable",
                log=None) -> list[int]:
    """Queue every timetabled job whose slot is due and not yet served. Any
    worker may do this; the unique index keeps the slot single. A slot is
    not queued while an earlier instance of the job is still queued or
    leased: a stuck job does not pile up behind itself.

    A job the clock has never served (no timetable row: new to the
    catalogue, or enabled for the first time), or whose timetable differs
    from the one its row records, is not queued: the slot due now is marked
    served, as `handover` does, and its first run is the next slot. Before
    this a new daily job was owed yesterday's last slot and ran the moment
    a worker read the catalogue (procurement-1 and settlements-1, 22
    October). A row from before the clock was recorded (`clock` NULL) adopts
    the current timetable and is served as before."""
    registry = registry if registry is not None else reg.load()
    t = _now(now)
    out = []
    for jt in registry.values():
        if not jt.enabled or not jt.timetabled:
            continue
        slot = slot_for(jt, t)
        if slot is None:
            continue
        clock = clock_of(jt)
        with conn.transaction():
            last = conn.execute(f"SELECT last_slot, clock FROM {schema}.timetable WHERE job = %s", (jt.name,)).fetchone()
            if last is None or (last[1] is not None and last[1] != clock):
                why = "new to the clock" if last is None else f"timetable changed from {last[1]!r}"
                _mark_served(conn, schema, jt.name, slot, clock, f"{created_by}: {why}")
                if log:
                    log(f"timetable: {jt.name} {why} ({clock}); slot {slot:%Y-%m-%d %H:%M} UTC marked served, "
                        f"first run {next_slot(jt, t):%Y-%m-%d %H:%M} UTC")
                continue
            if last[1] is None:
                conn.execute(f"UPDATE {schema}.timetable SET clock = %s WHERE job = %s", (clock, jt.name))
            if last[0] is not None and last[0] >= slot:
                continue
            busy = conn.execute(f"SELECT 1 FROM {schema}.queue WHERE job = %s AND state IN ('queued', 'leased') LIMIT 1",
                                (jt.name,)).fetchone()
            if busy:
                continue
            qid = enqueue(conn, schema, jt.name, cls=jt.cls, priority=jt.priority, due_at=slot, created_by=created_by,
                          timetable_slot=slot, registry=registry, now=t)
            if qid is not None:
                conn.execute(f"INSERT INTO {schema}.timetable (job, last_slot, last_by, clock) VALUES (%s, %s, %s, %s) "
                             f"ON CONFLICT (job) DO UPDATE SET last_slot = EXCLUDED.last_slot, last_by = EXCLUDED.last_by, "
                             f"clock = EXCLUDED.clock", (jt.name, slot, created_by, clock))
                out.append(qid)
    return out


def enqueue_standing(conn, schema: str, registry: dict = None, *, now=None, created_by: str = "standing") -> list[int]:
    """A standing service carries a wanted count: queue what is missing, in
    priority order. A surviving box starts whatever is missing in order of
    importance, within what it can carry (the worker's eligibility)."""
    registry = registry if registry is not None else reg.load()
    out = []
    for jt in sorted(registry.values(), key=lambda j: j.priority):
        if not jt.enabled or not jt.wanted:
            continue
        with conn.transaction():
            have = conn.execute(f"SELECT count(*) FROM {schema}.queue WHERE job = %s AND standing AND state IN ('queued', 'leased')",
                                (jt.name,)).fetchone()[0]
            for _ in range(max(0, jt.wanted - have)):
                qid = enqueue(conn, schema, jt.name, cls=jt.cls, priority=jt.priority, created_by=created_by, standing=True,
                              registry=registry, now=now)
                out.append(qid)
    return out


# ── what the planner needs ───────────────────────────────────────────────────

def demands(conn, schema: str, registry: dict = None, *, now=None) -> dict[str, Demand]:
    """Per job type: how much work waits (queued instances, plus the pieces
    left on leased ones), its most urgent class, when it first waited, its
    nearest due time, its measured seconds per item from the last runs, and
    how many of its rows a worker holds now (`leased`)."""
    registry = registry if registry is not None else reg.load()
    t = _now(now)
    rows = conn.execute(
        f"SELECT job, state, cls, created_at, due_at, GREATEST(1, pieces_total - pieces_done) FROM {schema}.queue "
        f"WHERE state IN ('queued', 'leased') AND (not_before IS NULL OR not_before <= %s)", (t,)).fetchall()
    acc: dict[str, dict] = {}
    for job, state, cls, created, due, left in rows:
        a = acc.setdefault(job, {"depth": 0, "cls": "whenever", "since": None, "due": None, "leased": 0})
        a["depth"] += int(left)
        if state == LEASED:
            a["leased"] += 1
        if CLASS_RANK.get(cls, 2) < CLASS_RANK[a["cls"]]:
            a["cls"] = cls
        if state == QUEUED and (a["since"] is None or created < a["since"]):
            a["since"] = created
        if due is not None and (a["due"] is None or due < a["due"]):
            a["due"] = due
    secs = dict(conn.execute(
        f"SELECT job, avg(seconds) FROM (SELECT job, seconds, row_number() OVER (PARTITION BY job ORDER BY finished_at DESC) rn "
        f"FROM {schema}.runs WHERE outcome = 'ok' AND seconds IS NOT NULL) x WHERE rn <= 20 GROUP BY job").fetchall())
    out = {}
    for job, a in acc.items():
        jt = registry.get(job)
        item = secs.get(job)
        item = float(item) if item is not None else (jt.item_seconds if jt else None)
        out[job] = Demand(a["depth"], a["cls"], a["since"].timestamp() if a["since"] else None,
                          a["due"].timestamp() if a["due"] else None, item, a["leased"])
    return out


# ── runs in the database (the record that moves with it) ─────────────────────

def run_begin(conn, schema: str, run_id: str, *, job: str, worker: str, box: str, qid: int = None, piece: int = None,
              card: int = None, declared_mb: int = None, working_mb: int = None, raise_id: int = None, now=None) -> None:
    with conn.transaction():
        conn.execute(f"INSERT INTO {schema}.runs (run_id, queue_id, piece, job, worker, box, card, started_at, declared_mb, "
                     f"working_mb, raise_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (run_id) DO NOTHING",
                     (run_id, qid, piece, job, worker, box, card, _now(now), declared_mb, working_mb, raise_id))


def run_end(conn, schema: str, run_id: str, *, outcome: str, exit_code: int = None, error: str = None, detail: str = None,
            peak_mb: int = None, served_model: str = None, now=None) -> None:
    with conn.transaction():
        conn.execute(f"UPDATE {schema}.runs SET finished_at = %s, seconds = EXTRACT(EPOCH FROM (%s - started_at)), outcome = %s, "
                     f"exit_code = %s, error = %s, detail = %s, peak_mb = %s, served_model = %s WHERE run_id = %s",
                     (_now(now), _now(now), outcome, exit_code, error, detail, peak_mb, served_model, run_id))


def over_declared(conn, schema: str) -> list[dict]:
    rows = conn.execute(f"SELECT run_id, job, peak_mb, declared_mb FROM {schema}.runs WHERE peak_mb > declared_mb "
                        f"ORDER BY finished_at DESC LIMIT 50").fetchall()
    return [{"run_id": r[0], "job": r[1], "peak_mb": r[2], "declared_mb": r[3]} for r in rows]


# ── memory raises (ruling 115) ───────────────────────────────────────────────
# A job stopped at its memory ceiling failed by a figure the scheduler holds,
# not by its own error, so the worker raises the figure and queues it again.
# The working figure lives here, never in jobs.toml: it is the larger of the
# declared figure and the job's latest applied raise, read from the table at
# every tick, so a restarted worker (or the other box's) places by it too.

RAISES_PER_ORIGIN = 2


def raised_figure_gb(ceiling_mb: int) -> float:
    """Twice the ceiling crossed, rounded up to the next 0.5 GB: the peak at a
    kill is a floor on the need, not the need."""
    return math.ceil(2 * ceiling_mb / 512) * 0.5


def _counts_of(registry: dict | None, job: str) -> str:
    jt = (registry or {}).get(job)
    return getattr(jt, "memory_counts", "pss") if jt else "pss"


def working_figures(conn, schema: str, registry: dict = None) -> dict[str, float]:
    """Per job, the figure of its latest applied raise measured the way the job is judged now (memory_counts)."""
    rows = conn.execute(f"SELECT job, raised_gb, counts FROM {schema}.memory_raises WHERE applied ORDER BY job, id").fetchall()
    out = {}
    for job, gb, counts in rows:
        if counts == _counts_of(registry, job):
            out[job] = float(gb)
    return out


def raise_for_row(conn, schema: str, qid: int) -> dict | None:
    """The raise that queued row `qid` again (a re-run), or None."""
    r = conn.execute(f"SELECT id, origin_queue_id, raised_gb FROM {schema}.memory_raises WHERE requeued_id = %s "
                     f"ORDER BY id DESC LIMIT 1", (qid,)).fetchone()
    return {"id": r[0], "origin_queue_id": r[1], "raised_gb": float(r[2])} if r else None


def raise_memory(conn, schema: str, *, job: str, run_id: str, qid: int, peak_mb: int, ceiling_mb: int, held_gb: float,
                 budget_gb: float | None, pieced: bool = False, registry: dict = None, now=None, counts: str = "pss") -> dict:
    """Record the raise for a run stopped at `ceiling_mb` on row `qid`, and
    queue the job again unless the raised figure is over `budget_gb` or the
    row's origin has had RAISES_PER_ORIGIN raises already. A pieced job's row
    is its own re-run (the worker gives it back with its progress); a
    standing service's next copy is queued by `enqueue_standing`. Returns
    the raise: id, raised_gb, applied, requeued_id, note."""
    raised = raised_figure_gb(ceiling_mb)
    prior = raise_for_row(conn, schema, qid)
    origin = prior["origin_queue_id"] if prior else qid
    with conn.transaction():
        row = conn.execute(f"SELECT args, cls, priority, standing FROM {schema}.queue WHERE id = %s", (qid,)).fetchone()
        done = conn.execute(f"SELECT count(*) FROM {schema}.memory_raises WHERE origin_queue_id = %s", (origin,)).fetchone()[0]
        applied = budget_gb is None or raised <= budget_gb
        requeued = None
        if not applied:
            note = (f"stays failed: {raised:g} GB is over the box's budget of {budget_gb:g} GB (its memory less the reserve); "
                    f"the working figure stays {held_gb:g} GB")
        elif done >= RAISES_PER_ORIGIN:
            note = (f"stays failed: raised {done} times already for row {origin}; the next run takes {raised:g} GB")
        elif row is None:
            note = f"stays failed: row {qid} is gone; the next run takes {raised:g} GB"
        elif row[3]:
            note = f"standing service: its next copy runs at {raised:g} GB"
        elif pieced:
            requeued = qid
            note = f"row {qid} given back with its pieces' progress, to run at {raised:g} GB"
        else:
            requeued = enqueue(conn, schema, job, args=row[0], cls=row[1], priority=row[2],
                               created_by=f"memory raise of row {qid}", registry=registry, now=now)
            note = f"queued again as row {requeued} at {raised:g} GB"
        rid = conn.execute(
            f"INSERT INTO {schema}.memory_raises (at, job, run_id, queue_id, origin_queue_id, peak_mb, ceiling_mb, held_gb, "
            f"raised_gb, budget_gb, applied, requeued_id, note, counts) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            f"RETURNING id", (_now(now), job, run_id, qid, origin, peak_mb, ceiling_mb, held_gb, raised, budget_gb, applied,
                              requeued, note, counts)).fetchone()[0]
    return {"id": rid, "raised_gb": raised, "applied": applied, "requeued_id": requeued, "origin_queue_id": origin,
            "note": note}


def unfolded_raises(conn, schema: str, registry: dict = None) -> list[dict]:
    """Every raise jobs.toml has not caught up with: its declared figure is
    below the raised one. The integrator folds them at a merge; a raise is
    folded when the declared figure is at least the raised figure."""
    registry = registry if registry is not None else reg.load()
    if conn.execute("SELECT to_regclass(%s)", (f"{schema}.memory_raises",)).fetchone()[0] is None:
        return []                                  # the table is not made yet (the worker makes it at start)
    rows = conn.execute(f"SELECT id, at, job, run_id, queue_id, peak_mb, ceiling_mb, held_gb, raised_gb, budget_gb, applied, "
                        f"requeued_id, note, counts FROM {schema}.memory_raises ORDER BY job, id").fetchall()
    keys = ("id", "at", "job", "run_id", "queue_id", "peak_mb", "ceiling_mb", "held_gb", "raised_gb", "budget_gb", "applied",
            "requeued_id", "note", "counts")
    out = []
    for r in rows:
        d = dict(zip(keys, r))
        jt = registry.get(d["job"])
        if d["counts"] != _counts_of(registry, d["job"]):
            continue                               # measured another way: the job is no longer judged on it
        d["declared_gb"] = jt.memory_gb if jt else None
        if d["declared_gb"] is None or d["declared_gb"] < float(d["raised_gb"]):
            out.append(d)
    return out


# ── cards and swaps ──────────────────────────────────────────────────────────

def upsert_card(conn, schema: str, box: str, card: int, **fields) -> None:
    cols = ["box", "card"] + list(fields)
    vals = [box, card] + list(fields.values())
    sets = ", ".join(f"{k} = EXCLUDED.{k}" for k in fields) + ", updated_at = now()"
    with conn.transaction():
        conn.execute(f"INSERT INTO {schema}.cards ({', '.join(cols)}) VALUES ({', '.join(['%s'] * len(vals))}) "
                     f"ON CONFLICT (box, card) DO UPDATE SET {sets}", vals)


def cards(conn, schema: str, box: str = None) -> list[dict]:
    where = "WHERE box = %s" if box else ""
    rows = conn.execute(f"SELECT box, card, reserved, reserved_why, memory_total_gb, memory_used_gb, product, profile, port, "
                        f"pid, server_started_at, holder, holder_since, draining, slots, slots_busy, worker, updated_at "
                        f"FROM {schema}.cards {where} ORDER BY box, card", (box,) if box else ()).fetchall()
    keys = ("box", "card", "reserved", "reserved_why", "memory_total_gb", "memory_used_gb", "product", "profile", "port",
            "pid", "server_started_at", "holder", "holder_since", "draining", "slots", "slots_busy", "worker", "updated_at")
    return [dict(zip(keys, r)) for r in rows]


def record_swap(conn, schema: str, box: str, card: int, action: str, why: str, *, from_profile: str = None,
                to_profile: str = None, job: str = None, by_worker: str = None, load_seconds: float = None,
                served_model: str = None, ok: bool = None, detail: str = None, now=None) -> int:
    with conn.transaction():
        row = conn.execute(
            f"INSERT INTO {schema}.swaps (at, box, card, action, from_profile, to_profile, job, why, by_worker, load_seconds, "
            f"served_model, ok, detail) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (_now(now), box, card, action, from_profile, to_profile, job, why, by_worker, load_seconds, served_model, ok,
             detail)).fetchone()
    return row[0]


def measured_load_seconds(conn, schema: str) -> dict[str, float]:
    """Per profile, the average of its last five measured loads (rule 9)."""
    rows = conn.execute(f"SELECT to_profile, avg(load_seconds) FROM (SELECT to_profile, load_seconds, "
                        f"row_number() OVER (PARTITION BY to_profile ORDER BY at DESC) rn FROM {schema}.swaps "
                        f"WHERE action = 'load' AND ok AND load_seconds IS NOT NULL) x WHERE rn <= 5 GROUP BY to_profile").fetchall()
    return {r[0]: float(r[1]) for r in rows}


# ── reading it back ──────────────────────────────────────────────────────────

def status(conn, schema: str, limit: int = 20) -> dict:
    counts = dict(conn.execute(f"SELECT state, count(*) FROM {schema}.queue GROUP BY state").fetchall())
    by_job = conn.execute(f"SELECT job, state, count(*) FROM {schema}.queue WHERE state IN ('queued', 'leased') "
                          f"GROUP BY job, state ORDER BY job").fetchall()
    recent = conn.execute(f"SELECT id, job, state, lease_owner, pieces_done, pieces_total, outcome, created_at, finished_at, "
                          f"pieces_source, in_flight, then_of FROM {schema}.queue ORDER BY id DESC LIMIT %s", (limit,)).fetchall()
    ids = [r[0] for r in recent]
    running = dict(conn.execute(f"SELECT queue_id, count(*) FROM {schema}.pieces WHERE state = 'running' AND queue_id = ANY(%s) "
                                f"GROUP BY queue_id", (ids,)).fetchall()) if ids else {}
    thens: dict[int, list] = {}
    if ids:
        for then_of, qid in conn.execute(f"SELECT then_of, id FROM {schema}.queue WHERE then_of = ANY(%s) ORDER BY id", (ids,)).fetchall():
            thens.setdefault(then_of, []).append(qid)
    swaps = conn.execute(f"SELECT at, box, card, action, from_profile, to_profile, job, load_seconds, served_model, ok, why "
                         f"FROM {schema}.swaps ORDER BY id DESC LIMIT %s", (limit,)).fetchall()
    runs_ = conn.execute(f"SELECT run_id, job, worker, started_at, finished_at, outcome, peak_mb, declared_mb, error "
                         f"FROM {schema}.runs ORDER BY started_at DESC LIMIT %s", (limit,)).fetchall()
    return {"queue": {k: int(v) for k, v in counts.items()},
            "waiting": [{"job": j, "state": s, "n": int(n)} for j, s, n in by_job],
            "recent": [{**dict(zip(("id", "job", "state", "lease_owner", "pieces_done", "pieces_total", "outcome", "created_at",
                                     "finished_at", "pieces_source", "in_flight", "then_of"), r)),
                        "pieces_running": int(running.get(r[0], 0)), "then_rows": thens.get(r[0], [])} for r in recent],
            "workers": workers(conn, schema), "cards": cards(conn, schema),
            "swaps": [dict(zip(("at", "box", "card", "action", "from_profile", "to_profile", "job", "load_seconds",
                                "served_model", "ok", "why"), r)) for r in swaps],
            "runs": [dict(zip(("run_id", "job", "worker", "started_at", "finished_at", "outcome", "peak_mb", "declared_mb",
                               "error"), r)) for r in runs_]}
