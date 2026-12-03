# The NZBN interface has a change search and watchlists, which plan 5.5 says it lacks
kind: finding
state: open
use-case: 5
session: companies-2
opened: 2026-10-21

Plan 5.5 says "the interface has no change feed, so this is the deepest it
allows". The interface's own page (`portal.api.business.govt.nz/api/nzbn`,
read 21 October 2026) describes two things that are one:

- a "change event search": "a search of the NZBN register to return a list
  of NZBNs that have been updated in a specified time period" (the old
  estate's client called it as `GET /entities?lastModifiedAfter=…`);
- watchlists, which "send you an email or an API push notification when
  changes occur".

It also keeps an `ETag` per entity that changes whenever the entity does,
so an unchanged entity answers 304 with no body (the gate returns no
headers yet: card `the-fetch-gate-returns-no-response-headers`).

Not built: the monitor asks one entity at a time, as the brief says. Whether
a nightly change search (a listing, not covered by the position as written)
should pick which watched entities to ask, or replace the watch schedule, is
a design question for Arthur (step 5.5 names Fable for the monitoring design).
The change search would cut the calls a watch costs to the entities that
changed.

1 December 2026, Arthur: "yes" (ruling 186): the change search picks which watched companies are asked. The position page first, then the build.

1 December 2026, ruling 188: one read, through the gate with no key, HTTP 200: the portal's guide "Search for Changes to Entities (Postman)
August 2024" (sha c0a6453ce187ef0f…, held in scratch/integrator-365efcb, not landed). The search exists: `GET {base}/entities/changes`,
`change-event-type` required (a comma-separated list; `ALL` allowed), then `entity-type`, `date-time-from`, `date-time-to` (the example
sends 2024-04-01T00:00:00, no zone), `page`, `page-size`, `sort-by` (NZBN), `sort-order`; the answer is JSON with `totalItems`, `items[]`
each with `nzbn`. A search may take 2 minutes; "we recommend a daily date range". Event types legible: ALL, NEW, ENTITY, ENTITY_NAME,
ENTITY_STATUS, ADDRESSES_* (seven), COMPANYDETAILS_* (four seen); the list is cut off in the picture, so whether a director or a shareholder
change is one is not shown, nor the page-size limit or the time zone. The operation is under the same subscription as the detail.
A search engine's summary of the portal (not read by us): "not all types of business provide update notifications", and
COMPANYDETAILS_REMOVALCOMMENCED events are not triggered correctly. The full list is the API definition on the portal.

1 December 2026, ruling 189 (download the definition): not obtained. The portal page (`/api/nzbn`, read once, HTTP 200) gives no direct link to it, only
the interactive `/api-details#api=nzbn`. Looking for where that viewer gets it, `/config.json` (360 bytes) was read and the gate failed it as a
challenge (it contains "captcha"; possibly a setting's name, not looked at further). `portal.api.business.govt.nz` is now held until a person clears it;
`api.business.govt.nz` is not. What the page says: a change search returns "an array of change items in the same format as a" watchlist
notification; each gives the type and date of the change and the new value, "when details of a company's directors are updated the
notification will include the full information for the company directors". So a director change is a notification, and the search shares its
format; that the search lists it is an inference. Unread: the reference data workbook on the page ("Change event / watchlist notification
types") and the notification definition (yaml), both plain links.

1 December 2026: Arthur downloaded the definition (`~/Downloads/nzbn.yaml`, sha e66eee48cb147efa…, OpenAPI 3.0.1, v5). `GET /entities/changes`: parameters as
above, `page` zero-indexed, no page-size limit, no time zone and no call limit stated anywhere in the file. Event types include `ROLES_DIRECTOR`,
`ROLES_OFFICER`, `COMPANYDETAILS_SHAREHOLDING`, `COMPANYDETAILS_INSOLVENCYDETAILS`, `ENTITY_STATUS`, `ADDRESSES_REGISTERED`. Answer: `items[]` of
`nzbn`, `entityName`, `changeDateTime`, `items[]` of `changeEventType`, `newValue` (a string: "the value the attribute was set to by the change"),
`resourceLink`. Not stated: whether `newValue` of ROLES_DIRECTOR carries the `roleAddress` a Role has, how far back the search reaches, or whether
a director's change of address alone is ROLES_DIRECTOR. No operation returns roles for more than one entity; `/entities/{nzbn}/roles` is one
entity's, with If-None-Match. `/entities/{nzbn}/filings` lists an entity's filings with attachments. The built search's format was invented and must be rewritten to this.

1 December 2026, ruling 190: one search run with our key (ROLES_DIRECTOR, 10 November, page 0, size 20): HTTP 200 in 0.7 s, landed `de696a36cbf2f72e…`.
`totalItems` 351 for the day, so 18 pages of 20. `newValue` is a JSON list, every director of the company as it then stood: `id`, `name`, `status`, `role`,
`appointmentDate`, `ceasedDate` (117 of 184 entries). **No address field in any of the 184.** `changeDateTime` is NZ time (+13:00). The day asked
was three weeks back; how much further back it reaches is not tested. It gives who and when, not addresses; the lookups stay the only source of
those. The backfill was paused for it (row 9411 cancelled, 9420 queued).

3 December 2026 (companies plan): on, and asked each night; neither search so far was complete (`companies.change_searches`:
1 December, "cut short: 1199 of 2925 listed, the pages repeat or end early"; 2 December, "refused: no answer:
TimeoutError"). The 1,292 companies listed are all asked again since. Stays open until a night's search completes
(plan tranche F: the paging, from the landed pages).
