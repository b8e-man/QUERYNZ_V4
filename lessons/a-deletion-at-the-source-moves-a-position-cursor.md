Before letting a source delete what you have taken, ask what its resume point counts: a cursor of positions moves back under every deletion below it, so receipts must wait for a resume point by seq.
area: support/mcpsource receipts, provider retention, pull cursors
paid-for-by: 2026-12-05, integrator, the provider's retention question (hermes-retention-question@2026-12-04)

The provider asked to delete stored bytes 14 days after handoff. Our pull
resumes from a cursor the provider says counts positions (25 November), and
the pull already turns red when the provider counts fewer records than we
have taken. One receipt would make 1.40 million records eligible at once:
deletion below the cursor would move every later place back and stop or
skip the pull. The receipt job was built and dry-run (1,398,885 records due
across 42 corpora; 755,232 held addresses for the do-not-collect list) but
ships with --dry-run until the provider confirms a resume point that a
withdrawal cannot move (estate-retention-cursor@2026-12-05).

Also: the off-site manifest is 1.5 GB of JSON; read the store hashes from it
with a byte pattern (`"ab/<sha>": [`) into a set of 32-byte keys, never
json.load (5.3 GB peak against 2.4 GB).
