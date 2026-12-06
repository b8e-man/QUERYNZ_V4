owns: schema `search` in `querynz_v4` (`documents`, `passages`, `vectors`, `models`, `cursors`; tables.sql, vectors.sql), logged and regenerable (off-site OUT); the lane declarations under `support/search/lanes/`; the draft document profile `search-embedding`
reads: each built lane's published text view (`pub.*`) by key, the readings store by reading key, the document store's text layer by sha256; never a lane's own schema, never a scan of the readings store
publishes: nothing in `pub`; `support.search.query.search()` for the board alone (hard limit 13), hits with their citations
outside check: none yet; S5's judged sets (mussel farming, salmon farming, the Fisheries Act) measure recall and precision once news is indexed
jobs: none yet; S6 adds the per-lane index job and S3 the embedding step (a reading task, on Arthur's word)
