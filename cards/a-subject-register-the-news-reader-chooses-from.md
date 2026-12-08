# A name in a document is resolved by its context; a subject register is kept for discovery and counting
kind: finding
state: parked
use-case: -
session: integrator
opened: 2026-12-06

Parked by Arthur, 6 December 2026 ("tags are too much. let's card them and park the card"); unparked 8 December 2026
with its linking purpose ("unpark the subjects card and add the linking purpose"); rewritten on his word ("yes rewrite
the card that way"), then checked for problems and made conservative on his word: "let's adopt a conservative approach.
this is useful if we can make it work but we dont want to accidentally pollute our links. we need to be able to turn it
off and we want a conservative version and a more aggressive version".

## The purpose

Subjects were first meant as evidence for resolving who a name in a document is (Arthur, 15 November 2026: "we need to
use article wide themes like the horsefarming example ... as a tool for correlation"; 25 November: place and name
rarity "are corroboration. like the thematic corroboration we have discussed with the news articles"). Almost every
cross-register link is near because only the name agrees; the document's context is the missing second agreement.
Corroboration, never a link alone. Prominence never scores.

## Safety first (Arthur's conditions)

- **Nothing pollutes the links.** Context-resolved ties are written to their own table (a `context_ties` beside
  `links.news_ties`), each carrying its mode, rule version and evidence. They never enter `pub.links`, never make or
  merge a group in `pub.groups`, and never feed the lists of things tied to a candidate (no feedback loop: errors
  cannot compound across links builds).
- **An off switch.** One setting turns it off. Off, every reader (feeds, Panoptic, dossiers) sees exactly today's ties,
  and the table can be wiped and rebuilt (regenerable). A consumer reads it only through one view that is empty when
  the switch is off.
- **Two modes, each its own rule version, built side by side so they can be compared:**
  - **Conservative** (the default when on): a candidate wins only when it has at least two independent pieces of
    specific evidence that no other candidate has; each piece is a confirmed tie within the candidate's own group (a
    company number, a trading name, a co-director with a rare name, a farm or vessel); evidence older than ten years
    before the document's date does not count; no meaning similarity; never on allegation articles (crime, courts,
    charges); a tie it makes only ever upgrades a "possible" to "tied", never overrides an existing tie.
  - **Aggressive**: one specific piece of evidence plus agreement of place or meaning similarity above a threshold
    set from judged pairs; dated evidence weighted, not cut off; may also challenge an existing name-alone tie (marks it
    "contested", never removes it); still never on allegation articles.
  - Each mode's output is shown apart (labelled conservative or aggressive) until Arthur rules that one may stand in
    feeds and dossiers.
- **Hard limits in both modes:** only a printed name is ever a candidate; an unnamed or suppressed mention ("a man who
  cannot be named") is never resolved (limit 16); a candidate's profile carries no home address (limit 15); embedding
  candidate profiles is a reading task (profile updated, Arthur told first).

## Problems found when checked (8 December 2026)

1. **Withdrawn (a wrong check, 8 December 2026):** the first count searched `entity`, an id, not the name. Measured on
   the name: "The Warehouse" is read 956 times; 944 are tied to THE WAREHOUSE LIMITED (one group, correct), 76 are
   possible (2 or 3 candidates). The Warehouse is not a hard case for this card; the 76 are.
2. **The right candidate is often not offered.** links/news.py matches a news name only against grouped entities;
   12,257,893 of the 17,905,416 rows the links work on (68%) are in no group, so a person known only as an ungrouped row
   is no candidate.
3. **"Tied" is not safe either.** 952,005 news names are tied by name alone because exactly one group carries the name;
   a namesake outside the registers, or an ungrouped row, is tied anyway. The approach must check these too, not only
   the 4,247,241 "possible".
4. **Richness bias is prominence by another route.** A candidate with more companies and co-directors offers more to
   find and a richer profile to match. Evidence is scored against the chance of the co-mention by coincidence (how
   common each named thing is in documents), never counted.
5. **Evidence that is itself a name.** "John Smith" beside "Smith Holdings" is two ambiguous names, not two pieces of
   evidence: only specific items, and only ties already confirmed within the candidate's group.
6. **Feedback loop:** see "Nothing pollutes the links".
7. **Suppression and allegations:** see the hard limits and the allegation exclusion above. A wrong tie on a crime or
   court story is the worst harm, and context makes a wrong tie look convincing.
8. **Time:** register ties carry their dates; old ones count less (conservative: not at all past ten years).
9. **Profiles at scale:** only for the candidates of actual mentions, never every register row.
10. **Measurement:** 20 judged pairs cannot tell 95% precision from 99%. Each mode is judged on a larger set (at least
    100 pairs, drawn across candidate-set sizes) before any of it is shown, and the aggressive mode's threshold is set
    from those judgments.

## The order

1. ~~Why The Warehouse never reaches the news reading~~: it does (problem 1, withdrawn).
2. **Offer ungrouped rows as candidates** and recheck the name-alone ties (point 3), reported as counts before any
   change to what is shown.
   Measured 8 December 2026 (2,093 news names tied or possible by name alone, a block sample of links.news_entities;
   "ungrouped namesakes" = links.rows of the same kind carrying one of the name's keys and in no group):

   | Kind, status | Names | With ungrouped namesakes | Median ungrouped rows | Ungrouped in 2+ registers |
   | --- | --- | --- | --- | --- |
   | person, tied | 173 | 146 (84%) | 4.5 | 105 |
   | person, possible | 1,706 | 1,702 (100%) | 149 | 1,646 |
   | organisation, tied | 195 | 168 (86%) | 92 | 140 |
   | organisation, possible | 19 | 19 (100%) | 106 | 19 |

   Upper bounds: a person matches on first-and-last-name keys, which also catch other people; an ungrouped row may be
   the same person's or company's other record (a holding row) rather than a namesake. The sample over-weights
   "possible" (block sampling).

   Distinct bodies, same sample (8 December 2026): the ungrouped rows are mostly mentions, not bodies: written
   questions 32%, parliament documents' people 23%, Hansard speeches 21%, Hansard people 6%, court people 6%, Beehive
   people 5%, LINZ owners 3%; 54% are an MP's rows. Rows cannot be counted as namesakes (lesson: a namesake count
   means something only where each row is one body). The bound that holds is the middle name (a middle that differs =
   two people): a "possible" person's ungrouped rows carry a median 14 different middled full names (14 or more
   people); a "tied" person's a median 1, and 110 of the 146 have an ungrouped row with the same full name.
   Consequence for this step: ungrouped rows are offered as candidates only from views where a row is one body (a
   company, a director, a shareholder, a title owner, a register entry); a mention row (a speech, a question, a
   court party, a diary attendee) is never a candidate, it is another name to resolve.
3. **Things named together**, conservative mode first, behind the switch, judged on 100 pairs.
   Built 8 December 2026 on Arthur's word ("do it. we just dont want to conflate these connections with registry
   entries"): `links/context.py`, conservative@2, into `links.context_ties` alone, every row `basis = 'article
   context'`, read only through `pub.context_ties`, which is empty while `links.context_switch` is off (it is off).
   Evidence: the candidate's own director and shareholder rows, ended no more than ten years before the article;
   pieces counted by the thing the article names (conservative@1 counted by company and let one mayor count twice:
   446 settled, then 235). Over 431,502 possible person names in non-allegation articles: 5,632 have any piece,
   5,348 one piece only, 49 evidence for two or more candidates (left alone), 235 settled.
   Review set `context-ties-1` (90 questions, `links/context_review.py`) is on the board's review tab. Known weak
   case in it: a market round-up that lists a company's share price beside a board appointment elsewhere.
4. **The aggressive mode**, then **meaning similarity** inside it, only if step 3 leaves enough unresolved to justify it.
5. **Explicit subjects** only where a register is specific (a charity's sectors and purposes; a tender's UNSPSC
   categories).

Test cases: The Warehouse's 76 possible mentions (2 or 3 candidates); names that are something else (Hamilton the city or the person, a
racehorse named after a person).

## The subject register (discovery and counting)

Report: /home/user/querynzv4-work/reports/News subject tagging methods.md, stages 2, 3, 7, 8. A reviewed register of
subjects, each with its preferred name, its other names, and its broader and narrower subjects ("mussel farming" under
"aquaculture", "marine farming" another name); every raw tag mapped onto it (a table, no re-reading); then the reader
choosing from it with a "propose a new one" for review. Not a step linking waits on: people have no subjects in any
register, companies' industry codes are coarse and self-declared, and the vocabulary is months of review. What it
serves: the related-subjects panel, counts and trends, whether a document is about a subject or mentions it, subjects no
single word names. Measured 5 December 2026: 634,571 names, 79% used once; spelling rules merge 9.4%; tags reach 34-54%
of the articles whose headline or opening names a sample topic. Re-reading the 36,895 reader 4/5 articles with no
specific subject, and replacing the live s1 subjects prompt, belong here. Every re-read is a reading task: the reader
profile is updated and Arthur is told before it runs.

Finding a watched subject's articles does not wait on any of this: that goes to search (card
one-topic-goes-by-many-subject-names-so-a-watched-subject-misses-articles).

## Parked, 8 December 2026, and the role-based approach measured

Arthur: "park it and lets go with the role-based approach". Review set context-ties-1 retired unanswered to done/;
`links.context_ties` kept (regenerable) with the switch off.

Role-based, measured on 1,500 sampled "possible" person names (a block sample; readings opened by key): 305 in
allegation articles (left out); 523 no role; 311 a role with no organisation ("coach", "minister"); 237 a role at an
organisation not tied to one register entity; 23 at a council, ministry or club; 97 at a company on whose register
nobody of the name stands (a chief executive, a manager); 4 settled (one candidate a director or shareholder of the
company the article gives the role at). About 0.3%: no better than the context rule. The roles named most are
minister, executive, director, manager, chair, coach, leader, mayor, councillor.

What the two measures say together: most "possible" people in the news are not any of the register people who
share their name; the registers hold namesakes, not them. The lever that follows is the other way round: evidence
that a news name is none of its candidates (a role at an organisation no candidate has any record at), so that a
"possible" tie stops counting toward a register person. Not built; Arthur's call.
