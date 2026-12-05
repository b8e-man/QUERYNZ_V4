"""A liquidated company's filing list from the NZBN register's interface (plan tranche L, docs/research/companies-plan-
2026-12-03.md; Arthur, 3 December 2026: "yes to asking the register once for each liquidated company's filing history,
about 5,100 calls, at the existing pace and off-peak hours"; no to a faster backfill).

A company in liquidation holds only the liquidator's office in the monthly files and in the entity detail (gap 10:
3,907 of 5,094 hold no office dated before it). `GET {BASE}/entities/{nzbn}/filings` (nzbn.yaml v5, NZBN_004_13) lists
every filing made for the company, each dated and coded: among them the changes of registered office, which date when the
company left the office it traded from.

The calls are made by the history backfill's own run (`monitor.run_history`), ahead of its queue: one process, so one
pacer, the same 5-second floor, the same hours (`history_off_peak`), the same day's limit (counted over both ledgers)
and the same stop at a failed read. A second job asking the same host would only wait on the first. Each company is
asked once: an answer (200) or an absence (404) closes it; a call with no answer is asked again on a later run.

    filings_wanted     the queue, rebuilt whole by `queue` (regenerable): every company in liquidation, once
    filings_calls      the ledger of these calls, never wiped (the backfill's `calls` stays the entity detail's alone,
                       so a filing answer never marks an entity's detail as answered)
    filings            one row per filing as answered, rebuilt per company from its landed answer (regenerable)

    python -m registers.companies.monitor --filings --queue      fill the queue (the integrator, once)
"""
import datetime as dt
import json

from support.docstore.landing import land

READER = "registers.companies.filings 2"
WHY = "filings"
#: the companies the queue holds: every company of the latest file whose status names a liquidation, by every
#: status spelling, of the five company kinds (5,216 on 3 December 2026), the most recently registered first
WANTED = ("SELECT e.nzbn FROM {e} e WHERE e.register = 'companies' AND e.in_latest AND e.nzbn IS NOT NULL "
          "AND e.status ILIKE '%%liquidation%%' AND e.entity_type IN ('LTD', 'UNLTD', 'COOP', 'ASIC', 'NON_ASIC') "
          "ORDER BY e.registered_on DESC NULLS LAST, e.nzbn")

DDL = """
CREATE TABLE IF NOT EXISTS {w} (
    nzbn       text PRIMARY KEY,
    rank       bigint NOT NULL,
    queued_at  timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS {c} (
    id         bigserial PRIMARY KEY,
    nzbn       text NOT NULL,
    at         timestamptz NOT NULL,
    day        date NOT NULL,                              -- the New Zealand day
    status     integer NOT NULL,                           -- the HTTP status
    document   text CHECK (document ~ '^[0-9a-f]{{64}}$'),   -- the landed answer; empty when none
    blocked    text                                        -- why the read failed (hard limit 6)
);
CREATE TABLE IF NOT EXISTS {f} (
    nzbn         text NOT NULL,
    filing_id    text,
    code         text,
    description  text,
    filed_at     text,                                     -- the interface's stamp as answered
    filed_on     date,                                     -- its day
    archived     boolean,
    attachments  integer NOT NULL,
    call_id      bigint NOT NULL,
    document     text NOT NULL CHECK (document ~ '^[0-9a-f]{{64}}$'),
    place        text NOT NULL,                            -- items[i] in the answer
    reader       text NOT NULL
);
"""


def names(T) -> dict:
    return {"w": T.filings_wanted, "c": T.filings_calls, "f": T.filings}


def ddl(T) -> str:
    return DDL.format(**names(T))


def url(nzbn: str) -> str:
    from registers.companies.monitor import entity_url
    return entity_url(nzbn) + "/filings"


def queue(conn, T, log=print) -> int:
    """Rebuild the queue whole; what was asked is in the ledger, never here."""
    conn.execute(ddl(T))
    conn.execute(f"TRUNCATE {T.filings_wanted}")
    n = conn.execute(f"INSERT INTO {T.filings_wanted} (nzbn, rank) SELECT x.nzbn, row_number() OVER () "
                     f"FROM ({WANTED.format(e=T.entities)}) x ON CONFLICT (nzbn) DO NOTHING").rowcount
    conn.commit()
    log(f"companies filings: {n:,} companies in liquidation queued")
    return n


def pending(conn, T, skipped, limit: int = 100) -> list:
    """The queued companies no call has answered (200) or found absent (404), in rank order."""
    if conn.execute("SELECT to_regclass(%s) IS NULL", (T.filings_wanted,)).fetchone()[0]:
        return []
    return [r[0] for r in conn.execute(
        f"SELECT w.nzbn FROM {T.filings_wanted} w WHERE NOT EXISTS (SELECT 1 FROM {T.filings_calls} c "
        f"WHERE c.nzbn = w.nzbn AND c.status IN (200, 404)) AND NOT (w.nzbn = ANY(%s)) ORDER BY w.rank LIMIT %s",
        (sorted(skipped), limit)).fetchall()]


def calls_on(conn, T, day) -> int:
    if conn.execute("SELECT to_regclass(%s) IS NULL", (T.filings_calls,)).fetchone()[0]:
        return 0
    return conn.execute(f"SELECT count(*) FROM {T.filings_calls} WHERE day = %s", (day,)).fetchone()[0]


def fetch(nzbn: str, conn, **kw):
    """One gated call (monitor._gated's arguments): (Fetched, DocumentRef or None); landed only on a 200 with JSON."""
    from registers.companies.monitor import SOURCE, _gated, now_nz
    u = url(nzbn)
    got = _gated(u, **kw)
    if got.blocked or got.status != 200:
        return got, None
    try:
        json.loads(got.body)
    except ValueError:
        got.blocked = "HTTP 200 that is not JSON: a failed read"
        return got, None
    ref, _ = land(got.body, name=u, source=SOURCE, conn=conn, name_kind="url",
                  fetched_at=now_nz().isoformat(timespec="seconds"), content_type="application/json")
    return got, ref


def record(conn, T, nzbn: str, at: dt.datetime, status: int, sha, blocked) -> int:
    from registers.companies.monitor import nz_day
    return conn.execute(f"INSERT INTO {T.filings_calls} (nzbn, at, day, status, document, blocked) "
                        f"VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                        (nzbn, at, nz_day(at), status, sha, blocked or None)).fetchone()[0]


def read(data: bytes) -> list:
    """The answer's filings, one dict each. An answer that is not the documented shape raises: a failed read."""
    from registers.companies.monitor import day_of
    doc = json.loads(data)
    items = doc.get("items") if isinstance(doc, dict) else None
    if items is None and isinstance(doc, list):
        items = doc
    if not isinstance(items, list):
        raise ValueError("a filing list with no items")
    out = []
    for i, f in enumerate(items):
        if not isinstance(f, dict):
            raise ValueError(f"items[{i}] is not a filing")
        att = f.get("attachments")
        att = att if isinstance(att, list) else (att.get("items") or att.get("documents") or []) if isinstance(att, dict) else []
        out.append({"filing_id": _s(f.get("filingId")), "code": _s(f.get("filingCode")),
                    "description": _s(f.get("filingCodeDescription")), "filed_at": _s(f.get("registrationDate")),
                    "filed_on": day_of(f.get("registrationDate")), "archived": f.get("archived")
                    if isinstance(f.get("archived"), bool) else None, "attachments": len(att), "place": f"items[{i}]"})
    return out


def _s(v):
    return v.strip() or None if isinstance(v, str) else (str(v) if v is not None else None)


def apply(conn, T, nzbn: str, call_id: int, sha: str, data: bytes) -> int:
    """The company's filings as this answer gives them (its earlier rows replaced)."""
    rows = read(data)
    conn.execute(f"DELETE FROM {T.filings} WHERE nzbn = %s", (nzbn,))
    for r in rows:
        conn.execute(f"INSERT INTO {T.filings} (nzbn, filing_id, code, description, filed_at, filed_on, archived, "
                     f"attachments, call_id, document, place, reader) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
                     (nzbn, r["filing_id"], r["code"], r["description"], r["filed_at"], r["filed_on"], r["archived"],
                      r["attachments"], call_id, sha, r["place"], READER))
    return len(rows)


def figures(conn, t) -> tuple:
    """(lines, reasons it fails) for the lane's check: the queue's progress, the companies with a dated change of
    registered office. Nothing where the queue was never made."""
    if conn.execute("SELECT to_regclass(%s) IS NULL", (t("filings_wanted"),)).fetchone()[0]:
        return [], []
    queued, answered, absent = conn.execute(
        f"SELECT count(*), count(*) FILTER (WHERE EXISTS (SELECT 1 FROM {t('filings_calls')} c WHERE c.nzbn = w.nzbn "
        f"AND c.status = 200)), count(*) FILTER (WHERE EXISTS (SELECT 1 FROM {t('filings_calls')} c WHERE c.nzbn = w.nzbn "
        f"AND c.status = 404)) FROM {t('filings_wanted')} w").fetchone()
    office = conn.execute(f"SELECT count(DISTINCT nzbn) FROM {t('filings')} WHERE description ILIKE '%%registered office%%'"
                          ).fetchone()[0]
    out = [f"Filing lists of companies in liquidation: {answered:,} of {queued:,} answered, {absent:,} absent; "
           f"{office:,} hold a dated change of registered office"]
    why = []
    unread = conn.execute(f"SELECT count(*) FROM {t('filings_calls')} c WHERE c.status = 200 AND NOT EXISTS "
                          f"(SELECT 1 FROM {t('filings')} f WHERE f.call_id = c.id) AND c.id = (SELECT max(id) FROM "
                          f"{t('filings_calls')} x WHERE x.nzbn = c.nzbn AND x.status = 200)").fetchone()[0]
    if unread:
        # an empty list is a filing list too; a 200 read into no row is counted, and fails only past a tenth
        if unread > max(10, answered // 10):
            why.append(f"{unread:,} filing answers read into no filing (an empty list, or the answer's shape changed)")
        else:
            out.append(f"  {unread:,} answers list no filing")
    return out, why
