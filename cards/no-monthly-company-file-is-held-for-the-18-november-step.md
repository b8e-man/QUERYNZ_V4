# No monthly company file is held, and no director residential address is in any old table
kind: finding
state: closed
use-case: step 4.3, "Hold the director addresses from before 18 November"
session: companies
opened: 2026-10-20
closed: 2026-12-03

Step 4.3 asks to confirm the last monthly company file before 18 November
is in the document store, on both boxes and off site. Measured 20 October
2026: no raw package is on either box (the old runbook deleted each after
loading: `data-layer/nzbn_canonical/docs/bulk-import.md`); the old loader
never read an address from `companies_director.csv`; and no table in
`nzbn_canonical` holds a director's residential address except
`bulk.director_addresses`, about a dozen rows from the NZBN API (not read
by this lane). The sealed archive of 21 August
(`var/sealed/2026-08-21T210406Z/`) holds the company address tables only.

So the lane's export (four parts, pinned in `registers/companies/capture.py`)
is what is held of the July and August files, and it carries no
residential address. Whether the package's director file has an address
column at all is not known from here: no copy survives to look at. For
whichever session takes step 4.3.

1 December 2026, Arthur pointed at his Downloads folder, and this was wrong: two packages are there. `Companies Office Bulk Data October 2026.zip` (saved 2 November;
files dated 1 October; sha256 99e9ede0dbcb5a16...) and `Companies Office Bulk Data.zip` (saved 1 December; inside, the November 2026 package, files dated 1 and 2
November; aec7dea116a57926...). Both are before 18 November. Headings read and lines counted, no row read. 19 files each with the same headings: directors 1,170,654 and
1,171,970 lines, shareholders 1,575,062 and 1,576,400, companies 1,831,255 and 1,836,011. The director file has no address column in either (name, start date,
ASIC fields), so the package never carried directors' home addresses. The shareholder file carries an address (`SH_ADDRESS_*`), which `registers/companies/capture.py`
says the package does not. The agreement in the zip (v5, 1 September 2024): research and business use; no sharing, no direct marketing; licence non-transferable;
Privacy Act. Neither package is in the document store.

1 December, corrected: the October package is already in the document store and loaded (`companies.files`, six kinds; `companies.directors` 1,170,481 rows last in
companies-2026-10), so "neither package is in the document store" above was wrong; November is not. And `SH_ADDRESS_*` is filled only for holders that are companies or
"other" in November (205,758 rows; no individual's counted), so the package carries no individual's address. Where directors' addresses are: the NZBN lookups keep each
role's address privately (`companies_private.lookup_addresses`, kind role): 162,888 from 64,677 companies, 87,458 asked before 18 November and 75,430 since, with no fall in
addresses an answer after it. `companies.history_wanted` holds 1,102,529 rows, asked at about 1,350 to 2,760 a day lately.

3 December 2026: closed on step 4.3's condition. The last monthly package before 18 November (October, loaded) and November's are both in the document store and read (`companies.files`, six kinds each). The store is node2's disk, which node1 mounts. November's package (13cc8830…) is in the off-site copy of 1 December (manifest tree qv4-docs, stamp 20261201T210009). Directors' addresses: the package never carried them; the NZBN lookups keep each role's address privately, as above.
