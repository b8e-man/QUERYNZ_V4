-- registers/courts/judges.py (Arthur, 5 December 2026): the judges by their full names, from the Gazette's appointment
-- notices, and every judge a judgment names joined to one of them. Regenerable: both are emptied and refilled whole by
-- each build (after every courts load); nothing here is a record.

-- one row per judge: a surname and a first given name the notices print
CREATE TABLE IF NOT EXISTS courts.judges (
    key        text PRIMARY KEY,         -- the first 12 hex of sha256("<surname>|<first given name>"), folded
    name       text NOT NULL,            -- the fullest form a notice prints: "Ellen Dolour France"
    surname    text NOT NULL,            -- folded: no accent, macron or apostrophe, lower case
    given      text[] NOT NULL,          -- folded, in order
    benches    text[] NOT NULL,          -- senior (High Court, Court of Appeal, Supreme Court) | associate | district
    since      date[] NOT NULL,          -- per bench, the first notice's date; NULL where a notice says the judge already sat
    notices    text[] NOT NULL           -- the pub.gazette_appointments keys it was made from
);

-- one row per judge a judgment names (courts.people, role judge): the judge it is, or why none
CREATE TABLE IF NOT EXISTS courts.judge_mentions (
    person     text PRIMARY KEY,         -- courts.people.key
    judge      text,                     -- courts.judges.key; NULL unless joined
    outcome    text NOT NULL CHECK (outcome IN ('joined', 'ambiguous', 'no judge', 'not a name')),
    candidates text[] NOT NULL           -- the judges that fit: one when joined, two or more when ambiguous
);
CREATE INDEX IF NOT EXISTS judge_mentions_judge ON courts.judge_mentions (judge);
