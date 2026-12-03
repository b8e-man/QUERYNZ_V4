# Either box takes over: the plan (3 December 2026)

For Arthur. Session: the failover item of the 3 December parallel run. Words used: a **unit** is a service file
systemd runs on a box; a **standing service** is one that runs all the time (the board, a model server); a **job**
is a catalogue entry the scheduler's worker runs (`support/scheduler/jobs.toml`); **pinned** means a job's
`boxes = [...]` lets only the named box run it; **NFS** is node2's disk shared to node1 over the twin cable.

## What you asked, and how often

Your words today: "Each node is supposed to be able to take over from the other … Make a plan to fix the current
state of affairs and also ensure that in the future new services are configured in accordance with that goal."

The goal has been set down at least nine times:

| When | Where | What |
| --- | --- | --- |
| 9 Aug 2026 | old estate, twin-factory memo | the second box identical, set up to work with the first |
| 29 Aug | old ruling 130 | twin active co-workers and mutual hot standby; the primary is a role, not a box |
| 25 Sep | old ruling 348 | units placed on both boxes are the integrator's job (then: node1 21 unit files, node2 111) |
| Oct | plan ruling 31; step 2 goal; track A | "either box can take over from the other … in either direction"; "the survivor starts whatever standing services are missing" (2.13) |
| 20-21 Oct | chat | "a failure mode that should not be an issue with the failover approach"; "no document reading proceeds until we have both boxes up" |
| 6 Nov | ruling 145 | continuous uptime, fungibility, pooled capability |
| 6 Nov | takeover plan (`docs/research/takeover-plan-2026-11-06.md`) | tranches 5 to 7: survivor proofs, standing services as jobs, files on both boxes. None built |
| 12-13 Nov | chat | "copy them across to the other box"; "why cant node 1 reach the board? isnt this a failover issue?" (card opened 14 Nov) |
| 24 Nov | chat | the lost standby nobody noticed |

Why it keeps failing: nothing fails when a service is put on one box. The installer places what it is run on, it
was run on node2 only, and no light compares the boxes' services. The database half was drilled (7 Nov) and so was
called done; the card that held the two-box proofs (`cards/node1-setup-as-the-second-box.md`, item 5) was closed on
25 Nov with the proofs never run.

## Measured, 3 December 2026 11:15 NZDT (read only)

- **Units:** node2 holds 15 `qv4-` unit files, node1 6. Enabled to start at boot: node2 8, node1 3.
- **On node2, not node1:** board, report, scan, site preview (all four running on node2), the MCP tunnel, three
  checks services (hand-run copies), and a stale `qv4-offsite-dump.service` the repository no longer ships.
- **The MCP tunnel's unit was in no repository folder:** placed by hand on node2.
- **Jobs:** 151 in the catalogue; 5 pinned to node2 (checks board, off-site copy, off-site rehearsal, building
  practitioners load, parliament load), each because its files are on node2's disk; 4 need the
  MCP tunnel (`requires = ["qv4-mcp-tunnel"]`), so run only on node2.
- **Disk:** the document store (432 GB, cannot be regenerated), Papers Past (163 GB), the off-site staging (919 GB)
  and the work folder (`/home/user/querynzv4-work`: the live state, the inbox, every scratch folder) are on node2's
  disk only. node1 mounts them over NFS with `hard`: if node2 dies, any node1 process that touches them waits
  forever. That includes the worker's run log, the alarm ledger, and the alarm's channel file (read from the old
  folder, also on node2). node1's own `/mnt/hdd2` has 3.4 TB free.
- **Database:** both boxes; automatic takeover drilled 7 Nov (36 s and 38 s, nothing lost). node2's standby
  streams, but node1 writes about 117 GB of WAL a day against a 100 GB slot limit, so node2 down for a day needs a
  full copy again.
- **Code:** node1's checkout pulls from node2's; sessions start on node2. node1 cannot take a new release while
  node2 is down.
- **Cable drop-in:** present on both boxes, static hostnames set (`support.installer network`, both "present").
- **Clock:** 62 catalogue jobs are timed in UTC (`at_utc`), written for New Zealand summer time. On 4 April 2027
  each moves an hour earlier by the local clock; 13 of them then start outside their own off-peak window and do
  nothing every night (card `jobs-timed-in-utc-for-nzdt-hours-fall-outside-them-in-nzst.md`).

## Service by box: would it run if the other box died?

| Service | node1 | node2 | If node2 dies | If node1 dies | What is missing |
| --- | --- | --- | --- | --- | --- |
| Database primary (role agent, voter) | yes | yes | yes, 38 s | yes, 36 s | WAL volume outruns the slot after about a day |
| Scheduler worker | yes | yes | unproven: likely hangs on NFS | yes | soft-fail mounts; the survivor proofs |
| Model server (27B, both cards) | yes | yes | yes | yes | none |
| Night page reader (Flash-Next) | unit only | runs nightly | unproven | yes | a survivor proof |
| Board :8420 | no | yes | **dark** | yes | unit on node1; unit names node2's address |
| Report :8440 | no | yes | **dark** | yes | unit on node1; unit names node2's address |
| Scan :8450 | no | yes | **dark** | yes | unit on node1 |
| Site preview :8430 | no | yes | **dark** | yes | unit on node1; its files on node2's disk |
| MCP tunnel (the bulk ingest) | no | yes | **dark**, 4 jobs stop | yes | node1's key admitted at the VPS (yours) |
| 5 node2-pinned jobs | no | yes | **dark** | yes | their files on node1 too |
| Document store, Papers Past, work folder | NFS | own disk | **gone; node1 hangs** | yes | a second copy on node1's disk |
| Off-site copy | no | yes | dark | yes | its staging on node1 too |
| Alarms | NFS | own disk | **silent** | yes | ledger and channel off the NFS path |
| Release of new code | from node2 | own | **none** | yes | node1 fetches from GitHub or a mirror on its own disk |

## The fix, in tranches

Each tranche has a test that fails first, the full tier before the commit, and one commit.

1. **The rule, in the installer (done today, commit below).** Every unit the repository ships is placed on both
   boxes, and every standing service enabled on both, unless `ONE_BOX` in `support/installer/__init__.py` names
   its one box and a one-sentence reason. No unit may name a box address (`10.0.0.1`, `10.0.0.2`) unless
   `ADDRESS_OWED` says what clears it; the test fails on a new one, and on an owed entry already cleared. The MCP
   tunnel's unit moves into the repository (`support/mcpsource/units/`), marked node2-only until node1's key is
   admitted. Tests: `support/installer/tests/test_both_boxes.py`.
2. **The light (done today).** `checks.boxes` (the `qv4-boxes-check` job, every 15 minutes, alarm while red)
   gains a `units` item: red when the two boxes' installed `qv4-` units differ in name, text or enabling, except a
   `ONE_BOX` unit on its own box; red too when a box gives no list. Today it would read: "on node2, not node1:
   board, checks-board, checks-heartbeat, full-tier, offsite-dump, report, scan, site-preview; enabled on node2, not
   node1: board, report, scan, site-preview". It also gains a `network` item per box (the cable drop-in present),
   which closes the cable card's last half.
3. **The clock (done today).** The scheduler takes `at_local` (New Zealand local time, `Pacific/Auckland`) beside
   `at_utc`; the 62 jobs move to it at their current summer-time hour, so nothing moves today (186 next slots
   compared before and after: none differ) and nothing moves in April. Tests
   (`support/scheduler/tests/test_clock_and_boxes.py`): any job timed in UTC fails; 21:00 local is 08:00 UTC in
   December and 09:00 UTC in June; one run across each clock change; each windowed job's own `off_peak` holds its
   start in December and in June; every pin (`boxes =`) carries its reason on its line.
4. **Place what is missing on node1 (integrator, no Arthur).** On node1: `python -m support.installer apply
   --units` from the release copy; remove the stale `qv4-offsite-dump.service` on node2. The `units` light goes
   green. The board then runs on both boxes (it keeps its state in the database, reached through `db-primary`, so
   two copies agree). `apply` also checks the model server copy: node1's old build hashes equal to the shared
   copy (measured), so nothing is rewritten.
5. **Box addresses out of the units (a fix session each on products/board and products/report).** The board
   already builds its sibling links from the request's own address in `uses.py`; the report pane and the report's
   board link do the same. `ADDRESS_OWED` empties. **Built 3 December (branch `failover-tomorrow`):** the units
   write `http://{host}:<port>`, the host the browser asked on.
6. **The survivor does not hang (Arthur's root, one script per box).** node1's NFS mounts become `soft` with a
   time limit, so a dead node2 is an error, not a hang; the worker's run log and the alarm ledger move to each
   box's own disk with a copy to the other; the alarm's channel is read from the credential folder, not the old
   folder over NFS. **Built 3 December (branch `failover-tomorrow`):**
   - Arthur's script `support/installer/root/node1-soft-mounts.sh` (apply, `--undo`, `--check`);
   - the alarm reads node1's own channel copy first and writes the box's own ledger when the shared one fails;
   - `checks.boxes` item `<box>/mounts`.

   The run log stays on the shared folder; with soft mounts a write to it fails rather than hangs. Run on
   4 December: `docs/research/failover-drill-2026-12-04.md`, R1.
7. **Files on both boxes.** The document store, Papers Past and the live state are held on both boxes' own disks
   (node1 `/mnt/hdd2`, 3.4 TB free against about 600 GB), each writer landing on its own box and a copy job (`qv4-`,
   on the queue, both directions, by hash, never deleting) bringing the other level. Then the five pinned jobs
   become unpinned, the NFS mounts retire, and the `boxes` key stays only for a stated reason. Needs a design pass
   of its own (a write on each side, ordering by hash, the off-site staging).
8. **The MCP tunnel on node1** once your key step is done: drop its `ONE_BOX` line; the test and the light hold it.
9. **The drill, both ways, on your word.** Beyond the database: stop node2's user services and worker (not the
   box) and watch node1 run the board, the tunnel, a timetabled job, a job left mid-run, and raise the alarm; then
   the same from node1. Then one real power-off of node2 to prove tranche 6. **Runbook and instrument
   (`checks/drill.py`): `docs/research/failover-drill-2026-12-04.md`, 4 December 09:30 to 15:30 (ruling 192).**

## How it stays fixed

- A new unit placed in a units folder is on both boxes by default; making it one-box needs a reason in code that a
  test reads.
- A unit with a box address in it fails the fast tier.
- Any difference between the boxes' installed services turns the boxes light red within 15 minutes and alarms.
- A new job timed by the clock is in local time; a UTC time fails the catalogue check.
- A pin (`boxes =`) without a stated reason on its line fails a test.

## What needs you

1. Admit node1's ssh key at the Hermes VPS (root), so the MCP tunnel can run on node1 too? Recommended: yes.
2. Run the root script for node1's mounts (tranche 6) when it is written; I will hand it as `ssh -t node1 sudo bash
   <path>`.
3. The drill (tranche 9): a time of your choosing.
