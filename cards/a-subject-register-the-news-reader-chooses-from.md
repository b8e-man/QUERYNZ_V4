# A name in a document is resolved by its context; a subject register is kept for discovery and counting
kind: finding
state: open
use-case: -
session: integrator
opened: 2026-12-06

Parked by Arthur, 6 December 2026 ("tags are too much. let's card them and park the card"); unparked 8 December 2026
with its linking purpose ("unpark the subjects card and add the linking purpose"); rewritten the same day on his word
("yes rewrite the card that way") after the integrator's view: the purpose is right, but a subject register is not the
way to serve it.

## The purpose

Subjects were first meant as evidence for resolving who a name in a document is (Arthur, 15 November 2026: "we need to
use article wide themes like the horsefarming example ... as a tool for correlation"; 25 November: place and name
rarity "are corroboration. like the thematic corroboration we have discussed with the news articles"). That is the gap
the links have: almost every cross-register link is near because only the name agrees (8 December 2026: 926,949
company-to-LINZ owner links, near; across registers LINZ confirms only 782 court-to-title links). The document's
context is the missing second agreement. It is corroboration, never a link alone: each links rule names the
combination it needs, counted by tier ([[corroboration-by-tier]]), measured and judged by the links method (20 pairs,
Arthur rules). Prominence never scores.

## Why not a subject register for it

- The register side is thin: most rows to resolve are people (directors, owners, donors), and no register gives a
  person a subject; one taken from their companies blurs across many companies.
- Companies' industry codes (BIC) are self-declared, often missing or stale, and coarse: "mussel farming" in an article
  against "agriculture, forestry and fishing" on a company is weak evidence.
- It needs one vocabulary on both sides: 634,571 free subject names curated into a reviewed hierarchy and every
  register's codes mapped onto it, months of review before one link improves.
- Of the six kinds of evidence in docs/research/news-reader-plan.md ("Correlation"), subject agreement is the weakest;
  things named together, place and time are more precise and need no vocabulary.

## The approach, in order

1. **Named together.** For each candidate row, what the registers tie to it: co-directors and co-shareholders, its
   companies and theirs, trading names, a charity's officers, its titles' land districts, a farm or a vessel (the horse
   farm case, widened). Found in the same document, each is evidence. No model, no vocabulary. Built and measured
   first.
2. **Meaning similarity.** The estate already embeds every document passage (support/search, bge-m3). Each candidate
   row gets a short text profile built from its registers only (its name, its industry code's words, a charity's
   purpose, its companies, its directors' other companies, its places), embedded with the same model. The similarity
   between the passage around a mention and each candidate's profile is the thematic evidence, with no vocabulary to
   maintain. Embedding the profiles is a reading task of the registers: the profile is written and Arthur told first.
3. **Explicit subjects only where a register is specific:** a charity's sectors and purposes; a tender's categories
   (UNSPSC codes, fine-grained). These match a document's words directly.
4. **The subject register** (below) stays for discovery and counting, not as a step linking waits on.

**Test case: The Warehouse.** Its name is too common to anchor and "retail" fits it loosely. Measure how many of its
current news near links steps 1 and 2 settle, and how many they settle wrongly, by 20 pairs through the review tab,
before any further build. Then the same for names that are something else (Hamilton the city or the person, a
racehorse named after a person).

## The subject register (discovery and counting)

Report: /home/user/querynzv4-work/reports/News subject tagging methods.md, stages 2, 3, 7, 8. A reviewed register of
subjects, each with its preferred name, its other names, and its broader and narrower subjects ("mussel farming" under
"aquaculture", "marine farming" another name); every raw tag mapped onto it (a table, no re-reading); then the reader
choosing from it with a "propose a new one" for review. What it serves: the related-subjects panel, counts and trends,
whether a document is about a subject or mentions it, subjects no single word names. Measured 5 December 2026: 79% of
names used once; spelling rules merge 9.4%; tags reach 34-54% of the articles whose headline or opening names a sample
topic. Re-reading the 36,895 reader 4/5 articles with no specific subject, and replacing the live s1 subjects prompt,
belong here. Every re-read is a reading task: the reader profile is updated and Arthur is told before it runs.

Finding a watched subject's articles does not wait on any of this: that goes to search (card
one-topic-goes-by-many-subject-names-so-a-watched-subject-misses-articles).
