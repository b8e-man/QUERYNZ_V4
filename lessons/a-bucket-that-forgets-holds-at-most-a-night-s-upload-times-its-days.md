A bucket that removes an object N days after its last sending holds alive at most one night's upload (in link-hours, not a byte budget) times the days a re-send may wait, so measure the link before promising a size.
area: off-site copy, backups, pacing, council store
paid-for-by: 2026-12-06, the council store joins the off-site copy (Arthur: "I still want the council documents backed up")

The brief set a cap of 60 GB of council bytes a night. The link, measured from
the copy's own runs, moves 3.7 to 4 MB/s on a re-send (the old push's 10.7 GB
took 48 minutes; 4 December's 5.1 GB re-send and manifest took 22), with
bursts near 10 MB/s: 60 GB is 4.2 to 4.5 hours, the whole 4.5-hour deadline
on its own. What the window really leaves the council tree is about 2 hours a
weeknight and 1 on Sunday, 13 to 29 GB at the slow rate. Every object must be
sent again before the bucket's 45 days, so the store the copy can keep alive
is that nightly figure times the days a re-send may wait (35 to 40): about 1
TB, not the 2.2 TB the backfill will bring. Past that, each night goes on
re-sending the oldest objects and new files wait for ever. The pacing code
keeps the deadline and the bucket's copy whole either way; the size it can
hold is set by the link and the window, and the record says so (`left`).

A second trap on the same road: an object made again from the source files is
never the same sealed bytes, because gpg salts every sealing. Check what was
made again by the sha256 of its plain bytes, recorded the first time, and
send it only if that matches.
