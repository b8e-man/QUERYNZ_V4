# The Companies Office's published statistics (position, hard limit 9)

hosts: www.companiesoffice.govt.nz

Class: aggregate counts the Companies Office (Ministry of Business, Innovation and Employment) publishes about its own register: the
monthly and yearly company statistics since 2001 (two CSV files linked from the "latest company statistics" page). Not the registers:
the register hosts are covered by their own positions, and only this one host is named, because the fetch gate matches a host's parents.
Surveyed 30 November 2026: the site's copyright page, the statistics page and the robots file read once each, no challenge met. The CSV
files themselves were not fetched.

1. **Is the page open?** Yes. The statistics page and the copyright page answer without a login or a challenge; the page does not ask for
   a login for the files.
2. **Is storing it lawful copying?** The site's copyright page: unless otherwise indicated its copyright material is Crown copyright
   owned by MBIE and "licensed for re-use under a Creative Commons Attribution 4.0 International licence", free to copy, distribute and
   adapt "as long as you attribute it to MBIE". Excluded: logos, images, third-party material, and "the public notices and contents of
   the registers". The statistics are none of these. (The statistics page prints "4.0 Internal License"; the copyright page says
   International.)
3. **What terms did we accept?** None; no account is used.
4. **What does privacy law, or the register's statute, limit?** Nothing: the files are counts with no person and no company in them.

How it is used: an outside check on the companies lane (`registers/companies/check.py`), which reads its figures from a file held by hash
instead of figures pinned on 20 October 2026. Attribution: MBIE, on any surface that shows a figure. The stated crawl delay is 5 seconds.
The provider fetches it (the 5 November 2026 split).

Floor: 5 s between requests, one at a time, off-peak.
