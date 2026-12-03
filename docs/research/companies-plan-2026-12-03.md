# The companies register: what is missing, and the plan to fix it

3 December 2026. Asked by Arthur on 2 December: "Make a plan that fixes this and consult all prior discussion about
the companies register in the production of this plan. we have discussed missing and/or incomplete data on the
companies register many times."

Words used here:

- **The monthly package**: the Companies Office's bulk download (a zip of CSV files) that Arthur saves each month. We
  hold October 2026 and November 2026, laid over the old estate's July and August files.
- **The register's interface**: the NZBN API, which answers one company at a time with every director it has ever had
  (start and end dates), every shareholder, past and present, and its addresses.
- **The backfill**: the job that asks the interface about every company in turn (`qv4-companies-history`).
- **Allocation (parcel)**: one block of a company's shares. Joint holders share one allocation.
- **A light**: the coloured dot beside each register on the board.

All figures were measured on the live database today, read-only. No address or suppressed name was printed.

## 1. Every gap raised, and where it stands

| # | Gap | First raised | Arthur's words | State today |
| --- | --- | --- | --- | --- |
| 1 | Past directorships are not held | card, 20 Oct (banking) | 1 Nov: "Accelerate the past roles acquision"; 1 Nov: "a past shareholding in a company that later failed ... yes. amber on namesake" | **Partly.** The interface's answers give them: 17,952 of 756,196 registered companies (2.4%) answered; 82,604 companies in all, 130,354 ended roles. The monthly files never will (current roles only; 0 of 1,216,420 rows has an end date) |
| 2 | Directors' home addresses | 1 Dec | "is there any way to recover the director addresses?"; ruling 187: "let's not ask lets do 1 and 2" | **Partly.** 266,061 role addresses for 82,628 companies, kept private. Same route and pace as gap 1 |
| 3 | Registered companies asked first, around the clock | 1 Dec | "how long will it take to gather all the live companies"; ruling 187 | **Done** (ruling 187, released 1 Dec). Pace measured below |
| 4 | No parcel or issued shares on the shareholders view | card, 21 Oct | (none direct; ruling 186 loaded the packages) | **Fixed in code, not yet published** (tranche A). The November file carries the allocation for 1,576,400 of 1,576,400 holdings |
| 5 | The old loader folded holdings and kept no line number | card, 20 Oct | | **Fixed for October on** (tranche A): 20,646 holdings that were folded are now rows. July and August's 41,413 folded lines cannot be recovered |
| 6 | No filing date on a holding, so 1,170 organisation-named holder rows stay "undated" in the links | card, 30 Oct | ruling 125: "it needs to be time-aware" | **Fixed in code, not yet published** (tranche A): 1,576,397 of 1,576,400 dated. The links lane then reads it (tranche C) |
| 7 | "Shareholder Other" read as a person | 1 Dec (load review) | ruling 142: keep everything as the source gives it | **Fixed in code, not yet published** (tranche A): 412 holders (trusts, estates, overseas companies, councils) are now `other`, a body |
| 8 | Amalgamation rows carry no effective date | card, 21 Oct | | **Not fixed.** 824 of 1,003 Gazette amalgamation rows have no date of effect. Owner: the Gazette lane (item 3 of 2 Dec, running in parallel) |
| 9 | The other companies in an amalgamation are not reached | card, 21 Oct | 27 Oct: "dont we want to display these as more tightly grouped? ... if they are successor companies" | **Not fixed.** Owner: the report lane |
| 10 | A liquidated company's office before liquidation | card, 21 Oct | 13 Nov: "a list of addresses the name of a person or company has occupied over time" | **Not fixed.** 3,907 of 5,094 companies in liquidation hold no office dated before it. The interface answers only the current office (288 past offices in 82,981 answers) |
| 11 | No list of the monthly files and their cut dates | card, 21 Oct | | **Fixed in code, not yet published** (tranche B): `pub.company_files` |
| 12 | The change search | card, 21 Oct | rulings 186, 188 to 191 (1 Dec): "yes", "and yes, download it", "this is too much lets just move ahead with collection" | **Partly.** Built and on. Two nights run, neither complete (one cut short at 1,199 of 2,925; one timed out). 1,292 changed companies found and all asked again |
| 13 | The statistics file has no legal position | card, 20 Oct | | **Partly.** The position exists (30 Nov). The file is asked of the provider; the check still uses figures typed in on 20 October |
| 14 | A section cannot put current roles first | card, 20 Oct | | **Not fixed.** Owner: the report lane. Matters once gap 1 is filled |
| 15 | The package's other files are unread | 1 Dec load | ruling 142: "we want everything" | **Not fixed.** Nine files sit in the zip unread: trading names, websites, industry codes, address for service, public addresses, Australian numbers, Māori business marks, sole traders and partnerships. So do the directors' Australian fields |
| 16 | Removed companies before 2019 never queued | found today | ruling 142 | **Fixed in code** (tranche C): 719,063 more companies queued last |
| 17 | The companies light was green | found today | | **Fixed in code** (tranche B): the light counts registered companies with past roles held |

Earlier rulings on this register that still stand: 19 (monitor through the interface, keep the monthly import), 106,
107, 109 and 125 (how donors are matched to companies, time-aware), 117 (a director across several filings is one
line), 142 (keep everything; privacy only at export), 166 and 167 (the interface keeps coming, in the new estate),
186 to 191 (the packages, the hours, the change search). The old estate's own history tables hold only its July and
August loads (9,071 ended roles, 12,131 earlier offices), so they add nothing older.

## 2. The backfill: rate and finish dates

- Pace: one call every 5 seconds plus the answer's own time, about 600 an hour, 19 hours a day: 9,541 calls on
  2 December (a Wednesday, with the 2-hour maintenance stop). About 10,000 a day.
- Waiting: 738,244 registered companies, then 697 removed companies the Gazette names, 295,225 removed since 2019,
  and (from tranche C) 719,063 removed before 2019.
- At 10,000 a day: registered companies about **15 February 2027**; removed since 2019 about **17 March 2027**; every
  removed company about **28 May 2027**. The check now prints this date each run (`history_failed`).
- The limit is our 5-second gap, not our 15,000-a-day ceiling. Faster needs a shorter gap: that is question 1.

## 3. What was done today (branch `worktree-agent-abd2ffd71f7772daa`)

**Tranche A, the shareholders** (commit 5cb8f016). The reader now keeps every line of the package's shareholder file
with its allocation, the day filed and the "extensive shareholding" mark, and reads "Shareholder Other" as a body. A
new view, `pub.company_share_allocations`, gives each company's issued shares (each allocation counted once).
Proof: read in memory from the stored packages, every November holding carries its allocation; no live row key is
lost; the issued shares equal the interface's own figure for 1,979 of 1,992 companies sampled (12 of the other 13
are "extensive shareholding" companies, where the file may list only some holders).

**Tranche B, durability** (commits 5cb8f016, 28e5fa9b). Three checks so a gap cannot quietly return:

- `check.holdings_failed`: fails if any holding in the latest file lacks its allocation or filing day, or an
  allocation appears twice.
- `check.history_failed`: prints how many registered companies have past roles and when the queue ends; fails if
  the backfill makes no call for 48 hours while work is waiting.
- The companies light reads `pub.company_history_coverage`: orange, "17,952 of 756,196 registered companies with
  their past roles from the register", until the backfill finishes.
- `pub.company_files`: each monthly file, its cut date and its rows.

**Tranche C** (this commit). Removed companies before 2019 go last in the backfill's queue. The links lane keeps
reading "other" holders, so the 412 are not lost from linking.

## 4. What is left, in order

| Tranche | Work | Needs |
| --- | --- | --- |
| D | Integrator: merge, release on both boxes, run the companies load and publish, then `python -m registers.companies.monitor --history --queue` (between backfill runs) to rebuild the queue with tier 4. Check `python -m registers.companies.check` passes | Nothing from Arthur |
| E | Links: read `started_on` from `pub.shareholders` (links/rows.py, the shareholders entry), then rebuild the links; about 400 organisation-named holder rows get a date (gap 6) | Only after D's publish |
| F | Change search: find why both nights stopped short (pages repeating; a timeout) from the landed search answers, fix the paging, prove one complete night (gap 12) | Nothing from Arthur |
| G | Read the package's nine unread files into tables (addresses for service and public addresses to the private schema) and the directors' Australian fields (gap 15) | Nothing from Arthur |
| H | Earlier offices: load the old estate's 12,131 earlier registered offices; keep each package's offices so a later liquidation has its earlier office; read the change search's registered-office changes (gap 10, forward only) | Nothing from Arthur |
| I | Banking template: judge past roles per company (answered or not) instead of one switch, so a person whose companies are answered can clear (gap 1); credit template reads `pub.company_files` (gap 11); report lane: current roles first, and amalgamation siblings (gaps 9, 14) | Nothing from Arthur |
| J | Amalgamation dates (gap 8): the Gazette lane's plan | See item 3 |
| K | Statistics: when the provider's copy lands, the check reads the file by hash (gap 13) | The provider |
| L | Earlier offices before 2026 from each company's filing list on the interface (gap 10, backwards). **Built 3 December** (`registers/companies/filings.py`): the backfill's run asks the queue `companies.filings_wanted` ahead of its own, into its own ledger `companies.filings_calls` and table `companies.filings`; the check prints its progress. The integrator, after release: enqueue `qv4-companies-filings-queue` once (5,216 companies of the five company kinds in liquidation by every status spelling, measured 3 December). The list dates each change of registered office; the earlier office's text is in the filing's document, which is not fetched (another question if wanted) | Answered: yes |

## 5. Questions for Arthur (answered 3 December 2026)

1. May the backfill ask every 2.5 seconds instead of 5? **No.** The 5-second gap stays; the dates in section 2 stand.
2. May we also ask the interface for each liquidated company's list of filings (about 5,100 calls, once)? **Yes**, at
   the existing pace and off-peak hours: tranche L.

## 6. Correction, 3 December 2026: the shareholders that left between October and November

The check pinned 15,196 October holdings missing from November ("by the zips", 1 December), and the staged load of
read 4 gave 15,444. Both were wrong for read 4's keys. 15,196 compared the zips with equal lines (one holder, the same
shares and status, several allocations) folded into one key, as read 3 kept them. 15,444 came from read 4 keying the
second and later equal lines by their allocation's number: the register renumbers allocations between months (557
single holdings changed theirs), so such a row left and a new one appeared though the holding stayed. Read 5 keys them
by their place in the allocations' order (/2, /3). Re-measured from the two zips apart from the load, each line keyed
so: 15,434 October keys are not in November (238 more than the folded count: 191 extra lines of folded holdings that
left whole, 47 lines from equal holdings that shrank). The staged load (`staging_card_companies_x`) gives the same
15,434, and the check passes there.
