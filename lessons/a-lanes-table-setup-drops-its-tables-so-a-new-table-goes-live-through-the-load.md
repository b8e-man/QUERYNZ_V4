A lane's create_tables drops and recreates its reading tables, so a new table goes live through the lane's own load, never by calling the setup by hand.
area: courts, load, publish, live database
paid-for-by: 2026-12-04, integrator: the published courts tables emptied for about 20 minutes

To make pub.court_text_items exist before the first load (the board's outside check lists every catalogued view), I
called registers.courts.load.create_tables(conn, "courts") and ran publish.sql. create_tables is the first half of
_publish: it DROPs every reading table CASCADE and creates it again, and the second half refills them from the staged
build. Run alone, it emptied courts.documents, judgments, people and the rest (pub.court_* showed 0 rows; the Panoptic
courts page said "no courts story"), and the CASCADE dropped the private.sql views as well. The record
(suppression_orders) is never dropped by it.

Repair, the same afternoon: the staged build (staging_courts_load, the last load's) was still whole, so each table was
INSERTed from it as _publish does, then suppress.apply_all, publish.sql and private.sql; 94,545 judgments back, the
outside check green, and the courts load queued to fill text_items.

Rule: to add a table to a lane, add it to tables.sql and let the lane's load create it. Where a view must exist before
that load, create only the new table (`CREATE TABLE IF NOT EXISTS`, its own statement) and the one view. Read any
function named create_*, setup_* or reset_* before running it against the live database.
