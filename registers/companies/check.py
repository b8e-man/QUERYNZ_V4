"""The lane's check against the world outside it (contract: the lane).

The Companies Office publishes its own counts of the register
(https://www.companiesoffice.govt.nz/insights-and-articles/latest-company-statistics/,
"Last updated 5 October 2026", read 20 October 2026; the monthly series is
its file `monthly-company-statistics-since-2001.csv` on that page). Two kinds
are pinned below, as printed:

  QUARTERS   "There were N registered companies at <quarter end>"
  MONTHS     each calendar month's company incorporations and removals

Against them, the lane's own company rows (the five company types, register
`companies`), from the dates each row files:

  live on a day    registered on or before it, and not removed by it; from
                   30 September 2026 on, an overseas company (ASIC,
                   NON_ASIC) is not counted, as the Office no longer counts
                   it (OVERSEAS_OUT_FROM)
  incorporated     registered in the month
  removed          removed in the month

Only days and months before the file's cut are compared (the cut is the
latest registration date the latest file holds). The check fails when the
last quarter end before the cut differs by more than LIVE_TOLERANCE, or a
month's incorporations by more than MONTH_TOLERANCE, or its removals by more
than REMOVAL_TOLERANCE. Earlier quarter ends are reported, never failed: a
company restored to the register files no removal date, so the live count
drifts above the Office's as the day goes back (0.02% at 30 June 2026,
0.27% at 30 September 2021).

The figures were read through a session's web reader, not the fetch gate:
no legal position yet covers companiesoffice.govt.nz (card
`the-companies-office-statistics-file-has-no-legal-position`). The old
estate's rows reproduce every month's incorporations to within one, which
is how the reading of the figures was checked.

    figures(live, months, cut)   the comparison, from the lane's counts
    failed(f)                    the reasons the check fails, empty when it passes
    python -m registers.companies.check [--schema companies | scratch_<session>] [--database querynz_v4]

The monitor (plan 5.5; monitor.py) is checked beside it, from its own
tables (`monitor_failed`): every change cites an answer the ledger shows
landed (HTTP 200, the document in the store's table); every request older
than the monitor's ANSWER_WITHIN is answered by a landed call or set aside
with its reason; no New Zealand day holds more calls than DAILY_LIMIT (the
interface states no limit; the limit is ours, docs/status/companies.md).

The latest monthly package is checked against itself (`package_failed`): each CSV's own line count, pinned below,
against the rows in the latest file plus the catch log's lines for it, and the rows October lists and November does
not against the difference of the two zips' keys, worked out apart from the load (1 December 2026).

Two regressions are checked beside them (3 December 2026, docs/research/companies-plan-2026-12-03.md): every holding
of the latest package carries its allocation and is dated as filed, no allocation on two rows (`holdings_failed`); and
the past-roles backfill is moving while its queue holds work, with how many registered companies are answered and the
day the queue ends at the last week's pace (`history_failed`).

Read-only.
"""
import datetime as dt
import os
import sys

SOURCE = "https://www.companiesoffice.govt.nz/insights-and-articles/latest-company-statistics/"
LIVE_TOLERANCE = 0.001
MONTH_TOLERANCE = 0.005
REMOVAL_TOLERANCE = 0.02

QUARTERS = {
    "2021-09-30": 691500, "2021-12-31": 698163, "2022-03-31": 698546, "2022-06-30": 705936,
    "2022-09-30": 710364, "2022-12-31": 711599, "2023-03-31": 716503, "2023-06-30": 724244,
    "2023-09-30": 722997, "2023-12-31": 726359, "2024-03-31": 726727, "2024-06-30": 731314,
    "2024-09-30": 734808, "2024-12-31": 733219, "2025-03-31": 738687, "2025-06-30": 745169,
    "2025-09-30": 744728, "2025-12-31": 744378, "2026-03-31": 749895, "2026-06-30": 756821,
    "2026-09-30": 752292,
}
#: (year, month): (incorporations, removals)
MONTHS = {
    (2025, 4): (5309, 1223), (2025, 5): (5605, 3849), (2025, 6): (5045, 4433), (2025, 7): (5585, 1787),
    (2025, 8): (5167, 11635), (2025, 9): (5358, 3240), (2025, 10): (5251, 2343), (2025, 11): (4809, 4732),
    (2025, 12): (4106, 7559), (2026, 1): (4461, 4201), (2026, 2): (5139, 4709), (2026, 3): (6213, 1528),
    (2026, 4): (5325, 1497), (2026, 5): (5501, 3525), (2026, 6): (5527, 4529), (2026, 7): (5517, 3285),
    (2026, 8): (5047, 10523), (2026, 9): (5068, 3983),
}

#: package -> its sha256, its CSVs' own records by the part that reads them (two trading names hold a line break), and the rows the package before it
#: lists that it does not. Pinned from the zips (1 December 2026). `package`: the files that give no published row.
#: The shareholders' figure is re-measured under read 4's keys (3 December 2026), from the two zips apart from the load:
#: each CSV line keyed by company, holder, shares and status, and a second or later equal line by its place in the
#: allocations' order (/2, /3); October's keys not in November's: 15,434. The 1 December figure, 15,196, counted the
#: same comparison with equal lines folded into one key (as read 3 kept them); the 238 between are the extra lines of
#: folded holdings that left whole (191) and the lines lost from equal holdings that shrank (47)
PACKAGE_LINES = {
    "companies-2026-11": {
        "sha256": "13cc88308baaa52a0ece589710fe797545a09f2400bb0782a053c8ccf4ed0af2", "before": "companies-2026-10",
        "entities": 1836011 + 60412 + 35821 + 2926 + 515, "directors": 1171970, "shareholders": 1576400,
        "addresses": 756201 + 60412 + 35821 + 515, "insolvencies": 109947, "villages": 515,
        "package": 232426 + 3718 + 336829 + 351260 + 253998 + 312386 + 65983 + 676128 + 756200 + 996,
        "vanished": {"entities": 2, "directors": 8884, "shareholders": 15434, "addresses": 11912, "insolvencies": 21}},
}
_PART_TABLE = {"entities": "entities", "directors": "directors", "shareholders": "shareholders",
               "addresses": "registered_offices", "insolvencies": "insolvencies", "villages": "villages"}

#: from this quarter end on, the Companies Office's live count leaves out the overseas companies (ASIC, NON_ASIC), and so
#: does the lane's (Arthur, 2 November 2026: "alright do it"). The evidence, the October package's build: on 30 June 2026
#: the lane counted 756,821's figure within 0.02% with them in; on 30 September 2026 it counted 755,021 against 752,292
#: (+0.36%) with them in, and 752,307 (+0.002%) with the 2,714 live overseas companies out. Earlier quarters keep them
OVERSEAS_OUT_FROM = "2026-09-30"
OVERSEAS_TYPES = ("ASIC", "NON_ASIC")

_MONTHS_SQL = """
SELECT 'i', extract(year FROM registered_on)::int, extract(month FROM registered_on)::int, count(*)
  FROM {t} WHERE register = 'companies' AND registered_on >= %(since)s GROUP BY 2, 3
UNION ALL
SELECT 'r', extract(year FROM removed_on)::int, extract(month FROM removed_on)::int, count(*)
  FROM {t} WHERE register = 'companies' AND removed_on >= %(since)s GROUP BY 2, 3
"""


def _off(got: int, want: int) -> float:
    return abs(got - want) / want if want else float(got != 0)


def figures(live: dict, months: dict, cut: str) -> dict:
    """live: {quarter end: the lane's live count}; months: {(y, m): (incorporated, removed)};
    cut: the latest registration date in the latest file."""
    cut_d = dt.date.fromisoformat(cut)
    qs = [(d, live.get(d), want) for d, want in sorted(QUARTERS.items()) if dt.date.fromisoformat(d) <= cut_d]
    ms = []
    for (y, m), (inc, rem) in sorted(MONTHS.items()):
        if (y, m) < (cut_d.year, cut_d.month):
            got = months.get((y, m), (0, 0))
            ms.append(((y, m), got, (inc, rem)))
    return {"cut": cut, "quarters": qs, "months": ms}


def failed(f: dict) -> list:
    why = []
    if not f["quarters"]:
        why.append("no quarter end the Companies Office printed falls before the file's cut")
    else:
        d, got, want = f["quarters"][-1]
        if got is None or _off(got, want) > LIVE_TOLERANCE:
            why.append(f"live on {d}: the lane has {got}, the Companies Office {want:,}")
    if not f["months"]:
        why.append("no month the Companies Office printed falls before the file's cut")
    for (y, m), (inc, rem), (winc, wrem) in f["months"]:
        if _off(inc, winc) > MONTH_TOLERANCE:
            why.append(f"{y}-{m:02d}: {inc:,} incorporated in the lane, {winc:,} by the Companies Office")
        if _off(rem, wrem) > REMOVAL_TOLERANCE:
            why.append(f"{y}-{m:02d}: {rem:,} removed in the lane, {wrem:,} by the Companies Office")
    return why


def _overseas_out(quarter: str) -> str:
    """The live count's extra condition for a quarter end: the overseas companies out from OVERSEAS_OUT_FROM on."""
    if quarter < OVERSEAS_OUT_FROM:
        return ""
    return " AND coalesce(entity_type, '') NOT IN (" + ", ".join(f"'{t}'" for t in OVERSEAS_TYPES) + ")"


def measure(conn, t: str) -> dict:
    """The lane's counts from its entities table `t`: one query each, inside the database."""
    live = ", ".join(f"count(*) FILTER (WHERE register = 'companies' AND registered_on <= DATE '{d}' AND "
                     f"(removed_on IS NULL OR removed_on > DATE '{d}'){_overseas_out(d)})" for d in QUARTERS)
    row = conn.execute(f"SELECT (SELECT max(registered_on) FROM {t} WHERE register = 'companies' AND in_latest), "
                       f"{live} FROM {t}").fetchone()
    since = dt.date(*min(MONTHS), 1)
    months = {}
    for kind, y, m, n in conn.execute(_MONTHS_SQL.format(t=t), {"since": since}).fetchall():
        inc, rem = months.get((y, m), (0, 0))
        months[(y, m)] = (n, rem) if kind == "i" else (inc, n)
    return figures(dict(zip(QUARTERS, row[1:])), months, row[0].isoformat() if row[0] else "1900-01-01")


def in_store(sha: str) -> bool:
    """The answer's bytes are in the document store (the store's own path; its tables are support's)."""
    from support.docstore.landing import path_for
    return os.path.exists(path_for(sha))


def monitor_failed(conn, t, now=None) -> list:
    """The monitor's three checks. `t(name)` is a table's full name."""
    from registers.companies import monitor as M
    now = now or M.now_nz()
    why = []
    n = conn.execute(f"SELECT count(*) FROM {t('changes')} ch WHERE NOT EXISTS (SELECT 1 FROM {t('calls')} c "
                     f"WHERE c.id = ch.call_id AND c.status = 200 AND c.document = ch.document)").fetchone()[0]
    n += sum(1 for (sha,) in conn.execute(f"SELECT DISTINCT document FROM {t('changes')}") if not in_store(sha))
    if n:
        why.append(f"{n} change(s) cite no answer the ledger shows landed")
    n = conn.execute(f"SELECT count(*) FROM {t('requests')} r WHERE (r.state = 'waiting' AND r.asked_at < %s) "
                     f"OR (r.state = 'answered' AND NOT EXISTS (SELECT 1 FROM {t('calls')} c WHERE c.id = r.call_id "
                     f"AND c.status = 200 AND c.document IS NOT NULL)) "
                     f"OR (r.state = 'set_aside' AND coalesce(btrim(r.reason), '') = '')",
                     (now - M.ANSWER_WITHIN,)).fetchone()[0]
    if n:
        why.append(f"{n} request(s) neither answered by a landed call nor set aside with a reason within "
                   f"{int(M.ANSWER_WITHIN.total_seconds() // 3600)} hours")
    for day, calls in conn.execute(f"SELECT day, count(*) FROM {t('calls')} WHERE why <> %s GROUP BY day "
                                   f"HAVING count(*) > %s ORDER BY day", (M.HISTORY_WHY, M.DAILY_LIMIT)).fetchall():
        why.append(f"{day}: {calls} calls to the interface, over the day's limit of {M.DAILY_LIMIT}")
    for day, calls in conn.execute(f"SELECT day, count(*) FROM {t('calls')} WHERE why = %s GROUP BY day "
                                   f"HAVING count(*) > %s ORDER BY day", (M.HISTORY_WHY, M.HISTORY_DAILY_LIMIT)).fetchall():
        why.append(f"{day}: {calls} history calls to the interface, over the backfill's day's limit of {M.HISTORY_DAILY_LIMIT}")
    return why


def package_failed(conn, t) -> tuple:
    """(lines to print, reasons it fails): the latest package's own line counts. `t(name)` is a table's full name.
    October's build logged no repeats of its offices, so it is not counted this way."""
    latest = conn.execute(f"SELECT max(last_file) FROM {t('entities')}").fetchone()[0]
    out, why = [], []
    if latest is None or latest <= "companies-2026-10":
        return [f"The latest package is {latest}: no line counts to compare."], why
    want = PACKAGE_LINES.get(latest)
    if want is None:
        return out, [f"{latest} has no pinned line counts (PACKAGE_LINES)"]
    out.append(f"{latest}, each file's lines against the rows and the catch log:")
    for part, tab in [*_PART_TABLE.items(), ("package", None)]:
        rows = 0
        if tab:
            cond = "last_file = %s" if part == "villages" else "in_latest AND last_file = %s"
            rows = conn.execute(f"SELECT count(*) FROM {t(tab)} WHERE {cond}", (latest,)).fetchone()[0]
        aside = conn.execute(f"SELECT coalesce(sum(count), 0) FROM {t('set_aside')} WHERE stage = %s AND "
                             f"starts_with(item, %s) AND reason NOT LIKE '%%is not a real day%%'",
                             (part, want["sha256"] + "/")).fetchone()[0]
        out.append(f"  {part}: {want[part]:,} lines, {rows:,} rows, {aside:,} set aside")
        if rows + aside != want[part]:
            why.append(f"{latest} {part}: {want[part]:,} lines, {rows + aside:,} accounted for")
    for part, n in want["vanished"].items():
        got = conn.execute(f"SELECT count(*) FROM {t(_PART_TABLE[part])} WHERE last_file = %s AND NOT in_latest",
                           (want["before"],)).fetchone()[0]
        out.append(f"  {part}: {got:,} in {want['before']} and not in {latest} ({n:,} by the zips)")
        if got != n:
            why.append(f"{part}: {got:,} rows left after {want['before']}, {n:,} by the zips")
    return out, why


#: the backfill of past roles (monitor.run_history) has stalled when no history call is made in this long while the queue
#: holds an entity not yet answered (3 December 2026: the regression a light must show)
HISTORY_STALL = dt.timedelta(hours=48)
LIVE_COMPANY = ("register = 'companies' AND in_latest AND status <> 'Removed' "
                "AND entity_type IN ('LTD', 'UNLTD', 'COOP', 'ASIC', 'NON_ASIC')")


def holdings_failed(conn, t) -> tuple:
    """(lines, reasons it fails): every holding a package line gave carries the package's own allocation (parcel and
    assignment), no allocation is two rows, and the file's day the holding was filed is read (3 December 2026: the
    shareholders view had none of them, cards the-shareholders-view-carries-no-parcel-or-issued-shares and
    pub-shareholders-publishes-no-filing-date-…). A file before the first package is not counted."""
    schema, name = t("shareholders").split(".")
    if not conn.execute("SELECT count(*) FROM information_schema.columns WHERE table_schema = %s AND table_name = %s "
                        "AND column_name = 'parcel'", (schema, name)).fetchone()[0]:
        return [], [f"{t('shareholders')} has no allocation column: it was loaded before read 4 (the load is owed)"]
    latest = conn.execute(f"SELECT max(last_file) FROM {t('shareholders')}").fetchone()[0]
    if latest is None or latest < "companies-2026-10":
        return [f"Holdings: the latest file is {latest}, before any package: no allocation to count."], []
    n, parcel, dated, other = conn.execute(
        f"SELECT count(*), count(*) FILTER (WHERE parcel IS NOT NULL AND assignment IS NOT NULL), "
        f"count(*) FILTER (WHERE started_on IS NOT NULL), count(*) FILTER (WHERE shareholder_type = 'other') "
        f"FROM {t('shareholders')} WHERE in_latest AND last_file = %s", (latest,)).fetchone()
    twice = conn.execute(f"SELECT count(*) FROM (SELECT 1 FROM {t('shareholders')} WHERE in_latest AND last_file = %s "
                         f"AND parcel IS NOT NULL GROUP BY entity_key, parcel, assignment HAVING count(*) > 1) x",
                         (latest,)).fetchone()[0]
    out = [f"Holdings in {latest}: {n:,}; with their allocation {parcel:,}; dated as filed {dated:,}; "
           f"a body not a New Zealand company ('other') {other:,}; an allocation on two rows {twice:,}"]
    why = []
    if parcel != n:
        why.append(f"{n - parcel:,} holding(s) of {latest} carry no allocation (parcel and assignment)")
    if twice:
        why.append(f"{twice:,} allocation(s) of {latest} are more than one row")
    if n and dated < n * 0.999:
        why.append(f"only {dated:,} of {n:,} holdings of {latest} carry the day they were filed")
    return out, why


def history_failed(conn, t, now=None) -> tuple:
    """(lines, reasons it fails): how many registered companies have their past roles from the register's interface (one
    answer each), the backfill's pace over the last seven days and the day it would end at that pace; it fails when the
    backfill has made no call for HISTORY_STALL while its queue holds an entity not yet answered. Skipped where the
    monitor's tables are not in the schema (a staging build)."""
    from registers.companies import monitor as M
    if conn.execute("SELECT to_regclass(%s) IS NULL OR to_regclass(%s) IS NULL",
                    (t("history_wanted"), t("calls"))).fetchone()[0]:
        return [], []
    now = now or M.now_nz()
    held, live = conn.execute(
        f"SELECT count(*) FILTER (WHERE EXISTS (SELECT 1 FROM {t('calls')} c WHERE c.nzbn = e.nzbn AND c.status = 200)), "
        f"count(*) FROM {t('entities')} e WHERE {LIVE_COMPANY}").fetchone()
    waiting = conn.execute(f"SELECT count(*) FROM {t('history_wanted')} w WHERE NOT EXISTS (SELECT 1 FROM {t('calls')} c "
                           f"WHERE c.nzbn = w.nzbn AND c.status = 200)").fetchone()[0]
    week, last = conn.execute(f"SELECT count(*) FILTER (WHERE at > %s), max(at) FROM {t('calls')} WHERE why = %s",
                              (now - dt.timedelta(days=7), M.HISTORY_WHY)).fetchone()
    if conn.execute("SELECT to_regclass(%s) IS NOT NULL", (t("filings_calls"),)).fetchone()[0]:
        # the same run asks the liquidated companies' filing lists first (filings.py): a call there is progress too
        flast = conn.execute(f"SELECT max(at) FROM {t('filings_calls')}").fetchone()[0]
        last = max(x for x in (last, flast) if x is not None) if (last or flast) else None
    out = [f"Past roles: {held:,} of {live:,} registered companies answered by the register's interface "
           f"({100 * held / live if live else 0:.1f}%); {waiting:,} queued entities not yet answered"]
    if week and waiting:
        days = waiting / (week / 7)
        out.append(f"  at the last seven days' {week / 7:,.0f} calls a day the queue ends about "
                   f"{(now + dt.timedelta(days=days)).date().isoformat()} ({days:,.0f} days)")
    why = []
    if waiting and (last is None or now - last > HISTORY_STALL):
        why.append(f"the past-roles backfill has made no call since {last} with {waiting:,} entities waiting")
    return out, why


def report(f: dict) -> list:
    out = [f"The latest file's cut: {f['cut']}. Live companies on a quarter end, the lane against the Companies Office:"]
    for d, got, want in f["quarters"]:
        out.append(f"  {d}: {got:,} against {want:,} ({100 * (got - want) / want:+.2f}%)")
    out.append("Each month, incorporated and removed, the lane against the Companies Office:")
    for (y, m), (inc, rem), (winc, wrem) in f["months"]:
        out.append(f"  {y}-{m:02d}: {inc:,} / {winc:,} incorporated, {rem:,} / {wrem:,} removed")
    return out


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    schema = argv[argv.index("--schema") + 1] if "--schema" in argv else "companies"
    database = argv[argv.index("--database") + 1] if "--database" in argv else "querynz_v4"
    from support import db
    from registers.companies.load import table
    with db.connect(db.READ_KEY if database == "querynz_v4" else db.OWNER_KEY, database) as conn:
        conn.execute("SET statement_timeout = '120s'")
        # the sample's shared schema names the lane's tables `companies_…`; a lane or staging schema does not
        shared = conn.execute("SELECT to_regclass(%s) IS NOT NULL", (table(schema, "entities", True),)).fetchone()[0]
        f = measure(conn, table(schema, "entities", shared))
        mon = monitor_failed(conn, lambda n: table(schema, n, shared))
        lines, pkg = package_failed(conn, lambda n: table(schema, n, shared))
        hlines, held = holdings_failed(conn, lambda n: table(schema, n, shared))
        plines, past = history_failed(conn, lambda n: table(schema, n, shared))
        from registers.companies import filings
        flines, fil = filings.figures(conn, lambda n: table(schema, n, shared))
    for line in report(f) + lines + hlines + plines + flines:
        print(line)
    why = failed(f) + mon + pkg + held + past + fil
    for w in why:
        print("FAILS " + w)
    return 1 if why else 0


if __name__ == "__main__":
    sys.exit(main())
