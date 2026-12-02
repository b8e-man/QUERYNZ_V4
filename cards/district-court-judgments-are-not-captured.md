# The District Court's judgments are not captured
kind: finding
state: open
use-case: 2
session: courts-1
opened: 2026-10-21

The old estate holds no District Court judgment, and its judgment listing on
districtcourts.govt.nz has not been looked at: the fetch gate refuses the
host until the position (`court-judgments.md`, written by courts-1, covering
it) is on file, and this session fetched nothing around it. Once it is: read
the listing page and its paging through the gate (recon before a scraper;
look for a feed or an index first), write `courts-nzdc-judgment` from the
first documents held, and add the host to `capture.py`. Judicial Decisions
Online stays out (the Ministry letter is Arthur's).

3 November 2026 (ruling 140): the District Court's judgments are published in Judicial Decisions Online (2,015 by its
listing, against 321 the MCP holds), and the estate's own capture of JDO (`registers/courts/own.py`, job
`qv4-courts-jdo-capture`, nightly from 22:00) walks it third, after the High Court and the Court of Appeal. The card
closes when the walk has finished the District Court's years and the load has read them with `courts-nzdc-judgment`.

30 November 2026: not asked of the provider; 1,933 documents carry the NZDC profile. Whether the walk has finished
is not measured here.

3 December 2026, measured: not finished. The estate's own walk stopped on 8 November (the crawl moved to the provider on 10 November); `courts.own_cursor` holds the High Court (35 of 37 years done), the Court of Appeal (3 years, none done) and nothing of the District Court. The provider's copy of the walk (`estate-courts-jdo`) holds 294 documents. 1,933 documents carry the NZDC profile, from the MCP's courts corpus. Next: ask the provider whether its walk will take the District Court's years (wave 3 of the card plan).
Asked: estate-three-gaps@2026-12-03, section `district-court-years`.

3 December 2026, later (the courts plan): `estate-courts-jdo` now holds 25,287 documents; the lane holds 1,746 District Court citations against 5,029 in the provider's comparison index. The District Court numbers every decision and publishes a selection, so its test is the source's listing, asked in the draft estate-courts-standing@2026-12-03 (section `courts-standing`, listings landed beside the documents); estate-three-gaps@2026-12-03 has no reply yet.
