Ask `corpora()` before building on a corpus the provider announces: an announcement is not a served corpus.
area: registers/council_minutes provider.py, support/mcpsource, the provider's council-meetings
paid-for-by: 2026-12-06, night build track councils

The provider announced council-meetings (all 78 councils) in its 5 December messages; that night `corpora()`
did not list it and `records()` answered "unknown corpus". The lane's mapping was built on InfoCouncil
addresses and guessed field names, marked provisional, untested against a real record. Read 20 records and
record the shape before trusting a join, and before a pull may take a corpus whose size is near the free disk,
ask Arthur (held out of qv4-mcp-pull: 1.3-2.2 TB against 1.9 TB free, no disk floor).
