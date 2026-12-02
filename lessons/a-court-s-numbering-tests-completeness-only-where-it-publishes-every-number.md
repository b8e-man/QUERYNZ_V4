A court's neutral-citation numbering tests completeness only where the court publishes every number it gives; and a profile version that changes `notes` orphans every stored reading.
area: courts, completeness, profiles, reading versions
paid-for-by: 2026-12-03, courts plan

Counted against the highest number held, the High Court's closed years hold 47 to 62% and the Court of Appeal's 49%,
which reads as half the corpus missing; but both number minutes and decisions they never publish, and the provider's
comparison index names 31,982 published High Court decisions against 29,634 held. The District, Family and Youth
Courts publish a few per cent of what they number. So `coverage.py` marks a court short only where it publishes
everything (the Supreme Court, the Employment Court and Authority, the tribunals); for the rest the test is the
source's own listing, which the provider is asked to land beside the documents.

A profile version keyed for readings is `support.profiles.reading_version`: only the fields in `NOT_READING` (kind,
slug, version, at, by, extract, iteration) may change without orphaning the stored model readings. Putting a note in
`notes` instead of `by` would have sent 38,000 High Court judgments back to the text reader. Check
`reading_version(slug)` before and after appending a line.
