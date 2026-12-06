-- support/search: the estate's one search store (contract: docs/contracts/search.md). LOGGED, so it replicates to the
-- standby and survives a failover; REGENERABLE, so the off-site copy leaves it out (support/offsite/pieces.py RULES,
-- "querynz_v4.search.*": OUT) and a rebuild is the lanes' adapters run again. No text is held here: a passage is a
-- word index and offsets into the text as its lane hands it in. Needs no extension; vectors.sql adds the vectors
-- (pgvector 0.8.0, its types in schema `ext`) where the extension exists in the database.
CREATE SCHEMA IF NOT EXISTS search;
COMMENT ON SCHEMA search IS 'regenerable: the search store, rebuilt by support.search from the lanes; never a copy of text';

-- The embedding models a vector was made by: a new model or passage rule is a new row, and its vectors a new set.
CREATE TABLE IF NOT EXISTS search.models (
    model_id smallint PRIMARY KEY,
    profile text NOT NULL,                  -- the model profile: 'embedding' (support/scheduler/profiles.toml)
    model text NOT NULL,                    -- the served model, read from /v1/models, never the request echoed back
    dims integer NOT NULL,
    pooling text NOT NULL,                  -- 'cls' for bge-m3
    passage_rule text NOT NULL,             -- support.search.passage RULE, e.g. 'p1'
    doc_profile text NOT NULL,              -- the document profile that says what is embedded: 'search-embedding@1'
    added_at timestamptz NOT NULL DEFAULT now()
);

-- One row a document (or a lane's item with no document: a news article, a Gazette notice).
CREATE TABLE IF NOT EXISTS search.documents (
    doc_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    lane text NOT NULL,
    item_key text NOT NULL,                 -- the lane's own key: what the board opens the item by
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    reading_key text,                       -- the reading the text came from (page 1's), or NULL for a lane column
    kind text NOT NULL,                     -- the document profile's slug
    doc_date date,                          -- the record's own date
    state text NOT NULL DEFAULT 'current' CHECK (state IN ('current', 'withdrawn', 'held', 'failed')),
    state_why text,
    text_sha256 text,                       -- of the text indexed: a different hash means a new reading, cut again
    chars integer,
    passages integer,
    rule text NOT NULL,                     -- passage rule and words configuration, e.g. 'p1/english'
    reader text NOT NULL,                   -- the adapter and its version: a new version indexes the lane again
    vector_state text NOT NULL DEFAULT 'owed' CHECK (vector_state IN ('owed', 'made', 'none')),
    source_changed_at timestamptz,          -- the lane's change time the row was made from (the cursor's position)
    indexed_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (lane, item_key)
);
CREATE INDEX IF NOT EXISTS documents_sha256 ON search.documents (sha256);
CREATE INDEX IF NOT EXISTS documents_lane_date ON search.documents (lane, doc_date);
CREATE INDEX IF NOT EXISTS documents_vectors_owed ON search.documents (doc_id) WHERE vector_state = 'owed' AND state = 'current';

-- One row a passage: offsets into the text and its word index. Never the text.
CREATE TABLE IF NOT EXISTS search.passages (
    doc_id bigint NOT NULL REFERENCES search.documents ON DELETE CASCADE,
    n integer NOT NULL,                     -- from 0, in text order
    page integer,                           -- the page it starts on, when the text has pages
    char_start integer NOT NULL,
    char_end integer NOT NULL CHECK (char_end > char_start),
    words tsvector NOT NULL,                -- to_tsvector(<words configuration>, the passage's text)
    PRIMARY KEY (doc_id, n)
);
-- Built after a lane's bulk load, not before (track S6: an index built once writes less change log than one kept up
-- row by row); kept up row by row afterwards.
CREATE INDEX IF NOT EXISTS passages_words ON search.passages USING gin (words);

-- Where each lane's indexing has reached: the adapter's cursor, (changed_at, item_key).
CREATE TABLE IF NOT EXISTS search.cursors (
    lane text PRIMARY KEY,
    reader text NOT NULL,
    since timestamptz,
    after_key text,
    updated_at timestamptz NOT NULL DEFAULT now()
);
