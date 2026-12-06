A matcher swapped in behind a switch says on the page which matcher ran, carries the switch on every link, and says why it found nothing: an empty search store and "no article about it" look the same.
area: board, panoptic, search, watchlist, feed, switches, checks that silently pass
paid-for-by: 2026-12-06, track S4 build session (products/board/panoptic/subject_match.py)

The watched-subject matcher moved from the reader's tags to the search store
behind `QV4_SUBJECT_SEARCH` (default off) and `match=search|tags` in the
address. Three things made it honest. Every page it touches prints one line
naming the matcher used, with a link to the other, and `match=` rides on the
feed's form and the related-subjects links, or one click drops the
comparison back to the default. The board may not query `search.*` itself
(the import fence: support.search owns it), so it cannot ask whether the
store is empty; a subject with no hits says "the store is filled by its
backfill, news first" rather than a bare "nothing", and a search that
cannot be read (no grant to the board's login) says so per subject while
the rest of the feed stands. Tests that monkeypatch a function by a lambda
break silently into the page's error line when the function gains a
keyword: give the fakes the new keyword.
