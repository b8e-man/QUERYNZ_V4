A stub-looking item is a question about its whole day: count the characters the copy holds for the day against the other copy before calling one item complete.
area: products/board/panoptic hansard, registers/hansard, old estate copies, drafts
paid-for-by: 2026-12-05, integrator, Arthur's "Customs and Excise (Border Security) Amendment Bill appears to be a stub"

The bill's 269 characters were real: an introduction is the Clerk's line.
The omission was the day around it. Panoptic read the old estate's export
(137 sitting days), whose drafts of 22 and 23 September 2026 were captured
before the afternoon was published and never refreshed: 48,249 characters
of 481,793 for 22 September. The lane already held the whole day from the
daily PDFs (pub.hansard_day_sections, 1,862 days since 2003); the product
had simply never moved to it. Compare per-day totals across the two copies
(sum(chars) by sitting day) whenever a product reads a copy marked
"original not held".

Also: a check that ran only the files a change touched missed two root
rules (tests/test_imports_one_way.py: a query on another module's schema)
and the board's own outside check (a vendored licence names an address).
Run tests/ and products/board's check before a release, not after.
