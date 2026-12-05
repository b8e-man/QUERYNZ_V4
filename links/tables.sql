-- The tables of links (plan 1.9 and 4.2; docs/contracts/links.md).
-- There is no stored person: a person is what you get by reading these together.
-- Schema `links` (and `links_private` for anything that carries a home address;
-- nothing here does). Idempotent. A build runs the same text with `links.`
-- swapped for its scratch schema (links.ddl).

CREATE TABLE IF NOT EXISTS links.links (
    link_id      bigserial PRIMARY KEY,
    row_a        text NOT NULL,            -- a register row's stable key, schema-qualified: 'companies:1234-D5'
    row_b        text NOT NULL,
    rule         text NOT NULL,            -- the rule that joined them, by name and version: 'full-name@1'
    evidence     jsonb NOT NULL,           -- what the rule saw, enough to show a reader
    grade        text NOT NULL CONSTRAINT links_grade_check CHECK (grade IN ('confirmed', 'near', 'related')),
    reason       text,                     -- for a near link: why it is only near
    built_at     timestamptz NOT NULL DEFAULT now(),
    relation     text,                     -- for a related link (ruling 106): what the one row is to the other, read row by row in `evidence`
    CONSTRAINT links_pair_order CHECK ((row_a COLLATE "C") < row_b),   -- bytes: Python's order (links.ORDER)
    CONSTRAINT links_relation_graded CHECK ((grade = 'related') = (relation IS NOT NULL)),
    UNIQUE (row_a, row_b, rule)
);
CREATE INDEX IF NOT EXISTS links_row_b ON links.links (row_b);
-- a rebuild deletes and refills millions of rows; autovacuum's truncation of the emptied pages took an exclusive lock
-- against the refill and deadlocked it twice (20 October 2026). The pages are reused on the next build.
ALTER TABLE links.links SET (vacuum_truncate = off);
-- every column added after a table was first made is added only where it is missing: ALTER TABLE ... ADD COLUMN IF NOT
-- EXISTS takes an exclusive lock even when the column is there, and links.rows runs this file on every per-register
-- refill, so a refill during the build deadlocked it (23 and 24 November 2026: links.links left without its related
-- links)
-- The third grade (ruling 106, links-3): a relation between two rows that is not an identity ('succeeded by'). A table made
-- before it has the two-grade check and no `relation`; the check is replaced once, only where it still lacks the grade.
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'links.links'::regclass AND attname = 'relation' AND NOT attisdropped) THEN ALTER TABLE links.links ADD COLUMN relation text; END IF; END $$;
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'links.links'::regclass AND conname = 'links_grade_check'
                   AND pg_get_constraintdef(oid) LIKE '%related%') THEN
        ALTER TABLE links.links DROP CONSTRAINT IF EXISTS links_grade_check;
        ALTER TABLE links.links ADD CONSTRAINT links_grade_check CHECK (grade IN ('confirmed', 'near', 'related'));
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'links.links'::regclass AND conname = 'links_relation_graded') THEN
        ALTER TABLE links.links ADD CONSTRAINT links_relation_graded CHECK ((grade = 'related') = (relation IS NOT NULL));
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS links.decisions (
    decision_id  bigserial PRIMARY KEY,
    row_a        text NOT NULL,
    row_b        text NOT NULL,
    verdict      text NOT NULL CHECK (verdict IN ('same', 'not the same', 'contested')),
    made_by      text NOT NULL,            -- 'correction:<id>', 'suppression:<id>', 'old-estate:<ledger id>', or a person
    made_on      jsonb NOT NULL,           -- the evidence the decision rested on
    made_at      timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT decisions_pair_order CHECK ((row_a COLLATE "C") < row_b)
);
CREATE INDEX IF NOT EXISTS decisions_rows ON links.decisions (row_a, row_b);
-- only ever added to: no UPDATE, no DELETE
CREATE OR REPLACE FUNCTION links.decisions_are_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN RAISE EXCEPTION 'links.decisions is only ever added to'; END $$;
-- made once (dropping it on every run took an exclusive lock on the decisions every view of the links joins, 24 Nov 2026)
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_trigger WHERE tgrelid = 'links.decisions'::regclass AND tgname = 'decisions_append_only') THEN
        CREATE TRIGGER decisions_append_only BEFORE UPDATE OR DELETE ON links.decisions
            FOR EACH ROW EXECUTE FUNCTION links.decisions_are_append_only();
    END IF;
END $$;

CREATE TABLE IF NOT EXISTS links.groups (
    group_id     text NOT NULL,            -- the smallest row key in the group
    row_key      text NOT NULL,
    contested    boolean NOT NULL DEFAULT false,   -- the watch flagged the group as a whole
    built_at     timestamptz NOT NULL,
    settings     jsonb NOT NULL,           -- the two trust settings the build ran with
    PRIMARY KEY (row_key)
);
CREATE INDEX IF NOT EXISTS groups_group ON links.groups (group_id);
-- rebuilt whole whenever links or decisions change; edited by nobody

CREATE TABLE IF NOT EXISTS links.old_decisions (
    old_id       text PRIMARY KEY,         -- the old estate's ledger id: '<table>:<id>'
    copied       jsonb NOT NULL,           -- the old record, exactly as it was
    row_a        text,                     -- the new stable keys, mapped by content; NULL until mapped
    row_b        text,
    copied_at    timestamptz NOT NULL DEFAULT now(),
    source       text,                     -- the old table: donor_anchors, roster_identity_folds, review_verdicts
    verdict      text,                     -- what it says about the pair: same, not the same, contested; NULL when it names no pair
    mapped_how   text                      -- how the two rows were found, or why they were not (a card)
);
-- Columns added since the table first shipped (card the-links-tables-do-not-migrate-an-existing-column):
-- CREATE TABLE IF NOT EXISTS leaves an existing table as it was, so each later column is added here too.
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'links.old_decisions'::regclass AND attname = 'source' AND NOT attisdropped) THEN ALTER TABLE links.old_decisions ADD COLUMN source text; END IF; END $$;
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'links.old_decisions'::regclass AND attname = 'verdict' AND NOT attisdropped) THEN ALTER TABLE links.old_decisions ADD COLUMN verdict text; END IF; END $$;
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'links.old_decisions'::regclass AND attname = 'mapped_how' AND NOT attisdropped) THEN ALTER TABLE links.old_decisions ADD COLUMN mapped_how text; END IF; END $$;

-- The rows the rules read: every person row of every published register,
-- under the one shared reading of names (keys.names). Rebuilt with the registers.
CREATE TABLE IF NOT EXISTS links.rows (
    ref          text PRIMARY KEY,         -- '<register>:<key>'
    register     text NOT NULL,            -- the lane folder name, as the board uses it
    view         text NOT NULL,            -- the pub view the row is in
    key          text NOT NULL,
    kind         text NOT NULL,            -- person | organisation | estate | party
    name_filed   text NOT NULL,
    given        text, middle text, family text,
    name_key     text NOT NULL,            -- keys.names.person_key / organisation_key
    fl_key       text,                     -- given and family, folded: the first-and-last key
    full_key     text,                     -- given, middle names and family in order, folded
    has_middle   boolean NOT NULL DEFAULT false,
    entity_ref   text,                     -- the company, society or party row the role or gift sits on
    started_on   date, ended_on date,      -- as filed
    election     text, electorate text,
    politician   boolean NOT NULL DEFAULT false,
    document     text,
    part_of      text                      -- a coupled donor row's part (ruling 73): the donor row's ref; NULL on every filed row
);
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'links.rows'::regclass AND attname = 'part_of' AND NOT attisdropped) THEN ALTER TABLE links.rows ADD COLUMN part_of text; END IF; END $$;
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'links.rows'::regclass AND attname = 'suppressed' AND NOT attisdropped) THEN ALTER TABLE links.rows ADD COLUMN suppressed boolean NOT NULL DEFAULT false; END IF; END $$;   -- ruling 142: a suppressed or withheld name is a row, its flag carried
CREATE INDEX IF NOT EXISTS rows_fl ON links.rows (fl_key);
CREATE INDEX IF NOT EXISTS rows_part_of ON links.rows (part_of) WHERE part_of IS NOT NULL;
CREATE INDEX IF NOT EXISTS rows_full ON links.rows (full_key);
CREATE INDEX IF NOT EXISTS rows_entity ON links.rows (entity_ref);
CREATE INDEX IF NOT EXISTS rows_name ON links.rows (name_key);
CREATE INDEX IF NOT EXISTS rows_view_name ON links.rows (view, lower(name_filed));   -- the old decisions map by filed name
CREATE INDEX IF NOT EXISTS rows_register ON links.rows (register, view);         -- one register's rows are refilled alone (rule 10)

-- The rows' catch log (design, register rule 8): per published view, the rows read, the rows written and the
-- rows set aside with the reason; `check.py` counts each view again and fails when the links have fallen behind a lane.
CREATE TABLE IF NOT EXISTS links.rows_catch (
    view         text PRIMARY KEY,
    register     text NOT NULL,
    read         integer NOT NULL,
    written      integer NOT NULL,
    set_aside    integer NOT NULL,
    reasons      jsonb NOT NULL,
    gathered_at  timestamptz NOT NULL DEFAULT now()
);
-- 4 November 2026: the reading's code a view's rows were gathered under (links.rows.fingerprint), so a steady register's
-- rows (links.rows.STEADY, kept while their source is unchanged) are read again when the code changes
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'links.rows_catch'::regclass AND attname = 'fingerprint' AND NOT attisdropped) THEN ALTER TABLE links.rows_catch ADD COLUMN fingerprint text; END IF; END $$;

-- The official numbers a row prints (3 November 2026, Arthur: "the views the links never read, yes ... exact number
-- joins come first"): an NZBN, a company number or a charity number, as its view publishes it, keyed by the row's ref.
-- `official-number@1` joins a row to the one body on `bodies` that holds the number. Refilled with the rows, register
-- by register (rule 10). Regenerable.
CREATE TABLE IF NOT EXISTS links.row_numbers (
    ref          text NOT NULL,            -- the row of links.rows that prints it
    register     text NOT NULL,
    view         text NOT NULL,
    kind         text NOT NULL CHECK (kind IN ('nzbn', 'company_number', 'charity_number')),
    value        text NOT NULL,
    PRIMARY KEY (ref, kind, value)
);
CREATE INDEX IF NOT EXISTS row_numbers_value ON links.row_numbers (kind, value);
CREATE INDEX IF NOT EXISTS row_numbers_register ON links.row_numbers (register);

-- A company's registered office under the one reading of addresses (keys.addresses).
-- No person's address: the address arm reads the office of the company a role sits on.
CREATE TABLE IF NOT EXISTS links.entity_addresses (
    entity_ref   text NOT NULL,
    address_key  text NOT NULL,
    kind         text NOT NULL,            -- 'registered office'
    started_on   date,
    last_file    text,
    in_latest    boolean,
    region       text,                     -- the postcode's first digit, for the watch
    source_key   text NOT NULL,            -- the pub.company_addresses row
    PRIMARY KEY (entity_ref, address_key, source_key)
);
CREATE INDEX IF NOT EXISTS entity_addresses_key ON links.entity_addresses (address_key);

-- Companies by the organisation key, for the name match a donation row needs
-- (it carries no official number).
CREATE TABLE IF NOT EXISTS links.org_names (
    entity_ref   text NOT NULL,
    org_key      text NOT NULL,
    registered_on date, removed_on date,
    PRIMARY KEY (entity_ref, org_key)
);
CREATE INDEX IF NOT EXISTS org_names_key ON links.org_names (org_key);

-- Bodies by the organisation key on four registers (ruling 114): every row of pub.companies (all its registers), pub.societies,
-- pub.limited_partnerships and pub.charities, each with its own register's dates, and `body`, the one entity it is: a row whose
-- register carries a Companies Office body's NZBN (or a charity its company number) is that body. The organisation rules
-- `organisation-sole-company@3` and `organisation-one-live-company@3` (ruling 125: every organisation-named row, on its own date)
-- read it; the company rules read org_names. Regenerable.
CREATE TABLE IF NOT EXISTS links.bodies (
    entity_ref   text NOT NULL,            -- the row on its own register: 'companies:…', 'societies:…', 'limited_partnerships:…', 'charities:…'
    org_key      text NOT NULL,
    register     text NOT NULL,            -- companies | societies | limited_partnerships | charities
    kind         text,                     -- a Companies Office row's own register (pub.companies.register); NULL on the others
    number       text, nzbn text, name text,
    registered_on date, removed_on date,   -- a charity's: registered and deregistered as a charity
    removal_undated boolean NOT NULL DEFAULT false,   -- the status says removed, dissolved or deregistered and no date is published
    body         text NOT NULL,            -- the entity: the Companies Office row where the body has one, else this row
    PRIMARY KEY (entity_ref, org_key)
);
CREATE INDEX IF NOT EXISTS bodies_key ON links.bodies (org_key);
CREATE INDEX IF NOT EXISTS bodies_body ON links.bodies (body);

-- The watch: signs that a confirmed link covers two people. Regenerable.
CREATE TABLE IF NOT EXISTS links.watch (
    link_id      bigint PRIMARY KEY,
    flags        jsonb NOT NULL            -- [{kind, text, evidence}]; empty = nothing contests the link
);

-- The test pairs of plan 4.3, drawn from the registers; no person labels them.
CREATE TABLE IF NOT EXISTS links.test_pairs (
    pair_id      bigserial PRIMARY KEY,
    kind         text NOT NULL,            -- the kind of pair, by name
    truth        text NOT NULL CHECK (truth IN ('two people', 'one person')),
    band         text NOT NULL,            -- rare | middling | common
    row_a        text NOT NULL, row_b text NOT NULL,
    basis        jsonb NOT NULL,           -- what makes the truth known
    drawn_at     timestamptz NOT NULL DEFAULT now(),
    seed         integer NOT NULL,
    CONSTRAINT test_pairs_order CHECK ((row_a COLLATE "C") < row_b),
    UNIQUE (kind, row_a, row_b)
);

-- The pair order is bytes (fix-links-5, 28 October 2026): a table made before compares under the database's collation
-- (en_NZ.UTF-8, which ignores spaces and punctuation and folds case), where Python's order and the CHECK disagreed on
-- refs with capitals, spaces or punctuation. Each CHECK is replaced once, where it lacks COLLATE "C". Links and test pairs
-- are regenerable and a stored pair the bytes order the other way round is turned round in place (three live links of
-- 28 October); a decision is never edited (only ever added to), so one out of order stops the job here, loudly.
DO $$ BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'links.links'::regclass AND conname = 'links_pair_order'
                   AND pg_get_constraintdef(oid) LIKE '%COLLATE "C"%') THEN
        ALTER TABLE links.links DROP CONSTRAINT IF EXISTS links_pair_order;
        UPDATE links.links SET row_a = row_b, row_b = row_a WHERE NOT ((row_a COLLATE "C") < row_b);
        ALTER TABLE links.links ADD CONSTRAINT links_pair_order CHECK ((row_a COLLATE "C") < row_b);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'links.test_pairs'::regclass AND conname = 'test_pairs_order'
                   AND pg_get_constraintdef(oid) LIKE '%COLLATE "C"%') THEN
        ALTER TABLE links.test_pairs DROP CONSTRAINT IF EXISTS test_pairs_order;
        UPDATE links.test_pairs SET row_a = row_b, row_b = row_a WHERE NOT ((row_a COLLATE "C") < row_b);
        ALTER TABLE links.test_pairs ADD CONSTRAINT test_pairs_order CHECK ((row_a COLLATE "C") < row_b);
    END IF;
    IF NOT EXISTS (SELECT 1 FROM pg_constraint WHERE conrelid = 'links.decisions'::regclass AND conname = 'decisions_pair_order'
                   AND pg_get_constraintdef(oid) LIKE '%COLLATE "C"%') THEN
        ALTER TABLE links.decisions DROP CONSTRAINT IF EXISTS decisions_pair_order;
        ALTER TABLE links.decisions ADD CONSTRAINT decisions_pair_order CHECK ((row_a COLLATE "C") < row_b);
    END IF;
END $$;

-- The measurements, one row each per build.
CREATE TABLE IF NOT EXISTS links.measurements (
    measured_at  timestamptz NOT NULL DEFAULT now(),
    name         text NOT NULL,
    figures      jsonb NOT NULL,
    PRIMARY KEY (measured_at, name)
);

-- One row per entity (ruling 123, 30 October 2026): a group of `links.groups`, or a row of `links.rows` in no group (a
-- single-row entity). `entity_id` is the group id (the group's smallest row key, bytes) or the lone row's ref; `kind` as
-- the rows carry it (person, organisation, estate); `display_name` is chosen by the one ordering every reader shares,
-- written in pane.md (a name among the entity's rows of `links.rows`, the most words, then the most characters, then the
-- smallest ref COLLATE "C"; a group holding no such row, two bodies joined by their official number, takes its name
-- from `links.bodies` the same way); `rows` the row count; `registers` the distinct registers, sorted COLLATE "C";
-- `contested` from the groups; `politician` where any row is. Rebuilt whole with the groups; edited by nobody. Regenerable.
CREATE TABLE IF NOT EXISTS links.entities (
    entity_id    text PRIMARY KEY,         -- the group id, or a lone row's ref
    kind         text NOT NULL CHECK (kind IN ('person', 'organisation', 'estate', 'office')),   -- office: ruling B, 27 November 2026
    display_name text NOT NULL,
    rows         integer NOT NULL,
    registers    text[] NOT NULL,
    contested    boolean NOT NULL DEFAULT false,
    politician   boolean NOT NULL DEFAULT false,
    built_at     timestamptz NOT NULL DEFAULT now()
);
DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_attribute WHERE attrelid = 'links.entities'::regclass AND attname = 'suppressed' AND NOT attisdropped) THEN ALTER TABLE links.entities ADD COLUMN suppressed boolean NOT NULL DEFAULT false; END IF; END $$;   -- ruling 142: the display name is a suppressed one (every row's name is)
ALTER TABLE links.entities SET (vacuum_truncate = off);   -- rebuilt whole, as links.links is (the deadlock of 20 October 2026)

-- Ruling 4 (Arthur, 3 November 2026): a case's documents gathered into one case by citation and case number (judgments,
-- case pages, media releases, transcripts, submissions): one row per (case, document). A case is not a person entity:
-- it is its own table, the groups and entities never read it, and it merges no person or company. `case_id` is the
-- case's smallest document hash (bytes); `citations`, `case_numbers` and `case_slugs` are what the document carries
-- (a case number as the courts print it, spaces out and capitals, a last part's leading zeros off); `documents` is the
-- case's count. Rebuilt whole at each build (`links.build.build_cases`); edited by nobody. Regenerable.
CREATE TABLE IF NOT EXISTS links.cases (
    case_id      text NOT NULL,
    document     text NOT NULL,            -- the document's sha256 (pub.court_documents.document)
    kinds        text[] NOT NULL,          -- the records' kinds of this document (judgment_pdf, case_page, media_release, ...)
    citations    text[] NOT NULL,
    case_numbers text[] NOT NULL,
    case_slugs   text[] NOT NULL,
    documents    integer NOT NULL,
    built_at     timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (document)
);
CREATE INDEX IF NOT EXISTS cases_case ON links.cases (case_id);

-- Two rows a rule finds are different people (Arthur, 25 November 2026: "middle names differ" is evidence of two people,
-- not a weak link). Rebuilt with the links; never a link, never followed by the groups. A person's decision that two
-- rows are not the same is links.decisions, not this.
CREATE TABLE IF NOT EXISTS links.different (
    row_a        text NOT NULL,
    row_b        text NOT NULL,
    rule         text NOT NULL,            -- 'middle-names-differ@1'
    evidence     jsonb NOT NULL,
    reason       text NOT NULL,
    built_at     timestamptz NOT NULL DEFAULT now(),
    CONSTRAINT different_pair_order CHECK ((row_a COLLATE "C") < row_b),
    PRIMARY KEY (row_a, row_b, rule)
);
CREATE INDEX IF NOT EXISTS different_row_b ON links.different (row_b);

-- Ruling 196 (Arthur, 3 December 2026: "happy for the rule to be considered valid but we can watch for conflicts"): every
-- dated office row `office-holder-on-the-date@1` did not resolve because of a conflict, with both holders and their
-- evidence. `conflict` is one of three: several ministers list the portfolio in the month (`diary_holders` names them);
-- another source names another holder on the day (one row per source: `other_source` is parliament_written_questions or
-- gazette_appointments, `other_holders` its names, `other_evidence` its questions or notices); no diary release covers
-- the month. A conflict never resolves a row. Rebuilt with the links; edited by nobody. Regenerable.
CREATE TABLE IF NOT EXISTS links.holder_conflicts (
    ref            text NOT NULL,          -- the office row (links.rows)
    view           text NOT NULL,
    office         text NOT NULL,          -- the office as filed
    on_date        date NOT NULL,          -- the row's date (links.rows.started_on)
    portfolio      text NOT NULL,          -- the portfolio read from the office (links.rules.portfolio_of)
    conflict       text NOT NULL,          -- links.rules.HOLDER_CONFLICTS
    diary_holders  text[] NOT NULL,        -- the ministers whose own release for the month lists the portfolio
    diary_evidence jsonb NOT NULL,         -- each one's releases: file name, document, month
    other_source   text,
    other_holders  text[],
    other_evidence jsonb,
    built_at       timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS holder_conflicts_ref ON links.holder_conflicts (ref);

-- THE REGENERABLE TABLES WRITE NO WAL (Arthur, 26 November 2026: "stop the regenerable links tables writing WAL
-- now"; WAL ran 157 GB a day against a budget of 64, the build rewriting tens of millions of rows a day). Every
-- table a build wipes and refills is UNLOGGED: its writes skip the WAL, the standby holds it empty, and after a
-- crash or a takeover it is empty until the next build (07:45, or queued by hand). Kept logged, because no build
-- makes them again: decisions, old_decisions, measurements, test_pairs, model_name_checks (a verdict per name and
-- document, written once and never deleted: it already writes only what changed). links.sightings and
-- links.sightings_done are UNLOGGED too (6 December 2026, workplan R3), made so by sightings.py's DDL; every change of
-- the forms rescanned every lane, so they were rewritten whole about 11 times in five weeks; qv4-links-empty's build
-- makes the forms and the forms every lane's pass again. A table not made yet (build.py and sightings.py make some
-- of these) is set when it exists.
DO $$
DECLARE t text;
BEGIN
    FOREACH t IN ARRAY ARRAY['links.links', 'links.rows', 'links.rows_catch', 'links.entities', 'links.groups',
                             'links.bodies', 'links.row_regions', 'links.name_at_address', 'links.name_forms',
                             'links.org_names', 'links.entity_addresses', 'links.different', 'links.watch',
                             'links.name_counts', 'links.address_counts', 'links.row_numbers', 'links.cases',
                             'links.holder_conflicts'] LOOP
        IF to_regclass(t) IS NOT NULL AND (SELECT relpersistence FROM pg_class WHERE oid = to_regclass(t)) = 'p' THEN
            EXECUTE format('ALTER TABLE %s SET UNLOGGED', t);
        END IF;
    END LOOP;
END $$;
