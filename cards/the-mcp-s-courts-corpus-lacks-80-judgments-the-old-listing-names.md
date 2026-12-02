# The MCP's courts corpus lacks 80 judgments the old listing names
kind: finding
state: open
use-case: 2
session: courts-2
opened: 2026-10-30

Of the old estate's 151 courtsofnz judgments (148 held by hash, 3 gone),
80 are pointed at by no record of the MCP's courts corpus, by hash or by
url: NZCA 37, NZHC 43, all of 2025 and 2026; 78 held, 2 gone. Under ruling
127 the corpus is the lane's one source, so each is a line in the catch log
(`courts.set_aside`, stage `listing`), never a row. The line names the
citation and the hash. The first live load counts them (`old_listing_gap`
in the load's counts); report the list to the corpus's provider, and
drop the card when the corpus carries them or the provider says why not.
Nothing is fetched to fill the gap.

30 November 2026: 79 today (NZCA 36, NZHC 43); the citations went to the provider, section `courts-judgments` of
estate-small-gaps@2026-11-30.

3 December 2026: the provider answered (1 December): 77 of the 79 are held in the courts collection at its own addresses (same documents); [2025] NZHC 3892 and 3958 are held nowhere, the court's asset tree having moved, and are resolved to the court's current addresses and collected by 5 December. Closes when our pull holds all 79, matched by document, not address.
