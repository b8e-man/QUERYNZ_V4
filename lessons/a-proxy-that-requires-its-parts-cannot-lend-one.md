A proxy unit that `Requires=` its per-card servers cannot lend one card: stopping that card stops the proxy, so it must start its cards from a list instead.
area: scheduler, cards, units, standing, planner, embedding
paid-for-by: 7 December 2026, Arthur: "run it on one gpu" (the embedding pass, qv4-search-embed, while every card stood qwen38-27b)

`qv4-radiance` (the fanout on :8060) had `Requires=qv4-radiance-card@0.service qv4-radiance-card@1.service`. Requires
propagates an explicit stop: `systemctl stop qv4-radiance-card@1` would have taken the proxy, and card 0's server with
the news reader on it, down with it; and any restart of the proxy (night window, watchdog, shift) would have started
card 1's server again on top of whatever the planner had loaded there (hard limit 25). Requires= cannot be reset in a
drop-in either, so it had to leave the shipped unit. The fix: the unit starts `$QV4_STANDING_CARDS` in ExecStartPre
(both by default; `%S/qv4/qv4-radiance-cards.env` written by the card manager narrows it), the card units stay
`PartOf=` (stop and restart still reach them; a restart reaches only the active ones), and the fanout already passes
over a server that refuses. The card count is a scheduled configuration (`[[standing.cards]]` in jobs.toml), acted on
by `cards_tick` with a drain first and a swap-ledger line for each stop, unload and load; the freed card is left
unreserved so the planner's own rules place the bulk profile there. Also: a standing view's streams must follow the
cards that hold its server (16 on two, 8 on one), or the reader keeps 16 requests queued on one card's 8 slots.
