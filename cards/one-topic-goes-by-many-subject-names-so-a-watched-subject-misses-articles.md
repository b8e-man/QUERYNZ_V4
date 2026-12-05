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

6 December 2026, the plan (Arthur: "we want this across all documents not just news but also courts, gazette, council,
hansard, etc"; "update the plan to use 1"). Nothing built yet.

Keyword search across every document, processors only, no model, not a reading task:
1. One search table for the estate, LOGGED (it replicates to the standby, so a failover keeps it; an unlogged table
   would be empty on the standby and after a crash), marked regenerable so the off-site dumps skip it
   (ops backup classes). It holds a word index per document (and per passage of a long one), keyed by document sha256
   and its reading's key, never a copy of the text: a hit's snippet is read from the reading file by key, for the few
   on screen. Withdrawn documents are left out; a new reading of a document refreshes its row.
2. Where a lane already holds its text in a table (news_private.articles, Hansard sections, council minutes bodies),
   that text is indexed in place, not copied.
3. New documents: a step after each document profile's reader writes the row. Backfill: lane by lane (news first,
   then courts, Hansard, Gazette, council minutes, the rest), each lane measured (size, build time, WAL volume) before
   the next; the readings read by key in small paced batches, off-peak, on node2 (its disk), never a scan of the store.
   The backfill's WAL is spread over days to stay inside the standby's daily budget; the index built after a lane's
   bulk load.
4. The search is the board's only: a home address or a suppressed name in a text is never shown by a product from it;
   any product applies the flags at its own surface.
5. The board's three subject matchers (feed, tone bars, related subjects) become one, reading this search; a watched
   subject may carry other words Arthur adds.

Meaning search (embedding) after, only with Arthur's word: each profile updated (a reading task), the pgvector add-on
on the database server, the backfill in one scheduled card window (one profile per card, the swap recorded), new
documents embedded on processors, the vectors regenerable and kept out of the dumps the same way.

First step owed: measure news alone (index size, build time, WAL) before anything wider.

6 December 2026, amended (Arthur: "no, we will do the meaning search straight away as part of the build"): meaning
search is built with the keyword search, not after it. In the same build:
6. The pgvector add-on on the database server (a package install needs Arthur's sudo; asked for when the build starts).
7. An embedding step (local bge-m3, the configured `embedding` profile) in every document profile after its reader,
   with the profiles updated and Arthur told exactly what each reads before any of it runs (his standing rule on reading
   tasks). The vectors sit in a search table of their own, logged and kept out of the dumps like the word index,
   one row per document or passage, keyed the same way.
8. Backfill in scheduled card windows (one profile per card, each swap recorded), lane by lane with the keyword
   backfill, news first; new documents embedded on processors as they arrive, or a card's spare slots.
9. The board's single matcher runs both searches and fuses them; a local scoring model and a cut-off set from
   articles Arthur judges decide what a watched subject's list holds.
The first measure (news alone) now covers both: index size, vector size, build and embedding time, WAL volume.

6 December 2026: workplan written, replication first: docs/research/workplan-replication-then-search.md.
