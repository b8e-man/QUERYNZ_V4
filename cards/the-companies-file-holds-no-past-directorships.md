# The companies file holds no past directorships, so no director history can clear
kind: finding
state: open
use-case: 3 banking director history; also 5, 7, 12, 13
session: banking-1
opened: 2026-10-20

The published companies view is a snapshot of current roles. Measured on
querynz_v4, 2026-10-20: none of 1,185,805 rows in `pub.directors` carries an
`ended_on`; 9,056 have left the latest file since July 2026 and carry no
end; the 1,066,680 removed companies keep 4,888 director rows and 6,300
holder rows between them (`first_file` runs only from `companies-2026-07`).
So "every company the person has touched, and how each ended" (use case 3)
sees only the companies the person sits on now: a company they left, or
that was struck off with them on it, is invisible, and so is every
liquidation that followed. The banking template fires on what it sees and
blocks every clear over the person's companies (`HISTORY = False` in
`products/templates/03-banking/rules.py`, flag `past-roles`). For the
companies lane: the change history (16 tables, kept since 16 August 2026,
step 5.3) and the business-number interface (step 5.5) are the two routes
plan names; the old estate's bulk history tables and its "was director of"
claims may hold more, to be measured before relying on them. When a view
publishes past roles with their end dates, set `HISTORY = True` there (a
fix in the template's folder) and its tests already cover the clears.

3 December 2026 (companies plan): the route is the interface's answers (`pub.company_lookup_roles`, ended roles with
the register's dates). Measured: 82,604 companies answered, 130,354 ended roles; 17,952 of 756,196 registered
companies (2.4%). The backfill makes about 10,000 calls a day: registered companies about 15 February 2027, every
removed company about 28 May 2027 (tier 4, removed before 2019, added in this branch). The old estate's history
tables add nothing older (two loads, July and August 2026). The board's companies light now counts this
(`pub.company_history_coverage`, orange until done) and `check.history_failed` fails if the backfill stalls. The
template should judge past roles per company (answered or not) rather than one switch (plan tranche I).

9 December 2026 (Arthur: "let's add a banned-directors & past-officers nzbn check to the report generation and store
the results of the search. that way we dont have to worry about them no longer being held"; then "can we card this and
use the gazette for now?"). Carded here rather than as a new card. Two parts, neither built:

1. **Past officers at report time.** When the legal report (use case 2, with 3 folded in) runs on a company, it asks
   `pub.request_company_check` for that company and for its directors' other companies, so the monitor lane
   (`registers/companies/monitor.py`, ledger `companies.calls`, never wiped) answers them ahead of the backfill and
   keeps every answer. The past-roles check then judges per company, answered or not. Open question for Arthur:
   answered overnight (the lane's 22:00-01:00 window, today's rule) or within minutes, a few calls 5 s apart.
2. **Banned directors at report time.** One name search per director and shareholder in the report through the
   Companies Office's Disqualified Director Search API (`api.business.govt.nz/gateway/...`, a name search, at least two
   characters, bankrupts excluded), each answer landed verbatim by hash and never deleted, so a ban stays on record
   after the register drops it at its end. Needs: Arthur subscribes our key to the API on
   portal.api.business.govt.nz (the portal shows our sessions a challenge; support may ask what it is for); a
   one-page legal position for the source (hard limit 9); a small ledger table in the companies lane; the
   `prohibition` rule reads it beside `pub.gazette_prohibitions`.

Meanwhile the `prohibition` check reads the Gazette's director prohibition notices only (545 since 2001, newest
25 November 2026, 138 in force), and Panoptic's blind spots say so.

