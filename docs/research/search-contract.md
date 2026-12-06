# Search, track S0: the contract, its measure, and what each track builds

6 December 2026, track S0 of `docs/research/workplan-replication-then-search.md`. The binding contract is
`docs/contracts/search.md`; the code `support/search/`. This page holds the reasons, the measure and the track briefs.

## Choices made inside what was decided

- **The word index sits in `search.passages`, not as an index on each lane's table.** A product and `support` may
  not query a lane's own schema (`tests/test_imports_one_way.py`), and a document-level index on a lane table would
  rank on a different scale from the passages the vectors need. "Indexed in place" is kept in the sense that matters
  for size and safety: the text stays in the lane's table and is read through the lane's published view by key; the
  store holds the derived word list and offsets only.
- **Adapters are declarations.** One file a lane (`support/search/lanes/<lane>.toml`) names a `pub` view and its
  columns, so the S2 agents never edit a shared file and most lanes write no code. News's view already exists
  (`pub.news_read_text`).
- **Vectors are `ext.halfvec(1024)`**: half the size and change log of `ext.vector(1024)` (measured below); recall
  at half precision is not measurably lower for bge-m3. A model or rule change is a new `models` row and a rebuild.
- **The vectors are not also kept as readings.** The bulk embed job (`qv4-embed`, ruling 50) stores vectors as
  readings in the readings store; at about 4 KB a passage as JSON several times that, a second copy of every vector
  on node2's fast drive is not worth it for something the store can make again. S3 decides with this measure: the
  embedding step writes `search.vectors` and a ledger line a document, not a reading. If ruling 50 is read to require
  the reading, that is a question for Arthur with these numbers.
- **Not indexed:** Papers Past (hard limit 17: it is searched inside the history product only), a council attachment
  until it is read (workplan M4), a withdrawn or held document.

## Measured: change log (WAL) and size per million passages

`python -m support.search.measure` (QV4_JOB=s0-proof, QV4_RUN_ID=s0-run1, ledger in the session's scratch folder):
10,305 synthetic passages in 2,501 documents of about 5,200 characters, text cut from the plan's own prose, in
`scratch_s0_search` of `querynz_v4_sample` (dropped after); each phase's own connection's WAL read by support.db's
job connection. The server compresses full-page images (`wal_compression = zstd`). pgvector was not in the sample
database, so the vectors were measured as `float4[1024]` (the size of `ext.vector`) and `bytea` of 2,048 bytes (the
size of `ext.halfvec`), random values, which compress as badly as real embeddings. A second run at 514 passages
gave the same per-passage figures within 3%.

| Phase | WAL a passage | WAL a million passages | Size a million passages |
| --- | --- | --- | --- |
| Documents and passages with their word index, no GIN (a lane's bulk load) | 1,861 B | 1.9 GB | 1.7 GB passages, 0.1 GB documents |
| GIN index built once after the load | 111 B | 0.1 GB | 0.35 GB |
| The same written with the GIN kept up row by row | 4,947 B | 4.9 GB | (GIN grows with its pending list) |
| Vectors as `vector(1024)` (float4[]) | 4,675 B | 4.7 GB | 5.6 GB |
| Vectors as `halfvec(1024)` (2,048-byte bytea) | 2,474 B | 2.5 GB | 2.9 GB |
| HNSW index on halfvec | not measured (no pgvector in the sample) | about its size again, estimated | about 2.5 to 3 GB, estimated |

**So, a million passages:** about 4.5 GB of change log for words and vectors loaded in bulk with indexes built after
(about 7 GB with the HNSW build), against 64 GB a day; about 7.5 GB on disk with both indexes. Keeping the GIN up row
by row costs 2.7 times the bulk path: S6 loads a lane's backfill with the GIN dropped and builds it after, as the
table comment says. **Caveat:** the plan's prose has a small vocabulary, so the GIN here understates a real lane's
(expect two to four times); S6 measures each lane's own. News: at about four passages an article (not measured on
the real corpus) its 517,204 read articles would be about two million passages, about 9 GB of change log and 15 GB
of disk with the vectors and both indexes, spread over nights.

## What each track builds to

- **S1 (integrator; pgvector is in, in `ext`):** run `tables.sql` then `vectors.sql` on live through the integrator
  (never from a session); add `search` to support.db's fixed schemas with `support.search` as its owner in
  `tests/test_imports_one_way.py`; grant SELECT on `search.*` to the board's login only; add pgvector to
  `querynz_v4_sample` so `apply_vectors` runs in tests; the off-site rule is already in `support/offsite/pieces.py`.
  Optional: a words configuration `search.english_nz` (unaccent before the English stemmer, so Maori and Māori meet),
  which changes `WORDS_CONFIG` and rebuilds.
- **S2 (one agent a lane group):** in your lane, publish a text view in `publish.sql` with a key, the sha256, the
  kind, the record's date, a NOT NULL change time, a state (current, withdrawn, held) and the text (a column, or the
  page reading keys in page order, or nothing for the document store's text layer). The text in it has every name a
  suppression covers already withheld; a document you cannot withhold name by name is `held`. Fill in your
  `support/search/lanes/<lane>.toml`, set `state = "built"`, and prove it on the sample: `support.search.index.run`
  into a scratch schema, counts, a few `query.search` hits read back by key. Tell the integrator the view's row
  count and average text length (S6's size). Do not write to `search.*` on live.
- **S3 (embedding; a reading task): BUILT 6 December 2026** on Arthur's word ("do the embedding pass right now";
  the profile `search-embedding` version 2, active; the vectors are the kept reading, no copy in the readings store).
  `support/search/embed.py`, job `qv4-search-embed` (contract, "Vectors"). Expected: about 55 passages a second a card
  (the old estate's bge-m3 burst on one R9700, 14 September 2026: 53 to 60 rows a second a pinned card), so 6.5 million
  news passages about 33 hours on one card, 16 on two; change log about 16 GB for the vectors (2.5 GB a million) plus
  about 1 GB for the documents' state, and the HNSW build about its own size again (12 to 15 GB). The brief as S0 wrote it:
  it runs only on Arthur's word and inside the WAL budget. Read the owed passages by key through the lane's adapter, cut by rule p1
  and check the offsets match the stored ones, call `support.modelclient.embed()` on the `embedding` profile, check
  the served model from `/v1/models`, write `search.vectors` and set `vector_state = 'made'`; add a `models` row first.
- **S4 (query, `products/board`):** call `support.search.query.search(conn, Query(...))`; embed the question on the
  processor and pass its vector and `model_id`; show hits with `snippet.window(text, char_start, char_end, q)` on
  text read by key; never show a refused question's hits; replace the three subject matchers (feed, tone bars,
  related subjects) with it; the watched subject's other words go in `Query.also`. The scoring model reorders the
  fused head after `search()`; its profile is Arthur's to hear first.
- **S5 (measure):** judged sets drawn from the tags, the words leg and the meaning leg; recall and precision of each
  leg and of the fusion; the cut-off from Arthur's judgments. `Query.weights` tunes a leg if the sets say so.
- **S6 (backfill):** lane by lane, news first, off-peak, under the budget R leaves: drop the GIN, `index.run` in
  paced batches, build the GIN; then vectors (S3) and the HNSW index built once after; each lane's WAL read from the
  ledger (`QV4_JOB` set) before the next starts.

## S2: the other lanes (6 December 2026)

Each lane's view is in its `publish.sql`, declared in `support/search/lanes/<lane>.toml`, proved on the sample into a
scratch schema with `index.run` and a words-only `query.search`, two hits read back by key. Live figures through the
read login (counts and averages only); passages at the sample's own characters a passage; change log at 1.9 GB a
million passages for words loaded in bulk (GIN after, about 0.1 GB a million more).

| Lane | View | Live rows | Average text | Passages (est.) | Change log (est.) |
| --- | --- | --- | --- | --- | --- |
| hansard | `pub.hansard_day_text` (a sitting day, in place over `hansard_private.day_texts`) | 1,862 | 307,624 | 0.46 M | 0.9 GB |
| parliament | `pub.parliament_text` (written questions, API items, archived pages; withdrawn where not served) | 801,925 | about 1,520 | 1.5 M | 2.8 GB |
| gazette | `pub.gazette_notice_text` (over the new `gazette_private.notice_texts`; 575 held) | 208,513 | not on live until the next load; sample 6,359 | 0.4 to 0.8 M | 0.8 to 1.5 GB |
| courts | `pub.court_search_text` (one a file; text by `registers/courts/search.py`) | 121,628 files, about 95,400 current | 29,554 | 2.4 M | 4.6 GB |
| council_minutes | `pub.council_minutes_text` (minutes read only; text layer) | 971 | about 14,000 to 18,000 | 0.014 M | 0.03 GB |

Every lane above is rebuilt whole each night, so its change time is the load's (a lane's own stamps arrive out of
order and would let a cursor pass a late row); a nightly pass re-yields every item and reads text only where the
document's hash changed. Courts adds a later suppression order's time. Held: a Gazette notice the Gazette suppresses
or that names a person the lane withholds; a court file any suppression reaches, or one the lane has not read. The
courts text needs the lane's adapter (`adapter = "registers.courts.search"`): S6 runs `registers.courts.search` for it.
Papers Past is never a lane (`registry.NEVER`, hard limit 17).
