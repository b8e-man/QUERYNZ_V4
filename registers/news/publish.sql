-- registers/news: what the board reads of the news read (Arthur, 26 November 2026: "a list of read news articles
-- sortable by article publish date and sortable by read date. searchable"). One row an article the read has
-- finished with: where and when it was published, when it was read, how, and how many of each kind of item the
-- gates kept. Metadata only: the article's text stays in news_private.articles (the board opens a document whole,
-- ruling 88, through its capture).
CREATE OR REPLACE VIEW pub.news_read AS
SELECT d.url_key, a.url, a.host, a.title, a.author, a.published_at, d.read_at, d.outcome, d.model, d.reader,
       d.gates, d.seconds, a.capture_sha256, d.reading_key,
       coalesce((d.counts->'quotes'->>'kept')::int, 0) AS quotes_kept,
       coalesce((d.counts->'roles'->>'kept')::int, 0) AS roles_kept,
       coalesce((d.counts->'sentiment'->>'kept')::int, 0) AS tones_kept,
       d.counts->>'skipped' AS skipped_why,
       left(a.text, 700) AS opening,       -- the first words, for the board's newspaper blurb (26 November 2026)
       s.reading_key AS subjects_key       -- an article read before reader 6: its subjects pass's own reading (27 November 2026)
FROM news_private.read_done d JOIN news_private.articles a USING (url_key)
LEFT JOIN news_private.subjects_done s USING (url_key);

-- Every gated item of an article's reading, kept or not, with the rule that decided it: the board's news inspector
-- shows them beside the stored reading (26 November 2026: "an inspector pane that shows all the extracted data held").
CREATE OR REPLACE VIEW pub.news_read_items AS
SELECT url_key, kind, n, item, kept, citation, rule FROM news_private.read_items;
-- The read articles' text, for the links lane's name pass (curation step 1, Arthur, 26 November 2026: "add that",
-- the name pass on every type it lacks; rules match read articles only). `document` is the sha256 of the text as held,
-- the key a sighting carries; `url_key` joins it back to the article and its reading.
CREATE OR REPLACE VIEW pub.news_read_text AS
SELECT encode(sha256(convert_to(a.text, 'UTF8')), 'hex') AS document, a.url_key, a.host, a.title, a.text,
       a.published_at::date AS dated, d.read_at
FROM news_private.read_done d JOIN news_private.articles a USING (url_key)
WHERE d.outcome IN ('read', 'replayed') AND coalesce(a.text, '') <> '';

-- Every article holding text, for the search store (docs/contracts/search.md; support/search/lanes/news.toml;
-- Arthur, 6 December 2026, track S2): one row an article, read or not (a search finds what the lane holds, not what
-- the model read). `document` is the sha256 of the article's text as held, the same key pub.news_read_text and a
-- sighting carry; `text` is the headline and the text, the text the search store cuts into passages and a hit's
-- offsets count in. `changed_at` moves when the load replaces the text or holds the article back (tables.sql), and
-- the store's cursor walks it in (changed_at, url_key) order on articles_text_changed. `state` is current or held:
-- a held article (news_private.search_held, load.held: a copy of a Gazette notice the Gazette suppresses) carries
-- no text and nothing of it is indexed (hard limit 16). The news lane holds no withdrawal: no source tells it an
-- article was taken down, so no row is withdrawn. A home address in the text is kept whole (ruling 102): the search
-- snippet withholds address shapes and refuses an address-shaped question (hard limit 15).
CREATE OR REPLACE VIEW pub.news_search_text AS
SELECT a.url_key, encode(sha256(convert_to(a.text, 'UTF8')), 'hex') AS document, a.host,
       (a.published_at AT TIME ZONE 'Pacific/Auckland')::date AS dated, a.text_changed_at AS changed_at,
       CASE WHEN h.url_key IS NULL THEN 'current' ELSE 'held' END AS state, h.why AS state_why,
       CASE WHEN h.url_key IS NULL THEN concat_ws(E'\n\n', nullif(btrim(a.title), ''), a.text) END AS text
FROM news_private.articles a LEFT JOIN news_private.search_held h USING (url_key)
WHERE coalesce(a.text, '') <> '';
