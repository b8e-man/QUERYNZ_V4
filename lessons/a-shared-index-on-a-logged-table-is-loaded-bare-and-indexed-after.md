Load a backfill into a logged table with its GIN index dropped and build the index after: kept up row by row the same load wrote 2.7 times the change log (4,947 against 1,861 + 111 bytes a passage).
area: support/search, wal, backfill, any lane loading a logged table with a GIN or HNSW index
paid-for-by: 2026-12-06, track S0, the search store's measure on querynz_v4_sample (support/search/measure.py)

**What happened.** The search store is logged (it must replicate), so its change log counts against the standby's
64 GB a day. Measured on 10,305 synthetic passages: words and rows with no GIN 1.9 GB a million passages, the GIN built
once after 0.1 GB, the same rows with the GIN kept up 4.9 GB. Vectors as `vector(1024)` 4.7 GB, as `halfvec(1024)`
2.5 GB. Two traps on the way: a FROM item written `(expression) AS q(q)` is a syntax error (wrap it as
`(SELECT expression AS q) AS q`), and a measuring script that appends a phase to `QV4_RUN_ID` each time chains the
labels: keep the base id apart and set `base:phase` per connection.

**The rule.** For any bulk load of a logged table: drop or defer its GIN/HNSW index, load, build once; measure each
phase on its own connection with `QV4_JOB` set, so support.db writes that connection's own WAL to the ledger.
