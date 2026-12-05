-- registers/trusts/build.py (Arthur, 5 December 2026, card 2026-12-05-panoptic-later item 8): trusts gathered from
-- registers already held, no new source and no model. Regenerable: every table is emptied and refilled whole by each
-- build; nothing here is a record. No address column of any kind: a holder's or a director's residential address is
-- never read.
CREATE SCHEMA IF NOT EXISTS trusts;

-- one row per current shareholding parcel (pub.shareholders in_latest: one company, one parcel) that is held jointly
-- (two or more holders) or by a holder whose name says trustee, nominee or custodian
CREATE TABLE IF NOT EXISTS trusts.parcels (
    key           text PRIMARY KEY,      -- "<company entity_key>/<parcel>"
    entity_key    text NOT NULL,         -- pub.companies.key of the company the shares are in
    company       text,                  -- its name as the register files it
    company_number text,
    nzbn          text,
    parcel        text NOT NULL,         -- the register's allocation number
    shares        numeric,               -- the parcel's shares (the largest a holder's row states)
    issued        numeric,               -- the company's shares the latest file lists (pub.company_share_allocations)
    holders       integer NOT NULL,      -- holdings in the parcel
    joint         boolean NOT NULL,      -- two or more holders
    trustee       boolean NOT NULL,      -- a holder's name says trustee, nominee or custodian
    name          text NOT NULL,         -- the trustee company's name where one holds, else "a parcel held by A, B and C"
    started_on    date,                  -- the allocation's day as the register states it (the earliest holder's)
    holder_set    text,                  -- sha256 (first 16 hex) of the sorted folded holder names; NULL for one holder
                                         -- or where a holder is suppressed
    candidate     text,                  -- trusts.candidate_groups.key where the parcel's holder set recurs: UNRULED
    document      text,
    place         text
);
CREATE INDEX IF NOT EXISTS parcels_entity ON trusts.parcels (entity_key);
CREATE INDEX IF NOT EXISTS parcels_candidate ON trusts.parcels (candidate);
CREATE INDEX IF NOT EXISTS parcels_started ON trusts.parcels (started_on);

-- one row per holding in those parcels: the holder as filed
CREATE TABLE IF NOT EXISTS trusts.holdings (
    key           text PRIMARY KEY,      -- pub.shareholders.key
    parcel_key    text NOT NULL,         -- trusts.parcels.key
    position      integer NOT NULL,      -- order within the parcel (the register's file order)
    name          text NOT NULL,         -- as filed; "[name suppressed]" where the register suppresses it
    folded        text,                  -- the fold the holder sets are made of; NULL where suppressed
    suppressed    boolean NOT NULL,
    holder_type   text,                  -- individual | company | other, as filed
    word          text,                  -- trustee | nominee | custodian: what the name says, else NULL
    holder_key    text,                  -- pub.companies.key of a company holder, where `basis` finds one
    basis         text,                  -- 'register nzbn' (the NZBN lookup's own holder NZBN) | 'one registered company
                                         -- of this exact name' | NULL
    shares        numeric
);
CREATE INDEX IF NOT EXISTS holdings_parcel ON trusts.holdings (parcel_key);
CREATE INDEX IF NOT EXISTS holdings_holder ON trusts.holdings (holder_key);
CREATE INDEX IF NOT EXISTS holdings_folded ON trusts.holdings (folded);

-- the people behind a company holder: its current directors (pub.directors in_latest, no end day)
CREATE TABLE IF NOT EXISTS trusts.behind (
    holder_key    text NOT NULL,         -- pub.companies.key of the holder company
    director_key  text NOT NULL,         -- pub.directors.key
    name          text NOT NULL,         -- "[name suppressed]" where suppressed
    suppressed    boolean NOT NULL,
    appointed_on  date,
    PRIMARY KEY (holder_key, director_key)
);

-- parcels in two or more companies held by the identical set of folded holder names: a CANDIDATE trust. Grouping them
-- says they are one trust, an identity claim the links method has not ruled on (measure, 20 pairs, Arthur rules)
CREATE TABLE IF NOT EXISTS trusts.candidate_groups (
    key           text PRIMARY KEY,      -- the holder_set
    holder_names  text[] NOT NULL,       -- the names as filed, one per folded name, sorted
    parcels       integer NOT NULL,
    companies     integer NOT NULL,
    ruling        text NOT NULL          -- 'unruled' until Arthur rules on rule same-co-holders
);

-- one row per trust a member declared: MPs' register of pecuniary interests (category trusts) and councillors'
-- registers (kind trust); the trust's name as declared, the member's capacity where the line states it
CREATE TABLE IF NOT EXISTS trusts.declared (
    key           text PRIMARY KEY,      -- sha256 (first 16 hex) of "<source>|<member>|<folded name>"
    source        text NOT NULL,         -- mp | councillor
    body          text NOT NULL,         -- "Parliament" or the council
    member        text NOT NULL,         -- as the register prints the member
    declared      text NOT NULL,         -- the trust's name as declared, capacity cut off
    capacity      text,                  -- trustee | beneficiary | trustee and beneficiary | settlor ... as printed
    folded        text NOT NULL,
    first_as_at   text,                  -- the earliest and latest register naming it (councils print dates as text)
    last_as_at    text,
    years         integer NOT NULL,      -- registers naming it
    rows          text[] NOT NULL,       -- pub.mp_interests or pub.councillor_interests keys
    holder_key    text,                  -- pub.companies.key of a holder company of exactly this name, else NULL
    holdings      integer NOT NULL DEFAULT 0   -- trusts.holdings rows that holder company holds
);
CREATE INDEX IF NOT EXISTS declared_holder ON trusts.declared (holder_key);
