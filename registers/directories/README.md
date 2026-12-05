# registers.directories

White Pages and Yellow Pages from every dated copy, for Arthur's two lists (13 November 2026): for each person or
business, the addresses they have occupied over time; for each address, its occupiers over time. Built from the
newest live listings and every archived copy (Wayback, Common Crawl), all served by the ingest provider
(`estate-whitepages`, `estate-yellow`); the estate fetches nothing itself.

State on 6 December 2026: a scaffold, ready for the day the corpora are served. Neither corpus is served and no
sample has been seen.

| Ready now | Waits on the samples |
| --- | --- |
| Recognition of the six kinds by address, type and first bytes (`read.recognise`) | The record's field names (`read.FIELDS`, `read.KIND_WORDS`: provisional) and `support/mcpsource/shapes.json` |
| The dating rule (`read.capture_at`) | The listing page shapes (`read.listing_shape`) and parse (`read.read_listing_page`): stubs raising `WaitingOnSamples` |
| Sitemap, CDX, Common Crawl index and WARC envelope readers | The six draft profiles' markers confirmed, then version 2 and the integrator's append |
| The load, the sightings by digest, the spans, the ledger | The pull taking the corpora (Arthur's word on size) and `enabled = true` on the load |
| The views and the address rule; `check.py` | The lawyer's review of the legal position before any product shows a row |

The address rule: every residential address is a home address. It is held whole in `directories_private` (ruling 142)
and in `pub_private` for the links lane; on every `pub` view it is NULL with `address_is_home` beside it. A business
at an address any copy lists as residential is a home too; a listing the reader cannot prove a business is
residential.

`spec.md` says what the lane owns, reads and publishes. `docs/legal/positions/telephone-directories.md` is the draft
legal position (hard limit 9).

When the samples land: record each kind's shape from the three records (never print a listing), set `read.FIELDS`,
write `listing_shape` and `read_listing_page` from the pages, bump `READER`, write version 2 of each profile with
measured signals, add the corpora to the pull on Arthur's word, and turn the load on.
