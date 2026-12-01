# Insolvency capture held after four nights of transport errors
kind: finding
state: closed
use-case: 6 insurance, 7 construction and phoenix; step 5.3
session: integrator
opened: 2026-11-25
closed: 2026-12-02

`qv4-insolvency-capture` stopped on a transport error four nights running:
- 21 and 22 November: DNS failure;
- 23 November: SSL EOF;
- 24 November: a dropped connection.

Each run stopped politely (it stops at a failed read) and exited 1, so its `then` load did not run. The ledger grew to 14,022 estates while the published views stayed at 19 November's build. A load queued by hand on 25 November (row 6183) published 13,991 read plus 7 unanswered.

Arthur, 25 November 2026: "hold and card". The capture is switched off in support/scheduler/jobs.toml (`enabled = false`). `qv4-insolvency-removals` still runs.

Two questions for Arthur:

1. Should a capture that stopped politely still queue its load, so what it did land is published? Today a stop is a failed run and nothing downstream runs.
2. Do four nights of transport errors from `api.business.govt.nz` count as throttling under ruling 141 (a refused host stops gathering)? That host also serves the NZBN API, so a gate hold on it would stop the companies lanes too. The hold here is on the job, not the host.

To resume: answer both questions, set `enabled` back (or remove the line), release, and enqueue `qv4-insolvency-capture`.
Blocks: nothing else; the insolvency views stay at 25 November's load until then.

30 November 2026, Arthur ("yes"), read as yes to what was recommended to Arthur: (1) a night that stops on a read with no answer, after landing something,
exits 0 so its load runs; the run is still recorded as failed; a block, a challenge or another status exits 1 as before; (2) four such nights are not
throttling. `enabled = false` removed. Closes when a night has run and its load has followed it.

2 December 2026: closed on its condition. The night of 1 December ran (rows 9530, 9531), its load followed (9546, ok 21:57); pub.insolvency_companies 9,329 rows.
