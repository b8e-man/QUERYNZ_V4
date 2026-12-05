"""The links tables found empty are built again at once (Arthur, 26 November 2026).

The tables a build makes again are UNLOGGED (tables.sql): a crash of the database server or a takeover leaves them
empty, and without this the board and every product would show no links until the 07:45 build. Every 15 minutes
`qv4-links-empty` asks whether `links.links` holds a row; when it holds none and no `qv4-links-build` is queued or
running, it queues one. The build's `then` makes the name forms and the forms every lane's name pass, so the name
sightings (links.sightings and sightings_done, UNLOGGED since 6 December 2026, workplan R3) come back with it; when the
links hold rows and `links.sightings_done` holds none (a chain that stopped), it queues `qv4-sightings-forms`.

    python -m links.empty            one look; prints what it found and did
"""
from __future__ import annotations

import sys

BUILD = "qv4-links-build"
FORMS = "qv4-sightings-forms"


def look(conn, schema: str, enqueue=None) -> str:
    """One look: the line the job prints."""
    held = conn.execute("SELECT EXISTS (SELECT 1 FROM links.links)").fetchone()[0]
    if held:
        scanned = conn.execute("SELECT to_regclass('links.sightings_done') IS NULL "
                               "OR EXISTS (SELECT 1 FROM links.sightings_done)").fetchone()[0]
        if scanned:
            return "links.links holds rows: nothing to do"
        # the build, the forms or a lane's pass queued or running is the refill under way
        return _queue(conn, schema, (BUILD,), PASS, FORMS, "links.sightings_done is empty", enqueue)
    return _queue(conn, schema, (BUILD,), None, BUILD, "links.links is empty", enqueue)


#: the name pass's jobs: the forms and each lane's scan (support/scheduler/jobs.toml)
PASS = "qv4-sightings-%"


def _queue(conn, schema: str, waiting: tuple, like, job: str, what: str, enqueue=None) -> str:
    """`job` queued unless a job of `waiting`, or one named like `like`, is queued or running already."""
    have = conn.execute(f"SELECT id, state, job FROM {schema}.queue WHERE (job = ANY(%s) OR job LIKE %s) "
                        f"AND state IN ('queued', 'leased') ORDER BY id LIMIT 1",
                        (list(waiting), like or "")).fetchone()
    if have:
        return f"{what}; {have[2]} already {have[1]} as row {have[0]}"
    if enqueue is None:
        from support.scheduler import queue as q
        enqueue = q.enqueue
    row = enqueue(conn, schema, job, cls="whenever", created_by=f"links.empty: {what}")
    return f"{what} (a crash or a takeover leaves the unlogged tables so): queued {job} as row {row}"


def main(argv=None) -> int:
    from support import db
    from support.scheduler import SCHEMA
    with db.connect(db.OWNER_KEY, "querynz_v4", autocommit=True) as conn:
        print(look(conn, SCHEMA))
    return 0


if __name__ == "__main__":
    sys.exit(main())
