# Grants: the plan to collect every published grant, and what the estate reads

3 December 2026. Arthur: "Make a plan to capture these for the mcp and pass it to the mcp." "These" are the three
grants cards: `the-lottery-records-before-2024-and-the-other-lottery-funds`, `the-societies-own-grants-lists-by-class`,
`regional-and-tertiary-funding-not-read`. The MCP is the document provider: it does every crawl and download since
the split of 5 November 2026; the estate reads what it lands.

Words: a **funder** is anyone who gives grants out. A **record of grants** is the page a Lottery committee publishes
after each funding round. **Class 4** is gaming-machine (pokie) money, given out by **societies** (trusts that run the
machines). A **profile** is the estate's written description of one document layout; a **reader** is the code that
reads that layout into rows. A **light** is a green, red or grey mark on the board.

## What we hold (measured 3 December 2026)

| Funder | Rows read | Years | Note |
| --- | --- | --- | --- |
| The Department's national class 4 file | 178,729 | 2021 to 2025 | every society; complete for those years |
| Societies' own lists (7 of 31 societies) | 26,143 | February 2017 to October 2026 | Air Rescue, Pelorus, Milestone, AGT, Trust Aoraki, New Horizon, We Care |
| Lottery committees | 205 (2 of 7 committees) | 2026/27 only | rose to 1,019, all 7, once tranche 1 is released |
| The Department's two funds | 130 | 2023 to 2025/26 | rises to 162 with the 2023 Capability Fund pages |
| Kānoa, TEC, every other Crown or regional funder | 0 | | never collected |

What the provider holds (`estate-grants`, 758 records): Community Matters' current pages only. Its reply of 14
November promised "the full series, every committee and year"; the series it landed is one year, because the site
keeps only the current year. The older years exist only in the Internet Archive, the data catalogue and the
Lottery annual reports. Seven Aotearoa Gaming Trust yearly zip files and three Trust Aoraki 2026 files our walk
found are not in its copy.

## What was wrong in the estate (fixed in tranche 1)

1. **33 Lottery grants dropped.** The 2026/27 records mark three-year grants with two asterisks (`$90,000**`); the
   reader knew one. Fixed: each count of asterisks is read with its own footnote.
2. **Five Lottery records landed but never read.** The provider landed them after 25 November; our walk re-reads the
   index page only every 30 days, so it had not seen them. Fixed: the walk takes every record address the provider's
   copy holds, and re-reads the copy weekly (it costs no request to anyone).
3. **Two layouts unknown.** The Canterbury record is headed only "2026/27 Canterbury, Kaikōura and Chatham Islands
   Committee" and prints the asterisks on the name; the 2023 Capability Fund pages carry a Purpose column. Profiles
   `lottery-record-of-grants-page` and `community-matters-fund-record-of-grants` are now version 2 and read both.

Proof: re-read from the store, the seven 2026/27 records give 1,019 grants, $85,977,374 (was 205); one row left
aside on each of three pages, among them "$16,.000*", a publisher's slip not guessed.

## The collection (one provider ask, not sent: the integrator sends it)

`estate-grants-makers@2026-12-03`, ten sections, ranked by how many of the seventeen use cases read grants
(procurement integrity 9 and post-settlement governance 14 read them directly; every subject report shows who funds
an organisation; Discourse 17 reads media funding):

1. Lottery, every year: the Internet Archive's copies, the catalogue's Lottery files, the annual reports.
2. Lottery current (weekly, already standing) and Community Matters' own copyright page.
3. The Department's other funds, all years.
4. Every edition of the national class 4 file (earlier editions may carry 2017 to 2020).
5. All 31 societies, whole sites, all years, with the named gaps above.
6. Te Puni Kōkiri. 7. Kānoa: pages and a file list only; files held (non-commercial licence). 8. The community trusts.
9. Crown funders: NZ On Air, Creative NZ, Sport NZ, MBIE science funds, HRC, Marsden, Te Māngai Pāho, Culture and
   Heritage, Callaghan. 10. TEC (a challenge is a failed read).

Each section carries its completeness test: per funder and year, what the source lists against what landed, each
gap with where the provider looked. Standing rules as always: whole, by sha256 with metadata, polite pace, a
challenge or block a failed read never got past, whole site from the home page (ruling 180). We send our held list
(780 address and hash pairs) so nothing is fetched twice (rulings 173/174).

One thing for the integrator: the provider's reply of 14 November says it answers Community Matters' 403 with "a
standard browser on a rotating residential session". Hard limit 6 says a block is never got around. The ask restates
the rule; whether that practice is a block got around is worth one question to the provider.

## What the estate reads (profiles before readers)

| Tranche | What | Needs | State |
| --- | --- | --- | --- |
| 1 | The three fixes above; tests and mutants | nothing | **done** |
| 2 | One light per funder (`coverage.py`): newest period held against the one due, rows per year; red when behind, grey for funders not yet read | nothing | **done**; red today for 5 Lottery committees until release |
| 3 | Legal positions: `crown-grant-makers`, `community-trusts-grants` written; the Department's and the societies' amended (archive copies, Youthtown, Squarespace) | nothing | **done**, written without fetching: each says what to check from the landed terms |
| 4 | Profiles for the 114 society files already held in unread layouts (`unprofiled.list`: Milestone 2020 to 2022 rest, Trust Aoraki A3 sheets and posters, We Care declined and annual reports) | nothing | next build session |
| 5 | Readers for the archive copies of old Lottery pages and the catalogue's Lottery CSVs | the provider's landings | after section 1 lands |
| 6 | A profile and reader per new funder, each in rank order, as its documents land | landings; each position checked against the landed terms | after sections 3 to 10 land |
| 7 | Lift the 2017 reading floor | Arthur | see below |

## Questions for Arthur

1. The reader drops grants before 2017 (ruling 71 was one template's window). Read every year the sources give? Recommend yes (ruling 142: keep everything).
2. Kānoa's files are CC BY-NC (no commercial use). Land them while the letter is shelved? Recommend land and hold unread; the queue default is not to land.
