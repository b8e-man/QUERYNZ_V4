The boxes are fungible: no design names a primary box for files; a store lives on both boxes' own disks under one path, synced both ways, deleting nothing.
area: support/docstore, document store, disk, council, provider, receipts, scheduler, failover
paid-for-by: 2026-12-06, track M4 (council-meetings on the second disks); Arthur: "The nodes must be fungible; it is both nodes' second disk"

The first design of the council store put it on node2's /mnt/hdd with a one-way mirror to node1's /mnt/hdd1, the
gathering job pinned to node2 and the receipts trusting node2's copy. Arthur corrected it within the hour: either box
must take over, so neither may be the files' home. What held up instead: one path in the code
(`/home/user/qv4-docs-councils`, a link each box holds to its own disk; no box name, no mount change, no sudo; an
unmounted disk leaves the link dangling, so `root_for` refuses and nothing fills the disk under it); readers by sha
look in the main root then each corpus root on this box; the sync runs from either box both ways with
`rsync --ignore-existing` and never `--delete`; the check counts each side against the other with no reference
side. Three traps met on the way: a local variable named `stop` in `pull()` (the re-walk's bound) shadowed the new
`stop` guard, so a floor never fired there (rename before adding a parameter); refusing every non-main `root` that is
absent broke callers that land into a fresh scratch folder (refuse only the configured corpus roots); and the
receipt rule is per corpus: Arthur ruled council-meetings is receipted once both disks hold a document verified by
sha256 on each side, never on the off-site copy, while every other corpus keeps the off-site rule, so the verified
list is written onto both disks where the receipts job, on whichever box, reads it.
