# One NZBN sits on two Companies Office rows
kind: finding
state: open
use-case: -
session: integrator-365efcb
opened: 2026-12-03

NZBN 9429042832263 is on two Companies Office rows, a society and a trust board. The links check's line 2 (one NZBN, one Companies Office or societies body) is red on it before and after rulings 197 and 199. Found by the charity split's staging build (links/measurements.md §13b).

What closes it: read both rows in pub.companies and the register's answer for the NZBN; either the register holds the number twice (a register fault: record it and let the check name it as known) or our load gives one entity two rows (a load fault: fix it).
