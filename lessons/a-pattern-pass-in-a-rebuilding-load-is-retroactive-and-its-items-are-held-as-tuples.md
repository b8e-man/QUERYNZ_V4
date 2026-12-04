A pattern pass in a lane whose load rebuilds every document is retroactive by itself; size its rows before release and hold them as tuples.
area: courts, profiles, load, memory, reader versions
paid-for-by: 2026-12-04, integrator (Arthur: "an addition to the document profile but we also want to apply it retroactively")

The courts load wipes and refills `courts.*` from every record at each run, and is queued after each MCP pull. So the
text items (textitems.py: the cases and law reports cited, the Acts and sections named, the amounts with their sense,
the dates) reach the 113,000 held documents at the first load after the release, with no backfill job. The profile
side is one new version per slug, adding a `text_items` extract item one iteration up. `extract` is in
`NOT_READING`, so `reading_version` is unchanged and no stored model reading is orphaned; check it before and after
each `add_version`. docs.extractions then records the field for every document the load reads.

Measured on 387 documents: 25.8 items a document, 2.3 ms a document, and 457 bytes per item held as a tuple, about a
third of a dict. That came to 1.3 GB more at the load's peak, which was already 12.3 GB of a 13 GB allowance, so
memory_gb went to 14.5 in the same commit.

A READER string recorded in support/reader/versions.json and then changed again before release: drop the unreleased
entry and record it once more. Bumping a version string nothing has used yet only adds a gap.
