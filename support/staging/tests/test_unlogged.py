"""A lane's staging tables are UNLOGGED and its own tables stay logged (workplan R2, 6 December 2026).

The static half reads every lane's load.py; the database half runs in the sample database inside one transaction that
is rolled back, so nothing it makes is kept."""
import glob
import importlib
import os
import re

import pytest

from support import db, staging

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
#: lanes whose publish moves the staged tables into place (a schema renamed, a table's schema set): an unlogged staged
#: table would be published unlogged, so these never call staging.unlog. linz is track R1's (another agent's).
MOVES = {"papers_past", "linz"}


def lanes_with_create_tables() -> list:
    out = []
    for path in sorted(glob.glob(os.path.join(REPO, "registers", "*", "load.py"))):
        if re.search(r"^def create_tables\(", open(path, encoding="utf-8").read(), re.M):
            out.append(os.path.basename(os.path.dirname(path)))
    return out


def body(path: str, name: str) -> str:
    src = open(path, encoding="utf-8").read()
    m = re.search(rf"^def {name}\(.*?(?=^\S)", src, re.M | re.S)
    return m.group(0) if m else ""


def test_every_lane_but_the_movers_unlogs_its_staging_tables_where_it_makes_them():
    lanes = lanes_with_create_tables()
    assert len(lanes) >= 35, lanes
    missing = [lane for lane in lanes if lane not in MOVES
               and "unlog_staging(conn, schema)" not in body(os.path.join(REPO, "registers", lane, "load.py"), "create_tables")]
    assert missing == []
    # insolvency has no create_tables: its build makes the reading's tables itself
    assert "unlog_staging(conn, schema)" in body(os.path.join(REPO, "registers", "insolvency", "load.py"), "build")


def test_no_lane_that_unlogs_its_staging_moves_a_staged_table_into_place():
    """The publish copies (INSERT ... SELECT) into tables create_tables made logged in the lane's own schema; a move
    would carry the UNLOGGED table into the published schema."""
    bad = []
    for lane in lanes_with_create_tables():
        src = open(os.path.join(REPO, "registers", lane, "load.py"), encoding="utf-8").read()
        if "unlog_staging" in src and re.search(r"SET SCHEMA|RENAME TO|SET LOGGED", src):
            bad.append(lane)
    assert bad == []


def test_the_movers_do_move_and_so_stay_logged():
    for lane in MOVES:
        src = open(os.path.join(REPO, "registers", lane, "load.py"), encoding="utf-8").read()
        assert re.search(r"SET SCHEMA|RENAME TO", src), lane
        assert "unlog_staging" not in src, lane


def test_only_a_staging_name_is_staging():
    assert staging.is_staging("staging_courts_load")
    assert not staging.is_staging("courts")
    assert not staging.is_staging("courts_private")
    assert not staging.is_staging("scratch_staging_x")
    assert not staging.is_staging("")


class Rows:
    def __init__(self, rows):
        self.rows = rows

    def fetchall(self):
        return self.rows


def test_a_schema_not_named_staging_is_never_asked_about():
    class Refuse:
        def execute(self, *a, **k):
            raise AssertionError("a published schema was looked at")
    assert staging.unlog(Refuse(), "courts") == []
    assert staging.unlog(Refuse(), "pub") == []


def test_a_referencing_table_goes_unlogged_before_the_table_it_references():
    altered = []

    class Fake:
        def execute(self, sql, params=None):
            if sql.startswith("SELECT c.oid"):
                return Rows([(1, "staging_x.parent"), (2, "staging_x.child"), (3, "staging_x_private.grandchild")])
            if sql.startswith("SELECT k.conrelid"):
                return Rows([(2, 1), (3, 2)])
            altered.append(sql.split()[2])
            return Rows([])
    assert staging.unlog(Fake(), "staging_x") == ["staging_x_private.grandchild", "staging_x.child", "staging_x.parent"]
    assert altered == ["staging_x_private.grandchild", "staging_x.child", "staging_x.parent"]


def test_a_staging_table_a_logged_table_outside_references_is_refused():
    class Fake:
        def execute(self, sql, params=None):
            if sql.startswith("SELECT c.oid"):
                return Rows([(1, "staging_x.parent")])
            if sql.startswith("SELECT k.conrelid"):
                return Rows([(99, 1)])
            raise AssertionError("altered")
    with pytest.raises(RuntimeError, match="outside"):
        staging.unlog(Fake(), "staging_x")


# ── the sample database, rolled back ─────────────────────────────────────────────────────────────────────────────
@pytest.fixture
def conn():
    if os.environ.get("QV4_NO_DB") or not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no sample database environment here (QV4_NO_DB, or no credential file)")
    c = db.connect(db.OWNER_KEY, "querynz_v4_sample")
    try:
        c.execute("SET lock_timeout = '20s'")
        yield c
    finally:
        c.rollback()
        c.close()


def persistence(conn, schemas) -> dict:
    return dict(conn.execute(
        "SELECT n.nspname || '.' || c.relname, c.relpersistence FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = ANY(%s) AND c.relkind IN ('r', 'S', 'i', 't')", (list(schemas),)).fetchall())


def test_unlog_in_the_database_follows_the_keys_and_leaves_a_published_copy_logged(conn):
    s, p, out = "staging_test_unlog", "staging_test_unlog_private", "scratch_test_unlog_published"
    for name in (s, p, out):
        conn.execute(f"CREATE SCHEMA {name}")
    conn.execute(f"CREATE TABLE {s}.parent (id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, name text)")
    conn.execute(f"CREATE TABLE {s}.child (id int PRIMARY KEY, parent bigint REFERENCES {s}.parent, up int REFERENCES {s}.child)")
    conn.execute(f"CREATE TABLE {p}.held (child int REFERENCES {s}.child, address text)")
    changed = staging.unlog(conn, s)
    assert sorted(changed) == sorted([f"{p}.held", f"{s}.child", f"{s}.parent"])
    got = persistence(conn, (s, p))
    assert got and set(got.values()) == {"u"}, got            # the tables, their indexes and the identity's sequence
    assert staging.unlog(conn, s) == []                      # twice is nothing
    # the publish: a table made in the lane's own schema, filled by INSERT ... SELECT, stays logged
    conn.execute(f"INSERT INTO {s}.parent (name) SELECT 'n' || g FROM generate_series(1, 100) g")
    conn.execute(f"CREATE TABLE {out}.parent (id bigint PRIMARY KEY, name text)")
    conn.execute(f"INSERT INTO {out}.parent SELECT * FROM {s}.parent")
    assert staging.unlog(conn, out) == []
    assert set(persistence(conn, (out,)).values()) == {"p"}
    assert conn.execute(f"SELECT count(*) FROM {out}.parent").fetchone()[0] == 100


SIGNATURE_ONLY_SCHEMA = re.compile(r"^def create_tables\(conn, schema: str\)", re.M)


@pytest.mark.parametrize("lane", [lane for lane in lanes_with_create_tables() if lane not in MOVES])
def test_each_lane_makes_its_staging_tables_unlogged(conn, lane):
    """The lane's own create_tables into `staging_test_unlog_<lane>`, in the sample, rolled back: every table it made in
    the staging schema and its private twin is UNLOGGED; the same into a scratch schema leaves them logged."""
    mod = importlib.import_module(f"registers.{lane}.load")
    s = staging.STAGING_PREFIX + "test_unlog_" + lane
    s = s[:staging.SCHEMA_MAX]
    conn.execute("SAVEPOINT lane")
    conn.execute(f"CREATE SCHEMA IF NOT EXISTS {s}")         # party_returns leaves the schema to its caller
    mod.create_tables(conn, s)
    got = persistence(conn, (s, s + "_private"))
    tables = {k: v for k, v in got.items()}
    assert tables, f"{lane}: create_tables made nothing under {s}"
    assert {k for k, v in tables.items() if v != "u"} == set(), lane
    conn.execute("ROLLBACK TO SAVEPOINT lane")
    other = "scratch_test_unlog_" + lane
    other = other[:staging.SCHEMA_MAX]
    conn.execute(f"CREATE SCHEMA IF NOT EXISTS {other}")
    mod.create_tables(conn, other)
    kept = persistence(conn, (other, other + "_private"))
    assert kept and {k for k, v in kept.items() if v != "p"} == set(), lane
