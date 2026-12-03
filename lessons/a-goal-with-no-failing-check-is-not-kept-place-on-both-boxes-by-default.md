A goal nothing checks is broken by every new service: place units on both boxes by default, make a one-box unit state its reason where a test reads it, and keep a light red while the boxes differ.
area: installer, units, standing services, node1, node2, failover, takeover, checks.boxes, jobs.toml boxes
paid-for-by: 2026-12-03, Arthur: "a recurring failure to execute ... reiterated 5 or 10 times"; node2 held 15 qv4- units, node1 6; the board, report, scan, site preview and MCP tunnel on node2 only

The goal (either box takes over) was set at least nine times between August and November (old rulings 130 and
348, plan ruling 31, step 2, track A, ruling 145, the 6 November takeover plan) and the database half was
drilled, so the whole was taken as done. Nothing failed when a service went on one box: the installer places
what it is run on, it was run on node2, and no check compared the boxes. In the old estate the same shape was
"node1 carries 21 unit files, node2 carries 111" (25 September). A card holding the two-box proofs was closed with
the proofs unrun. The fix is mechanical: `support/installer` ONE_BOX and ADDRESS_OWED with their tests, and the
`units` item of `checks.boxes`. A timetable is the same class of fault: `at_utc` written for summer time works
until April; the catalogue's clock is `at_local`, and a UTC time fails the fast tier.
