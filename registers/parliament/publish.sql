-- registers/parliament: what later modules read. Each row cites its document (the record's hash) and the
-- page's own address where the source gives one (`citation_url`; the written questions, bills, reports and SOPs
-- carry none, so they cite Parliament's own id beside the hash). The question, the reply and every page's text
-- are published whole (rulings 101, 102); beside each, `<column>_names_address` is true where its shape names an
-- address (shapes.py). Hard limit 15 binds the products: each applies it at its own surface by that flag. The
-- board shows the text whole.

-- one per written question; `member_id` is Parliament's id for the asking member, the id pub.hansard_speeches
-- carries: a join to Hansard is declared by that id, never by a name
CREATE OR REPLACE VIEW pub.parliament_written_questions AS
SELECT w.key, w.document_id, w.question_number, w.question_year, w.parliament_number, w.title, w.member_id,
       w.minister_name, w.ministerial_display_name, w.portfolio_minister_id, w.role_id, w.status_id,
       w.document_type, w.question_released_at, w.question_released_on, w.dated, w.last_modified,
       w.reply_present, w.question_text, w.question_text_names_address, w.reply_text, w.reply_text_names_address,
       w.attachment_id, w.attachment_name, w.attachment_size, w.updated_at, w.provider_fetched_at,
       w.capture, w.served, w.versions, NULL::text AS citation_url, w.source_note,
       w.document, w.page, w.place, w.read_from, w.reader, w.profile, w.profile_version, w.loaded_at
FROM parliament.written_questions w;

-- one per record of the API's bills, select committee calls and reports, and supplementary order papers
CREATE OR REPLACE VIEW pub.parliament_api_items AS
SELECT a.key, a.corpus, a.record_id, a.document_type, a.item_type, a.title, a.title_names_address, a.short_title, a.bill_title,
       a.bill_number, a.bill_current_stage_name, a.bill_stages, a.select_committee, a.member_name, a.party_name,
       a.author, a.people, a.publication_date, a.publication_on, a.last_stage_date, a.last_modified,
       a.iob_closing_date, a.reference, a.order_number, a.parliament_number, a.sop, a.status,
       a.text, a.text_names_address,
       a.attachment_id, a.attachment_name, a.updated_at, a.provider_fetched_at, a.provider_collected_at,
       a.capture, a.served, a.versions, a.citation_url, a.source_note,
       a.document, a.page, a.place, a.read_from, a.reader, a.profile, a.profile_version, a.loaded_at
FROM parliament.api_items a;

-- one per archived parliament.nz page, its text whole
CREATE OR REPLACE VIEW pub.parliament_wayback_pages AS
SELECT p.key, p.citation_url, p.snapshot_url, p.archived_at, p.dated, p.html_title, p.html_title_names_address, p.doc_type, p.kind,
       p.text, p.text_names_address, p.text_words, p.captured_at, p.captured_sha256, p.capture_status, p.capture,
       p.served, p.versions, p.source_note, p.document, p.page, p.place, p.read_from, p.reader, p.profile, p.profile_version, p.loaded_at
FROM parliament.wayback_pages p;

-- every person and body the text reader found an archived page or a written question naming (ruling 123: the
-- links lane reads it); the asking member and the Minister of a question are that view's own columns, not rows
-- here. Never a link, never a claim
CREATE OR REPLACE VIEW pub.parliament_people AS
SELECT n.key, n.name, n.name_names_address, n.kind, n.role, n.role_text, n.role_text_names_address,
       n.of_organisation, n.of_organisation_names_address, n.source_table, n.source_key, n.dated, n.citation_url,
       n.document, n.page, n.place, n.read_from, n.reader, n.model, n.profile, n.profile_version, n.loaded_at
FROM parliament.people n;

-- The search store's text (track S2, 6 December 2026; contract docs/contracts/search.md): one row a written
-- question, API item or archived page, its text as the views above publish it (title first), in place, read by
-- support.search by key. `key` is the table's name and the row's key, so the three never meet. A record the source
-- no longer serves is `withdrawn` (its row stays, its passages go). The change time is the load's: the lane is
-- rebuilt whole each night, so it is the one time that never lets the cursor pass a row by. `text_names_address` is
-- true where any part's shape names an address (hard limit 15 at a product's surface; the search's snippet withholds
-- every address shape). No suppression order binds the lane: Parliament's own publications.
CREATE OR REPLACE VIEW pub.parliament_text AS
SELECT 'written_question:' || w.key AS key, w.document, w.profile AS kind, w.question_released_on AS dated,
       w.loaded_at, CASE WHEN w.served THEN 'current' ELSE 'withdrawn' END AS item_state,
       CASE WHEN NOT w.served THEN 'withdrawn by the source' END AS state_why,
       concat_ws(E'\n\n', w.title, w.question_text, w.reply_text) AS text,
       coalesce(w.question_text_names_address, false) OR coalesce(w.reply_text_names_address, false) AS text_names_address,
       NULL::text AS citation_url
FROM parliament.written_questions w
UNION ALL
SELECT 'api_item:' || a.key, a.document, a.profile, a.publication_on, a.loaded_at,
       CASE WHEN a.served THEN 'current' ELSE 'withdrawn' END,
       CASE WHEN NOT a.served THEN 'withdrawn by the source' END,
       concat_ws(E'\n\n', a.title, a.text),
       coalesce(a.title_names_address, false) OR coalesce(a.text_names_address, false), a.citation_url
FROM parliament.api_items a
UNION ALL
SELECT 'wayback_page:' || p.key, p.document, p.profile,
       CASE WHEN p.dated ~ '^\d{4}-\d{2}-\d{2}$' THEN p.dated::date END, p.loaded_at,
       CASE WHEN p.served THEN 'current' ELSE 'withdrawn' END,
       CASE WHEN NOT p.served THEN 'withdrawn by the source' END,
       concat_ws(E'\n\n', p.html_title, p.text),
       coalesce(p.html_title_names_address, false) OR coalesce(p.text_names_address, false), p.citation_url
FROM parliament.wayback_pages p;
