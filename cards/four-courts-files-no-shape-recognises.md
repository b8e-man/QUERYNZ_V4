# Four courts files no shape recognises
kind: finding
state: open
use-case: 2
session: courts-2
opened: 2026-10-30

Of the 5,611 records, 5,597 are recognised by shape and 13 have no file
(the pull caught them). The remaining 4 landed files match no profile: an
Employment Court hearing schedule, a summary of a court's engagement, a
coroner's finding, and one more sheet with neither a court line, a
citation, numbered paragraphs nor a release header. Each is set aside at
`recognise` with its reason and its hash, and stays a `documents` row with
outcome "set aside". A fifth is a courtsofnz page without a case's
headings. None is a judgment; a profile for any of them waits until the
corpus holds more than one. Accept onto the limits page if the count stays
at four after the next pulls.

3 November 2026 (ruling 140, tranche 1): the Māori Land Court's and Māori Appellate Court's judgments are a shape no
profile has. Their court line is in title case ("In the Māori Appellate Court of New Zealand", which `read.COURT`, upper
case only, misses), they cite by minute book ("[2024] Māori Appellate Court MB 84", "2025 Māori Appellate Court MB 142")
and head the decision "Reserved Judgment of the Court" beside "Nohoanga" (the sitting). Measured on 8 files of the JDO
trial: 3 own rows (2 taken for counsel's submissions, 1 set aside) and 5 the MCP already held (4 set aside, 1 taken for
submissions). A profile `courts-maori-court-judgment` with those markers and a caption reading of the minute-book
citation is owed before JDO's walk reaches those courts (they come last: about 455 decisions) and before the decisions
finder's 2,650 (tranche 2).

3 November 2026, later: the profile `courts-maori-court-judgment` (version 1, in the ledger) recognises the Māori courts'
judgments by the title-case court line with the Whakataunga: judgment-date label (or Nohoanga: with a minute-book
reference) and reads their minute-book citation and date (`read.MAORI_COURT`, `read.MINUTE_BOOK`, `read.maori_citation`).
Measured on 58 files (the 50 Land Court judgments JDO lists for 2025, all the MCP's, and the 8 Appellate files of the JDO
trial): 58 recognised, 58 with a citation and a date; on 400 other courts PDFs, 391 keep their profile and 1 Land Court
judgment the MCP served moves off counsel's submissions. The Māori part of this card is closed; the four original files
stand.

3 December 2026 (the courts plan, docs/research/courts-plan-2026-12-03.md): measured 16,439 set aside as no shape, not four: 13,635 Tenancy Tribunal orders (now named as the tenancy lane's, `read.NOT_OURS_TENANCY`), hearing lists and notices named (`read.NOT_OURS_LIST`, 123 in the measured set), 491 Waitangi record files recognised by the stamp their file name carries, 4 chambers minutes as District Court judgments. Left: about 1,200 of the non-tenancy files (Health Practitioners Disciplinary Tribunal pages, coroners' files, Environment Court decisions, older Waitangi reports, READT and Weathertight citations), tranche 5 of the plan. `check.py` prints the unrecognised by host every night (`coverage.py`).

3 December 2026, later (tranche 5): of the 1,193 files then left with no shape, 189 tribunal decisions are now recognised by their own words, 116 by odd citations, 42 early ERA determinations, 4 ERA with a registry, 6 old Employment Court judgments, 9 older Waitangi reports, 2 Tribunal papers, 4 media statements; 98 Waitangi newsletters, calendars and research volumes named. Left: 536 Health Practitioners Disciplinary Tribunal charge pages (a profile of their own, next) and about 720 files that are mostly no decision.
