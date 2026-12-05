A count the service stated at a pull's start cannot judge a pull that ran for nights: hold the rows landed to the count at both ends, or allow for the pull's length, or the load goes red on growth and throws its staging away every night.
area: registers/linz (load, check, capture), WAL, staging, any lane that checks a paged pull against WFS numberMatched
paid-for-by: 2026-12-06, workplan R1: qv4-linz-load red every night 1-5 December 2026, about 120 GB of change log a night written and discarded

**What happened.** `lol_title_memorial_text` (49.6 million rows) was paged from 21 November to 2 December. The service
said 49,596,236 at the start; 49,657,579 rows were landed, no id twice: the register grew 0.12% under the pull. The check
allowed 0.1% of the count at the start, so from the first load that saw the finished pull (1 December) every load was
red with that one line in the worker's journal (`linz: RED, nothing published: ...`; the run ledger says only `exit 1`).
A red load publishes nothing, so the next night re-staged everything again: the staging was logged, about 120 GB a night
of change log the standby replays for nothing, and the published pull never moved, so the same sources stayed "new".

**The rule.** For a paged pull, record the count again as it finishes (`linz.pulls.stated_end`) and check the rows
landed within the tolerance of either end; for a pull without it, allow the tolerance a day of its length above the
start, never below. A staging that the next load rebuilds is UNLOGGED. Stage a source only on a new pull, and publish a
big private table by its differences, not by moving a freshly written copy in. To find why a scheduler job failed, read
the worker's journal (`journalctl --user -u qv4-worker@<box>`, the job's pid), not only job-runs.jsonl.
