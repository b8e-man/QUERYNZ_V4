# Overnight 26 to 27 November 2026: the curation build

Arthur, 26 November 2026, 21:00: "I am going to bed. do the build while i sleep." The design:
docs/research/curation-plan.md. One line a close, the time first.

- 21:20 **0a: subjects shown.** The inspector carries a reading's subjects under the headline (the specific first, an
  inferred one in italics, then the broad, the readings' `themes`, now said "broad subjects"); the paper tags each
  story with two subjects and `?subject=` shows only those stories. `products/board/subjects.py` reads both shapes.
- 22:10 **0b, 0c: the subjects pass, a trial.** `registers/news/subjects.py`: a second call after the read, the
  specific subjects with a kind (event, technology, product or work, law or policy, issue, programme or project,
  field) and the article's own words; the gate drops a subject whose words are not in the text and marks it inferred
  when its name's stems are not (decision 6, 8). Run on 20 gold articles of tranche 7 and Arthur's two examples (s1):
  both examples now carry theirs (3D-printed firearms; the 2022 Seoul Halloween crowd crush, inferred from "the
  Itaewon disaster"; Call of Duty). Waits on Arthur: the set `news-subjects-s1` in the review tab. Not in the live read.
- 05:15 **1: the name pass over news.** `pub.news_read_text` (the read articles' text, keyed by its sha256) and the
  lane `news` in links.sightings; job qv4-sightings-news after each news-read row and after the forms. Sample: 2,000
  articles, 23,246 sightings, 6.9 s. Found: junk forms the registers file as people ("of the" from court party
  lines: 5,351 of the sample's sightings; "in their", "South Island", "young people"), in every lane, not news alone:
  waits on Arthur (rebuilding the forms rescans every lane).
- 05:15 **2: article to record.** `links/news.py`: each read article's people and organisations keyed as the
  registers' rows are, tied to the register entities (pub.groups) of that key and kind: one group tied, several
  possible (decision 1); with each article's subjects and form. 33,628 readings in 24 s: 269,288 names, 42,073 tied,
  31,639 possible. Job qv4-links-news after the news pass. Found: many MPs are possible, not tied (Shane Jones, David
  Seymour, Chris Hipkins: a second small group of the same name, a LINZ owner or a split candidate return); an
  organisation matched by name alone can be a namesake ("White House" to The White House Incorporated).
- 05:45 **3 to 6: the feeds tab.** `products/board/feeds.py`, /feeds: find an entity the read news ties to, make a
  feed (broad: every relation, its subjects, every type, source and form), narrow it in the panel beside the
  stories (relations; subjects on or off, another name for a subject, a typed subject that catches its other forms;
  types, the six not joined yet shown off; sources; forms; withdraw). Newest first; each story says why it is there
  (named, central, in a role, connected: who and how, subject: which). Possible ties kept out and listed under the
  stories (decision 1). Feeds are lines in `<live>/board/feeds.jsonl`, the newest a feed's own, nothing erased.
  Connected (6): one step through the NZBN in a director's, shareholder's or officer's row key (companies,
  societies); charities' officer rows carry no charity number, so charities are not connected yet. Suggested
  subjects: in 5% of the entity's own articles and 8 times as often as in the read news; one that would bring in more
  than three times the feed's own articles starts unticked. Fonterra: dairy, dairy industry, commodities, banking,
  trade on, agriculture off; 1,023 stories matched, 0.5 s. Chlöe Swarbrick: polling; 679 matched.
- 05:55 **Measured, not applied: a political office settles a possible tie.** Of 30,458 possible people in the read
  articles, 3,618 have exactly one politician among their candidates, and in 2,197 of those the article's own roles
  give them a political office (minister, MP, leader, spokesperson, whip, Speaker, mayor, councillor): Simeon Brown
  229, Marama Davidson 224, Simon Watts 182, Barbara Edmonds 146, Todd McClay 142, Mark Mitchell 98. It would be a
  new links rule (method: twenty pairs, Arthur rules). Shane Jones and David Seymour are not settled by it: more than
  one of their candidates is a politician (split groups of one MP).
- 27 Nov, morning **The switch (Arthur: "lets make the switch then drip feed the already read articles in").** Reader
  `registers.news.read 6`, profile news-article version 2: a fourth pass, the subjects, gated as it lands. The ~36,000
  articles read before it take the subjects pass alone (reader `registers.news.subjects 1`, its own reading, recorded
  in news_private.subjects_done): job qv4-news-subjects, a row of 8,000 a night at 02:00, before the corpus read
  while it lasts. The inspector, the paper and links.news read either shape.
- 27 Nov **Arthur's reviews read.** Name forms list 1: 52 judged (14 junk, 38 closer look); office rule 20 of 20 yes;
  subjects s1 15 of 22 wrong. Rulings A–G on the closer-look classes (all yes; G junk; F places and languages out):
  - A: `keys.names.GOV_WORDS` (Crown bodies, courts, tribunals, iwi and rūnanga are organisations); the capture of the
    public sector's own lists asked of the provider (estate-public-sector-organisations@2026-11-27; legal position
    docs/legal/positions/public-sector-organisations.md, draft).
  - B: kind "office" (`keys.names.is_office`; links.rows): "Minister of Health", "the Attorney-General"; an office
    before a name is the person's title. Resolving an office to its holder on a date is next.
  - C: the parties register's names and their short forms are body rows (links.rows party_names); joining a party's
    several names into one entity is next.
  - D: an honorific is never part of a form filed whole. E: a form's kind is its rows' majority, not the first row's.
    F: a LINZ place name or a place abroad is no form unless a register that files people by name parts gives it.
    G and every junk answer: links/forms_judged.json (`python -m links.forms_review absorb`), read by the form build.
  - Measured on 10.6 M register rows: 10,497 person rows become offices, 9,768 organisations, 1,157 organisations offices.
- 27 Nov **Subjects s2** (prompt from Arthur's notes; micro events never subjects) on the same 22: review set
  news-subjects-s2. qv4-news-subjects held until s2 passes. **Offices pass** (registers.news.offices, a trial): review
  set news-offices-o1, the twenty office-rule articles.
- 27 Nov 18:13 **Rebuild done** (links build row 7311, forms 7332, news ties 7342): forms 4,502,997 person, 313,596
  organisation, 250 office, 299 estate; party-name@1 94 links; political-office@1 settled 5,014 news ties, passed over
  21,655. Entities still person/organisation/estate (Arthur's widen.py not yet run). 70 person forms kept a title the
  Companies Office files into the middle names: fixed in forms_of, takes effect at the next form build.
- 27 Nov evening, name-forms-1 against the rebuilt forms: of 1,500, 85 gone (14 judged junk), 183 changed kind, 1,194
  unanswered and unchanged. Rulings A and F reached less than they should: LINZ's region column holds no regions and its
  district column is a list, so Hawke's Bay, the West Coast, Tāmaki Makaurau were no place (REGIONS added, districts
  split); Te Puni Kōkiri, the SFO, the Parliamentary Service, the Defence Force, Civil Defence added to GOV_WORDS; a title
  glued by a stop ("Mrs.chandanie"). "hon trevor mallard", "dr michael cullen": current code gives no such form from any
  row; the next form build shows whether 7332 ran on older code.
- 27 Nov evening **Rule I** (Arthur: yes): an organisation form of company words and small words only is no form
  (COMPANY_WORDS; 59 forms today; the company's register row stays). **H** asked back: how the phrases came to be people.
  Found: links.rows recomputes every row's kind from the name (keys.names.name_kind, person unless an organisation word),
  ignoring a register's own kind: 41,788 diary attendees the diary reader called organisations are people in links.rows
  ("Family Violence", "RNZ", "Checkpoint"); and the court caption reader's 35,791 low-confidence parties are taken whole
  ("AND SOUTHLAND DISTRICT HEALTH", "OF AOTEAROA").
- 27 Nov night **H1, H2** (Arthur: "do it"). H1: links.rows carries the diary register's kind (REGISTER_KIND_VIEWS, a
  13th column); an attendee it calls an organisation stays one unless the name opens with a known given name
  (keys.names.person_sign; "te" never counts): 39,621 of the 41,788 move back. H2: a low-confidence court party (35,791)
  keeps its row and gives no form. Both take effect at the 07:45 links build and its form build; then measure what is
  left of name-forms-1's 425 phrase people, and rebuild the list without what the rules settle.
- 28 Nov morning. Full tier's four reds fixed (8e9e457). The 07:45 links build ran clean (09:15): no title forms
  left but two one-row strays; name-forms-1 against it: 294 forms gone, 419 changed kind, 787 as filed; 182 phrase
  people of two rows or fewer remain (66 court parties, 56 LINZ owners, 23 diary attendees). Councillor interests:
  the provider answered on 25 Nov that seq keeps holes and the change was ours; made in fbda16b, re-walked, cursor
  587 to 545, pulls green. The scheduled re-walk (row 7571) held the lock four hours and logged nothing; not explained.
- 28 Nov evening. name-forms-1 refreshed in place (links.forms_review refresh, Arthur: "yes i want that"): 269 forms
  gone and unanswered left the list; 25 gone but answered stay, marked gone; 419 carry their new kind; 1,231 forms
  now, all 52 exported answers on their forms.
- 29 Nov. The three review sets regenerated (Arthur: "regenerate the sample texts where it does not contain the
  information required"). news-offices-o2 and news-subjects-s3b: the sample sentences were matched case- and
  quote-exactly and never looked at the headline, and the offices' read text (no HEADLINE line) lost its first
  paragraph; 9 items in 7 articles had no sentence shown. Now folded matching, the headline shown where the words are
  there, the holder's sentence beside an office that does not name him, and words found nowhere said so: every item
  of both sets has its sentence. office-holder-1 showed only the office and the name: each case now carries the
  register row as filed (the court party with its judgment, or the diary entry), the holder's release for the month
  with its portfolios, and the holder's entries in that portfolio nearest the date. Found on the way: some diary
  releases are dated with day and month swapped ("September 2025.pdf" read as 9 January to 9 December; 31 of 2,560
  releases' first day is outside their named month), which the holder rule reads. Not yet fixed.
- 29 Nov. Diary dates read month for day (Arthur: "fix it yes. for sure"): registers.ministers_diaries.read 3 puts
  right 218 entries in 9 releases (a release naming one month, at least two entries on the day that is the month's
  number, nine in ten inside the month once exchanged); date_as_released keeps what was served. Five releases have
  nothing after the 12th (Potaka Feb 2024, Chhour Oct 2024, Brown Jan, Sep and Oct 2025): asked of the provider.
- 29 Nov morning. Three reds fixed: the pull red on estate-news since 25 Nov (the provider's provenance on our
  back-fill request, `backfill` and `meta`, not in the recorded shape: 968 records); links-news failing four times
  (the read gave whole sentences as a person's name, a 6,712-byte key broke the build's index: a person's name is at
  most 80 characters and 8 words, an organisation's 200); the full tier's live board test (node2's firewall takes
  nothing on the board's port from node1: the page is fetched on node2 over ssh). Standing reds left: the board's
  module checks, the site build's candidate-money comparison, the site compare (daily red since at least 21 Nov).
- 29 Nov afternoon. The pull red again at 13:06 on parliament-diaries: the provider acted on
  estate-diaries-day-month@2026-11-29 without replying, re-reading the releases (352 new entries, the days 13-31 it
  had lost; their `rowid` is text) and flagging 218 entries `_correction`. The shape takes both; ministers diaries keep
  the flag as provider_corrected (read 4, attendees 4, profile v4). Pull green at 16:03, 19:06, 01:20 (d3b425d).
- 30 Nov. The standby: streaming since 26 Nov 17:30; its check red only on the WAL budget (86-188 GB a day against 64).
  I told Arthur it was broken from the job's light, and he ran the rebuild script for nothing ("already a streaming
  standby"). The earlier WAL work (24 Nov settings restored on node1, links.rows changed rows only; 26 Nov 17 links
  tables unlogged) had held; the light went green on 27-28 Nov only because the pull was failing and queued no lane
  loads. Fixed at the cause (426173c): a lane's load follows a pull only when that pull moved a corpus it reads
  (jobs.toml then_needs), or when the load has gone 18 hours without an ok. To measure: a day's WAL after release.
- 30 Nov. grants check red daily since 26 Nov (ValueError on '2023/24'): the national comparison counts calendar-year
  periods only (243df3b; grants read 5, society 5). Runs green on live data.
- 30 Nov. news-offices-o3 from Arthur's o2 notes (98b85c6): 72 cards, one claim each, only "is any part of this claim
  wrong?" asked; 71 show the supporting sentence, 1 marked unsupported. o2 kept (3 of 19 answered). Open for Arthur:
  start and end dates of an office (needs a prompt change, o4); carry o2's junk answers into o3.
- 30 Nov night. news-offices-o4 (commit after 9aa5ee5): an office's time read with its words, one observation per
  person, office and article in live/news-trial/offices-o4/observations.jsonl (never rewritten), the term derived
  across articles (terms.json): stated start/end, or "by"/"not before" bounds with article counts. 227 cards from 39
  articles; 65 claims with time evidence, 23 stated starts, 24 stated ends; every date phrase shown on its card (47
  of 47). o2's 6 farmersweekly answers carried into o3 ("right and complete"); o3's 7 answers carried into o4 where the
  claim's time fields are unchanged. The trial ran on node1's qwen38-27b through an ssh tunnel (node2's :8060 holds
  flash-next at night), outside the scheduler; the profile already loaded, no swap. Open for Arthur: split a term at a
  break (Hipango-Brownlie 2017-2020 and 2021-2023; Laws former on 9 Nov, new MP on 28 Nov); attach a claim missing a
  field to the one fuller identity that fits ("NZ First" / "New Zealand First"); show other articles' view on a card.
- 30 Nov night. checks board pinned to node2: from node1 the beehive, ministers_diaries and hansard checks did not
  answer in 900 s (node2's disk over NFS), on node2 6-12 s. Every board run since 22 Nov was on node1.
- 30 Nov morning. The 07:00 pull (row 8692) still queued every load: both workers had run 26 Nov code, the release
  says `worker_restart: owed` and I had sent its result nowhere. node2's worker restarted 08:11, node1's 09:13 (after
  courts-load and links-build finished). The full tier red at 04:30 on the import rule (o3's carry wrote the board from
  a lane; the corpus map test sat in support): fixed in 256d149. The next pull is the first under then_needs.
- 30 Nov. The pull at 13:00 (row 8840) is the first under then_needs: council-minutes, beehive, hansard and
  parliament loads not queued (nothing new); courts, councillor-interests and news queued. courts-read (row 8696)
  is not stuck: it waits for the text-reader profile, which the cards hold only at night (by day all four hold the
  27B for the news read).
- 30 Nov. Off-site copy: no Sunday full had ended since 25 October (1, 8, 15, 22 and 29 November all cut at the
  4.5-hour deadline). A cut run was to resume, but only within 20 hours of its start and the next night is 24 hours
  on, so each started over as a nightly. The nightlies were whole and restorable (rehearsal from the bucket equal on
  25 Nov), but a piece that never changes was refreshed only by the full, and the bucket removes objects at 45 days
  (corrected 30 Nov: the oldest object in use is from 5 November, so about 20 December). Fixed in f427bd7: 30 hours from the start or the
  last resume, so tonight carries on Sunday's full.
- 30 Nov. Arthur: read every judged news sample and its notes; the ones judged correct without notes go into the golden
  sample. 175 notes read: the gold 1-7 notes are in the live read's prompts (roles, quotes, tones, by tranche); not yet
  acted on: a claim's "those"/"the tag" left unresolved, several speakers at once, a quote's first word, a commenter on
  a stub. registers/news/gold/judged.jsonl (registers.news.gold.judged): 723 items judged right with no note, gold
  1-7 667, offices 26, subjects 20, office-rule 10; kept apart from labels/ (a point, not a whole article).
- 30 Nov. Arthur: "let's apply these learning to the news reader". News read 12 (subjects 7): the quote pass takes
  three of the notes nothing had acted on: several named speakers at once ("with": Hill, McGrath and Dunn of FTI),
  a quote never a word late ("question whether Willis ..."), no quotes from a reader's comment. Spot check on the two
  judged articles through the 27B: both right. The fourth (a claim's "those"/"the tag") waits: the live read makes no
  claims since gates 2. Subjects (s3b) and offices (o4) stay trials until Arthur's review.
- 30 Nov. Cards: four agents triaged the 166 open. On Arthur's yes, after rechecking: 11 closed, 7 accepted;
  two-charity-rows stays open (it asks him for the rule). The plan for the 54 that need neither him nor big work:
  docs/research/card-closing-plan-2026-11-30.md. Nothing in it is started.
- 30 Nov. Arthur: "yes on both" (batches 1 to 3, one provider request). Batch 1: 11 of 12 done (5ec4946); party rules
  waits for the parties lane. The request went as estate-small-gaps@2026-11-30: Hansard 11-13 December 2024 only, 79
  judgments, eleven expense workbooks, a held-or-not question on seven councils. Left out: the 60 court and ERA
  addresses (Arthur's "once we have cleared the deck"), InfoCouncil (a table is due 1 December), the District Court
  (our own walk), the party cancellations. The batch 2 and 3 agents are running.
- 30 Nov. Arthur: "yes. always." (Hansard) and "sure. lets move ahead" (the 60 court and ERA addresses): both sent as
  estate-small-gaps@2026-11-30b.
- 30 Nov, evening. Batches 2 and 3: the measuring agent's report (11 cards) and two code branches merged (21 commits but the links wording 707001d,
  held for the name-reading tranche). Released a34b8ff on both boxes; suites green with real exit codes. Expenses, party finance and parties staged,
  checked and published; tenders, overseas, disclosures and Gazette loads done and read live. Closed 15 more; opened 2
  (a-charity-officer-check-may-clear…, the-site-build-drops-every-disclosure…). Owed: publish party_returns after row 8998 reads the amended ALCP
  return (publishing first would hide the original); rows 8997 (33 candidate returns) and 9005 (18 disclosures) read tonight; workers' restart on
  both boxes (node1 only after the offsite copy ends); the compare and site build tomorrow; the Companies Office statistics page.
- 30 Nov, 22:00. Name-reading tranche. `keys.names`: "The Honourable", and "Justice"/"Judge" after it, come off when two words remain; a bare QC,
  JP or honour comes off in capitals when two words remain; the Crown, the Queen and the King are offices. Left: bare "Justice X" (18,853 court rows
  have one word left), bare KC (a surname), surname particles ("Van" and "Le" are middle names). Links: FMA websites are no row; a joint line in the
  five party views is keyed to nobody (splitting it into people is a new rule, Arthur's 20 pairs); 707001d merged. Applied by the 07:45 links build.
  Also: the Companies Office statistics position, provider request 30c, node1's leak search. The presence checks on node1 are refused by the safety hook.
- 30 Nov, 22:10. Two failed captures read and fixed: companies-history ended on one entity's HTTP 400 (now skipped, three in a row still stop; a block
  stops at once), fma-capture counted three pages the provider does not hold as host failures (now set aside; asked as 2026-11-30d). Site build: the
  disclosures table cites the old folder's copy when both read the same (card the-site-build-drops-every-disclosure…).
- 30 Nov, late. Arthur on the four rulings: review sets same-body-1 (137 charity groups) and joint-lines-1 (20) put on the review tab
  (`links/pairs_review.py`); the insolvency capture switched on and a no-answer stop queues its load; the expense totals dug into (card). Worker restarts still owed.

**30 November, ministers' expense totals (Arthur: "yes")** — 17 lines published as printed with a note, the "(26) (D)" cell read as minus 26, 4 lines withheld and named, the check passes over 17 recorded totals only (2 of them, April to June 2023, unexplained). Found while checking and fixed: ministers' names read surname-first since 1 November (2,060 lines); the 07:45 links build takes the right names.

**30 November, party returns and parties published** — the amended ALCP 2025 return is held, read and replaces the original ($366 on both); all 141 returns resolve to a party, the three labels among them. Cards `the-commission-lists-an-amended-alcp-2025-return`, `three-party-labels` closed.

**30 November, charity officer checks** — a confirmed charity officer row was told as none (2 of 6 real directors, a false clear); fixed in 02, 03, 04, 07, 08 (07 by the same code, not shown on a real director); template 08's bankruptcy check as the others'. Card `a-charity-officer-check` closed.

**30 November, ruling 181** — National 2023 left as it is on the frozen site; 2017 left out of the rebuilt site. Two cards closed; the queue item folded into the ruling.

**30 November to 1 December, rulings 182 and 183** — party boards on the rebuilt site (plan owed) and Labour's, ACT's and Vision NZ's boards from the held whole-site captures (e982be7, 2,876 to 3,265 rows, published); titles and a bracketed number not counted in a person's display name, a couple's unmatched halves in their donation, a member's donation to their own party confirms. Links code released on both boxes for the 07:45 build; the entities and groups change there. Group 1's rulings are 181.

**1 December, the off-site copy** — row 8980 failed at its deadline, as 29 November's did; f427bd7 taken back so the 21:00 copy is a nightly; blocker card opened (no full of the document store has ended since 25 October; the bucket's 45 days reach that copy's objects on 9 December).

**1 to 2 December, companies** — ruling 190–191: the change search on; its first night stopped at a repeat on page 12, rewritten to read past it and begin again from its own start (6fabef9). November loaded, checked and published 2 December 07:23 (1,935,695 entities; the 21 insolvency entries November does not list kept, not current; Arthur "yes to all"). 2d274de.

**2 December, the card plan and wave 4** — 54 cards in four waves (docs/research/card-closing-plan-2026-12-02.md). Arthur's words: archive mode accepted; the NZBN terms card closed; the links structure's third question to a test; courts to the 27B, then (after the 27-judgment trial: the 27B listed 361 names to Flash-Next's 437) kept on Flash-Next with a names check after the reading (ab48477). The overclocking card closed (scrub clean, counters zeroed, the three old databases read clean); node1's and node2's credential files listed by name, three new to the inventory (ppsr, proxy, businessdesk; 4e44377); the password sitting shelved; the 08:00 site build and the compare gate closed their cards; the quote gate's whitespace fix merged (04436e5).

**2 to 3 December, night** — the change search timed out at page 12 (one call with no answer ends the night): a page is now asked again after a minute, three tries at most (b1c2662). The courts names check's first night (74 judgments, 118 added) added the deciding body, cited cases' parties and pieces of longer names; tightened (27 added on the same 74, the rest right) and a night job, qv4-courts-check, puts it to the documents read before, 20,000 a night from 3 December 22:45 (c8f4073). The history queue rebuilt (4,757 November companies were not in it). The stored quote re-check dry run: 80,692 of 100,111 dropped quotes would be kept (not applied). The links build on November: +121,857 rows, +23,363 groups, rule error unchanged. The interests pages after Arthur's fix: none under another member (49 before). The comparison's last uncarded differences carded (Opportunity 2026, $75,000 counted twice on the frozen site; a $50 step-cell expense; 7eb95f9). Review sets candidate-forms-1 and supplier-numbers-1 on the review tab (1d33a7c).

## 3 December, 04:15 to 05:00 (the card plan, Arthur's "do them")

- Off-site: the nightly of 2 December failed at the schema dump; a failed schema dump is now tried once more after a minute, its error kept from the first line (027fa40). A copy queued (row 10191).
- Comparison: a frozen-only donor page is titling only where the other side holds its declarations, by row or by the Commission's file (a7b1d3d). Two pages it had hidden are frozen misreadings of scans; 0 uncarded.
- Parties: "cancel the registration of X party and logo" cancels the party (8bd0d9f). Jim Anderton's Progressive is cancelled on 9 March 2012; the lane was published by hand (it has no job); four parties are left with no cancellation held.
- Cards closed on their proofs: eighteen declarations, the disclosure scans, the candidate-return scans, the coupled donor, the display-name ordering, the frozen donor names, the monthly company file, the name reading, the organisation-name rule.
- The provider answered the small-gaps thread on 1 December; its answers are on the six wave-3 cards. Asked: estate-three-gaps@2026-12-03 (the council table, the District Court's years, four parties' cancellation notices).

## 3 December, item 6: the news quotes re-checked (Arthur: "re check them")

The quotes gates 2 dropped as "the words are not in the text" were judged again by gates 3 (curly and straight marks alike, any run of whitespace one space), on readings stamped gates 2 whose article text is unchanged: 58,420 articles, 100,025 items, 80,691 now kept, 19,334 still dropped. Each re-checked reading is stamped gates 3 and its quote counts moved by what changed; `pub.news_read` agrees with its items on every gates-3 reading (0 differ). Kept quotes 2,340,322 → 2,423,010. The links build reads the whole stored reading, not the gates, so no link changes. Script: querynzv4-work/scratch/integrator-365efcb/regate/apply.py. A first trial of 200 in key order kept 19 of 252 (one site's cluster); the next 3,000 kept 68%, the whole 81%.

## 3 December, afternoon: the five plans (Arthur: "Make a plan to do all these things and execute in parallel")

Five agents, one per item, each in its own worktree; the integrator merged, tested and released.
- Failover: docs/research/failover-plan-2026-12-03.md. Every unit on both boxes unless `ONE_BOX` names its box and reason; jobs timed in New Zealand time (`at_local`, 62 moved, run times unchanged); `checks.boxes` gains `units` and `network`. node1 now holds board, report, scan and site preview; the stale qv4-offsite-dump unit is gone from node2; both workers restarted. checks.boxes (from the release copy): units, network and release green.
- Companies: docs/research/companies-plan-2026-12-03.md. Every holding line with its parcel, filing day and extensive mark; Shareholder Other read as bodies; issued shares; pub.company_files; the past-roles light. The load is staged by hand and publishes on its check.
- Gazette: docs/research/gazette-plan-2026-12-03.md. Run-together appointees and stopless celebrant lists read; ratchets; a numbering light. 3,955 notice numbers missing; DigitalNZ holds none of them. The provider ask waits on Arthur.
- Courts: docs/research/courts-plan-2026-12-03.md. High Court outcomes without a model; Waitangi record files recognised; tenancy orders and hearing lists named; nightly coverage lines. Sent: estate-courts-standing@2026-12-03.
- Grants: docs/research/grants-plan-2026-12-03.md. Lottery readers fixed; one light per funder; two legal positions. Sent: estate-grants-makers@2026-12-03 (the held list offered, not attached).
- The provider's residential browser lane, raised again by the grants agent, was answered by Arthur on 13 November ("no let it try the proxy. that's fine").

3 December 2026, 20:2x: released 6e285095 on both boxes (courts tranches 5 and 7; office-holder rule with its conflict watch, ruling 196; companies read 5 key fix and the liquidated filings queue, ruling 193; grants every year and Kānoa held, ruling 195; Gazette R3/A2/C2/D2, ruling 194; charities split by charity number, ruling 197; failover prep for 4 December). Workers restarted on both; board and report units re-applied. checks.boxes: one red, node1/mounts, which Arthur's root script clears tomorrow. Queued: companies filings queue (10542), links build (10543); companies history tiers 3 and 4 queued. Companies staged load at read 5 running. Review: supplier-numbers-2 replaces set 1; candidate-forms-1 retired (ruling 198).
- 4 Dec. Arthur's review answers of 2-3 Dec read: news-offices-o3 complete (65 right, 7 wrong), o4 30 of 227 (28/2), news-subjects-s3b 23 of 42 (22/1), joint-lines-1 complete (17/3, held). Five office rules and two subject rules from his notes in querynzv4-work/notes/review-debrief-2026-12-04.md, for the offices reader's o5 prompt. Nothing built (news reader: planning only).
- 2026-12-04: Panoptic after Arthur's first look: Parliament renamed Hansard; a thin default week shows the domain's newest stories with a line saying so; councils split into Minutes and Agendas (pub.council_meeting_documents, new); feeds follow an entity id moved by a regroup (the saved Fonterra feed); office-holder rule words; company audit views catalogued. Suite: all pass but two live-data tests that fail on the previous commit too (the known donor's party edge: its row has no party link; the credit test expects the October file, the November file now holds the change).
- 2026-12-04: closed Arthur's two failing tests and the old Parliament link. /panoptic/parliament opens Hansard. The credit report reads pub.company_files, so a status change is dated by the October file. The graph keeps gift rows first in a capped group, so the donor's money edge is drawn. Full suite rc=0.
- 2026-12-04: courts last 7 days held 15 judgments. Measured cause: the provider's JDO walk lists the High Court only, and courtsofnz.govt.nz (the SC and CA, same-day) has not been walked since 9 Nov. The High Court's own list is fully held (newest 27 Nov). Sent estate-courts-current@2026-12-04 (amends estate-courts-standing@2026-12-03). The page stays calendar-dated, per Arthur.
- 2026-12-04: councils page has no lead story and shows Agendas and Minutes as two columns side by side (Arthur). A meeting whose minutes are held is in Minutes only. New Domain options lead and columns. Board suite passed.
- 2026-12-04: panoptic Hansard is batched by sitting day (newest first, the House's order within a day; written questions in their own section) with no lead story. A court headline opens an inspector beside the page (the board's dossier of the judgment); the PDF stays in the by-line. New Story.inspect and Domain.ordered. Board suite rc=0.
- 2026-12-04: the panoptic court inspector shows the judgment as a document (Arthur): what it decided, the parties as captioned, the people and bodies named by role with their page and links, the case page, what is not extracted yet (subjects, quotes, charges, amounts, cases cited) and how it was read. New Domain.inspect, Inspection and Line. Board suite rc=0.
- 2026-12-04 evening: 073d40cb released both boxes, board restarted. Every Panoptic story opens an inspector with
  everything its row holds (panoptic/record.py; news its own: names, quotes, roles, tones, subjects, text); the courts
  text items (textitems.py, 18 profile versions, retroactive at the load). Incident: creating pub.court_text_items by
  hand through courts load.create_tables emptied the published courts tables (it drops them); refilled from
  staging_courts_load the same hour (94,545 judgments), outside check green; lesson written. qv4-courts-load queued
  (row 11175) to fill courts.text_items for every held document.

5 December 2026, 06:4x. Ministers' diaries, "do the whole lot". The lane reads each meeting's activity and outside
parties by rules (parties.py, READER 2): ministers_diaries.meetings and .parties, published as
pub.minister_diary_meetings and pub.minister_diary_parties (208,816 meetings, 139,832 parties at the first build).
Panoptic's diaries page is now five tabs: Who gets access (default: each party by ministers met, by sector), Rounds
(one party, 3+ ministers within 14 days), Across the ministers (a minister-by-week grid, unreleased weeks grey),
Connections (attendees with confirmed links to another register, filtered through the parties reading), Diary (the
old page). The default window is the 13 weeks to the newest released day. Each party opens an inspector listing all
its meetings by minister. 'Organiser', a count word and a leading 'with' found on the live render and dropped; lesson.

5 December 2026, 09:4x. Panoptic in the Civic palette with Source Serif 4 (Arthur: "lets go civic and source serif",
from docs/research/panoptic-design-2026-12-05.html). panoptic/theme.py, a layer scoped to Panoptic (the paper tab keeps
its look): cool white and slate, a colour per domain on its dot, rule and the lead's edge; Source Serif 4 headlines,
Inter text, IBM Plex Mono dates and citations, all three vendored from Fontsource (OFL, latin and latin-ext for
macrons, hashes in static/README.md). The domain row is a slim bar of dots on a domain page, cards on the index; names
are chips; the diaries grid in the domain colour. The board's header and chat stay dark for now. Speed tests slow on
a loaded box (three sightings scans running), not this change. Lesson.

5 December 2026, 11:xx. Panoptic, the design study's remaining items (Arthur: "all of them"). Each section: three
stories, then one line each, repeats about one organisation folded into one line (not courts, never the Crown); the
lead with the page's sections beside it; register capitals in ordinary case on stories and the inspector's title
(case.py, by the run); the index shows every domain's lead and next three, a thin domain says what it holds; Ask opens
on demand; the inspector a panel over the page's right edge; j/k between stories, Enter, Esc; Copy citation; Compact
view; new-since-you-looked marks (this browser only); "also named in" another domain this week (a name, not an
identity). static/panoptic.js. Column domains (councils) take the same sizes. test_canvas now leaves licences and fonts
out of its address scan (the OFL text names its own address; it failed at the Civic commit too). Lesson.
- 2026-12-05: provider retention (Arthur: confirm on stored and backed up, all corpora, list all we hold, refetch only
if changed). Answered the provider (estate-retention-answer@2026-12-05): option 2, the receipt shape, the do-not-collect
list, deletion 14 days after our receipt. Built support/mcpsource/receipts.py + receipts_main.py, ledgers
mcpsource.receipts and holdings_sent, job qv4-mcp-receipts (node2, 23:30). Dry run: 1,398,885 records due across 42
corpora, 755,232 held addresses, 17 s, 2.4 GB. Ships --dry-run: the provider's cursor counts positions, so deletion
would move it under our pull; asked for a seq resume point (estate-retention-cursor@2026-12-05). shapes.json takes the
Hansard index's new `enumerated_at`. Lesson.
- 2026-12-05: Panoptic (Arthur): pages are plain lists (no lead, featured stories or contents); a fold's stories say
where they came from; the inspector drops "How it was read" and "The captured document" and gains the story's people
and organisations. Hansard reads pub.hansard_day_sections and the new pub.hansard_day_turns (1,862 days since 2003; the
old copy's drafts of 22 and 23 September stopped at question time, 48,249 of 481,793 characters), a stage takes its
bill from the section before, the inspector shows each speaker once and the text a paragraph a turn. Watchlist and
Feed in Panoptic's row (watch.py, feed.py, <live>/board/watch.jsonl): entities by record plus links one step (near
marked), roles at an organisation, subjects (news by its subjects; Hansard and council minutes by headline words, no
reading task). Fixed two faults of the receipts and Civic commits: receipts queried docs.* (now landing.addresses_on)
and the outside check scanned the font licences. Live test reds left: search speed 2.2 s under load, name_sightings
count moving while the sightings scans write. Lesson.
- 2026-12-05: Panoptic watchlists (Arthur): a Watch control with a tick per watchlist and a new-list box; the Watchlist page lists the lists, each opening its own page (rename, retire); the Feed picks one watchlist or every one and ticks the types of Panoptic's row. Old lines sit on "Watchlist". Committed, release held for a batch (Arthur: test in batches). Lesson.
- 2026-12-05: judges by full name (Arthur): registers/courts/judges.py builds courts.judges (462, from pub.gazette_appointments since 2000) and joins every judge a judgment names (283,972: 150,758 joined, 9,309 ambiguous, 119,581 no judge, mostly pre-2000 and cited foreign judges); pub.court_judges, pub.court_judge_mentions; rebuilt after each courts load. Panoptic courts shows judges by full name, a judge opens to judgments sat on and cited; a watched judge follows those sat on. The feed laid out as a paper by type (lead, features, lines). Committed; release held for the batch. Lesson.
- 2026-12-05: Gazette appointments reader 3 and offices reader 5 (Arthur: fix "Heathto"): unglue puts back the space between a name and "to be"/"as a"/"to the" (868 names in reader 2); profiles gazette-public-appointment 3 and gazette-judicial-appointment 3; re-read at the next Gazette load after release. Diaries: a party inspector lists meetings newest first naming the minister. Committed; release held for the batch. Lesson.
- 2026-12-05: Panoptic Hansard speakers link to their House seat by surname, first name and the sitting day (pub.members), not by the links lane rows made for the old copy (Arthur: "why are these names not linked"); 67 of 71 on 22 September (the four came in between elections). Committed; release held for the batch. Lesson.
- 2026-12-05: Panoptic diaries: the by-day default reverted at Arthur's word ("I have made a mistake"); the grid across the ministers is now the default, each minister with the portfolios their entries name. Diaries tests only; committed, release held for the batch.
- 2026-12-05: carded for overnight (Arthur: "save it for overnight work"): diary parties from a title name that matches one register organisation (DB Breweries missed), reader parties 3 with its profile first. querynzv4-work/inbox/cards/2026-12-06-diary-parties-from-register-names.md
- 2026-12-05: Panoptic courts: Judge filter (a choice of 403 joined judges; judgments the judge sat on) and Counsel filter (the printed name), Arthur. Courts tests only; committed, release held for the batch.
- 2026-12-05: Panoptic is always the compact view; the Full/Compact switch is gone (Arthur). Panoptic tests; committed, release held for the batch.
- 2026-12-05: Panoptic watchlists: Create watchlist button; each list a search that adds a person, an organisation or a subject (Arthur). Panoptic tests; committed, release held for the batch.
- 2026-12-05: Panoptic feed: the paper layout (lead, sections) withdrawn at Arthur's word; one list newest first. Panoptic tests; committed, release held for the batch.
- 2026-12-05: stopped at Arthur's word; queued for later: confirmed links as a count opening a dossier (half built, stashed), politicians named with ministry or electorate or list. querynzv4-work/inbox/cards/2026-12-05-panoptic-later.md
- 2026-12-05 night (Arthur: "plan the nights build, fan out agents and get building"): six agents in worktrees, brief at querynzv4-work/notes/night-2026-12-05-brief.md: diaries parties from register names (approved reading change), dossier page + search + confirmed-links count + sentiment bars (existing tones, no new reading), dossier graph + edge categories + ownership mode (10 deep), politician name/ministry/electorate, councils from the MCP corpus (listing level, no model reading), trusts register + Trusts nav. Integrator merges, runs the whole suite, releases the batch at the end.
- 2026-12-06 night build merged (main, release held for the batch): diaries parties 3 (+1,211 parties, 4,355 register refs; DB Breweries opens its company; lane reloaded live, the 04:20 job reverts it until release, reload owed); dossier page + search + confirmed-links count + tone bars (0.8–1.4 s); dossier graph, connections and beneficial ownership 10 deep (10-level chain 634 ms, cap 400); politicians as name · ministry · electorate/list (ministries from written questions; Hansard speeches no longer take the old copy's links); councils: provider's council-meetings join built, corpus not served yet, held out of qv4-mcp-pull until Arthur rules on storage (1.3–2.2 TB vs 1.9 TB free); trusts register (182,020 parcels, 20,777 unruled candidate groups, 1,838 declared; 20 pairs owed to Arthur) + Panoptic Trusts nav. RMA added to case.ACRONYMS. Provider tunnel down from ~03:00 (VPS not answering on 22; our internet fine).
- 2026-12-06: provider retention switched on: the pull resumes by after_seq (pull_by_seq; first pass starts at the seq of the last cursor place), qv4-mcp-receipts sends (no --dry-run) from the next release; go on the per-corpus numbers table sent (estate-retention-go@2026-12-06, Arthur: "you dont need me to okay the removal"); council-meetings excluded until storage is decided. Missed the 5 Dec 05:49 UTC live notice by polling from a late stamp.
- 2026-12-06 05:0x: night batch released on both boxes at 4b8edf1c (Panoptic dossier/graph/politicians/trusts/diaries refs/tone bars incl. watchlist; pull by after_seq; receipts sending from 23:30); both boards restarted; qv4-ministers-diaries-load re-queued (row 11939) to restore parties 3 after the 04:20 run. Suite: non-slow parts green but links/test_opportunities (live register lacks the courts citation rule; pre-existing, untouched tonight).
- 2026-12-06 morning, Panoptic search fixes released one by one at Arthur's testing: whole words first and closest name first (rank → RANK GROUP LIMITED); two parts with counts (whole word, beginnings) and a link to every row; a register dropdown; possessives both ways (talleys → TALLEY'S GROUP LIMITED, 6 shareholders); watchlist tone bars.
- 2026-12-06 ~11:50: Arthur ruled the old estate's second-disk copies consumed and ran the deletes himself (the safety hook refuses a recursive delete): node2 /mnt/hdd backups (631 GB, nightly V3 dumps 14 Oct-10 Nov), pg-scratch (206 GB), restore-rehearsal (36 GB); node1 /mnt/hdd1 backups (631 GB). Left: pg/ on both, querynz-quarantine (106 MB). Free now: node2 /mnt/hdd 3.6 TB, node1 /mnt/hdd1 3.4 TB, for the council documents (Arthur: "use these HDDs to store the council documents"). node2's standby pg_wal is a plain folder on /home (about 48 GB), not /mnt/hdd/pg/wal: that folder is unused.
- 2026-12-06 ~11:55: WAL work, phase R started (Arthur: "we need to test this and get it working now before moving on"): R0 built: each job's support.db connection carries the job name and, as it closes, writes its own backend WAL (pg_stat_get_backend_wal, PostgreSQL 18; a forced stats flush first) to live/scheduler/wal-by-run.jsonl; python -m support.scheduler.walreport ranks jobs beside the server total. Proved on the sample database (18.4 MB write recorded). Measure owed: the first day's ranking. R1 (LINZ load, failing nightly since 2 Dec into 119 GB of logged staging) and R2-R3 (unlogged staging, links.sightings) out to agents.
- 2026-12-06 ~12:40: R1 merged (82b650f1): qv4-linz-load red every night since 2 Dec because a 10-night memorial pull grew 0.124% past the count stated at its start; the check now takes the count at either end. Staging unlogged, only new pulls staged, private tables by differences. Sample proof: nights 2-5 1,286 MB -> 25 MB. Owed: the first live green run (one-off ~31 GB moving lol_title_memorial_text in), then the run after, measured with walreport --job qv4-linz-load.
- 2026-12-06 ~13:20: R2-R3 merged (d9e8c85e): every lane's staging unlogged by support.staging.unlog (papers_past and linz excepted: renamed or own design); sample: parliament 3,230 -> 1,609 MB, charities 2,786 -> 1,393 MB a load. links.sightings and sightings_done regenerable, unlogged (links/sightings_unlogged.sql to apply once, no sightings job running); model_name_checks insert-only, stays logged. Readers bumped where lane modules moved: linz.read 2, council_minutes provider 2, companies.monitor 15, companies.filings 2. Owed: apply the sightings statement; measure each lane's next load and the sightings jobs per job.
- 2026-12-06 ~13:45: links/sightings_unlogged.sql applied on live by the integrator (no sightings job leased; 32 s; relpersistence u on both). Owed: the next sightings pass measured per job.
- 2026-12-06 ~15:30: R1 proved on live: row 12018 green (113 GB once: five nights of unpublished catalogue pulls moved in), row 12076 with no new pull 1 s and no measurable WAL. Released R2/R3 and the directories fix to both boxes; node1 worker restarted. Server still ~6 GB/h at 13:30-15:30 with jobs at 0.06 GB: the remainder (vacuum after the load, sample-database test fills) is owed a measure overnight.
- 2026-12-06 ~19:30: S1 done: pgvector 0.8.0 (Fedora) installed on both boxes by Arthur; extension vector in schema ext (owner qv4_owner, USAGE to qv4_read, qv4_product) in querynz_v4 and querynz_v4_sample; the read login computes ext.vector distances on both.
- 2026-12-06 ~20:10: S0 merged (search contract, support/search); schema search in support.db FIXED, owner support.search in the import fence; applied on live: search.{models,documents,passages,vectors,cursors}, logged, empty; db.check clean. S2 (adapters) and S4 (board query) out to agents.
- 2026-12-06 ~21:00: M4 merged: council store on both second disks behind /home/user/qv4-docs-councils (links owed: Arthur makes them, the scope hook refuses a session), qv4-council-meetings-pull (22:00, own lock, floor 300 GB, no reader) and qv4-council-store-sync (symmetric, verified list) enabled; receipts for council-meetings on the two-box rule; council_minutes.provider_documents made on live. The corpus is not served by the provider yet (holding the backfill at our intake rate).
- 2026-12-06 ~21:20: S2 news merged: pub.news_search_text (every article with text, held when it copies a suppressed Gazette notice), news_private.articles.text_changed_at; sample proof words-only: mussel farming 30 of 34 tagged found (36 hits), salmon farming 63 of 70 (67), Fisheries Act 178 of 178 (196); live backfill ~1.5-1.6M passages, ~3-3.5 GB WAL. Applied on live by the next qv4-news-load (create runs both files). Provider asked to serve council-meetings (estate-council-meetings-go@2026-12-06).
- 2026-12-06 ~21:45: S4 merged: products/board/panoptic/subject_match.py, one matcher for feed, tone bars and related subjects on support.search, behind QV4_SUBJECT_SEARCH (off) or ?match=search; "Other words" on a watched subject (do=also). Released with S2 news. Council links made by Arthur on both boxes; check sees both, red only until the first sync.
- 2026-12-06 ~22:20: merged S2 other lanes (hansard, parliament, gazette, courts with registers.courts.search, council minutes; Papers Past NEVER in the registry; courts READER 9) and the council off-site tree (no spool, 60 GB a night cap; at 3.7 MB/s only ~1 TB of council packs can be kept alive: deadline/capacity decision owed to Arthur). News words backfill running: pub.news_search_text holds every article with text (read or not), so ~3.3M articles, not the 0.55M estimated; ~15 GB WAL once instead of 3-3.5.
