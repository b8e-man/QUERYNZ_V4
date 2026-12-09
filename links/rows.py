"""Gather every person row of every published register into `links.rows`,
under the one shared reading of names (keys.names), and every company's
registered office under the one reading of addresses (keys.addresses).
Reads `pub.*` only. No home address: the address arm reads the office of
the company a role sits on, which a company publishes.

    python -m links.rows [--schema scratch_links] [--register gazette [--register house …]]

A register is named by its lane folder, as the board names it. The views
read, and what each row's entity is:

| register          | view                                  | person name              | entity (`<register>:<key>`) |
| companies         | directors                             | full_name                | entity_key          |
| companies         | shareholders                          | name (individuals)       | entity_key          |
| societies         | society_officers                      | full_name                | society_key         |
| house             | candidates, members                   | name (politician)        | -                   |
| party_returns     | party_return_donors                   | donor                    | party (as resolved) |
| candidate_returns | candidate_return_donors, _totals      | donor; the filing candidate | the return        |
| disclosures       | disclosures, items                    | donor_name, contributor  | party               |
| party_finance     | promoter_people                       | name                     | promoter_key        |
| gazette           | prohibitions, liquidators             | name                     | -                   |
| gazette           | gazette_bankruptcies                  | given_names, surname (a withheld name is no row) | - |
| gazette           | gazette_appointments                  | name                     | -                   |
| mp_interests      | mp_interest_returns                   | name (politician)        | -                   |
| mp_interests      | mp_interests (directorships, business interests) | the declared organisation | the member's return |
| expenses          | mp_expenses, minister_expenses        | member (politician)      | -                   |
| charities         | charity_officers (kind person)        | first, middle, last_name | charity_key         |
| gazette           | gazette_celebrants                    | given_names, surname     | -                   |
| gazette           | gazette_practitioners                 | name                     | -                   |
| limited_partnerships | limited_partnership_partners (kind person) | first, middle_names, last_name | partnership_key |
| party_boards      | party_board_roles                     | name                     | party               |
| local_elections   | local_election_returns                | candidate_as_listed (politician) | -           |
| building_practitioners | building_practitioner_decisions  | name                     | -                   |
| councillor_interests | councillor_interests               | member (politician)      | -                   |

The last eight are ruling 114's (28 October 2026). A name that is nothing
outside its brackets ("(combined)") or a bare initial ("J.") is set aside
with its reason. A suppressed or withheld name is a row like any other, its
flag carried in `suppressed` (ruling 142, 4 November 2026: privacy is applied
at a product's export); only a placeholder printed for it ("name suppressed")
is no name.

An expense line is a figure under a member's name; it is a row here so a
product can reach the register through the one reading of names.

**A coupled donor name (ruling 73).** A donation row filed as two people
("Craig & Shayne Greenlees", "Mills, Phillip & Jackie"; `keys.names.is_joint_name`)
stays one row as the Commission filed it, with its name key, and is not
read as one person (no given, family or person keys). Beside it, one part
row per person it names (`keys.names.joint_parts`): ref `<donor ref>#<n>`,
the donor's register, view, key, entity and dates, `part_of` the donor's
ref, `name_filed` the person's name as the part reads it. The rules read a
part as any person row; `coupled-name@1` joins it to its donor row.

**Rebuild only what changed (register rule 10):** `--register` empties and
refills one register's rows and leaves the others; the registered offices
and company names are refilled only with `companies`. The links are still
built whole over the rows (`links.build`).
"""
from __future__ import annotations

import json
import re
import sys
import time

from keys import addresses as ka
from keys import names as kn

import links

#: the asker of a written question, as its title prints it: "57693 (2025). Francisco Hernandez to the Minister of Housing"
WQ_ASKER = r"""nullif(split_part(substring(title from '^[0-9]+ \([0-9]{4}\)\. (.* to the .*)$'), ' to the ', 1), '')"""
#: (register, view, sql) — each query yields: key, name, entity_key, started_on, ended_on, election, electorate, document, suppressed,
#: first, middle, last; and, for a view of ROLE_VIEWS, the role, which makes the row's ref `<ref>#<role>`
SOURCES = (
    ("companies", "directors", """
        SELECT key, full_name AS name, 'companies:' || entity_key, appointed_on AS started_on, ended_on, NULL AS election, NULL AS electorate,
               document, suppressed, first_name, middle_names, last_name
        FROM pub.directors"""),
    # a "Shareholder Other" holder (a trust, an estate, an overseas company) was read as an individual until the companies
    # lane's read 4 (3 December 2026) made it `other`; it is still read here, so its organisation-named rows stay
    ("companies", "shareholders", """
        SELECT key, name, 'companies:' || entity_key, NULL::date AS started_on, NULL::date AS ended_on, NULL, NULL, document, suppressed,
               NULL, NULL, NULL
        FROM pub.shareholders WHERE shareholder_type IN ('individual', 'other')"""),
    ("societies", "society_officers", """
        SELECT key, full_name AS name, 'societies:' || society_key, started_on, ended_on, NULL, NULL, document, suppressed,
               first_name, middle_names, last_name
        FROM pub.society_officers"""),
    ("house", "candidates", """
        SELECT key, name, NULL, NULL::date, NULL::date, election, electorate, document, false, NULL, NULL, NULL
        FROM pub.candidates"""),
    ("house", "members", """
        SELECT key, name, NULL, from_on, ended_on, election, electorate, document, false, NULL, NULL, NULL
        FROM pub.members"""),
    ("party_returns", "party_return_donors", """
        SELECT key, donor AS name, 'parties:' || party AS entity_key, make_date(year, 1, 1), make_date(year, 12, 31), NULL, NULL,
               document, false, NULL, NULL, NULL
        FROM pub.party_return_donors WHERE donor IS NOT NULL AND donor <> ''"""),
    ("candidate_returns", "candidate_return_donors", """
        SELECT key, donor AS name, 'candidate_returns:' || return_key AS entity_key, make_date(year, 1, 1), make_date(year, 12, 31),
               year::text AS election, electorate, document, false, NULL, NULL, NULL
        FROM pub.candidate_return_donors WHERE donor IS NOT NULL AND donor <> ''"""),
    ("candidate_returns", "candidate_return_totals", """
        SELECT key, trim(coalesce(given_names, '') || ' ' || coalesce(surname, '')) AS name, NULL, make_date(year, 1, 1), NULL::date,
               year::text AS election, electorate, document, false, given_names, NULL, surname
        FROM pub.candidate_return_totals WHERE coalesce(surname, '') <> ''"""),
    ("disclosures", "disclosures", """
        SELECT key, donor_name AS name, 'parties:' || party AS entity_key, coalesce(given_on, received_on), NULL::date, NULL, NULL,
               document, false, NULL, NULL, NULL
        FROM pub.disclosures WHERE donor_name IS NOT NULL AND donor_name <> ''"""),
    ("disclosures", "disclosure_items", """
        SELECT i.key, i.contributor AS name, 'disclosures:' || i.declaration AS entity_key, i.first_date, NULL::date, NULL, NULL,
               d.document, false, NULL, NULL, NULL
        FROM pub.disclosure_items i JOIN pub.disclosures d ON d.key = i.declaration
        WHERE i.contributor IS NOT NULL AND i.contributor <> ''"""),
    ("party_finance", "promoter_people", """
        SELECT key, name, 'party_finance:' || promoter_key, make_date(year, 1, 1), NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.promoter_people WHERE name IS NOT NULL AND name <> ''"""),
    ("gazette", "gazette_prohibitions", """
        SELECT key, name, NULL, starts_on, ends_on, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.gazette_prohibitions WHERE name IS NOT NULL AND name <> '' AND coalesce(superseded_how, '') NOT LIKE 'revoked%'"""),
    ("gazette", "gazette_liquidators", """
        SELECT key, name, NULL, published_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.gazette_liquidators WHERE name IS NOT NULL AND name <> ''"""),
    ("mp_interests", "mp_interest_returns", """
        SELECT key, name, NULL, as_at, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.mp_interest_returns WHERE name IS NOT NULL AND name <> ''"""),
    # a Gazette bankruptcy names a person in two fields; a name the Gazette later withheld is blank and makes no row
    ("gazette", "gazette_bankruptcies", """
        SELECT key, trim(coalesce(given_names, '') || ' ' || coalesce(surname, '')) AS name, NULL, event_on, NULL::date, NULL, NULL,
               document, withheld_by IS NOT NULL, given_names, NULL, surname
        FROM pub.gazette_bankruptcies WHERE coalesce(surname, '') <> ''"""),
    ("gazette", "gazette_appointments", """
        SELECT key, name, NULL, starts_on, ends_on, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.gazette_appointments WHERE name IS NOT NULL AND name <> ''"""),
    # a declared company directorship or business interest: the organisation named, read from the entry's text
    ("mp_interests", "mp_interests", """
        SELECT key, text AS name, 'mp_interests:' || member_return, as_at, NULL::date, NULL, NULL, document, withheld, NULL, NULL, NULL
        FROM pub.mp_interests WHERE category IN ('directorships', 'business-interests') AND text IS NOT NULL AND text <> ''"""),
    # an expense line is a figure under a member's name, for the period of the release; the name as the lane reads it
    # (given-first: two workbooks print "Seymour David", surname first with no comma, 1 November 2026), the printed
    # form where the lane read none
    ("expenses", "mp_expenses", """
        SELECT key, coalesce(name, member) AS name, NULL, period_start, period_end, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.mp_expenses WHERE member IS NOT NULL AND member <> ''"""),
    ("expenses", "minister_expenses", """
        SELECT key, coalesce(name, member) AS name, NULL, period_start, period_end, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.minister_expenses WHERE member IS NOT NULL AND member <> ''"""),
    # ruling 114: the eight people views the lane left out. A charity's officer, read from the feed's name parts;
    # an officer that is a body corporate is the view's own `kind` and is not a person row
    ("charities", "charity_officers", """
        SELECT key, full_name AS name, 'charities:' || charity_key, started_on, ended_on, NULL, NULL, document, suppressed,
               first_name, middle_name, last_name
        FROM pub.charity_officers WHERE kind = 'person'"""),
    # a celebrant is filed surname first in two fields; the organisation is text, not an entity
    ("gazette", "gazette_celebrants", """
        SELECT key, trim(coalesce(given_names, '') || ' ' || coalesce(surname, '')) AS name, NULL, coalesce(period_from, published_on),
               period_to, NULL, NULL, document, false, given_names, NULL, surname
        FROM pub.gazette_celebrants WHERE coalesce(surname, '') <> ''"""),
    ("gazette", "gazette_practitioners", """
        SELECT key, name, NULL, published_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.gazette_practitioners WHERE name IS NOT NULL AND name <> ''"""),
    # a general partner may be a body: the view's own `kind` says which, and only a person is read
    ("limited_partnerships", "limited_partnership_partners", """
        SELECT key, full_name AS name, 'limited_partnerships:' || partnership_key, started_on, ended_on, NULL, NULL, document, suppressed,
               first_name, middle_names, last_name
        FROM pub.limited_partnership_partners WHERE kind = 'person'"""),
    ("party_boards", "party_board_roles", """
        SELECT key, name, 'parties:' || party, captured_on, last_captured_on, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.party_board_roles WHERE name IS NOT NULL AND name <> ''"""),
    # a local candidate as the council lists the return ("SURNAME, Given (Independent)"); a row for several candidates names nobody
    ("local_elections", "local_election_returns", """
        SELECT key, candidate_as_listed AS name, NULL, make_date(election_year, 1, 1), make_date(election_year, 12, 31), NULL, NULL,
               document, false, NULL, NULL, NULL
        FROM pub.local_election_returns WHERE candidate_as_listed IS NOT NULL AND candidate_as_listed <> ''"""),
    ("building_practitioners", "building_practitioner_decisions", """
        SELECT key, name, NULL, decided_on, NULL::date, NULL, NULL, document, suppressed, NULL, NULL, NULL
        FROM pub.building_practitioner_decisions WHERE name IS NOT NULL AND name <> ''"""),
    # the register's `as_at` is published as text and is blank on every row today: no date is read
    ("councillor_interests", "councillor_interests", """
        SELECT key, member AS name, NULL, NULL::date, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.councillor_interests WHERE member IS NOT NULL AND member <> ''"""),
    # ruling 116: the member a speech turn, a written question, a Beehive release and a diary release names, as printed, dated by
    # its day, under no entity (a turn belongs to no body). The Speaker's chair prints no name and is no row
    ("hansard", "hansard_speeches", """
        SELECT key, member_name AS name, NULL, sitting_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.hansard_speeches WHERE member_name IS NOT NULL AND member_name <> ''"""),
    # a written question is two rows, the asker (the name the title prints before " to the ") and the answering minister,
    # each its own ref, `<question ref>#asker` and `#minister`, under the question's view and key; a withdrawn question
    # names no asker, and "No Minister" names nobody
    ("parliament", "parliament_written_questions", f"""
        SELECT key, {WQ_ASKER} AS name, NULL, question_released_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL,
               'asker' AS role
        FROM pub.parliament_written_questions WHERE {WQ_ASKER} IS NOT NULL
        UNION ALL
        SELECT key, minister_name, NULL, question_released_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL, 'minister'
        FROM pub.parliament_written_questions WHERE coalesce(minister_name, '') NOT IN ('', 'No Minister')"""),
    ("beehive", "beehive_release_ministers", """
        SELECT key, name, NULL, published_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.beehive_release_ministers WHERE name IS NOT NULL AND name <> ''"""),
    # a diary release is dated by the last day of the month it is released for (the minister held office through it), else
    # by its last entry where the month is not printed
    ("ministers_diaries", "minister_diary_releases", """
        SELECT key, minister AS name, NULL,
               CASE WHEN month ~ '^[0-9]{4}-[0-9]{2}$' THEN (to_date(month, 'YYYY-MM') + interval '1 month' - interval '1 day')::date
                    ELSE last_on END,
               NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.minister_diary_releases WHERE minister IS NOT NULL AND minister <> ''"""),
    # 31 October 2026 (Arthur: "make sure all names go into pub.names with references to where they are sighted"): every
    # published view that names a person or body. The text readers' names, each row citing its document, page and place
    # through its view and key; a withheld or suppressed name is set aside, never a row; a name whose shape names an
    # address is not read
    ("beehive", "beehive_people", """
        SELECT key, name, NULL, published_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.beehive_people WHERE name IS NOT NULL AND name <> ''"""),
    ("hansard", "hansard_people", """
        SELECT key, name, NULL, sitting_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.hansard_people WHERE name IS NOT NULL AND name <> ''"""),
    ("parliament", "parliament_people", """
        SELECT key, name, NULL, dated, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.parliament_people WHERE name IS NOT NULL AND name <> '' AND NOT coalesce(name_names_address, false)"""),
    ("courts", "court_people", """
        SELECT key, name, NULL, dated, NULL::date, NULL, NULL, document, coalesce(suppressed, false), NULL, NULL, NULL
        FROM pub.court_people WHERE name IS NOT NULL AND name <> ''"""),
    ("courts", "court_judgment_parties", """
        SELECT key, name, NULL, judgment_date, NULL::date, NULL, NULL, document, coalesce(withheld, false) OR coalesce(anonymised, false),
               NULL, NULL, NULL
        FROM pub.court_judgment_parties WHERE name IS NOT NULL AND name <> ''"""),
    ("commerce_commission", "commerce_commission_parties", """
        SELECT key, name, NULL, NULL::date, NULL::date, NULL, NULL, document, coalesce(withheld, false), NULL, NULL, NULL
        FROM pub.commerce_commission_parties WHERE name IS NOT NULL AND name <> ''"""),
    ("fma", "fma_parties", """
        SELECT key, name, NULL, NULL::date, NULL::date, NULL, NULL, document, coalesce(withheld, false), NULL, NULL, NULL
        FROM pub.fma_parties WHERE name IS NOT NULL AND name <> ''"""),
    ("worksafe", "worksafe_parties", """
        SELECT key, name, NULL, NULL::date, NULL::date, NULL, NULL, document, coalesce(withheld, false), NULL, NULL, NULL
        FROM pub.worksafe_parties WHERE name IS NOT NULL AND name <> ''"""),
    ("overseas_investment", "overseas_investment_parties", """
        SELECT key, name, NULL, NULL::date, NULL::date, NULL, NULL, document, coalesce(withheld, false), NULL, NULL, NULL
        FROM pub.overseas_investment_parties WHERE name IS NOT NULL AND name <> ''"""),
    ("sanctions", "sanctions_listings", """
        SELECT key, name, NULL, designated_on, ended_on, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.sanctions_listings WHERE name IS NOT NULL AND name <> ''"""),
    ("tenders", "award_suppliers", """
        SELECT key, business_name, NULL, awarded_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.award_suppliers WHERE business_name IS NOT NULL AND business_name <> ''"""),
    ("iwi_directory", "iwi_directory_entities", """
        SELECT key, name, NULL, NULL::date, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.iwi_directory_entities WHERE name IS NOT NULL AND name <> ''"""),
    # C (Arthur, 27 November 2026): a party by every name the register gives it (registered, former, abbreviation, as
    # printed), and each name's short form ("The", "of Aotearoa New Zealand" and a last "Party" off): "New Zealand First
    # Party" is also "New Zealand First", "The Green Party of Aotearoa New Zealand" "Green Party". A body, dated by the name
    ("parties", "party_names", """
        SELECT key, name, NULL, from_on, to_on, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.party_names WHERE name IS NOT NULL AND name <> ''
        UNION ALL
        SELECT key || '/short', short, NULL, from_on, to_on, NULL, NULL, document, false, NULL, NULL, NULL
        FROM (SELECT key, name, from_on, to_on, document,
                     trim(regexp_replace(regexp_replace(regexp_replace(name, '^(greens, )?the\\s+', '', 'i'),
                          '\\s+(of\\s+)?aotearoa\\s*/?\\s*new zealand$', '', 'i'), '\\s+party$', '', 'i')) AS short
              FROM pub.party_names WHERE name IS NOT NULL) x
        WHERE short <> name AND short ~ ' '"""),
    # 3 November 2026 (Arthur: "the views the links never read, yes"; "exact number joins come first"): the views that print a
    # body's official number, each read with its number (NUMBERS), so `official-number@1` joins the row to the body that holds
    # it. A Gazette liquidation notice names the company it winds up
    ("gazette", "gazette_liquidations", """
        SELECT key, company, NULL, published_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.gazette_liquidations WHERE company IS NOT NULL AND company <> ''"""),
    # the Insolvency Register's companies, dated by the liquidation
    ("insolvency", "insolvency_companies", """
        SELECT key, name, NULL, liquidated_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.insolvency_companies WHERE name IS NOT NULL AND name <> ''"""),
    # a company's insolvency appointment is two rows: the company in it (`#company`, its NZBN printed) and the appointee
    # (`#appointee`, a person read from the name parts, on the company). The appointee's firm is text, not an entity
    ("companies", "company_insolvencies", """
        SELECT key, entity_name, 'companies:' || entity_key, started_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL,
               'company' AS role
        FROM pub.company_insolvencies WHERE coalesce(entity_name, '') <> ''
        UNION ALL
        SELECT key, appointee, 'companies:' || entity_key, appointed_on, vacated_on, NULL, NULL, document, false,
               appointee_first_name, appointee_middle_names, appointee_last_name, 'appointee'
        FROM pub.company_insolvencies WHERE coalesce(appointee_last_name, '') <> ''"""),
    # a retirement village is itself a body on pub.companies (its key is the village's companies key); its operator
    # (`#operator`, the operator's NZBN printed) and its statutory supervisor (`#supervisor`) are the rows, on the village
    ("companies", "retirement_villages", """
        SELECT key, operator_name, 'companies:' || key, NULL::date, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL,
               'operator' AS role
        FROM pub.retirement_villages WHERE coalesce(operator_name, '') <> ''
        UNION ALL
        SELECT key, supervisor_name, 'companies:' || key, supervisor_appointed_on, NULL::date, NULL, NULL, document, false,
               NULL, NULL, NULL, 'supervisor'
        FROM pub.retirement_villages WHERE coalesce(supervisor_name, '') <> ''"""),
    # a grant recipient as its funder publishes it, dated by the first and last periods it was granted in (a year, or a
    # period whose last date is read)
    ("grants", "grant_recipients", """
        SELECT key, name_as_published, NULL,
               CASE WHEN first_period ~ '^[0-9]{4}' THEN make_date(left(first_period, 4)::int, 1, 1) END,
               CASE WHEN last_period ~ '[0-9]{4}' THEN make_date(substring(last_period FROM '([0-9]{4})(?:-[0-9]{2}-[0-9]{2})?$')::int, 12, 31) END,
               NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.grant_recipients WHERE coalesce(name_as_published, '') <> ''"""),
    # the Companies Office's own lookups of a company: its roles, read from the name parts, and its holdings; a role row the
    # register also files as a director names that director row (`held_key`, `source-identifier@1`)
    ("companies", "company_lookup_roles", """
        SELECT key, full_name, 'companies:' || entity_key, started_on, ended_on, NULL, NULL, document, suppressed,
               first_name, middle_names, last_name
        FROM pub.company_lookup_roles WHERE coalesce(full_name, '') <> '' OR coalesce(last_name, '') <> ''"""),
    ("companies", "company_lookup_holdings", """
        SELECT key, name, 'companies:' || entity_key, started_on, ended_on, NULL, NULL, document, suppressed, NULL, NULL, NULL
        FROM pub.company_lookup_holdings WHERE coalesce(name, '') <> ''"""),
    # the people- and body-bearing views the links never read (3 November 2026), by name. The Insolvency Register's
    # bankrupts, dated by the adjudication
    ("insolvency", "insolvency_people", """
        SELECT key, name, NULL, adjudicated_on, discharged_on, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.insolvency_people WHERE name IS NOT NULL AND name <> ''"""),
    # a Real Estate Authority decision's licensees and defendants, a person or an agency, dated by the decision; a licence
    # number the decision prints joins its rows to one another (`licence-number@1`)
    ("real_estate_authority", "rea_parties", """
        SELECT key, name, NULL, decided_on, NULL::date, NULL, NULL, document, coalesce(suppressed, false), NULL, NULL, NULL
        FROM pub.rea_parties WHERE name IS NOT NULL AND name <> ''"""),
    # the licensed building practitioners register itself (the decisions are read above), from the name parts
    ("building_practitioners", "building_practitioners", """
        SELECT key, name, NULL, first_granted_on, NULL::date, NULL, NULL, document, coalesce(suppressed, false),
               first_name, middle_names, last_name
        FROM pub.building_practitioners WHERE coalesce(name, '') <> '' OR coalesce(last_name, '') <> ''"""),
    # the members and officers a council's minutes list at a meeting, and the members who declare an interest at one, dated
    # by the meeting; held to the stricter join as the councillors' interests are. Only the rows the minutes' grammar read:
    # a model's reading of a page (`model` set) waits on the model check the text readers' names pass (links.model_check)
    ("council_minutes", "council_meeting_attendance", """
        SELECT key, name, NULL, meeting_date, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.council_meeting_attendance WHERE name IS NOT NULL AND name <> '' AND model IS NULL"""),
    ("council_minutes", "council_meeting_declarations", """
        SELECT key, member, NULL, meeting_date, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL
        FROM pub.council_meeting_declarations WHERE member IS NOT NULL AND member <> '' AND model IS NULL"""),
    # a minister's diary entry's attendees that are a person or an organisation (a Crown official, a group, a role or a
    # withheld name is none), dated by the entry; an entry whose attendees' text names an address is not read
    ("ministers_diaries", "minister_diary_attendees", """
        SELECT key, attendee, NULL, entry_on, NULL::date, NULL, NULL, document, false, NULL, NULL, NULL, kind
        FROM pub.minister_diary_attendees
        WHERE kind IN ('person', 'organisation') AND attendee IS NOT NULL AND attendee <> '' AND NOT coalesce(attendees_names_address, false)"""),
    # the funders that publish the grants files, undated (the view prints no date and cites no document)
    ("grants", "grant_publishers", """
        SELECT key, name, NULL, NULL::date, NULL::date, NULL, NULL, NULL, false, NULL, NULL, NULL
        FROM pub.grant_publishers WHERE name IS NOT NULL AND name <> ''"""),
    # ruling 142 (Arthur, 4 November 2026: "Get LINZ and all available information"): every owner of every property title,
    # an individual read from LINZ's own name parts (prime other names, prime surname), a corporate owner by its name;
    # undated (an ownership's start is not in the owners table), under no entity. The name rules join them as any row
    ("linz", "linz_title_owners", """
        SELECT key, name, NULL, NULL::date, NULL::date, NULL, NULL, document, false,
               CASE WHEN kind = 'individual' THEN prime_other_names END, NULL,
               CASE WHEN kind = 'individual' THEN prime_surname END
        FROM pub.linz_title_owners WHERE coalesce(name, '') <> ''"""),
)
#: the official numbers a row prints (3 November 2026): (register, view, sql yielding key, role or NULL, kind, value). A
#: role names the row of a ROLE_VIEWS view that prints it. Only a row that is written carries its number (`row_numbers`
#: is read joined to the rows); blank and all-zero values are none (`nzbn_sql`)
NUMBERS = (
    ("gazette", "gazette_liquidations", "SELECT key, NULL, 'company_number', company_number FROM pub.gazette_liquidations"),
    ("insolvency", "insolvency_companies", """SELECT key, NULL, 'nzbn', nzbn FROM pub.insolvency_companies
        UNION ALL SELECT key, NULL, 'company_number', company_number FROM pub.insolvency_companies"""),
    ("companies", "company_insolvencies", "SELECT key, 'company', 'nzbn', nzbn FROM pub.company_insolvencies"),
    ("companies", "retirement_villages", "SELECT key, 'operator', 'nzbn', operator_nzbn FROM pub.retirement_villages"),
    # a grant recipient by its charity number only: the NZBN the funders' files print names a body carrying the recipient's
    # name on 179 of 30,414 rows (3 November 2026, links/measurements.md §15), so it is not read until the grants lane mends it
    ("grants", "grant_recipients", "SELECT key, NULL, 'charity_number', charity_number FROM pub.grant_recipients"),
    ("companies", "company_lookup_roles", "SELECT key, NULL, 'nzbn', body_nzbn FROM pub.company_lookup_roles WHERE is_body"),
    ("companies", "company_lookup_holdings", "SELECT key, NULL, 'nzbn', holder_nzbn FROM pub.company_lookup_holdings"),
    ("tenders", "award_suppliers", "SELECT key, NULL, 'nzbn', nzbn FROM pub.award_suppliers"),
    ("iwi_directory", "iwi_directory_entities", """SELECT key, NULL, 'nzbn', nzbn FROM pub.iwi_directory_entities
        UNION ALL SELECT key, NULL, 'charity_number', charity_number FROM pub.iwi_directory_entities"""),
    ("commerce_commission", "commerce_commission_parties",
     "SELECT key, NULL, 'company_number', company_number FROM pub.commerce_commission_parties"),
    ("fma", "fma_parties", "SELECT key, NULL, 'company_number', company_number FROM pub.fma_parties"),
    ("worksafe", "worksafe_parties", "SELECT key, NULL, 'company_number', company_number FROM pub.worksafe_parties"),
    ("overseas_investment", "overseas_investment_parties",
     "SELECT key, NULL, 'company_number', company_number FROM pub.overseas_investment_parties"),
)
#: the filing candidate is a politician; a declared interest is the member's own (a sole trade in the member's name is not a director row);
#: a local candidate and a councillor are candidates and members of an elected body, held to the same stricter join (ruling 114)
POLITICIAN_VIEWS = {"candidates", "members", "mp_interest_returns", "candidate_return_totals", "mp_expenses", "minister_expenses", "mp_interests",
                    "local_election_returns", "councillor_interests",
                    "council_meeting_attendance", "council_meeting_declarations"}    # a council's members at its meetings (3 November 2026)
DECLARED_VIEWS = {"mp_interests"}       # the name is read out of a declared entry's text
#: ruling 116: the views whose printed name is a member of the House on the row's day (`member-on-the-day@1`). Each is a
#: politician's row; its name is read with MEMBER_TITLES off, and it is joined by that rule alone, never the name-only star
MEMBER_DAY_VIEWS = ("hansard_speeches", "parliament_written_questions", "beehive_release_ministers", "minister_diary_releases")
POLITICIAN_VIEWS |= set(MEMBER_DAY_VIEWS)
ROLE_VIEWS = {"parliament_written_questions",      # one view row, two people: the asker and the minister
              "company_insolvencies",              # the company and its appointee
              "retirement_villages"}               # the operator and the supervisor
#: The titles these views print before a member's name, before or after the comma ("Edmonds, Hon Barbara", "Hon Dr Ayesha
#: Verrall", "Dr The Rt Hon Lockwood Smith"), and the post-nominals they print, with or without a comma ("Hon Judith Collins
#: KC"). The one list (tests/test_member_day.py): `keys.names.strip_honorifics` takes a title off the front only, and no
#: post-nominal without its comma, so "Bishop, Hon Chris" keys as "chris hon bishop" there (lesson of 26 October).
MEMBER_TITLES = ("the rt hon", "rt hon", "rt. hon", "right honourable", "the hon", "hon", "honourable", "dr", "sir", "dame")
MEMBER_POST_NOMINALS = ("kc", "qc", "mp", "jp", "onzm", "cnzm", "dnzm", "knzm", "gnzm", "mnzm", "qso", "qsm")
#: the donation views, where a coupled filed name is one donor joined to each person it names (ruling 73)
PARTY_VIEWS = frozenset({"court_judgment_parties", "commerce_commission_parties", "fma_parties", "worksafe_parties",
                         "overseas_investment_parties"})
#: a website printed as a party's name (55 of the 322 FMA rows read as people, 30 November 2026): it names no person or body
_WEBSITE = re.compile(r"(?i)^(https?://|www\.)?[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}(/\S*)?$")
DONATION_VIEWS = {"party_return_donors", "candidate_return_donors", "disclosures", "disclosure_items"}
#: the views whose names a model read out of a document's text (the four text readers), not a register's filing. Their
#: rows are cited evidence of their own tier (Arthur, 1 November 2026: "are you comfortable that we arent polluting the
#: graph?" ... "do those things"): never a name form for the name pass (links.sightings), so one model mistake is not
#: copied into every document that prints the same string
MODEL_VIEWS = frozenset({"beehive_people", "hansard_people", "parliament_people", "court_people"})
#: the views every row of which is a body, whatever its name's words (9 November 2026, the diagnostic report's finding 17:
#: 2,545 of the iwi directory's 2,697 iwi, hapū, marae and governance entities were read as people, a name with no
#: organisation word in English)
BODY_VIEWS = frozenset({"iwi_directory_entities", "party_names"})
#: H1 (Arthur, 27 November 2026: "do it"): the views that carry their register's own kind, as a 13th column. A row the
#: register calls an organisation stays one unless its name opens with a given name: the diary reader marks "Family
#: Violence", "RNZ" and "Checkpoint" organisations, and reading the kind from the name alone made 41,788 of them people
REGISTER_KIND_VIEWS = frozenset({"minister_diary_attendees"})
_DASHES = (" – ", " — ", " - ")
_TRAILING_NOTE = re.compile(r"\s*\([^()]*\)\s*$")      # "(not trading)", "(inactive, and in process of de-registration)"
_BRACKETED = re.compile(r"\s*\([^()]*\)")
_NOT_LETTER = re.compile(r"[\W\d_]+")

ADDRESS_SQL = """
    SELECT key, entity_key, started_on, last_file, in_latest, care_of, line_1, line_2, line_3, line_4, postcode
    FROM pub.company_addresses"""
COMPANY_SQL = "SELECT key, name, registered_on, removed_on FROM pub.companies WHERE name IS NOT NULL"


def nzbn_sql(col: str) -> str:
    """An NZBN as a register publishes it, read as none where it is blank or
    all zeros: the charities register prints `0000000000000` where it holds
    none (35 rows, 30 October 2026), and nothing joins on it."""
    return f"CASE WHEN {col} ~ '^0*$' THEN NULL ELSE {col} END"


#: ruling 114: every body on the four registers the donation rules read, and the one entity each is. A society or a limited
#: partnership is its Companies Office row by NZBN; a charity by NZBN, else by the company, society or trust board number its
#: register carries where its legal structure names that register and the number is one row there, else a society by NZBN.
#: A charity re-registered after a deregistration is registered: the old date is not its removal. A charity is a body by its
#: charity number (ruling 197, 3 December 2026), refined by ruling 199 (the same day): the charities rows that carry one NZBN
#: are one body where they share an officer's name or their names agree, else separate, and a Companies Office or societies
#: body takes one such group at most (`one_charity_per_body`, after the copy). An all-zero NZBN is none (`nzbn_sql`).
_CN_JOIN = """LEFT JOIN cn ON cn.number = {ch}.incorporation_number
         AND cn.register = CASE {ch}.legal_structure WHEN 'Company' THEN 'companies' WHEN 'Incorporated Society' THEN 'other_incorporated'
                                WHEN 'Charitable Trusts incorporated under the Charitable Trusts Act' THEN 'charitable_trust_board' END"""
BODY_SQL = f"""
    WITH cz AS (SELECT nzbn, key FROM pub.companies WHERE {nzbn_sql('nzbn')} IS NOT NULL),
         cn AS (SELECT number, register, min(key) AS key FROM pub.companies
                WHERE register IN ('companies', 'other_incorporated', 'charitable_trust_board') AND number IS NOT NULL AND number <> ''
                GROUP BY 1, 2 HAVING count(*) = 1),
         sz AS (SELECT s.nzbn, s.key FROM pub.societies s LEFT JOIN cz ON cz.nzbn = s.nzbn
                WHERE {nzbn_sql('s.nzbn')} IS NOT NULL AND cz.key IS NULL)
    SELECT 'companies:' || c.key, 'companies', c.register, c.number, {nzbn_sql('c.nzbn')}, c.name, c.registered_on, c.removed_on,
           c.removed_on IS NULL AND coalesce(c.status, '') ~* '^(removed|dissolved|deregistered|closed|cancelled)', 'companies:' || c.key
    FROM pub.companies c WHERE c.name IS NOT NULL
    UNION ALL
    SELECT 'societies:' || s.key, 'societies', NULL, s.number, {nzbn_sql('s.nzbn')}, s.name, s.registered_on, s.removed_on,
           s.removed_on IS NULL AND coalesce(s.status, '') ~* '^(removed|dissolved|deregistered)', coalesce('companies:' || cz.key, 'societies:' || s.key)
    FROM pub.societies s LEFT JOIN cz ON cz.nzbn = s.nzbn WHERE s.name IS NOT NULL
    UNION ALL
    SELECT 'limited_partnerships:' || l.key, 'limited_partnerships', NULL, l.number, {nzbn_sql('l.nzbn')}, l.name, l.registered_on, NULL::date,
           coalesce(l.status, '') ~* '^removed', coalesce('companies:' || cz.key, 'limited_partnerships:' || l.key)
    FROM pub.limited_partnerships l LEFT JOIN cz ON cz.nzbn = l.nzbn WHERE l.name IS NOT NULL AND NOT coalesce(l.name_withheld, false)
    UNION ALL
    SELECT 'charities:' || ch.key, 'charities', NULL, ch.number, {nzbn_sql('ch.nzbn')}, ch.name, ch.registered_on,
           CASE WHEN coalesce(ch.status, '') ~* '^registered' THEN NULL ELSE ch.deregistered_on END,
           ch.deregistered_on IS NULL AND coalesce(ch.status, '') ~* '^(deregistered|removed)',
           coalesce('companies:' || cz.key, 'companies:' || cn.key, 'societies:' || sz.key, 'charities:' || ch.key)
    FROM pub.charities ch
    LEFT JOIN cz ON cz.nzbn = ch.nzbn
    {_CN_JOIN.format(ch='ch')}
    LEFT JOIN sz ON sz.nzbn = ch.nzbn
    WHERE ch.name IS NOT NULL"""
#: the registers whose rows make the bodies: refilling any of them refills `bodies` whole
BODY_LANES = ("companies", "societies", "limited_partnerships", "charities")


_TITLE = "|".join(re.escape(t).replace(r"\ ", r"\s+") for t in sorted(MEMBER_TITLES, key=len, reverse=True))
_LEAD_TITLES = re.compile(rf"^(?:(?:{_TITLE})\.?(?:\s+|$))+", re.I)
_POST_NOMINALS = re.compile(rf"(?:,?\s+(?:{'|'.join(MEMBER_POST_NOMINALS)})\.?)+\s*$", re.I)


def member_name(printed: str) -> str:
    """A member's name as these views print it, the titles off wherever they
    sit (MEMBER_TITLES): "Edmonds, Hon Barbara" → "Edmonds, Barbara", "Hon Dr
    Ayesha Verrall" → "Ayesha Verrall", "Hon Judith Collins KC" → "Judith
    Collins". The words of the name are kept as printed."""
    s = _POST_NOMINALS.sub("", kn.squash(printed))
    family, comma, given = s.partition(",")
    if comma:
        return f"{family.strip()}, {_LEAD_TITLES.sub('', given.strip())}".strip(" ,")
    return _LEAD_TITLES.sub("", s).strip()


def fold(s: str) -> str:
    return " ".join(kn.fold_diacritics(s or "").lower().replace("'", "").replace("’", "").split())


def declared_name(text: str) -> str:
    """The organisation a declared interest names: the entry's text up to
    its dash ("Spire Investments Limited – commercial property"), a trailing
    bracketed note off ("(not trading)")."""
    t = kn.squash(text or "")
    for sep in _DASHES:
        if sep in t:
            t = t.split(sep, 1)[0]
            break
    return _TRAILING_NOTE.sub("", t).strip(" .,;:")


def read_name(name: str, first: str = None, middle: str = None, last: str = None) -> dict:
    """The one reading: given, middle, family and the three keys. A lane
    that publishes the parts (directors, officers) is read from its parts,
    so a two-word surname stays a surname. The given name is the first of
    the given names and the rest are middle names, whichever field a lane
    put them in, as `keys.names.person_name` reads a one-line name: a lane
    that files every given name in one field ("Louise Claire", surname
    "UPSTON") would otherwise key the row apart from every other register's
    "Louise UPSTON". A nickname in brackets is no name."""
    if first or last:
        givens = kn.squash(_BRACKETED.sub("", f"{first or ''} {middle or ''}")).split()
        given, mid, family = (givens[0] if givens else ""), " ".join(givens[1:]), kn.squash(last or "")
    else:
        name = _BRACKETED.sub("", name)     # a footnote mark "(3)" or a nickname in brackets is no name
        n = kn.person_name(name)
        given, mid, family = n.given, n.middle, n.family
    fl = fold(f"{given} {family}") if given and family else None
    full = fold(" ".join(p for p in (given, mid, family) if p)) or None
    return {"given": given or None, "middle": mid or None, "family": family or None,
            "name_key": kn.person_key(name) if not (first or last) else kn.person_key(" ".join(p for p in (given, mid, family) if p)),
            "fl_key": fl, "full_key": full, "has_middle": bool(mid)}


def row_record(register: str, view: str, r: tuple, catch: dict = None) -> tuple | None:
    """The row to write, or None with the reason counted in `catch`."""
    key, name, entity, started, ended, election, electorate, document, suppressed, first, middle, last = r[:12]
    ref = links.ref(register, key) + (f"#{r[12]}" if view in ROLE_VIEWS else "")
    if view in DECLARED_VIEWS:
        name = declared_name(name)
    suppressed = bool(suppressed)
    if not name or name == "name suppressed":
        # ruling 142: a suppressed name is a row with its flag; a placeholder printed in its place names nobody
        reason = "a placeholder for a suppressed name" if name == "name suppressed" else "no name"
        if catch is not None:
            catch[reason] = catch.get(reason, 0) + 1
        return None
    letters = _NOT_LETTER.sub("", _BRACKETED.sub("", name))
    if len(letters) < 2:
        # nothing outside brackets ("(combined)"), or one letter ("J."): a bare initial names nobody and gets no key
        reason = "a bare initial" if letters else "no name"
        if catch is not None:
            catch[reason] = catch.get(reason, 0) + 1
        return None
    if view == "fma_parties" and _WEBSITE.match(name.strip()):
        if catch is not None:
            catch["a website, not a name"] = catch.get("a website, not a name", 0) + 1
        return None
    if view in MEMBER_DAY_VIEWS:
        # a member, as printed: the row keeps the printed name and is keyed with the titles off; never an organisation
        bare = member_name(name)
        if len(_NOT_LETTER.sub("", _BRACKETED.sub("", bare))) < 2:
            if catch is not None:
                catch["a title and no name"] = catch.get("a title and no name", 0) + 1
            return None
        read = read_name(bare)
        return (ref, register, view, key, "person", name, read["given"], read["middle"], read["family"], read["name_key"], read["fl_key"],
                read["full_key"], read["has_middle"], entity, started, ended, election, electorate, True, document, None, suppressed)
    if view == "party_names" and key.endswith("/short") and (kn.name_kind(name) == "person" or not (
            set(_NOT_LETTER.sub(" ", name.lower()).split()) - {"new", "zealand", "aotearoa", "nz", "of", "the"})):
        # a party's short form that reads as a person ("Leighton Baker" of the Leighton Baker Party) or is a country alone
        if catch is not None:
            catch["a party's short form that is a person or a country"] = catch.get("a party's short form that is a person or a country", 0) + 1
        return None
    kind = "organisation" if view in BODY_VIEWS else "office" if kn.is_office(name) else kn.name_kind(name)
    if (kind == "person" and view in REGISTER_KIND_VIEWS and len(r) > 12 and r[12] == "organisation"
            and not kn.person_sign(name)):
        kind = "organisation"
    if kind == "person" and view in (DONATION_VIEWS | PARTY_VIEWS) and kn.is_joint_name(name) is True:
        # two people on one line: read as nobody alone; a donor's part rows carry the people (part_records)
        read = {"given": None, "middle": None, "family": None, "name_key": kn.person_key(name),
                "fl_key": None, "full_key": None, "has_middle": False}
    elif kind == "person":
        read = read_name(name, first, middle, last)
    else:
        read = {"given": None, "middle": None, "family": None, "name_key": kn.organisation_key(name),
                "fl_key": None, "full_key": None, "has_middle": False}
    return (ref, register, view, key, kind, name, read["given"], read["middle"], read["family"],
            read["name_key"], read["fl_key"], read["full_key"], read["has_middle"], entity, started, ended, election, electorate,
            view in POLITICIAN_VIEWS, document, None, suppressed)


def part_records(rec: tuple) -> list:
    """The part rows of a coupled donor row (ruling 73), one per person its
    filed name names; [] for any other row. Each is read as a one-line
    person name and carries the donor row's place: register, view, key,
    entity, dates, document, with `part_of` the donor's ref."""
    ref, register, view = rec[0], rec[1], rec[2]
    if view not in DONATION_VIEWS or rec[4] != "person" or rec[10] is not None:
        return []
    out = []
    for i, part in enumerate(kn.joint_parts(rec[5]), 1):
        r = read_name(part)
        out.append((f"{ref}#{i}", register, view, rec[3], "person", part, r["given"], r["middle"], r["family"], r["name_key"],
                    r["fl_key"], r["full_key"], r["has_middle"]) + tuple(rec[13:20]) + (ref, rec[21]))
    return out


def address_record(r: tuple) -> tuple | None:
    key, entity_key, started_on, last_file, in_latest, care_of, l1, l2, l3, l4, postcode = r
    text = " ".join(p for p in (l1, l2, l3, l4, postcode) if p)
    k = ka.address_key(text)
    if not k:
        return None
    region = postcode[:1] if postcode and postcode[:1].isdigit() else None
    return (links.ref("companies", entity_key), k, "registered office", started_on, last_file, in_latest, region, key)


def gather_bodies(conn, reader, w, schema: str) -> int:
    """Empty and refill `<schema>.bodies` (ruling 114) from BODY_SQL, each
    row under the one organisation key; a name with no key is no row. Each
    view's key is its own, so a row comes once (no set of the two million
    held in memory: a repeat would fail the table's key, loudly)."""
    conn.execute(f"DELETE FROM {schema}.bodies")
    n = 0
    with reader.cursor(name="links_bodies") as cur:
        cur.itersize = 20000
        cur.execute(BODY_SQL)
        with w.copy(f"COPY {schema}.bodies (entity_ref, org_key, register, kind, number, nzbn, name, registered_on, removed_on, "
                    f"removal_undated, body) FROM STDIN") as copy:
            for ref, register, kind, number, nzbn, name, reg, rem, undated, body in cur:
                k = kn.organisation_key(name)
                if k:
                    copy.write_row((ref, k, register, kind, number, nzbn, name, reg, rem, bool(undated), body))
                    n += 1
    one_charity_per_body(conn, schema)
    return n


def charity_of_body(head_key: str, charities: list) -> str | None:
    """Ruling 197: the one charities row (`entity_ref`) a Companies Office or
    societies body keeps of the several BODY_SQL joined to it, or None. Each
    test narrows the rows where it can (more than none pass): the charity's
    register names the body by its incorporation number (`by_number`); its
    name's key is the body's own (`org_key` against `head_key`); it is
    registered now (`registered`). One row left is the body's charity; more
    than one left, none is, and each stands as its own body. Never by
    prominence: no count of rows, links or money enters."""
    left = list(charities)
    for test in (lambda r: r["by_number"], lambda r: r["org_key"] == head_key, lambda r: r["registered"]):
        passed = [r for r in left if test(r)]
        if passed:
            left = passed
        if len(left) == 1:
            return left[0]["entity_ref"]
    return None


#: ruling 199: two charities rows' names agree where `links.pairs_review.alike` (difflib's ratio, lower-cased) reaches this,
#: the test the review set same-body-1 used to call names "differ"
NAMES_AGREE = 0.7


def charity_groups(rows: list, officers: dict) -> dict:
    """Ruling 199 (3 December 2026): the charities rows of one NZBN are one
    body where they share an officer's name or their names agree, joined in
    turn (a union over the NZBN's rows). `rows`: dicts with entity_ref,
    nzbn, number, name, registered_on; `officers`: {charity number: set of
    lower-cased full names, none suppressed}. Returns {entity_ref: the
    group's head}: the earliest registered (none counting earliest), then
    the smallest ref by bytes. A row with no NZBN, or sharing neither with
    any other, is its own head."""
    from links.pairs_review import alike
    parent = {r["entity_ref"]: r["entity_ref"] for r in rows}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    by_nzbn = {}
    for r in rows:
        if r.get("nzbn"):
            by_nzbn.setdefault(r["nzbn"], []).append(r)
    for group in by_nzbn.values():
        for i, x in enumerate(group):
            for y in group[i + 1:]:
                if officers.get(x["number"], set()) & officers.get(y["number"], set()) or \
                        alike(x["name"], y["name"]) >= NAMES_AGREE:
                    parent[find(x["entity_ref"])] = find(y["entity_ref"])
    members = {}
    for r in rows:
        members.setdefault(find(r["entity_ref"]), []).append(r)
    out = {}
    for rs in members.values():
        head = min(rs, key=lambda r: (_d_or_min(r.get("registered_on")), r["entity_ref"].encode()))["entity_ref"]
        out.update({r["entity_ref"]: head for r in rs})
    return out


def _d_or_min(d):
    import datetime as dt
    if d is None:
        return dt.date.min
    return d if isinstance(d, dt.date) else dt.date.fromisoformat(str(d)[:10])


def one_charity_per_body(conn, schema: str) -> dict:
    """Rulings 197 and 199 (3 December 2026), after the copy: the charities
    rows of one NZBN are one body where they share an officer or their names
    agree (`charity_groups`), else each its own by its charity number. A
    group whose rows BODY_SQL joined to a Companies Office or societies body
    joins it whole; where several groups (or rows of no NZBN, by
    incorporation number) reach one such body it keeps one group,
    `charity_of_body` over the groups (a group passing a test where any row
    does), and the others stand apart under their heads; none where no test
    singles one out. A group reaching no such body is its head's body.
    Returns the counts."""
    rows_ = conn.execute(f"""
        WITH x AS (SELECT body FROM {schema}.bodies WHERE register = 'charities' GROUP BY 1 HAVING count(*) > 1),
             y AS (SELECT nzbn FROM {schema}.bodies WHERE register = 'charities' AND nzbn IS NOT NULL GROUP BY 1 HAVING count(*) > 1)
        SELECT b.entity_ref, b.nzbn, b.number, b.name, b.registered_on, b.body, h.org_key, b.org_key,
               coalesce(co.number = ch.incorporation_number
                        AND co.register = CASE ch.legal_structure WHEN 'Company' THEN 'companies'
                                               WHEN 'Incorporated Society' THEN 'other_incorporated'
                                               WHEN 'Charitable Trusts incorporated under the Charitable Trusts Act'
                                                 THEN 'charitable_trust_board' END, false),
               b.removed_on IS NULL AND NOT b.removal_undated
        FROM {schema}.bodies b
        LEFT JOIN {schema}.bodies h ON h.entity_ref = b.body
        LEFT JOIN pub.charities ch ON ch.key = substr(b.entity_ref, 11)
        LEFT JOIN pub.companies co ON b.body LIKE 'companies:%%' AND co.key = substr(b.body, 11)
        WHERE b.register = 'charities' AND (b.body IN (SELECT body FROM x) OR b.nzbn IN (SELECT nzbn FROM y))""").fetchall()
    rows_ = [dict(zip(("entity_ref", "nzbn", "number", "name", "registered_on", "body", "head_key", "org_key", "by_number",
                       "registered"), r)) for r in rows_]
    officers = {}
    numbers = sorted({r["number"] for r in rows_ if r["number"]})
    if numbers:
        for key, full in conn.execute("""SELECT charity_key, lower(full_name) FROM pub.charity_officers
                                         WHERE NOT coalesce(suppressed, false) AND full_name IS NOT NULL
                                           AND split_part(charity_key, '/', -1) = ANY(%s)""", (numbers,)).fetchall():
            officers.setdefault(key.rsplit("/", 1)[-1], set()).add(full)
    head = charity_groups(rows_, officers)
    groups = {}
    for r in rows_:
        groups.setdefault(head[r["entity_ref"]], []).append(r)
    # each formed body (a Companies Office or societies row) and the groups that reach it
    reach = {}
    for h, rs in groups.items():
        for f in sorted({r["body"] for r in rs if not r["body"].startswith("charities:")}):
            reach.setdefault(f, set()).add(h)
    target = {h: h for h in groups}
    contested = ambiguous = 0
    for f, hs in sorted(reach.items()):
        hs = sorted(hs)
        if len(hs) > 1:
            contested += 1
            key = next(r["head_key"] for h in hs for r in groups[h] if r["body"] == f)
            kept = charity_of_body(key, [{"entity_ref": h, "org_key": next((r["org_key"] for r in groups[h] if r["org_key"] == key),
                                                                            None),
                                          "by_number": any(r["by_number"] for r in groups[h] if r["body"] == f),
                                          "registered": any(r["registered"] for r in groups[h])} for h in hs])
            ambiguous += kept is None
        else:
            kept = hs[0]
        if kept is not None and target[kept] == kept:      # a group two bodies keep stays with the first, by bytes
            target[kept] = f
    moved = [(target[head[r["entity_ref"]]], r["entity_ref"]) for r in rows_ if target[head[r["entity_ref"]]] != r["body"]]
    if moved:
        with conn.cursor() as cur:
            cur.executemany(f"UPDATE {schema}.bodies SET body = %s WHERE entity_ref = %s", moved)
    return {"groups": len(groups), "groups_joined": sum(1 for rs in groups.values() if len(rs) > 1),
            "bodies_contested": contested, "ambiguous": ambiguous, "rows_moved": len(moved)}


def gather_numbers(conn, schema: str, registers=None) -> dict:
    """Empty and refill `<schema>.row_numbers` from NUMBERS for the registers
    refilled (all when `registers` is None): each row's printed NZBN, company
    number or charity number, trimmed, a blank or all-zero value none.
    Returns the count by view."""
    if registers is None:
        conn.execute(f"DELETE FROM {schema}.row_numbers")
    else:
        conn.execute(f"DELETE FROM {schema}.row_numbers WHERE register = ANY(%s)", (sorted(registers),))
    out = {}
    for register, view, sql in NUMBERS:
        if registers is not None and register not in registers:
            continue
        out[view] = conn.execute(f"""
            INSERT INTO {schema}.row_numbers (ref, register, view, kind, value)
            SELECT DISTINCT %(register)s || ':' || q.key || coalesce('#' || q.role, ''), %(register)s, %(view)s, q.kind, btrim(q.value)
            FROM ({sql}) AS q (key, role, kind, value)
            WHERE q.value IS NOT NULL AND btrim(q.value) !~ '^0*$'
            ON CONFLICT DO NOTHING""", {"register": register, "view": view}).rowcount
    conn.execute(f"ANALYZE {schema}.row_numbers")
    return out


#: 4 November 2026 (the LINZ owners, 5.7 million rows, refreshed weekly): a register whose rows a whole refill keeps while
#: its source is unchanged, by the query that dates its source's last load. Its rows are read again when the source was
#: loaded after they were gathered, when the reading's code changed (`fingerprint`), or when it holds none
STEADY = {"linz": "SELECT max(loaded_at) FROM pub.linz_title_owners"}


def fingerprint(sql: str) -> str:
    """The reading's code a row depends on: the source's query and the functions that read a name."""
    import hashlib
    import inspect
    text = sql + inspect.getsource(row_record) + inspect.getsource(read_name) + inspect.getsource(kn)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def steady_registers(conn, schema: str) -> dict:
    """{register: why} of the STEADY registers whose rows stand: every source view gathered after the source's last
    load, under the same code, with rows written."""
    out = {}
    for reg, sql in STEADY.items():
        views = [(v, q) for r, v, q in SOURCES if r == reg]
        try:
            with conn.transaction():
                loaded = conn.execute(sql).fetchone()[0]
        except Exception:      # the source not published
            continue
        ok = loaded is not None
        for v, q in views:
            row = conn.execute(f"SELECT gathered_at, fingerprint, written FROM {schema}.rows_catch WHERE view = %s",
                               (v,)).fetchone()
            ok = ok and row is not None and row[0] is not None and row[0] > loaded and row[1] == fingerprint(q) and row[2] > 0
        if ok:
            out[reg] = f"its source unchanged since it was gathered (last loaded {loaded:%Y-%m-%d %H:%M})"
    return out


#: the columns of `<schema>.rows`, in the order every write names them
ROW_COLUMNS = ("ref", "register", "view", "key", "kind", "name_filed", "given", "middle", "family", "name_key", "fl_key",
               "full_key", "has_middle", "entity_ref", "started_on", "ended_on", "election", "electorate", "politician",
               "document", "part_of", "suppressed")


def stage_rows(conn, schema: str) -> str:
    """A temporary table shaped like `<schema>.rows`, keyed by ref, that a refill copies into: a temporary table writes
    no WAL, and `merge_rows` then touches only the rows that changed (24 November 2026: wiping and refilling the rows
    425 times in 17 days made 541 million inserts into a table of 17 million, the largest share of the primary's
    600 GB of WAL a day). Gone at commit."""
    conn.execute("DROP TABLE IF EXISTS rows_new")
    conn.execute(f"CREATE TEMPORARY TABLE rows_new (LIKE {schema}.rows INCLUDING DEFAULTS) ON COMMIT DROP")
    conn.execute("ALTER TABLE rows_new ADD PRIMARY KEY (ref)")    # a ref read twice still fails, as the COPY into rows did
    return "rows_new"


def merge_rows(conn, schema: str, refilled, stale_beyond=None) -> dict:
    """Make `<schema>.rows` for the `refilled` registers equal to `rows_new`, writing only the difference: a row read
    the same is left where it is, a changed or vanished one deleted, a changed or new one inserted. With
    `stale_beyond` (a whole refill), rows of any register outside it are deleted too (a register gone from SOURCES).
    Returns {"kept", "deleted", "inserted"}."""
    cols = ", ".join(ROW_COLUMNS)
    same = " AND ".join(f"n.{c} IS NOT DISTINCT FROM r.{c}" for c in ROW_COLUMNS)
    conn.execute("ANALYZE rows_new")
    deleted = conn.execute(f"""DELETE FROM {schema}.rows r WHERE r.register = ANY(%s)
                               AND NOT EXISTS (SELECT 1 FROM rows_new n WHERE n.ref = r.ref AND {same})""",
                           (sorted(refilled),)).rowcount
    if stale_beyond is not None:
        deleted += conn.execute(f"DELETE FROM {schema}.rows WHERE register <> ALL(%s)", (sorted(stale_beyond),)).rowcount
    # An empty rows (a crash empties this UNLOGGED table, its statistics still saying millions) is filled straight:
    # planned against a table of no pages, the anti-join re-read the table the same statement was filling, once per
    # new row, and the build of 10 December 2026 ran 3 hours to its deadline on a step that takes 5 minutes
    if conn.execute(f"SELECT NOT EXISTS (SELECT 1 FROM {schema}.rows)").fetchone()[0]:
        inserted = conn.execute(f"INSERT INTO {schema}.rows ({cols}) SELECT {cols} FROM rows_new").rowcount
    else:
        inserted = conn.execute(f"""INSERT INTO {schema}.rows ({cols}) SELECT {cols} FROM rows_new n
                                    WHERE NOT EXISTS (SELECT 1 FROM {schema}.rows r WHERE r.ref = n.ref)""").rowcount
    conn.execute(f"ANALYZE {schema}.rows")
    total = conn.execute("SELECT count(*) FROM rows_new").fetchone()[0]
    return {"kept": total - inserted, "deleted": deleted, "inserted": inserted}


def gather(conn, schema: str, log=print, reader=None, registers=None) -> dict:
    """Wipe and refill `<schema>.rows`, `.entity_addresses`, `.org_names` from
    `pub`, in one transaction on `conn`. `reader` is a second connection the
    published rows are read through: a server-side cursor and a COPY cannot
    share one connection (the next fetch waits behind the open COPY).
    `registers`, when given, names the registers to refill (rule 10); the
    rest of the rows stand, and the offices and company names are refilled
    only when `companies` is among them; `.bodies` (ruling 114) when any of
    BODY_LANES is."""
    reader = reader or conn
    t0 = time.monotonic()
    # one refill of the rows at a time: a lane's own refill after its load and the links build wait for each other
    # (1 November 2026) rather than deleting under each other
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{schema}.rows",))
    conn.execute(links.ddl(schema))
    counts = {}
    registers = set(registers) if registers else None
    unknown = (registers or set()) - {r for r, _, _ in SOURCES}
    if unknown:
        raise ValueError(f"no such register in links.rows: {sorted(unknown)}")
    companies_too = registers is None or "companies" in registers
    bodies_too = registers is None or bool(registers & set(BODY_LANES))
    kept = steady_registers(conn, schema) if registers is None else {}
    for reg, why in kept.items():
        counts[f"{reg} kept"] = why
        log(f"links.rows: {reg}: rows kept, {why}")
    with conn.cursor() as w:
        staged = stage_rows(conn, schema)
        if companies_too:
            for t in ("entity_addresses", "org_names"):
                conn.execute(f"DELETE FROM {schema}.{t}")
        for register, view, sql in SOURCES:
            if (registers is not None and register not in registers) or register in kept:
                continue
            n = read = parts = 0
            catch: dict = {}
            aside = {}
            if view in MODEL_VIEWS:
                # a model's name enters only where its own document prints it (links.model_check)
                from links import model_check
                model_check.check_view(conn, reader, view, sql, schema, log)
                aside = model_check.set_aside(conn, view, schema)
            with reader.cursor(name=f"links_rows_{view}") as cur:
                cur.itersize = 20000
                cur.execute(sql)
                with w.copy(f"COPY {staged} ({', '.join(ROW_COLUMNS)}) FROM STDIN") as copy:
                    for r in cur:
                        read += 1
                        why = aside.get((r[7], r[1])) if aside else None
                        if why:
                            catch[why] = catch.get(why, 0) + 1
                            continue
                        rec = row_record(register, view, r, catch)
                        if rec:
                            copy.write_row(rec)
                            n += 1
                            for part in part_records(rec):
                                copy.write_row(part)
                                parts += 1
            assert read == n + sum(catch.values()), (view, read, n, catch)
            if reader is not conn:
                reader.commit()     # the view's share locks released before the next is read (4 November 2026)
            conn.execute(f"""INSERT INTO {schema}.rows_catch (view, register, read, written, set_aside, reasons, gathered_at, fingerprint)
                             VALUES (%s, %s, %s, %s, %s, %s::jsonb, now(), %s)
                             ON CONFLICT (view) DO UPDATE SET register = EXCLUDED.register, read = EXCLUDED.read, written = EXCLUDED.written,
                                 set_aside = EXCLUDED.set_aside, reasons = EXCLUDED.reasons, gathered_at = now(),
                                 fingerprint = EXCLUDED.fingerprint""",
                         (view, register, read, n, read - n, json.dumps(catch), fingerprint(sql)))
            counts[f"{register}.{view}"] = n
            if parts:
                counts[f"{register}.{view}.parts"] = parts
            log(f"links.rows: {register}.{view}: {n} rows, {read - n} set aside {catch}, {parts} coupled-name parts ({time.monotonic() - t0:.0f} s)")
        every = {r for r, _, _ in SOURCES}
        refilled = (registers if registers is not None else every) - set(kept)
        counts["rows merged"] = merge_rows(conn, schema, refilled, stale_beyond=None if registers is not None else every)
        log(f"links.rows: merged {counts['rows merged']} ({time.monotonic() - t0:.0f} s)")
        counts["row_numbers"] = gather_numbers(conn, schema, registers)
        log(f"links.rows: row_numbers: {counts['row_numbers']} ({time.monotonic() - t0:.0f} s)")
        if bodies_too:
            counts["bodies"] = gather_bodies(conn, reader, w, schema)
            log(f"links.rows: bodies: {counts['bodies']} ({time.monotonic() - t0:.0f} s)")
        if not companies_too:
            conn.execute(f"ANALYZE {schema}.rows")
            if bodies_too:
                conn.execute(f"ANALYZE {schema}.bodies")
            conn.commit()
            counts["seconds"] = round(time.monotonic() - t0, 1)
            counts["registers"] = sorted(registers)
            return counts
        n = 0
        seen = set()
        with reader.cursor(name="links_addresses") as cur:
            cur.itersize = 20000
            cur.execute(ADDRESS_SQL)
            with w.copy(f"COPY {schema}.entity_addresses (entity_ref, address_key, kind, started_on, last_file, in_latest, region, source_key) FROM STDIN") as copy:
                for r in cur:
                    rec = address_record(r)
                    if rec and (rec[0], rec[1], rec[7]) not in seen:
                        seen.add((rec[0], rec[1], rec[7]))
                        copy.write_row(rec)
                        n += 1
        counts["entity_addresses"] = n
        log(f"links.rows: entity_addresses: {n} ({time.monotonic() - t0:.0f} s)")
        n = 0
        seen = set()
        with reader.cursor(name="links_orgs") as cur:
            cur.itersize = 20000
            cur.execute(COMPANY_SQL)
            with w.copy(f"COPY {schema}.org_names (entity_ref, org_key, registered_on, removed_on) FROM STDIN") as copy:
                for key, name, reg, rem in cur:
                    k = kn.organisation_key(name)
                    if k and (key, k) not in seen:
                        seen.add((key, k))
                        copy.write_row((links.ref("companies", key), k, reg, rem))
                        n += 1
        counts["org_names"] = n
        log(f"links.rows: org_names: {n} ({time.monotonic() - t0:.0f} s)")
    conn.execute(f"ANALYZE {schema}.rows")
    conn.execute(f"ANALYZE {schema}.entity_addresses")
    conn.execute(f"ANALYZE {schema}.org_names")
    conn.execute(f"ANALYZE {schema}.bodies")
    conn.commit()
    counts["seconds"] = round(time.monotonic() - t0, 1)
    return counts


def main(argv=None) -> int:
    from support import db
    argv = sys.argv[1:] if argv is None else argv
    schema = argv[argv.index("--schema") + 1] if "--schema" in argv else links.SCHEMA
    registers = [argv[i + 1] for i, a in enumerate(argv) if a == "--register"] or None
    with db.connect(db.OWNER_KEY, "querynz_v4") as conn, db.connect(db.OWNER_KEY, "querynz_v4") as reader:
        conn.execute("SET statement_timeout = 0")
        reader.execute("SET statement_timeout = 0")
        links.ensure_schema(conn, schema)
        print(json.dumps(gather(conn, schema, reader=reader, registers=registers)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
