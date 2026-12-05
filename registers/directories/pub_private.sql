-- registers/directories: the lane's private views for the links lane (ruling 142, Arthur, 4 November 2026: "we want
-- everything"). Made in `pub_private` by support.db.private_views; neither reader login is granted the schema. Every
-- listing and both lists whole, home addresses included, each with `address_is_home` and `address_names_address`
-- beside the address (ruling 102). Read only by the links lane; a session never prints a row of them.
CREATE OR REPLACE VIEW pub_private.directory_listings AS
SELECT key, listing_kind, name, address, address_key, address_is_home, address_names_address, phone, party_key,
       source_host, url, archive, capture_at, digest, seen_by, document, place, reader, profile, profile_version
FROM directories_private.observations;

CREATE OR REPLACE VIEW pub_private.directory_occupancy AS
SELECT party_key, address_key, listing_kind, name, address, phone, address_is_home, address_names_address,
       first_seen, last_seen, sightings, documents, archives, source_hosts
FROM directories_private.occupancy;
