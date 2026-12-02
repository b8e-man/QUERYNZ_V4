# The old loader folded 1.3% of shareholdings and lost the file's own role numbers
kind: finding
state: open
use-case: companies lane; links (4.2, 4.3)
session: companies
opened: 2026-10-20

The monthly CSVs were deleted after loading, so the lane reads the old
tables. The old loader keyed a director on company, names and start, and a
shareholder on company, holder, shares and status, and folded equal lines
into one: by its own run counts 168 (July) and 172 (August) director lines
and 20,725 and 20,688 shareholder lines (1.3%: the same holder with two
allocations of the same size). It read no allocation number, no
shareholder address and none of the ASIC director fields. Each fold is one
counted catch-log line; the lines cannot be recovered from its tables.

So, for the test pairs of step 4.3 ("the same role carried from one monthly
file to the next under the source's own role identifier"), the lane's key
is filed content, not a source identifier: the file gives none for a role.

To close: a reader for the package's own CSVs (`companies_director.csv`,
`companies_shareholder.csv`) for whenever a package is held as a file,
keeping every line and the allocation number; until then accepted as a
known limit of the export.

3 December 2026 (commit 5cb8f016): the package reader kept the old key and folded the same way (20,578 October lines,
20,533 November). read 4 keeps a second allocation of the same holder, shares and status as a row of its own, the
allocation in its key; the plain key stays with the allocation that sorts first, so no live key moves (measured: 0 of
1,630,346 live keys lost, 20,646 rows added). July and August's 41,413 folded lines stay unrecoverable (the export's
limit, on the pane). Closes with the shareholders card when the load is published.
