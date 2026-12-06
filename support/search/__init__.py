"""The estate's one search store (workplan phase S, track S0; the contract: docs/contracts/search.md).

Keyword (PostgreSQL full text) and meaning (bge-m3 vectors, pgvector) over every lane's text, built together and
fused by rank. The store holds a word index and vectors per passage, keyed by the document's sha256 and its reading's
key; it never holds a copy of the text, which is read by key from where it lives (a lane's published text view, the
readings store, the document store). The schema `search` is LOGGED (it replicates and survives a failover) and
regenerable (the off-site copy leaves it out; rebuilt by the lanes' adapters).

    passage.cut(text, pages)          the passage rule (p1): offsets, never text
    adapter.Item, Text, Adapter       what a lane hands in; adapter.ViewAdapter reads a lane's pub text view
    registry.sources()                the lanes, one declaration file each under support/search/lanes/
    index.apply / write / withdraw    the tables (tables.sql; vectors.sql once pgvector is installed) and their rows
    query.rrf / query.search          reciprocal rank fusion; the hybrid query with citations
    snippet.window                    the few words shown for a hit, address shapes withheld (hard limit 15)

The board alone reads it (hard limit 13). A suppressed name never enters it: a lane hands in its publishable text,
suppressed names already withheld (hard limit 16). No model runs here: the embedding step (S3) is a reading task and
waits for its profile (`search-embedding`, draft) and Arthur's word."""
