-- support/search: the vectors. pgvector 0.8.0 is installed on both boxes and the extension lives in its own schema
-- `ext` (6 December 2026: the estate's logins have no USAGE on `public`), so every type, operator class and operator
-- is written schema-qualified: ext.halfvec, ext.halfvec_cosine_ops, OPERATOR(ext.<=>). This file creates no
-- extension; support.search.index.apply_vectors() runs it only where pg_extension lists `vector` (the integrator adds
-- it to querynz_v4_sample too). halfvec (2 bytes a dimension) halves the size and the change log of ext.vector;
-- bge-m3's vectors lose no measurable recall at half precision. Regenerable like the rest of the schema.
CREATE TABLE IF NOT EXISTS search.vectors (
    doc_id bigint NOT NULL,
    n integer NOT NULL,
    model_id smallint NOT NULL REFERENCES search.models,
    embedding ext.halfvec(1024) NOT NULL,
    made_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (doc_id, n, model_id),
    FOREIGN KEY (doc_id, n) REFERENCES search.passages ON DELETE CASCADE
);
-- Built after a lane's bulk load (track S6), cosine distance; a filtered query sets hnsw.iterative_scan.
CREATE INDEX IF NOT EXISTS vectors_hnsw ON search.vectors USING hnsw (embedding ext.halfvec_cosine_ops)
    WITH (m = 16, ef_construction = 64);
