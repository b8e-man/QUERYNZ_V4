A backend's WAL counter shows only after its statistics flush: read your own pg_stat_get_backend_wal inside the transaction that wrote and it says 0.
area: support/db (the job connection's WAL line), PostgreSQL 18 statistics
paid-for-by: 2026-12-06, integrator, two proofs on the sample database that recorded nothing

**What happened.** The per-job WAL measure (workplan R0) reads `pg_stat_get_backend_wal(pg_backend_pid())` as a job's
connection closes. The first proof read 0 after a 200,000-row insert: the backend's counters are pending until the
backend goes idle and reports (about once a second), and a read in the same transaction sees the cached snapshot.

**The rule.** End the transaction, `SELECT pg_stat_force_next_flush()` as its own statement, then
`pg_stat_clear_snapshot()`, then read. A temporary table writes no WAL, so a proof needs an ordinary table (rolled back:
the WAL is written all the same, and nothing is left behind).
