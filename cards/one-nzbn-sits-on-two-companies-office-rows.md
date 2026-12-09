# One NZBN sits on two Companies Office rows
kind: finding
state: open
use-case: -
session: integrator-365efcb
opened: 2026-12-03

NZBN 9429042832263 is on two Companies Office rows, a society and a trust board. The links check's line 2 (one NZBN, one Companies Office or societies body) is red on it before and after rulings 197 and 199. Found by the charity split's staging build (links/measurements.md §13b).

What closes it: read both rows in pub.companies and the register's answer for the NZBN; either the register holds the number twice (a register fault: record it and let the check name it as known) or our load gives one entity two rows (a load fault: fix it).

10 December 2026, read: neither a register fault nor a duplicate load. Both rows are number 457227, registered 1989-12-05: `companies/9429042832263/2` is the charitable trust board row from the old estate's tables, last seen `companies-2026-08`, not in the latest file; `companies/9429042832263` is the same body as an incorporated society, re-registered under the 2022 Act on 13 August 2026, in the latest file. Re-registration moved it from one part of the monthly package to another. It is the only such pair in pub.companies. What closes it: the links lane's bodies take one company number across the package's parts as one body (links/check.py's `twice` then reads 0), not a change to the companies lane.
