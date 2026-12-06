"""A corpus with a job of its own (track M4, council-meetings on the second disks): the main pull passes it by, its own
run lands it into the corpus's own document root, and a disk floor stops the run cleanly and red. Synthetic records
(the fake server); the sample database for the pull's tables."""
import os

import pytest

from support import db
from support import mcpsource as M
from support.docstore import landing
from support.mcpsource.tests.fake import FakeServer, client_for, corpus_of

TEST_SCHEMA = "scratch_test_mcpsource_own"
COUNCIL = "council-meetings"


def no_sleep(_s):
    return None


class RootLands:
    """The landing wrapper's stand-in, keeping the root each landing was sent to."""

    def __init__(self):
        self.docs, self.roots = {}, []

    def __call__(self, data, *, name, source, conn, name_kind="file", content_type="", fetched_at=None, root=None,
                 kind_hint=""):
        import hashlib
        sha = hashlib.sha256(data).hexdigest()
        new = sha not in self.docs
        self.docs[sha] = data
        self.roots.append((name.split("/")[0] if "://" not in name else "url", root))
        return type("Ref", (), {"sha256": sha})(), new

    def held(self, sha):
        return self.docs.get(sha)


def council_records(n):
    return corpus_of(COUNCIL, n, M.shapes()["courts"])     # records that point at files, as the courts' do


# ── without a database ───────────────────────────────────────────────────────

def test_the_floor_guard_names_the_root_and_its_free_space(tmp_path, monkeypatch):
    monkeypatch.setattr(landing, "CORPUS_ROOTS", {COUNCIL: (str(tmp_path),)})
    assert M.floor_guard([COUNCIL], 300, free_gb=lambda p: 301.0)() is None
    why = M.floor_guard([COUNCIL], 300, free_gb=lambda p: 299.4)()
    assert why.startswith(M.FLOOR) and str(tmp_path) in why and "299 GB free" in why and "300 GB floor" in why
    assert M.floor_guard(["beehive"], 300, free_gb=lambda p: 0.0)() is None          # the main root is not guarded here
    monkeypatch.setattr(landing, "CORPUS_ROOTS", {COUNCIL: (str(tmp_path / "absent"),)})
    assert "not on this box" in M.floor_guard([COUNCIL], 300)() or "none of its document roots" in M.floor_guard([COUNCIL], 300)()


def test_the_command_stops_before_any_request_when_the_store_is_absent(tmp_path, monkeypatch, capsys):
    from support.mcpsource import __main__ as main
    monkeypatch.setattr(landing, "CORPUS_ROOTS", {COUNCIL: (str(tmp_path / "not-made"),)})
    rc = main.main(["--database", "querynz_v4_sample", "--corpus", COUNCIL, "--lock", COUNCIL, "--floor-gb", "300"])
    assert rc == 1 and "RED: floor:" in capsys.readouterr().out


def test_a_floor_stop_is_red_and_a_budget_stop_is_not():
    base = {"landed": 1, "held": 0, "caught": 0, "drift": 0, "to": 1, "source_cursor": 5}
    assert not M.outcome({COUNCIL: dict(base, stopped="floor: /x has 10 GB free")})
    assert not M.outcome({COUNCIL: dict(base, stopped="end", files={"stopped": "floor: /x"})})
    assert M.outcome({COUNCIL: dict(base, stopped="budget")})


def test_a_lock_of_its_own_is_apart_from_the_schema_s():
    assert M.Tables(None, "mcpsource").lock == "mcpsource"
    assert M.Tables(None, "mcpsource", lock=COUNCIL).lock == "mcpsource/council-meetings"
    assert M.OWN_JOB[COUNCIL] == "qv4-council-meetings-pull"


# ── with the sample database ─────────────────────────────────────────────────

@pytest.fixture()
def conn():
    if os.environ.get("QV4_NO_DB") or not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no sample database environment here")
    with db.connect(db.OWNER_KEY, "querynz_v4_sample", autocommit=True) as c:
        c.execute(f"DROP SCHEMA IF EXISTS {TEST_SCHEMA} CASCADE")
        M.Tables(c, TEST_SCHEMA).create()
        yield c
        c.execute(f"DROP SCHEMA IF EXISTS {TEST_SCHEMA} CASCADE")


def test_the_main_pull_passes_the_corpus_by_and_its_own_run_lands_it_in_its_own_root(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(landing, "CORPUS_ROOTS", {COUNCIL: (str(tmp_path),)})
    served = {"parliament-bills": corpus_of("parliament-bills", 3), COUNCIL: council_records(4)}
    server, lands = FakeServer(served), RootLands()
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep)
    assert COUNCIL not in res and res["parliament-bills"]["landed"] == 3              # the main pull: passed by
    assert not any(a.get("corpus") == COUNCIL for m, a in server.requests if m == "tools/call" and a)
    assert {r for _, r in lands.roots} == {None}                                      # the main root
    lands.roots.clear()
    own = M.pull_all(conn, client_for(server), TEST_SCHEMA, only=[COUNCIL], land=lands, held=lands.held,
                     sleep=no_sleep)
    r = own[COUNCIL]
    assert r["landed"] == 4 and r["files"]["landed"] == 4, M.summary(own)
    assert lands.roots and {root for _, root in lands.roots} == {str(tmp_path)}      # records and files: its own root


def test_a_floor_reached_mid_run_stops_cleanly_with_the_cursor_where_it_was(conn, tmp_path, monkeypatch):
    monkeypatch.setattr(landing, "CORPUS_ROOTS", {COUNCIL: (str(tmp_path),)})
    server, lands = FakeServer({COUNCIL: council_records(450)}), RootLands()
    free = iter([900.0, 900.0, 120.0] + [120.0] * 50)                     # two pages, then the disk is short
    stop = M.floor_guard([COUNCIL], 300, free_gb=lambda p: next(free))
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, only=[COUNCIL], land=lands, held=lands.held,
                     sleep=no_sleep, stop=stop)
    r = res[COUNCIL]
    assert r["stopped"].startswith(M.FLOOR) and r["to"] == 400 and not M.outcome(res)
    assert M.Tables(conn, TEST_SCHEMA).cursors()[COUNCIL] == 400
    assert r["files"]["stopped"].startswith(M.FLOOR) and r["files"]["landed"] == 0     # no file taken past the floor
