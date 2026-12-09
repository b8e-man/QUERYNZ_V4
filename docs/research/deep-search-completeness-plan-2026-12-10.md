# Deep Search: completeness, fidelity, matching (10 December 2026)

Arthur, 10 December 2026: "as long as the checks are being run that's fine we need to work on completeness, fidelity,
and matching on our end. As long as we have a plan to deal with this we are fine."

The 9 December trims are display only (`products/board/panoptic/summary.py`): every rule still runs, a check that
could not run is still `blocked` in the report and in the full report below the box. This plan is how the gaps the
customer no longer sees get closed on our side. Source: notes/deep-search-hidden-and-red-flags-2026-12-10.md.

## 0. Measure first (build, small)

Each Deep Search run records its blocked checks, the walk's omitted counts and its same-name holds; the issues tab
(`products/board/panoptic/issues.py`) ranks them by how many reports each blocked this week. That ranking orders the
work below and shows when an item is done. Today the issues tab sees register lights and the not-held list only.

## 1. Completeness: records we do not hold

| Gap | Route | State | Owed |
| --- | --- | --- | --- |
| Past directors and shareholders | NZBN interface backfill, `pub.company_lookup_roles` (card the-companies-file-holds-no-past-directorships) | 2.4% of registered companies on 3 Dec; registered about 15 Feb 2027, removed about 28 May 2027 | Report-time ask (card, part 1): Arthur's call, overnight or within minutes |
| Banned and disqualified directors | Disqualified Director Search API, each answer kept | Gazette prohibition notices meanwhile (545, 138 in force) | Arthur subscribes the key on the portal; one-page legal position (limit 9) |
| District Court decisions | JDO walk by the provider (card district-court-judgments-are-not-captured) | 1,746 citations held of 5,029 indexed | Provider replies to estate-three-gaps and estate-courts-standing |
| Registers behind | qv4-panoptic-issues, daily, five actions | Running since 9 Dec | Nothing |
| MPI enforcement, FSPR, trusts, overseas registers | One line each in the not-held list, so the issues tab carries them | FSPR and trusts dropped from the list on 9 Dec | Put them back on the issues tab (not the report) |

## 2. Fidelity: reading what we hold whole

- The walk's reach: a big network is read in part (157 companies left for one director). Raise the limit where the
  time allows, else precompute the walk nightly for every company a report has opened, so the next report reads it whole.
- Failed and closed companies of its people: follows from 1 (past roles); until then the 4,888 director rows kept on
  removed companies are read as well as current seats, each said as past.
- Removed companies in the name search: an exact name (or NZBN) still reaches a removed company; the set-aside applies
  to partial matches only.

## 3. Matching: the right person

- Same name, not confirmed: eight registered companies have a director whose name matches a live ban. Confirm or part
  each pair by the corroboration kinds (place, rarity, shared associates, middle names that differ), measured on these
  eight and twenty more by the links-rules method; Arthur rules the threshold. A confirmed match raises the red flag;
  a parted one leaves the fold.
- The same method then applies to every same-name fold in the report (courts, insolvency, Gazette).

## Order

0, then the walk precompute and the exact-name search (ours alone), then the same-name pairs to Arthur, then the
rest as the owed items above land.
