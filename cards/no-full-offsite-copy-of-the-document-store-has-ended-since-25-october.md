# No full off-site copy of the document store has ended since 25 October
kind: blocker
state: open
use-case: none
session: integrator
opened: 2026-12-01

Every Sunday full since 1 November was stopped at its deadline (the 25 October one ended). Its tables are made and sent; the file tree `qv4-docs`
(sampled at about 450 GB, 6.2 million files in the newest manifest) is one sealed file made from the start each night. On 29 November it had reached 31 GB
sealed when stopped.

The bucket removes an object after 45 days (`support/offsite/pieces.py`). The newest complete copy (28 November) stands on 30 nights' objects from 25 October on:
120,540 of its files are in the 25 October object, 734,716 in 26 October's, 692,542 in 27 October's. Those go 9, 10 and 11 December unless the files are
sent again. The store itself is on node2's disk and the sealed objects are kept on /mnt/hdd2, so nothing held is lost by it; the off-site copy would no longer
restore whole.

f427bd7 (30 November) carried the full on each night, so 29 and 30 November wrote nothing off site: the newest complete copy is 28 November. Taken back
1 December, before the 21:00 run; the stopped copy's 31 GB on /mnt/hdd2 is a partial object, not used.

Right: send each file again by age (within 28 days of its last sending, a part each night, with its own sealed file per part), not all of it on Sunday. That
changes ruling 21's weekly full for this tree. Blocks: an off-site copy that restores whole after 9 December. Owner: support/offsite, on Arthur's word.

1 December, ruling 184 ("fix any problems. get it up to date. get it stable. make it efficient"). Built: a tree's files are read in disk order for a fixed time and
the rest left for the next night; no tree is read whole again; an object nearing 28 days is sent again from the spool; the job runs on node2, whose disk it is;
a record is not ok past 40 days. Open: the first run.

3 December 2026: the full copy of 1 December (row 9412) and the nightly of 1 December (row 9517: 49 pieces, 1.81 GB, nothing left) ended ok. The nightly of 2 December (row 10030) failed at the schema dump of querynz_v4 (pg_dump rc 1; the kept error was the query's tail, not its cause). Changed: a failed schema dump is tried once more after a minute and its error kept from its first line. A copy queued at once; the card closes on a good run.
