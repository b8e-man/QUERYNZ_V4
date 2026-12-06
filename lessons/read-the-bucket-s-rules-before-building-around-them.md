Read every lifecycle rule whole (the JSON, not one screenshot) before judging what a bucket deletes: one view showed one rule and made a needed re-send look needless.
area: off-site copy, backups, bucket, lifecycle, object lock
paid-for-by: 2026-12-06, THE BACKUP REWORK (Arthur: "resending everything all the time is a massive overhead")

The off-site copy sends every needed object again before 45 days, because a lifecycle rule expires current
versions 45 days after upload. On 6 December the first console screenshot showed only `archive-old-versions` and
a line about deleting noncurrent versions. For an hour the build took that to mean a current object is never
removed, and called the re-sending pointless. A second screenshot showed the other rule: it does expire current
versions at day 45. Had extend mode (send once) been switched on from the first reading, every backup would have
vanished at day 45 and never been sent again. The code's default stayed "resend", which is what saved it.

What the rules really cost: each re-send makes the earlier upload a noncurrent version. `archive-old-versions`
moves it to Deep Archive at day 7 (a 180-day minimum charge), and it is deleted at day 45. The link is busy every
night, and the store the copy can hold is capped by the upload rate times 45 days. The fix is to untick the
current-version expiry (Arthur's console step (a)), then send once and extend the lock in place. Ask for
`aws s3api get-bucket-lifecycle-configuration` output, or every rule's action page, before building on what the
bucket does.
