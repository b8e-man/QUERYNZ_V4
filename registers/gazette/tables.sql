-- registers/gazette: the tables this lane owns, in `gazette` and `gazette_private`.
-- Loaded into a staging or scratch schema by replacing `gazette.` (and `gazette_private.`) with that schema's
-- name (load.sql). Every row is read from the once-only export of the Gazette notices the old estate holds as
-- text (capture.py): taken from the old estate's tables, original not held.

-- every notice held, typed by the Gazette's own section code and by the format the lane recognises
CREATE TABLE IF NOT EXISTS gazette.notices (
    key              text PRIMARY KEY,                      -- gazette/<notice number>
    notice           text NOT NULL UNIQUE,                  -- the Gazette's own number: <year>-<section><n>
    year             integer NOT NULL,                      -- the number's year
    section          text NOT NULL,                         -- the Gazette's section code (al, go, ba, …)
    number           integer NOT NULL,                      -- its place in the year's one sequence
    family           text NOT NULL,                         -- what the section holds (notices.FAMILY)
    format           text NOT NULL,                         -- the profile a reader recognised, 'not read', or 'suppressed'
    status           text NOT NULL,                         -- read | read, part set aside | set aside | not read | suppressed (the Gazette suppresses it: kept whole in gazette_private.suppressed_notices, title '')
    records          integer NOT NULL DEFAULT 0,            -- rows read from it
    supersedes       text,                                  -- the notices it revokes, replaces or varies, by number
    title            text NOT NULL,
    published_on     date,                                  -- as the old classifier held it; NULL where it held none
    url              text NOT NULL,
    old_type         text,                                  -- the old classifier's type, for comparison only
    article          text NOT NULL,                         -- the old article row the text came from
    source_note      text NOT NULL,
    document         text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    page             integer NOT NULL DEFAULT 1,
    place            text NOT NULL,                         -- notice <number>
    read_from        text NOT NULL CHECK (read_from IN ('text', 'pixels')),
    reader           text NOT NULL,
    profile          text NOT NULL,
    profile_version  integer NOT NULL,
    loaded_at        timestamptz NOT NULL
);

-- one row per celebrant a Registrar-General's list names, with the list's own action
CREATE TABLE IF NOT EXISTS gazette.celebrants (
    key              text PRIMARY KEY,                      -- gazette/<notice>/celebrant/<12 hex of the name>[/<n>]
    notice           text NOT NULL,
    published_on     date,
    action           text NOT NULL CHECK (action IN ('appointment', 'removal', 'publication', 'annual list')),
    statute          text,                                  -- the Act and section the notice cites, as printed
    period_from      date,                                  -- the appointment's period where the notice states one
    period_to        date,
    surname          text NOT NULL,
    given_names      text NOT NULL,
    organisation     text,                                  -- the nominating body, as printed; never an address
    list_shape       text NOT NULL,                         -- stops | address | chain | marked
    marks            text,                                  -- a marked list's letters: M (independent marriage), CU (civil union)
    split            text NOT NULL,                         -- delimited | last word | glue: how the name was cut
    ordinal          integer NOT NULL,                      -- its place in the list as read
    document         text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    page             integer NOT NULL DEFAULT 1,
    place            text NOT NULL,                         -- notice <number> record <ordinal>
    read_from        text NOT NULL CHECK (read_from IN ('text', 'pixels')),
    reader           text NOT NULL,
    profile          text NOT NULL,
    profile_version  integer NOT NULL,
    loaded_at        timestamptz NOT NULL
);

-- one row per person a notice prohibits from managing companies (profile gazette-director-prohibition)
CREATE TABLE IF NOT EXISTS gazette.prohibitions (
    key              text PRIMARY KEY,                      -- gazette/<notice>/prohibition/<ordinal>
    notice           text NOT NULL,
    published_on     date,
    action           text NOT NULL CHECK (action IN ('prohibition', 'court order', 'banning order', 'substitution', 'variation')),
    name             text NOT NULL,                         -- the `To:` field, aliases taken out
    also_known_as    text,                                  -- the bracketed aliases as printed, '; ' between
    named_twice      boolean NOT NULL,                      -- the operative sentence names the same person
    statute          text,                                  -- the Act and the most specific section cited
    months           integer,                               -- the term; NULL when permanent
    permanent        boolean NOT NULL,
    starts_on        date,
    starts_basis     text CHECK (starts_basis IN ('stated', 'date of the notice')),
    ends_on          date,                                  -- starts_on plus the term; NULL when permanent or unknown
    dated_on         date,                                  -- the notice's own "Dated … this …"
    supersedes       text,                                  -- the notice(s) this one revokes and replaces, or varies
    superseded_by    text,                                  -- a later notice that revokes, replaces or varies this one
    superseded_how   text CHECK (superseded_how IN ('revoked', 'revoked and replaced', 'varied')),
    superseded_in_error boolean NOT NULL DEFAULT false,     -- the revocation says the notice was published in error (its words: gazette_private.kept_text)
    ordinal          integer NOT NULL,                      -- the person's place in the notice
    document         text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    page             integer NOT NULL DEFAULT 1,
    place            text NOT NULL,                         -- notice <number> person <ordinal>
    read_from        text NOT NULL CHECK (read_from IN ('text', 'pixels')),
    reader           text NOT NULL,
    profile          text NOT NULL,
    profile_version  integer NOT NULL,
    loaded_at        timestamptz NOT NULL
);

-- one row per company a liquidator's appointment names (profile gazette-liquidator-appointment, section al)
CREATE TABLE IF NOT EXISTS gazette.liquidations (
    key              text PRIMARY KEY,                      -- gazette/<notice>/company/<ordinal>
    notice           text NOT NULL,
    published_on     date,
    company          text NOT NULL,                         -- as printed, a status or former name in brackets taken out
    company_number   text,                                  -- where the notice prints one for its one company
    shape            text NOT NULL CHECK (shape IN ('notice', 'list')),
    appointed_by     text CHECK (appointed_by IN ('shareholders', 'board', 'court', 'creditors')),
    statute          text,                                  -- the first Act and section cited
    appointed_on     date,                                  -- the appointment's date, or the Official Assignee's list date
    appointed_at     text,                                  -- the time printed with it: "10.30am"
    date_basis       text CHECK (date_basis IN ('appointment', 'list date')),
    dated_on         date,
    corrigendum      boolean NOT NULL,
    liquidators      integer NOT NULL,                      -- how many the notice names
    register_key     text,                                  -- the companies lane's entity (pub.companies.key); none where unmatched
    register_match   text,                                  -- how (register.py); NULL where the register was not in the database
    ordinal          integer NOT NULL,
    document         text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    page             integer NOT NULL DEFAULT 1,
    place            text NOT NULL,                         -- notice <number> company <ordinal>
    read_from        text NOT NULL CHECK (read_from IN ('text', 'pixels')),
    reader           text NOT NULL,
    profile          text NOT NULL,
    profile_version  integer NOT NULL,
    loaded_at        timestamptz NOT NULL
);

-- one row per liquidator a liquidator's appointment names (from its signature, else its operative sentence)
CREATE TABLE IF NOT EXISTS gazette.liquidators (
    key              text PRIMARY KEY,                      -- gazette/<notice>/liquidator/<ordinal>
    notice           text NOT NULL,
    published_on     date,
    name             text NOT NULL,                         -- as signed; no address, telephone or email is read
    role             text NOT NULL,                         -- as signed (Liquidator, Joint Liquidators, …) or 'named as appointed'
    named_in_body    text NOT NULL CHECK (named_in_body IN ('full', 'surname', 'no')),
    companies        integer NOT NULL,                      -- how many companies the notice names
    ordinal          integer NOT NULL,
    document         text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    page             integer NOT NULL DEFAULT 1,
    place            text NOT NULL,
    read_from        text NOT NULL CHECK (read_from IN ('text', 'pixels')),
    reader           text NOT NULL,
    profile          text NOT NULL,
    profile_version  integer NOT NULL,
    loaded_at        timestamptz NOT NULL
);

-- one row per company a removal notice (ds), a winding-up application (aw), a receivership (ar), a notice to creditors (md),
-- an administration (aa), an overseas company's leaving (cb), a restoration to the register, a rectification of it, an
-- amalgamation, a transfer out or a deed of company arrangement (ot) or a society's or trust board's dissolution (is, ct) names
CREATE TABLE IF NOT EXISTS gazette.company_notices (
    key              text PRIMARY KEY,                      -- gazette/<notice>/company/<ordinal>
    notice           text NOT NULL,
    published_on     date,
    kind             text NOT NULL CHECK (kind IN ('removal', 'winding-up application', 'receivership', 'notice to creditors',
                                                     'administration', 'overseas company', 'restoration', 'dissolution',
                                                     'rectification', 'amalgamation', 'transfer out', 'deed of company arrangement')),
    action           text,                                  -- the notice's own words: intention to remove, application to put into liquidation, …
    company          text NOT NULL,                         -- as printed, a status or former name in brackets taken out
    company_number   text,                                  -- where printed for this company
    shape            text NOT NULL CHECK (shape IN ('notice', 'list')),
    statute          text,                                  -- the first Act and section cited
    ground           text,                                  -- removal: liquidation completed | ceased business; rectification: what is corrected; transfer out: where to
    by_whom          text,                                  -- who gives notice or appointed: liquidator, Registrar, director, …
    party            text,                                  -- the plaintiff (aw) as printed; never its address; rectification: who applied, a person by initials
    event_on         date,                                  -- what event_basis says: objections by, hearing, appointment, ceased to act, ceases, dissolved on
    event_at         text,                                  -- the time printed with it
    event_basis      text,
    filed_on         date,                                  -- the application's filing (aw)
    court            text,                                  -- High Court at <place> (aw)
    reference        text,                                  -- the court's file number (aw)
    dated_on         date,
    corrigendum      boolean NOT NULL,
    people           integer NOT NULL,                      -- receivers or administrators the notice names (ar, aa)
    register_key     text,                                  -- the companies lane's entity (pub.companies.key); none where unmatched
    register_match   text,                                  -- how (register.py); NULL where the register was not in the database
    ordinal          integer NOT NULL,
    role             text,                                  -- amalgamation: amalgamating company | amalgamated company
    people_named     text,                                  -- rectification: the persons a correction names, initials and surname only
    document         text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    page             integer NOT NULL DEFAULT 1,
    place            text NOT NULL,                         -- notice <number> company <ordinal>
    read_from        text NOT NULL CHECK (read_from IN ('text', 'pixels')),
    reader           text NOT NULL,
    profile          text NOT NULL,
    profile_version  integer NOT NULL,
    loaded_at        timestamptz NOT NULL
);

-- one row per receiver or administrator a receivership or administration names (from its signature, else its
-- operative sentence)
CREATE TABLE IF NOT EXISTS gazette.practitioners (
    key              text PRIMARY KEY,                      -- gazette/<notice>/practitioner/<ordinal>
    notice           text NOT NULL,
    published_on     date,
    name             text NOT NULL,                         -- as signed; no address, telephone or email is read
    role             text NOT NULL,
    named_in_body    text NOT NULL CHECK (named_in_body IN ('full', 'surname', 'no')),
    companies        integer NOT NULL,
    ordinal          integer NOT NULL,
    document         text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    page             integer NOT NULL DEFAULT 1,
    place            text NOT NULL,
    read_from        text NOT NULL CHECK (read_from IN ('text', 'pixels')),
    reader           text NOT NULL,
    profile          text NOT NULL,
    profile_version  integer NOT NULL,
    loaded_at        timestamptz NOT NULL
);

-- one row per person a bankruptcy notice names: the Official Assignee's adjudication and no-asset-procedure lists,
-- and single notices (annulment, discharge, adjudication, meeting, dividend). The address is in gazette_private only
CREATE TABLE IF NOT EXISTS gazette.bankruptcies (
    key              text PRIMARY KEY,                      -- gazette/<notice>/person/<ordinal>
    notice           text NOT NULL,
    published_on     date,
    kind             text NOT NULL,                         -- adjudication | no asset procedure | annulment | discharge | meeting | dividend | other
    shape            text NOT NULL CHECK (shape IN ('notice', 'list')),
    surname          text NOT NULL,
    given_names      text NOT NULL,
    also_known_as    text,
    occupation       text,                                  -- as printed (the older lists)
    event_on         date,                                  -- the adjudication or procedure's day; a single notice's first date after the name
    event_at         text,                                  -- the time printed with it
    court            text,
    statute          text,
    dated_on         date,
    withheld_by      text,                                  -- the annulment notice that names this person: the published view withholds the name
    ordinal          integer NOT NULL,
    document         text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    page             integer NOT NULL DEFAULT 1,
    place            text NOT NULL,                         -- notice <number> person <ordinal>
    read_from        text NOT NULL CHECK (read_from IN ('text', 'pixels')),
    reader           text NOT NULL,
    profile          text NOT NULL,
    profile_version  integer NOT NULL,
    loaded_at        timestamptz NOT NULL
);

-- one row per person an appointment to public office names: the office as the notice states it, never where they live
CREATE TABLE IF NOT EXISTS gazette.appointments (
    key              text PRIMARY KEY,                      -- gazette/<notice>/appointee/<ordinal>
    notice           text NOT NULL,
    published_on     date,
    body             text,                                  -- from the title: the board, court or office
    name             text NOT NULL,                         -- as printed, with any honorific ("The Honourable", "Dr")
    role             text,                                  -- as printed: "a member and Deputy Chairperson", "a Judge of …"
    statute          text,
    by_whom          text,                                  -- Governor-General | the Sovereign | a Minister | a Chief Justice or Chief Judge
    starts_on        date,
    ends_on          date,
    dated_on         date,
    corrigendum      boolean NOT NULL,
    ordinal          integer NOT NULL,
    document         text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    page             integer NOT NULL DEFAULT 1,
    place            text NOT NULL,                         -- notice <number> appointee <ordinal>
    read_from        text NOT NULL CHECK (read_from IN ('text', 'pixels')),
    reader           text NOT NULL,
    profile          text NOT NULL,
    profile_version  integer NOT NULL,
    loaded_at        timestamptz NOT NULL,
    -- the office notices offices.py reads (2 November 2026): what the notice does to the office, the town a Justice
    -- of the Peace's entry ends with (never the rest of the entry: a JP's street and suburb are their home address),
    -- and whether the appointee is a person or a body (a body appointed to control and manage a reserve)
    action           text NOT NULL DEFAULT 'appointed' CHECK (action IN ('appointed', 'retired', 'resigned', 'revoked', 'seat vacant')),
    locality         text,
    appointee_kind   text NOT NULL DEFAULT 'person' CHECK (appointee_kind IN ('person', 'body'))
);

-- one row per notice that puts a school board under a limited statutory manager, amends or revokes that direction,
-- or dissolves the board and directs a commissioner's appointment (profile gazette-board-intervention, section go;
-- offices.py). The board as printed and its institution number; who directed, from the signature; the notices it names
CREATE TABLE IF NOT EXISTS gazette.board_interventions (
    key                 text PRIMARY KEY,                   -- gazette/<notice>/intervention
    notice              text NOT NULL,
    published_on        date,
    action              text NOT NULL CHECK (action IN ('statutory manager directed', 'statutory manager direction amended',
                                                        'statutory manager direction revoked', 'board dissolved; commissioner directed')),
    board               text NOT NULL,
    institution_number  text,
    statute             text,
    directed_by         text,                               -- the signature: the Minister or the Ministry's officer
    dated_on            date,
    names_notices       text,                               -- the earlier notices it names, by number, comma-separated
    revoked_by          text,                               -- the later notice that revokes this direction, where one names it
    corrigendum         boolean NOT NULL,
    document            text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    page                integer NOT NULL DEFAULT 1,
    place               text NOT NULL,
    read_from           text NOT NULL CHECK (read_from IN ('text', 'pixels')),
    reader              text NOT NULL,
    profile             text NOT NULL,
    profile_version     integer NOT NULL,
    loaded_at           timestamptz NOT NULL
);

-- one row per notice of a mortgagee's entry into possession of mortgaged land or goods, or its receipt of the income
-- (gn). The lender and a borrower that is a company by name; the property, the goods' registration numbers and any
-- person's name in gazette_private only (hard limit 15)
CREATE TABLE IF NOT EXISTS gazette.possessions (
    key                       text PRIMARY KEY,             -- gazette/<notice>/possession
    notice                    text NOT NULL,
    published_on              date,
    action                    text NOT NULL CHECK (action IN ('entry into possession', 'receipt of income',
                                                              'entry into possession and receipt of income')),
    asset                     text NOT NULL CHECK (asset IN ('land', 'goods', 'not stated')),
    statute                   text,
    mortgagee                 text,                         -- a company as printed; none where a person, or not shown
    mortgagee_kind            text NOT NULL CHECK (mortgagee_kind IN ('company', 'person', 'not read')),
    mortgagee_number          text,
    mortgagee_register_key    text,                         -- pub.companies.key
    mortgagee_register_match  text,                         -- how (register.py); NULL where the register was not in the database
    mortgagor                 text,                         -- a company as printed; never a person
    mortgagor_kind            text NOT NULL CHECK (mortgagor_kind IN ('company', 'person', 'not printed', 'not read')),
    mortgagor_number          text,
    mortgagor_register_key    text,
    mortgagor_register_match  text,
    entered_on                date,                         -- the day of entry
    entered_basis             text,                         -- with effect from | in the entry's sentence | the notice's first 'on' or 'as from' day
    dated_on                  date,
    corrigendum               boolean NOT NULL,
    property_held             boolean NOT NULL,             -- a description of the land or goods is in gazette_private
    document                  text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    page                      integer NOT NULL DEFAULT 1,
    place                     text NOT NULL,                -- notice <number> possession
    read_from                 text NOT NULL CHECK (read_from IN ('text', 'pixels')),
    reader                    text NOT NULL,
    profile                   text NOT NULL,
    profile_version           integer NOT NULL,
    loaded_at                 timestamptz NOT NULL,
    CHECK (mortgagor IS NULL OR mortgagor_kind = 'company'),
    CHECK (mortgagee IS NULL OR mortgagee_kind = 'company')
);

-- every document the lane took, and what it did with it
CREATE TABLE IF NOT EXISTS gazette.files (
    document   text NOT NULL CHECK (document ~ '^[0-9a-f]{64}$'),
    name       text NOT NULL,
    kind       text NOT NULL,                               -- notices
    status     text NOT NULL,                               -- read | held, not read
    PRIMARY KEY (document, name)
);

-- the catch log: one line for every item the lane could not take to a row
CREATE TABLE IF NOT EXISTS gazette.set_aside (
    item       text NOT NULL,                               -- <export sha>/notice <number>[ <place>]
    stage      text NOT NULL,                               -- capture | notices | celebrants | prohibitions | liquidations | register | …
    reason     text NOT NULL,
    at         timestamptz NOT NULL DEFAULT now()
);

-- an independent celebrant's address as the list prints it (often a home): never published (hard limit 15)
CREATE TABLE IF NOT EXISTS gazette_private.celebrant_addresses (
    key        text PRIMARY KEY,                            -- the celebrant row's key
    address    text NOT NULL
);

-- a prohibited person's address as the notice prints it (`Of:`, often a home): never published (hard limit 15)
CREATE TABLE IF NOT EXISTS gazette_private.prohibition_addresses (
    key        text PRIMARY KEY,                            -- the prohibition row's key
    address    text NOT NULL,
    formerly   boolean NOT NULL                             -- printed "Formerly of:"
);

-- a bankrupt's address as printed, and a "formerly of" address: never published, never granted to the session reader
CREATE TABLE IF NOT EXISTS gazette_private.bankruptcy_addresses (
    key        text PRIMARY KEY,                            -- the bankruptcy row's key
    address    text,
    formerly   text
);

-- a possession notice's property (the land's description, often a home's address, or the goods'), the goods'
-- registration, VIN or serial numbers, and a lender or borrower who is a person, or a name the published row does not
-- show: never published, never granted to the session reader
CREATE TABLE IF NOT EXISTS gazette_private.possession_details (
    key           text PRIMARY KEY,                         -- the possession row's key
    mortgagee     text,
    mortgagor     text,
    property      text,
    registration  text
);

-- a published text as the notice printed it, before cut.py cut it before the property it names (a title naming a
-- street address, a company run on into one): never published, never granted to the session reader (hard limit 15)
-- every line held of a notice the Gazette suppresses (its robots file disallows it by number), whole (ruling 142,
-- 4 November 2026); its `notices` row carries status 'suppressed' and no title
CREATE TABLE IF NOT EXISTS gazette_private.suppressed_notices (
    key           text PRIMARY KEY,                         -- gazette/<notice>/suppressed/<n>
    notice        text NOT NULL,
    document      text NOT NULL,
    article       text NOT NULL,
    title         text,
    text          text,
    published_on  date,
    url           text
);

-- what a reader read past for a row, whole (ruling 142, 4 November 2026): an appointee's or a JP's address, a
-- judge's former description, a plaintiff's address for service, a restoration's applicant, a liquidator's contact
-- lines, a record or entry the reader could not take, a revocation's words. Keyed to the notice and the row's place
CREATE TABLE IF NOT EXISTS gazette_private.kept_text (
    key       text PRIMARY KEY,                             -- gazette/<notice>/kept/<n>: the n-th the notice's reader kept
    notice    text NOT NULL,
    document  text NOT NULL,
    place     text NOT NULL,                                -- appointee 2, person 3, entry 4, company 1, notice
    kind      text NOT NULL,
    value     text NOT NULL
);

CREATE TABLE IF NOT EXISTS gazette_private.uncut (
    key        text NOT NULL,                               -- the row's key in the lane's own table
    col        text NOT NULL,                               -- the column cut: title, company, party, …
    value      text NOT NULL,
    PRIMARY KEY (key, col)
);

-- every notice's text as the line read printed it, whole (a suppressed notice's is in suppressed_notices only), and
-- whether cut.find finds a property in it: the search store's text, published only through pub.gazette_notice_text
-- (track S2, 6 December 2026). Regenerable: made again from the documents at every load
CREATE TABLE IF NOT EXISTS gazette_private.notice_texts (
    key            text PRIMARY KEY,                        -- gazette.notices.key
    text           text NOT NULL,
    names_address  boolean NOT NULL
);
