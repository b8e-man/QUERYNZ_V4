# Workplan: replication volume first, then estate-wide search

Arthur, 6 December 2026: "make a workplan that fixes the replication issue first. this is important. then proceeds
with the search card we have been developing. we want to fan this out into multiple agents to build it rapidly."

The search card: `cards/one-topic-goes-by-many-subject-names-so-a-watched-subject-misses-articles.md` (keyword and
meaning search across every document, built together). Research: `/home/user/querynzv4-work/reports/News subject
tagging methods.md`.

## Where it stands (measured 6 December 2026, 11:15)

- The primary writes **about 207–242 GB of change log (WAL) a day** against a budget of 64 (`checks.standby`; the
  15-minute readings in `live/checks/wal-readings.jsonl`). The standby is connected and caught up; the risk is that
  node2 down for more than about 10 hours outruns the slot's 100 GB keep and needs a full copy.
- WAL is the whole database server's, every database on it (querynz_v4 545 GB, extractions 257 GB, incoming_news
  63 GB, nzbn_canonical 26 GB).
- The links lane is not the cause: its rebuilt tables are already unlogged (22 tables, 60 GB). `links.sightings`
  (5.8 GB, logged, rewritten about 11 times over) is.
- The largest single source by interval is **`qv4-linz-load`**: every 15-minute interval over 30 GB had it running.
  It has **failed every night since 2 December** (exit 1, after 25–55 minutes), so each night it writes its load to
  logged staging (`staging_linz_load_private`, 119 GB, logged) and throws it away.
- Attribution by interval is smeared across jobs that overlap (news-read runs 3.5 hours and takes credit for its
  neighbours): the first task is an exact per-job measure.

## Phase R: replication (first; the search build does not start its backfill until R's exit test passes)

Exit test (Arthur, 6 December 2026: "we need to test this and get it working now before moving on"): each fix is
proved at once, by running the job it changes and measuring the WAL that run writes against its run before the fix;
the phase closes when the measured jobs together come under the 64 GB a day budget at their real schedule, and the
standby check's own reading agrees. Nothing in M or S starts building before that.

| Track | What | Who | Reads / writes |
| --- | --- | --- | --- |
| R0 | **Per-job WAL measure.** The scheduler records the WAL position at each job's start and finish into its run record (`support/scheduler`), and a board line ranks jobs by WAL written. Serialised test runs of the top suspects where overlap hides them. | integrator, first, small | support/scheduler, checks |
| R1 | **LINZ load.** Why it fails every night since 2 December; staging made unlogged (regenerable: a crash means the load starts again); load only sources with a new pull; apply changes to `linz_private`/`pub.linz_*` instead of rewriting whole tables. | agent, `registers/linz` | its own lane |
| R2 | **Other staging schemas** (courts, parliament, companies, card companies, LINZ): unlogged, since a staging table is rebuilt by its next load; the published tables stay logged. One change per lane, each with its load proved after. | agent, per-lane folders | staging only |
| R3 | **`links.sightings`** and the other logged tables a build wipes and refills (`links.model_name_checks`, `sightings_done`): which are ledgers (keep logged, write only changes) and which are regenerable (unlogged, `qv4-links-empty` already refills). | agent, `links/` (not `links/review.py`) | links |
| R4 | **Readers and loads that rewrite whole tables** (news read and load, courts check, source lights, full tier, companies history), named by R0's measure, made to write only what changed. | agents, one per lane R0 names | their lanes |
| R5 | **Database server settings** that cut WAL without changing what is stored: `wal_compression`, a longer `checkpoint_timeout` (fewer full-page images). A server setting on node1's cluster, which also holds the old estate's databases: **Arthur's word** (hard limit 22) before any change. | integrator proposes, Arthur decides | DONE 10 December 2026 on Arthur's word, after the power cut at 07:58 left node1 replaying up to about 41 GB of change log at 2-3 MB/s: `checkpoint_timeout = '15min'`, `max_wal_size = '4GB'`, `wal_compression = 'lz4'` in postgresql.auto.conf on both boxes (old file kept as postgresql.auto.conf.before-2026-12-10; script querynzv4-work/scratch/checkpoint-2026-12-10.sh). A shorter timeout bounds crash recovery to minutes; lz4 offsets the extra full-page images. Measure the WAL rate a week on |

**Progress, 6 December 2026.** R0 released (each job connection's own WAL in `live/scheduler/wal-by-run.jsonl`;
`python -m support.scheduler.walreport`). R1 proved on live: the load green again (red since 2 December on a count
taken at the start of a 10-night pull); its first run moved five nights' unpublished pulls in (113 GB, once); the next
run, no new pull, 1 second and no measurable WAL (was about 120 GB a night, thrown away). R2 released (every lane's
staging unlogged; sample: a lane load's WAL halved). R3 applied on live (links.sightings and sightings_done unlogged).
Owed: a night of normal runs read by job, and the remainder no job writes (vacuum after the big load, the sample
database's test fills) measured before R4 picks its lanes.

R1–R4 run in parallel once R0 names the order. Each closes with the lane's tests, a load proved on live, and its WAL
measured before and after.

## Phase M: files on both boxes (Arthur, 6 December 2026: "it was always my intention for the data to be replicated across both nodes")

Checked 6 December 2026, read-only:

| Disk | node1 | node2 |
| --- | --- | --- |
| first 4 TB hard disk | `/mnt/hdd2` (3.4 TB free): `qv4-models` 74 GB local; the `qv4-docs`, `qv4-papers-past`, `qv4-offsite`, `qv4-dumps`, `qv4-restore` folders are NFS mounts of node2's, so a local copy cannot go at those paths | `/mnt/hdd2` (1.9 TB free): `qv4-docs` 456 GB, `qv4-offsite` spool 935 GB, `qv4-papers-past` 163 GB, `qv4-models` 74 GB |
| second 4 TB hard disk | `/mnt/hdd1` (2.8 TB free): the old estate's nightly backups 631 GB (stopped 10 November), `pg/wal-archive` (the old estate's WAL archive, last written 16 November, its prune timer still runs) | `/mnt/hdd` (2.8 TB free): the same old backups 631 GB, `pg-scratch` 206 GB, `restore-rehearsal` 36 GB, `querynz-quarantine`, `pg/wal-archive` (the old estate's mirror timer still runs every minute), `pg/wal` (a drop-in, `50-wal-on-hdd.conf`, put the standby's pg_wal here in September; the folder was last written 10 November: whether the standby still writes WAL there is **unconfirmed**, it needs Arthur's sudo to read) |
| fast drive | `/home` (377 GB free) | `/home` (442 GB free): the working folder with the readings (about 25–30 GB), which node1 mounts over NFS; `/mnt/ssd2` 477 GB (Radiance) |

So the documents, Papers Past, the off-site spool and the readings are on node2 only; node1 reads them over the network.
The old estate kept its backups on both boxes; the new estate never did. The old estate's folders are under hard limits
18 and 22: untouched, deleted only on Arthur's word.

| Track | What | Gate |
| --- | --- | --- |
| M0 | DONE 6 December 2026: node2's standby keeps pg_wal on `/home` (a plain folder, about 48 GB), so `/mnt/hdd/pg/wal` is unused. Arthur deleted the old estate's backups, scratch and rehearsal from both second disks the same day: node2 `/mnt/hdd` 3.6 TB free, node1 `/mnt/hdd1` 3.4 TB free. | done |
| M1 | A `qv4-` mirror job: node2's `qv4-docs`, `qv4-papers-past` and the readings and other files that cannot be regenerated, copied to node1 at new paths (`/mnt/hdd2/qv4-mirror/...`), new files within minutes, never deleting (a withdrawn document stays), checked by a board light that counts and samples hashes on both sides. First copy off-peak, paced. | none (new-estate files, new-estate job) |
| M2 | node1's jobs read their local mirror instead of NFS where a job only reads; writes stay on node2's copy, so there is one writer. | M1 proven |
| M3 | The off-site spool cut back once M1 is proven (a restore then comes from node1's mirror or the bucket). | Arthur's word |
| M4 | **Started 6 December 2026, beside R** (Arthur: "let's start gathering the council data to the new drives in parallel to all this; we dont need to start reading the council records yet"): gathering only, no reader. Council meetings on the second hard disks (Arthur, 6 December 2026: "use these HDDs to store the council documents"): one council store held whole on BOTH boxes' second disks (node2 `/mnt/hdd/qv4-docs-councils`, node1 `/mnt/hdd1/qv4-docs-councils`) under one path the code uses on either box; the pull runs on either box and writes locally; a symmetric copy brings each disk to the union, never deleting (Arthur, 6 December 2026: "the nodes must be fungible; it is both nodes' second disk"); every document captured whole; a council document is receipted to the provider once both boxes' disks hold it, hash-verified, (Arthur, 6 December 2026, "agreed"); and it IS backed up off-site as well (Arthur, 6 December 2026: "I still want the council documents backed up", "offsite"), as a tree the copy seals from the store's own files with no spool copy, paced, since the spool's disk cannot hold a second 2 TB; then the corpus out of hold in `qv4-mcp-pull`. | none; the set (years, kinds) as Arthur rules |

**Council meetings, the set (Arthur, 6 December 2026: "we want everything from the council meetings, and we will store
all of it but we will only populate the estate with the minutes and agendas initially. Later we will add the addenda so
we need to have fields prepared for that when the time comes"):**

- **Stored whole.** Every record and file the provider serves for the corpus (minutes, agendas, every attachment), the
  full backfill, lands in the document store's council location and its mirror, and is receipted as any other.
- **Read and loaded: minutes and agendas only.** The council lane's reader and load take a document whose kind is
  minutes or agenda; an attachment is stored, listed and not read.
- **Prepared for the attachments now**, so adding them later is a reading step and no change of tables:
  - every council document row carries `doc_kind` (`minutes`, `agenda`, `attachment`, or `other` as the provider names
    it), `meeting_key` (the meeting it belongs to), `parent_sha256` (the agenda or minutes an attachment hangs from),
    `attachment_no` and `attachment_title` (as the agenda lists it), `pages` and `bytes`;
  - a `read_state` per document: `stored` (held, not read), `read`, `held` (a reason); attachments start `stored`;
  - the published meeting view lists a meeting's attachments by title and count, marked not yet read, and links each
    to its stored document;
  - the search store (phase S) indexes what is read; an attachment enters it when it is read.
- **Later**, the attachments are read by a profile of their own (or the agenda profile extended), which is a reading
  task: the profile is written, and Arthur is told what it reads, before it runs.

M runs beside R and S: it writes no change log.

## Phase S: search across every document (keyword and meaning, built together)

Decided (card, 6 December): one search store for the estate, **logged** (replicates, survives a failover), marked
regenerable so the off-site dumps skip it; a word index and vectors per document or passage, keyed by sha256 and its
reading's key, never a copy of the text; text already in a lane table indexed in place; the board only.

| Track | What | Who | Gate |
| --- | --- | --- | --- |
| S0 | **Contract**: the search store's tables, keys, passage rule, the regenerable class, how a lane hands text in, how a withdrawal and a new reading refresh a row. Written first; every other track builds to it. | integrator | none |
| S1 | **pgvector** on the database server (a package install: Arthur's sudo); the store's tables and indexes; the off-site copy told to skip them. | integrator | Arthur's sudo |
| S2 | **Text adapters**, one per lane: news (in place), Hansard sections, council minutes, courts judgments, Gazette, parliament papers, the rest; each reads a reading by key, never by scanning the store. | one agent per lane group | none (no model reads) |
| S3 | **Embedding**: the `embedding` profile (local bge-m3) as a step after each document profile's reader; passages; the backfill in scheduled card windows (one profile per card, each swap recorded); new documents on processors. | agent, `support/` + profiles | **reading task: each profile updated and Arthur told exactly what it reads before it runs** |
| S4 | **Query**: one hybrid search (word index and vectors, fused by rank), a local scoring model and cut-off; the board's three subject matchers (feed, tone bars, related subjects) replaced by it; a watched subject carries other words Arthur adds. | agent, `products/board` | scoring model's profile: Arthur told |
| S5 | **Measure**: judged sets for mussel farming, salmon farming and the Fisheries Act (pooled from the tags, the word index and the vectors); recall and precision before and after; the cut-off from Arthur's judgments. | agent + Arthur's review set | Arthur judges |
| S6 | **Backfill**, lane by lane, news first: paced under the WAL budget R leaves, off-peak, readings read by key on node2; each lane's size, time and WAL measured before the next. | integrator schedules | R's exit test |

S0 first; then S1, S2, S3, S4 in parallel; S5 once S2 and S4 run on news; S6 last.

**Started 6 December 2026 beside R** (Arthur: "go for it"): S0, S1 (pgvector 0.8.0 from Fedora's repository, his sudo), S2, S4 and S5 build now, since none writes much change log; the embedding profile is drafted now; the embedding RUN (S3) waits for his word, and the backfill (S6) for R's exit test.

## How the agents run

- Each agent works in its own working copy (worktree) on its own folders, named in its brief with this plan, the
  hard limits, `core.md` and the lessons for its area (`bin/lessons "<area>"`). No agent touches another's folders,
  the old estate, `links/review.py`, credentials, or a lane's `create_tables` against the live database.
- Each agent closes with its tests passing (pytest's own exit code), a lesson, and a merge request; the integrator
  merges, runs the suite in parallel parts, and releases in batches on both boxes.
- Any reading task (S3, a scoring model) waits for the profile update and Arthur's word; a server setting (R5) and
  pgvector (S1) wait for him.
- Councils: the council-meetings corpus stays out of the pull until M4 gives the document store its second location
  on the second disks (Arthur ruled the storage 6 December 2026); then it is taken whole, as phase M says.
