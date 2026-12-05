# White Pages and Yellow Pages, on the board

- **Documents** (`pub.directory_documents`, key `record_sha256`): each record of estate-whitepages and estate-yellow,
  its kind (sitemap, listing, cdx, archived, cc_index, warc), archive (live, wayback, commoncrawl), host, capture time
  and state (read, index read, waiting: reader, waiting: file, set aside) with its reason.
- **Listings** (`pub.directory_listings`, key `key`): one row per listing per dated copy: kind, name as listed,
  address (NULL where `address_is_home`), the flags, capture time, archive, and whether the copy was read from its
  own bytes or proven the same bytes by digest.
- **Addresses over time** (`pub.directory_party_addresses`) and **occupiers over time**
  (`pub.directory_address_occupiers`): first and last seen, sightings, documents, archives.

The board is Arthur's instrument (ruling 88): it may open the private views' rows whole. Every residential address
is a home address and is shown nowhere else.
