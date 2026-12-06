# The search store

Workplan phase S (`docs/research/workplan-replication-then-search.md`), track S0, 6 December 2026. Code and tests:
`support/search/`. Measurements, reasons and what each track builds: `docs/research/search-contract.md`.

**One store, schema `search` in `querynz_v4`.** Logged (it replicates and survives a failover). Regenerable: the
off-site copy leaves it out (`support/offsite/pieces.py`, `querynz_v4.search.*` OUT) and a rebuild is the adapters
run again. Owned and queried by `support.search` alone; read by the board alone (hard limit 13).

**Never a copy of the text.** A row holds keys, offsets, a word index (`tsvector`) and vectors. The text is read by
key from where it lives, for indexing and for the few hits on screen.

## Tables (`support/search/tables.sql`; `vectors.sql` where pgvector exists)

| Table | Row | Holds |
| --- | --- | --- |
| `documents` | one a lane item | `doc_id`; `lane`, `item_key` (unique together); `sha256` (the document's bytes, or the text as held where there is no document); `reading_key`; `kind` (document profile slug); `doc_date` (the record's own date); `state` current, withdrawn, held, failed, and `state_why`; `text_sha256`, `chars`, `passages`; `rule` (passage rule and words configuration, `p1/english`); `reader` (the adapter and version); `vector_state` owed, made, none |
| `passages` | one a passage | `doc_id`, `n`; `page`; `char_start`, `char_end`; `words tsvector` (GIN index) |
| `vectors` | one a passage and model | `doc_id`, `n`, `model_id`; `embedding ext.halfvec(1024)` (HNSW, cosine) |
| `models` | one a model and rule | profile `embedding`, served model (read from `/v1/models`), dims, pooling, passage rule, document profile |
| `cursors` | one a lane | where its indexing reached: `(since, after_key)` and the reader |

pgvector 0.8.0 lives in schema `ext` (the estate's logins have no USAGE on `public`): types, operator classes and
operators are written `ext.halfvec`, `ext.halfvec_cosine_ops`, `OPERATOR(ext.<=>)`. `tables.sql` needs no extension.

## Passages (`support/search/passage.py`, rule `p1`)

About 1,500 characters, never more than 2,000, each starting 200 before the last ended; cut at the last paragraph
break, else sentence end, else space, in the last 500 characters of the target; a text of 2,000 or fewer is one
passage; a tail under 300 joins the passage before. 2,000 characters stay under bge-m3's 1,024 tokens a slot (the
`embedding` profile: 8,192 over 8 slots) even at 2 characters a token. A new rule is a new name and a rebuild.

## Adapters (`support/search/adapter.py`, `registry.py`, `lanes/<lane>.toml`)

A lane hands in `Item(lane, item_key, sha256, kind, reading_key, doc_date, changed_at, state, state_why,
reading_keys)` through `items(conn, since, after, limit)`, in `(changed_at, item_key)` order, and `Text(text, pages)`
through `texts(conn, items)`, by key, in small batches; never a scan of the readings store. Most lanes declare a
**published text view** (`pub.<name>`, a view over the lane's own table: text indexed in place, not copied) in one
file `support/search/lanes/<lane>.toml`, read by `ViewAdapter`; the text comes from a view column, the readings store
page by page (`reading_keys`), or the document store's text layer. A lane that cannot be a view subclasses `Adapter`
in `registers/<lane>/search.py`. A source is `planned` until its view exists and its tests pass, then `built`.

**The text handed in is the lane's publishable text.** A name a suppression covers is already withheld (hard limit
16); a document the lane cannot withhold name by name is `held`, and nothing of it is indexed.

## Refresh (`support/search/index.py`)

A row is written again whole (passages cut again, vectors owed) when its `sha256`, `reading_key`, `reader` or rule
changes, or its text's hash differs: a new reading refreshes it. A withdrawn or held item keeps its row, with its
state and reason, and loses its passages and vectors, so a backfill does not bring it back. Text that cannot be read
by its key makes the row `failed`; it is tried again when the lane next yields it.

## The query (`support/search/query.py`)

In: the question (web-search syntax), the other words a watched subject carries (OR-ed), lanes, kinds, a date range,
the question's vector and its `model_id` (made by the caller on the processor), a limit. Words leg: `ts_rank_cd`
over `passages.words`; meaning leg: cosine distance over `vectors`. Each leg is collapsed to documents at their best
passage; documents are fused by reciprocal rank fusion, score = sum of weight / (60 + rank). Out: each hit's `lane`,
`item_key`, `sha256`, `reading_key`, `kind`, `doc_date`, the cited passage (`n`, `page`, `char_start`, `char_end`),
its score and its rank in each leg. A local scoring model reorders the head later (S4). Only current documents.

## What a hit shows (`support/search/snippet.py`)

The board reads the hit's text by key, for the hits on screen only, and shows a 320-character window of the cited
passage around the first question word. Every address shape in the passage is replaced by `[address withheld]`
before the window is cut (hard limit 15). A question shaped like an address is refused, so no product can use the
search to find who lives at an address. A suppressed name cannot be shown: it was never handed in.
