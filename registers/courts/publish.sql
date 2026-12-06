-- registers/courts: the published views, the only thing a later module reads (contract: the lane).
-- A withheld name is NULL in courts.judgment_parties, courts.people and courts.cases already. No view carries an address
-- or any identifying detail a document prints: those are kept privately (identifiers.py, hard limit 15); no suppressed
-- name is published (hard limit 16). One view reads the private table, narrowly, by ruling (court_company_numbers, last).

CREATE OR REPLACE VIEW pub.court_judgments AS
SELECT key, citation, court, court_name, registry, case_numbers, judgment_date, judges, heading, outcome,
       paragraphs, parties, suppression, suppression_kinds, withheld IS NOT NULL AS names_withheld, status, missing,
       case_slug, source, source_url, document, page, place, read_from, reader, profile, profile_version, loaded_at
  FROM courts.judgments;

CREATE OR REPLACE VIEW pub.court_judgment_parties AS
SELECT p.key, p.judgment, p.citation, j.court, j.judgment_date, p.position, p.role,
       CASE WHEN p.withheld THEN NULL ELSE p.name END AS name,
       p.withheld, p.anonymised, p.crown, p.confidence,
       CASE WHEN p.withheld THEN NULL ELSE p.capacity END AS capacity,
       p.document, p.page, p.place, p.read_from, p.reader, p.profile, p.profile_version, p.loaded_at
  FROM courts.judgment_parties p
  JOIN courts.judgments j ON j.key = p.judgment;

-- every person and body a court document names, with the role the text gives it: the rows the links lane reads
-- (name as filed, role, document, place; `dated` is the document's own date; a withheld name is NULL and `suppressed`)
CREATE OR REPLACE VIEW pub.court_people AS
SELECT p.key, CASE WHEN p.withheld THEN NULL ELSE p.name END AS name, p.kind, p.role, p.role_text,
       CASE WHEN p.withheld THEN NULL ELSE p.for_party END AS for_party,
       p.citation, p.case_slug, p.document_kind, p.dated, p.withheld AS suppressed,
       p.document, p.page, p.place, p.read_from, p.reader, p.model, p.profile, p.profile_version, p.loaded_at
  FROM courts.people p;

-- one row per case page: the court, the case name and the dates the records lack
CREATE OR REPLACE VIEW pub.court_cases AS
SELECT key, case_slug, url, CASE WHEN withheld IS NOT NULL THEN NULL ELSE case_name END AS case_name, citation, case_numbers,
       court, summary, result, judges, date_of_judgment, date_of_hearing, suppression, links,
       document, page, place, read_from, reader, profile, profile_version, loaded_at
  FROM courts.cases;

CREATE OR REPLACE VIEW pub.court_case_links AS
SELECT key, "case", position, section, label, href, linked_document, document, page, place
  FROM courts.case_links;

-- one row per record of the corpus: what it is, how it was read, and the text reader's one-line summary
CREATE OR REPLACE VIEW pub.court_documents AS
SELECT key, record, seq, kind, case_slug, url, content_type, fetched_at, document, state, profile, profile_version,
       outcome, pages, read_from, text_chars, citation, case_numbers, dated, summary, model, model_reader, loaded_at
  FROM courts.documents;

-- what each document's text cites and states by its shape (textitems.py; Arthur, 4 December 2026): cases and law
-- reports cited, Acts and sections named, dollar amounts with their sense, dates; no name, so the view is whole
CREATE OR REPLACE VIEW pub.court_text_items AS
SELECT key, document, kind, value, normal, detail, ordered, times, page, place, read_from, reader, profile,
       profile_version, loaded_at
  FROM courts.text_items;

-- Arthur, 3 November 2026 (ruling 1): a company's NZBN or company number a court document prints is not personal
-- information, so the links lane may confirm a party to the company it names. Published for the links lane alone and
-- narrow: the document, the kind, the value and the page, those two kinds only, nothing else of the private table.
-- check.py holds this statement to its exact text (check.NUMBERS_VIEW_SQL): a widened view fails the lane's check.
CREATE OR REPLACE VIEW pub.court_company_numbers AS
SELECT document, kind, value, page FROM courts_private.identifiers WHERE kind IN ('nzbn', 'company_number');

-- The search store's items (track S2, 6 December 2026; contract docs/contracts/search.md): one row a file (a document
-- is its bytes: several records may point at one), its text read by key from the document store by the lane's own
-- adapter (registers/courts/search.py: the text layer, the page reader's stored readings for a page with none, a case
-- page's text as the text reader is sent it). The text is the court's as published; a suppression the lane cannot
-- apply name by name inside it, so a file any suppression reaches is `held` and nothing of it is indexed: its own
-- banner or order, its citation's or case's (read._hidden_for, carried to every document of the case), or an order in
-- the ledger (suppress.py), whose time moves the change time so a new order reaches the store before the next load.
-- A file the lane has not recognised and read (set aside, waiting on the page reader, caught) is held too: whether a
-- suppression reaches it is not known (one waiting on the text reader is read: its caption's and banner's are);
-- and one with pages the page reader has not read waits held until they are. Otherwise the change time is the load's
-- (the lane is rebuilt whole each night).
CREATE OR REPLACE VIEW pub.court_search_text AS
SELECT x.document AS key, x.document, (array_agg(x.kind ORDER BY x.rank, x.rec))[1] AS kind,
       (array_agg(x.dated ORDER BY x.rank, x.rec))[1] AS dated, max(x.changed_at) AS changed_at,
       CASE WHEN bool_or(x.supp) OR bool_and(x.why IS NOT NULL) THEN 'held' ELSE 'current' END AS item_state,
       CASE WHEN bool_or(x.supp) THEN 'a suppression reaches the document (its banner or order, its case''s, or the '
                                      || 'ledger): its text cannot be withheld name by name'
            WHEN bool_and(x.why IS NOT NULL) THEN min(x.why) END AS state_why,
       (array_agg(x.mcp_kind ORDER BY x.rank, x.rec))[1] AS mcp_kind,
       (array_agg(x.url ORDER BY x.rank, x.rec))[1] AS url,
       (array_agg(x.citation ORDER BY x.rank, x.rec))[1] AS citation
FROM (
    SELECT d.document, d.key AS rec, coalesce(d.profile, 'courts-unrecognised') AS kind,
           coalesce(d.dated, d.mcp_doc_date) AS dated, d.kind AS mcp_kind, d.url, d.citation,
           CASE WHEN d.outcome IN ('read', 'waiting: text reader') THEN 0 ELSE 1 END AS rank,
           greatest(d.loaded_at, o.ordered_at) AS changed_at,
           (d.suppressed OR o.ordered_at IS NOT NULL
            OR d.document IN (SELECT j.document FROM courts.judgments j WHERE j.suppression)) AS supp,
           CASE WHEN d.outcome NOT IN ('read', 'waiting: text reader') THEN 'not read by the lane (' || d.outcome || '): whether a suppression '
                                              || 'reaches it is not known'
                WHEN coalesce(d.pages_unread, 0) > 0 THEN 'pages with no text layer not yet read by the page reader: '
                                                          || 'indexed when they are' END AS why
    FROM courts.documents d
    LEFT JOIN LATERAL (SELECT max(s.ordered_at) AS ordered_at FROM courts.suppression_orders s
                       WHERE s.document = d.document OR s.citation = d.citation) o ON true
    WHERE d.document IS NOT NULL
) x
GROUP BY x.document;
