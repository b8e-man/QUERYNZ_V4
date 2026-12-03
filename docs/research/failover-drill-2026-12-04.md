# The two-way drill, Friday 4 December 2026

Ruling 192 (Arthur, 3 December): yes to the tunnel key, the root script and the drill, "let's schedule for
tomorrow". The plan this follows is `docs/research/failover-plan-2026-12-03.md` (tranches 6, 8, 9).

Words: **I** means the integrator session. **Survivor** means the box left running while the other is taken
out. **The probe** is `python -m checks.drill`, run on the survivor from its release copy; it writes a line every
10 seconds to the survivor's own disk (`~/.local/state/qv4/drill/`), so it keeps a record even when the other box
is gone.

## Why these hours

| What | When (NZDT) | Box |
| --- | --- | --- |
| The frozen site's daily release (`ftm-release`) | 06:17 | node2 |
| Night reading (Flash-Next) and the night captures | 21:00 to 06:00 | both; Flash-Next node2 |
| Clock jobs (`at_local`) | none between 09:00 and 21:00 | - |
| The MCP pull (every 6 h) | 07:00, 13:00, 19:00 | either |
| Every 15 min: `qv4-boxes-check`, `qv4-standby-check` | all day | either: the clock proof |

The drill runs 09:30 to 15:30, clear of all of these except the 13:00 pull. The pull runs on whichever box
holds the tunnel. Once node1 holds the tunnel too (step R2), the pull is part of the proof.

## Before: the merge (me, 08:30 to 09:15)

- Merge branch `failover-tomorrow`. Run the release on node2, then on node1. The worker code did not change, but
  read the release's result anyway.
- Then on each box, in `/home/user/querynzv4-release`:
  - `.venv/bin/python -m support.installer apply --units` places the board and report units, which now use
    `{host}`.
  - Then `systemctl --user restart qv4-board qv4-report`.
- `.venv/bin/python -m checks.boxes`. Expect `units`, `network` and `release` green. Expect `node1/mounts` red,
  because R1 has not run yet.
- `.venv/bin/python -m checks.drill probe` on both boxes. Expect every item true on both. The tunnel is false on
  node1 until R2.

## R1. node1's mounts made soft (09:30; Arthur, with me)

1. Me, on node1: stop what holds node2's disk.
   `systemctl --user stop qv4-worker@node1 qv4-board qv4-report qv4-scan qv4-site-preview`
   Do it when no job is running on node1. `KillMode=mixed` stops a running job's child.
2. Arthur, in his own terminal, any directory on node2:
   `ssh -t node1 sudo bash /home/user/querynzv4-release/support/installer/root/node1-soft-mounts.sh`
   - It prints each mount it unmounted, then a check. Every line should read `soft`, plus "alarm channel: node1's
     own copy present".
   - A line `BUSY` means something still holds that mount. I find it with `ssh node1 fuser -vm <path>`, stop it,
     and Arthur runs the same line again.
3. Me, on node1: `systemctl --user start qv4-worker@node1 qv4-board qv4-report qv4-scan qv4-site-preview`. Then:
   - `bash /home/user/querynzv4-release/support/installer/root/node1-soft-mounts.sh --check` should exit 0;
   - `checks.boxes` should show `node1/mounts` green.
- Undo, if anything misbehaves: Arthur runs the same line with `--undo` on the end. It puts back
  `/etc/fstab.qv4-before-soft-mounts` and remounts.

## R2. node1's key admitted at the provider's server (10:00; Arthur, then me)

Arthur, in his own terminal on node2 (node2 already reaches the server as root):

1. Give node1 the server's host key, the one node2 already trusts:
   `ssh-keygen -F 72.60.197.37 | grep -v '^#' | ssh node1 'cat >> ~/.ssh/known_hosts'`
2. Admit node1's public key (the `.pub` file only; nothing secret leaves node1):
   `ssh node1 cat .ssh/id_ed25519.pub | ssh root@72.60.197.37 'cat >> /root/.ssh/authorized_keys'`
3. Proof: `ssh node1 ssh -o BatchMode=yes root@72.60.197.37 true && echo node1 admitted`

Then me:

- Merge branch `failover-tunnel-node1`. It is one commit: it removes the tunnel's `ONE_BOX` line, so the
  installer places the unit on node1 too and the `units` light expects it on both. Release on both boxes.
- On node1, in the release copy: `.venv/bin/python -m support.installer apply --units --only qv4-mcp-tunnel.service`.
  It places and enables the same unit text node2 runs.
- Check: `ssh node1 ss -ltn | grep 8646`, and `checks.drill probe` on node1 shows the tunnel true. `checks.boxes`
  `units` stays green.
- Undo: `systemctl --user disable --now qv4-mcp-tunnel` on node1, and revert the commit.

## D1. node2's services out; node1 survives (10:30 to 11:15; me alone)

Nothing is powered off. Only node2's `qv4-` user services stop. The database, the old estate's jobs and the
sessions on node2 are untouched.

1. On node1, start the probe:
   `systemd-run --user --unit qv4-drill-d1 --working-directory=/home/user/querynzv4-release /home/user/querynzv4-release/.venv/bin/python -m checks.drill watch --minutes 45`
   Read it with `journalctl --user -u qv4-drill-d1 -f`.
2. Queue a pieced rehearsal row (`qv4-rehearsal-pieces`). Wait until node2's worker holds it.
3. On node2: `systemctl --user stop qv4-worker@node2 qv4-board qv4-report qv4-scan qv4-site-preview qv4-mcp-tunnel qv4-radiance`
4. Measure, from the probe file and the scheduler's tables:

| Must hold | Measured by | Pass |
| --- | --- | --- |
| node1's board, report, scan, site preview, model and tunnel keep answering | probe items | no red reading |
| node1 marks node2's worker silent and sends the alarm | `other_worker_state`; the alarm ledger line; Arthur's phone | silent within 6 min (300 s threshold); one alarm |
| a 15-minute clock job runs on node1 | `clock.box` | `node1` at the next quarter hour |
| the row left mid-run is finished by node1 | `scheduler.pieces` of the row: `worker` | node1 takes the rest within 2 min of the lease (90 s) |
| the day reading goes on | `scheduler.runs` for the news read | rows started on node1 |

5. Restore, on node2: `systemctl --user start qv4-radiance qv4-mcp-tunnel qv4-board qv4-report qv4-scan qv4-site-preview qv4-worker@node2`.
   Check that `checks.boxes` is green and that node2's worker is `up` again.

## D2. node1's services out; node2 survives (11:30 to 12:15; me alone)

The same as D1 with the boxes swapped. The probe runs on node2 as `qv4-drill-d2`. The stop list on node1 is the
same. The tunnel is on node1 after R2, so it is stopped too. node1 holds the database primary, and its database is
not touched.

## D3. node1 powered off; node2 takes the database (13:30 to 14:15; Arthur)

This tests the database takeover again (drilled 7 November, 36 s) together with the services.

1. Me: start the probe on node2 as `qv4-drill-d3`.
2. Arthur: `ssh -t node1 sudo systemctl poweroff`
3. Measure on node2:
   - `database_primary` turns true. Pass: within 60 s.
   - Every node2 item stays green, except while the takeover moves the database.
   - node1's worker goes silent and the alarm arrives.
4. Arthur powers node1 on. Pass: node1 rejoins as standby by itself (`qv4-rejoin`), and `checks.boxes` is green
   within 15 minutes. node1 is down for less than a day, so its replication slot holds.

## D4. node2 powered off; node1 survives (14:30 to 15:30; Arthur, on his word at the time)

- This stops the sessions, including mine, and the old estate's jobs on node2 until node2 is back. The frozen
  site's release is not due until 06:17. The probe on node1 is the only record.
- node2 holds the standby, not the primary, so the database stays on node1.
- This is the only step that tests R1: node1's readers of node2's disk should fail within about a minute and a
  half, not hang.

1. Me, before 14:30: start the probe on node1 as `qv4-drill-d4 ... watch --minutes 60`. It runs on node1 and writes
   to node1's disk.
2. Arthur, from node1's desktop or another machine (not node2):
   `ssh -t node2 sudo systemctl poweroff`. Wait 20 minutes. Power node2 on.
3. Measure, after node2 is back (me):

| Must hold | Measured by | Pass |
| --- | --- | --- |
| node1's board, report, scan, model and tunnel keep answering | probe file | no red, except the site preview (its files are on node2's disk) |
| node1's worker keeps beating and a 15-minute job runs there | `worker`, `clock.box` | green, `node1` |
| node1 does not hang on node2's disk | the probe's `stuck`: the user's processes waiting on a disk (state D); the worker's journal | 0 after 2 min; errors, not a hang |
| the alarm for node2 arrives | Arthur's phone; node1's `~/.local/state/qv4/alarms.jsonl` | one alarm, sent through node1's own channel copy |

4. Restore: node2 comes back as standby. Its WAL gap is about 30 minutes, inside the slot. Check `checks.boxes`
   and `qv4-standby-check`.

## After (me)

- `python -m checks.drill summary <file>` for each phase.
- One table per phase into this file under "Results", with the pass or fail of each line.
- A card for each fail. Amend `cards/standing-services-start-only-on-node2-so-a-failover-leaves-them-dark.md` with
  what passed.

## What Arthur does, in all

| When | Where | What |
| --- | --- | --- |
| 09:30 | his terminal on node2 | `ssh -t node1 sudo bash /home/user/querynzv4-release/support/installer/root/node1-soft-mounts.sh` |
| 10:00 | his terminal on node2 | the three lines of R2 |
| 13:30 | his terminal | `ssh -t node1 sudo systemctl poweroff`, then power node1 on when I say |
| 14:30 | node1's desktop or another machine | `ssh -t node2 sudo systemctl poweroff`, wait 20 minutes, power node2 on |

Everything else is mine (ruling 348).
