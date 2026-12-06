Read a bucket's lifecycle rule before building around it: one that deletes only noncurrent versions never removes a current object, so a re-send protects nothing and pays twice.
area: off-site copy, backups, bucket, lifecycle, object lock
paid-for-by: 2026-12-06, THE BACKUP REWORK (Arthur: "resending everything all the time is a massive overhead")

From October the off-site copy sent every needed object again before 45 days, believing the bucket removed an
object 45 days after its last sending. The console, read on 6 December, showed one lifecycle rule:
`archive-old-versions`, which deletes NONCURRENT versions 45 days after they become noncurrent. On a versioned
bucket a re-send under the same key turns the earlier upload into a noncurrent version. So each re-send made a copy
the bucket then kept for 45 days and deleted, and the copy it replaced was never at risk. The cost: the nightly link
was full for weeks, the council store was capped near 1 TB by "upload times 45 days" (an earlier lesson's sum, true
only under the false premise), and the spool on /mnt/hdd2 held about 1 TB that nothing needed.

The fix keeps one object per name, sent once (MODE "extend"). The only real guard after the 30-day default lock is
to push the lock date forward in place (s3:PutObjectRetention, metadata only). Deletion is a separate key's job
(prune). Before trusting a rule's effect, ask for its JSON (`get-bucket-lifecycle-configuration`) or a console
screenshot of its actions, and check which of current or noncurrent versions it touches.
