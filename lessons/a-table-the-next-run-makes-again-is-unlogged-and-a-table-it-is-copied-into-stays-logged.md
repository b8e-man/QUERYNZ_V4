A table the next run makes again (a lane's staging build, the name sightings) is UNLOGGED, the table it is copied into stays logged, and two tables that must agree (rows and their done records) go unlogged together.
area: WAL, staging, support/staging, registers/*/load.py, links/sightings.py, links/empty.py, unlogged
paid-for-by: 2026-12-06, workplan R2/R3; the primary writing 207-242 GB of WAL a day against a budget of 64

**What happened.** Every lane's load built its reading whole into a logged `staging_<lane>_load` schema, then its
publish copied it whole (INSERT ... SELECT) into the lane's own tables: the change log carried every load twice.
`links.sightings` (5.8 GB) was rewritten whole at each change of the name forms, about 11 times in five weeks
(193 million inserts, 210 million deletes), all logged, while 17 links tables beside it were already unlogged.

**Measured on the sample database** (this backend's own WAL, `pg_stat_get_backend_wal`, each run rolled back):

| Lane, rows | staging logged: build + publish | staging unlogged: build + publish |
| --- | --- | --- |
| parliament, 1.81 M | 1,608 + 1,622 = 3,230 MB | 0.7 + 1,608 = 1,609 MB |
| charities, 1.88 M | 1,393 + 1,393 = 2,786 MB | 0.5 + 1,393 = 1,393 MB |

A swap (staging renamed into place) costs 1,608 MB logged; unlogged staging then `SET LOGGED` before the rename
costs 1,204 MB (whole pages, compressed). Not taken: every lane's publish copies into tables `create_tables` makes
in the lane's schema (views, grants, suppression applied after the copy); a publish that writes only the changed
rows (R4) beats both.

**The rules.**
- `support.staging.unlog(conn, schema)` at the end of a lane's `create_tables` (or wherever the lane makes its
  staging tables, as insolvency's build does). It touches only a schema named `staging_*` and its `_private` twin, so
  the publish's own `create_tables(conn, SCHEMA)` is untouched and the published tables stay logged.
- A lane whose publish *moves* a staged table (ALTER SCHEMA ... RENAME, SET SCHEMA: papers_past, linz) never calls
  it: the move would publish the table unlogged. `support/staging/tests/test_unlogged.py` holds both.
- Unlog a table while it is empty (right after it is made). `SET UNLOGGED` on a filled table writes no WAL but
  rewrites it under an exclusive lock.
- Rows and the record that says they were made share one fate: `links.sightings` and `links.sightings_done` both
  unlogged, else a crash keeps the done records, empties the sightings, and the pass never scans again
  (`links.sightings.done_of` rescans a lane if it ever finds that).
- Keep logged what is written once and never rewritten (`links.model_name_checks`: 0 deletes, 0 updates; it already
  writes only what changed) and anything that cannot be made again.
- `CREATE UNLOGGED TABLE IF NOT EXISTS` does not change a table already there: a live table needs its one-off
  `ALTER ... SET UNLOGGED` (`links/sightings_unlogged.sql`), and the staging tables change themselves at their next
  load, since `create_tables` drops and makes them.
- Measure the follow-up and record it the same day (the lesson of 30 November): the live WAL per job is owed after
  release, by R0's per-job measure.
