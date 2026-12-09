-- The board's own state (plan step 4.9: a pane can be pinned, a path can be
-- saved). Schema `board` in querynz_v4; a build session applies it to its
-- scratch schema in the sample. Nothing a person typed is deleted: there is
-- no DELETE and no UPDATE anywhere in the board. {schema} is substituted.
CREATE TABLE IF NOT EXISTS {schema}.pins (
    pin_id      bigserial PRIMARY KEY,
    view        text NOT NULL,            -- the pub view
    key         text NOT NULL,            -- the row's stable key
    title       text NOT NULL,            -- as the pane showed it (never a suppressed name: the pane never showed one)
    note        text NOT NULL DEFAULT '',
    made_at     timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS {schema}.paths (
    path_id     bigserial PRIMARY KEY,
    name        text NOT NULL,
    query       text NOT NULL,            -- the search the path began from
    path        text NOT NULL,            -- the panes walked: view:key, one per line
    made_at     timestamptz NOT NULL DEFAULT now()
);
-- the review tab (Arthur, 15 November 2026; review.py): one answer to one question of a set; answering again adds a
-- newer row, and the newest counts. Typed by a person: never deleted, never updated.
CREATE TABLE IF NOT EXISTS {schema}.answers (
    answer_id   bigserial PRIMARY KEY,
    set_name    text NOT NULL,            -- the set's file name in QV4_REVIEW_DIR
    question_id text NOT NULL,
    choice      text NOT NULL,
    note        text NOT NULL DEFAULT '',
    made_at     timestamptz NOT NULL DEFAULT now()
);
-- ruling 119: the check boxes the path was saved under, as its address carries them (search.Boxes.params, the folds
-- by hand among them), so a saved path reopens as it was seen; '' for a path saved before, which opens as the first view
ALTER TABLE {schema}.paths ADD COLUMN IF NOT EXISTS boxes text NOT NULL DEFAULT '';
-- the Deep Search plan's step 0 (docs/research/deep-search-completeness-plan-2026-12-10.md): each report built records
-- what it could not check (a blocked check), how far it reached (walk-coverage) and its same-name holds
-- (namesake-exposure), one row a gap, so the issues tab ranks the gaps by how many reports each met. Build output, not
-- typed by a person: rows older than 90 days may be deleted.
CREATE TABLE IF NOT EXISTS {schema}.report_gaps (
    gap_id      bigserial PRIMARY KEY,
    product     text NOT NULL,
    subject_ref text NOT NULL,
    rule        text NOT NULL,
    status      text NOT NULL,            -- blocked | fired (a reach or same-name line)
    severity    text NOT NULL DEFAULT '',
    detail      text NOT NULL DEFAULT '',
    made_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS report_gaps_made ON {schema}.report_gaps (made_at);
