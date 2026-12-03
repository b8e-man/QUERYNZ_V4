A board link that opens a row is `/?q=<name>&d=<view:key>` (panes.dossier_href); `/?open=` on the search page is ignored, so a link built from a brief's wording lands on an empty search.
area: board, links, panoptic
paid-for-by: 2026-12-04, Panoptic tranche 1 (the shell)

The Panoptic brief and its contract (panoptic/domain.py, `Name.ref`) said a name
opens as `/?open=<ref>`. The server reads `open` only on /graph.json; the page
that opens a row's dossier reads `d`. The shell builds every name's link through
`panoptic.name_href`, which calls `panes.dossier_href`, so the board's own form is
the one place the address is made. Read the route in server.py before writing a
link a brief names.
