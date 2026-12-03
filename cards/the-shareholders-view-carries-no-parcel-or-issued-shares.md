# The shareholders view carries no parcel, no issued shares and no allocation date
kind: finding
state: open
use-case: companies (4.1); 13 beneficial ownership and AML; 3 banking
session: ownership-1
opened: 2026-10-21

pub.shareholders gives one row per holder with `shares`, but no allocation
(parcel) identifier, no count of the company's issued shares and no date the
holding began: `allocation_status` is "active" on all 1,581,955 rows, and
the rows are dated only by the monthly files they were seen in. A parcel
held jointly is filed once per holder with the parcel's count, so summing
the rows double-counts: SAILPLANE SERVICES 2005 LIMITED
(`companies/9429034838242`) shows a trustee company and two people on 200
shares and the two people again on 300. The old chain page divided each
row by the rows' sum and so overstated joint holders. A compliance check
needs each holder's fraction (the 25% line) and the date it was acquired.
For the companies lane: publish the allocation identifier and the issued
shares from the bulk file where it carries them, and say in the pane if it
does not. The ownership template states the shares filed for each holding
and computes no fraction until then.

3 December 2026 (companies plan, docs/research/companies-plan-2026-12-03.md, commit 5cb8f016): the package's
shareholder file carries PARCEL_IDENTIFIER, ASSIGNMENT_IDENTIFIER, START_DATE and SH_EXTENSIVE_SHAREHOLDING_YN, which
read 3 dropped. read 4 keeps them (`pub.shareholders` parcel, assignment, started_on, extensive_shareholding) and
`pub.company_share_allocations` gives issued shares, each allocation once. Measured in memory from the stored
packages: 1,576,400 of 1,576,400 November holdings carry their allocation; issued shares equal the interface's
numberOfShares for 1,979 of 1,992 sampled companies (12 of the other 13 extensive). Closes when the load is
published and `check.holdings_failed` passes on the live tables.
