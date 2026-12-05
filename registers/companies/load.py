"""Loading (plan 1b.7). The merge gate's staging step calls `load` to build
this lane's tables under a staging schema of the real database, and
`publish` to move the rows into the lane's own tables in one transaction
and refresh the published views. `fill` in sample.py uses the same pieces.

Land the four export parts (never run the export: capture.py was run once),
and lay each monthly package held whole over them, in order (monthly.py: the
zip, landed once by `capture.py --land-package`), read each, copy the rows in. Items in equal items out plus items set aside
(read.py says how). About 5.6 million rows: the entities first, so a role
whose company the package does not name is counted.
"""
import os
import re

import psycopg
import psycopg.sql

from support import jobrun
from support.docstore.landing import read_bytes
from registers.companies import capture, monthly, read
from support.staging import unlog as unlog_staging

HERE = os.path.dirname(os.path.abspath(__file__))
SCHEMA = "companies"
PRIVATE = "companies_private"
TABLES = ("entities", "entity_states", "directors", "shareholders", "registered_offices", "insolvencies", "villages",
          "files", "monthly_files", "set_aside")
PRIVATE_TABLES = ("residential_addresses", "package_addresses", "gst_numbers")
_CITE = ("document", "page", "place", "read_from", "reader", "profile", "profile_version", "loaded_at")
COLUMNS = {
    "entities": ("key", "register", "nzbn", "number", "name", "entity_type", "status", "registered_on", "removed_on",
                 "in_latest", "first_file", "last_file", "extra", "old_id", "source_note") + _CITE,
    "entity_states": ("key", "entity_key", "file", "name", "entity_type", "status", "registered_on",
                      "removed_on") + _CITE,
    "directors": ("key", "entity_key", "nzbn", "company_number", "first_name", "middle_names", "last_name",
                  "full_name", "role_type", "appointed_on", "ended_on", "in_latest", "first_file", "last_file",
                  "suppressed", "old_id", "source_note") + _CITE,
    "shareholders": ("key", "entity_key", "nzbn", "company_number", "shareholder_type", "name", "holder_nzbn",
                     "shares", "allocation_status", "parcel", "assignment", "started_on", "extensive", "in_latest",
                     "first_file", "last_file", "suppressed", "old_id", "source_note") + _CITE,
    "registered_offices": ("key", "entity_key", "register", "started_on", "care_of", "line_1", "line_2", "line_3",
                           "line_4", "postcode", "country", "in_latest", "last_file", "source_note") + _CITE,
    # the package-only files (monthly.py, 2 November 2026)
    "insolvencies": ("key", "entity_key", "nzbn", "entity_name", "insolvency_type", "started_on", "appointment_type",
                     "appointee_first_name", "appointee_middle_names", "appointee_last_name", "appointee", "organisation",
                     "appointed_on", "vacated_on", "resolution_of_solvency", "last_file", "in_latest", "source_note") + _CITE,
    "villages": ("key", "entity_key", "number", "name", "status", "operator_name", "operator_number", "supervisor_name",
                 "supervisor_appointed_on", "last_file", "source_note") + _CITE,
}


def private_of(schema: str) -> str:
    return PRIVATE if schema == SCHEMA else f"{schema}_private"


def table(schema: str, t: str, shared: bool = False) -> str:
    """`schema.t`; in a schema every module shares (the sample's), the
    lane's tables carry its name: `schema.companies_t`."""
    return f"{schema}.{SCHEMA}_{t}" if shared else f"{schema}.{t}"


def sql(name: str, schema: str = SCHEMA, shared: bool = False) -> str:
    with open(os.path.join(HERE, name), encoding="utf-8") as f:
        text = f.read()
    pre = f"{SCHEMA}_" if shared else ""
    return text.replace(f"{PRIVATE}.", f"{private_of(schema)}.{pre}").replace(f"{SCHEMA}.", f"{schema}.{pre}")


def create_tables(conn, schema: str, shared: bool = False) -> None:
    """The lane's tables as tables.sql has them now, made again on every
    build: every row is rebuilt from documents."""
    conn.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
    conn.execute(f"CREATE SCHEMA IF NOT EXISTS {private_of(schema)}")
    for t in TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table(schema, t, shared)} CASCADE")
    for t in PRIVATE_TABLES:
        conn.execute(f"DROP TABLE IF EXISTS {table(private_of(schema), t, shared)} CASCADE")
    conn.execute(sql("tables.sql", schema, shared))
    unlog_staging(conn, schema)   # a staging build writes no WAL; the lane's own schema stays logged (R2, 6 December 2026)


def _copy(conn, name: str, cols: tuple, rows) -> None:
    with conn.cursor().copy(f"COPY {name} ({', '.join(chr(34) + c + chr(34) for c in cols)}) FROM STDIN") as cp:
        for row in rows:
            cp.write_row(row)


def _flat(cols: tuple, rows: list):
    for row in rows:
        flat = {**row, **row.get("filed", {})}
        yield tuple(flat.get(c) for c in cols)


GST_COLUMNS = ("document", "place", "nzbn", "started_on", "gst_number", "file")
PACKAGE_ADDRESS_COLUMNS = ("document", "place", "nzbn", "number", "kind", "address", "file")


def build(conn, schema: str, exports: list, aside: list, only=None, shared: bool = False, package=None) -> dict:
    """exports: [(part, sha256, name)]; aside: [(item, why)] from capture;
    only: the NZBNs and register numbers to read (the sample's), None for
    all; package: (label, sha256) of the monthly package laid over the
    export, or a list of them, None for none. Wipes and fills `schema`; returns the counts."""
    given = [package] if isinstance(package, tuple) else list(package or ())
    pkgs = [(label, read_bytes(sha), sha) for label, sha in sorted(given)]
    create_tables(conn, schema, shared)
    _copy(conn, table(schema, "set_aside", shared), ("item", "stage", "reason", "count"),
          [(i, "capture", w, 1) for i, w in aside])
    counts, entities = {"not_held": len(aside)}, None
    in_file = {}            # (part, file) -> the rows the file lists
    for part, sha, name in sorted(exports, key=lambda e: capture.PARTS.index(e[0])):
        res = read.read(part, read_bytes(sha), sha, only=only, entities=entities, package=pkgs or None)
        in_file.update({(part, k[3:]): v for k, v in res.counts.items() if k.startswith("in ")})
        if part == "entities":
            entities = {r["key"] for r in res.rows["entities"]}
        for t in read.TABLE_OF[part]:
            _copy(conn, table(schema, t, shared), COLUMNS[t], _flat(COLUMNS[t], res.rows[t]))
        _copy(conn, table(schema, "set_aside", shared), ("item", "stage", "reason", "count"), res.set_aside)
        conn.execute(f"INSERT INTO {table(schema, 'files', shared)} VALUES (%s, %s, %s, 'read')", (sha, name, part))
        for label, _, psha in pkgs:
            conn.execute(f"INSERT INTO {table(schema, 'files', shared)} VALUES (%s, %s, %s, 'read')",
                         (psha, f"{monthly.PACKAGES[label][0]} ({part})", part))
        counts.update({f"{part}.{k}" if k in ("lines", "set_aside", "set_aside_lines", "no_entity") else k: v
                       for k, v in res.counts.items()})
        del res
    monthly_files(conn, schema, shared, exports, pkgs, in_file)
    if pkgs:
        pkg = pkgs[-1]
        # the files only the package carries: a company's insolvency appointments, a village's operator and supervisor
        res = read.read_package(pkgs, only=only, entities=entities)
        for t in ("insolvencies", "villages"):
            _copy(conn, table(schema, t, shared), COLUMNS[t], _flat(COLUMNS[t], res.rows[t]))
        _copy(conn, table(schema, "set_aside", shared), ("item", "stage", "reason", "count"), res.set_aside)
        for part in read.PACKAGE_PARTS:
            conn.execute(f"INSERT INTO {table(schema, 'files', shared)} VALUES (%s, %s, %s, 'read')",
                         (pkg[2], f"{monthly.PACKAGES[pkg[0]][0]} ({part})", part))
        # a village's operator joined to its company row by the company number, where exactly one company carries it
        conn.execute(f"UPDATE {table(schema, 'villages', shared)} v SET operator_key = o.key, operator_nzbn = o.nzbn "
                     f"FROM (SELECT number, min(key) AS key, min(nzbn) AS nzbn FROM {table(schema, 'entities', shared)} "
                     f"WHERE register = 'companies' AND number IN (SELECT operator_number FROM "
                     f"{table(schema, 'villages', shared)}) GROUP BY number HAVING count(*) = 1) o "
                     f"WHERE o.number = v.operator_number")
        counts.update(res.counts)
        # every other address block the package carries, into the private twin (ruling 142)
        # and its GST numbers: the private schema only
        for t, cols, rows in (("package_addresses", PACKAGE_ADDRESS_COLUMNS, monthly.package_addresses),
                              ("gst_numbers", GST_COLUMNS, monthly.gst_rows)):
            counts[t] = 0
            _copy(conn, table(private_of(schema), t, shared), cols, _counted(counts, t, _latest_first(pkgs, rows, cols, only)))
        if only is None:
            # every line of a file that gives no published row, counted; the package is held whole
            _copy(conn, table(schema, "set_aside", shared), ("item", "stage", "reason", "count"),
                  [(f"{psha}/{name}", "package", why, n) for _, data, psha in pkgs
                   for name, why, n in monthly.unread_lines(data) if n])
        counts["villages.operator_joined"] = conn.execute(
            f"SELECT count(*) FROM {table(schema, 'villages', shared)} WHERE operator_key IS NOT NULL").fetchone()[0]
    return counts


EXPORT_CUT_BASIS = "not stated: the latest registration day the file holds (the old estate's export)"
PACKAGE_CUT_BASIS = "the date its CSVs carry"


def monthly_files(conn, schema: str, shared: bool, exports: list, pkgs: list, in_file: dict) -> None:
    """One row per monthly file read (`monthly_files`): the export's two, then each package. A file's cut is the package's
    own date; for an export file, the latest registration day among the companies first listed in it (every company
    of the first file, and the new ones of the second)."""
    ent = table(schema, "entities", shared)
    doc = {part: sha for part, sha, _ in exports}
    rows = []
    for label in capture.FILES:
        if not any(f == label for _, f in in_file):
            continue
        cut = conn.execute(f"SELECT max(registered_on) FROM {ent} WHERE register = 'companies' AND first_file = %s",
                           (label,)).fetchone()[0]
        rows.append((label, capture.EXPORTS["entities"][0], doc.get("entities") or capture.EXPORTS["entities"][1], cut,
                     EXPORT_CUT_BASIS, None))
    for label, _, sha in pkgs:
        name, _, received, cut = monthly.PACKAGES[label]
        rows.append((label, name, sha, cut, PACKAGE_CUT_BASIS, received))
    for label, name, sha, cut, basis, received in rows:
        conn.execute(f"INSERT INTO {table(schema, 'monthly_files', shared)} (file, package, document, cut, cut_basis, "
                     f"received_at, entities, directors, shareholders) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
                     (label, name, sha, cut, basis, received, in_file.get(("entities", label)),
                      in_file.get(("directors", label)), in_file.get(("shareholders", label))))


def _counted(counts: dict, key: str, rows):
    for row in rows:
        counts[key] += 1
        yield row


def _latest_first(pkgs: list, rows, cols: tuple, only=None):
    """The latest package's private lines whole, then each earlier package's that no later one carries as filed (a line
    is the same when every column but its document, place and file is)."""
    seen = set()
    for label, data, sha in reversed(pkgs):
        here = set()
        for r in rows(data, label, sha, only=only):
            k = hash(tuple(r[c] for c in cols if c not in ("document", "place", "file")))
            if k not in seen:
                here.add(k)
                yield tuple(r[c] for c in cols)
        seen |= here


def load(conn, schema: str, log=print) -> int:
    """The four parts landed and read, under `schema`. Returns the entity count."""
    started = jobrun.now()
    landed, aside = capture.copy_all(conn)
    package = capture.packages_held()
    counts = build(conn, schema, [(part, ref.sha256, name) for part, ref, name, at in landed], aside, package=package)
    detail = ", ".join(f"{k} {v}" for k, v in counts.items()) + f", into {schema}"
    log("companies: " + detail)
    jobrun.record("qv4-companies-load", True, detail, started, counts)
    return counts["entities"]


def other_views(conn, schema: str = SCHEMA, own: tuple = ()) -> list:
    """The views that stand on this lane's tables, straight or through one of the lane's own views, and that are not the
    lane's own (`own`): wiping the tables takes them too. In the order they were made: name, definition, comment, grants."""
    names = conn.execute("""WITH RECURSIVE v AS (
        SELECT r.ev_class AS oid FROM pg_depend d JOIN pg_rewrite r ON r.oid = d.objid
          JOIN pg_class t ON t.oid = d.refobjid JOIN pg_namespace n ON n.oid = t.relnamespace
         WHERE d.classid = 'pg_rewrite'::regclass AND d.refclassid = 'pg_class'::regclass AND n.nspname = %s
           AND t.relkind = 'r' AND r.ev_class <> t.oid
        UNION SELECT r.ev_class FROM pg_depend d JOIN pg_rewrite r ON r.oid = d.objid JOIN v ON v.oid = d.refobjid
         WHERE d.classid = 'pg_rewrite'::regclass AND d.refclassid = 'pg_class'::regclass AND r.ev_class <> v.oid)
        SELECT c.oid, n.nspname || '.' || c.relname FROM v JOIN pg_class c ON c.oid = v.oid
          JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.relkind = 'v' ORDER BY c.oid""", (schema,)).fetchall()
    out = []
    for oid, name in names:
        if name in own:
            continue
        grants = [f"GRANT {priv} ON {name} TO {role}" for priv, role in conn.execute(
            "SELECT a.privilege_type, CASE WHEN a.grantee = 0 THEN 'PUBLIC' ELSE quote_ident(r.rolname) END FROM pg_class c, "
            "aclexplode(c.relacl) a LEFT JOIN pg_roles r ON r.oid = a.grantee WHERE c.oid = %s AND a.grantee <> c.relowner", (oid,)).fetchall()]
        out.append((name, conn.execute("SELECT pg_get_viewdef(%s::oid)", (oid,)).fetchone()[0],
                    conn.execute("SELECT obj_description(%s, 'pg_class')", (oid,)).fetchone()[0], grants))
    return out


def own_views() -> tuple:
    """The views publish.sql makes."""
    return tuple(re.findall(r"VIEW\s+(pub\.\w+)", sql("publish.sql")))


def put_back(conn, views: list) -> None:
    for name, body, comment, grants in views:
        conn.execute(f"CREATE VIEW {name} AS {body}")
        if comment:
            conn.execute(f"COMMENT ON VIEW {name} IS {psycopg.sql.Literal(comment).as_string(conn)}")
        for g in grants:
            conn.execute(g)


def publish(conn, staging: str) -> None:
    """The lane's own tables wiped and refilled from the staged ones, and
    the views refreshed, in one transaction (contract: the lane); another lane's view on them
    (pub.insolvency_companies, 1 December 2026) is put back in it."""
    with conn.transaction():
        others = other_views(conn, SCHEMA, own_views())
        create_tables(conn, SCHEMA)
        for t in TABLES:
            conn.execute(f"INSERT INTO {SCHEMA}.{t} SELECT * FROM {staging}.{t}")
        for t in PRIVATE_TABLES:
            conn.execute(f"INSERT INTO {PRIVATE}.{t} SELECT * FROM {private_of(staging)}.{t}")
        conn.execute(sql("publish.sql"))
        put_back(conn, others)
