-- The companies lane's standing tables: never rebuilt by its load (support/schema; 10 December 2026).

-- a product's request that the register be searched by a name (docs/legal/positions/nzbn-name-search.md): the sole
-- traders, partnerships and trusts behind a business that is not a company. Written only through pub.request_name_search
CREATE TABLE IF NOT EXISTS companies.name_searches (
    id               bigserial PRIMARY KEY,
    term             text NOT NULL CHECK (length(term) BETWEEN 3 AND 200),
    product          text NOT NULL CHECK (product ~ '^[a-z0-9][a-z0-9_/-]{0,63}$'),
    asked_by         text NOT NULL,
    asked_at         timestamptz NOT NULL DEFAULT now(),
    state            text NOT NULL DEFAULT 'waiting' CHECK (state IN ('waiting', 'answered', 'set_aside')),
    answered_at      timestamptz,
    document         text CHECK (document ~ '^[0-9a-f]{64}$'),
    total            integer,
    reason           text,
    attempts         integer NOT NULL DEFAULT 0
);

-- each entry an answer lists that is not a company of the monthly files (no address is in an entry)
CREATE TABLE IF NOT EXISTS companies.name_hits (
    search_id        bigint NOT NULL REFERENCES companies.name_searches (id),
    nzbn             text NOT NULL,
    name             text NOT NULL,
    entity_type      text,
    type_description text,
    status           text,
    registered_on    date,
    industry         text,
    trading_names    text,
    PRIMARY KEY (search_id, nzbn)
);

-- a product's one way in: a term waiting, or asked within a day, is the answer again
CREATE OR REPLACE FUNCTION pub.request_name_search(p_term text, p_product text) RETURNS bigint
LANGUAGE sql SECURITY DEFINER SET search_path = pg_catalog, pg_temp AS $$
    WITH had AS (SELECT id FROM companies.name_searches WHERE lower(term) = lower(btrim(p_term))
                 AND (state = 'waiting' OR asked_at > now() - interval '1 day') ORDER BY asked_at DESC LIMIT 1),
         made AS (INSERT INTO companies.name_searches (term, product, asked_by)
                  SELECT btrim(p_term), p_product, session_user WHERE NOT EXISTS (SELECT 1 FROM had) RETURNING id)
    SELECT id FROM had UNION ALL SELECT id FROM made
$$;
REVOKE ALL ON FUNCTION pub.request_name_search(text, text) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION pub.request_name_search(text, text) TO qv4_product;

-- each term's newest answered search and its entries
CREATE OR REPLACE VIEW pub.business_name_hits AS
SELECT s.term, s.answered_at, s.total, s.document, h.nzbn, h.name, h.entity_type, h.type_description, h.status,
       h.registered_on, h.industry, h.trading_names
FROM (SELECT DISTINCT ON (lower(term)) * FROM companies.name_searches WHERE state = 'answered'
      ORDER BY lower(term), answered_at DESC) s
JOIN companies.name_hits h ON h.search_id = s.id;
GRANT SELECT ON pub.business_name_hits TO qv4_read, qv4_product;
