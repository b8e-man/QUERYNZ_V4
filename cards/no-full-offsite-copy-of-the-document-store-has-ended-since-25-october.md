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

6 December 2026: the closing run came (5 December nightly ok, nothing left, oldest object 26 days), so the copy restores
whole again. The card stays open for its cause, the bucket's 45-day removal, now carded here as THE BACKUP REWORK (Arthur,
6 December 2026: "resending everything all the time is a massive overhead that limits our backup size by our bandwidth
and thrashes my internet connection. These has to be a better way"; "card the backup rework").

What is wrong: every object the newest copy needs is uploaded again before 45 days. The copy is capped at about the
nightly upload times 45 days (measured link 3.7-10 MB/s: about 1 TB of council packs, the council set being 1.3-2.2 TB),
the link is busy every night, and if the objects sit in a storage class with a minimum charge (Deep Archive: 180 days,
ruling 103) each re-send is billed again.

The rework (standard for a locked bucket):
1. The bucket's 45-day removal of current objects goes; nothing is removed while a copy needs it.
2. The lock (COMPLIANCE, the guard against deletion with our key) stays; the nightly copy EXTENDS the lock date of each
   object the newest copy needs in place (s3:PutObjectRetention: a metadata call, no bytes) instead of uploading it again.
3. A separate delete key removes an object no copy needs once its lock lapses; the upload key still cannot delete.
4. Each file is sent once: documents (immutable, by sha256) never again; tables as now (changes nightly, whole on Sunday).
5. The spool on /mnt/hdd2 (935 GB) shrinks to what is in flight; the no-spool council tree's re-send machinery goes.
Our code, not a new tool (Kopia does this, but the manifests and the restore drill stay ours).

Arthur's part, in the AWS console (steps written for him first): the lifecycle rule, s3:PutObjectRetention for the upload
key, the delete key, and the storage class and lock mode of `qv4/`. Owner: support/offsite. Closes on: a week of nights
with no object re-uploaded, the council set held whole off-site, and the restore rehearsal equal.

6 December 2026, 21:11: Arthur unticked "Expire current versions of objects" on the bucket rule "permanently delete noncurrent versions after 45 days" (whole bucket; screenshot read). Current objects are now kept until deleted; noncurrent versions still go to Deep Archive at 7 days (archive-old-versions) and are deleted at 45. The 45-day premise was true until this change. Owed: send-once mode released and switched on; the old estate's push/ objects no longer expire (his call: a push/-only expiry rule or prune).
