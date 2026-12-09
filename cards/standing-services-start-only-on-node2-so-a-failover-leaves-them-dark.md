# Standing services start only on node2, so a failover leaves them dark
kind: finding
state: open
use-case: all
session: integrator-40ea495e
opened: 2026-11-14

The takeover moves the database to the surviving box, but the services that run all the time are per-box
units installed on node2 alone: the board (`qv4-board`, :8420), the report server, the scan service, the site
preview, the MCP tunnel (`qv4-mcp-tunnel`) and node2's model server. If node2 dies, node1 holds the primary
and starts none of them. This is item 2.13 of docs/research/takeover-plan-2026-11-06.md ("a survivor starts
none of them"), still unbuilt.

Found on 14 November 2026 from the nightly full tier: it runs on node1, where nothing serves the board, so
`products/board/tests/test_retired_templates.py::test_live_board_opens_on_the_diagnostic_template` and the
board's real-data tests fail there. node2's firewall zone for the cable (`querynz-lan`) admits only ssh and
nfs, so node1 cannot reach node2's board either.

Owner: support/scheduler (2.13). Next, one service at a time, the board first:
- run each as a scheduler job with `wanted = 1`, placed on whichever box is alive and taken over by the other
  when its worker goes silent; the per-box unit retired at the switch;
- each proven by stopping it on node2 and watching node1 start it, then back;
- the nightly tests find the board where it runs (or the full tier runs on the box that holds it);
- whether the cable's firewall zone opens the board's port to the other box is Arthur's call (admin rights).

## 3 December 2026: both boxes, not a moved job (failover item)

Arthur, 3 December: "Each node is supposed to be able to take over from the other." The board, report, scan and
site preview read the database through `db-primary` and keep no state of their own on disk, so the fix is simpler than
the `wanted = 1` job above: run them on both boxes all the time, and nothing has to start when a box dies. Done on the
branch: the installer places and enables every shipped unit on both boxes unless `ONE_BOX` states why
(`support/installer`, tests `test_both_boxes.py`); the MCP tunnel's unit is in the repository, node2 only until
node1's key is admitted at the VPS; `checks.boxes` has a `units` item, red while the boxes differ (today: board,
report, scan, site preview, three checks services and a stale off-site dump unit on node2 only). Left: the integrator
runs `python -m support.installer apply --units` on node1; the board and report take their sibling addresses from the
request (`ADDRESS_OWED`); node1's NFS mounts stop hanging on a dead node2; the stores on both disks (plan tranches
4 to 9).

10 December 2026 (power cut, Arthur: "this was a minor outage. we need to be able to recover without turning it into a
major event"; "card these"). Both boxes and the voter's machine lost power at 07:58. The role agents waited for the
voter, as designed (voter.md: no role on one vote); node1 took the role back at 08:24 once the voter answered, then
replayed its change log until 08:49 (board 500 from 07:59 to 08:49). node2 rejoined on its own (REJOIN every 120 s).
Two items carded here:
1. **A battery (UPS) on both boxes and the voter's machine,** with the boxes shutting down cleanly on its signal, so a
   power cut leaves nothing to replay. Arthur buys and places it; the shutdown hook (NUT or the vendor's agent) is ours.
2. **The voter comes back by itself after power returns.** It is a user unit on Arthur's machine (192.168.68.57,
   port 8741); after the cut it answered only once that machine was back and logged in. Wanted: the machine powers
   on after a power loss (its firmware setting) and the voter runs without a login (`loginctl enable-linger`), or the
   voter moves to a small always-on device. Measured done: a cold start of all three answers within 5 minutes with
   nobody at a keyboard.
Done the same day: checkpoints every 15 min, 4 GB cap, lz4 change-log compression on both boxes (workplan R5), so a
crash replays minutes of change log, not hours; a failed rejoin's log line says it retries (df9ad3a6).
