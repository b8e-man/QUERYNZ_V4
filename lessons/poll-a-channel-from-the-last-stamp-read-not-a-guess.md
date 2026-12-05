Poll the provider's channel from the stamp of the last message read, never from a guessed time: a window that starts late hides the answer you are waiting for.
area: provider channel asks_get, support/mcpsource receipts, after_seq
paid-for-by: 2026-12-06, integrator; the provider had to send a pointer ("your reader appears to have last polled before 05:49 UTC")

The after_seq "live" notice and the per-corpus numbers table arrived at 05:49 UTC on 5 December. The integrator
polled asks_get since 08:00 UTC, saw nothing, and told Arthur the fix was not live; receipts stayed in dry run
half a day longer. Also: the confirmation was not the last step. The pull still resumed by place, so the switch-on
needed the pull moved to after_seq first (pull_by_seq, started from the seq at the last cursor place).
