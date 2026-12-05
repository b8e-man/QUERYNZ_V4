-- registers/directories: what later modules read. White Pages and Yellow Pages listings from every dated copy (the
-- newest live copy, every Wayback capture, every Common Crawl record), and the two lists as spans: for each name as
-- listed, its addresses over time; for each address, its occupiers over time.
--
-- The address rule (hard limit 15; ruling 102; support/db: a home address lives only in a `_private` schema). Every
-- view carries `address_is_home` beside the address and `address_names_address` (the value's shape names an address).
-- A home address is a residential listing's address, or a business's address that any copy lists residential too.
-- Where `address_is_home`, the address and its key are NULL on these views: the address is whole in
-- directories_private and in pub_private (the links lane's), never here, so neither reader login holds it and no
-- product can show or export it. A business's address that is not a home is shown, as a company's registered address
-- is. A home's phone and page address are left off for the same reason (a number finds its address; a page address can spell a name). No suppression is
-- stated by this source; none is applied.
--
-- Not an identity: `party_key` is the name as listed, folded, with its kind. Who is the same person or business
-- across names and addresses is the links lane's work.

CREATE OR REPLACE VIEW pub.directory_documents AS
SELECT record_sha256, corpus, seq, document, doc_kind, archive, source_host, capture_at, state, listings, copies, urls,
       reason, reader, profile, profile_version
FROM directories.read_documents;

CREATE OR REPLACE VIEW pub.directory_listings AS
SELECT o.key, o.listing_kind, o.name,
       CASE WHEN o.address_is_home THEN NULL ELSE o.address END AS address,
       o.address_is_home, o.address_names_address,
       CASE WHEN o.address_is_home THEN NULL ELSE o.phone END AS phone,
       o.party_key, o.source_host,
       CASE WHEN o.address_is_home THEN NULL ELSE o.url END AS url,
       o.archive, o.capture_at, o.digest, o.seen_by, o.document, o.place, o.reader, o.profile, o.profile_version
FROM directories_private.observations o;

-- list 1
CREATE OR REPLACE VIEW pub.directory_party_addresses AS
SELECT c.party_key, c.listing_kind, c.name,
       CASE WHEN c.address_is_home THEN NULL ELSE c.address_key END AS address_key,
       CASE WHEN c.address_is_home THEN NULL ELSE c.address END AS address,
       c.address_is_home, c.address_names_address, c.first_seen, c.last_seen, c.sightings, c.documents, c.archives,
       c.source_hosts
FROM directories_private.occupancy c;

-- list 2: an address that is a home names no occupier here (the address is the point of the row); those rows are
-- the links lane's, in pub_private
CREATE OR REPLACE VIEW pub.directory_address_occupiers AS
SELECT c.address_key, c.address, c.address_is_home, c.address_names_address, c.party_key, c.listing_kind, c.name,
       c.first_seen, c.last_seen, c.sightings, c.documents, c.archives, c.source_hosts
FROM directories_private.occupancy c
WHERE NOT c.address_is_home;
