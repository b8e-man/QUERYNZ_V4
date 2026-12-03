# The Gazette: capture everything, read everything, and keep it that way

3 December 2026. Arthur: "make a plan to resolve these issues and ensure it is durable so they do not recur. Also identify
any other missing information we should be collecting from the gazette ... we dont want to be a sieve. we want to capture
everything and we want the process to be durable and permanent."

Words used here. A **notice** is one Gazette entry, numbered `<year>-<section><n>` (`2019-au1234`); `n` runs in one
sequence a year across every **section** (a two-letter code: `go` government, `ln` land, `al` liquidators appointed, and so
on). A **reader** turns a notice's text into rows; a **profile** is the kind of notice a reader is built for. **Read**
means a reader took rows from it; **set aside** means a reader recognised it and could not take it (a catch-log line says
why); **not read** means no reader exists for its kind yet: it is held and typed, never dropped. The **export** is the old
estate's copy of every notice it captured (20 October 2026, one file, sha256 47de7e09…). **DigitalNZ** is the national
digital library's API, the lane's live source since 2 November.

## 1. Where it stands (measured 3 December 2026, live tables)

**Held.** 208,387 notices: 207,133 from the export, 1,254 from DigitalNZ (11 numbers held twice). By the Gazette's own
numbering we hold 208,376 of 212,331 numbers: **3,955 missing**, in 2,994 runs, mostly single numbers spread through every
year (10 to 20 a month), with bursts in 2017, 2019 (814 missing, 86.4% held; April to August worst), 2023 and 2024.

| Years | Missing numbers a year |
| --- | --- |
| 2000 to 2016 | 61 to 127 (98.6% to 99.3% held) |
| 2017, 2018 | 222, 201 |
| 2019 | 814 |
| 2020 to 2026 | 128 to 289 (95.7% to 97.8% held) |

**DigitalNZ cannot fill them.** Its own count for every year from 2000 equals what we hold (2019: 5,155 against our
5,154), read by the nightly capture's year walk (`gazette.capture_years`). So every gap needs another source; the
Gazette's own pages answer us with a challenge (hard limit 6). The four party cancellations found missing today
(Outdoor Recreation NZ, Destiny New Zealand, NZ Family Rights Protection Party, NZ People's Party) are of this kind.

**The capture is already standing.** `qv4-gazette-capture` runs nightly at 23:40 NZDT: the robots file's suppressions,
then newest first until nothing is new, then each year short of DigitalNZ's count walked back, rechecked every 30 days.
Its `then` is `qv4-gazette-load`, which reads everything, checks it and publishes only on green. Last run: 2 December.

**Read, by section** (share of notices a profile recognises; the rest are held, typed, waiting for a reader):

| Section | Held | Recognised | Section | Held | Recognised |
| --- | --- | --- | --- | --- | --- |
| al, aw, ds, ar, md, aa, cb, ba (insolvency, companies) | 116,096 | 100% | go government | 37,453 | 26.5% |
| ot companies, other | 2,694 | 92.6% | ln land | 25,812 | 1.0% |
| is incorporated societies | 1,361 | 90.1% | au authorities | 7,283 | 1.1% |
| gn general | 3,775 | 81.1% | vr vice-regal | 583 | 18.3% |
| ct charitable trusts | 848 | 70.0% | ps parliamentary | 235 | 21.2% |
| gs standards 3,952 · lt land transfer 2,646 · sl secondary legislation 1,936 · cu trade 1,573 · rs 833 · dl fisheries 598 · pn partnerships 555 · fs friendly societies 109 · vw 24 · pb private bills 21 | 12,247 | 0% | | | |

74,446 notices are not read.

**The two reading cards had one cause.** The old capture stored each notice's lines joined with nothing between them
("appointAnn Example", "…, ExampletownBob Sample"). Unread appointment notices carried about two such joins per 1,000
characters; read ones almost none. Fixed today (section 3).

## 2. Rulings this plan works under

- Hard limits 4, 6, 7, 9: capture judged on the four questions; a challenge is a failed read, never got past; polite
  pace; the Gazette's legal positions are `docs/legal/positions/new-zealand-gazette.md` and `digitalnz-api.md`.
- Hard limit 15 and ruling 102: an address is never on a published row; the lane keeps it in `gazette_private`.
- Ruling 142 (4 November): keep everything every source gives, whole; privacy is applied at a product's export. So a
  suppressed notice is kept whole and flagged, never dropped.
- Rulings 173/174 (13 November): ask a collector for every document; skip only what we hold, by number or hash, and tell
  it where the gaps are.
- Arthur, 2 November: "na digitalnz is fine": DigitalNZ is the live source, the provider not asked. Today's measure
  shows DigitalNZ holds nothing we lack, hence question 1.
- Arthur, 15 August: Gazette notices feed the links as cited claims, never by a model's reading.
- Arthur, 26 September: a profile and its recognition markers before a reader.
- Ruling 323: close two cards before opening one. Two closed today; no card opened.

## 3. Done today (branch worktree-agent-a24f47bbdcb9c5fa6)

Each tranche: tests, then `pytest tests registers/gazette` green, then commit. The whole lane was then read into
`staging_card_gazette_x` with the new readers and the lane's check run: **green, nothing published**.

| Tranche | What | Proof | Commit |
| --- | --- | --- | --- |
| R1 | Appointments: `unglue` puts lost lines back (surname capitals kept: McDonald, DeLuca, PhD); a town without a comma kept privately; a provision reference ends a name; a table's column heading never read as the clause | appointment notices read 2,520 → 3,367; set aside 1,996 → 1,149; rows 9,596 → 11,164; names with a town or institution word 6 before, 8 after (two are surnames) | 6387b77f |
| R2 | Celebrant address lists without stops: the town-to-surname join ends a record; in the marked lists of 2013 to 2015 the letters (CU, M) start one; address private | the card's seven lists: 7,121 records (none before), 92% named by a delimited list too; celebrant rows 161,581 → 168,702 | 3951334c |
| D1 | Ratchets in the load's check: each section's recognised share may not fall below today's less a point; closed-year numbers held may not fall below 201,538; a notice in a section with no family fails. Board light: notices held against the Gazette's numbering (orange today, 208,376 of 212,331) | live and staged lane both pass; tests | 3acbade1 |

Second pass, branch `gazette-2` (3 December, after ruling 194: Arthur's yes to question 1). The whole lane read into
`staging_card_gazette_y` with these readers and the lane's check run: **0 problems, nothing published**.

| Tranche | What | Proof | Commit |
| --- | --- | --- | --- |
| R3 | `unglue` in the JP list reader (the one of the four where it gained) | JP entries joined by the lost line now split; test | e78fe53a |
| A2 | Office changes (`vr`, `ps`): Ministers' and Executive Councillors' resignations and revoked appointments, Members of the Executive Council appointed, a seat in the House vacant; profile `gazette-office-change` (ledger); action `seat vacant` allowed; `vr` and `ps` floors raised | 228 notices taken (207 read, 21 set aside); 911 rows (572 resigned, 272 appointed, 65 seat vacant); not read 74,446 → 74,218; `vr` 17% → 46%, `ps` 20% → 50% | see the branch |
| C2 | `asks.py`: after each green load, `<work>/handover/asks/gazette.json` lists every number below a year's highest that nobody holds, the newest fortnight left to DigitalNZ; the provider's `estate-gazette` records read into the lane where neither the export nor DigitalNZ holds the notice; a number the provider answers as never published drops off the list | 3,895 numbers in the file (the night's DigitalNZ catch-up and the fortnight's grace account for the 60 fewer); no record yet, so 0 from the provider | see the branch |
| D2 | `check.new_forms`: a not-read notice whose title form (section and first two words) is not in `title_forms.txt` (4,513 short hashes, no words) is counted by section and named by number in the load's line and the check's report; never a failure | 0 against today's list; tests | see the branch |

Cards: the appointment and celebrant cards closed; the 2019 card amended with today's measure (open until the gaps are
answered). Lesson: `lessons/a-gazette-notice-s-lines-were-joined-with-nothing-between-them.md`.

## 4. Durable: what stops this recurring

1. **Capture**: the nightly DigitalNZ job stays (tail and year walk). Added by C2 below: a weekly list of numbers held by
   neither us nor DigitalNZ, written for the provider, so a gap is asked for without anyone noticing it first.
2. **Numbering**: the board light shows held against the Gazette's own count every 30 minutes; it goes green only when
   every number is held or answered "not published".
3. **Reading**: the ratchets fail the load (nothing published) if a reader or a re-capture loses what was read or held.
   A new reader raises its section's floor in the commit that adds it.
4. **New kinds**: a notice in a section the lane has no family for fails the check. D2 adds the finer net (below).

## 5. Tranches left

Needing nothing from Arthur, in this order (each small, measured on the export before and after, staged green):

| Tranche | What | Why this order |
| --- | --- | --- |
| R3 | `unglue` for the other readers on the export's text: JP lists (284 set aside), board interventions (130), reserves (54), mental-health directors (44) | same cause, ready fix |
| A2 | The 1,149 appointment notices still set aside: an office filled by role becomes a row with the role and no person; resignations, revocations and vacancies (565 titles not yet taken) end a term | template 8 (board screen) needs terms that end |
| N1 | Practitioner discipline: orders suspending or striking off a practitioner (226), disciplinary tribunal notices (58) | templates 2, 8, 11 |
| N2 | Partnerships (`pn`, 555): certificates of special and limited partnership, dissolutions: the partners by name | 3, 5, 13 |
| N3 | Companies, other: Commerce Commission applications received (154); property vested in the Crown on removal (306) | 5, 7, 13 |
| N4 | Proceeds of crime: orders for confiscation of motor vehicles and other property (6,207) | 13, 2 |
| N5 | Early childhood licences cancelled (2,233): the service and its operator | 11, 9 |
| N6 | Charitable trusts, societies, friendly societies not yet read (497) | 2, 11 |
| N7 | Honours lists (211) | 8 |
| N8 | Land: acquisitions, roads, reserves (about 22,700), Māori freehold land set apart (243), Land Transfer Act notices (2,646) | 12, 14 |
| N9 | Fisheries: customary bylaws and tangata kaitiaki (598) | 14 |
| N10 | Trade marks (673), new medicines consents (2,084), unclaimed property (379) | 5, 11 |
| N11 | Regulations and instruments (`sl` 1,936, `rs` 833), standards (3,952), tariff (1,573), vice-regal and parliamentary (661) | archive search and answers; no named party |
| D2 | A tally of not-read notices by title form per section, ratcheted: a form never seen before is a catch-log line and a board count, so a new kind of notice is seen the week it starts | the finer net of section 4.4 |
| C2 | The capture job writes the week's numbers held by neither us nor DigitalNZ to the provider's handover folder | makes 4.1 standing |

Each new reader: a profile with its markers first, then the reader, a floor in `SECTION_FLOOR`, a light that counts it.
Ranking is by use in the templates of `docs/plan/design.md` (subject reports first, then scans, then search).

Needing Arthur: **C1**, the back-fill of the 3,955 missing numbers through the document provider (question 1). The ask is
drafted (`estate-gazette-gaps@2026-12-03`): every missing number by year with the publication days around it, or the
issue PDFs whole; whole as fetched with sha256; polite pace; a challenge or block is a failed read, never got past; a
number the Gazette never published answered as such. Its records then join the export and DigitalNZ in the load.

## 6. Arthur's questions

1. DigitalNZ holds no more Gazette notices than we do; may the provider fetch the 3,955 we lack (your 2 November word was DigitalNZ only)? **Answered yes, ruling 194 (3 December); asked as `estate-gazette-gaps@2026-12-03`; C2 keeps the request standing.**
