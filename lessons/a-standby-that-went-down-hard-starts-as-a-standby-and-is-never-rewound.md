A standby that went down hard starts as a standby again and is never rewound: pg_rewind's crash recovery runs it as a primary, writes a checkpoint at the end of its torn change log where the primary's log holds other records, and streaming then erases it.
area: support/takeover, rejoin.sh, pg_rewind, standby, power cut
paid-for-by: 2026-12-10, the power cut at 07:58; node2 could not start again and needed a full copy of 879 GB

**What happened.** Both boxes lost power. node1 came back as primary; node2, a streaming standby, had a torn last
change-log segment (`record with incorrect prev-link` at 2004/C3825D48). `rejoin.sh` removed standby.signal so that
pg_rewind's single-user crash recovery would run; that recovery ended at the torn record and wrote an end-of-recovery
checkpoint at 2004/C3825DC0, inside WAL node1 had already sent (the slot stood at 2004/C3900000). Same timeline, so
pg_rewind said "no rewind required"; the standby streamed node1's real records over that segment, and every start
after PANICked: "could not locate a valid checkpoint record at 2004/C3825DC0".

**The rule.** A box whose cluster state is "in archive recovery" or "shut down in recovery" with standby.signal kept
was a standby: write its connection settings and start it; streaming carries it on. Only a former primary is rewound.
A failed rejoin of a former standby says a full copy is needed; it never rewinds.
