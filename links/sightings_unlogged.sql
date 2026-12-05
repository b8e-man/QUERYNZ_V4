-- ONE-OFF, LIVE, for the integrator (workplan R3, 6 December 2026): links.sightings and links.sightings_done made
-- UNLOGGED on the live database querynz_v4, as links/sightings.py's DDL now creates them. The DDL's CREATE ... IF NOT
-- EXISTS does not change a table already there, so the live tables stay logged until this runs.
--
-- Why: both are regenerable (the deterministic name pass over pub.names' forms; the same text and forms give the
-- same rows). Every change of the forms rescans every lane and deletes the old version's rows: about 193 million
-- inserts and 210 million deletes on links.sightings by 6 December, the table (5.8 GB, 20 million rows) rewritten
-- whole about 11 times, all of it WAL. Measured on the sample: a 1-million-row sightings-shaped fill writes 214 MB of
-- WAL logged, nothing unlogged.
--
-- Run as the owner, once, when no qv4-sightings-* job is leased (the ALTER takes an exclusive lock on each table and
-- rewrites it: about 6.6 GB copied, no WAL, measured 0.02 MB of WAL for a 260 MB table on the sample). Both in one
-- transaction: a done record that outlived its sightings after a crash would stop the pass finding them again
-- (links.sightings.done_of rescans a lane if that ever happens all the same). Readers of pub.name_sightings wait for
-- the minutes the rewrite takes.
--
--     QV4_INTEGRATOR=1 psql "$QV4_OWNER_URL" -v ON_ERROR_STOP=1 -f links/sightings_unlogged.sql
--
-- After it: the standby holds both empty; a takeover leaves them empty, and qv4-links-empty's build, its forms and
-- every lane's pass make them again (links/empty.py). The off-site copy reads them from the primary as before.
BEGIN;
SET LOCAL lock_timeout = '60s';
ALTER TABLE links.sightings_done SET UNLOGGED;
ALTER TABLE links.sightings SET UNLOGGED;
COMMIT;
SELECT c.relname, c.relpersistence, pg_size_pretty(pg_total_relation_size(c.oid)) AS size
FROM pg_class c WHERE c.oid IN ('links.sightings'::regclass, 'links.sightings_done'::regclass) ORDER BY 1;
