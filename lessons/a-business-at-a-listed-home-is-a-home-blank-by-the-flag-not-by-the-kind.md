Blank a published view's address, phone and page address by the home flag, never by the listing's kind: a business listed at an address another copy lists residential is a home too.
area: registers/directories publish.sql, published views, home addresses, hard limit 15, White Pages, Yellow Pages, sole traders
paid-for-by: 2026-12-06, directories build agent (scaffold, synthetic fixtures)

The first publish.sql blanked the address where `address_is_home` but showed the phone and page address wherever
`listing_kind = 'business'`. A sole trader's Yellow Pages entry at the same address as a White Pages residential
listing is flagged a home (load.sightings), so its phone and page address still led to the home. The check that
introspects each view's columns (check.reading: every address, key, phone or url column NULL on a home row) caught it
on the first scratch build. Key every withholding on the one flag, and let the check read the columns from
information_schema so a column added later is held to it too. Separately: an archived copy is dated by its capture
(Wayback's 14 digits, WARC-Date), never by the provider's fetch; one naming no capture time is set aside.
