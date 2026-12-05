# One topic goes by many subject names, so a watched subject misses articles about it
kind: finding
state: open
use-case: -
session: integrator
opened: 2026-12-06

Arthur, 6 December 2026: a "mussel farming" watchlist showed one article over the past month (the NZ Herald, 5 December,
"Mussel farms in Māui dolphin habitat fast-tracked despite Conservation Minister's warning"), while Google found The
Press as well. Arthur: "let's card this for deep subject development. you will need to do some research into how subject
tagging works".

What was found. The Press article, "Court overrules council on mussel farm in Marlborough's 'Ming vase' coastline" (30
November), was captured and read. The news reader tagged it "marine farming", "aquaculture management areas", "fishing
and aquaculture" and "the environment court ruling on the waiua bay mussel farm", never "mussel farming". A watched
subject matches an article only when every one of its words is in one of the article's tags (panoptic/feed.py
`news_hits`, panoptic/related.py, panoptic/tones.py `subject_counted`), so "mussel" and "farming" never meet in one tag.
The provider holds no other Herald article about mussels in the month except a recipe; if Arthur's Google hit is
another Herald article, it is a capture gap and goes to the provider.

The same topic named several ways, as seen in the related-subjects panel the same day: "the fisheries amendment bill"
beside "fisheries amendment bill"; "the fisheries act", "the fisheries act 1996" and "fisheries act"; "the 2026 general
election" beside "the 2026 new zealand general election". The subject names are made freely for each article
(registers/news/subjects.py: specific subjects named by the pass, with the article's own words; the broad ones the
read's IPTC labels), and nothing joins two names of one topic.

Research owed before anything is built:
1. How tagging works end to end: the subjects pass's prompt and schema, its gate (words, inferred), the broad IPTC
   labels, `pub.news_subjects` (subject, said, broad), the `subjects_key`, and which reader version tagged which articles.
2. Measure: how many distinct subject names there are, how many fold together under simple rules (a leading "the",
   "new zealand", a year), and how many need meaning (marine farming / mussel farming / aquaculture).
3. Options, each with numbers and examples for Arthur: matching a watched subject against the headline and opening as
   well as the tags (no re-reading); a subject register that groups names under one topic (by rule, by embedding on the
   boxes, or by the model), with a parent topic above the specific ones; the article's own words (`said`) searched too.
4. Any change to the reader or a pass over the articles is a reading task: the reader profile is updated and Arthur is
   told before it runs (his standing rule, 5 December 2026).

Nothing built. The board's subject matching stays as it is until Arthur rules on the options.

6 December 2026: research done (Arthur: "please do some deep research into subject analysis for cases like this"). Report: /home/user/querynzv4-work/reports/News subject tagging methods.md; notes beside it in research_notes/. Measured: 634,571 specific names, 79% once; simple folding merges 9.4%; tag recall on headline/opening samples 34% (mussel farming), 40% (salmon farming), 54% (Fisheries Act); the live subjects prompt is s1; 36,895 reader 4/5 articles carry no specific subject; the three board matchers disagree. Recommended: a reviewed subject register (names, parents, children) with raw tags mapped onto it, and each watch also a local hybrid search with a scoring model; staged, stages 1-4 no reading task. Waits on Arthur.

6 December 2026: the subject-tag work is parked on Arthur's word (idea card a-subject-register-the-news-reader-chooses-from). This card stays for finding a watched subject's articles by search: a full-text keyword index over the news first (no reading task), vector search after with his word. Nothing built.
