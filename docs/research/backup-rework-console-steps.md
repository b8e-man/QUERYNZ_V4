# The backup rework: Arthur's steps in the AWS console

6 December 2026. Card: `cards/no-full-offsite-copy-of-the-document-store-has-ended-since-25-october.md`, section
"THE BACKUP REWORK". Code: `support/offsite/` (`copy.py` MODE "extend", `prune.py`).

Placeholders, replaced by you as you go:

- `BUCKET`: the off-site bucket's name.
- `UPLOAD_USER`: the IAM user whose key the nightly copy uses to send.
- `PRUNE_USER`: the new IAM user, made in step (c), whose key only the cleanup command uses.

Words used here:

- **Object**: one file in the bucket.
- **Version**: the bucket keeps every upload of an object as a version. The newest is the *current* version; older
  ones are *noncurrent*.
- **Lock** (Object Lock): a date before which a version cannot be deleted or overwritten by anyone. COMPLIANCE mode
  means not even the account's owner can shorten it. Your bucket gives every new upload a 30-day COMPLIANCE lock.
- **Lifecycle rule**: an instruction the bucket follows by itself, such as "delete X after N days".

What the console showed on 6 December: versioning on; Object Lock COMPLIANCE with a 30-day default; objects under
`qv4/` in STANDARD; two lifecycle rules over the whole bucket:

1. `archive-old-versions`: moves noncurrent versions to Glacier Deep Archive 7 days after they become noncurrent.
2. A second rule: **expires current versions 45 days after upload**, and permanently deletes noncurrent versions 45
   days after they become noncurrent.

What that means: the second rule is why the nightly copy sends every needed object again before 45 days. Each
re-send keeps the object alive. The earlier upload becomes a noncurrent version. Rule 1 moves it to Deep Archive,
and rule 2 deletes it 38 days later. That is the overhead: the link is busy every night, and the size of the backup
is capped by what the link can re-send in 45 days. The new mode (extend) sends each object once. It can only run
once the bucket stops expiring current versions.

---

## (a) Untick "Expire current versions of objects" on the second rule

**Done by Arthur, 6 December 2026** (screenshot confirmed: the rule has no current-version action; noncurrent
versions are still deleted at 45 days and moved to Deep Archive at day 7). The old estate's `push/` folder now keeps
its current objects too; the cleanup command (c) never touches anything outside `qv4/`.

**What it changes:** the bucket stops deleting a backup 45 days after it was uploaded. Nothing else changes. Old
versions are still deleted 45 days after they are replaced, and still moved to Deep Archive at day 7. From then on
an object stays until the cleanup command (c) deletes it, and only once no kept copy needs it and its lock has run
out.

**Why it must come first:** the new mode sends each object once. If the rule still expired current versions, every
backup would vanish at day 45 and never be sent again. **Until you confirm this untick, the copy stays in resend
mode.** That is the code's default, so nothing breaks while you wait.

Console:

1. S3, open `BUCKET`, the **Management** tab, **Lifecycle rules**. Open the second rule (the one whose actions
   include deleting noncurrent versions after 45 days).
2. Under **Lifecycle rule actions**, untick **Expire current versions of objects**.
3. Leave **Permanently delete noncurrent versions of objects** ticked, at 45 days. It clears the extra versions
   the old re-sending made. Each is still guarded by its own lock until its date.
4. If **Delete expired object delete markers or incomplete multipart uploads** is offered, you may tick it. It
   removes empty placeholders. Harmless either way.
5. Save. Leave `archive-old-versions` as it is (see (d)).
6. Tell the integrator "unticked". That is the signal to set `MODE = "extend"`.

CLI equivalent. The rules are replaced as a whole, so read them, edit, and write them back:

```
aws s3api get-bucket-lifecycle-configuration --bucket BUCKET > lifecycle.json
# edit lifecycle.json: in the second rule, delete the "Expiration": {"Days": 45} block;
# keep its "NoncurrentVersionExpiration" and the whole archive-old-versions rule
aws s3api put-bucket-lifecycle-configuration --bucket BUCKET --lifecycle-configuration file://lifecycle.json
aws s3api get-bucket-lifecycle-configuration --bucket BUCKET
```

In the last output, no rule may contain an `"Expiration"` block with `"Days"` (an `"Expiration"` holding only
`"ExpiredObjectDeleteMarker": true` is fine).

---

## (b) Let the upload key extend a lock (and read one)

**Why:** a lock lasts 30 days from upload. After that, the only thing stopping an object being deleted is whatever
the copy does. With this permission, each night the copy moves a needed object's lock date 30 days forward once it
is within 7 days of running out. This is a small metadata call; no bytes are uploaded. Without it, the copy still
sends each object only once, but an object older than 30 days has no lock (set `QV4_OFFSITE_EXTEND_LOCKS=0`).

**What not to add, and why:** the upload key must not get `s3:DeleteObject`, `s3:DeleteObjectVersion`,
`s3:BypassGovernanceRetention`, `s3:PutLifecycleConfiguration` or `s3:PutBucketObjectLockConfiguration`. If that key
were stolen, the lock is what stops the thief wiping the backups. Each of those permissions would weaken that.

Console:

1. IAM, **Users**, `UPLOAD_USER`, **Permissions**. Open the policy that grants it `s3:PutObject` on `BUCKET`
   (or **Add permissions**, **Create inline policy**, JSON).
2. Add this statement (keep the existing ones):

```json
{
  "Sid": "OffsiteLockExtend",
  "Effect": "Allow",
  "Action": ["s3:PutObjectRetention", "s3:GetObjectRetention"],
  "Resource": "arn:aws:s3:::BUCKET/qv4/*"
}
```

3. If the policy has no `s3:ListBucket` on the bucket itself, add:

```json
{
  "Sid": "OffsiteList",
  "Effect": "Allow",
  "Action": "s3:ListBucket",
  "Resource": "arn:aws:s3:::BUCKET",
  "Condition": {"StringLike": {"s3:prefix": ["qv4/*"]}}
}
```

4. Save.

CLI equivalent. First save the statements above in a file `extend.json`, as a whole policy:
`{"Version": "2012-10-17", "Statement": [ ...the statements... ]}`. Then:

```
aws iam put-user-policy --user-name UPLOAD_USER --policy-name offsite-lock-extend --policy-document file://extend.json
aws iam list-user-policies --user-name UPLOAD_USER
aws iam list-attached-user-policies --user-name UPLOAD_USER
```

The last two show every policy on the user, so you can check that no delete or bypass permission is on it.

---

## (c) A separate user for the cleanup

**Why:** with nothing removed by the bucket, old backups would pile up for ever. The cleanup command
(`python -m support.offsite.prune`) deletes only objects no kept copy needs, and only after their lock has run out.
It needs to delete, which the upload key must never do, so it gets its own user whose key lives in its own file on
the boxes. That key cannot upload, cannot change a lock, and cannot touch anything outside `qv4/`.

Console:

1. IAM, **Users**, **Create user**, name `PRUNE_USER`. No console access.
2. **Attach policies directly**, **Create policy**, JSON:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "PruneList",
      "Effect": "Allow",
      "Action": ["s3:ListBucket", "s3:ListBucketVersions"],
      "Resource": "arn:aws:s3:::BUCKET",
      "Condition": {"StringLike": {"s3:prefix": ["qv4/*", "qv4/"]}}
    },
    {
      "Sid": "PruneDelete",
      "Effect": "Allow",
      "Action": ["s3:GetObjectRetention", "s3:DeleteObject", "s3:DeleteObjectVersion"],
      "Resource": "arn:aws:s3:::BUCKET/qv4/*"
    }
  ]
}
```

   `s3:ListBucketVersions` is there because the command must see old versions to delete them; without it a delete
   only hides the object behind a marker and the bytes stay billed.
3. Name it `offsite-prune`, create it, attach it to `PRUNE_USER`.
4. **Security credentials**, **Create access key**, "Application running outside AWS".
5. Put the key on the box yourself, in a new file `~/.querynz/offsite-prune.env` (mode 600), with four lines:
   `OFFSITE_DELETE_KEY_ID=`, `OFFSITE_DELETE_SECRET=`, `OFFSITE_BUCKET=`, `OFFSITE_REGION=`. Do not paste the key
   into a chat or a card (hard limit 1).

CLI equivalent:

```
aws iam create-user --user-name PRUNE_USER
aws iam put-user-policy --user-name PRUNE_USER --policy-name offsite-prune --policy-document file://prune.json
aws iam create-access-key --user-name PRUNE_USER
```

The last command prints the key once. Copy it straight into the file above.

Running it, on node2, in `/home/user/querynzv4-release`: `python -m support.offsite.prune` shows what would go and
deletes nothing. `python -m support.offsite.prune --delete` deletes it. It keeps everything the newest 7 copies and
every copy younger than 30 days need. It refuses to run if the newest copy's list of contents is missing.

---

## (d) Storage class: check, and keep STANDARD for now

**Why it matters:** cheaper archive classes charge a minimum stay and make you wait to read the data back. Neither
fits a copy whose objects you might need on a bad day.

Check the class:

- Console: open `BUCKET`, browse into `qv4/` and one stamp folder; the **Storage class** column shows it. Also check
  the lifecycle rule in (a) for any **Transition current versions** action. That would move live backups into an
  archive class.
- CLI:

```
aws s3api list-objects-v2 --bucket BUCKET --prefix qv4/ --max-items 20 --query "Contents[].[Key,StorageClass]"
aws s3api get-bucket-lifecycle-configuration --bucket BUCKET
```

What the classes mean for this copy:

| Class | Minimum billed stay | Reading back | Fits? |
| --- | --- | --- | --- |
| STANDARD | none | at once | Yes. Every object is read by the rehearsal every 28 days and on any restore |
| STANDARD_IA | 30 days, plus a charge per GB read | at once | Possible later for objects older than the rehearsal's reach; small saving |
| GLACIER_IR (Instant Retrieval) | 90 days, higher read charge | at once | Only for objects no copy reads often |
| GLACIER (Flexible) | 90 days | minutes to 12 hours, after a restore request | No: the rehearsal and a restore would stall |
| DEEP_ARCHIVE | 180 days | 12 to 48 hours, after a restore request | No: ruling 103's 180-day minimum, a two-day wait in a disaster |

**Recommendation:** keep `qv4/` in STANDARD, with no transition of current versions. `archive-old-versions` moves
*noncurrent* versions to Deep Archive at day 7, and they are deleted at day 45. Deep Archive bills a 180-day
minimum, so each moved version is billed for about 4.5 months more than it lives, plus a small charge per object
moved. At Deep Archive's price that is still close to what 45 days in STANDARD would cost, so the rule does little
harm. Once extend mode stops the re-sending, it will have almost nothing to move. You may leave it or delete it;
nothing restores from noncurrent versions. Revisit the class once the council set is whole and its size is known.

---

## Order

1. (a) Untick "Expire current versions of objects", and tell the integrator.
2. (b) Then the integrator switches the copy to `MODE = "extend"`. The first night reads each needed object's lock
   once and extends the ones within 7 days; later nights only compare a list.
3. (c) Whenever convenient; nothing breaks without it, old copies just stay until it runs.
4. (d) Check only; no change recommended unless a transition of current versions appears.
