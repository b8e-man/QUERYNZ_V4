-- registers/directories: every table this lane owns. All of them are the reading, rebuilt at every load from the
-- provider's copy (the pull's documents, which are kept and never deleted here): regenerable, wiped and reloaded by
-- design. Two schemas:
--   directories          the ledger: one line per document of the two corpora, counts and hashes only; no name, no
--                        address, no phone and no page address (a residential page's address can spell a name)
--   directories_private  everything a listing prints, whole (ruling 142): names, addresses, phones, page addresses;
--                        every residential address is a home address (hard limit 15: flagged, never shown or exported
--                        by a product). Never granted to qv4_read or qv4_product (support/db); the views in
--                        publish.sql choose what leaves it, and pub_private.sql serves it whole to the links lane.
-- The dating rule: every copy is dated by its capture (`capture_at`, UTC), never by the provider's fetch.

-- ── the ledger ────────────────────────────────────────────────────────────────────────────────────────────────

-- one line per record of estate-whitepages and estate-yellow (its current version): records in = read + index read +
-- waiting + set aside
CREATE TABLE IF NOT EXISTS directories.read_documents (
    record_sha256    text PRIMARY KEY,                -- the record as the pull landed it
    corpus           text NOT NULL CHECK (corpus IN ('estate-whitepages', 'estate-yellow')),
    seq              bigint,
    document         text,                            -- the bytes read: the file's sha256, else the record's
    doc_kind         text CHECK (doc_kind IN ('sitemap', 'listing', 'cdx', 'archived', 'cc_index', 'warc')),
    archive          text CHECK (archive IN ('live', 'wayback', 'commoncrawl')),
    source_host      text,                            -- whitepages.co.nz, yellow.co.nz, yellowpages.co.nz, or NULL
    capture_at       timestamptz,                     -- the copy's capture (an index document: its own capture)
    state            text NOT NULL CHECK (state IN ('read', 'index read', 'waiting: reader', 'waiting: file',
                                                    'set aside')),
    listings         integer NOT NULL DEFAULT 0,      -- listings read from its own bytes
    copies           integer NOT NULL DEFAULT 0,      -- dated copies it names (an index) or is (a page)
    urls             integer NOT NULL DEFAULT 0,      -- addresses a sitemap names
    reason           text,                            -- set aside or waiting: why, in words, never a value
    reader           text NOT NULL,
    profile          text,
    profile_version  integer
);

-- ── the private part ──────────────────────────────────────────────────────────────────────────────────────────

-- every dated copy of a directory address: what an index names (CDX, Common Crawl), and each page read itself
CREATE TABLE IF NOT EXISTS directories_private.copies (
    url            text NOT NULL,                     -- the directory page's own address (not the archive's)
    url_key        text NOT NULL,
    source_host    text NOT NULL,
    archive        text NOT NULL CHECK (archive IN ('live', 'wayback', 'commoncrawl')),
    capture_at     timestamptz NOT NULL,
    digest         text,                              -- SHA-1 base32 of the payload, as the archive gives it
    status         integer,
    mime           text,
    length         bigint,
    warc_filename  text,
    warc_offset    bigint,
    named_by       text NOT NULL,                     -- the record_sha256 of the index or page that names it
    from_kind      text NOT NULL
);

-- every address a sitemap names, with the publisher's lastmod (a claim; it dates no copy)
CREATE TABLE IF NOT EXISTS directories_private.sitemap_urls (
    url          text NOT NULL,
    url_key      text NOT NULL,
    lastmod      text,
    is_index     boolean NOT NULL,                    -- a sub-sitemap named by a sitemap index
    sitemap      text NOT NULL,                       -- the sitemap's record_sha256
    capture_at   timestamptz
);

-- one observation per listing per dated copy: a listing read from a page's bytes, at that page's own capture
-- (`seen_by` its own bytes) and at every other capture of the same address an index gives with the same digest (`seen_by`
-- the same digest: the same bytes, so the same listing)
CREATE TABLE IF NOT EXISTS directories_private.observations (
    key                    text PRIMARY KEY,
    listing_kind           text NOT NULL CHECK (listing_kind IN ('residential', 'business')),
    name                   text NOT NULL,             -- as listed
    address                text,                      -- as listed, whole
    address_key            text,                      -- read.address_key: the address folded
    address_is_home        boolean NOT NULL,          -- residential, or a business at an address listed residential
    address_names_address  boolean NOT NULL,          -- the value's shape names an address (ruling 102)
    phone                  text,
    party_key              text NOT NULL,             -- read.party_key: kind and name folded; not an identity
    source_host            text NOT NULL,
    url                    text,
    url_key                text,
    archive                text NOT NULL CHECK (archive IN ('live', 'wayback', 'commoncrawl')),
    capture_at             timestamptz NOT NULL,
    digest                 text,
    seen_by                text NOT NULL CHECK (seen_by IN ('its own bytes', 'the same digest')),
    document               text NOT NULL,             -- the bytes the listing was read from
    record_sha256          text NOT NULL,
    place                  text NOT NULL,
    reader                 text NOT NULL,
    profile                text NOT NULL,
    profile_version        integer NOT NULL
);

-- the two lists, as spans: one row per name as listed at one address, first and last seen over every dated copy
CREATE TABLE IF NOT EXISTS directories_private.occupancy (
    party_key              text NOT NULL,
    address_key            text NOT NULL,
    listing_kind           text NOT NULL CHECK (listing_kind IN ('residential', 'business')),
    name                   text NOT NULL,             -- as listed at the last sighting
    address                text NOT NULL,             -- as listed at the last sighting
    phone                  text,                      -- as listed at the last sighting
    address_is_home        boolean NOT NULL,
    address_names_address  boolean NOT NULL,
    first_seen             timestamptz NOT NULL,
    last_seen              timestamptz NOT NULL,
    sightings              integer NOT NULL,          -- distinct capture times
    documents              integer NOT NULL,          -- distinct documents read
    archives               text[] NOT NULL,
    source_hosts           text[] NOT NULL,
    PRIMARY KEY (party_key, address_key)
);

-- list 1: for each person or business (by name as listed), the addresses over time
CREATE OR REPLACE VIEW directories_private.party_addresses AS
SELECT party_key, listing_kind, name, address_key, address, address_is_home, address_names_address,
       first_seen, last_seen, sightings, documents, archives, source_hosts
FROM directories_private.occupancy;

-- list 2: for each address, its occupiers over time
CREATE OR REPLACE VIEW directories_private.address_occupiers AS
SELECT address_key, address, address_is_home, address_names_address, party_key, listing_kind, name,
       first_seen, last_seen, sightings, documents, archives, source_hosts
FROM directories_private.occupancy;
