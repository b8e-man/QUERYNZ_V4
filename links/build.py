"""Build the links, the groups and the watch from `links.rows` (plan 4.2).

    python -m links.build [--schema scratch_links] [--links] [--groups] [--watch]

Links are stored as a star inside each component a rule makes: every row
joined to the component's smallest key. Each stored pair satisfies the
rule on its own, and the table is bounded by the rows rather than by the
pairs (a name carried by 300 rows would otherwise be 44,850 links).

- `full-name@1` (rule 1): rows with the same full name key and a middle
  name, one star per full name.
- `name-and-address@1` (rule 2): rows with the same first and last name
  whose companies filed the same registered office, one star per name and
  address; a busy address (more than HUB_FLOOR companies) does not count.
- `source-identifier@1`: a lane's own join between two of its rows (a seat
  and the candidacy that won it; the filing candidate on a candidate return
  and on the amendment that replaces it).
- `official-number@1`: a company shareholder's NZBN to the company; and
  every number a row prints (`row_numbers`, 3 November 2026: a liquidation
  notice's company number, an insolvency's, a retirement village
  operator's, a grant recipient's, a lookup holder's NZBN or charity
  number), to the one body holding it (`number_links`). The number names
  the body; the evidence keeps the name each side files.
- `organisation-sole-company@1` (ruling 106): a donation row's organisation
  name to the one company carrying it, live in the donation's year,
  confirmed; `organisation-name@1`, near, where several companies carry the
  name or the one was not live, and for a declared interest's organisation.
- `organisation-one-live-company@1` (ruling 107): a donation row's
  organisation name carried by several companies, exactly one live in the
  donation's year: confirmed to that one; near where none or more than one
  was live, the reason saying which.
- `organisation-sole-company@2` and `organisation-one-live-company@2`
  (ruling 114): the two rules above with the name looked up on the
  companies, societies, limited partnerships and charities registers
  together (`bodies`), a body on two of them counted once; they replaced
  @1 in the build.
- `organisation-sole-company@3` and `organisation-one-live-company@3`
  (ruling 125): @2 run on every organisation-named row of every people
  view (a shareholder, a director, a declared interest, an officer, a
  Gazette row, a local election return, the donor and disclosure rows),
  "live" judged on the row's own date, never today; a row with no date
  stays near, "undated". They replace @2 in the build (`body_links`), and
  the declared interests' `organisation-name@1` step, which judged on the
  companies register alone.
- `successor-name@1` (ruling 106): two companies under one name, one with
  a year in brackets, and a person confirmed on both: related, "succeeded
  by", never an identity (the groups follow confirmed links only).
- `refiled-name@1` (ruling 109): two companies under one name, neither
  with a year in brackets, the earlier removed and the later registered
  within twelve months of it, and a person confirmed on both: related,
  "delisted/refiled same year", never an identity.
- `member-on-the-day@1` (ruling 116): a speech turn, a written question's
  asker and minister, a Beehive release's minister and a diary release's
  minister, to the one member sitting on the row's day; near where two or
  none sat (`member_day_links`). These rows take no `name-only@1` star.
- `office-holder-on-the-date@1` (ruling 196, 3 December 2026): a dated
  row that is a minister's office ("Minister of Health") to the diary
  release row of the one minister whose own release for the row's month
  lists the portfolio by its own name, confirmed; the release and month in
  the evidence. Several ministers listing it, the written questions or the
  Gazette naming another holder on the day, or a month with no release:
  no link, the row in `holder_conflicts` (`office_holder_links`).
- `name-only@1`: every other shared first and last name, near, with the
  reason; one star per name over the confirmed components.

Groups follow confirmed links and `same` decisions (setting `chain`);
a `not the same` or `contested` decision takes its pair's link out of the
walk; a group whose walk still joins two rows a decision says are not the
same contradicts itself and is contested as a whole (setting
`contested_group`), as is any group the watch flags.

Work tables (`address_counts`, `name_at_address`, `row_regions`,
`name_counts`) are regenerable and are emptied and refilled, never dropped.
"""
from __future__ import annotations

import json
import re
import sys
import time

import links
from links import rows as lrows
from links import rules

RULE_SOURCE = "source-identifier@1"
WATCH_COMMON_FLOOR = 50       # a first-and-last name carried by more than this many director rows is very common

WORK_DDL = """
CREATE TABLE IF NOT EXISTS {s}.address_counts (address_key text PRIMARY KEY, n integer NOT NULL);
CREATE TABLE IF NOT EXISTS {s}.name_at_address (ref text, fl_key text, full_key text, has_middle boolean, name_filed text,
    register text, address_key text, companies_at integer);
CREATE INDEX IF NOT EXISTS name_at_address_keys ON {s}.name_at_address (fl_key, address_key);
CREATE INDEX IF NOT EXISTS name_at_address_ref ON {s}.name_at_address (ref);
CREATE TABLE IF NOT EXISTS {s}.row_regions (ref text PRIMARY KEY, regions text[]);
CREATE TABLE IF NOT EXISTS {s}.name_counts (fl_key text PRIMARY KEY, n integer NOT NULL);
"""


def work_tables(conn, s: str) -> None:
    conn.execute(WORK_DDL.format(s=s))


def hub_table(conn, s: str) -> None:
    conn.execute(f"DELETE FROM {s}.address_counts")
    conn.execute(f"""INSERT INTO {s}.address_counts (address_key, n)
                     SELECT address_key, count(DISTINCT entity_ref) FROM {s}.entity_addresses GROUP BY 1""")
    conn.execute(f"ANALYZE {s}.address_counts")


def owner_full_name_links(conn, s: str) -> dict:
    """`owner-full-name@1` (4 November 2026): a LINZ title owner's row and another row of its full name (a middle name
    present, no politician). Confirmed where the name is corroborated: twice on one title, or on titles at one address
    (`pub_private.linz_title_addresses`, an address of at most OWNER_ADDRESS_TITLES titles), each a star from the
    smallest ref of the title or address. Every other owner row of a full name another row shares is near, to the
    smallest ref outside LINZ where there is one, else to the smallest owner's. Returns the counts."""
    out = {"confirmed_same_title": 0, "near": 0}
    person = "kind = 'person' AND has_middle AND NOT politician"
    if not conn.execute(f"SELECT EXISTS (SELECT 1 FROM {s}.rows WHERE register = 'linz')").fetchone()[0]:
        return out      # no owner rows (a test's schema, or before the LINZ load)
    conn.execute("CREATE TEMP TABLE IF NOT EXISTS owner_names (ref text, full_key text, name_filed text, title_no text)")
    conn.execute("DELETE FROM owner_names")
    conn.execute(f"""INSERT INTO owner_names
        SELECT r.ref, r.full_key, r.name_filed, o.title_no FROM {s}.rows r JOIN pub.linz_title_owners o ON o.key = r.key
        WHERE r.register = 'linz' AND r.{person}""")
    conn.execute("ANALYZE owner_names")
    corroborated = [("title", "SELECT ref, full_key, name_filed, title_no AS place FROM owner_names")]
    if conn.execute("SELECT to_regclass('pub_private.linz_title_addresses') IS NOT NULL").fetchone()[0]:
        corroborated.append(("address", f"""
            SELECT DISTINCT n.ref, n.full_key, n.name_filed, a.address_id::text AS place FROM owner_names n
            JOIN pub_private.linz_title_addresses a ON a.title_no = n.title_no
            WHERE a.address_id IN (SELECT address_id FROM pub_private.linz_title_addresses GROUP BY 1
                                   HAVING count(DISTINCT title_no) <= {rules.OWNER_ADDRESS_TITLES})"""))
    for how, sql in corroborated:
        out[f"confirmed_same_{how}"] = conn.execute(f"""
            WITH p AS ({sql})
            INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
            SELECT least(k.hub COLLATE "C", p.ref), greatest(k.hub COLLATE "C", p.ref), %(rule)s,
                   jsonb_build_object('full_name', p.full_key, 'corroborated_by', %(how)s::text,
                                      'as_filed', jsonb_build_array(h.name_filed, p.name_filed), 'registers', jsonb_build_array('linz', 'linz')),
                   'confirmed', NULL
            FROM p
            JOIN (SELECT full_key, place, min(ref COLLATE "C") COLLATE "default" AS hub FROM p GROUP BY 1, 2
                  HAVING count(DISTINCT ref) > 1) k ON k.full_key = p.full_key AND k.place = p.place
            JOIN owner_names h ON h.ref = k.hub
            WHERE p.ref <> k.hub
            ON CONFLICT DO NOTHING""", {"rule": rules.RULE_OWNER_FULL, "how": how}).rowcount
    out["near"] = conn.execute(f"""
        WITH hubs AS (
            SELECT full_key, coalesce(min(ref COLLATE "C") FILTER (WHERE register <> 'linz'), min(ref COLLATE "C")) COLLATE "default" AS hub
            FROM {s}.rows WHERE {person} AND full_key IN (SELECT full_key FROM owner_names)
            GROUP BY 1 HAVING count(*) > 1)
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(k.hub COLLATE "C", n.ref), greatest(k.hub COLLATE "C", n.ref), %(rule)s,
               jsonb_build_object('full_name', n.full_key, 'as_filed', jsonb_build_array(h.name_filed, n.name_filed),
                                  'registers', jsonb_build_array(h.register, 'linz')),
               'near', %(reason)s
        FROM owner_names n JOIN hubs k ON k.full_key = n.full_key JOIN {s}.rows h ON h.ref = k.hub
        WHERE n.ref <> k.hub
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_OWNER_FULL, "reason": rules.NEAR_OWNER_NAME_ALONE}).rowcount
    return out


def build_links(conn, s: str, log=print, reader=None) -> dict:
    t0 = time.monotonic()
    out = {}
    work_tables(conn, s)
    conn.execute(f"DELETE FROM {s}.links")
    conn.execute(f"DELETE FROM {s}.different")
    conn.execute(f"ALTER SEQUENCE {s}.links_link_id_seq RESTART WITH 1")
    hub_table(conn, s)
    # rule 1: the full name with a middle name
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(m.ref COLLATE "C", r.ref), greatest(m.ref COLLATE "C", r.ref), %(rule)s,
               jsonb_build_object('full_name', r.full_key, 'middle', r.middle, 'as_filed', jsonb_build_array(m.name_filed, r.name_filed),
                                  'registers', jsonb_build_array(m.register, r.register)),
               'confirmed', NULL
        FROM {s}.rows r
        JOIN (SELECT full_key, min(ref COLLATE "C") COLLATE "default" AS ref FROM {s}.rows
              WHERE kind = 'person' AND has_middle AND NOT politician AND register <> 'linz' GROUP BY full_key HAVING count(*) > 1) k
             ON k.full_key = r.full_key
        JOIN {s}.rows m ON m.ref = k.ref
        WHERE r.kind = 'person' AND r.has_middle AND NOT r.politician AND r.register <> 'linz' AND r.ref <> k.ref""", {"rule": rules.RULE_FULL})
    out[rules.RULE_FULL] = conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s", (rules.RULE_FULL,)).fetchone()[0]
    log(f"links.build: {rules.RULE_FULL}: {out[rules.RULE_FULL]} ({time.monotonic() - t0:.0f} s)")
    out[rules.RULE_OWNER_FULL] = owner_full_name_links(conn, s)
    log(f"links.build: {rules.RULE_OWNER_FULL}: {out[rules.RULE_OWNER_FULL]} ({time.monotonic() - t0:.0f} s)")
    # rule 2: first and last name at the same quiet registered office; middle names must not differ
    conn.execute(f"DELETE FROM {s}.name_at_address")
    conn.execute(f"""
        INSERT INTO {s}.name_at_address
        SELECT r.ref, r.fl_key, r.full_key, r.has_middle, r.name_filed, r.register, a.address_key, c.n
        FROM {s}.rows r
        JOIN {s}.entity_addresses a ON a.entity_ref = r.entity_ref
        JOIN {s}.address_counts c ON c.address_key = a.address_key
        WHERE r.kind = 'person' AND NOT r.politician AND r.fl_key IS NOT NULL AND c.n <= {rules.HUB_FLOOR}""")
    conn.execute(f"ANALYZE {s}.name_at_address")
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT DISTINCT ON (least(m.ref COLLATE "C", r.ref), greatest(m.ref COLLATE "C", r.ref))
               least(m.ref COLLATE "C", r.ref), greatest(m.ref COLLATE "C", r.ref), %(rule)s,
               jsonb_build_object('first_last', r.fl_key, 'shared_address', r.address_key, 'companies_at_address', r.companies_at,
                                  'as_filed', jsonb_build_array(m.name_filed, r.name_filed), 'registers', jsonb_build_array(m.register, r.register)),
               'confirmed', NULL
        FROM {s}.name_at_address r
        JOIN (SELECT fl_key, address_key, min(ref COLLATE "C") COLLATE "default" AS ref FROM {s}.name_at_address GROUP BY 1, 2 HAVING count(DISTINCT ref) > 1) k
             ON k.fl_key = r.fl_key AND k.address_key = r.address_key
        JOIN {s}.name_at_address m ON m.ref = k.ref AND m.address_key = k.address_key
        WHERE r.ref <> k.ref
          AND NOT (r.has_middle AND m.has_middle AND r.full_key <> m.full_key)
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_ADDRESS})
    out[rules.RULE_ADDRESS] = conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s", (rules.RULE_ADDRESS,)).fetchone()[0]
    log(f"links.build: {rules.RULE_ADDRESS}: {out[rules.RULE_ADDRESS]} ({time.monotonic() - t0:.0f} s)")
    # the lane's own join: a seat and the candidacy that won it
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(('house:' || m.key) COLLATE "C", 'house:' || m.candidate), greatest(('house:' || m.key) COLLATE "C", 'house:' || m.candidate), %(rule)s,
               jsonb_build_object('join', 'pub.members.candidate', 'election', m.election, 'electorate', m.electorate),
               'confirmed', NULL
        FROM pub.members m JOIN pub.candidates c ON c.key = m.candidate
        ON CONFLICT DO NOTHING""", {"rule": RULE_SOURCE})
    # the lane's own join: the filing candidate on an original candidate return and on the amendment the Commission says replaces it
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(('candidate_returns:' || o.key) COLLATE "C", 'candidate_returns:' || n.key), greatest(('candidate_returns:' || o.key) COLLATE "C", 'candidate_returns:' || n.key), %(rule)s,
               jsonb_build_object('join', 'pub.candidate_return_totals.replaced_by', 'year', o.year, 'electorate', o.electorate,
                                  'as_filed', jsonb_build_array(a.name_filed, b.name_filed), 'registers', jsonb_build_array('candidate_returns', 'candidate_returns')),
               'confirmed', NULL
        FROM pub.candidate_return_totals o JOIN pub.candidate_return_totals n ON n.key = o.replaced_by || '/declaration'
        JOIN {s}.rows a ON a.ref = 'candidate_returns:' || o.key JOIN {s}.rows b ON b.ref = 'candidate_returns:' || n.key
        WHERE o.replaced_by IS NOT NULL
        ON CONFLICT DO NOTHING""", {"rule": RULE_SOURCE})
    # the lane's own join: a Companies Office lookup's role row and the director row the register files it as (`held_key`)
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(a.ref COLLATE "C", b.ref), greatest(a.ref COLLATE "C", b.ref), %(rule)s,
               jsonb_build_object('join', 'pub.company_lookup_roles.held_key', 'as_filed', jsonb_build_array(a.name_filed, b.name_filed),
                                  'registers', jsonb_build_array('companies', 'companies')),
               'confirmed', NULL
        FROM pub.company_lookup_roles lr
        JOIN {s}.rows a ON a.ref = 'companies:' || lr.key
        JOIN {s}.rows b ON b.ref = 'companies:' || lr.held_key AND b.view = 'directors'
        WHERE lr.held_key IS NOT NULL
        ON CONFLICT DO NOTHING""", {"rule": RULE_SOURCE})
    out[RULE_SOURCE] = conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s", (RULE_SOURCE,)).fetchone()[0]
    # the number is the link
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(('companies:' || sh.key) COLLATE "C", 'companies:' || c.key), greatest(('companies:' || sh.key) COLLATE "C", 'companies:' || c.key), %(rule)s,
               jsonb_build_object('number', 'NZBN', 'value', sh.holder_nzbn, 'holder', sh.name, 'company', c.name), 'confirmed', NULL
        FROM pub.shareholders sh JOIN pub.companies c ON c.nzbn = sh.holder_nzbn
        WHERE sh.shareholder_type = 'company' AND sh.holder_nzbn IS NOT NULL AND sh.holder_nzbn <> ''
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_NUMBER})
    # every other printed number (3 November 2026): a row's NZBN, company number or charity number to the one body holding it
    out["numbers"] = number_links(conn, s)
    out[rules.RULE_NUMBER] = conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s", (rules.RULE_NUMBER,)).fetchone()[0]
    log(f"links.build: {rules.RULE_NUMBER}: {out[rules.RULE_NUMBER]} ({time.monotonic() - t0:.0f} s)")
    # every organisation-named row (ruling 125: a donation row, a declared interest, a holding, a directorship, an officer, a Gazette
    # row, a local election return): confirmed to the one body of its name live on the row's own date, or the one of several live
    # on it, on the companies, societies, limited partnerships and charities registers together (@3 of rulings 106 (1), 107, 114)
    out[rules.RULE_SOLE_BODY_DATED] = body_links(conn, s)
    log(f"links.build: {rules.RULE_SOLE_BODY_DATED}, {rules.RULE_ONE_LIVE_BODY_DATED}: {out[rules.RULE_SOLE_BODY_DATED]} "
        f"({time.monotonic() - t0:.0f} s)")
    out[rules.RULE_ORG_NAME] = conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s", (rules.RULE_ORG_NAME,)).fetchone()[0]
    log(f"links.build: {rules.RULE_ORG_NAME}: {out[rules.RULE_ORG_NAME]} ({time.monotonic() - t0:.0f} s)")
    # a name never outweighs a number: a row whose printed number names one body is not confirmed by its name to another
    out["name_links_turned_near_by_a_number"] = number_over_name(conn, s)
    log(f"links.build: name links turned near by a number: {out['name_links_turned_near_by_a_number']} ({time.monotonic() - t0:.0f} s)")
    conn.commit()
    # the rules of links-2: the House's own rows to their seats; declared interests to companies and the member's own directorships;
    # the donation registers' named circumstances; companies under one name; one candidate under two printings
    for name, step in ((rules.RULE_SEAT, seat_links), (rules.RULE_MEMBER_DAY, member_day_links), (rules.RULE_DECLARED, declared_links),
                       ("donor rules", donor_links),
                       (rules.RULE_COMPANY_NAME, company_name_links), (rules.RULE_SAME_PARTY, same_party_links),
                       (rules.RULE_NAME_FORM, name_form_links)):
        out[name] = step(conn, s, reader=reader) if step is member_day_links else step(conn, s)
        log(f"links.build: {name}: {out[name]} ({time.monotonic() - t0:.0f} s)")
    out[rules.RULE_NUMBER] = conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s", (rules.RULE_NUMBER,)).fetchone()[0]
    # ruling 196 (3 December 2026): a dated minister's office to the one minister whose diary for the month lists the
    # portfolio; the conflicts (several ministers, another source naming another holder, no release) watched, never resolved
    out[rules.RULE_OFFICE_HOLDER] = office_holder_links(conn, s)
    log(f"links.build: {rules.RULE_OFFICE_HOLDER}: {out[rules.RULE_OFFICE_HOLDER]['links']} links, "
        f"conflicts {out[rules.RULE_OFFICE_HOLDER]['conflict_rows']} ({time.monotonic() - t0:.0f} s)")
    # a registered party by each of its names (C, Arthur, 27 November 2026)
    out[rules.RULE_PARTY_NAME] = party_name_links(conn, s)
    log(f"links.build: {rules.RULE_PARTY_NAME}: {out[rules.RULE_PARTY_NAME]} ({time.monotonic() - t0:.0f} s)")
    # a Real Estate Authority licence number printed on two decisions (3 November 2026)
    out[rules.RULE_LICENCE] = licence_links(conn, s)
    log(f"links.build: {rules.RULE_LICENCE}: {out[rules.RULE_LICENCE]} ({time.monotonic() - t0:.0f} s)")
    # a Building Practitioners Board decision and the licence register, by the licence number (9 November 2026)
    out[rules.RULE_LBP] = lbp_links(conn, s)
    log(f"links.build: {rules.RULE_LBP}: {out[rules.RULE_LBP]} ({time.monotonic() - t0:.0f} s)")
    # ruling 1 (3 November 2026): a court party and the company whose number its judgment prints, tied by the party's name
    out[rules.RULE_JUDGMENT_NUMBER] = judgment_number_links(conn, s)
    log(f"links.build: {rules.RULE_JUDGMENT_NUMBER}: {out[rules.RULE_JUDGMENT_NUMBER]} ({time.monotonic() - t0:.0f} s)")
    # ruling 142 (4 November 2026): the rules that read a private value, an address, an email or a phone (links.identifiers)
    from links import identifiers
    out["identifiers"] = identifiers.build(conn, s, log)
    # two people who sit together on two bodies are the same two people (Arthur, 25 November 2026)
    out[rules.RULE_SHARED_ASSOCIATE] = associate_links(conn, s, reader=reader)
    log(f"links.build: {rules.RULE_SHARED_ASSOCIATE}: {out[rules.RULE_SHARED_ASSOCIATE]} ({time.monotonic() - t0:.0f} s)")
    # a name a text reader's model read is its own, lower tier (Arthur, 1 November 2026): whatever rule matched it, a link
    # that touches one is near, never confirmed, so a model's row never joins a group nor carries one entity to another
    out["model_rows_near_only"] = model_tier(conn, s)
    log(f"links.build: model rows near only: {out['model_rows_near_only']} ({time.monotonic() - t0:.0f} s)")
    # every confirmed link is made: the components they make (and the decisions) are what the two last steps read
    comp, _ = components(conn, s)
    # related: a company and its successor under one name, a person confirmed on both (ruling 106 (2)); never followed by the groups
    out[rules.RULE_SUCCESSOR] = successor_links(conn, s, comp)
    log(f"links.build: {rules.RULE_SUCCESSOR}: {out[rules.RULE_SUCCESSOR]} ({time.monotonic() - t0:.0f} s)")
    # related: a company removed and refiled under its name within twelve months, a person confirmed on both (ruling 109)
    out[rules.RULE_REFILED] = refiled_links(conn, s, comp)
    log(f"links.build: {rules.RULE_REFILED}: {out[rules.RULE_REFILED]} ({time.monotonic() - t0:.0f} s)")
    # near: every other shared first and last name, one star per name over the confirmed components
    out[rules.RULE_NAME_ONLY] = near_links(conn, s, log, reader=reader, comp=comp)
    conn.commit()
    conn.execute(f"ANALYZE {s}.links")
    conn.commit()
    out["seconds"] = round(time.monotonic() - t0, 1)
    return out


def number_target(conn, s: str) -> None:
    """The temporary table `number_target` (gone at the commit): each NZBN, company number and charity number `bodies`
    holds, with the body (`min` where several, `bodies` counting them) and the body's own row's name. An NZBN held by
    one Companies Office or societies body and by charities standing apart from it (ruling 197: a charity is a body by
    its charity number) names that one body: the NZBN is issued to it, and the charities register prints it. An NZBN
    held by several charities alone names several bodies."""
    conn.execute(f"""
        CREATE TEMP TABLE IF NOT EXISTS number_target ON COMMIT DROP AS
        WITH x AS (SELECT 'nzbn' AS kind, nzbn AS value, body, entity_ref, name FROM {s}.bodies WHERE nzbn IS NOT NULL
                   UNION ALL
                   SELECT 'company_number', number, body, entity_ref, name FROM {s}.bodies WHERE register = 'companies' AND kind = 'companies'
                                                                                          AND number IS NOT NULL
                   UNION ALL
                   SELECT 'charity_number', number, body, entity_ref, name FROM {s}.bodies WHERE register = 'charities' AND number IS NOT NULL),
             issued AS (SELECT kind, value FROM x WHERE kind = 'nzbn' GROUP BY 1, 2
                        HAVING count(DISTINCT body) > 1 AND count(DISTINCT body) FILTER (WHERE body NOT LIKE 'charities:%%') = 1)
        SELECT x.kind, x.value, min(x.body COLLATE "C") COLLATE "default" AS body, count(DISTINCT x.body) AS bodies,
               (array_agg(x.name ORDER BY (x.entity_ref = x.body) DESC, x.entity_ref {links.ORDER}))[1] AS name
        FROM x LEFT JOIN issued i ON i.kind = x.kind AND i.value = x.value
        WHERE i.value IS NULL OR x.body NOT LIKE 'charities:%%'
        GROUP BY 1, 2""")


def number_links(conn, s: str) -> dict:
    """`official-number@1` from `row_numbers` (3 November 2026): a row that
    prints an NZBN, a company number or a charity number, confirmed to the
    one body of `bodies` holding it (an NZBN on any of the four registers; a
    company number on the companies register itself; a charity number on
    the charities register), the body being the entity (`bodies.body`: a
    charity of a company's NZBN is that company). A number no body holds, or
    more than one, makes no link. Returns the counts by view: printed,
    joined, not held."""
    number_target(conn, s)
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT DISTINCT ON (least(n.ref COLLATE "C", t.body), greatest(n.ref COLLATE "C", t.body))
               least(n.ref COLLATE "C", t.body), greatest(n.ref COLLATE "C", t.body), %(rule)s,
               jsonb_build_object('number', CASE n.kind WHEN 'nzbn' THEN 'NZBN' WHEN 'company_number' THEN 'company number'
                                                   ELSE 'charity number' END,
                                  'value', n.value, 'view', n.view, 'as_filed', r.name_filed, 'company', t.name,
                                  'registers', jsonb_build_array(r.register, split_part(t.body, ':', 1))),
               'confirmed', NULL
        FROM {s}.row_numbers n
        JOIN {s}.rows r ON r.ref = n.ref
        JOIN number_target t ON t.kind = n.kind AND t.value = n.value AND t.bodies = 1
        WHERE n.ref <> t.body
        ORDER BY least(n.ref COLLATE "C", t.body), greatest(n.ref COLLATE "C", t.body), n.kind
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_NUMBER})
    out = {}
    for view, printed, joined, several, held_not in conn.execute(f"""
            SELECT n.view, count(*), count(*) FILTER (WHERE t.bodies = 1), count(*) FILTER (WHERE t.bodies > 1),
                   count(*) FILTER (WHERE t.value IS NULL)
            FROM {s}.row_numbers n JOIN {s}.rows r ON r.ref = n.ref
            LEFT JOIN number_target t ON t.kind = n.kind AND t.value = n.value
            GROUP BY 1 ORDER BY 1""").fetchall():
        out[view] = {"printed": int(printed), "one_body": int(joined), "several_bodies": int(several), "not_held": int(held_not)}
    conn.commit()
    return out


def party_name_links(conn, s: str) -> int:
    """`party-name@1`: the rows of the parties register's names (links.rows view party_names) of one registered party,
    a star per party from its smallest ref, confirmed: the register itself files them under the party's key
    ("ec-party/1994-12-02/af3607addd1b/name/...", ".../abbreviation/...", a short form ".../short")."""
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        WITH p AS (SELECT ref, name_filed,
                          regexp_replace(key, '/(name|abbreviation|printed)/[^/]+(/short)?$', '') AS party
                   FROM {s}.rows WHERE view = 'party_names'),
             head AS (SELECT party, min(ref COLLATE "C") COLLATE "default" AS ref FROM p GROUP BY 1 HAVING count(*) > 1)
        SELECT least(h.ref COLLATE "C", x.ref), greatest(h.ref COLLATE "C", x.ref), %(rule)s,
               jsonb_build_object('party', x.party, 'as_filed', jsonb_build_array(m.name_filed, x.name_filed),
                                  'registers', jsonb_build_array('parties', 'parties')),
               'confirmed', NULL
        FROM p x JOIN head h ON h.party = x.party JOIN p m ON m.ref = h.ref
        WHERE x.ref <> h.ref
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_PARTY_NAME})
    n = conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s", (rules.RULE_PARTY_NAME,)).fetchone()[0]
    conn.commit()
    return int(n)


def licence_links(conn, s: str) -> dict:
    """`licence-number@1` (3 November 2026): the rows of pub.rea_parties that print one licence number, a star per number
    from its smallest ref: confirmed where the two rows are of one kind (a person, or an agency) and their names agree,
    near with `rules.NEAR_LICENCE_KINDS` where the kinds differ and `rules.NEAR_LICENCE_NAMES` where the names do. The evidence says whether the two names agree (the first and last name
    key, or the organisation key). Returns the counts; the view not published makes no link."""
    if conn.execute("SELECT to_regclass('pub.rea_parties')").fetchone()[0] is None:
        return {"view": "not published"}
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        WITH lic AS (SELECT r.ref, r.kind, r.name_key, coalesce(r.fl_key, r.name_key) AS nk, r.name_filed, upper(btrim(p.licence_number)) AS number
                     FROM pub.rea_parties p JOIN {s}.rows r ON r.ref = 'real_estate_authority:' || p.key
                     WHERE coalesce(btrim(p.licence_number), '') <> ''),
             head AS (SELECT number, min(ref COLLATE "C") COLLATE "default" AS ref FROM lic GROUP BY 1 HAVING count(*) > 1)
        SELECT least(h.ref COLLATE "C", l.ref), greatest(h.ref COLLATE "C", l.ref), %(rule)s,
               jsonb_build_object('number', 'licence number', 'value', l.number, 'names_agree', m.nk = l.nk,
                                  'as_filed', jsonb_build_array(m.name_filed, l.name_filed),
                                  'registers', jsonb_build_array('real_estate_authority', 'real_estate_authority')),
               CASE WHEN m.kind = l.kind AND m.nk = l.nk THEN 'confirmed' ELSE 'near' END,
               CASE WHEN m.kind <> l.kind THEN %(near)s WHEN m.nk <> l.nk THEN %(names)s END
        FROM lic l JOIN head h ON h.number = l.number JOIN lic m ON m.ref = h.ref
        WHERE l.ref <> h.ref
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_LICENCE, "near": rules.NEAR_LICENCE_KINDS,
                                               "names": rules.NEAR_LICENCE_NAMES})
    row = conn.execute(f"""SELECT count(*), count(*) FILTER (WHERE grade = 'confirmed'),
                                  count(*) FILTER (WHERE NOT (evidence->>'names_agree')::boolean)
                           FROM {s}.links WHERE rule = %s""", (rules.RULE_LICENCE,)).fetchone()
    conn.commit()
    return {"links": int(row[0]), "confirmed": int(row[1]), "names_differ": int(row[2])}


def lbp_links(conn, s: str) -> dict:
    """`lbp-number@1` (Arthur, 9 November 2026): a Building Practitioners Board decision's row and the licence register's row
    of the licence number it prints (spaces out, case folded; a number the register holds more than once makes no link):
    confirmed on a full match, the first and last name key equal; near with `rules.NEAR_LBP_SURNAME` where the decision
    prints the surname alone and it is the licensee's, and with `rules.NEAR_LBP_NAMES` otherwise. The evidence says which.
    Returns the counts; either view not published makes no link."""
    if conn.execute("SELECT to_regclass('pub.building_practitioner_decisions')").fetchone()[0] is None:
        return {"view": "building_practitioner_decisions not published"}
    if conn.execute("SELECT to_regclass('pub.building_practitioners')").fetchone()[0] is None:
        return {"view": "building_practitioners not published"}
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        WITH dec AS (SELECT r.ref, coalesce(r.fl_key, '') AS fl, lower(coalesce(r.family, '')) AS fam, r.name_filed,
                            upper(regexp_replace(d.lbp_number, '\\s', '', 'g')) AS number
                     FROM pub.building_practitioner_decisions d JOIN {s}.rows r ON r.ref = 'building_practitioners:' || d.key
                     WHERE coalesce(btrim(d.lbp_number), '') <> '' AND r.kind = 'person'),
             lic AS (SELECT min(r.ref COLLATE "C") COLLATE "default" AS ref, min(coalesce(r.fl_key, '')) AS fl,
                            min(lower(coalesce(r.family, ''))) AS fam, min(r.name_filed) AS name_filed,
                            upper(regexp_replace(p.licence_number, '\\s', '', 'g')) AS number
                     FROM pub.building_practitioners p JOIN {s}.rows r ON r.ref = 'building_practitioners:' || p.key
                     WHERE coalesce(btrim(p.licence_number), '') <> ''
                     GROUP BY 5 HAVING count(*) = 1),
             m AS (SELECT d.ref AS a, l.ref AS b, d.number, d.name_filed AS da, l.name_filed AS lb,
                          CASE WHEN d.fl <> '' AND d.fl = l.fl THEN 'full'
                               WHEN d.fl = '' AND d.fam <> '' AND d.fam = l.fam THEN 'surname' ELSE 'differ' END AS how
                   FROM dec d JOIN lic l ON l.number = d.number)
        SELECT least(a COLLATE "C", b), greatest(a COLLATE "C", b), %(rule)s,
               jsonb_build_object('number', 'licence number', 'value', number, 'names', how, 'as_filed', jsonb_build_array(da, lb),
                                  'registers', jsonb_build_array('building_practitioners', 'building_practitioners')),
               CASE WHEN how = 'full' THEN 'confirmed' ELSE 'near' END,
               CASE how WHEN 'surname' THEN %(surname)s WHEN 'differ' THEN %(names)s END
        FROM m
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_LBP, "surname": rules.NEAR_LBP_SURNAME, "names": rules.NEAR_LBP_NAMES})
    row = conn.execute(f"""SELECT count(*), count(*) FILTER (WHERE grade = 'confirmed'), count(*) FILTER (WHERE evidence->>'names' = 'surname'),
                                  count(*) FILTER (WHERE evidence->>'names' = 'differ')
                           FROM {s}.links WHERE rule = %s""", (rules.RULE_LBP,)).fetchone()
    conn.commit()
    return {"links": int(row[0]), "confirmed": int(row[1]), "surname_only": int(row[2]), "names_differ": int(row[3])}


def number_over_name(conn, s: str) -> int:
    """A row `official-number@1` confirms to one body by the number it prints is never confirmed by its name to another
    (3 November 2026: two confirmed links to two bodies would make the two one entity). Each such confirmed
    `organisation-sole-company@3` or `organisation-one-live-company@3` link is turned near with `rules.NEAR_NUMBER_ELSEWHERE`.
    A row printing an NZBN that several charities alone carry (ruling 197: each its own body, so the number confirms to
    none) is held the same way to those bodies: its name may confirm it to one of them, never to a body outside them.
    Returns how many."""
    conn.execute(f"""
        CREATE TEMP TABLE IF NOT EXISTS numbered ON COMMIT DROP AS
        SELECT l.row_a AS ref, l.row_b AS body FROM {s}.links l JOIN (SELECT DISTINCT ref FROM {s}.row_numbers) n ON n.ref = l.row_a
        WHERE l.rule = %(number)s AND l.grade = 'confirmed'
        UNION
        SELECT l.row_b, l.row_a FROM {s}.links l JOIN (SELECT DISTINCT ref FROM {s}.row_numbers) n ON n.ref = l.row_b
        WHERE l.rule = %(number)s AND l.grade = 'confirmed'
        UNION
        -- ruling 197: an NZBN several charities carry, each its own body, confirms to none, and its row's name chooses only
        -- among them
        SELECT n.ref, b.body FROM {s}.row_numbers n JOIN {s}.bodies b ON b.nzbn = n.value
        WHERE n.kind = 'nzbn' AND n.value IN (SELECT nzbn FROM {s}.bodies WHERE nzbn IS NOT NULL GROUP BY 1
                                              HAVING count(DISTINCT body) > 1 AND bool_and(body LIKE 'charities:%%'))""",
                 {"number": rules.RULE_NUMBER})
    n = 0
    for mine, other in (("row_a", "row_b"), ("row_b", "row_a")):
        n += conn.execute(f"""
            UPDATE {s}.links l SET grade = 'near', reason = %(reason)s
            FROM (SELECT DISTINCT ref FROM numbered) nr
            WHERE l.grade = 'confirmed' AND l.rule = ANY(%(rules)s) AND l.{mine} = nr.ref
              AND NOT EXISTS (SELECT 1 FROM numbered x WHERE x.ref = nr.ref AND x.body = l.{other})""",
                          {"reason": rules.NEAR_NUMBER_ELSEWHERE,
                           "rules": [rules.RULE_SOLE_BODY_DATED, rules.RULE_ONE_LIVE_BODY_DATED]}).rowcount
    conn.commit()
    return n


#: the courts lane's ruled numbers view (registers/courts/check.py NUMBERS_VIEW): a company's NZBN or company number by document
COURT_NUMBERS_VIEW = "pub.court_company_numbers"


def judgment_number_links(conn, s: str) -> dict:
    """`judgment-number@1` (ruling 1, 3 November 2026): each NZBN or company number a court document prints
    (`COURT_NUMBERS_VIEW`) that names one body of `bodies`, against every body-named row of that document in the two court
    views (`rules.JUDGMENT_NUMBER_VIEWS`), judged by `rules.judgment_numbers`: the row whose name key is one of the body's is
    confirmed to it; one body party under another name is near. A text reader's row is turned near by the model tier after.
    The view not yet published (the courts lane publishes it at its load) makes no link. Returns the counts."""
    if conn.execute("SELECT to_regclass(%s)", (COURT_NUMBERS_VIEW,)).fetchone()[0] is None:
        return {"view": "not published"}
    number_target(conn, s)
    printed = conn.execute(f"""SELECT count(*), count(*) FILTER (WHERE t.bodies = 1), count(DISTINCT p.document) FILTER (WHERE t.bodies = 1)
                               FROM (SELECT DISTINCT document, kind, btrim(value) AS value FROM {COURT_NUMBERS_VIEW}) p
                               LEFT JOIN number_target t ON t.kind = p.kind AND t.value = p.value""").fetchone()
    cands = conn.execute(f"""
        WITH printed AS (SELECT document, kind, btrim(value) AS value, min(page) AS page FROM {COURT_NUMBERS_VIEW} GROUP BY 1, 2, 3),
             named AS (SELECT p.document, p.kind, p.value, p.page, t.body, t.name FROM printed p
                       JOIN number_target t ON t.kind = p.kind AND t.value = p.value AND t.bodies = 1)
        SELECT n.document, n.kind, n.value, n.page, n.body, n.name, r.ref, r.view, r.name_key, r.name_filed,
               EXISTS (SELECT 1 FROM {s}.bodies b WHERE b.body = n.body AND b.org_key = r.name_key)
        FROM named n JOIN {s}.rows r ON r.document = n.document AND r.view = ANY(%s) AND r.kind = 'organisation'""",
                         (list(rules.JUDGMENT_NUMBER_VIEWS),)).fetchall()
    keys = ("document", "kind", "value", "page", "body", "company", "ref", "view", "name_key", "name_filed", "name_matches")
    counts, judged = rules.judgment_numbers([dict(zip(keys, c)) for c in cands])
    _insert_judged(conn, s, [(ref, body, j) for ref, body, j in judged if ref != body])
    conn.commit()
    return {"printed": int(printed[0]), "naming_one_body": int(printed[1]), "documents": int(printed[2]),
            "documents_with_a_body_party": len({c[0] for c in cands}), "by_outcome": counts,
            "confirmed": sum(1 for *_, j in judged if j["grade"] == "confirmed"), "near": sum(1 for *_, j in judged if j["grade"] == "near")}


MODEL_TIER = "a name a text reader's model read: near, never confirmed (its own tier, 1 November 2026)"


def model_tier(conn, s: str) -> int:
    """Turn every confirmed link that touches a row of links.rows.MODEL_VIEWS to near, with MODEL_TIER as its reason."""
    n = conn.execute(f"""UPDATE {s}.links l SET grade = 'near', reason = %s
                         WHERE l.grade = 'confirmed'
                           AND EXISTS (SELECT 1 FROM {s}.rows r WHERE r.ref IN (l.row_a, l.row_b) AND r.view = ANY(%s))""",
                     (MODEL_TIER, sorted(lrows.MODEL_VIEWS))).rowcount
    conn.commit()
    return n


#: an electorate name as the House and the Commission print it, folded for equality (macrons to plain letters, letters only)
_PLACE = "lower(regexp_replace(translate(coalesce({x}, ''), 'āēīōūĀĒĪŌŪ', 'aeiouAEIOU'), '[^A-Za-z]', '', 'g'))"


def _count(conn, s: str, rule: str) -> int:
    return conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s", (rule,)).fetchone()[0]


def _insert_judged(conn, s: str, pairs: list) -> None:
    """Store what a pure rule returned: [(row, other, {rule, grade, reason, evidence})]."""
    with conn.cursor() as w:
        w.executemany(f"INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason, relation) "
                      f"VALUES (%s, %s, %s, %s::jsonb, %s, %s, %s) ON CONFLICT DO NOTHING",
                      [(*links.pair(a, b), j["rule"], json.dumps(j["evidence"], default=str), j["grade"], j["reason"], j.get("relation"))
                       for a, b, j in pairs])


def body_links(conn, s: str) -> dict:
    """`organisation-sole-company@3` and `organisation-one-live-company@3`
    (ruling 125): every organisation-named row of every people view against
    every body on the four registers (`bodies`) under its name key, a body on
    two registers counted once, judged by `rules.body_on_date` with all of
    each body's register rows (their dates decide whether it was live on the
    row's own date); near under `organisation-name@1` otherwise, the reason
    naming the registers that hold the name and saying which, or "undated"
    where the row carries no date (`pub.shareholders` today). It replaces
    @2's step (the donation rows alone, ruling 114) and the declared
    interests' near step on the companies register alone. Returns the counts
    by view."""
    matched = conn.execute(f"""
        SELECT r.ref, r.register, r.view, r.name_filed, r.name_key, r.started_on, r.ended_on,
               array_agg(DISTINCT b.body), array_agg(DISTINCT b.entity_ref)
        FROM {s}.rows r JOIN {s}.bodies b ON b.org_key = r.name_key
        WHERE r.kind = 'organisation'
        GROUP BY 1, 2, 3, 4, 5, 6, 7""").fetchall()
    rows_of: dict = {}
    for body, ref, register, kind, number, name, reg, rem, undated in conn.execute(f"""
            SELECT body, entity_ref, register, kind, number, name, registered_on, removed_on, removal_undated FROM {s}.bodies
            WHERE body = ANY(%s) ORDER BY body COLLATE "C", entity_ref COLLATE "C" """, (sorted({b for m in matched for b in m[7]}),)).fetchall():
        rows_of.setdefault(body, {})[ref] = {"entity_ref": ref, "register": register, "kind": kind, "number": number, "name": name,
                                             "registered_on": reg, "removed_on": rem, "removal_undated": undated}
    pairs, by_view = [], {}
    for ref, register, view, filed, key, start, end, bodies, named in matched:
        row = {"ref": ref, "register": register, "view": view, "name_filed": filed, "name_key": key, "started_on": start, "ended_on": end}
        named = set(named)
        judged = rules.body_on_date(row, [{"body": b, "rows": [dict(r, named=r["entity_ref"] in named) for r in rows_of[b].values()]}
                                          for b in bodies])
        pairs += [(ref, j["entity_ref"], j) for j in judged]
        v = by_view.setdefault(view, {"rows_with_a_body_of_the_name": 0, "undated_rows": 0, "confirmed": 0,
                                      "confirmed_one_live_of_several": 0, "near": {}})
        v["rows_with_a_body_of_the_name"] += 1
        v["undated_rows"] += start is None
        for j in judged:
            if j["rule"] == rules.RULE_SOLE_BODY_DATED:
                v["confirmed"] += 1
            elif j["rule"] == rules.RULE_ONE_LIVE_BODY_DATED:
                v["confirmed_one_live_of_several"] += 1
            else:
                k = j["evidence"]["outcome"]
                v["near"][k] = v["near"].get(k, 0) + 1
    _insert_judged(conn, s, pairs)
    conn.commit()
    by_register: dict = {}
    for _, _, j in pairs:
        if j["grade"] == "confirmed":
            by_register[j["evidence"]["register"]] = by_register.get(j["evidence"]["register"], 0) + 1
    out = {"rows_with_a_body_of_the_name": len(matched), "undated_rows": sum(1 for m in matched if m[5] is None),
           "confirmed": sum(v["confirmed"] for v in by_view.values()),
           "confirmed_one_live_of_several": sum(v["confirmed_one_live_of_several"] for v in by_view.values()),
           "confirmed_by_register": by_register, "near": {}, "by_view": {v: by_view[v] for v in sorted(by_view)}}
    for v in by_view.values():
        for k, n in v["near"].items():
            out["near"][k] = out["near"].get(k, 0) + n
    return out


def seat_links(conn, s: str) -> dict:
    """`seat-and-window@1`: a row the House publishes about a sitting member
    (an interests return, an expense line) joined to the seat whose term
    covers the row's date, under the same first and last name, the
    electorate agreeing where the row prints one ('List' to a list seat).
    Confirmed when every seat that fits is one member: one party, and no
    two middle names (the seats before and after an election are one
    person's, under either printing of the name); near with the reason
    when two members of the name sat in the window. Middle names that
    differ on both rows take the pair out."""
    conn.execute(f"""
        CREATE TEMP TABLE seat_fit ON COMMIT DROP AS
        WITH seat AS (
            SELECT r.ref, r.fl_key, r.full_key, r.has_middle, r.name_key, m.key AS seat_key, m.from_on, coalesce(m.ended_on, m.to_by) AS to_on,
                   m.route, e.name AS electorate_name, m.party_registered, m.election
            FROM {s}.rows r JOIN pub.members m ON r.ref = 'house:' || m.key LEFT JOIN pub.electorates e ON e.key = m.electorate
            WHERE r.view = 'members' AND r.fl_key IS NOT NULL),
        published AS (
            SELECT r.ref, r.view, r.fl_key, r.full_key, r.has_middle, r.name_filed, r.started_on, coalesce(r.ended_on, r.started_on) AS ended_on,
                   x.electorate
            FROM {s}.rows r LEFT JOIN pub.mp_interest_returns x ON r.view = 'mp_interest_returns' AND r.ref = 'mp_interests:' || x.key
            WHERE r.view IN ('mp_interest_returns', 'mp_expenses', 'minister_expenses') AND r.fl_key IS NOT NULL AND r.started_on IS NOT NULL)
        SELECT p.ref AS row_ref, p.view, p.name_filed, p.started_on, p.ended_on, p.electorate AS printed_electorate,
               t.ref AS seat_ref, t.seat_key, t.name_key, t.full_key, t.has_middle, t.party_registered, t.route, t.electorate_name, t.from_on, t.to_on, t.election
        FROM published p JOIN seat t ON t.fl_key = p.fl_key
         AND p.started_on <= coalesce(t.to_on, 'infinity'::date) AND p.ended_on >= t.from_on
         AND NOT (t.has_middle AND p.has_middle AND t.full_key <> p.full_key)
         AND (p.electorate IS NULL OR (lower(p.electorate) = 'list' AND t.route = 'list')
              OR {_PLACE.format(x='p.electorate')} = {_PLACE.format(x='t.electorate_name')})""")
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(f.row_ref COLLATE "C", f.seat_ref), greatest(f.row_ref COLLATE "C", f.seat_ref), %(rule)s,
               jsonb_build_object('seat', f.seat_key, 'election', f.election, 'route', f.route, 'electorate', f.electorate_name,
                                  'term', jsonb_build_array(f.from_on, f.to_on), 'row', f.view, 'dated', jsonb_build_array(f.started_on, f.ended_on),
                                  'printed_electorate', f.printed_electorate, 'as_filed', f.name_filed, 'members_fitting', u.members,
                                  'registers', jsonb_build_array(split_part(f.row_ref, ':', 1), 'house')),
               CASE WHEN u.members = 1 THEN 'confirmed' ELSE 'near' END,
               CASE WHEN u.members = 1 THEN NULL ELSE %(ambiguous)s END
        FROM seat_fit f
        JOIN (SELECT row_ref, count(DISTINCT party_registered) + (count(DISTINCT full_key) FILTER (WHERE has_middle) > 1)::int AS members
              FROM seat_fit GROUP BY 1) u ON u.row_ref = f.row_ref
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_SEAT, "ambiguous": rules.NEAR_SEAT_AMBIGUOUS})
    conn.commit()
    row = conn.execute(f"""SELECT count(*), count(*) FILTER (WHERE grade = 'confirmed'),
                                  count(DISTINCT row_a) FILTER (WHERE grade = 'confirmed' AND split_part(row_a, ':', 1) <> 'house')
                                  + count(DISTINCT row_b) FILTER (WHERE grade = 'confirmed' AND split_part(row_b, ':', 1) <> 'house')
                           FROM {s}.links WHERE rule = %s""", (rules.RULE_SEAT,)).fetchone()
    unjoined = conn.execute(f"""SELECT view, count(*) FROM {s}.rows r WHERE view IN ('mp_interest_returns', 'mp_expenses', 'minister_expenses')
                                AND NOT EXISTS (SELECT 1 FROM {s}.links l WHERE l.rule = %s AND (l.row_a = r.ref OR l.row_b = r.ref)) GROUP BY 1""",
                            (rules.RULE_SEAT,)).fetchall()
    return {"links": int(row[0]), "confirmed": int(row[1]), "near_ambiguous": int(row[0] - row[1]), "rows_joined": int(row[2]),
            "rows_no_seat_fits": {v: int(n) for v, n in unjoined}}


#: what a member-on-the-day row is, by its view (a written question's row by its ref's role)
MEMBER_DAY_ROLES = {"hansard_speeches": "speaker of the turn", "beehive_release_ministers": "minister the release is tagged with",
                    "minister_diary_releases": "minister whose diary it is", "asker": "asker of the question",
                    "minister": "minister who answers the question"}
#: Parliament's own member id where a view carries it: the speaker of a turn and the asker of a question (never the minister)
MEMBER_IDS = (("hansard_speeches", "pub.hansard_speeches", "member_id", ""), ("parliament_written_questions", "pub.parliament_written_questions",
                                                                           "member_id", " AND r.ref LIKE '%%#asker'"))


def member_day_links(conn, s: str, reader=None, members: str = "pub.members") -> dict:
    """`member-on-the-day@1` (ruling 116): each row of `rows.MEMBER_DAY_VIEWS`
    judged by `rules.member_on_the_day` against the member rows of its first
    and last name and their terms (`members`: the House's view, whose end is
    `ended_on`, else `to_by`). The rows are streamed through `reader` and
    the links copied in; one link a row and member, so no star. Returns what
    each view's rows came to."""
    reader = reader or conn
    mem: dict = {}
    for ref, fl, full, mid, key, election, from_on, to_on in conn.execute(f"""
            SELECT r.ref, r.fl_key, r.full_key, r.has_middle, m.key, m.election, m.from_on, coalesce(m.ended_on, m.to_by)
            FROM {s}.rows r JOIN {members} m ON r.ref = 'house:' || m.key WHERE r.view = 'members' AND r.fl_key IS NOT NULL""").fetchall():
        mem.setdefault(fl, []).append({"ref": ref, "fl_key": fl, "full_key": full, "has_middle": mid, "key": key, "election": election,
                                       "from_on": from_on, "to_on": to_on})
    held_from = min((m["from_on"] for ms in mem.values() for m in ms if m["from_on"]), default=None)
    ids = [(v, t, c, w) for v, t, c, w in MEMBER_IDS if conn.execute("SELECT to_regclass(%s)", (t,)).fetchone()[0]]
    id_col = "coalesce(" + ", ".join(f"i{n}.{c}" for n, (_, _, c, _) in enumerate(ids)) + ", NULL)" if ids else "NULL"
    joins = " ".join(f"LEFT JOIN {t} i{n} ON r.view = '{v}'{w} AND i{n}.key = r.key" for n, (v, t, _, w) in enumerate(ids))
    tally: dict = {}
    n = 0

    def flush(w, batch):
        # a copy a batch, between two fetches: the cursor and the copy may then share one connection
        with w.copy(f"COPY {s}.links (row_a, row_b, rule, evidence, grade, reason) FROM STDIN") as copy:
            for b in batch:
                copy.write_row(b)
        return len(batch)
    with reader.cursor(name="links_member_day") as cur, conn.cursor() as w:
        cur.itersize = 20000
        cur.execute(f"""SELECT r.ref, r.register, r.view, r.fl_key, r.full_key, r.has_middle, r.name_filed, r.started_on, {id_col}
                        FROM {s}.rows r {joins} WHERE r.view = ANY(%s)""", (list(lrows.MEMBER_DAY_VIEWS),))
        batch = []
        while True:
            got_rows = cur.fetchmany(20000)
            if not got_rows:
                break
            for ref, register, view, fl, full, mid, filed, day, member_id in got_rows:
                role = ref.rsplit("#", 1)[1] if view in lrows.ROLE_VIEWS else view
                row = {"ref": ref, "fl_key": fl, "full_key": full, "has_middle": mid, "day": day,
                       "evidence": {"row": view, "role": MEMBER_DAY_ROLES[role], "as_printed": filed, "name_read": lrows.member_name(filed),
                                    "parliament_member_id": member_id, "registers": [register, "house"]}}
                got, judged = rules.member_on_the_day(row, mem.get(fl, []), held_from)
                k = f"{view}#{role}" if view in lrows.ROLE_VIEWS else view
                tally.setdefault(k, {})[got] = tally.get(k, {}).get(got, 0) + 1
                batch += [(*links.pair(ref, other), j["rule"], json.dumps(j["evidence"], default=str), j["grade"], j["reason"])
                          for other, j in judged]
            n += flush(w, batch)
            batch = []
    conn.commit()
    return {"links": n, "held_from": str(held_from), "rows": tally}


#: the Gazette's appointment of a minister reads as the holder until a later one, no longer than a Parliament's term and the
#: weeks a government takes to form (an appointment older than this is not a reading of the office on the day)
GAZETTE_TERM_DAYS = 3 * 366 + 60
_GAZETTE_SPLIT = re.compile(r"\s*,\s*(?:and\s+)?|\s+and\s+(?=(?:the\s+)?(?:minister|prime minister|deputy|associate)\b)", re.I)
_GAZETTE_LEAD = re.compile(r"^(?:the\s+)?offices?\s*of\s+", re.I)


def gazette_offices(role: str) -> list:
    """The offices one Gazette appointment names: "the Offices of Prime Minister, and Minister for Arts, Culture and
    Heritage" → ["Prime Minister", "Minister for Arts, Culture and Heritage"]; a piece that does not open an office (the
    tail of a portfolio's own comma) is joined back to the one before it."""
    s = _GAZETTE_LEAD.sub("", (role or "").strip())
    out: list = []
    for part in _GAZETTE_SPLIT.split(s):
        part = part.strip()
        if not part:
            continue
        if out and not re.match(r"(?i)^(the\s+)?(minister|prime minister|deputy|associate)\b", part):
            out[-1] = f"{out[-1]}, {part}"
        else:
            out.append(part)
    return out


def holder_readings(conn) -> tuple:
    """The two other sources the estate holds of who held a minister's office on a day (ruling 196's watch):
    Parliament's written questions (`pub.parliament_written_questions`: the minister who answers as "Minister of X" on
    the day the question is released) and the Gazette's appointments of ministers (`pub.gazette_appointments`, the
    Ministers notices). Returns (questions {(portfolio, month): {day: {minister: question key}}}, gazette {portfolio:
    [(dated_on, name, key)]} sorted)."""
    wq: dict = {}
    if conn.execute("SELECT to_regclass('pub.parliament_written_questions')").fetchone()[0]:
        ports = {d: rules.portfolio_of(d) for (d,) in conn.execute(
            "SELECT DISTINCT ministerial_display_name FROM pub.parliament_written_questions WHERE ministerial_display_name IS NOT NULL").fetchall()}
        for disp, minister, day, key in conn.execute("""
                SELECT ministerial_display_name, minister_name, question_released_on, key FROM pub.parliament_written_questions
                WHERE question_released_on >= '2017-09-01' AND coalesce(minister_name, '') NOT IN ('', 'No Minister')
                  AND ministerial_display_name IS NOT NULL""").fetchall():
            p = ports.get(disp)
            if p:
                wq.setdefault((p, rules.month_of(day)), {}).setdefault(day, {}).setdefault(minister, key)
    gz: dict = {}
    if conn.execute("SELECT to_regclass('pub.gazette_appointments')").fetchone()[0]:
        for role, name, dated, key in conn.execute("""
                SELECT role, name, dated_on, key FROM pub.gazette_appointments
                WHERE action = 'appointed' AND dated_on IS NOT NULL AND role ~* 'minister'
                  AND name ~* '^the\\s+(right\\s+)?honourable\\s'""").fetchall():
            for office in gazette_offices(role):
                p = rules.portfolio_of(office)
                if p:
                    gz.setdefault(p, []).append((dated, name, key))
        for v in gz.values():
            v.sort()
    return wq, gz


def readings_on(p: str, day, wq: dict, gz: dict) -> list:
    """The other sources' readings of portfolio `p`'s holder on `day`: the written questions released nearest the day in
    its month (every minister who answered as the office that day), and the Gazette's latest appointment to the office on
    or before the day, within GAZETTE_TERM_DAYS. Each {source, holders, families, evidence}."""
    import datetime as dt
    out = []
    days = wq.get((p, rules.month_of(day)))
    if days:
        near = min(abs((d - day).days) for d in days)
        on = sorted(d for d in days if abs((d - day).days) == near)
        names = {m: k for d in on for m, k in days[d].items()}
        out.append({"source": "parliament_written_questions", "holders": sorted(names),
                    "families": {rules.family_of(m) for m in names} - {None},
                    "evidence": {"released_on": [str(d) for d in on], "questions": sorted(set(names.values()))[:5]}})
    apps = [a for a in gz.get(p, ()) if a[0] <= day and (day - a[0]).days <= GAZETTE_TERM_DAYS]
    if apps:
        last = apps[-1][0]
        got = [a for a in apps if a[0] == last]
        out.append({"source": "gazette_appointments", "holders": sorted({a[1] for a in got}),
                    "families": {rules.family_of(a[1]) for a in got} - {None},
                    "evidence": {"dated_on": str(last), "notices": sorted({a[2] for a in got})[:5],
                                 "days_before": (day - last).days if isinstance(day, dt.date) else None}})
    return out


def office_holder_links(conn, s: str, readings: tuple = None, diaries: str = "pub.minister_diary_releases") -> dict:
    """`office-holder-on-the-date@1` (ruling 196): every dated office row (`kind` office, a text reader's model rows
    left out, as in the measured set) judged by `rules.office_holder` against the diary releases of its month; the one
    holder's release row (`minister_diary_releases`, itself joined to the member by `member-on-the-day@1`) is the
    row's link, the release and month its evidence. The conflicts (several ministers list the portfolio; the written
    questions or the Gazette name another holder; a month inside the diaries' years with no release) are written to
    `<s>.holder_conflicts` and the row is not resolved. `readings`: (written questions, Gazette) as `holder_readings`
    returns them, for a test. Returns the counts."""
    listed: dict = {}
    covered: set = set()
    for key, minister, ports, first, last, file_name, document, month, months, ref in conn.execute(f"""
            SELECT d.key, d.minister, d.portfolios, d.first_on, d.last_on, d.file_name, d.document, d.month, d.months, r.ref
            FROM {diaries} d JOIN {s}.rows r ON r.ref = 'ministers_diaries:' || d.key AND r.view = 'minister_diary_releases'
            WHERE d.first_on IS NOT NULL AND coalesce(d.minister, '') NOT IN ('', 'No Minister')""").fetchall():
        last = last or first
        rel = {"ref": ref, "key": key, "file_name": file_name, "document": document, "month": month, "months": months,
               "first_on": first, "last_on": last}
        y, mo = first.year, first.month
        while (y, mo) <= (last.year, last.month):
            covered.add(f"{y:04d}-{mo:02d}")
            y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
        for p in {rules.release_portfolio(x) for x in ports or []} - {None}:
            for m in {rules.month_of(first), rules.month_of(last)}:     # the release's month (and its last), as measured
                listed.setdefault((p, m), {}).setdefault(minister, []).append(rel)
    window = (min(covered), max(covered)) if covered else None
    wq, gz = readings if readings is not None else holder_readings(conn)
    tally: dict = {}
    made, conflicts = [], []
    undated = conn.execute(f"SELECT count(*) FROM {s}.rows WHERE kind = 'office' AND started_on IS NULL AND NOT (view = ANY(%s))",
                           (sorted(lrows.MODEL_VIEWS),)).fetchone()[0]
    for ref, view, name, day in conn.execute(f"""
            SELECT ref, view, name_filed, started_on FROM {s}.rows
            WHERE kind = 'office' AND started_on IS NOT NULL AND NOT (view = ANY(%s)) ORDER BY ref COLLATE "C" """,
                                             (sorted(lrows.MODEL_VIEWS),)).fetchall():
        p = rules.portfolio_of(name)
        others = readings_on(p, day, wq, gz) if p else []
        got, p, holders, link, against = rules.office_holder({"ref": ref, "name": name, "day": day}, listed, covered, window, others)
        t = tally.setdefault(view, {})
        t[got] = t.get(got, 0) + 1
        if link:
            other, j = link
            made.append((*links.pair(ref, other), j["rule"], json.dumps(j["evidence"], default=str), j["grade"], j["reason"]))
        diary = [{"minister": h, "releases": [{"file_name": r["file_name"], "document": r["document"], "month": r["month"]}
                                              for r in listed.get((p, rules.month_of(day)), {}).get(h, [])]} for h in holders]
        if got == rules.HOLDER_SEVERAL or got == rules.HOLDER_NO_RELEASE:
            conflicts.append((ref, view, name, day, p, got, holders, json.dumps(diary, default=str), None, None, None))
        for o in against:
            conflicts.append((ref, view, name, day, p, got, holders, json.dumps(diary, default=str), o["source"], o["holders"],
                              json.dumps(o["evidence"], default=str)))
    conn.execute(f"DELETE FROM {s}.links WHERE rule = %s", (rules.RULE_OFFICE_HOLDER,))
    conn.execute(f"DELETE FROM {s}.holder_conflicts")
    with conn.cursor() as w:
        with w.copy(f"COPY {s}.links (row_a, row_b, rule, evidence, grade, reason) FROM STDIN") as copy:
            for b in made:
                copy.write_row(b)
        with w.copy(f"""COPY {s}.holder_conflicts (ref, view, office, on_date, portfolio, conflict, diary_holders, diary_evidence,
                                                   other_source, other_holders, other_evidence) FROM STDIN""") as copy:
            for c in conflicts:
                copy.write_row(c)
    conn.commit()
    total = {}
    for t in tally.values():
        for k, n in t.items():
            total[k] = total.get(k, 0) + n
    by_source: dict = {}
    for c in conflicts:
        if c[8]:
            by_source[c[8]] = by_source.get(c[8], 0) + 1
    return {"links": len(made), "office_rows_undated": int(undated), "rows": total, "by_view": tally,
            "conflict_rows": {k: total.get(k, 0) for k in rules.HOLDER_CONFLICTS}, "other_source_readings_against": by_source,
            "sources_read": {"parliament_written_questions": bool(wq), "gazette_appointments": bool(gz)}}


def declared_links(conn, s: str) -> dict:
    """A member's declared interests anchored to the companies register.
    `official-number@1` where the declaration prints the company number in
    brackets; otherwise `organisation-name@1` (near, with whether exactly
    one company of the name was alive on the declaration date) is made by
    the organisation-name step. Then `declared-directorship@1`: the member's
    return and a director row of the member's name on a company the member
    declared, confirmed (design: a politician's name on the director
    register counts with a company that person declared); near when two
    directors of that name sit on the declared company."""
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(r.ref COLLATE "C", 'companies:' || c.key), greatest(r.ref COLLATE "C", 'companies:' || c.key), %(rule)s,
               jsonb_build_object('number', 'company number', 'value', c.number, 'declared', r.name_filed, 'company', c.name,
                                  'registers', jsonb_build_array('mp_interests', 'companies')), 'confirmed', NULL
        FROM {s}.rows r JOIN pub.mp_interests i ON r.ref = 'mp_interests:' || i.key
        JOIN pub.companies c ON c.number = substring(i.text FROM '\\((\\d{{5,8}})\\)') AND c.register = 'companies'
        WHERE r.view = 'mp_interests'
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_NUMBER})
    numbered = conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s AND evidence->>'declared' IS NOT NULL", (rules.RULE_NUMBER,)).fetchone()[0]
    conn.execute(f"""
        CREATE TEMP TABLE declared_company ON COMMIT DROP AS
        SELECT i.ref AS declared_ref, i.entity_ref AS return_ref, i.name_filed AS declared, i.started_on AS as_at, o.entity_ref AS company_ref,
               count(*) OVER (PARTITION BY i.ref) AS companies_alive
        FROM {s}.rows i JOIN {s}.org_names o ON o.org_key = i.name_key
        WHERE i.view = 'mp_interests' AND i.kind = 'organisation'
          AND (o.registered_on IS NULL OR o.registered_on <= i.started_on) AND (o.removed_on IS NULL OR o.removed_on >= i.started_on)
        UNION
        SELECT l.row_a, i.entity_ref, i.name_filed, i.started_on, l.row_b, 1        -- row_a is the smaller ref (the pair-order CHECK)
        FROM {s}.links l JOIN {s}.rows i ON i.ref = l.row_a AND i.view = 'mp_interests'
        WHERE l.rule = %(number)s""", {"number": rules.RULE_NUMBER})
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT DISTINCT ON (least(m.ref COLLATE "C", d.ref), greatest(m.ref COLLATE "C", d.ref))
               least(m.ref COLLATE "C", d.ref), greatest(m.ref COLLATE "C", d.ref), %(rule)s,
               jsonb_build_object('declared', dc.declared, 'declaration', dc.declared_ref, 'as_at', dc.as_at, 'company', dc.company_ref,
                                  'directors_of_this_name_on_it', n.names, 'role', jsonb_build_array(d.started_on, d.ended_on),
                                  'as_filed', jsonb_build_array(m.name_filed, d.name_filed), 'registers', jsonb_build_array('mp_interests', 'companies')),
               CASE WHEN n.names = 1 THEN 'confirmed' ELSE 'near' END, CASE WHEN n.names = 1 THEN NULL ELSE %(two)s END
        FROM declared_company dc
        JOIN {s}.rows m ON m.ref = dc.return_ref AND m.fl_key IS NOT NULL
        JOIN {s}.rows d ON d.entity_ref = dc.company_ref AND d.view = 'directors' AND d.fl_key = m.fl_key
        JOIN (SELECT d2.entity_ref, d2.fl_key, count(DISTINCT CASE WHEN d2.has_middle THEN d2.full_key END) + (count(*) FILTER (WHERE NOT d2.has_middle) > 0)::int AS names
              FROM {s}.rows d2 WHERE d2.view = 'directors' GROUP BY 1, 2) n ON n.entity_ref = d.entity_ref AND n.fl_key = d.fl_key
        WHERE dc.companies_alive = 1 AND NOT (m.has_middle AND d.has_middle AND m.full_key <> d.full_key)
        ORDER BY least(m.ref COLLATE "C", d.ref), greatest(m.ref COLLATE "C", d.ref), d.started_on DESC NULLS LAST
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_DECLARED, "two": rules.NEAR_DECLARED_TWO})
    conn.commit()
    row = conn.execute(f"""SELECT count(*), count(*) FILTER (WHERE grade = 'confirmed'), count(DISTINCT row_a) FILTER (WHERE grade = 'confirmed')
                           FROM {s}.links WHERE rule = %s""", (rules.RULE_DECLARED,)).fetchone()
    return {"declarations_with_a_company_number": int(numbered), "links": int(row[0]), "confirmed": int(row[1]), "near_two_directors": int(row[0] - row[1]),
            "returns_joined_to_a_directorship": int(row[2])}


def donor_links(conn, s: str) -> dict:
    """Four rules on the donation registers, each naming its evidence.
    `coupled-name@1` (ruling 73): a coupled donor row ("Craig & Shayne
    Greenlees") to each of its part rows, one per person the filed name
    names (`links.rows.part_records`); the other rules then read a part as
    any person row, so a person's page reaches the coupled donation and the
    donor stays one row.
    `filed-name@1`: donation rows filed under one organisation name, one
    star per name across party returns, candidate returns and declarations.
    `own-return@1`: a donor row on a candidate's own return in the
    candidate's name. `member-and-party-donor@1`: a member's name on a donor
    row (a party return's Part A, a declaration) to the member's own party,
    dated in the term. The last two confirm (ruling 183); the first two are
    near."""
    out = {}
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(d.ref COLLATE "C", p.ref), greatest(d.ref COLLATE "C", p.ref), %(rule)s,
               jsonb_build_object('as_filed', d.name_filed, 'part', p.name_filed, 'name_key', p.name_key,
                                  'part_number', substring(p.ref FROM '#([0-9]+)$')::int,
                                  'parts', count(*) OVER (PARTITION BY d.ref), 'registers', jsonb_build_array(d.register, p.register)),
               'near', %(reason)s
        FROM {s}.rows p JOIN {s}.rows d ON d.ref = p.part_of
        WHERE p.part_of IS NOT NULL
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_COUPLED, "reason": rules.NEAR_COUPLED})
    out[rules.RULE_COUPLED] = _count(conn, s, rules.RULE_COUPLED)
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(m.ref COLLATE "C", r.ref), greatest(m.ref COLLATE "C", r.ref), %(rule)s,
               jsonb_build_object('name_key', r.name_key, 'as_filed', jsonb_build_array(m.name_filed, r.name_filed),
                                  'same_party', m.entity_ref = r.entity_ref, 'dated', jsonb_build_array(m.started_on, r.started_on),
                                  'registers', jsonb_build_array(m.register, r.register)),
               'near', %(reason)s
        FROM {s}.rows r
        JOIN (SELECT name_key, min(ref COLLATE "C") COLLATE "default" AS ref FROM {s}.rows WHERE kind IN ('organisation', 'estate')
              AND register IN ('party_returns', 'candidate_returns', 'disclosures') GROUP BY 1 HAVING count(*) > 1) k ON k.name_key = r.name_key
        JOIN {s}.rows m ON m.ref = k.ref
        WHERE r.kind IN ('organisation', 'estate') AND r.register IN ('party_returns', 'candidate_returns', 'disclosures') AND r.ref <> k.ref
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_FILED_NAME, "reason": rules.NEAR_FILED_NAME})
    out[rules.RULE_FILED_NAME] = _count(conn, s, rules.RULE_FILED_NAME)
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(d.ref COLLATE "C", c.ref), greatest(d.ref COLLATE "C", c.ref), %(rule)s,
               jsonb_build_object('return', c.ref, 'election', c.election, 'electorate', c.electorate,
                                  'as_filed', jsonb_build_array(d.name_filed, c.name_filed), 'registers', jsonb_build_array('candidate_returns', 'candidate_returns')),
               'confirmed', NULL
        FROM {s}.rows d JOIN {s}.rows c ON c.ref = d.entity_ref AND c.view = 'candidate_return_totals' AND c.fl_key = d.fl_key
        WHERE d.view = 'candidate_return_donors' AND d.kind = 'person' AND NOT (d.has_middle AND c.has_middle AND d.full_key <> c.full_key)
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_OWN_RETURN})
    out[rules.RULE_OWN_RETURN] = _count(conn, s, rules.RULE_OWN_RETURN)
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT DISTINCT ON (least(d.ref COLLATE "C", p.ref), greatest(d.ref COLLATE "C", p.ref))
               least(d.ref COLLATE "C", p.ref), greatest(d.ref COLLATE "C", p.ref), %(rule)s,
               jsonb_build_object('party', coalesce(pr.party, ds.party), 'year', coalesce(pr.year, extract(year FROM ds.given_on)::int),
                                  'politician', p.view, 'election', p.election, 'term', jsonb_build_array(p.started_on, p.ended_on),
                                  'as_filed', jsonb_build_array(d.name_filed, p.name_filed), 'registers', jsonb_build_array(d.register, 'house')),
               'confirmed', NULL
        FROM {s}.rows d
        LEFT JOIN pub.party_return_donors pr ON coalesce(d.part_of, d.ref) = 'party_returns:' || pr.key
        LEFT JOIN pub.disclosures ds ON coalesce(d.part_of, d.ref) = 'disclosures:' || ds.key
        JOIN {s}.rows p ON p.view = 'members' AND p.fl_key = d.fl_key
        JOIN pub.members m ON p.ref = 'house:' || m.key AND m.party_registered = coalesce(pr.party, ds.party) AND m.party_registered <> ''
             AND d.started_on <= coalesce(m.ended_on, m.to_by, 'infinity'::date) AND coalesce(d.ended_on, d.started_on) >= m.from_on
        WHERE d.kind = 'person' AND d.register IN ('party_returns', 'disclosures') AND NOT (d.has_middle AND p.has_middle AND d.full_key <> p.full_key)
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_PARTY_DONOR})
    out[rules.RULE_PARTY_DONOR] = _count(conn, s, rules.RULE_PARTY_DONOR)
    conn.commit()
    return out


def company_name_links(conn, s: str) -> dict:
    """`company-name@1`, near: companies under one name, one star per name;
    and under one name apart from a year in brackets, one star per bare
    name. The number is the only confirmation of a company."""
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(m.entity_ref COLLATE "C", o.entity_ref), greatest(m.entity_ref COLLATE "C", o.entity_ref), %(rule)s,
               jsonb_build_object('name_key', o.org_key, 'registered', jsonb_build_array(m.registered_on, o.registered_on),
                                  'removed', jsonb_build_array(m.removed_on, o.removed_on),
                                  'alive_together', coalesce(m.removed_on, 'infinity') >= coalesce(o.registered_on, '-infinity')
                                                AND coalesce(o.removed_on, 'infinity') >= coalesce(m.registered_on, '-infinity'),
                                  'companies_of_this_name', k.n, 'registers', jsonb_build_array('companies', 'companies')),
               'near', %(reason)s
        FROM {s}.org_names o
        JOIN (SELECT org_key, min(entity_ref COLLATE "C") COLLATE "default" AS entity_ref, count(*) AS n FROM {s}.org_names GROUP BY 1 HAVING count(*) > 1) k ON k.org_key = o.org_key
        JOIN {s}.org_names m ON m.entity_ref = k.entity_ref AND m.org_key = k.org_key
        WHERE o.entity_ref <> k.entity_ref
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_COMPANY_NAME, "reason": rules.NEAR_COMPANY_SAME})
    same = _count(conn, s, rules.RULE_COMPANY_NAME)
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(m.entity_ref COLLATE "C", o.entity_ref), greatest(m.entity_ref COLLATE "C", o.entity_ref), %(rule)s,
               jsonb_build_object('name_key', o.bare, 'as_keyed', jsonb_build_array(m.org_key, o.org_key),
                                  'registered', jsonb_build_array(m.registered_on, o.registered_on), 'removed', jsonb_build_array(m.removed_on, o.removed_on),
                                  'registers', jsonb_build_array('companies', 'companies')),
               'near', %(reason)s
        FROM (SELECT entity_ref, org_key, registered_on, removed_on, trim(regexp_replace(org_key, '\\s*\\(\\d{{4}}\\)\\s*', ' ', 'g')) AS bare
              FROM {s}.org_names WHERE org_key ~ '\\(\\d{{4}}\\)') o
        JOIN (SELECT org_key, min(entity_ref COLLATE "C") COLLATE "default" AS entity_ref FROM {s}.org_names GROUP BY 1) k ON k.org_key = o.bare
        JOIN {s}.org_names m ON m.entity_ref = k.entity_ref AND m.org_key = k.org_key
        WHERE o.bare <> '' AND o.bare <> o.org_key
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_COMPANY_NAME, "reason": rules.NEAR_COMPANY_YEAR})
    conn.commit()
    total = _count(conn, s, rules.RULE_COMPANY_NAME)
    return {"same_name": int(same), "same_name_apart_from_a_year": int(total - same), "links": int(total)}


def company_people(conn, s: str, comp: dict, companies) -> dict:
    """{company entity_ref: {component anchor: [(row ref, name as filed)]}}: the director and
    shareholder rows on each company that sit in a confirmed component (`comp`)."""
    people: dict = {}
    for ref, entity, filed in conn.execute(f"""SELECT ref, entity_ref, name_filed FROM {s}.rows
                                               WHERE entity_ref = ANY(%s) AND view IN ('directors', 'shareholders') AND kind = 'person'""",
                                           (sorted(companies),)).fetchall():
        if ref in comp:
            people.setdefault(entity, {}).setdefault(comp[ref], []).append((ref, filed))
    return people


def shared_people(people: dict, ea: str, eb: str) -> list:
    """The people confirmed on both companies, one row on each per component, as `rules.successor` and `rules.refiled` take them."""
    pa, pb = people.get(ea, {}), people.get(eb, {})
    return [{"a": a_ref, "b": b_ref, "group": g, "name": filed}
            for g in sorted(set(pa) & set(pb)) for (a_ref, filed), (b_ref, _) in [(pa[g][0], pb[g][0])]]


def successor_links(conn, s: str, comp: dict) -> dict:
    """`successor-name@1` (ruling 106 (2)), related: every pair of companies
    under one name key where one carries a year in brackets (every pair, not
    the star `company-name@1` stores, because a relation does not chain),
    judged by `rules.successor` against the people on each: a director or
    shareholder row on each company in one confirmed component (`comp`, the
    groups' own walk over the confirmed links and decisions). A pair that
    relates leaves the `company-name@1` near star; the rest stay near."""
    pairs = conn.execute(f"""
        SELECT o.entity_ref, o.org_key, o.registered_on, o.removed_on, co.name, m.entity_ref, m.org_key, m.registered_on, m.removed_on, cm.name
        FROM (SELECT entity_ref, org_key, registered_on, removed_on, trim(regexp_replace(org_key, '\\s*\\(\\d{{4}}\\)\\s*', ' ', 'g')) AS bare
              FROM {s}.org_names WHERE org_key ~ '\\(\\d{{4}}\\)') o
        JOIN {s}.org_names m ON m.org_key = o.bare
        LEFT JOIN pub.companies co ON co.key = substr(o.entity_ref, length('companies:') + 1)
        LEFT JOIN pub.companies cm ON cm.key = substr(m.entity_ref, length('companies:') + 1)
        WHERE o.bare <> '' AND o.bare <> o.org_key AND m.entity_ref <> o.entity_ref""").fetchall()
    people = company_people(conn, s, comp, {p[0] for p in pairs} | {p[5] for p in pairs})
    judged, sharing = [], 0
    for ea, ka, ra, xa, na, eb, kb, rb, xb, nb in pairs:
        shared = shared_people(people, ea, eb)
        sharing += bool(shared)
        j = rules.successor({"entity_ref": ea, "org_key": ka, "name": na, "registered_on": ra, "removed_on": xa},
                            {"entity_ref": eb, "org_key": kb, "name": nb, "registered_on": rb, "removed_on": xb}, shared)
        if j:
            judged.append((ea, eb, j))
    _insert_judged(conn, s, judged)
    conn.execute(f"""DELETE FROM {s}.links n USING {s}.links r
                     WHERE n.rule = %s AND r.rule = %s AND n.row_a = r.row_a AND n.row_b = r.row_b""",
                 (rules.RULE_COMPANY_NAME, rules.RULE_SUCCESSOR))
    conn.commit()
    left = conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s AND reason = %s",
                        (rules.RULE_COMPANY_NAME, rules.NEAR_COMPANY_YEAR)).fetchone()[0]
    return {"pairs_under_one_name_apart_from_a_year": len(pairs), "sharing_a_confirmed_person": sharing, "related": len(judged),
            "company_name_year_pairs_left_near": int(left)}


def refiled_links(conn, s: str, comp: dict) -> dict:
    """`refiled-name@1` (ruling 109), related: every pair of companies under
    one name key with no year in brackets where one of the two was removed
    (every pair, not the star `company-name@1` stores), judged by
    `rules.refiled` on the dates and the people on each, as
    `successor_links` finds them. A pair that relates leaves the
    `company-name@1` near star; the rest stay near."""
    pairs = conn.execute(f"""
        SELECT a.entity_ref, a.org_key, a.registered_on, a.removed_on, ca.name, b.entity_ref, b.org_key, b.registered_on, b.removed_on, cb.name
        FROM {s}.org_names a JOIN {s}.org_names b ON b.org_key = a.org_key AND b.entity_ref COLLATE "C" > a.entity_ref
        LEFT JOIN pub.companies ca ON ca.key = substr(a.entity_ref, length('companies:') + 1)
        LEFT JOIN pub.companies cb ON cb.key = substr(b.entity_ref, length('companies:') + 1)
        WHERE a.org_key !~ '\\(\\d{{4}}\\)' AND a.org_key <> '' AND (a.removed_on IS NOT NULL OR b.removed_on IS NOT NULL)""").fetchall()
    within = [p for p in pairs if rules.within_months(p[3], p[7]) or rules.within_months(p[8], p[2])]
    people = company_people(conn, s, comp, {p[0] for p in within} | {p[5] for p in within})
    judged, sharing = [], 0
    for ea, ka, ra, xa, na, eb, kb, rb, xb, nb in within:
        shared = shared_people(people, ea, eb)
        sharing += bool(shared)
        j = rules.refiled({"entity_ref": ea, "org_key": ka, "name": na, "registered_on": ra, "removed_on": xa},
                          {"entity_ref": eb, "org_key": kb, "name": nb, "registered_on": rb, "removed_on": xb}, shared)
        if j:
            judged.append((ea, eb, j))
    _insert_judged(conn, s, judged)
    conn.execute(f"""DELETE FROM {s}.links n USING {s}.links r
                     WHERE n.rule = %s AND r.rule = %s AND n.row_a = r.row_a AND n.row_b = r.row_b""",
                 (rules.RULE_COMPANY_NAME, rules.RULE_REFILED))
    conn.commit()
    return {"pairs_under_one_name_one_removed": len(pairs), "removed_and_registered_within_twelve_months": len(within),
            "with_people_on_both": sum(1 for p in within if people.get(p[0]) and people.get(p[5])),
            "sharing_a_confirmed_person": sharing, "related": len(judged)}


def same_party_links(conn, s: str) -> dict:
    """`candidate-same-party@1` (ruling 106 (3)): the House's candidate rows
    of one name key and one registered party in more than one election,
    judged by `rules.same_party_candidates`: one person, confirmed, unless
    two of the rows stand in one election. A party not registered (the
    House's own label only) is not judged."""
    found = conn.execute(f"""
        SELECT r.name_key, c.party_registered,
               jsonb_agg(jsonb_build_object('ref', r.ref, 'election', c.election, 'electorate', e.name, 'list_place', c.list_place,
                                            'name_filed', r.name_filed, 'name_key', r.name_key, 'party', c.party_registered) ORDER BY r.ref COLLATE "C")
        FROM {s}.rows r JOIN pub.candidates c ON r.ref = 'house:' || c.key
        LEFT JOIN pub.electorates e ON e.key = c.electorate
        WHERE r.view = 'candidates' AND coalesce(c.party_registered, '') <> ''
        GROUP BY 1, 2 HAVING count(DISTINCT c.election) > 1 OR count(*) > count(DISTINCT c.election)""").fetchall()
    judged = [x for _, _, rows_ in found for x in rules.same_party_candidates(rows_)]
    _insert_judged(conn, s, judged)
    conn.commit()
    conf = sum(1 for *_, j in judged if j["grade"] == "confirmed")
    return {"names_in_one_party_in_two_elections": len(found), "confirmed": conf, "near_two_in_one_election": len(judged) - conf}


def name_form_links(conn, s: str) -> dict:
    """`candidate-name-form@1`, near: the House rows (candidacies, seats) of
    one first and last name for one party across different elections, where
    the printings differ (a middle name on one printing only, or none on
    either), one star per name and party. Two candidacies under one printing
    are `candidate-same-party@1`'s (ruling 106) and are left out here. A pair whose two printings both
    carry middle names that differ is left out: those are two names."""
    conn.execute(f"""
        INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason)
        SELECT least(m.ref COLLATE "C", r.ref), greatest(m.ref COLLATE "C", r.ref), %(rule)s,
               jsonb_build_object('party', r.party, 'elections', jsonb_build_array(m.election, r.election),
                                  'electorates', jsonb_build_array(m.electorate, r.electorate), 'as_filed', jsonb_build_array(m.name_filed, r.name_filed),
                                  'same_printing', m.name_key = r.name_key, 'registers', jsonb_build_array('house', 'house'))
               , 'near', %(reason)s
        FROM (SELECT x.*, coalesce(c.party_registered, mm.party_registered) AS party FROM {s}.rows x
              LEFT JOIN pub.candidates c ON x.view = 'candidates' AND x.ref = 'house:' || c.key
              LEFT JOIN pub.members mm ON x.view = 'members' AND x.ref = 'house:' || mm.key
              WHERE x.view IN ('candidates', 'members') AND x.fl_key IS NOT NULL) r
        JOIN (SELECT fl_key, party, min(ref COLLATE "C") COLLATE "default" AS ref FROM (SELECT x.fl_key, coalesce(c.party_registered, mm.party_registered) AS party, x.ref, x.election
                                                           FROM {s}.rows x
                                                           LEFT JOIN pub.candidates c ON x.view = 'candidates' AND x.ref = 'house:' || c.key
                                                           LEFT JOIN pub.members mm ON x.view = 'members' AND x.ref = 'house:' || mm.key
                                                           WHERE x.view IN ('candidates', 'members') AND x.fl_key IS NOT NULL) y
              WHERE party IS NOT NULL AND party <> '' GROUP BY 1, 2 HAVING count(DISTINCT election) > 1) k ON k.fl_key = r.fl_key AND k.party = r.party
        JOIN {s}.rows m ON m.ref = k.ref
        WHERE r.ref <> k.ref AND r.election <> m.election AND NOT (m.has_middle AND r.has_middle AND m.full_key <> r.full_key)
          AND NOT (m.view = 'candidates' AND r.view = 'candidates' AND m.name_key = r.name_key)   -- one printing: candidate-same-party@1 judges it
        ON CONFLICT DO NOTHING""", {"rule": rules.RULE_NAME_FORM, "reason": rules.NEAR_NAME_FORM})
    conn.commit()
    row = conn.execute(f"""SELECT count(*), count(*) FILTER (WHERE (evidence->>'same_printing')::boolean) FROM {s}.links WHERE rule = %s""",
                       (rules.RULE_NAME_FORM,)).fetchone()
    return {"links": int(row[0]), "same_printing": int(row[1]), "different_printing": int(row[0] - row[1])}


def components(conn, s: str) -> tuple:
    """(ref → component anchor (the smallest ref), the last decision per pair)
    over confirmed links and `same` decisions, minus the pairs a decision
    takes out. Union-find in memory."""
    parent: dict = {}

    def find(x):
        root = x
        while parent.get(root, root) != root:
            root = parent[root]
        while parent.get(x, x) != root:
            parent[x], x = root, parent[x]
        return root

    def union(a, b):
        parent.setdefault(a, a)      # every row seen is a node, the roots included
        parent.setdefault(b, b)
        ra, rb = find(a), find(b)
        if ra == rb:
            return
        if ra < rb:
            parent[rb] = ra
        else:
            parent[ra] = rb

    last: dict = {}     # the last decision on a pair is the verdict
    for a, b, v in conn.execute(f"SELECT row_a, row_b, verdict FROM {s}.decisions ORDER BY decision_id").fetchall():
        last[(a, b)] = v
    with conn.cursor(name="links_components") as cur:
        cur.itersize = 50000
        cur.execute(f"SELECT row_a, row_b FROM {s}.links WHERE grade = 'confirmed'")
        for a, b in cur:
            if last.get((a, b)) in ("not the same", "contested"):
                continue
            union(a, b)
    for (a, b), v in last.items():
        if v == "same":
            union(a, b)
    return {x: find(x) for x in list(parent)}, last


def near_links(conn, s: str, log=print, reader=None, comp: dict = None) -> int:
    """One star of near links per first-and-last name, between the confirmed
    components it spans (their anchors), with the reason for each pair. The
    names are read through `reader`, a second connection (lesson: a
    server-side cursor and writes should not share one connection)."""
    if comp is None:
        comp, _ = components(conn, s)
    n = 0
    t0 = time.monotonic()
    reader = reader or conn
    with reader.cursor(name="links_near_names") as cur:
        cur.itersize = 20000
        cur.execute(f"""SELECT fl_key, array_agg(ref ORDER BY ref COLLATE "C"), array_agg(full_key ORDER BY ref COLLATE "C"), array_agg(has_middle ORDER BY ref COLLATE "C"),
                               array_agg(middle ORDER BY ref COLLATE "C"), array_agg(politician ORDER BY ref COLLATE "C"), array_agg(name_filed ORDER BY ref COLLATE "C"),
                               array_agg(register ORDER BY ref COLLATE "C"), array_agg(view ORDER BY ref COLLATE "C")
                        FROM {s}.rows WHERE kind = 'person' AND fl_key IS NOT NULL AND view <> ALL(%s)
                        GROUP BY fl_key HAVING count(*) > 1""", (list(lrows.MEMBER_DAY_VIEWS),))
        with conn.cursor() as w:
            batch, apart = [], []
            for fl, refs, fulls, mids, middles, pols, filed, regs, views in cur:
                anchors: dict = {}
                for i, r in enumerate(refs):
                    c = comp.get(r, r)
                    if c not in anchors:
                        anchors[c] = {"ref": r, "fl_key": fl, "full_key": fulls[i], "has_middle": mids[i], "middle": middles[i],
                                      "politician": pols[i], "name_filed": filed[i], "register": regs[i], "view": views[i]}
                if len(anchors) < 2:
                    continue
                order = sorted(anchors)
                for k, c in enumerate(order[1:], 1):
                    other = anchors[c]
                    # the star's centre is the first anchor; one whose middle name differs from it (25 November 2026: two
                    # people, written to links.different) is drawn instead to the first earlier anchor it agrees with
                    head, j = anchors[order[0]], rules.judge(anchors[order[0]], other, set(), set(), {})
                    if j["grade"] == "different":
                        a, b = links.pair(head["ref"], other["ref"])
                        j["evidence"]["registers"] = [head["register"], other["register"]]
                        apart.append((a, b, rules.RULE_MIDDLE_DIFFERS, json.dumps(j["evidence"]), j["reason"]))
                        head, j = next(((anchors[e], jj) for e in order[1:k]
                                        for jj in (rules.judge(anchors[e], other, set(), set(), {}),) if jj["grade"] != "different"),
                                       (None, None))
                        if head is None:
                            continue
                    if j["grade"] == "confirmed":
                        # the full name equal, yet the pair sits in two components: a model-read row's links are near only
                        j["reason"] = MODEL_TIER if lrows.MODEL_VIEWS & {head["view"], other["view"]} else rules.NEAR_KEPT_APART
                    a, b = links.pair(head["ref"], other["ref"])
                    j["evidence"]["registers"] = [head["register"], other["register"]]
                    batch.append((a, b, rules.RULE_NAME_ONLY, json.dumps(j["evidence"]), "near", j["reason"]))
                if len(batch) >= 5000 or len(apart) >= 5000:
                    n += _insert_near(w, s, batch)
                    _insert_different(w, s, apart)
                    conn.commit()
                    batch, apart = [], []
            if batch or apart:
                n += _insert_near(w, s, batch)
                _insert_different(w, s, apart)
                conn.commit()
    log(f"links.build: {rules.RULE_NAME_ONLY}: {n} ({time.monotonic() - t0:.0f} s)")
    return n


def _insert_near(w, s: str, batch: list) -> int:
    w.executemany(f"INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade, reason) VALUES (%s, %s, %s, %s::jsonb, %s, %s) "
                  f"ON CONFLICT DO NOTHING", batch)
    return len(batch)


ASSOCIATE_SQL = """
    WITH m AS (SELECT ref, fl_key, entity_ref FROM {s}.rows WHERE kind = 'person' AND entity_ref IS NOT NULL AND fl_key IS NOT NULL),
         small AS (SELECT entity_ref FROM m GROUP BY 1 HAVING count(DISTINCT fl_key) <= {people}),
         np AS (SELECT DISTINCT a.fl_key AS x, b.fl_key AS y, a.entity_ref AS e
                FROM m a JOIN m b ON b.entity_ref = a.entity_ref AND b.fl_key <> a.fl_key
                WHERE a.entity_ref IN (SELECT entity_ref FROM small)),
         fl AS (SELECT fl_key, count(*) AS n FROM {s}.rows WHERE kind = 'person' AND fl_key IN (SELECT x FROM np) GROUP BY 1),
         np2 AS (SELECT np.x, np.y, array_agg(np.e ORDER BY np.e COLLATE "C") AS es
                 FROM np JOIN fl fx ON fx.fl_key = np.x JOIN fl fy ON fy.fl_key = np.y
                 GROUP BY np.x, np.y, fx.n, fy.n
                 HAVING count(*) >= CASE WHEN fx.n > {common} AND fy.n > {common} THEN {bodies_common} ELSE {bodies} END)
    SELECT p.x, p.y, p.es, r.ref, r.middle, r.has_middle, r.name_filed, r.entity_ref, r.register
    FROM np2 p JOIN {s}.rows r ON r.fl_key = p.x AND r.kind = 'person' AND r.entity_ref = ANY(p.es)
    ORDER BY p.x, p.y, r.ref COLLATE "C"
"""


def associate_links(conn, s: str, reader=None) -> int:
    """shared-associate@1 (Arthur, 25 November 2026): the rows of one name on the bodies where a second name sits too,
    two bodies at least, joined as one person; a star from the first row, a row whose middle name differs from it drawn
    to the first earlier row it agrees with, or to none."""
    reader = reader or conn
    sql = ASSOCIATE_SQL.format(s=s, people=rules.ASSOCIATE_BODY_PEOPLE, common=rules.ASSOCIATE_COMMON,
                               bodies=rules.ASSOCIATE_BODIES, bodies_common=rules.ASSOCIATE_BODIES_COMMON)
    n, batch = 0, []

    def flush(group):
        out = []
        if len(group) < 2:
            return out
        x, y, es = group[0][:3]
        for k, r in enumerate(group[1:], 1):
            hub = next((h for h in group[:k] if rules.middles_agree(h[4] if h[5] else None, r[4] if r[5] else None)), None)
            if hub is None or hub[3] == r[3]:
                continue
            a, b = links.pair(hub[3], r[3])
            ev = {"first_last": x, "beside": y, "shared_bodies": len(es), "bodies": [hub[7], r[7]],
                  "as_filed": [hub[6], r[6]], "registers": [hub[8], r[8]]}
            out.append((a, b, rules.RULE_SHARED_ASSOCIATE, json.dumps(ev), "confirmed", None))
        return out

    with reader.cursor(name="links_associates") as cur, conn.cursor() as w:
        cur.itersize = 20000
        cur.execute(sql)
        group, key = [], None
        for row in cur:
            if (row[0], row[1]) != key:
                batch += flush(group)
                group, key = [], (row[0], row[1])
            group.append(row)
            if len(batch) >= 5000:
                n += _insert_near(w, s, batch)
                conn.commit()
                batch = []
        batch += flush(group)
        if batch:
            n += _insert_near(w, s, batch)
            conn.commit()
    return conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s", (rules.RULE_SHARED_ASSOCIATE,)).fetchone()[0]


def _insert_different(w, s: str, batch: list) -> int:
    w.executemany(f"INSERT INTO {s}.different (row_a, row_b, rule, evidence, reason) VALUES (%s, %s, %s, %s::jsonb, %s) "
                  f"ON CONFLICT DO NOTHING", batch)
    return len(batch)


def build_groups(conn, s: str, log=print) -> dict:
    """Rebuild `<schema>.groups` whole from the confirmed links and the decisions."""
    t0 = time.monotonic()
    comp, last = components(conn, s)
    contradicted = set()
    for (a, b), v in last.items():
        if v == "not the same" and comp.get(a, a) == comp.get(b, b):
            contradicted.add(comp.get(a, a))
    flagged = {r[0] for r in conn.execute(f"""SELECT l.row_a FROM {s}.links l JOIN {s}.watch w ON w.link_id = l.link_id
                                              WHERE w.flags <> '[]'::jsonb""").fetchall()}
    flagged_groups = {comp.get(r, r) for r in flagged}
    contested = contradicted | (flagged_groups if links.SETTINGS["contested_group"] == "whole" else set())
    conn.execute(f"DELETE FROM {s}.groups")
    settings = json.dumps(links.SETTINGS)
    with conn.cursor() as w:
        with w.copy(f"COPY {s}.groups (group_id, row_key, contested, built_at, settings) FROM STDIN") as copy:
            for r, c in comp.items():
                copy.write_row((c, r, c in contested, "now()", settings))
    conn.execute(f"ANALYZE {s}.groups")
    conn.commit()
    sizes: dict = {}
    for c in comp.values():
        sizes[c] = sizes.get(c, 0) + 1
    out = {"rows": len(comp), "groups": len(sizes), "contested": len(contested), "contradicted": len(contradicted),
           "largest": max(sizes.values()) if sizes else 0, "seconds": round(time.monotonic() - t0, 1)}
    log(f"links.build: groups: {out}")
    return out


def office_ok(conn, s: str) -> bool:
    """Whether `<s>.entities` takes the kind "office" (ruling B, 27 November 2026; tables.sql). A table made before it
    keeps its old check until Arthur widens it (docs/research/overnight-2026-11-26.md); until then an office's entity is
    an organisation, its rows still "office"."""
    got = conn.execute("""SELECT pg_get_constraintdef(c.oid) FROM pg_constraint c JOIN pg_class t ON t.oid = c.conrelid
                          JOIN pg_namespace n ON n.oid = t.relnamespace
                          WHERE n.nspname = %s AND t.relname = 'entities' AND c.contype = 'c' AND pg_get_constraintdef(c.oid) LIKE '%%kind%%'""",
                       (s,)).fetchall()
    return not got or any("office" in d for (d,) in got)


def counted_name_sql(col: str) -> str:
    """A person's name without what ruling 183 does not count: a title (links.rows.MEMBER_TITLES) wherever it sits and a
    bracketed number at the end. The same reading as `products.board.people.counted`."""
    titles = "|".join(t.replace(".", r"\.").replace(" ", r"\s+") for t in sorted(lrows.MEMBER_TITLES, key=len, reverse=True))
    bare = rf"regexp_replace({col}, '\s*\([0-9]+\)\s*$', '')"
    cut = rf"regexp_replace({bare}, '(^|[\s,])({titles})\.?(?=\s)', '\1', 'gi')"
    out = rf"btrim(regexp_replace({cut}, '\s+', ' ', 'g'))"
    return f"CASE WHEN {out} = '' THEN {col} ELSE {out} END"


def build_entities(conn, s: str, log=print) -> dict:
    """Rebuild `<schema>.entities` whole from the groups and the rows (ruling
    123): one row per entity, a group or a row in no group (a coupled donation's part row in no
    group is in its donation's entity, ruling 183) (never a lone row a text reader's model read: it is cited
    evidence of its own tier, not an entity, 1 November 2026). The display name
    is chosen by the one ordering every reader shares (pane.md): among the
    entity's rows of `<schema>.rows`, a person's or body's name before an office's (ruling 196: an office row joined to
    its holder never names the holder's entity), an unsuppressed name before a suppressed
    one (ruling 142: `suppressed` says the name shown is one), a donation as filed before a person it names,
    then the filed name with the most words (a person's titles and a bracketed number at the end not counted, ruling 183),
    one with nothing to leave out, then the most characters (whitespace folded to one space), then the
    smallest ref by bytes; a group holding no such row (two bodies joined by
    their official number) takes its name from `<schema>.bodies` the same
    way, and is an organisation. The kind is the kind of the row that gives
    the name; the registers are the distinct registers of the rows, sorted by
    bytes; contested is the group's; politician where any row is."""
    t0 = time.monotonic()
    conn.execute(f"DELETE FROM {s}.entities")
    conn.execute(f"""
        INSERT INTO {s}.entities (entity_id, kind, display_name, rows, registers, contested, politician, built_at, suppressed)
        WITH member AS (
            SELECT g.group_id AS entity_id, g.row_key AS ref, g.contested FROM {s}.groups g
            UNION ALL
            SELECT coalesce(dg.group_id, r.part_of, r.ref), r.ref, coalesce(dg.contested, false)
            FROM {s}.rows r LEFT JOIN {s}.groups dg ON dg.row_key = r.part_of
            WHERE NOT EXISTS (SELECT 1 FROM {s}.groups g WHERE g.row_key = r.ref) AND NOT (r.view = ANY(%(model_views)s))),
        named AS (
            SELECT m.entity_id, m.ref, m.contested, r.kind, r.politician, r.ref IS NOT NULL AS filed,
                   r.part_of IS NOT NULL AS part, coalesce(r.suppressed, false) AS suppressed,
                   btrim(regexp_replace(coalesce(r.name_filed, b.name, ''), '\\s+', ' ', 'g')) AS name,
                   split_part(m.ref, ':', 1) {links.ORDER} AS register
            FROM member m
            LEFT JOIN {s}.rows r ON r.ref = m.ref
            LEFT JOIN {s}.bodies b ON r.ref IS NULL AND b.entity_ref = m.ref),
        chosen AS (
            SELECT DISTINCT ON (entity_id) entity_id, name, kind, suppressed
            FROM (SELECT n.*, CASE WHEN n.kind = 'person' THEN {counted_name_sql('n.name')} ELSE n.name END AS counted FROM named n) n
            ORDER BY entity_id, filed DESC, coalesce(kind = 'office', false), suppressed, part, array_length(string_to_array(counted, ' '), 1) DESC NULLS LAST, counted <> name,
                     length(name) DESC, ref {links.ORDER}),
        counted AS (
            SELECT entity_id, count(*) AS rows, array_agg(DISTINCT register ORDER BY register) AS registers,
                   bool_or(contested) AS contested, coalesce(bool_or(politician), false) AS politician
            FROM named GROUP BY entity_id)
        SELECT c.entity_id, CASE WHEN ch.kind = 'office' AND NOT %(office_ok)s THEN 'organisation' ELSE coalesce(ch.kind, 'organisation') END,
               ch.name, c.rows, c.registers, c.contested, c.politician, now(), ch.suppressed
        FROM counted c JOIN chosen ch USING (entity_id)""", {"model_views": sorted(lrows.MODEL_VIEWS), "office_ok": office_ok(conn, s)})
    conn.execute(f"ANALYZE {s}.entities")
    conn.commit()
    row = conn.execute(f"""SELECT count(*), count(*) FILTER (WHERE rows > 1), count(*) FILTER (WHERE rows = 1),
                                  count(*) FILTER (WHERE kind = 'person'), count(*) FILTER (WHERE kind = 'organisation'),
                                  count(*) FILTER (WHERE kind = 'estate'), count(*) FILTER (WHERE contested),
                                  count(*) FILTER (WHERE politician), coalesce(sum(rows), 0)
                           FROM {s}.entities""").fetchone()
    out = {"entities": int(row[0]), "groups": int(row[1]), "lone_rows": int(row[2]), "person": int(row[3]),
           "organisation": int(row[4]), "estate": int(row[5]), "contested": int(row[6]), "politician": int(row[7]),
           "rows": int(row[8]), "seconds": round(time.monotonic() - t0, 1)}
    log(f"links.build: entities: {out}")
    return out


RULE_CASE = "case-documents@1"     # ruling 4: a court case's documents gathered by citation, case number and the case page
#: a key shared by more documents than this joins none of them (a key so common is no case's; measured max 25, 3 November 2026)
CASE_KEY_CAP = 60


def case_number_key(n: str) -> str:
    """A case number as the courts print it, read for equality: capitals, spaces out ("SC 12/2020" = "SC12/2020"), and a
    hyphenated number's last part without leading zeros ("CIV-2019-404-001234" = "CIV-2019-404-1234")."""
    t = "".join((n or "").upper().split())
    head, dash, last = t.rpartition("-")
    if dash and last.isdigit():
        t = f"{head}-{int(last)}"
    return t


def case_keys(citations, numbers, slugs) -> set:
    """The keys a document is gathered by (ruling 4): its citations, its case numbers (`case_number_key`) and its case
    page slugs."""
    return ({("citation", c.strip()) for c in citations or () if c and c.strip()}
            | {("case_number", case_number_key(n)) for n in numbers or () if case_number_key(n)}
            | {("case_slug", sl) for sl in slugs or () if sl})


def case_groups(doc_keys: dict, cap: int = CASE_KEY_CAP) -> dict:
    """Ruling 4: document → case id (its component's smallest document, bytes) over the keys the documents share
    (`doc_keys`: document → `case_keys`), each key shared by `cap` documents or fewer. A document sharing nothing is a
    case of its own."""
    holders: dict = {}
    for doc, ks in doc_keys.items():
        for k in ks:
            holders.setdefault(k, set()).add(doc)
    parent: dict = {d: d for d in doc_keys}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    for members in holders.values():
        if len(members) < 2 or len(members) > cap:
            continue
        ms = sorted(members)
        for m in ms[1:]:
            a, b = find(ms[0]), find(m)
            if a != b:
                parent[max(a, b)] = min(a, b)
    return {d: find(d) for d in parent}


def build_cases(conn, s: str, log=print) -> dict:
    """Rebuild `<schema>.cases` whole (ruling 4): every document of pub.court_documents gathered into its case by
    `case_groups`; a case of one document is no row. Reads the published court views only; touches no link, group or
    entity. Returns the counts."""
    t0 = time.monotonic()
    if conn.execute("SELECT to_regclass('pub.court_documents')").fetchone()[0] is None:
        return {"view": "not published"}
    recs = conn.execute("""SELECT document, kind, citation, case_numbers, case_slug FROM pub.court_documents
                           WHERE document IS NOT NULL""").fetchall()
    by_doc: dict = {}
    for doc, kind, citation, numbers, slug in recs:
        d = by_doc.setdefault(doc, {"kinds": set(), "citations": set(), "numbers": set(), "slugs": set()})
        d["kinds"].add(kind)
        if citation and citation.strip():
            d["citations"].add(citation.strip())
        d["numbers"] |= {case_number_key(n) for n in (numbers or ()) if case_number_key(n)}
        if slug:
            d["slugs"].add(slug)
    case = case_groups({doc: case_keys(d["citations"], d["numbers"], d["slugs"]) for doc, d in by_doc.items()})
    size: dict = {}
    for c in case.values():
        size[c] = size.get(c, 0) + 1
    conn.execute(f"DELETE FROM {s}.cases")
    with conn.cursor() as w:
        with w.copy(f"COPY {s}.cases (case_id, document, kinds, citations, case_numbers, case_slugs, documents) FROM STDIN") as copy:
            for doc in sorted(case):
                c = case[doc]
                if size[c] < 2:
                    continue
                d = by_doc[doc]
                copy.write_row((c, doc, sorted(d["kinds"]), sorted(d["citations"]), sorted(d["numbers"]), sorted(d["slugs"]), size[c]))
    conn.execute(f"ANALYZE {s}.cases")
    conn.commit()
    multi = [n for n in size.values() if n > 1]
    out = {"documents": len(case), "cases_of_two_or_more": len(multi), "documents_in_them": sum(multi),
           "largest": max(multi) if multi else 0, "seconds": round(time.monotonic() - t0, 1)}
    log(f"links.build: {RULE_CASE}: {out}")
    return out


def build_watch(conn, s: str, log=print) -> dict:
    """The watch over every confirmed name link: regions apart (the current
    appointments' registered offices sit in different postcode regions), a
    very common name, and a bankruptcy on one row with a directorship taken
    up within three years on the other (an undischarged bankrupt may not
    manage a company). Donor addresses far apart wait: no donor address is
    published."""
    t0 = time.monotonic()
    work_tables(conn, s)
    conn.execute(f"DELETE FROM {s}.watch")
    conn.execute(f"DELETE FROM {s}.row_regions")
    conn.execute(f"""INSERT INTO {s}.row_regions (ref, regions)
        SELECT r.ref, array_agg(DISTINCT a.region)
        FROM {s}.rows r JOIN {s}.entity_addresses a ON a.entity_ref = r.entity_ref AND a.in_latest AND a.region IS NOT NULL
        WHERE r.kind = 'person' AND r.ended_on IS NULL GROUP BY r.ref""")
    conn.execute(f"DELETE FROM {s}.name_counts")
    conn.execute(f"""INSERT INTO {s}.name_counts (fl_key, n)
        SELECT fl_key, count(*) FROM {s}.rows WHERE view = 'directors' AND fl_key IS NOT NULL GROUP BY 1""")
    conn.execute(f"ANALYZE {s}.row_regions")
    conn.execute(f"ANALYZE {s}.name_counts")
    conn.execute(f"""
        INSERT INTO {s}.watch (link_id, flags)
        SELECT l.link_id,
               (CASE WHEN ra.regions IS NOT NULL AND rb.regions IS NOT NULL AND NOT (ra.regions && rb.regions)
                     THEN jsonb_build_array(jsonb_build_object('kind', 'regions-apart',
                          'text', 'current appointments sit in different postcode regions',
                          'evidence', jsonb_build_object('a', to_jsonb(ra.regions), 'b', to_jsonb(rb.regions))))
                     ELSE '[]'::jsonb END)
               ||
               (CASE WHEN nc.n > {WATCH_COMMON_FLOOR} AND NOT a.has_middle
                     THEN jsonb_build_array(jsonb_build_object('kind', 'very-common-name',
                          'text', 'a very common first and last name with no middle name filed',
                          'evidence', jsonb_build_object('director_rows_with_this_name', nc.n)))
                     ELSE '[]'::jsonb END)
               ||
               (CASE WHEN (a.view = 'gazette_bankruptcies' AND b.view = 'directors' AND b.started_on > a.started_on
                           AND b.started_on <= a.started_on + interval '3 years')
                        OR (b.view = 'gazette_bankruptcies' AND a.view = 'directors' AND a.started_on > b.started_on
                           AND a.started_on <= b.started_on + interval '3 years')
                     THEN jsonb_build_array(jsonb_build_object('kind', 'bankrupt-yet-appointing',
                          'text', 'a bankruptcy on one row and a directorship taken up within three years of it on the other',
                          'evidence', jsonb_build_object('bankruptcy_on', CASE WHEN a.view = 'gazette_bankruptcies' THEN a.started_on ELSE b.started_on END,
                                                         'appointed_on', CASE WHEN a.view = 'directors' THEN a.started_on ELSE b.started_on END)))
                     ELSE '[]'::jsonb END)
        FROM {s}.links l
        JOIN {s}.rows a ON a.ref = l.row_a
        JOIN {s}.rows b ON b.ref = l.row_b
        LEFT JOIN {s}.row_regions ra ON ra.ref = l.row_a
        LEFT JOIN {s}.row_regions rb ON rb.ref = l.row_b
        LEFT JOIN {s}.name_counts nc ON nc.fl_key = a.fl_key
        WHERE l.grade = 'confirmed' AND l.rule IN (%s, %s, %s)""", (rules.RULE_FULL, rules.RULE_ADDRESS, rules.RULE_OWNER_FULL))
    conn.commit()
    row = conn.execute(f"""SELECT count(*), count(*) FILTER (WHERE flags <> '[]'::jsonb),
                                  count(*) FILTER (WHERE flags::text LIKE '%%regions-apart%%'),
                                  count(*) FILTER (WHERE flags::text LIKE '%%very-common-name%%'),
                                  count(*) FILTER (WHERE flags::text LIKE '%%bankrupt-yet-appointing%%') FROM {s}.watch""").fetchone()
    out = {"watched": row[0], "flagged": row[1], "regions_apart": row[2], "very_common_name": row[3], "bankrupt_yet_appointing": row[4],
           "not_available": ["donor-addresses-apart: no donor address is published"],
           "seconds": round(time.monotonic() - t0, 1)}
    log(f"links.build: watch: {out}")
    return out


def build_all(conn, s: str, log=print, reader=None) -> dict:
    out = {"links": build_links(conn, s, log, reader=reader)}
    out["watch"] = build_watch(conn, s, log)
    out["groups"] = build_groups(conn, s, log)
    out["entities"] = build_entities(conn, s, log)
    out["cases"] = build_cases(conn, s, log)
    return out


def main(argv=None) -> int:
    from support import db
    argv = sys.argv[1:] if argv is None else argv
    s = argv[argv.index("--schema") + 1] if "--schema" in argv else links.SCHEMA
    with db.connect(db.OWNER_KEY, "querynz_v4") as conn, db.connect(db.OWNER_KEY, "querynz_v4") as reader:
        conn.execute("SET statement_timeout = 0")
        reader.execute("SET statement_timeout = 0")
        conn.execute(links.ddl(s))
        conn.commit()
        if "--near" in argv:      # only the near links, over the confirmed ones already built
            conn.execute(f"DELETE FROM {s}.links WHERE rule = %s", (rules.RULE_NAME_ONLY,))
            conn.commit()
            print(json.dumps({rules.RULE_NAME_ONLY: near_links(conn, s, reader=reader)}))
        elif not any(a in argv for a in ("--links", "--groups", "--watch")):
            print(json.dumps(build_all(conn, s, reader=reader)))
        else:
            if "--links" in argv:
                print(json.dumps(build_links(conn, s, reader=reader)))
            if "--watch" in argv:
                print(json.dumps(build_watch(conn, s)))
            if "--groups" in argv:
                print(json.dumps({"groups": build_groups(conn, s), "entities": build_entities(conn, s)}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
