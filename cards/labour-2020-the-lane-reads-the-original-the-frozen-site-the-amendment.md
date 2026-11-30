# Labour 2020: the lane reads the original return, the frozen site shows the amendment
kind: finding
state: closed
use-case: 1
session: founding-f05585e
opened: 2026-10-18
closed: 2026-11-30

The party returns lane reads the original Labour 2020 return (document
9fbd1e618130e7afca5742099af9d6aa2a6e303419f1085385770f89c33882aa, a
scanner's OCR layer) and finds its declared total, $1,500,307.55, which
equals its own parts. The frozen site shows $1,510,627.55 for Labour 2020,
read from the AMENDED return (the old file
`Labour-Party-amended-Annual-Return-2020.pdf`), which is a scan with 12 of
14 pages as images, so this lane sets it aside until the page reader lane
exists. Two things follow, neither worked here: the page reader reads the
amendment; and the lane needs the rule that an amendment replaces the
return it amends, asserted by the Commission's own labelling and never
inferred from a file name (old lesson, 4-capture-sources.md:500). Until
then the published view carries every return it read and the page shows a
party-year with several returns as several, choosing none.

Closed 30 November 2026 (integrator; Arthur: "yes", to rechecking and closing): pub.party_return_totals holds the amendment 3da90d007a04 at 1,510,627.55, read from pixels, and the original 9fbd1e618130 carries replaced_by (read live).
