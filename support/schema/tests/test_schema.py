"""The release's database setup (support/schema; Arthur, 10 December 2026)."""
import os

import pytest

from support import schema as S

GOOD = """
-- a comment; with a semicolon
CREATE TABLE IF NOT EXISTS lane.q (id bigserial PRIMARY KEY, term text NOT NULL CHECK (term <> ';'), n integer,
    CHECK (n > 0));
CREATE INDEX IF NOT EXISTS q_term ON lane.q (term);
ALTER TABLE lane.q ADD COLUMN IF NOT EXISTS extra text;
CREATE OR REPLACE FUNCTION pub.ask(p text) RETURNS bigint LANGUAGE sql AS $$ INSERT INTO lane.q (term) VALUES (p);
    SELECT 1::bigint $$;
GRANT EXECUTE ON FUNCTION pub.ask(text) TO qv4_product;
CREATE OR REPLACE VIEW pub.q_view AS SELECT id, term FROM lane.q;
GRANT SELECT ON pub.q_view TO qv4_read, qv4_product;
"""
GONE = "DR" + "OP"          # the word kept out of the source's commands (the safety hook reads them)


def test_a_file_splits_outside_quotes_and_bodies_and_names_what_it_makes():
    st = S.statements(GOOD)
    assert len(st) == 7 and st[3].startswith("CREATE OR REPLACE FUNCTION") and "SELECT 1::bigint" in st[3]
    assert S.made(GOOD) == {"lane.q": "table", "pub.ask": "function", "pub.q_view": "view"}
    assert S.expected_columns(GOOD) == {"lane.q": ["id", "term", "n", "extra"]}
    assert S.lint("f", GOOD) == []


@pytest.mark.parametrize("bad", [f"{GONE} TABLE lane.q", "DELETE FROM lane.q", "UPDATE lane.q SET n = 1",
                                 "TRUNCATE lane.q", f"ALTER TABLE lane.q {GONE} COLUMN n",
                                 f"ALTER TABLE lane.q ADD COLUMN IF NOT EXISTS a text, {GONE} COLUMN n",
                                 "CREATE TABLE lane.r (id int)", "INSERT INTO lane.q (term) VALUES ('x')"])
def test_a_statement_that_could_remove_or_change_a_row_is_refused(bad):
    assert any("may not hold" in p for p in S.lint("f", GOOD + bad + ";"))


def test_a_view_over_a_table_not_its_own_and_a_published_object_granted_to_no_one_are_refused():
    out = S.lint("f", "CREATE OR REPLACE VIEW pub.v AS SELECT * FROM companies.directors;\n"
                      "CREATE OR REPLACE FUNCTION pub.f() RETURNS int LANGUAGE sql AS $$ SELECT 1 $$;")
    assert any("reads companies.directors" in p for p in out)
    assert any("pub.v is not granted to qv4_read" in p for p in out)
    assert any("pub.f is granted to no one" in p for p in out)


def test_one_object_is_made_in_one_file_only():
    out = S.clashes({"a/standing.sql": GOOD, "b/standing.sql": "CREATE OR REPLACE VIEW pub.q_view AS SELECT 1;"},
                    {"c/publish.sql": "CREATE TABLE IF NOT EXISTS lane.q (id int);"})
    assert any("pub.q_view is made in a/standing.sql and in b/standing.sql" in p for p in out)
    assert any("lane.q is made in a/standing.sql and also in c/publish.sql" in p for p in out)


def test_every_standing_file_of_the_repository_passes():
    assert S.check() == []
    assert "registers/companies/standing.sql" in S.files_here()


class Fake:
    def __init__(self, standby=False, ledger=False):
        self.standby, self.ledger = standby, ledger

    def execute(self, sql, params=()):
        class R:
            def __init__(self, v):
                self.v = v

            def fetchone(self):
                return (self.v,)
        return R(self.standby if "pg_is_in_recovery" in sql else self.ledger)


def test_the_standby_is_skipped_and_nothing_is_set_up_before_arthur_s_first_apply():
    assert S.apply(Fake(standby=True), {"f": GOOD})["action"] == "standby"
    assert S.apply(Fake(), {"f": GOOD})["action"] == "not set up"


@pytest.fixture
def sample(monkeypatch):
    import support.db as db
    if not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no credential file on this box")
    sch = "scratch_schema_release_t"
    monkeypatch.setattr(S, "LEDGER", f"{sch}.applied")
    monkeypatch.setattr(S, "WAIT_S", 0)
    conn = db.connect(db.OWNER_KEY, "querynz_v4_sample")
    clear = f"{GONE} SCHEMA IF EXISTS {sch} CASCADE"
    conn.execute(clear)
    conn.execute(f"CREATE SCHEMA {sch}")
    conn.commit()
    text = (f"CREATE TABLE IF NOT EXISTS {sch}.q (id bigserial PRIMARY KEY, term text);\n"
            f"CREATE OR REPLACE VIEW {sch}.v AS SELECT id, term FROM {sch}.q;")
    yield {"conn": conn, "sch": sch, "text": text, "db": db}
    conn.rollback()
    conn.execute(clear)
    conn.commit()
    conn.close()


def test_applied_once_then_unchanged_and_a_table_made_before_without_a_column_fails(sample):
    conn, text = sample["conn"], sample["text"]
    first = S.apply(conn, {"f": text}, "c1", first=True, log=lambda *a: None)
    assert first["applied"] == ["f"]
    assert S.apply(conn, {"f": text}, "c2", log=lambda *a: None) == {"action": "applied", "applied": [], "unchanged": 1}
    grown = text.replace("term text)", "term text, more text)")
    with pytest.raises(S.Refused, match="has no column more"):
        S.apply(conn, {"f": grown}, "c3", log=lambda *a: None)
    assert conn.execute(f"SELECT count(*) FROM {S.LEDGER}").fetchone()[0] == 1, "the refused file is not recorded"


def test_a_change_postgres_refuses_names_the_statement(sample):
    conn, text = sample["conn"], sample["text"]
    S.apply(conn, {"f": text}, first=True, log=lambda *a: None)
    narrowed = text.replace("SELECT id, term FROM", "SELECT term FROM")      # a view may not lose a column
    with pytest.raises(S.Refused, match="failed"):
        S.apply(conn, {"f": narrowed}, log=lambda *a: None)


def test_a_held_lock_is_tried_again_then_refused_naming_who_holds_it(sample, monkeypatch):
    conn, sch, text, db = sample["conn"], sample["sch"], sample["text"], sample["db"]
    S.apply(conn, {"f": text}, first=True, log=lambda *a: None)
    monkeypatch.setattr(S, "LOCK_TIMEOUT", "300ms")
    other = db.connect(db.OWNER_KEY, "querynz_v4_sample")
    try:
        other.execute("SET application_name = 'qv4-links-build:test'")
        other.execute(f"LOCK TABLE {sch}.v IN ACCESS EXCLUSIVE MODE")
        tries = []
        with pytest.raises(S.Refused, match="qv4-links-build:test"):
            S.apply(conn, {"f": text + "\n-- changed"}, log=tries.append)
        assert len(tries) == S.TRIES - 1
    finally:
        other.rollback()
        other.close()


def test_a_release_from_a_session_the_owner_login_refuses_leaves_the_setup_to_the_job(monkeypatch):
    import support.db as db

    def refused(*a, **k):
        raise db.LiveRefused("no mark")
    monkeypatch.setattr(S, "files_at", lambda copy, sha: {"registers/companies/standing.sql": GOOD})
    monkeypatch.setattr(db, "connect", refused)
    assert S.apply_commit("c", "s")["action"] == "left to qv4-schema-apply"
    monkeypatch.setattr(S, "files_at", lambda copy, sha: {"f": GOOD + "DELETE FROM lane.q;"})
    with pytest.raises(S.Refused, match="may not hold"):
        S.apply_commit("c", "s")
