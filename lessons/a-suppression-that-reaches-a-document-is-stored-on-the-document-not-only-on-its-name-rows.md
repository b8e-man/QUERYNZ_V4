Store a suppression's reach on the document's own row, not only as flags on the name rows it withheld: a whole-text surface has no name row to read.
area: courts, suppression, hard limit 16, search, whole text, published views
paid-for-by: 2026-12-06, search track S2 (registers/courts/read.py 9: courts.documents.suppressed, pages_unread)

The courts read worked out, in memory, every file a suppression reaches
(a judgment's banner or order, a release's or transcript's banner, the
case it belongs to, the ledger) and used it only to withhold names on the
people and party rows. The search store indexes the whole text, so it
needed "is this file under a suppression" per file. Reconstructed from the
tables it missed a release whose banner reached it but whose people rows
were all judges and counsel (kept under a suppression): nothing withheld,
nothing recorded. The read now writes the reach onto every record
(`suppressed`), the view holds such a file whole, and a ledger order made
between loads moves the item's change time so the store holds it before
the next load. The same shape held for Gazette notices: the lane withholds
a name on its rows (an annulled bankruptcy, a prohibition revoked in
error), and the notice's whole text is held.
