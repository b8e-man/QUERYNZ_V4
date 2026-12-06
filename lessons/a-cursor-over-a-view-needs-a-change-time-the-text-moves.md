A view a cursor walks needs an indexed change time that moves whenever its text moves, never a read or fetch time.
area: registers/news (pub.news_search_text, load.held), support/search (cursor, ViewAdapter)
paid-for-by: 2026-12-06, S2 news, 1

The planned news declaration used `read_at` as the change time; the load replaces an article's text with a longer copy
without touching `read_at` or `fetched_at`, and a Gazette notice suppressed after an article copied it changes nothing
in the article's row at all. The cursor's ORDER BY must also ride an index on the column, or every batch hashes the
whole table before its LIMIT. Both stale-text cases would have left stale or unheld text in the word index. Fixed with
`articles.text_changed_at` (moved by the same CASE that replaces the text, and by `load.held` when an article enters or
leaves `search_held`), indexed with `url_key`; EXPLAIN on 200,000 synthetic rows shows an index scan under the LIMIT,
no sort, 0.5 ms a batch. Also learned: the read login cannot read `news_private`, so a lane's counts for the integrator
come from its `pub` views, and an article count of everything the lane holds (read or not) is the integrator's to read.
