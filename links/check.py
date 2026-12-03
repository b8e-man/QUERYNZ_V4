"""The links module's check against the outside world (spec line 4).

    python -m links.check [--schema scratch_links]        exits 1 on any failure

1. Every row of the three old ledgers is copied once: the count in
   `old_decisions` per ledger equals the old database's own count, and so
   does the count withdrawn (each build brings the copy level, so the two
   counts are of the same thing; a decision the old estate made since the
   last build is named as such, not as a missing copy).
2. No confirming address is anything but a company's registered office,
   and none comes from a monthly file dated on or after 18 November 2026,
   the day director address suppression begins (plan 4.3: an address a
   director substituted after that day must never confirm a link).
3. The published views answer with the tables' counts (links, groups,
   decisions, entities), so the board reads what was built.
4. The rows have read every published view they name as it stands now:
   each view counted again equals what the last gather read, and the
   catch log reconciles (read = written + set aside); ruling 114's eight
   people views among them.
5. (Withdrawn 26 November 2026 with the review agent: Arthur, "entirely
   remove the reviewer from the estate".)
6. The three rules of ruling 106, each counted again in SQL apart from the
   Python that made them: every `organisation-sole-company@1` link is a
   donation row and the only company of its name key, live in the year;
   no `candidate-same-party@1` confirmed pair has a name that stands twice
   for the party in one election; no group holds both companies of a
   `successor-name@1` relation, and every shared person its evidence names
   is still in one group on both companies.
7. Ruling 107, counted in SQL apart from the Python: no donation row is
   confirmed to a company by name (`organisation-sole-company@1`,
   `organisation-one-live-company@1`) unless that company was live in the
   donation's year and no other company of the name was; and every
   `organisation-one-live-company@1` link has several companies of its name.
8. Ruling 109, counted in SQL apart from the Python: every
   `refiled-name@1` relation is two companies under one name key with no
   year in brackets, the earlier removed and the later registered within
   twelve months of the removal (either side of it), and every one still
   has a person in one group on both companies (item 6's check, over both
   relations).
9. Rulings 114 and 125, counted in SQL apart from the Python: every
   `organisation-sole-company@3` and `organisation-one-live-company@3` link
   (and any @2 still stored) is an organisation-named row of a people view
   and a body carrying its name key on one of the four registers, live on
   the row's own date (`started_on` .. `ended_on`, never today) by its own
   register's dates (the formation registers' where it has any, else its
   charity row's), the row dated (an undated row is never confirmed), and
   no other body of the name was live or removed on an undated day; the
   sole rule has one body of the name, the one-live rule several. And a
   body is counted once: no NZBN names two bodies of the formation
   registers, and no body holds two charity numbers that share neither an
   officer nor a name, in turn, under one NZBN (rulings 197, 199).
10. Ruling 116, counted in SQL apart from the Python: every confirmed
   `member-on-the-day@1` link joins a row of the four member views to a
   member row of its first and last name who sat in the House on the
   row's day (from the term's start, up to and not on its end), and no
   other member of the name sat on that day; no row is confirmed to two
   members.
11. Ruling 123, counted in SQL apart from the Python: the published
   entities are the groups and the lone rows, one each: their count equals
   the count of groups plus the count of rows in no group, every group id
   and every lone row's ref is an entity and nothing else is, the rows they
   count sum to the grouped rows plus the lone rows, every kind is person,
   organisation or estate, and no display name is blank.
12. The printed numbers (3 November 2026), counted in SQL apart: every
   `official-number@1` link a row's printed number made joins a row that
   prints it to a body holding it, no number names two bodies, and no row
   a number confirms to one body is confirmed by its name to another.
13. Every published view with a name, NZBN, company number or charity
   number column is read by the rows or excluded with its reason
   (links.opportunities.EXCLUDED; 3 November 2026).
14. Ruling 196, counted in SQL apart from the Python: every
   `office-holder-on-the-date@1` link is confirmed and joins a dated office
   row to a diary release row, one link a row, and no resolved row is in
   the conflict watch. Beside it, a measurement line, never red: the office
   rows left unresolved by each conflict (several ministers list the
   portfolio; the written questions or the Gazette name another holder; no
   diary release for the month), listed in `pub.office_holder_conflicts`.
"""
from __future__ import annotations

import datetime as dt
import json
import sys

import links
from links import old, rows, rules

SUPPRESSION_DAY = dt.date(2026, 11, 18)


def check_old_copy(oldconn, conn, s: str) -> list:
    """Like with like: the old rows up to the copy's highest old id, and
    those withdrawn, against the copy's; the rows the old estate added
    since the copy was brought level are counted beside, as the next
    build's to copy."""
    out = []
    for table in old.LEDGERS:
        ours, ours_w, top = conn.execute(f"""SELECT count(*), count(*) FILTER (WHERE coalesce(copied->>'withdrawn_at', '') <> ''),
                                                   coalesce(max(split_part(old_id, ':', 2)::bigint), 0)
                                            FROM {s}.old_decisions WHERE source = %s""", (table,)).fetchone()
        theirs, theirs_w, since = oldconn.execute(f"""SELECT count(*) FILTER (WHERE id <= %s), count(*) FILTER (WHERE id <= %s AND withdrawn_at IS NOT NULL),
                                                             count(*) FILTER (WHERE id > %s)
                                                      FROM registers.{table}""", (top, top, top)).fetchone()
        out.append({"check": f"old ledger copied: {table}", "old_database": int(theirs), "copied": int(ours),
                    "withdrawn_old": int(theirs_w), "withdrawn_copied": int(ours_w), "highest_old_id_copied": int(top),
                    "decided_since_the_copy": int(since),
                    "ok": int(theirs) == int(ours) and int(theirs_w) == int(ours_w)})
    return out


def check_addresses(conn, s: str) -> list:
    bad_kind = conn.execute(f"SELECT count(*) FROM {s}.entity_addresses WHERE kind <> 'registered office'").fetchone()[0]
    late = conn.execute(f"""
        SELECT count(*) FROM {s}.links l
        WHERE l.rule = %s AND EXISTS (
            SELECT 1 FROM {s}.entity_addresses a
            WHERE a.address_key = l.evidence->>'shared_address'
              AND (a.started_on >= %s OR substring(a.last_file FROM '[0-9]{{4}}-[0-9]{{2}}') >= %s))""",
        (rules.RULE_ADDRESS, SUPPRESSION_DAY, SUPPRESSION_DAY.strftime("%Y-%m"))).fetchone()[0]
    return [{"check": "every address the rules read is a registered office", "other_kinds": int(bad_kind), "ok": bad_kind == 0},
            {"check": "no confirming address from on or after 18 November 2026", "links_with_a_late_address": int(late), "ok": late == 0}]


def check_published(conn, s: str, pub: str = "pub") -> list:
    out = []
    for view, table in (("links", "links"), ("groups", "groups"), ("decisions", "decisions"), ("entities", "entities")):
        exists = conn.execute("SELECT 1 FROM information_schema.views WHERE table_schema = %s AND table_name = %s", (pub, view)).fetchone()
        if not exists:
            out.append({"check": f"{pub}.{view} published", "ok": False, "note": "view missing"})
            continue
        a = conn.execute(f"SELECT count(*) FROM {pub}.{view}").fetchone()[0]
        b = conn.execute(f"SELECT count(*) FROM {s}.{table}").fetchone()[0]
        out.append({"check": f"{pub}.{view} answers with the table's count", "view": int(a), "table": int(b), "ok": int(a) == int(b)})
    return out


def check_rows_current(conn, s: str) -> list:
    """The rows have read every published view they name, and none has
    grown since: each view's rows, counted again now, equal what the last
    gather read (its catch log: read = written + set aside). A lane that
    loaded rows after the links last ran fails here (card: the links held a
    donor key read before party-returns-5 fixed the row)."""
    out = []
    logged = {v: (int(r), int(w), int(a)) for v, r, w, a in conn.execute(f"SELECT view, read, written, set_aside FROM {s}.rows_catch").fetchall()}
    for register, view, sql in rows.SOURCES:
        now = int(conn.execute(f"SELECT count(*) FROM ({sql}) q").fetchone()[0])
        held = int(conn.execute(f"SELECT count(*) FROM {s}.rows WHERE view = %s AND part_of IS NULL", (view,)).fetchone()[0])
        read, written, aside = logged.get(view, (0, 0, 0))
        out.append({"check": f"{register}.{view}: the rows read the view as it stands", "published_now": now, "read_last": read,
                    "written": written, "set_aside": aside, "held": held,
                    "ok": now == read and held == written and read == written + aside})
    return out


def check_ruling_106(conn, s: str) -> list:
    """Ruling 106's three rules against the tables as they stand."""
    sole_bad = conn.execute(f"""
        SELECT count(*) FROM {s}.links l
        JOIN {s}.rows r ON r.ref IN (l.row_a, l.row_b) AND r.kind = 'organisation'
        WHERE l.rule = %s AND (r.register <> ALL(%s)
              OR (SELECT count(*) FROM {s}.org_names o WHERE o.org_key = r.name_key) <> 1
              OR NOT EXISTS (SELECT 1 FROM {s}.org_names o WHERE o.org_key = r.name_key AND o.entity_ref IN (l.row_a, l.row_b)
                             AND (o.registered_on IS NULL OR o.registered_on <= coalesce(r.ended_on, r.started_on))
                             AND (o.removed_on IS NULL OR o.removed_on >= r.started_on)))""",
                           (rules.RULE_SOLE_COMPANY, list(rules.DONATION_REGISTERS))).fetchone()[0]
    sole_n = conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = %s", (rules.RULE_SOLE_COMPANY,)).fetchone()[0]
    twice = conn.execute(f"""
        WITH c AS (SELECT r.ref, r.name_key, p.party_registered AS party, p.election FROM {s}.rows r JOIN pub.candidates p ON r.ref = 'house:' || p.key
                   WHERE r.view = 'candidates'),
             two AS (SELECT name_key, party FROM c GROUP BY name_key, party, election HAVING count(*) > 1)
        SELECT count(*) FROM {s}.links l JOIN c ON c.ref = l.row_a JOIN two t ON t.name_key = c.name_key AND t.party = c.party
        WHERE l.rule = %s AND l.grade = 'confirmed'""", (rules.RULE_SAME_PARTY,)).fetchone()[0]
    joined = conn.execute(f"""
        SELECT count(*) FROM {s}.links l JOIN {s}.groups a ON a.row_key = l.row_a JOIN {s}.groups b ON b.row_key = l.row_b
        WHERE l.grade = 'related' AND a.group_id = b.group_id""").fetchone()[0]
    adrift = conn.execute(f"""
        SELECT count(*) FROM {s}.links l
        WHERE l.rule = ANY(%s) AND NOT EXISTS (
            SELECT 1 FROM jsonb_array_elements(l.evidence->'shared_rows') x
            JOIN {s}.groups a ON a.row_key = x->>'earlier' JOIN {s}.groups b ON b.row_key = x->>'later'
            JOIN {s}.rows ra ON ra.ref = x->>'earlier' AND ra.entity_ref = l.evidence->>'earlier'
            JOIN {s}.rows rb ON rb.ref = x->>'later' AND rb.entity_ref = l.evidence->>'later'
            WHERE a.group_id = b.group_id)""", ([rules.RULE_SUCCESSOR, rules.RULE_REFILED],)).fetchone()[0]
    related = conn.execute(f"""SELECT count(*), count(*) FILTER (WHERE (rule, relation) NOT IN ((%s, %s), (%s, %s)) OR relation IS NULL)
                               FROM {s}.links WHERE grade = 'related'""",
                           (rules.RULE_SUCCESSOR, rules.RELATION_SUCCEEDED_BY, rules.RULE_REFILED, rules.RELATION_REFILED)).fetchone()
    return [{"check": f"every {rules.RULE_SOLE_COMPANY} link is a donation row and the one company of its name, live in the year",
             "links": int(sole_n), "not_so": int(sole_bad), "ok": sole_bad == 0},
            {"check": f"no {rules.RULE_SAME_PARTY} pair confirms a name that stands twice for the party in one election",
             "confirmed_pairs_of_such_a_name": int(twice), "ok": twice == 0},
            {"check": "no group holds both rows of a related link (a relation is never an identity)", "related": int(related[0]),
             "other_rules_or_relations": int(related[1]), "in_one_group": int(joined), "ok": joined == 0 and related[1] == 0},
            {"check": f"every {rules.RULE_SUCCESSOR} and {rules.RULE_REFILED} relation still has a person in one group on both companies",
             "without_one": int(adrift), "ok": adrift == 0}]


def check_ruling_107(conn, s: str) -> list:
    """Ruling 107 against the tables as they stand: a donation row confirmed to
    a company by name has exactly one company of its name live in its year,
    and it is the linked one. Live as `rules.sole_company` reads it: registered
    by the year's end, not removed before its start, an unknown date not
    counting against."""
    live = ("(o.registered_on IS NULL OR coalesce(r.ended_on, r.started_on) IS NULL OR o.registered_on <= coalesce(r.ended_on, r.started_on)) "
            "AND (o.removed_on IS NULL OR r.started_on IS NULL OR o.removed_on >= r.started_on)")
    row = conn.execute(f"""
        WITH c AS (
            SELECT l.rule, r.ref,
                   (SELECT count(*) FROM {s}.org_names o WHERE o.org_key = r.name_key) AS named,
                   (SELECT count(*) FROM {s}.org_names o WHERE o.org_key = r.name_key AND {live}) AS live,
                   EXISTS (SELECT 1 FROM {s}.org_names o WHERE o.org_key = r.name_key AND o.entity_ref IN (l.row_a, l.row_b) AND {live}) AS linked_live,
                   r.register = ANY(%(reg)s) AS donation
            FROM {s}.links l JOIN {s}.rows r ON r.ref IN (l.row_a, l.row_b) AND r.kind = 'organisation'
            WHERE l.rule = ANY(%(rules)s) AND l.grade = 'confirmed')
        SELECT count(*), count(*) FILTER (WHERE rule = %(one)s),
               count(*) FILTER (WHERE NOT linked_live), count(*) FILTER (WHERE live > 1),
               count(*) FILTER (WHERE NOT donation), count(*) FILTER (WHERE rule = %(one)s AND named < 2),
               count(DISTINCT ref) FILTER (WHERE rule = %(one)s)
        FROM c""", {"reg": list(rules.DONATION_REGISTERS), "rules": [rules.RULE_SOLE_COMPANY, rules.RULE_ONE_LIVE],
                    "one": rules.RULE_ONE_LIVE}).fetchone()
    n, one, not_live, two_live, not_donation, one_of_one, one_rows = (int(x) for x in row)
    return [{"check": f"no donation row confirms by name to a company not live in its year, or where two companies of the name were live "
                      f"({rules.RULE_SOLE_COMPANY}, {rules.RULE_ONE_LIVE})",
             "confirmed": n, "of_which_one_of_several": one, "donation_rows_one_of_several": one_rows,
             "linked_company_not_live": not_live, "more_than_one_live": two_live, "not_a_donation_row": not_donation,
             "one_of_several_with_one_company_of_the_name": one_of_one,
             "ok": not_live == 0 and two_live == 0 and not_donation == 0 and one_of_one == 0}]


def check_ruling_109(conn, s: str) -> list:
    """Ruling 109 against the tables as they stand: a refiled relation's two
    companies carry one name key with no year in brackets, the earlier
    registered was removed, and the later was registered within twelve
    months of that removal, before or after it (SQL's month arithmetic, as
    `rules.within_months` reads it)."""
    row = conn.execute(f"""
        SELECT count(*),
               count(*) FILTER (WHERE e.org_key IS NULL OR t.org_key IS NULL OR e.org_key <> t.org_key OR e.org_key ~ '\\(\\d{{4}}\\)'),
               count(*) FILTER (WHERE e.removed_on IS NULL OR t.registered_on IS NULL
                                  OR t.registered_on < e.removed_on - interval '12 months' OR t.registered_on > e.removed_on + interval '12 months'),
               count(*) FILTER (WHERE e.registered_on > t.registered_on),
               count(*) FILTER (WHERE coalesce((l.evidence->>'shared_people')::int, 0) < 1)
        FROM {s}.links l
        LEFT JOIN {s}.org_names e ON e.entity_ref = l.evidence->>'earlier'
        LEFT JOIN {s}.org_names t ON t.entity_ref = l.evidence->>'later'
        WHERE l.rule = %s""", (rules.RULE_REFILED,)).fetchone()
    n, names, outside, order, nobody = (int(x) for x in row)
    return [{"check": f"every {rules.RULE_REFILED} relation is one name with no year in brackets, the earlier removed and the later "
                      f"registered within twelve months of it, with a person on both",
             "related": n, "names_do_not_fit": names, "outside_twelve_months": outside, "later_registered_first": order,
             "no_shared_person_in_evidence": nobody, "ok": names == 0 and outside == 0 and order == 0 and nobody == 0}]


def check_ruling_114(conn, s: str) -> list:
    """Rulings 114 and 125 against the tables as they stand (SQL apart from `rules.body_on_date`): the @3 links, and any
    @2 link still stored, are each an organisation-named row and the one body of its name live on the row's own date; and
    no NZBN names two bodies of the formation registers (an all-zero NZBN is none, so none is stored), and no body holds two
    charity numbers that share neither an officer nor a name, in turn, under one NZBN (rulings 197, 199)."""
    # The bodies are read for the confirmed links' name keys only (every body of those keys, every row of those bodies): a
    # body's liveness reads its own rows alone (`rules.body_dates_sql`), so this is the whole table's answer, and the window
    # over all two million bodies ran past the check's 300 s on live (28 October 2026).
    row = conn.execute(f"""
        WITH c AS MATERIALIZED (
                   SELECT l.link_id, l.rule, r.ref, CASE WHEN r.ref = l.row_a THEN l.row_b ELSE l.row_a END AS linked, r.name_key,
                          r.started_on AS st, coalesce(r.ended_on, r.started_on) AS en, r.started_on IS NOT NULL AS dated
                   FROM {s}.links l JOIN {s}.rows r ON r.ref IN (l.row_a, l.row_b) AND r.kind = 'organisation'
                   WHERE l.rule = ANY(%(rules)s) AND l.grade = 'confirmed'),
             k AS MATERIALIZED (SELECT DISTINCT b.org_key, b.body FROM {s}.bodies b WHERE b.org_key IN (SELECT name_key FROM c)),
             {rules.body_dates_sql(s)},
             n AS (SELECT c.link_id, k.body,
                          (bd.reg IS NULL OR c.en IS NULL OR bd.reg <= c.en)
                            AND (NOT bd.removed OR (bd.removed_on IS NOT NULL AND (c.st IS NULL OR bd.removed_on >= c.st))) AS live,
                          (bd.reg IS NULL OR c.en IS NULL OR bd.reg <= c.en) AND bd.removed AND bd.removed_on IS NULL AS unknown
                   FROM c JOIN k ON k.org_key = c.name_key JOIN bd ON bd.body = k.body),
             p AS (SELECT c.link_id, c.rule, c.dated, c.linked, count(DISTINCT n.body) AS named,
                          coalesce(bool_or(n.body = c.linked AND n.live), false) AS linked_live,
                          count(*) FILTER (WHERE n.body <> c.linked AND (n.live OR n.unknown)) AS others
                   FROM c LEFT JOIN n ON n.link_id = c.link_id GROUP BY 1, 2, 3, 4)
        SELECT count(*), count(*) FILTER (WHERE rule = ANY(%(one)s)), count(*) FILTER (WHERE NOT dated), count(*) FILTER (WHERE NOT linked_live),
               count(*) FILTER (WHERE others > 0), count(*) FILTER (WHERE rule = ANY(%(sole)s) AND named <> 1),
               count(*) FILTER (WHERE rule = ANY(%(one)s) AND named < 2), count(*) FILTER (WHERE linked NOT LIKE 'companies:%%'),
               (SELECT count(*) FROM {s}.links l WHERE l.rule = ANY(%(rules)s) AND l.grade = 'confirmed') - count(*)
        FROM p""", {"rules": [rules.RULE_SOLE_BODY, rules.RULE_ONE_LIVE_BODY, rules.RULE_SOLE_BODY_DATED, rules.RULE_ONE_LIVE_BODY_DATED],
                    "one": [rules.RULE_ONE_LIVE_BODY, rules.RULE_ONE_LIVE_BODY_DATED],
                    "sole": [rules.RULE_SOLE_BODY, rules.RULE_SOLE_BODY_DATED]}).fetchone()
    n, one, undated, not_live, others, sole_not_one, one_of_one, off_companies, not_a_row = (int(x) for x in row)
    # rulings 197 and 199: an NZBN names one body of the formation registers at most (an all-zero one none); and a body's
    # charities rows are one group, one NZBN joined by a shared officer or agreeing names (`rows.charity_groups`)
    twice = int(conn.execute(f"""
        SELECT count(*) FROM (SELECT nzbn FROM {s}.bodies WHERE coalesce(nzbn, '') <> '' GROUP BY 1
                              HAVING nzbn ~ '^0+$' OR count(DISTINCT body) FILTER (WHERE register <> 'charities') > 1) d""").fetchone()[0])
    from links.rows import charity_groups
    held = {}
    for ref, nzbn, number, name, reg, body in conn.execute(f"""
            SELECT entity_ref, nzbn, number, name, registered_on, body FROM {s}.bodies
            WHERE register = 'charities' AND body IN (SELECT body FROM {s}.bodies WHERE register = 'charities' GROUP BY 1 HAVING count(*) > 1)
            """).fetchall():
        held.setdefault(body, []).append({"entity_ref": ref, "nzbn": nzbn, "number": number, "name": name, "registered_on": reg})
    officers = {}
    numbers = sorted({r["number"] for rs in held.values() for r in rs if r["number"]})
    if numbers:
        for key, full in conn.execute("""SELECT charity_key, lower(full_name) FROM pub.charity_officers
                                         WHERE NOT coalesce(suppressed, false) AND full_name IS NOT NULL
                                           AND split_part(charity_key, '/', -1) = ANY(%s)""", (numbers,)).fetchall():
            officers.setdefault(key.rsplit("/", 1)[-1], set()).add(full)
    two_numbers = sum(1 for rs in held.values() if len(set(charity_groups(rs, officers).values())) > 1)
    return [{"check": f"every {rules.RULE_SOLE_BODY_DATED} and {rules.RULE_ONE_LIVE_BODY_DATED} link (and any @2) is an organisation-named "
                      f"row, dated, and the one body of its name live on the row's own date, on the four registers together",
             "confirmed": n, "of_which_one_of_several": one, "confirmed_off_the_companies_office": off_companies,
             "not_an_organisation_row": not_a_row, "undated_row": undated, "linked_body_not_live_or_not_of_the_name": not_live,
             "another_body_live_or_undated": others, "sole_rule_with_other_than_one_body": sole_not_one,
             "one_live_rule_with_one_body": one_of_one,
             "ok": not_a_row == 0 and undated == 0 and not_live == 0 and others == 0 and sole_not_one == 0 and one_of_one == 0},
            {"check": "a body on two registers is one body: no NZBN names two bodies of the formation registers, and a body's charities "
                      "rows are one NZBN's, joined by a shared officer or agreeing names (rulings 197, 199)",
             "nzbns_on_two_bodies": twice, "bodies_with_two_charity_numbers": two_numbers, "ok": twice == 0 and two_numbers == 0}]


def check_ruling_116(conn, s: str, members: str = "pub.members") -> list:
    """Ruling 116 against the tables as they stand (SQL apart from `rules.member_on_the_day`)."""
    row = conn.execute(f"""
        WITH m AS (SELECT r.ref, r.fl_key, r.full_key, r.has_middle, mm.from_on, coalesce(mm.ended_on, mm.to_by) AS to_on
                   FROM {s}.rows r JOIN {members} mm ON r.ref = 'house:' || mm.key WHERE r.view = 'members'),
             l AS (SELECT link_id, row_a, row_b FROM {s}.links WHERE rule = %(rule)s AND grade = 'confirmed'),
             c AS (SELECT l.link_id, x.ref, x.fl_key, x.full_key, x.has_middle, x.started_on AS day,
                          CASE WHEN x.ref = l.row_a THEN l.row_b ELSE l.row_a END AS linked
                   FROM l JOIN {s}.rows x ON x.ref IN (l.row_a, l.row_b) AND x.view = ANY(%(views)s)),
             p AS (SELECT c.link_id, c.ref,
                          coalesce(bool_or(m.ref = c.linked), false) AS of_the_name,
                          coalesce(bool_or(m.ref = c.linked AND m.from_on <= c.day AND (m.to_on IS NULL OR c.day < m.to_on)), false) AS sat,
                          count(m.ref) FILTER (WHERE m.ref <> c.linked AND m.from_on <= c.day AND (m.to_on IS NULL OR c.day < m.to_on)
                                               AND NOT (m.has_middle AND c.has_middle AND m.full_key <> c.full_key)) AS others
                   FROM c LEFT JOIN m ON m.fl_key = c.fl_key GROUP BY 1, 2)
        SELECT (SELECT count(*) FROM l), count(*), count(*) FILTER (WHERE NOT of_the_name), count(*) FILTER (WHERE NOT sat),
               count(*) FILTER (WHERE others > 0), count(*) - count(DISTINCT ref)
        FROM p""", {"rule": rules.RULE_MEMBER_DAY, "views": list(rows.MEMBER_DAY_VIEWS)}).fetchone()
    n, judged, not_named, not_sat, others, twice = (int(x) for x in row)
    return [{"check": f"every confirmed {rules.RULE_MEMBER_DAY} link is a member view's row and the one member of its name sitting on its day",
             "confirmed": n, "of_a_member_view_row": judged, "not_a_member_of_the_row_s_name": not_named,
             "member_not_sitting_on_the_day": not_sat, "another_member_of_the_name_sitting": others, "rows_confirmed_to_two_members": twice,
             "ok": n == judged and not_named == 0 and not_sat == 0 and others == 0 and twice == 0}]


def check_ruling_196(conn, s: str) -> list:
    """Ruling 196 against the tables as they stand: every `office-holder-on-the-date@1` link joins a dated office row to a
    diary release row, the row resolved once and never also in the conflict watch (a conflict never resolves a row). And
    the watch's counts as a measurement line: it is read, never red."""
    if not conn.execute("SELECT to_regclass(%s)", (f"{s}.holder_conflicts",)).fetchone()[0]:
        return [{"check": "ruling 196's conflict watch", "measurement": True, "note": "the table is made at the next build", "ok": True}]
    row = conn.execute(f"""
        WITH l AS (SELECT link_id, row_a, row_b, grade FROM {s}.links WHERE rule = %s),
             o AS (SELECT l.link_id, l.grade, x.ref, x.started_on, y.view AS other_view
                   FROM l JOIN {s}.rows x ON x.ref IN (l.row_a, l.row_b) AND x.kind = 'office'
                   LEFT JOIN {s}.rows y ON y.ref IN (l.row_a, l.row_b) AND y.ref <> x.ref)
        SELECT (SELECT count(*) FROM l), count(*), count(*) FILTER (WHERE grade <> 'confirmed'),
               count(*) FILTER (WHERE started_on IS NULL), count(*) FILTER (WHERE other_view IS DISTINCT FROM 'minister_diary_releases'),
               count(*) - count(DISTINCT ref),
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM {s}.holder_conflicts c WHERE c.ref = o.ref))
        FROM o""", (rules.RULE_OFFICE_HOLDER,)).fetchone()
    n, office, not_confirmed, undated, not_release, twice, in_conflict = (int(x) for x in row)
    counts = {k: int(v) for k, v in conn.execute(f"""SELECT conflict || coalesce(' (' || other_source || ')', ''), count(DISTINCT ref)
                                                     FROM {s}.holder_conflicts GROUP BY 1 ORDER BY 1""").fetchall()}
    return [{"check": f"every {rules.RULE_OFFICE_HOLDER} link is a dated office row and its holder's diary release, never a row in conflict",
             "links": n, "of_an_office_row": office, "not_confirmed": not_confirmed, "undated_row": undated,
             "other_row_not_a_diary_release": not_release, "rows_resolved_twice": twice, "rows_resolved_in_conflict": in_conflict,
             "ok": n == office and not_confirmed == 0 and undated == 0 and not_release == 0 and twice == 0 and in_conflict == 0},
            {"check": "ruling 196's conflict watch: office rows left unresolved, by conflict (pub.office_holder_conflicts)",
             "measurement": True, "resolved": n, "conflict_rows": counts, "ok": True}]


def check_entities(conn, s: str, pub: str = "pub") -> list:
    """Ruling 123 against the tables as they stand (SQL apart from
    `build.build_entities`): one entity per group and per lone row, no more
    and no fewer, their rows summing to the rows there are."""
    exists = conn.execute("SELECT 1 FROM information_schema.views WHERE table_schema = %s AND table_name = 'entities'", (pub,)).fetchone()
    if not exists:
        return [{"check": f"{pub}.entities is the groups plus the lone rows", "ok": False, "note": "view missing"}]
    row = conn.execute(f"""
        WITH g AS (SELECT group_id, count(*) AS n FROM {s}.groups GROUP BY group_id),
             alone AS (SELECT r.ref, r.part_of FROM {s}.rows r WHERE NOT EXISTS (SELECT 1 FROM {s}.groups x WHERE x.row_key = r.ref)
                                                       AND NOT (r.view = ANY(%(model_views)s))),
             lone AS (SELECT ref FROM alone WHERE part_of IS NULL),
             e AS (SELECT entity_id, kind, display_name, rows FROM {pub}.entities)
        SELECT (SELECT count(*) FROM e), (SELECT count(*) FROM g), (SELECT count(*) FROM lone),
               (SELECT count(*) FROM g WHERE NOT EXISTS (SELECT 1 FROM e WHERE e.entity_id = g.group_id)),
               (SELECT count(*) FROM lone WHERE NOT EXISTS (SELECT 1 FROM e WHERE e.entity_id = lone.ref)),
               (SELECT count(*) FROM e WHERE NOT EXISTS (SELECT 1 FROM g WHERE g.group_id = e.entity_id)
                                        AND NOT EXISTS (SELECT 1 FROM lone WHERE lone.ref = e.entity_id)),
               (SELECT coalesce(sum(rows), 0) FROM e), (SELECT coalesce(sum(n), 0) FROM g),
               (SELECT count(*) FROM e WHERE kind NOT IN ('person', 'organisation', 'estate', 'office')),
               (SELECT count(*) FROM e WHERE btrim(display_name) = ''),
               (SELECT count(*) FROM alone WHERE part_of IS NOT NULL)""", {"model_views": sorted(rows.MODEL_VIEWS)}).fetchone()
    n, groups, lone, groups_missing, lone_missing, neither, rows_sum, grouped_rows, other_kinds, blank, parts = (int(x) for x in row)
    return [{"check": f"{pub}.entities is the groups plus the lone rows, one row each (ruling 123)",
             "entities": n, "groups": groups, "lone_rows": lone, "groups_without_an_entity": groups_missing,
             "lone_rows_without_an_entity": lone_missing, "entities_that_are_neither": neither,
             "rows_counted": rows_sum, "rows_grouped_plus_lone": grouped_rows + lone + parts, "coupled_parts_in_a_donation": parts,
             "kinds_outside_the_three": other_kinds, "blank_display_names": blank,
             "ok": n == groups + lone and groups_missing == 0 and lone_missing == 0 and neither == 0
                   and rows_sum == grouped_rows + lone + parts and other_kinds == 0 and blank == 0}]


def check_model_tier(conn, s: str) -> list:
    """A name a text reader's model read (links.rows.MODEL_VIEWS) is its own tier (1 November 2026): no confirmed link
    touches one and no group holds one."""
    row = conn.execute(f"""
        SELECT (SELECT count(*) FROM {s}.links l WHERE l.grade = 'confirmed'
                  AND EXISTS (SELECT 1 FROM {s}.rows r WHERE r.ref IN (l.row_a, l.row_b) AND r.view = ANY(%(mv)s))),
               (SELECT count(*) FROM {s}.groups g JOIN {s}.rows r ON r.ref = g.row_key WHERE r.view = ANY(%(mv)s))""",
                       {"mv": sorted(rows.MODEL_VIEWS)}).fetchone()
    confirmed, grouped = int(row[0]), int(row[1])
    return [{"check": "a model's name is near only: no confirmed link touches one, no group holds one",
             "confirmed_links_touching_a_model_row": confirmed, "model_rows_in_a_group": grouped,
             "ok": confirmed == 0 and grouped == 0}]


def check_reasons_and_different(conn, s: str) -> list:
    """25 November 2026: every near link says why it is near (695,739 did not, the full-name pairs a model-read row kept
    in two components); and no pair is both a link and a pair `links.different` says are two people."""
    row = conn.execute(f"""
        SELECT (SELECT count(*) FROM {s}.links WHERE grade = 'near' AND reason IS NULL),
               (SELECT count(*) FROM {s}.different d JOIN {s}.links l ON l.row_a = d.row_a AND l.row_b = d.row_b
                 WHERE l.rule = 'name-only@1'),
               (SELECT count(*) FROM {s}.different)""").fetchone()
    silent, both, apart = (int(x) for x in row)
    return [{"check": "every near link carries a reason", "near_without_a_reason": silent, "ok": silent == 0},
            {"check": "a pair whose middle names differ is not drawn as a name-only link", "different": apart,
             "also_a_name_only_link": both, "ok": both == 0}]


def check_numbers(conn, s: str) -> list:
    """3 November 2026, counted in SQL apart from the build: every `official-number@1` link a printed number made (its
    evidence names the view) joins a row that prints the number (`row_numbers`) to a body that holds it on `bodies`
    (an NZBN on any register, a company number on the companies register, a charity number on the charities register);
    no number names two bodies; and no row a number confirms to one body is confirmed by its name to another."""
    kind = """CASE l.evidence->>'number' WHEN 'NZBN' THEN 'nzbn' WHEN 'company number' THEN 'company_number' ELSE 'charity_number' END"""
    conn.execute(f"""
        CREATE TEMP TABLE IF NOT EXISTS check_numbered ON COMMIT DROP AS
        SELECT l.link_id, n.ref, l.row_b AS body, n.kind, n.value, l.grade FROM {s}.links l
        JOIN {s}.row_numbers n ON n.ref = l.row_a AND n.value = l.evidence->>'value' AND n.kind = {kind}
        WHERE l.rule = %(number)s AND l.evidence ? 'view'
        UNION ALL
        SELECT l.link_id, n.ref, l.row_a, n.kind, n.value, l.grade FROM {s}.links l
        JOIN {s}.row_numbers n ON n.ref = l.row_b AND n.value = l.evidence->>'value' AND n.kind = {kind}
        WHERE l.rule = %(number)s AND l.evidence ? 'view'""", {"number": rules.RULE_NUMBER})
    row = conn.execute(f"""
        SELECT (SELECT count(*) FROM {s}.links WHERE rule = %(number)s AND evidence ? 'view'),
               (SELECT count(DISTINCT link_id) FROM check_numbered m WHERE EXISTS (
                    SELECT 1 FROM {s}.bodies b WHERE b.body = m.body AND (
                        (m.kind = 'nzbn' AND b.nzbn = m.value)
                        OR (m.kind = 'company_number' AND b.register = 'companies' AND b.kind = 'companies' AND b.number = m.value)
                        OR (m.kind = 'charity_number' AND b.register = 'charities' AND b.number = m.value)))),
               (SELECT count(*) FROM (SELECT kind, value FROM check_numbered GROUP BY 1, 2 HAVING count(DISTINCT body) > 1) x)""",
                       {"number": rules.RULE_NUMBER}).fetchone()
    made, held, two = int(row[0]), int(row[1]), int(row[2])
    names = [rules.RULE_SOLE_BODY_DATED, rules.RULE_ONE_LIVE_BODY_DATED]
    both = conn.execute(f"""
        WITH num AS (SELECT DISTINCT ref, body FROM check_numbered WHERE grade = 'confirmed'),
             named AS (SELECT l.row_a AS ref, l.row_b AS body FROM {s}.links l JOIN (SELECT DISTINCT ref FROM num) r ON r.ref = l.row_a
                       WHERE l.grade = 'confirmed' AND l.rule = ANY(%(names)s)
                       UNION ALL
                       SELECT l.row_b, l.row_a FROM {s}.links l JOIN (SELECT DISTINCT ref FROM num) r ON r.ref = l.row_b
                       WHERE l.grade = 'confirmed' AND l.rule = ANY(%(names)s))
        SELECT count(*) FROM named WHERE NOT EXISTS (SELECT 1 FROM num WHERE num.ref = named.ref AND num.body = named.body)""",
                        {"names": names}).fetchone()[0]
    conn.commit()
    return [{"check": "every printed number's link joins a row printing it to the one body holding it",
             "links": made, "to_a_body_holding_the_number": held, "numbers_naming_two_bodies": two, "ok": made == held and two == 0},
            {"check": "no row a number confirms to one body is confirmed by its name to another",
             "name_links_to_another_body": int(both), "ok": int(both) == 0}]


def check_views(conn) -> list:
    """3 November 2026: every published view that names a person or a body (a name, NZBN, company number or charity number
    column) is read by the rows or excluded with a reason (links.opportunities.EXCLUDED)."""
    from links import opportunities
    bad = opportunities.view_problems(opportunities.catalog(conn))
    return [{"check": "every published view naming a person or a body is read, or excluded with a reason",
             "problems": bad, "ok": not bad}]


#: the keys a private-value link's evidence may carry (links.rules.judge_*): a level, a side, whether a name was shared, how
#: the tie was made, a count; never the value, which is in `<schema>_private.identifier_links`
IDENTIFIER_EVIDENCE = {"level", "side", "name_shared", "tie", "companies_at_address", "contact", "names_agree"}


def check_identifier_links(conn, s: str) -> list:
    """Ruling 142 (4 November 2026), counted apart from the build: every link of the five private-value rules has its
    private record (`identifier_links`, the same pair, rule and grade), and none carries in its evidence a key outside
    IDENTIFIER_EVIDENCE (so no address, email or phone is in links.links, which the session login reads)."""
    from links import identifiers
    p = identifiers.private_of(s)
    rule_ids = [rules.RULE_ADDRESS_TITLE, rules.RULE_ADDRESS_JUDGMENT, rules.RULE_ADDRESS_INSOLVENCY,
                rules.RULE_ADDRESS_OFFICE, rules.RULE_SHARED_CONTACT]
    if conn.execute("SELECT to_regclass(%s) IS NULL", (f"{p}.identifier_links",)).fetchone()[0]:
        made = conn.execute(f"SELECT count(*) FROM {s}.links WHERE rule = ANY(%s)", (rule_ids,)).fetchone()[0]
        return [{"check": "every private-value link has its private record", "links": int(made), "ok": made == 0}]
    made, bare, other = conn.execute(f"""
        SELECT count(*),
               count(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM {p}.identifier_links i WHERE i.row_a = l.row_a
                                                  AND i.row_b = l.row_b AND i.rule = l.rule)),
               count(*) FILTER (WHERE EXISTS (SELECT 1 FROM jsonb_object_keys(l.evidence) k WHERE k <> ALL(%s)))
        FROM {s}.links l WHERE l.rule = ANY(%s)""", (sorted(IDENTIFIER_EVIDENCE), rule_ids)).fetchone()
    return [{"check": "every private-value link has its private record, and no value in its evidence",
             "links": int(made), "without_record": int(bare), "evidence_outside_the_keys": int(other),
             "ok": bare == 0 and other == 0}]


def run(conn, s: str, oldconn=None, pub: str = "pub") -> list:
    out = []
    if oldconn is not None:
        out += check_old_copy(oldconn, conn, s)
    out += check_addresses(conn, s)
    out += check_published(conn, s, pub)
    out += check_rows_current(conn, s)
    out += check_ruling_106(conn, s)
    out += check_ruling_107(conn, s)
    out += check_ruling_109(conn, s)
    out += check_ruling_114(conn, s)
    out += check_ruling_116(conn, s)
    out += check_ruling_196(conn, s)
    out += check_entities(conn, s, pub)
    out += check_model_tier(conn, s)
    out += check_reasons_and_different(conn, s)
    out += check_numbers(conn, s)
    out += check_identifier_links(conn, s)
    if pub == "pub":
        out += check_views(conn)
    return out


def main(argv=None) -> int:
    from support import db
    argv = sys.argv[1:] if argv is None else argv
    s = argv[argv.index("--schema") + 1] if "--schema" in argv else links.SCHEMA
    pub = argv[argv.index("--pub") + 1] if "--pub" in argv else "pub"
    with db.connect(db.OWNER_KEY, "querynz_v4") as conn, db.connect(db.OLD_READ_KEY, old.OLD_DB) as oldconn:
        conn.execute("SET statement_timeout = '300s'")
        results = run(conn, s, oldconn, pub)
    print(json.dumps(results, indent=1))
    return 0 if all(r["ok"] for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
