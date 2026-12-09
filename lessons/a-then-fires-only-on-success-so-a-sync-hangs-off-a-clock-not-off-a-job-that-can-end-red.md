A `then` fires only when its job ends ok, so a job that must run whatever the night brought (a store sync, a cleanup) hangs off a clock, not off a job that can end red.
area: support/scheduler, jobs.toml, then, qv4-council-store-sync, qv4-council-meetings-pull
paid-for-by: 2026-12-10; node1's copy of the council store three nights behind, qv4-council-minutes-load failing there

**What happened.** qv4-council-store-sync was the `then` of qv4-council-meetings-pull. The pull landed its documents
each night (780 on 9 December) but ended red on the provider's drift line from 7 December, so the sync never ran, the
store was whole on node2 only, and the council minutes load failed on node1 on a document only node2 held. The
registry refuses a `then` target with its own clock, so the sync now runs at 06:40 on its own and the pull names no
`then`.

**Also met the same day.** An unlogged table is emptied by a crash (the lesson
a-table-the-next-run-makes-again-is-unlogged-and-a-table-it-is-copied-into-stays-logged): qv4-links-empty queued the
links build at once, but links.news_* had no such path, so qv4-links-news is now a `then` of qv4-links-build. Every
unlogged table needs a job that makes it again after a crash, not only after a load.
