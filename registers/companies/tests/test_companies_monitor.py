"""Company monitoring's tests (plan 5.5). The reading and the differences are
tested on invented answers shaped like the interface's (every name and
address invented); the night is run on the filled sample with a fake
transport and an in-memory store, inside a transaction that is rolled back;
the eight real answers are read from the filled sample. Nothing calls the
interface. The slow test compares the real answers with the real lane."""
import datetime as dt
import hashlib
import json
import urllib.parse
import os

import pytest

from support import db, fetchgate, rowcontract
from registers.companies import check, monitor as M
from registers.companies.load import table
from registers.companies.tests.test_companies_lane import LANE

N1, N2 = "9429046854308", "9429052976568"           # sample companies (sample.list)
SOLE = "9429053867209"


def _stamp(day: str) -> str:
    return f"{day}T00:00:00.000+1200"


def _addr(kind, line="1 Example Street"):
    return {"addressType": kind, "address1": line, "address2": "Exampletown", "address3": None, "address4": None,
            "postCode": "1010", "countryCode": "NZ", "careOf": None, "startDate": _stamp("2020-02-01"),
            "endDate": None, "uniqueIdentifier": f"a-{kind}", "pafId": None}


def _role(first, last, start, end=None, uid=None, rtype="Director"):
    return {"roleType": rtype, "roleStatus": "INACTIVE" if end else "ACTIVE", "startDate": _stamp(start),
            "endDate": _stamp(end) if end else None, "uniqueIdentifier": uid or f"r-{first}",
            "rolePerson": {"firstName": first, "middleNames": None, "lastName": last, "title": None},
            "roleEntity": None, "roleAddress": [_addr("RESIDENTIAL", "9 Private Lane")], "roleAsicAddress": None}


def _answer(nzbn=N1, *, code="LTD", name="Example Limited", status="Registered", roles=(), holdings=(),
            history=(), addresses=None, **kw):
    return {"nzbn": nzbn, "entityName": name, "entityTypeCode": code, "entityTypeDescription": code,
            "entityStatusCode": "50", "entityStatusDescription": status, "registrationDate": _stamp("2018-06-25"),
            "lastUpdatedDate": "2026-10-01T09:00:00.000+1300", "sourceRegister": "COMPANY", "roles": list(roles),
            "addresses": {"addressList": addresses if addresses is not None else
                          [_addr("REGISTERED"), _addr("SERVICE", "5 Service Road")]},
            "emailAddresses": [{"emailAddress": "someone@example.invalid"}], "phoneNumbers": [{"phoneNumber": "0"}],
            "privacySettings": {}, "tradingNames": [],
            "company-details": {"shareholding": {"numberOfShares": 100, "shareAllocation": list(holdings),
                                                 "historicShareholder": list(history)}}, **kw}


def _alloc(shares, *holders):
    return {"allocation": shares, "shareholder": list(holders)}


def _person_holder(full, start="2018-06-25", hist=False, end=None):
    k = "historicIndividualShareholder" if hist else "individualShareholder"
    a = "historicShareholderAddress" if hist else "shareholderAddress"
    h = {"type": "individual", "appointmentDate": _stamp(start), k: {"fullName": full}, a: _addr("HOLDER")}
    if end:
        h["vacationDate"] = _stamp(end)
    return h


def _org_holder(name, nzbn="9429000000017", start="2019-01-01"):
    return {"type": "entity", "appointmentDate": _stamp(start),
            "otherShareholder": {"currentEntityName": name, "nzbn": nzbn}}


def _read(obj, at="2026-10-21T23:30:00+13:00"):
    data = json.dumps(obj).encode()
    sha = hashlib.sha256(data).hexdigest()
    return M.read_answer(data, sha, at), sha


def _monthly(name="Example Limited", status="Registered", directors=(), holdings=(), office=None):
    s = M.State("monthly", "e" * 64, "the monthly file companies-2026-08", name, status)
    for full, start in directors:
        s.directors[(M.person_key(full), start)] = {"name": full, "key": f"d/{full}", "suppressed": False,
                                                     "ended": None}
    for full, shares, org in holdings:
        s.holdings[(M.holder_key(full, org), shares)] = {"name": full, "key": f"s/{full}", "suppressed": False}
    if office:
        s.office = {"key": M.office_key(office), "start": "2015-01-01", "text": ", ".join(x for x in office if x), "held_key": "o/1"}
    s.compares = tuple(c for c, held in (("directors", s.directors), ("holdings", s.holdings), ("office", s.office))
                       if held)
    return s


def _kinds(changes):
    return sorted((c[0], c[4], c[5]) for c in changes)


# --- the reading ----------------------------------------------------------------------------------------------

def test_an_answer_reads_roles_holdings_and_the_registered_office_and_keeps_every_other_address_private():
    r, _ = _read(_answer(roles=[_role("Ann", "Able", "2018-06-25"), _role("Ben", "Baker", "2018-06-25", "2026-09-30")],
                         holdings=[_alloc(70, _person_holder("Ann Able")),
                                   _alloc(30, _org_holder("7559576 - Holder Co Limited"))],
                         history=[_person_holder("Ben Baker", hist=True, end="2026-09-30")]))
    assert [(x["full"], x["start"], x["end"]) for x in r.roles] == [("Ann Able", "2018-06-25", None),
                                                                    ("Ben Baker", "2018-06-25", "2026-09-30")]
    names = {x["name"]: x for x in r.holdings}
    assert "Holder Co Limited" in names                                   # the register number is off the name
    assert names["Ben Baker"]["end"] == "2026-09-30" and not names["Ben Baker"]["current"]
    assert [o["line_1"] for o in r.offices] == ["1 Example Street"]       # REGISTERED only
    kinds = sorted(k for _, k, _ in r.private)
    assert kinds == ["holder", "holder", "role", "role", "service"]
    text = json.dumps([r.entity, r.roles, r.holdings, r.offices])
    assert "9 Private Lane" not in text and "5 Service Road" not in text
    assert "example.invalid" not in text and r.set_aside == []


def test_sole_traders_partnerships_and_trusts_are_kinds_of_their_own_and_their_addresses_are_all_private():
    sole, _ = _read(_answer(SOLE, code="Sole_Trader", name=None, addresses=[_addr("OFFICE")]))
    part, _ = _read(_answer(code="Partnership", addresses=[]))
    trust, _ = _read(_answer(code="Trading_Trust", roles=[_role("Cy", "Carter", "2024-09-16", rtype="Trustee")],
                             addresses=[_addr("OFFICE"), _addr("REGISTERED")]))
    assert (sole.entity["kind"], part.entity["kind"], trust.entity["kind"]) == ("sole_trader", "partnership", "trust")
    assert sole.entity["name"] is None                                     # the register withholds it
    assert trust.offices == [] and sole.offices == []
    assert sorted(k for _, k, _ in trust.private) == ["office", "registered", "role"]


def test_a_withheld_name_is_not_read_and_a_role_with_no_name_is_set_aside():
    r, _ = _read(_answer(privacySettings={"namePrivateInformation": True},
                         roles=[{"roleType": "Director", "rolePerson": {}, "roleEntity": None}]))
    assert r.entity["name"] is None and len(r.set_aside) == 1 and r.roles == []


def test_the_day_is_the_interface_s_own_new_zealand_day():
    assert M.day_of("2025-04-01T00:00:00.000+1300") == "2025-04-01"
    assert M.day_of("2018-06-25T23:59:59.000+1200") == "2018-06-25"
    assert M.day_of(None) is None and M.day_of("soon") is None


# --- the differences ------------------------------------------------------------------------------------------

def test_an_ended_role_takes_the_interface_s_end_date_and_a_new_one_its_start():
    before = _monthly(directors=[("Ann Able", "2018-06-25"), ("Ben Baker", "2018-06-25")])
    r, sha = _read(_answer(roles=[_role("Ann", "Able", "2018-06-25"), _role("Ben", "Baker", "2018-06-25", "2026-09-30"),
                                  _role("Cy", "Carter", "2026-10-01")]))
    got = _kinds(M.diff(before, M.state_of_answer(r, sha), r))
    assert got == [("director_appointed", "2026-10-01", "register"), ("director_ended", "2026-09-30", "register")]


def test_a_role_the_answer_does_not_list_is_seen_not_dated():
    before = _monthly(directors=[("Ann Able", "2018-06-25"), ("Dee Doe", "2001-01-01")])
    r, sha = _read(_answer(roles=[_role("Ann", "Able", "2018-06-25")]))
    assert _kinds(M.diff(before, M.state_of_answer(r, sha), r)) == [("director_not_listed", None, "seen")]


def test_a_holding_that_left_takes_its_vacation_date_and_a_company_holder_matches_without_its_number():
    before = _monthly(holdings=[("Ann Able", 70, False), ("Holder Co Limited", 30, True), ("Ben Baker", 10, False)])
    r, sha = _read(_answer(holdings=[_alloc(70, _person_holder("Ann Able")),
                                     _alloc(30, _org_holder("7559576 - HOLDER CO LIMITED"))],
                           history=[_person_holder("Ben Baker", hist=True, end="2026-09-30")]))
    assert _kinds(M.diff(before, M.state_of_answer(r, sha), r)) == [("holding_ended", "2026-09-30", "register")]


def test_status_name_and_office_changes_and_an_unchanged_answer_has_none():
    office = ("1 Example Street", "Exampletown", None, None, "1010")
    r, sha = _read(_answer())
    assert M.diff(_monthly(office=office), M.state_of_answer(r, sha), r) == []
    r2, sha2 = _read(_answer(name="Renamed Limited", status="Removed",
                             addresses=[{**_addr("REGISTERED", "2 Other Road"), "startDate": _stamp("2026-10-02")}]))
    got = _kinds(M.diff(_monthly(office=office), M.state_of_answer(r2, sha2), r2))
    assert got == [("name", None, "seen"), ("registered_office", "2026-10-02", "register"), ("status", None, "seen")]


def test_a_category_the_monthly_file_lists_nothing_current_for_is_not_compared():
    """The August file holds no current role of a removed company: absence there is not a difference."""
    r, sha = _read(_answer(status="Removed", roles=[_role("Ann", "Able", "2018-06-25")],
                           holdings=[_alloc(1, _person_holder("Ann Able"))]))
    assert _kinds(M.diff(_monthly(status="Removed"), M.state_of_answer(r, sha), r)) == []
    assert M.diff(None, M.state_of_answer(r, sha), r) == []               # a first sight is not a change


# --- the call -------------------------------------------------------------------------------------------------

def test_off_peak_is_before_the_societies_asks_and_never_the_maintenance_window():
    at = lambda d, h, m=0: dt.datetime(2026, 10, d, h, m, tzinfo=M.NZ)   # 21 October 2026 is a Wednesday
    assert M.off_peak(at(20, 23, 30)) and M.off_peak(at(21, 0, 30))
    assert not M.off_peak(at(21, 22, 30))                                  # Wednesday 21:00 to 23:00
    assert M.off_peak(at(21, 23, 30))
    assert not M.off_peak(at(22, 2)) and not M.off_peak(at(22, 12))


def _gate(monkeypatch, tmp_path):
    host = fetchgate.host_of(M.BASE)
    monkeypatch.setitem(fetchgate._ROBOTS, host, fetchgate.Robots(host, "", 404, False, 0.0, "", ""))
    monkeypatch.setattr(fetchgate, "LEDGER_DIR", str(tmp_path / "gate"))
    return {"ledger_dir": str(tmp_path / "gate"), "pacer": fetchgate.Pacer(sleep=lambda s: None)}


def test_a_call_goes_through_the_gate_and_a_block_lands_nothing(monkeypatch, tmp_path):
    g = _gate(monkeypatch, tmp_path)
    got, ref = M.fetch_entity(N1, None, key="SECRETKEY", fetch=lambda u, t: (429, b"", u), **g)
    assert ref is None and got.blocked
    with pytest.raises(fetchgate.Refused):
        M.fetch_entity(N1, None, key="SECRETKEY", fetch=lambda u, t: (200, b"{}", u), positions_dir=str(tmp_path),
                       ledger_dir=g["ledger_dir"], pacer=g["pacer"])
    with pytest.raises(ValueError):
        M.entity_url("9429046854309")                                      # a wrong check digit
    assert "SECRETKEY" not in "".join(p.read_text() for p in (tmp_path / "gate").iterdir())


def test_the_key_is_read_from_the_credential_folder_and_its_absence_names_no_value(monkeypatch, tmp_path):
    monkeypatch.setattr(db, "CRED_DIR", str(tmp_path))
    with pytest.raises(RuntimeError) as e:
        M.api_key()
    assert "nzbn.env" in str(e.value) or "FileNotFoundError" in str(e.value)
    (tmp_path / "nzbn.env").write_text("NZBN_API_KEY='abc'\n")
    assert M.api_key() == "abc"


# --- what is published ----------------------------------------------------------------------------------------

def _publish_sql():
    """publish.sql without its comments."""
    with open(os.path.join(LANE, "publish.sql"), encoding="utf-8") as f:
        return "\n".join(line.split("--")[0] for line in f)


def test_the_hand_off_takes_the_asker_from_the_login_and_is_granted_to_the_product_reader_only():
    sql = _publish_sql()
    for fn in ("request_company_check", "watch_company", "unwatch_company"):
        assert f"REVOKE ALL ON FUNCTION pub.{fn}(" in sql and f"ON FUNCTION pub.{fn}(" in sql
    assert sql.count("SECURITY DEFINER") == 3 and sql.count("session_user") == 2
    assert "p_asked_by" not in sql and "asked_by text" not in sql.split("FUNCTION pub.request_company_check")[1][:120]


def test_no_published_monitor_view_names_an_address_column_other_than_the_registered_office():
    sql = _publish_sql().split("CREATE OR REPLACE VIEW pub.company_changes")[1]
    for col in rowcontract.FORBIDDEN_COLUMNS + ("line_1", "postcode", "lookup_addresses", "companies_private"):
        assert col not in sql, col


# --- the night, on the filled sample ---------------------------------------------------------------------------

class _NoCommit:
    """The sample connection with commit turned off, so a test's night is rolled back whole."""

    def __init__(self, conn):
        self._c = conn

    def commit(self):
        pass

    def __getattr__(self, name):
        return getattr(self._c, name)


@pytest.fixture
def night(filled, monkeypatch, tmp_path):
    g = _gate(monkeypatch, tmp_path)
    store = {}

    class Ref:
        def __init__(self, sha):
            self.sha256 = sha

    def fake_land(data, **kw):
        sha = hashlib.sha256(data).hexdigest()
        store[sha] = data
        return Ref(sha), True
    monkeypatch.setattr(M, "CHANGE_SEARCH", None)          # a night with no search unless the test gives one
    monkeypatch.setattr(M, "land", fake_land)
    monkeypatch.setattr(M, "read_bytes", lambda sha: store[sha])
    monkeypatch.setattr(check, "in_store", lambda sha: sha in store)
    monkeypatch.setattr("support.jobrun.RUNS", str(tmp_path / "runs.jsonl"))
    conn = filled["conn"]
    conn.rollback()
    T = M.Tables(filled["schema"], shared=True)
    for t in M.KEPT + M.REBUILT + M.PRIVATE_REBUILT:
        conn.execute(f"DELETE FROM {getattr(T, t)}")
    clock = {"now": dt.datetime(2026, 10, 22, 23, 30, tzinfo=M.NZ)}
    answers = {}

    def fetch(url, timeout):
        n = url.rsplit("/", 1)[1]
        clock["now"] += dt.timedelta(seconds=5)
        if n not in answers:
            return 404, b"", url
        a = answers[n]
        if isinstance(a, BaseException):
            raise a
        return (a, b"", url) if isinstance(a, int) else (200, json.dumps(a).encode(), url)

    def go(**kw):
        return M.run(_NoCommit(conn), filled["schema"], True, key="SECRETKEY", fetch=fetch, now=lambda: clock["now"],
                     log=lambda *a: None, **g, **kw)

    def ask(nzbn=None, name=None):
        # stamped from the fixture's clock: the column's DEFAULT now() is the real clock, and a threshold
        # measured against the fixture's clock then passes or fails by the day the suite runs
        return conn.execute(f"INSERT INTO {T.requests} (nzbn, name, product, asked_by, asked_at) VALUES (%s, %s, "
                            f"'test', session_user, %s) RETURNING id", (nzbn, name, clock["now"])).fetchone()[0]

    yield {"conn": conn, "T": T, "go": go, "ask": ask, "answers": answers, "clock": clock, "store": store,
           "fetch": fetch, "gate": g,
           "t": lambda n: table(filled["schema"], n, True)}
    conn.rollback()


def _held_directors(conn, T, nzbn):
    return conn.execute(f"SELECT full_name, appointed_on FROM {T.directors} WHERE nzbn = %s AND in_latest",
                        (nzbn,)).fetchall()


def test_a_request_is_answered_by_one_call_and_its_differences_are_dated_changes(night):
    conn, T = night["conn"], night["T"]
    held = _held_directors(conn, T, N1)
    assert held, "the sample holds the company's directors"
    (full, start), rest = held[0], held[1:]
    first, *more = full.split()
    roles = [_role(first, " ".join(more), start.isoformat(), "2026-10-15")]
    roles += [_role(f.split()[0], " ".join(f.split()[1:]), s.isoformat(), uid=f"r{i}") for i, (f, s) in enumerate(rest)]
    night["answers"][N1] = _answer(N1, roles=roles, addresses=[])
    rid = night["ask"](N1)
    out = night["go"]()
    assert out["ok"] and out["calls"] == 1 and out["answered"] == 1
    state, call = conn.execute(f"SELECT state, call_id FROM {T.requests} WHERE id = %s", (rid,)).fetchone()
    assert state == "answered" and call
    ch = conn.execute(f"SELECT kind, effective_on, date_basis, held_key FROM {T.changes} WHERE nzbn = %s", (N1,)).fetchall()
    assert ("director_ended", dt.date(2026, 10, 15), "register") in [c[:3] for c in ch]
    assert all(c[3] for c in ch if c[0] == "director_ended")             # it names the monthly row it ends
    end = conn.execute(f"SELECT ended_on FROM {T.lookup_roles} WHERE nzbn = %s AND held_key IS NOT NULL AND "
                       f"ended_on IS NOT NULL", (N1,)).fetchall()
    assert end == [(dt.date(2026, 10, 15),)]


def test_nothing_is_fetched_twice_in_a_day_and_bad_requests_are_set_aside_with_their_reason(night):
    conn, T = night["conn"], night["T"]
    night["answers"][N1] = _answer(N1, addresses=[])
    a, b = night["ask"](N1), night["ask"](N1)
    bad, gone = night["ask"]("1234"), night["ask"]("9429000000017")
    by_name = night["ask"](name="no such entity, invented")
    out = night["go"]()
    assert out["calls"] == 2 and out["from_today"] == 1                    # N1 once, the 404 once
    rows = dict(conn.execute(f"SELECT id, state || ': ' || coalesce(reason, '') FROM {T.requests}").fetchall())
    assert rows[a].startswith("answered") and "day's answer" in rows[b]
    assert rows[bad].startswith("set_aside: not an NZBN") and "404" in rows[gone]
    assert rows[by_name].startswith("set_aside: no entity held under that exact name")
    assert check.monitor_failed(conn, night["t"], now=night["clock"]["now"]) == []


def test_a_name_request_resolves_to_the_one_entity_held_under_it(night):
    conn, T = night["conn"], night["T"]
    name = conn.execute(f"SELECT name FROM {T.entities} WHERE nzbn = %s", (N2,)).fetchone()[0]
    night["answers"][N2] = _answer(N2, name=name, addresses=[])
    rid = night["ask"](name=name.lower())
    night["go"]()
    assert conn.execute(f"SELECT state, resolved_nzbn FROM {T.requests} WHERE id = %s", (rid,)).fetchone() == \
        ("answered", N2)


def test_a_block_stops_the_night_and_leaves_the_request_waiting(night):
    conn, T = night["conn"], night["T"]
    night["answers"][N1] = 429
    night["answers"][N2] = _answer(N2, addresses=[])
    r1, r2 = night["ask"](N1), night["ask"](N2)
    out = night["go"]()
    assert not out["ok"] and out["calls"] == 1 and "failed read" in out["stopped"]
    st = dict(conn.execute(f"SELECT id, state FROM {T.requests}").fetchall())
    assert st == {r1: "waiting", r2: "waiting"}
    night["clock"]["now"] += dt.timedelta(days=3)
    assert any("request(s) neither answered" in w
               for w in check.monitor_failed(conn, night["t"], now=night["clock"]["now"]))


def test_the_day_s_limit_stops_the_calls_and_the_check_counts_them(night, monkeypatch):
    conn, T = night["conn"], night["T"]
    for n in (N1, N2):
        night["answers"][n] = _answer(n, addresses=[])
        night["ask"](n)
    out = night["go"](daily_limit=1)
    assert out["calls"] == 1 and "limit" in out["stopped"]
    monkeypatch.setattr(M, "DAILY_LIMIT", 0)
    assert any("over the day's limit" in w for w in check.monitor_failed(conn, night["t"], now=night["clock"]["now"]))


def test_a_watch_falls_due_by_its_interval_and_off_peak_holds_the_night(night):
    conn, T = night["conn"], night["T"]
    night["answers"][N1] = _answer(N1, addresses=[])
    conn.execute(f"INSERT INTO {T.watch} (nzbn, product, asked_by, asked_at, every_days) VALUES (%s, 'test', "
                 f"session_user, %s, 7)", (N1, night["clock"]["now"]))
    assert night["go"]()["watches"] == 1
    night["clock"]["now"] += dt.timedelta(days=1)
    assert night["go"]()["watches"] == 0                                   # not due for a week
    night["clock"]["now"] += dt.timedelta(days=7)
    assert night["go"]()["watches"] == 1
    night["clock"]["now"] = night["clock"]["now"].replace(hour=12)
    night["ask"](N2)
    assert night["go"]()["stopped"] == "off-peak ended"


def test_a_change_that_cites_no_landed_answer_fails_the_check(night):
    conn, T = night["conn"], night["T"]
    night["answers"][N1] = _answer(N1, status="Removed", addresses=[])
    night["ask"](N1)
    night["go"]()
    assert conn.execute(f"SELECT count(*) FROM {T.changes}").fetchone()[0] >= 1
    conn.execute(f"UPDATE {T.calls} SET status = 500")
    assert any("cite no answer" in w for w in check.monitor_failed(conn, night["t"], now=night["clock"]["now"]))


def test_the_hand_off_writes_one_queue_row_with_the_login_as_the_asker(filled):
    from registers.companies import load as L
    schema, conn = filled["schema"], filled["conn"]
    conn.rollback()
    conn.execute(L.sql("publish.sql", schema, shared=True).replace("pub.", f"{schema}.companies_pub_"))
    rid = conn.execute(f"SELECT {schema}.companies_pub_request_company_check(%s, %s, 'board')", (N1, None)).fetchone()[0]
    who, me = conn.execute(f"SELECT asked_by, session_user FROM {schema}.companies_requests WHERE id = %s",
                           (rid,)).fetchone()
    conn.execute(f"SELECT {schema}.companies_pub_watch_company(%s, 'board', 3)", (N1,))
    conn.execute(f"SELECT {schema}.companies_pub_watch_company(%s, 'board', 5)", (N1,))
    watch = conn.execute(f"SELECT every_days, active FROM {schema}.companies_watch WHERE nzbn = %s", (N1,)).fetchall()
    conn.rollback()
    assert who == me and watch == [(5, True)]


# --- the real answers, from the filled sample --------------------------------------------------------------------

def _q(conn, sql):
    cur = conn.execute(sql)
    return [dict(zip([d[0] for d in cur.description], r)) for r in cur]


def test_the_proved_answers_are_read_as_their_sample_comments_say(filled):
    conn, s = filled["conn"], filled["schema"]
    conn.rollback()
    look = {r["nzbn"]: r for r in _q(conn, f"SELECT * FROM {s}.companies_lookups WHERE latest")}
    assert len(look) == len(M.PROOF)
    assert (look[SOLE]["kind"], look[SOLE]["name"]) == ("sole_trader", None)
    assert look["9429053867230"]["kind"] == "partnership" and look["9429053867223"]["kind"] == "trust"
    assert not look["9429053867223"]["in_monthly"] and look[N1]["in_monthly"]
    offices = {r["nzbn"] for r in _q(conn, f"SELECT nzbn FROM {s}.companies_lookup_offices")}
    assert "9429053867223" not in offices and N1 in offices
    changes = _q(conn, f"SELECT * FROM {s}.companies_changes")
    assert [(c["nzbn"], c["kind"], c["before"], c["after"]) for c in changes] == \
        [("9429041764886", "status", "In Liquidation", "Removed")]
    ends = _q(conn, f"SELECT ended_on FROM {s}.companies_lookup_roles WHERE ended_on IS NOT NULL")
    assert len(ends) >= 5                                                   # real end dates the file never had
    priv = _q(conn, f"SELECT kind, count(*) AS n FROM {s}_private.companies_lookup_addresses GROUP BY 1")
    assert {p["kind"] for p in priv} >= {"role", "holder", "office"}
    assert check.monitor_failed(conn, lambda n: table(s, n, True)) == []


def test_every_monitor_row_keeps_the_row_contract(filled):
    conn, s = filled["conn"], filled["schema"]
    conn.rollback()
    today = dt.date.today()
    for t in ("lookups", "lookup_roles", "lookup_holdings", "lookup_offices", "changes"):
        for r in _q(conn, f"SELECT * FROM {s}.companies_{t}"):
            row = {k: r[k] for k in ("key", "document", "page", "place", "reader", "profile", "profile_version",
                                     "read_from")}
            row["loaded_at"] = r["loaded_at"].isoformat()
            row["filed"] = {k: (v.isoformat() if v else None) for k, v in r.items() if k.endswith("_on")}
            row["filed"]["ended_on_stated"] = True                          # the interface states every end
            assert rowcontract.validate(row, today) == [], (t, r["key"])


# --- slow: the real answers against the real lane -------------------------------------------------------------------

@pytest.mark.slow
def test_the_real_answers_against_the_real_lane_give_the_sample_s_one_change():
    """The five proved company answers compared with the lane's real tables
    (querynz_v4): no difference made by the monthly file's shape, and the
    sample's one change (9429041764886, In Liquidation to Removed) found
    against the August 2026 file, the latest file when the answers were
    proved. The October 2026 file (loaded 2 November 2026) shows that
    company Removed, as the answer of 21 October does, so the latest rows
    agree with every answer; a company's status in the August file is its
    earliest state in pub.company_states from that file on, else its
    current one. The real ledger holds no proved answer, so an empty
    temporary one stands in for it."""
    from dataclasses import replace
    from support.docstore.landing import read_bytes
    if not os.path.exists(os.path.join(db.CRED_DIR, "v4-read.env")):
        pytest.skip("no real database here")
    out, earlier = [], []
    with db.connect(db.READ_KEY, "querynz_v4") as conn:
        conn.execute("SET statement_timeout = '60s'")
        conn.execute("CREATE TEMP TABLE calls (id bigint, nzbn text, at timestamptz, status int, document text)")
        T = M.Tables("companies", override={"calls": "pg_temp.calls"})
        for n, sha, at in M.PROOF[:5]:
            r = M.read_answer(read_bytes(sha), sha, at)
            held = M.held_state(conn, n, T)
            assert held is not None and held.source == "monthly", n
            out += [(n, c[0]) for c in M.diff(held, M.state_of_answer(r, sha), r)]
            was = conn.execute("SELECT file, status FROM pub.company_states WHERE entity_key = %s AND file >= 'companies-2026-08' "
                               "ORDER BY file LIMIT 1", ("companies/" + n,)).fetchone()
            if was:
                before = replace(held, status=was[1], label=f"the monthly file {was[0]}")
                earlier += [(n, c[0], c[2], c[3]) for c in M.diff(before, M.state_of_answer(r, sha), r)]
    # the November file (published 2 December 2026) is later than the answers: one company's director and two holdings left it
    # after 21 October, which the older answer still shows; every other company still agrees with its answer
    assert sorted(out) == [("9429033434155", k) for k in ("director_appointed", "holding_not_listed", "holding_not_listed",
                                                          "holding_started", "holding_started")]
    assert earlier == [("9429041764886", "status", "In Liquidation", "Removed")]


# ── the history backfill (Arthur, 1 November 2026) ──────────────────────────────────────────────────────────────

def _want(night, *nzbns):
    conn, T = night["conn"], night["T"]
    conn.execute(M._history_ddl(T))
    conn.execute(f"DELETE FROM {T.history_wanted}")
    for i, n in enumerate(nzbns, start=1):
        conn.execute(f"INSERT INTO {T.history_wanted} (nzbn, rank, reason) VALUES (%s, %s, 'test')", (n, i))


def _history(night, **kw):
    return M.run_history(_NoCommit(night["conn"]), night["T"].schema, True, key="SECRETKEY", fetch=night["fetch"],
                         now=lambda: night["clock"]["now"], log=lambda *a: None, **night["gate"], **kw)


def test_the_backfill_asks_in_rank_order_once_each_and_reads_ended_roles_with_the_register_s_dates(night):
    conn, T = night["conn"], night["T"]
    night["answers"][N1] = _answer(N1, addresses=[], roles=[_role("Ann", "Old", "2007-04-24", "2018-07-06", uid="r-old"),
                                                         _role("Bea", "Now", "2018-07-06", uid="r-now")])
    _want(night, N2, N1)                                   # N2 is absent from the register (404)
    out = _history(night)
    assert out["ok"] and (out["calls"], out["answered"], out["absent"]) == (2, 1, 1)
    assert out["stopped"] == "nothing wanted is left"
    asked = [r[0] for r in conn.execute(f"SELECT nzbn FROM {T.calls} WHERE why = 'history' ORDER BY id").fetchall()]
    assert asked == [N2, N1]
    roles = dict(conn.execute(f"SELECT last_name, ended_on FROM {T.lookup_roles} WHERE nzbn = %s", (N1,)).fetchall())
    assert str(roles["Old"]) == "2018-07-06" and roles["Now"] is None
    assert _history(night)["calls"] == 0, "an entity answered or found absent is never asked again"


def test_the_backfill_keeps_its_own_day_s_limit_and_the_monitor_s_limit_and_check_count_the_monitor_s_calls_only(night):
    conn, T = night["conn"], night["T"]
    for n in (N1, N2):
        night["answers"][n] = _answer(n, addresses=[])
    _want(night, N1, N2)
    out = _history(night, daily_limit=1)
    assert out["calls"] == 1 and "backfill's day's limit" in out["stopped"]
    night["ask"](N2)
    assert night["go"](daily_limit=1)["calls"] == 1, "the history call does not spend the monitor's day"
    assert not any("over the day's limit" in w for w in check.monitor_failed(conn, night["t"], now=night["clock"]["now"]))


def test_the_backfill_stops_at_a_failed_read_and_off_peak(night):
    night["answers"][N1] = 429
    night["answers"][N2] = _answer(N2, addresses=[])
    _want(night, N1, N2)
    out = _history(night)
    assert not out["ok"] and out["calls"] == 1 and "failed read" in out["stopped"]
    night["clock"]["now"] = night["clock"]["now"].replace(hour=3)
    assert _history(night)["stopped"] == "off-peak ended"


def test_the_backfill_waits_while_another_job_asks_the_same_host(night):
    night["answers"][N1] = _answer(N1, addresses=[])
    _want(night, N1)
    seen, waits = [["qv4-companies-monitor"], ["qv4-companies-monitor"], []], []
    out = _history(night, others=lambda conn: seen.pop(0), pause=waits.append)
    assert out["calls"] == 1 and waits == [30, 30]


def test_a_call_that_gets_no_answer_is_recorded_skipped_and_asked_another_night(night):
    """1 November 2026 22:32 a timeout stopped the night after 1,018 calls; accelerated (2 November) one with no answer is
    recorded with status 0, skipped, and asked again on a later run; the run goes on."""
    night["answers"][N1] = TimeoutError("timed out")
    night["answers"][N2] = _answer(N2, addresses=[])
    _want(night, N1, N2)
    out = _history(night)
    assert out["ok"] and out["calls"] == 2 and out["no answer"] == 1 and out["answered"] == 1
    T = night["T"]
    assert night["conn"].execute(f"SELECT status FROM {T.calls} WHERE nzbn = %s", (N1,)).fetchone()[0] == 0
    night["answers"][N1] = _answer(N1, addresses=[])
    again = _history(night)
    assert again["calls"] == 1 and again["answered"] == 1, "the skipped one is asked on the next run"


def test_three_calls_in_a_row_with_no_answer_stop_the_backfill(night, monkeypatch):
    monkeypatch.setattr(M, "HISTORY_NO_ANSWER_RUN", 2)
    night["answers"][N1] = TimeoutError("timed out")
    night["answers"][N2] = TimeoutError("timed out")
    _want(night, N1, N2)
    out = _history(night)
    assert not out["ok"] and out["calls"] == 2 and "2 calls in a row got no answer" in out["stopped"]


def test_the_backfill_s_hours_are_all_but_the_societies_asks_and_the_maintenance_window():
    """Ruling 187, 1 December 2026."""
    at = lambda d, h, m=0: M.dt.datetime(2026, 10, d, h, m, tzinfo=M.NZ)
    assert all(M.history_off_peak(at(20, h)) for h in (0, 6, 7, 12, 18, 21, 23)) and M.history_off_peak(at(21, 12))
    assert not any(M.history_off_peak(at(20, h)) for h in (1, 3, 5)), "the societies lane asks the same host then"
    assert not M.history_off_peak(at(21, 21, 30)) and not M.history_off_peak(at(21, 22, 30)), "never the Wednesday maintenance window"
    assert M.HISTORY_FLOOR_S == 1.0 and M.FLOOR_S == 5.0     # one a second (Arthur, 10 December 2026)
    assert 19 * 3600 / M.HISTORY_FLOOR_S <= M.HISTORY_DAILY_LIMIT
    assert M.HISTORY_TIERS[0][0].startswith("a registered company") and len(M.HISTORY_TIERS) == 4
    assert M.HISTORY_TIERS[-1][0] == "a removed company, removed before 2019"     # 3 December 2026: every removed company


def test_a_withheld_name_and_the_contact_lists_are_kept_for_the_private_twin():
    """Ruling 142: the name the register withholds and the e-mail and phone lists were left unread; now each is a
    private line, and the entity row still carries no name."""
    r, _ = _read(_answer(privacySettings={"namePrivateInformation": True}, websites=[{"url": "https://x.invalid"}]))
    assert r.entity["name"] is None
    assert sorted(k for _p, k, _v in r.withheld) == ["emailAddresses", "name withheld", "phoneNumbers", "websites"]
    assert ("entityName", "name withheld", "Example Limited") in r.withheld


def test_a_nul_in_the_answer_is_dropped_so_the_run_goes_on():
    # 7 November 2026: one address field ended in \u0000, Postgres refused it, and the history failed every day from 5 November
    role = _role("Jane", "Doe", "2019-01-01")
    role["roleAddress"] = [_addr("RESIDENTIAL", "9 Private Lane\x00")]
    r, sha = _read(_answer(name="Example\x00 Limited", roles=[role]))
    assert r.entity["name"] == "Example Limited"
    stored = [json.dumps(a) for _, _, a in r.private]
    assert stored and not any("\\u0000" in s for s in stored)
    assert M.no_nul({"a\x00": ["x\x00y", 1, None]}) == {"a": ["xy", 1, None]}


def test_a_null_in_an_address_list_is_passed_over_so_the_run_goes_on():
    # 8 November 2026: a role's roleAddress list held a null and qv4-companies-history stopped on it
    role = _role("Jane", "Doe", "2019-01-01")
    role["roleAddress"] = [None, _addr("RESIDENTIAL", "9 Private Lane")]
    r, sha = _read(_answer(roles=[role], addresses=[None, _addr("REGISTERED")]))
    assert [p for p, _, _ in r.private] == ["roles[0].roleAddress[1]"]
    assert len(r.roles) == 1 and len(r.offices) == 1


def test_a_400_for_one_entity_is_skipped_and_the_backfill_goes_on(night):
    night["answers"][N1] = 400
    night["answers"][N2] = _answer(N2, addresses=[])
    _want(night, N1, N2)
    out = _history(night)
    assert out["ok"] and out["calls"] == 2 and out["no answer"] == 1 and out["answered"] == 1


REAL = M.CHANGE_SEARCH


# --- the change search (ruling 186) ----------------------------------------------------------------------

CS = M.ChangeSearch(path="/invented-search", from_param="from", to_param="to", page_param="page", size_param="size",
                    page_size=2, items_key="items", nzbn_key="nzbn", total_key="total")     # invented, not the interface's
N3 = "9429041764886"


def _watch(night, *nzbns):
    for n in nzbns:
        night["answers"].setdefault(n, _answer(n, addresses=[]))
        night["conn"].execute(f"INSERT INTO {night['T'].watch} (nzbn, product, asked_by, asked_at, every_days) VALUES "
                              f"(%s, 'test', session_user, %s, 1)", (n, night["clock"]["now"]))


def _page(total, *nzbns):
    return {"total": total, "items": [{"nzbn": n} for n in nzbns]}


def _night(night, *pages, **kw):
    """One night with the search on: `pages` are its answers in turn (a status, an object or an error). Returns the
    run's outcome, the entities asked and every URL asked."""
    asked, left = [], list(pages)

    def fetch(url, timeout):
        asked.append(url)
        if "/invented-search?" not in url:
            return night["fetch"](url, timeout)
        night["clock"]["now"] += dt.timedelta(seconds=5)
        a = left.pop(0)
        if isinstance(a, BaseException):
            raise a
        return (a, b"", url) if isinstance(a, int) else (200, json.dumps(a).encode(), url)
    out = M.run(_NoCommit(night["conn"]), night["T"].schema, True, key="SECRETKEY", fetch=fetch,
                now=lambda: night["clock"]["now"], log=lambda *a: None, change_search=CS, **{**night["gate"], **kw})
    return out, [u.rsplit("/", 1)[1] for u in asked if "/invented-search?" not in u], asked


def _searches(night):
    return night["conn"].execute(f"SELECT outcome, complete, pages, listed, watched, due, asked, skipped, why_asked "
                                 f"FROM {night['T'].change_searches} ORDER BY id").fetchall()


def _on(night, days, minutes=0):
    night["clock"]["now"] = dt.datetime(2026, 10, 22, 23, 30, tzinfo=M.NZ) + dt.timedelta(days=days, minutes=minutes)


def _second_night(night):
    """Two watches answered on the first night; the clock two nights on, both due."""
    _watch(night, N1, N2)
    out, entities, _ = _night(night, _page(1, SOLE))
    assert sorted(entities) == sorted([N1, N2]) and out["unchanged"] == 0
    assert _searches(night)[-1][8] == {"never answered": 2}
    _on(night, 2)


def test_the_real_search_asks_the_interface_s_own_path_in_new_zealand_time_for_the_kinds_the_monitor_compares():
    """Its definition (v5) and one answered search, 1 December 2026: local times with no zone, changes named one by one."""
    at = lambda h: dt.datetime(2026, 11, 10, h, tzinfo=dt.timezone.utc)
    u = urllib.parse.urlsplit(M.search_url(REAL, at(0), at(11), 0))
    q = dict(urllib.parse.parse_qsl(u.query))
    assert u.path.endswith("/entities/changes") and q["date-time-from"] == "2026-11-10T13:00:00" and q["date-time-to"] == "2026-11-11T00:00:00"
    assert {"ROLES_DIRECTOR", "COMPANYDETAILS_SHAREHOLDING", "ENTITY_STATUS", "NEW"} <= set(q["change-event-type"].split(","))
    assert "ALL" not in q["change-event-type"].split(",") and q["page"] == "0"


def test_a_company_that_changed_twice_is_two_entries_and_the_same_entry_twice_is_a_moving_list(night):
    entry = lambda n, t: {"nzbn": n, "changeDateTime": t, "items": [{"changeEventType": "ROLES_DIRECTOR", "newValue": []}]}
    page = lambda total, *e: (200, json.dumps({"totalItems": total, "items": list(e)}).encode())

    def ask(*answers):
        left = list(answers)
        return M.search(REAL, dt.datetime(2026, 11, 10, tzinfo=M.NZ), dt.datetime(2026, 11, 11, tzinfo=M.NZ), lambda p: "", key="K",
                        fetch=lambda url, timeout: (*left.pop(0), url), **night["gate"])
    twice = ask(page(3, entry(N1, "09:00"), entry(N1, "10:00")), page(3, entry(N2, "11:00")))
    assert twice["outcome"] == "complete" and twice["listed"] == {N1, N2}
    # the same entry again at a page's edge hides only another of the same company's where the numbers are in order (1 December
    # 2026: one repeat stopped the first night at page 12 of 30); out of order, or a total that moved, is read to its end and doubted
    lo, hi = sorted((N1, N2))
    edge = ask(page(4, entry(lo, "09:00"), entry(lo, "09:30")), page(4, entry(lo, "09:30"), entry(hi, "11:00")))
    assert edge["outcome"] == "complete" and edge["listed"] == {lo, hi} and edge["pages"] == 2
    out = ask(page(4, entry(hi, "09:00"), entry(lo, "09:30")), page(4, entry(lo, "09:30"), entry(hi, "11:00")))
    assert out["outcome"] == "doubtful" and out["pages"] == 2 and out["listed"] == {lo, hi}
    assert ask(page(3, entry(lo, "09:00"), entry(lo, "10:00")), page(2, entry(hi, "11:00")))["outcome"] == "cut short"
    assert ask(page(4, entry(lo, "09:00"), entry(lo, "10:00")), page(3, entry(hi, "11:00")))["outcome"] == "doubtful"


def test_a_search_cut_short_is_begun_again_from_its_own_start_and_never_longer_than_a_span(night):
    _watch(night, N1)
    T, conn = night["T"], night["conn"]
    _night(night, _page(5, N2, SOLE), _page(5))                            # ends early
    first = conn.execute(f"SELECT changed_from FROM {T.change_searches} ORDER BY id DESC LIMIT 1").fetchone()[0]
    _on(night, 1)
    _night(night, _page(1, SOLE))
    start, end = conn.execute(f"SELECT changed_from, changed_to FROM {T.change_searches} ORDER BY id DESC LIMIT 1").fetchone()
    assert start == first and end == first + M.SEARCH_SPAN < night["clock"]["now"]
    _on(night, 2)
    _night(night, _page(1, SOLE))
    assert conn.execute(f"SELECT changed_from FROM {T.change_searches} ORDER BY id DESC LIMIT 1").fetchone()[0] == end - M.SEARCH_OVERLAP


def test_a_changed_company_is_asked_again_before_the_rest_and_only_after_its_change(night):
    conn, T = night["conn"], night["T"]
    conn.execute(M.CHANGED_DDL.format(t=T.changed_entities))
    conn.execute(f"DELETE FROM {T.changed_entities}")
    for n in (N1, N2):
        night["answers"][n] = _answer(n, addresses=[])
    _want(night, N1, N2)
    assert _history(night)["calls"] == 2 and _history(night)["calls"] == 0
    now = night["clock"]["now"]
    conn.execute(f"INSERT INTO {T.changed_entities} VALUES (%s, %s, %s), (%s, %s, %s)",
                 (N2, now + dt.timedelta(seconds=1), now, N1, now - dt.timedelta(days=3), now))
    night["clock"]["now"] = now + dt.timedelta(minutes=10)
    out = _history(night)
    assert (out["calls"], out["changed"]) == (1, 1), "N1 was answered after its change"
    last = conn.execute(f"SELECT nzbn FROM {T.calls} ORDER BY id DESC LIMIT 1").fetchone()[0]
    assert last == N2 and _history(night)["calls"] == 0


def test_a_search_with_nothing_due_keeps_the_changed_companies_of_the_files_and_no_other_number(night):
    conn, T = night["conn"], night["T"]
    known = conn.execute(f"SELECT nzbn FROM {T.entities} WHERE register = 'companies' AND nzbn IS NOT NULL ORDER BY nzbn LIMIT 1").fetchone()[0]
    entry = lambda n, t: {"nzbn": n, "changeDateTime": t, "items": [{"changeEventType": "ROLES_DIRECTOR", "newValue": []}]}
    ans = {"totalItems": 2, "items": [entry(known, "2026-10-22T09:00:00.000+1300"), entry(SOLE, "2026-10-22T10:00:00.000+1300")]}

    def fetch(url, timeout):
        return 200, json.dumps(ans).encode(), url
    M.run(_NoCommit(conn), T.schema, True, key="K", fetch=fetch, now=lambda: night["clock"]["now"], log=lambda *a: None,
          change_search=REAL, **night["gate"])
    rows = conn.execute(f"SELECT nzbn FROM {T.changed_entities} WHERE listed_at = %s", (night["clock"]["now"],)).fetchall()
    assert known in {r[0] for r in rows} and (SOLE,) not in rows


def test_the_night_with_no_search_is_as_it_was(night):
    assert M.CHANGE_SEARCH is None
    _watch(night, N1)
    out = night["go"]()
    assert out["watches"] == 1 and "search" not in out
    assert night["conn"].execute("SELECT to_regclass(%s)", (night["T"].change_searches,)).fetchone()[0] is None


def test_a_complete_search_leaves_only_the_changed_watches_to_ask_and_keeps_no_other_number(night):
    _second_night(night)
    out, entities, asked = _night(night, _page(3, N2, SOLE), _page(3, N3))
    assert entities == [N2] and (out["due"], out["to_ask"], out["unchanged"], out["search_pages"]) == (2, 1, 1, 2)
    assert _searches(night)[-1] == ("complete", True, 2, 3, [N2], 2, 1, 1, {"changed": 1})
    assert "SECRETKEY" not in "".join(asked) and "page=0" in asked[0] and "page=1" in asked[1]
    assert "from=2026-10-22T21%3A30%3A00&" in asked[0]                     # two hours before the last search's end, New Zealand time


@pytest.mark.parametrize("pages,outcome", [
    ([_page(0)], "empty"), ([404], "unavailable"), ([{"other": 1}], "unavailable"), ([_page(1, "123")], "unavailable"),
    ([_page(5, N2, SOLE), _page(5)], "cut short"), ([_page(4, N2, SOLE), _page(4, N2, SOLE)], "doubtful"),
    ([_page(M.SEARCH_CAP, N2, SOLE)], "cut short")])
def test_a_search_that_is_empty_unavailable_or_short_leaves_the_schedule(night, pages, outcome):
    _second_night(night)
    out, entities, _ = _night(night, *pages)
    assert sorted(entities) == sorted([N1, N2]) and out["ok"] and out["unchanged"] == 0
    row = _searches(night)[-1]
    assert row[0].startswith(outcome) and not row[1] and row[8] == {f"the schedule ({outcome})": 2}


def test_the_pages_have_a_cap(night, monkeypatch):
    monkeypatch.setattr(M, "SEARCH_MAX_PAGES", 1)
    _second_night(night)
    out, entities, asked = _night(night, _page(3, N2, SOLE))
    assert len(entities) == 2 and _searches(night)[-1][0].startswith("cut short")


@pytest.mark.parametrize("answer", [401, 403, 429, 503])
def test_a_refused_search_stops_the_night_with_no_call_after_it(night, answer):
    _second_night(night)
    out, entities, asked = _night(night, answer)
    assert not out["ok"] and out["stopped"].startswith("a failed read at the change search") and len(asked) == 1
    assert _searches(night)[-1][5:] == (2, 0, 0, {})


def test_a_page_with_no_answer_is_asked_again_three_times_at_most_then_stops_the_night(night):
    """2 December 2026 23:34: one timeout at page 12 ended the night's search."""
    _second_night(night)
    out, entities, asked = _night(night, *[TimeoutError("timed out")] * 3)
    assert not out["ok"] and out["stopped"].startswith("a failed read at the change search") and len(asked) == 3
    assert _searches(night)[-1][5:] == (2, 0, 0, {})


def test_a_page_that_answers_on_the_second_try_carries_the_search_on(night):
    _second_night(night)
    out, entities, asked = _night(night, TimeoutError("timed out"), _page(1, N1))
    assert out["ok"] and _searches(night)[-1][0] == "complete" and entities == [N1]


def test_a_night_the_gate_refuses_is_stopped_and_asks_nothing(night, tmp_path):
    _watch(night, N1)
    out, _, asked = _night(night, positions_dir=str(tmp_path))
    assert not out["ok"] and asked == [] and out["calls"] == 0


def test_a_watch_is_asked_in_its_sweep_whatever_the_searches_say(night):
    _watch(night, N1)
    assert _night(night, _page(1, SOLE))[1] == [N1]
    for day in range(1, M.SWEEP_DAYS):
        _on(night, day, 1)
        assert _night(night, _page(1, SOLE))[1] == [], day
    _on(night, M.SWEEP_DAYS, 2)
    assert _night(night, _page(1, SOLE))[1] == [N1] and _searches(night)[-1][8] == {"sweep": 1}


def test_a_gap_in_the_searches_asks_the_watch(night):
    _second_night(night)
    assert _night(night, _page(1, SOLE))[1] == []                          # covered back to the last answers
    _on(night, 11)                                                         # nine nights with no search
    assert len(_night(night, _page(1, SOLE))[1]) == 2
    assert _searches(night)[-1][8] == {"not covered by the searches": 2}


def test_a_change_listed_on_a_night_the_watch_was_not_reached_is_asked_for_later(night):
    _second_night(night)
    out, entities, _ = _night(night, _page(1, N1), daily_limit=1)          # the search's page is the day's one call
    assert entities == [] and "limit" in out["stopped"]
    _on(night, 4)                                                          # past the overlap: tonight's does not list it
    assert _night(night, _page(1, SOLE))[1] == [N1]


def test_the_day_s_limit_stops_the_search_between_its_pages(night):
    _second_night(night)
    out, entities, asked = _night(night, _page(3, N2, SOLE), _page(3, N3), daily_limit=1)
    assert len(asked) == 1 and entities == [] and _searches(night)[-1][0].startswith("cut short: the day's limit")


# ── a liquidated company's filing list (tranche L; Arthur, 3 December 2026) ─────────────────────────────────────────

from registers.companies import filings as F                                  # noqa: E402


def _filing(fid, code, desc, stamp, docs=1):
    return {"filingId": fid, "archived": False, "filingCode": code, "filingCodeDescription": desc,
            "registrationDate": stamp, "attachments": [{"documentId": f"d{fid}-{i}"} for i in range(docs)]}


def _filings_night(night, monkeypatch, lists):
    """`lists`: nzbn → the filing list answer (an int is a status). The fixture's fetch answers the entity detail."""
    monkeypatch.setattr(F, "land", M.land)
    inner = night["fetch"]

    def fetch(url, timeout):
        if url.endswith("/filings"):
            n = url.rsplit("/", 2)[1]
            night["clock"]["now"] += dt.timedelta(seconds=5)
            a = lists.get(n, 404)
            return (a, b"", url) if isinstance(a, int) else (200, json.dumps(a).encode(), url)
        return inner(url, timeout)
    night["fetch"] = fetch


def _queue_filings(night, *nzbns):
    conn, T = night["conn"], night["T"]
    conn.execute(F.ddl(T))
    conn.execute(f"DELETE FROM {T.filings_wanted}")
    for i, n in enumerate(nzbns, start=1):
        conn.execute(f"INSERT INTO {T.filings_wanted} (nzbn, rank) VALUES (%s, %s)", (n, i))


def test_the_filing_lists_are_asked_first_once_each_into_their_own_ledger(night, monkeypatch):
    conn, T = night["conn"], night["T"]
    office = _filing("f1", "RO", "Change of Registered Office Address", "2019-03-04T10:00:00.000+1300")
    _filings_night(night, monkeypatch, {N3: {"items": [office, _filing("f2", "AR", "Annual Return",
                                                                            "2020-05-01T09:00:00.000+1200", docs=0)]}})
    night["answers"][N1] = _answer(N1, addresses=[])
    _queue_filings(night, N3, N2)                           # N2's list is absent (404)
    _want(night, N1)
    out = _history(night)
    assert out["ok"] and (out["filing lists"], out["filings"], out["calls"]) == (2, 2, 1)
    assert [r[0] for r in conn.execute(f"SELECT nzbn FROM {T.filings_calls} ORDER BY id").fetchall()] == [N3, N2]
    assert conn.execute(f"SELECT count(*) FROM {T.calls} WHERE nzbn IN (%s, %s)", (N3, N2)).fetchone()[0] == 0, \
        "a filing answer never marks the entity's detail as answered"
    rows = conn.execute(f"SELECT code, filed_on, attachments, place FROM {T.filings} WHERE nzbn = %s ORDER BY place",
                        (N3,)).fetchall()
    assert [(r[0], str(r[1]), r[2], r[3]) for r in rows] == [("RO", "2019-03-04", 1, "items[0]"),
                                                            ("AR", "2020-05-01", 0, "items[1]")]
    again = _history(night)
    assert again["filing lists"] == 0 and again["calls"] == 0, "nothing is asked twice"
    lines, why = F.figures(conn, night["t"])
    assert not why and "1 of 2 answered, 1 absent; 1 hold a dated change of registered office" in lines[0]


def test_a_filing_list_shares_the_backfill_s_day_s_limit_and_its_stops(night, monkeypatch):
    _filings_night(night, monkeypatch, {N3: {"items": []}, N2: 503})
    night["answers"][N1] = _answer(N1, addresses=[])
    _queue_filings(night, N3)
    _want(night, N1)
    out = _history(night, daily_limit=1)
    assert (out["filing lists"], out["calls"]) == (1, 0) and "day's limit" in out["stopped"]
    _queue_filings(night, N2)
    out = _history(night)
    assert not out["ok"] and out["filing lists"] == 1 and out["calls"] == 0 and "failed read" in out["stopped"]


def test_a_filing_list_in_another_shape_stops_the_run_as_a_failed_read(night, monkeypatch):
    _filings_night(night, monkeypatch, {N3: {"nothing": "here"}})
    _queue_filings(night, N3)
    out = _history(night)
    assert not out["ok"] and "another shape" in out["stopped"]


def test_the_filings_queue_holds_each_company_in_liquidation_once():
    sql = F.WANTED.format(e="x")
    assert "ILIKE '%%liquidation%%'" in sql and "in_latest" in sql and "'LTD'" in sql
    assert F.url(N1).endswith(f"/entities/{N1}/filings")


def test_the_day_s_run_answers_the_requests_alone_in_the_backfill_s_hours(night):
    # 10 December 2026: a Deep Search's companies answered the same day; the watches stay the night's
    conn, T = night["conn"], night["T"]
    night["answers"][N1] = _answer(N1, addresses=[])
    night["answers"][N2] = _answer(N2, addresses=[])
    conn.execute(f"INSERT INTO {T.watch} (nzbn, product, asked_by, asked_at, every_days) VALUES (%s, 'test', "
                 f"session_user, %s, 7)", (N2, night["clock"]["now"]))
    night["clock"]["now"] = night["clock"]["now"].replace(hour=10)        # 10:00 NZ: not the night's hours
    night["ask"](N1)
    assert night["go"]()["stopped"] == "off-peak ended"                   # the night run waits for its hours
    out = night["go"](requests_only=True)
    assert out["answered"] == 1 and out["watches"] == 0


def test_a_name_search_keeps_the_entries_that_are_not_companies(night):
    # 10 December 2026: the sole traders, partnerships and trusts behind a business that is not a company
    conn, T = night["conn"], night["T"]
    term = "Happer"
    url = M.name_search_url(term)
    night["answers"][url.rsplit("/", 1)[1]] = {"totalItems": 3, "items": [
        {"nzbn": "9429000000001", "entityName": "HAPPER MOTORCYCLES LIMITED", "entityTypeCode": "LTD"},
        {"nzbn": "9429000000002", "entityName": "B T & D L HAPPER", "entityTypeCode": "Partnership",
         "entityTypeDescription": "Partnership", "entityStatusDescription": "Registered",
         "registrationDate": "2015-03-01T00:00:00", "classifications": [
             {"classificationCode": "A014110", "classificationDescription": "Sheep farming"}],
         "tradingNames": [{"name": "Happer Station"}]},
        {"nzbn": "9429000000003", "entityName": "HAPPER FAMILY TRUST", "entityTypeCode": "Trading_Trust"}]}
    # the standing file's tables, in the test's schema as the lane's load names them
    import os
    from support import schema as SC
    from registers.companies import load as CL
    with open(os.path.join(os.path.dirname(CL.__file__), "standing.sql"), encoding="utf-8") as f:
        text = f.read().replace("companies.", f"{night['T'].name_searches.rsplit('name_searches', 1)[0]}")
    for st in SC.statements(text):
        if st.upper().startswith("CREATE TABLE"):
            conn.execute(st)
    sid = conn.execute(f"INSERT INTO {T.name_searches} (term, product, asked_by) VALUES (%s, 'test', session_user) "
                       f"RETURNING id", (term,)).fetchone()[0]
    out = night["go"](requests_only=True, anytime=True)
    assert out["name searches"] == 1
    state, total = conn.execute(f"SELECT state, total FROM {T.name_searches} WHERE id = %s", (sid,)).fetchone()
    assert state == "answered" and total == 3
    hits = conn.execute(f"SELECT name, entity_type, industry, trading_names FROM {T.name_hits} WHERE search_id = %s "
                        f"ORDER BY name", (sid,)).fetchall()
    assert hits == [("B T & D L HAPPER", "Partnership", "A014110 Sheep farming", "Happer Station"),
                    ("HAPPER FAMILY TRUST", "Trading_Trust", None, None)]
