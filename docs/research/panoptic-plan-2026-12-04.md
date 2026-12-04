# Panoptic: a plan (4 December 2026)

Arthur, 4 December 2026: "I want a new tab that has a product inside"; "this is going to be called "Panoptic" it allows
the user to click a domain - courts, hansard/councils, news, and get a newspaper like view of what is going on inside.
There will be filter controls in each"; "let's add gazette, ministers diaries, and new directors, liquidations,
insolvencies".

Status: agreed 4 December 2026. Arthur, to the seven proposed points: "paralellise the work and build it" (every
*proposed* point below is his word now). Built in parallel on the contract in `products/board/panoptic/domain.py`.

## What it is

A board tab, `/panoptic`, that opens on a row of domains. Clicking a domain opens a front page of what has happened in
that domain lately, laid out as a newspaper, with that domain's filters above it. It generalises the paper tab
(`products/board/paper.py`, news only) to every domain. The paper tab's layout, pictures and tags are reused, not
copied: one front-page renderer, a story source per domain.

## Domains and where each reads

| Domain | A story is | Reads (published tables only) |
| --- | --- | --- |
| Courts | a judgment or decision: who against whom, court, what was decided | court_judgments, court_judgment_parties, court_documents, court_cases |
| Parliament | a sitting day's debates, a speech, a written question | hansard_days, hansard_sections, hansard_speeches, parliament_written_questions |
| Councils | a meeting: its resolutions, attendance and declarations | council_meetings, council_resolutions, council_meeting_attendance, council_meeting_declarations |
| Ministers' diaries | a minister's month, and a meeting in it: who met whom | minister_diary_releases, minister_diary_entries, minister_diary_attendees |
| Gazette | a notice: appointments, liquidations, bankruptcies, prohibitions, board interventions | gazette_notices and its typed tables |
| Companies | a new director, a liquidation, an insolvency | company_changes, directors, gazette_liquidations, company_insolvencies, insolvency_companies |
| News | an article | the paper tab's source (the read news) |

*Proposed:* Parliament and councils are two domains, not one; Arthur named them together ("hansard/councils"). Adding a
domain is one entry: its story query, its date column, its filters, its headline form.

## Proposed defaults (points 2 to 7 of the interview)

2. **A story** is one document or one dated event, with a headline, two lines, the people and organisations it names
   (from the links), and the source document one click away.
3. **Time:** opens on the last 7 days; a date control steps back to any day or week, like an edition.
4. **Front-page order:** newest first within sections. The lead story is the one with the most connections to the rest
   of the estate (a judgment about a company whose director is an MP). Never by fame (prominence never scores).
5. **Filters:** every domain: date, a person or organisation, a place, a word. Per domain:
   - Courts: court, kind of case.
   - Parliament: member, party, kind of business.
   - Councils: council.
   - Diaries: minister, portfolio.
   - Gazette: notice kind.
   - Companies: event kind (director, liquidation, insolvency), region of the registered office.
   - News: publisher, subject.
6. **Clicking a name** opens it on the board, as the board opens it now.
7. **Who sees it:** Arthur, on the local network, like the board. Built to the product rules (every figure links to
   its document, a blank says "none" or "not held", no home address, no suppressed name), so it could later become a
   product on his word.

## Known now (measured 4 December, before any build)

- Gazette: 113 notices in the last 7 days (newest 2 December); 45 liquidations.
- Company changes: 1,346 in the last 7 days. Some changes carry a date after today (newest 21 December), to be read before
  the front page trusts the column.
- Insolvencies: the newest is 30 October, so the domain would show a stale front page; to be read (capture lag or
  the register's own pace) before the domain is built.
- The other domains' date columns are measured at the first tranche.

## Tranches (after Arthur's word)

1. The shell: the tab, the domain row, one front-page renderer taken out of paper.py; News moved onto it unchanged
   (the paper tab keeps working).
2. Courts and Gazette (dated documents, simplest stories).
3. Companies (three event kinds) and ministers' diaries.
4. Parliament and councils.
5. The lead-story order by connections, and the filters per domain.

Each tranche: a test of its story query, a screenshot of its front page, a commit and release.

## Services touched

The board only (`products/board`: a new `panoptic.py`, a route in server.py, the paper renderer split out). No lane,
no job, no table written. It reads published views only.

## Arthur's first look (4 December 2026)

"why are there no parliment stories? this should be hansard. Why are there no minister diaries? why are there only 12
courts stories? councils should be divided between agendas and minutes so we dont have empty stories".

What was found, measured 4 December:
- Hansard: the newest sitting held is 23 September 2026 and the newest written question 1 October; the House rose
  for the 7 November election. Whether the new Parliament has sat is asked of the provider
  (estate-parliament-since-election@2026-12-04); its debates corpus ends 23 September.
- Diaries: the newest release covers to 31 August 2026 (releases come months after the month they cover).
- Courts: about 500 judgments a month reach us, but each week fills over the following weeks as the courts publish:
  the week of 16 November holds 92, the week of 30 November 13. November's High Court count (99) is below
  the earlier months' (about 180) for the same reason.
- Councils: of 184 meetings since 1 November, 149 have no minutes listed yet; their agendas are listed.

What changed:
- Parliament is now Hansard (`/panoptic/hansard`, module `hansard.py`).
- A front page opened without dates whose last 7 days hold fewer than 20 stories shows the domain's newest stories
  (up to 120, looking back at most 400 days) and says so in one line; the tile says the newest date. Dates set in
  the bar are always shown as asked.
- Councils has two sections, Minutes and Agendas, and a "Minutes or agenda" filter. A meeting with only an agenda
  links its agenda (`pub.council_meeting_documents`, new, from the lane's listed documents); a meeting with neither
  is not a story. Agendas are listed, not downloaded or read, so an agenda story says only that it was published.
