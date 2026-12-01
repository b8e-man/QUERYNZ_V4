# The NZBN register's change search

hosts: api.business.govt.nz

Class: the NZBN register's listing of the entities changed in a period, asked so the companies monitor asks only the watched companies
that changed (ruling 186, 1 December 2026). Not the entity detail: `nzbn-register-entities.md` covers that and no listing. Written by the
integrator's session from what is held; nothing was fetched for it.

What is held: the interface's own page (`portal.api.business.govt.nz/api/nzbn`, read 21 October 2026, quoted in the card
`the-nzbn-interface-has-a-change-search-and-watchlists`): "a search of the NZBN register to return a list of NZBNs that have been updated in
a specified time period". Its path, parameters, paging and answer are not held. The old estate's client called
`GET /entities?lastModifiedAfter=`, and its own note (`data-layer/nzbn_canonical/docs/delta-import.md`, dated 19 September 2026) says the
gateway has no such feed, "only search-by-name and `/entities/{nzbn}` detail". The two differ; the portal's
guide of August 2024 (read once on 1 December 2026, ruling 188) settles it: `GET {base}/entities/changes`, paged, `change-event-type`
required. Its definition (nzbn.yaml, v5, downloaded by
Arthur that day) gives the kinds of change, and one search (ruling 190) answered in it: New Zealand local times, no address in any entry.

1. **Is the page open?** Through our own free subscription key, as the entity detail is. The key covers it (one search, 1 December 2026, HTTP 200).
   A refusal (401, 403), a 429, a 5xx or a challenge is a failed read: the night stops. Watchlists (an e-mail or a push to us) are not used.
2. **Is storing it lawful copying?** As for the entity detail: the register is public by statute (NZBN Act 2016, Companies Act 1993), the
   portal names no licence, and copying register contents is the lawyer's open question (card
   `the-nzbn-api-terms-and-the-copying-of-register-contents`). Kept of a listing: the number and newest change time of each company of the monthly
   files that it lists (`companies.changed_entities`, ruling 186 as widened by Arthur, 1 December 2026: "yes"), the numbers watched, the period and the
   counts. A sole trader, partnership or trust is not a company of the files and is not kept.
3. **What terms did we accept?** The portal's, when the key was issued. Their text is **not held and not read** (ruling 190 goes ahead knowing it), so whether they say anything
   of listings is unknown. The page read states no rate limit and asks that batch jobs keep off Wednesday 21:00 to 23:00.
4. **What does privacy law or the statute limit?** A listing may name sole traders and others who are in no product. An entry's number and time are read; its
   contents are compared in memory to tell one entry from another and not kept, and no number outside the two above is kept. No name, address or contact comes from this search.

**Politeness.** One search a night, whether or not a watch is due, inside the monitor's own limit (300 calls a New Zealand day, the search's pages among them), serial, at
least 5 s apart, 22:00 to 01:00 NZ time, never Wednesday 21:00 to 23:00, at most 60 pages. A due watch the search shows unchanged is not
asked.

**On** (Arthur, ruling 190, 1 December 2026: "lets just move ahead with collection", told the key's terms are unread and that a breach risks the
key and the lookups that use it). `CHANGE_SEARCH` in `registers/companies/monitor.py` holds the format; emptied, no search is made. It asks for the kinds of
change the monitor compares, never `ALL`. Reading the terms stays open (the card).

1 December 2026. A lawyer reviews this page before anything is sold.
