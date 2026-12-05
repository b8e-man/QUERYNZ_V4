"""support/mcpsource: the client's handshake and answers, the pull's
cursor, its documents and its catch log, against a fake server serving
each corpus in its recorded shape (tests/fake.py). The pull's own tables
are made in a scratch schema of the sample database; the documents land
through the real landing wrapper into a temporary store root (one test)
or a recording stand-in (the rest). The live shape test is slow (the
network)."""
import hashlib
import json
import os
import urllib.error

import pytest

from support import db
from support import mcpsource as M
from support.mcpsource import client as C
from support.mcpsource.tests.fake import FakeServer, client_for, corpus_of, file_bytes, made_record

CORPORA = ("beehive", "courts", "parliament-bills", "parliament-bills-historical", "parliament-diaries",
           "parliament-hansard-debates", "parliament-hansard-index", "parliament-sc-reports", "parliament-sc-submissions",
           "parliament-sops", "parliament-wayback",
           "parliament-written-questions", "parliament-papers", "parliament-sc-evidence", "court-mlc-data")
TEST_SCHEMA = "scratch_test_mcpsource"


def no_sleep(_s):
    return None


class Lands:
    """A stand-in for the landing wrapper: {sha: bytes}, {name: [sha]}."""

    def __init__(self, fail_names=()):
        self.docs, self.names, self.calls, self.fail_names = {}, {}, 0, set(fail_names)

    def __call__(self, data, *, name, source, conn, name_kind="file", content_type="", fetched_at=None, root=None,
                 kind_hint=""):
        import hashlib
        self.calls += 1
        assert source == "query-nz" and content_type
        if name in self.fail_names:
            raise OSError("the store said no")
        sha = hashlib.sha256(data).hexdigest()
        new = sha not in self.docs
        self.docs[sha] = data
        if sha not in self.names.setdefault(name, []):
            self.names[name].append(sha)
        return type("Ref", (), {"sha256": sha})(), new

    def held(self, sha):
        """The stand-in for the store's own lookup by hash: the bytes, or None."""
        return self.docs.get(sha)


# ── without a database ───────────────────────────────────────────────────────

def test_an_event_stream_answer_is_read_past_its_pings_and_a_json_answer_too():
    msg = {"jsonrpc": "2.0", "id": 3, "result": {"ok": 1}}
    sse = f": ping\n\n: ping\n\nevent: message\ndata: {json.dumps(msg)}\n\n"
    assert C.messages_of(sse, "text/event-stream") == [msg]
    assert C.messages_of(json.dumps(msg), "application/json") == [msg]
    assert C.messages_of("", "application/json") == []
    odd = {"jsonrpc": "2.0", "id": 4, "result": {"text": "a\u2028b\x0cc\x1cd\u0085e"}}   # raw separators in a text
    body = "event: message\r\ndata: " + json.dumps(odd, ensure_ascii=False) + "\r\n\r\n"
    assert C.messages_of(body, "text/event-stream") == [odd]


def test_the_handshake_keeps_the_session_id_and_says_initialized():
    server = FakeServer({"beehive": corpus_of("beehive", 3)})
    c = client_for(server)
    got = c.call("corpora", {})
    assert [m for m, _ in server.requests] == ["initialize", "notifications/initialized", "tools/call"]
    assert c.session == server.session and got["corpora"][0]["ingest_cursor"] == 3


def test_a_tool_error_and_an_http_error_keep_the_servers_words():
    server = FakeServer({"beehive": []})
    c = client_for(server)
    with pytest.raises(C.McpError, match="no tool nosuch"):
        c.call("nosuch", {})
    err = urllib.error.HTTPError("http://fake.test/mcp", 503, "Service Unavailable", {}, None)
    server.fail_next = [err]
    with pytest.raises(C.McpError, match="HTTP 503") as e:
        c.call("corpora", {})
    assert e.value.transient


class _Stalled:
    """An answer whose body never ends: `read` blocks (a dead connection the socket's per-read timeout does not end,
    13:28 to 13:56 on 4 November after the provider restarted) or trickles a keep-alive forever."""

    def __init__(self, trickle: bool):
        import email.message
        import threading
        self.trickle, self.closed = trickle, threading.Event()
        self.headers = email.message.Message()
        self.headers["Content-Type"] = "text/event-stream"

    def read(self, *a):
        if self.trickle:
            while not self.closed.wait(0.01):
                pass                                       # ": ping" after ": ping", never the answer
        else:
            self.closed.wait(30)
        raise OSError("closed under the read")

    def close(self):
        self.closed.set()

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()
        return False


@pytest.mark.parametrize("trickle", [False, True])
def test_a_call_that_stalls_past_its_deadline_fails_as_transient_and_the_retry_reconnects(trickle):
    import time
    server = FakeServer({"beehive": corpus_of("beehive", 2)})
    stalled = []

    def opener(req, timeout=None):
        if not stalled:
            stalled.append(_Stalled(trickle))
            return stalled[0]
        return server(req, timeout)

    c = C.Client(timeout=0.3, opener=opener)
    c.session = "a-session-the-server-has-lost"
    t0 = time.monotonic()
    with pytest.raises(C.McpError) as e:
        c.call("corpora", {})
    assert time.monotonic() - t0 < 3 and e.value.transient and "deadline" in e.value.why
    assert c.session is None, "a dead connection's session is shaken hands again"
    assert stalled[0].closed.is_set(), "the stalled answer is closed, not left reading"
    assert c.call_retrying("corpora", {}, sleep=no_sleep)["corpora"][0]["records"] == 2


def test_a_slow_server_is_waited_for_and_asked_again():
    server = FakeServer({"beehive": corpus_of("beehive", 2)})
    c = client_for(server)
    c.connect()
    import http.client
    server.fail_next = [TimeoutError("timed out"), urllib.error.URLError("Connection refused"),
                        http.client.IncompleteRead(b"")]          # an answer cut off mid-stream (26 October, 23:12)
    waits = []
    got = c.call_retrying("corpora", {}, sleep=waits.append)
    assert got["corpora"][0]["records"] == 2 and waits == [30.0, 60.0, 120.0]


def test_the_bytes_are_the_record_sorted_and_compact_without_its_place():
    rec = {"title": "Ā release", "seq": 9, "id": "x", "ministers": [{"slug": "a", "name": "A"}]}
    assert M.record_bytes(rec) == '{"id":"x","ministers":[{"name":"A","slug":"a"}],"title":"Ā release"}'.encode("utf-8")
    assert M.record_bytes({**rec, "seq": 10}) == M.record_bytes(rec)


@pytest.mark.parametrize("corpus", CORPORA)
def test_each_corpus_s_recorded_shape_is_no_drift_and_a_new_field_is(corpus):
    shape = M.shapes()[corpus]
    rec = made_record(corpus, 0, shape)
    assert M.drift_of(rec, shape) == []
    assert M.drift_of({**rec, "sentiment": 0.5}, shape) == [("sentiment", "float")]
    if corpus == "beehive":
        changed = {**rec, "quotes": [{"text": "q", "speaker": "s", "stance": "for"}]}
        assert M.drift_of(changed, shape) == [("quotes.stance", "str")]
        assert M.drift_of({**rec, "word_count": "312"}, shape) == [("word_count", "str")]


def test_an_open_block_takes_any_key_of_its_recorded_type_and_a_new_top_level_field_still_drifts():
    """`open` (4 November: the gets pages' `page_fields`, whose keys include a "Regions: <the regions> Exemption
    Reason" label for every set of regions): a key the shape never listed is no drift while its value is of the
    block's recorded type; another type is, and so is a new top-level field or a new key of a closed block."""
    shape = {"fields": {"id": ["str"], "page_fields": ["dict"], "http_headers": ["dict"]},
             "items": {"page_fields": {"Overview": ["str"]}, "http_headers": {"Date": ["str"]}},
             "open": {"page_fields": ["str"]}}
    rec = {"id": "x", "page_fields": {"Overview": "o", "Regions: Auckland Nelson Exemption Reason": "None"},
           "http_headers": {"Date": "d"}}
    assert M.drift_of(rec, shape) == []
    assert M.drift_of({**rec, "page_fields": {"Regions: Otago Exemption Reason": 3}}, shape) == \
        [("page_fields.Regions: Otago Exemption Reason", "int")]
    assert M.drift_of({**rec, "http_headers": {"ETag": "e"}}, shape) == [("http_headers.ETag", "str")]
    assert M.drift_of({**rec, "page_count": 2}, shape) == [("page_count", "int")]
    gets = M.shapes()["gets"]
    assert M.drift_of({**made_record("gets", 3, gets), "page_fields": {"Regions: Gisborne Required Pre-qualifications": "x"}},
                      gets) == []
    assert M.drift_of({**made_record("gets", 3, gets), "award_value": "1"}, gets) == [("award_value", "str")]


def test_a_record_points_at_a_file_only_with_a_capture_hash_a_content_type_and_a_url():
    rec = made_record("courts", 4, M.shapes()["courts"])
    url, ctype, sha, size = M.file_pointer(rec)
    assert (url, ctype, size) == (rec["url"], "application/pdf", len(file_bytes("courts", 4)))
    assert sha == rec["capture"]["sha256"] == rec["sha256"]
    assert M.file_pointer(made_record("beehive", 1, M.shapes()["beehive"])) is None          # a hash, no content type
    assert M.file_pointer({**rec, "content_type": ""}) is None
    assert M.file_pointer({**rec, "capture": {**rec["capture"], "sha256": "abc"}}) is None
    assert M.file_pointer({**rec, "url": "pages/x.html", "capture": {**rec["capture"], "url": None}}) is None


def test_a_download_answer_is_its_meta_block_and_the_blob_and_a_textless_one_is_refused():
    data = file_bytes("courts", 2)
    import base64
    parts = [{"type": "text", "text": json.dumps({"delivered_sha256": "x", "capture": {"fetched_at": "t"}})},
             {"type": "resource", "resource": {"uri": "qnz-pdf://courts/2", "mimeType": "application/pdf",
                                               "blob": base64.b64encode(data).decode()}}]
    meta, got = M.file_of(parts)
    assert got == data and meta["capture"]["fetched_at"] == "t"
    with pytest.raises(M.ShapeError, match="no embedded resource"):
        M.file_of(parts[:1])
    with pytest.raises(M.ShapeError, match="not base64"):
        M.file_of([{"type": "resource", "resource": {"uri": "u", "blob": "@@"}}])


def test_a_page_out_of_place_is_refused():
    recs = corpus_of("parliament-bills", 4)
    page = {"records": recs[1:3], "cursor": 1, "next_cursor": 3, "total": 4}
    assert M.check_page(page, "parliament-bills", 1) == recs[1:3]
    with pytest.raises(M.ShapeError, match="asked for 2"):
        M.check_page(page, "parliament-bills", 2)
    with pytest.raises(M.ShapeError, match="next_cursor"):
        M.check_page({**page, "next_cursor": 4}, "parliament-bills", 1)
    with pytest.raises(M.ShapeError, match="seq"):
        M.check_page({**page, "records": [recs[2], recs[1]]}, "parliament-bills", 1)
    with pytest.raises(M.ShapeError, match="not the MCP's shape"):
        M.check_page({"items": recs}, "parliament-bills", 0)


# ── with the sample database ─────────────────────────────────────────────────

@pytest.fixture()
def conn():
    if os.environ.get("QV4_NO_DB") or not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no sample database environment here (QV4_NO_DB, or no credential file)")
    with db.connect(db.OWNER_KEY, "querynz_v4_sample", autocommit=True) as c:
        c.execute(f"DROP SCHEMA IF EXISTS {TEST_SCHEMA} CASCADE")
        M.Tables(c, TEST_SCHEMA).create()
        yield c
        c.execute(f"DROP SCHEMA IF EXISTS {TEST_SCHEMA} CASCADE")


def _count(conn, t, where=""):
    return conn.execute(f"SELECT count(*) FROM {TEST_SCHEMA}.{t} {where}").fetchone()[0]


def test_every_corpus_is_pulled_whole_and_a_second_run_lands_nothing(conn):
    served = {c: corpus_of(c, n) for c, n in zip(CORPORA, (450, 5, 7, 6, 30, 5, 12, 4, 3, 2, 9, 401, 3, 4, 2))}
    server, lands = FakeServer(served), Lands()
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert M.outcome(res), M.summary(res)
    assert {c: r["landed"] for c, r in res.items()} == {c: len(v) for c, v in served.items()}
    assert M.Tables(conn, TEST_SCHEMA).cursors() == {c: len(v) for c, v in served.items()}
    assert _count(conn, "arrivals") == sum(len(v) for v in served.values())
    pages = [a for m, a in server.requests if m == "tools/call" and a.get("corpus") == "beehive" and "since" not in a]
    assert [(p["cursor"], p["limit"]) for p in pages] == [(0, 200), (200, 200), (400, 200)]
    # named by corpus and id, and by the page's own address
    rec = served["beehive"][5]
    sha = lands.names[f"beehive/{rec['id']}"]
    assert sha == lands.names[rec["url"]] and lands.docs[sha[0]] == M.record_bytes(rec)
    assert "parliament-bills/" + served["parliament-bills"][0]["id"] in lands.names
    before, asked = lands.calls, len(server.requests)
    res2 = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert lands.calls == before and all(r["stopped"] == "nothing new" for r in res2.values())
    calls = [a for m, a in server.requests[asked:] if m == "tools/call"]
    assert len(calls) == 1 + len(CORPORA) and all("since" in a for a in calls[1:])   # `corpora`, then one feed each
    assert all(r["changes"]["changed"] == 0 and r["changes"]["stopped"] == "end" for r in res2.values())
    assert M.Tables(conn, TEST_SCHEMA).cursors() == {c: len(v) for c, v in served.items()}


def test_new_arrivals_are_taken_from_the_cursor_and_a_changed_record_is_a_second_document(conn):
    served = {"beehive": corpus_of("beehive", 5)}
    server, lands = FakeServer(served), Lands()
    M.pull(conn, client_for(server), "beehive", TEST_SCHEMA, land=lands, sleep=no_sleep)
    first = dict(served["beehive"][2])
    again = {**first, "seq": 5}                                   # the same record arriving again, unchanged
    changed = {**first, "seq": 6, "title": first["title"] + " (amended)"}
    served["beehive"] += [again, changed]
    res = M.pull(conn, client_for(server), "beehive", TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert (res["from"], res["to"], res["landed"], res["held"]) == (5, 7, 1, 1)
    shas = lands.names[f"beehive/{first['id']}"]
    assert len(shas) == 2 and lands.docs[shas[0]] == M.record_bytes(first)          # the first is never overwritten
    rows = conn.execute(f"SELECT seq, sha256, new FROM {TEST_SCHEMA}.arrivals WHERE record_id = %s ORDER BY seq",
                        (first["id"],)).fetchall()
    assert [(s, n) for s, _, n in rows] == [(2, True), (5, False), (6, True)] and rows[0][1] == rows[1][1]


def test_a_rewalk_finds_a_record_changed_in_place_and_leaves_the_cursor(conn):
    served = {"parliament-written-questions": corpus_of("parliament-written-questions", 250)}
    server, lands = FakeServer(served), Lands()
    M.pull(conn, client_for(server), "parliament-written-questions", TEST_SCHEMA, land=lands, sleep=no_sleep)
    rec = served["parliament-written-questions"][7]
    rec["replyText"], rec["updated_at"] = "a later reply", "2026-10-27T01:00:00Z"   # changed where it stood
    served["parliament-written-questions"].append(made_record("parliament-written-questions", 250,
                                                              M.shapes()["parliament-written-questions"]))
    res = M.pull(conn, client_for(server), "parliament-written-questions", TEST_SCHEMA, land=lands, sleep=no_sleep,
                 rewalk=True)
    assert (res["from"], res["to"], res["landed"], res["held"]) == (0, 250, 1, 249) and M.outcome(
        {"x": {**res, "source_cursor": 251}})
    assert M.Tables(conn, TEST_SCHEMA).cursor_of("parliament-written-questions") == 250     # the new arrival waits
    assert len(lands.names[f"parliament-written-questions/{rec['id']}"]) == 2
    assert _count(conn, "arrivals", "WHERE seq = 7") == 2
    # a re-walk cut short by its budget resumes where it stopped, and is cleared once it reaches the end
    part = M.pull(conn, client_for(server), "parliament-written-questions", TEST_SCHEMA, land=lands, sleep=no_sleep,
                  rewalk=True, max_pages=1)
    assert (part["to"], part["stopped"], M.Tables(conn, TEST_SCHEMA).rewalk_at("parliament-written-questions")) == \
        (200, "page limit", 200)
    rest = M.pull(conn, client_for(server), "parliament-written-questions", TEST_SCHEMA, land=lands, sleep=no_sleep,
                  rewalk=True)
    assert (rest["from"], rest["to"], M.Tables(conn, TEST_SCHEMA).rewalk_at("parliament-written-questions")) == (200, 250, 0)


def test_the_change_feed_lands_a_record_changed_in_place_and_moves_its_stamp(conn):
    served = {"parliament-diaries": corpus_of("parliament-diaries", 30)}
    server, lands = FakeServer(served), Lands()
    first = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert first["parliament-diaries"]["changes"]["changed"] == 0 and M.outcome(first)
    t = M.Tables(conn, TEST_SCHEMA)
    stamp = t.changes_since("parliament-diaries")
    assert stamp is not None
    rec = served["parliament-diaries"][12]
    rec["meeting"], rec["updated_at"] = "a corrected meeting", "2099-01-01T00:00:00Z"   # re-processed where it stood
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    ch = res["parliament-diaries"]["changes"]
    assert (res["parliament-diaries"]["stopped"], ch["changed"], ch["stopped"]) == ("nothing new", 1, "end")
    assert len(lands.names[f"parliament-diaries/{rec['id']}"]) == 2 and _count(conn, "arrivals", "WHERE seq = 12") == 2
    assert t.changes_since("parliament-diaries") == "2099-01-01T00:00:00Z"
    again = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert again["parliament-diaries"]["changes"]["changed"] == 0


def test_a_source_that_counts_fewer_records_than_taken_is_red_and_named(conn):
    served = {"parliament-bills": corpus_of("parliament-bills", 10)}
    server, lands = FakeServer(served), Lands()
    M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    del served["parliament-bills"][3:5]                          # the MCP removed two (26 October: 246 written questions)
    for i, r in enumerate(served["parliament-bills"]):
        r["seq"] = i
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert not M.outcome(res) and "fewer than the 10 taken" in res["parliament-bills"]["error"]
    assert M.Tables(conn, TEST_SCHEMA).cursor_of("parliament-bills") == 10
    walk = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep, rewalk=True)["parliament-bills"]
    assert (walk["landed"], walk["held"], walk["cursor reset"]) == (0, 8, "10 to 8")
    fresh = made_record("parliament-bills", 8, M.shapes()["parliament-bills"])
    fresh["id"] = "parliament-bills-fresh"
    served["parliament-bills"].append(fresh)
    after = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert after["parliament-bills"]["landed"] == 1 and M.outcome(after)          # the next arrival is not passed over


def test_a_changed_page_shape_stops_the_run_and_the_cursor_holds(conn):
    served = {"parliament-diaries": corpus_of("parliament-diaries", 450)}
    server, lands = FakeServer(served), Lands()
    calls = {"n": 0}

    def hook(page):
        calls["n"] += 1
        if calls["n"] == 2:                                       # the second page comes back renamed
            page = {"items": page.pop("records"), **page}
        return page
    server.page_hook = hook
    with pytest.raises(M.ShapeError):
        M.pull(conn, client_for(server), "parliament-diaries", TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert M.Tables(conn, TEST_SCHEMA).cursor_of("parliament-diaries") == 200
    assert _count(conn, "arrivals") == 200
    server.page_hook = None
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert res["parliament-diaries"]["from"] == 200 and res["parliament-diaries"]["to"] == 450


def test_a_field_new_to_us_lands_whole_and_turns_the_run_red(conn):
    recs = corpus_of("beehive", 3)
    recs[1]["sentiment"] = "warm"
    server, lands = FakeServer({"beehive": recs}), Lands()
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert res["beehive"]["landed"] == 3 and res["beehive"]["drift"] == 1 and not M.outcome(res)
    assert b'"sentiment":"warm"' in lands.docs[lands.names[f"beehive/{recs[1]['id']}"][0]]
    assert conn.execute(f"SELECT field, type, first_seq FROM {TEST_SCHEMA}.drift").fetchall() == [("sentiment", "str", 1)]


def test_a_record_that_will_not_land_is_a_catch_line_and_a_later_run_lands_it(conn):
    recs = corpus_of("parliament-wayback", 6)
    del recs[4]["id"]
    bad = f"parliament-wayback/{recs[2]['id']}"
    server, lands = FakeServer({"parliament-wayback": recs}), Lands(fail_names=[bad])
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    r = res["parliament-wayback"]
    assert (r["landed"], r["caught"], r["to"]) == (4, 2, 6) and not M.outcome(res)
    assert r["landed"] + r["caught"] == r["to"] - r["from"]                              # items in = out + aside
    caught = conn.execute(f"SELECT seq, stage FROM {TEST_SCHEMA}.catch ORDER BY seq").fetchall()
    assert caught == [(2, "land"), (4, "shape")]
    lands.fail_names.clear()
    n = M.retry_caught(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert n == {"asked": 2, "landed": 1}
    assert _count(conn, "catch", "WHERE resolved_at IS NULL") == 1 and _count(conn, "arrivals") == 5


def test_the_real_landing_wrapper_keeps_one_document_per_bytes(conn, tmp_path):
    from support.docstore.landing import find_by_name, read_bytes
    recs = corpus_of("parliament-hansard-index", 2)
    tag = os.urandom(4).hex()                                     # names this test's documents apart from any other
    for r in recs:
        r["id"], r["url"] = f"{r['id']}-{tag}", f"{r['url']}-{tag}"
    server = FakeServer({"parliament-hansard-index": recs})
    res = M.pull(conn, client_for(server), "parliament-hansard-index", TEST_SCHEMA, root=str(tmp_path), sleep=no_sleep)
    assert res["landed"] == 2
    shas = find_by_name(f"parliament-hansard-index/{recs[0]['id']}", conn)
    assert shas == find_by_name(recs[0]["url"], conn) and len(shas) == 1
    assert read_bytes(shas[0], root=str(tmp_path)) == M.record_bytes(recs[0])


# ── the files (ruling 126) ───────────────────────────────────────────────────

def _files(conn, where=""):
    return conn.execute(f"SELECT seq, state, calls FROM {TEST_SCHEMA}.files {where} ORDER BY seq").fetchall()


def test_a_file_whose_hash_is_the_record_s_lands_under_the_record_s_url_after_every_corpus_s_records(conn):
    served = {"courts": corpus_of("courts", 4), "parliament-bills": corpus_of("parliament-bills", 3)}
    server, lands = FakeServer(served), Lands()
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep)
    assert M.outcome(res), M.summary(res)
    fl = res["courts"]["files"]
    assert (fl["landed"], fl["held"], fl["caught"], fl["waiting"], fl["calls"], fl["stopped"]) == (4, 0, 0, 0, 4, "end")
    assert "files" not in res["parliament-bills"]                                   # no record of it points at a file
    # the download calls come after the last records call of every corpus, one a request, format raw
    calls = [(m, a) for m, a in server.requests if m == "tools/call"]
    names = [a and ("download" if "record_id" in a else "page") for _, a in calls]
    assert names.index("download") > max(i for i, n in enumerate(names) if n == "page")
    assert all(a["format"] == "raw" for a in server.downloads) and len(server.downloads) == 4
    # landed by hash, named by the record's url, with the record's content type
    rec = served["courts"][2]
    sha = lands.names[rec["url"]]
    assert len(sha) == 2 and lands.docs[sha[1]] == file_bytes("courts", 2) and sha[1] == rec["capture"]["sha256"]
    assert sha[0] == lands.names[f"courts/{rec['id']}"][0]                            # the record, under the same url
    assert _files(conn) == [(0, "landed", 1), (1, "landed", 1), (2, "landed", 1), (3, "landed", 1)]
    assert _count(conn, "catch") == 0
    # a second night: nothing waits, no call is made
    before = len(server.downloads)
    again = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep)
    assert "files" not in again["courts"] and len(server.downloads) == before and M.outcome(again)


def test_bytes_whose_hash_is_not_the_record_s_are_refused_and_caught_then_landed_on_a_retry(conn):
    served = {"courts": corpus_of("courts", 3)}
    server, lands = FakeServer(served), Lands()
    server.file_hook = lambda rec, data: data + b"\n% a trailing change" if rec["seq"] == 1 else data
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep)
    fl = res["courts"]["files"]
    assert (fl["landed"], fl["caught"], fl["calls"]) == (2, 1, 3) and res["courts"]["caught"] == 1 and not M.outcome(res)
    assert served["courts"][1]["url"] not in lands.names or len(lands.names[served["courts"][1]["url"]]) == 1   # the record only
    caught = conn.execute(f"SELECT seq, stage, reason FROM {TEST_SCHEMA}.catch").fetchall()
    assert len(caught) == 1 and caught[0][:2] == (1, "file") and "hash differs" in caught[0][2]
    assert _files(conn, "WHERE seq = 1") == [(1, "caught", 1)]
    # the next night does not ask for it again (metered); --retry-caught does, and it lands once the bytes are right
    M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep)
    assert len(server.downloads) == 3
    server.file_hook = None
    n = M.retry_caught(conn, client_for(server), TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep)
    assert n == {"asked": 1, "landed": 1} and len(server.downloads) == 4
    assert _files(conn, "WHERE seq = 1") == [(1, "landed", 2)] and _count(conn, "catch", "WHERE resolved_at IS NULL") == 0
    assert lands.docs[lands.names[served["courts"][1]["url"]][-1]] == file_bytes("courts", 1)


def test_a_file_the_store_already_holds_is_named_from_disk_and_never_fetched(conn):
    served = {"courts": corpus_of("courts", 3)}
    server, lands = FakeServer(served), Lands()
    data = file_bytes("courts", 2)                                     # the courts lane landed this judgment itself
    lands(data, name="https://elsewhere.test/2026-NZSC-1.pdf", source="query-nz", conn=conn, content_type="application/pdf")
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep)
    fl = res["courts"]["files"]
    assert (fl["landed"], fl["held"], fl["calls"]) == (2, 1, 2) and M.outcome(res)
    assert [a["record_id"] for a in server.downloads] == [served["courts"][0]["id"], served["courts"][1]["id"]]
    sha = served["courts"][2]["capture"]["sha256"]
    assert lands.names[served["courts"][2]["url"]][-1] == sha and len(lands.docs) == 3 + 3     # three records, three files
    assert _files(conn, "WHERE seq = 2") == [(2, "held", 0)]
    # a changed record pointing at the same file: a second pointer, found held, no call
    rec = dict(served["courts"][2])
    rec["seq"], rec["case_name"] = 3, "renamed"
    served["courts"].append(rec)
    again = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep)
    assert again["courts"]["files"] == {"landed": 0, "held": 1, "caught": 0, "calls": 0, "waiting": 0, "stopped": "end"}


def test_a_run_stopped_by_its_budget_leaves_the_rest_waiting_and_the_next_resumes_there(conn):
    served = {"courts": corpus_of("courts", 5)}
    server, lands = FakeServer(served), Lands()
    M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep, files=False)
    assert M.files_waiting(conn, TEST_SCHEMA) == {"courts": 5} and not server.downloads
    ticks = iter(range(100))
    part = M.download_files(conn, client_for(server), "courts", TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep,
                            budget_s=2.5, clock=lambda: next(ticks))             # the clock moves a second a look
    assert (part["landed"], part["waiting"], part["stopped"], part["calls"]) == (2, 3, "budget", 2)
    assert [s for _, s, _ in _files(conn)] == ["landed"] * 2 + ["waiting"] * 3
    none = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep, budget_s=0)
    assert none["courts"]["files"]["stopped"] == "budget" and none["courts"]["files"]["waiting"] == 3 and M.outcome(none)
    rest = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, held=lands.held, sleep=no_sleep)
    assert rest["courts"]["files"] == {"landed": 3, "held": 0, "caught": 0, "calls": 3, "waiting": 0, "stopped": "end"}
    assert [a["record_id"] for a in server.downloads] == [r["id"] for r in served["courts"]]     # each once, in order


def test_a_file_lands_through_the_real_landing_wrapper_by_hash_under_the_record_s_url(conn, tmp_path):
    from support.docstore.landing import documents_of, find_by_name, read_bytes
    recs = corpus_of("courts", 1)
    tag = os.urandom(4).hex()
    recs[0]["id"] = recs[0]["url"] = recs[0]["capture"]["url"] = f"{recs[0]['url']}-{tag}.pdf"
    server = FakeServer({"courts": recs})
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, root=str(tmp_path), sleep=no_sleep)
    assert res["courts"]["files"]["landed"] == 1, M.summary(res)
    sha = recs[0]["capture"]["sha256"]
    assert sha in find_by_name(recs[0]["url"], conn) and read_bytes(sha, root=str(tmp_path)) == file_bytes("courts", 0)
    assert documents_of([sha], conn)[sha]["kind"] == "pdf"
    # the same bytes again under the same name: held, no request
    conn.execute(f"UPDATE {TEST_SCHEMA}.files SET state = 'waiting'")
    again = M.download_files(conn, client_for(server), "courts", TEST_SCHEMA, root=str(tmp_path), sleep=no_sleep)
    assert again == {"landed": 0, "held": 1, "caught": 0, "calls": 0, "waiting": 0, "stopped": "end"}


# ── the live server's shape (the network: slow) ──────────────────────────────

@pytest.mark.slow
@pytest.mark.parametrize("corpus", CORPORA)
def test_the_live_server_still_serves_the_recorded_shape(corpus):
    """Reads one page of 200 from the start and one from the newest end of
    each corpus and holds every record to the recorded shape: a field
    renamed, added or retyped on the server fails here by name."""
    c = M.Client(timeout=120)
    try:
        listing = c.call_retrying("corpora", {}, tries=3, wait_s=10)
    except C.McpError as e:
        pytest.skip(f"the MCP is not reachable through the tunnel: {e.why[:120]}")
    total = next(x["ingest_cursor"] for x in listing["corpora"] if x["name"] == corpus)
    shape = M.shapes()[corpus]
    drift = set()
    for cur in sorted({0, max(0, total - 200)}):
        page = c.call_retrying("records", {"corpus": corpus, "cursor": cur, "limit": 200, "include_text": True},
                               tries=3, wait_s=10)
        for r in M.check_page(page, corpus, cur):
            assert isinstance(r.get("id"), str) and r["id"], f"{corpus} seq {r['seq']} has no id"
            drift |= set(M.drift_of(r, shape))
    assert not drift, f"{corpus}: fields the recorded shape does not hold: {sorted(drift)}"


@pytest.mark.slow
def test_the_live_server_still_delivers_a_file_as_recorded():
    """One `download` (metered) of the first record of the courts corpus
    that points at a file, format raw: the answer carries a meta text part
    and an embedded resource whose blob is the record's bytes by hash."""
    c = M.Client(timeout=120)
    try:
        page = c.call_retrying("records", {"corpus": "courts", "cursor": 0, "limit": 20, "include_text": False},
                               tries=3, wait_s=10)
    except C.McpError as e:
        pytest.skip(f"the MCP is not reachable through the tunnel: {e.why[:120]}")
    rec = next((r for r in M.check_page(page, "courts", 0) if M.file_pointer(r)), None)
    assert rec is not None, "no record of the first twenty points at a file"
    url, ctype, sha, size = M.file_pointer(rec)
    parts = c.call_retrying("download", {"record_id": rec["id"], "corpus": "courts", "format": "raw"}, tries=3,
                            wait_s=10, parts=True)
    meta, data = M.file_of(parts)
    assert hashlib.sha256(data).hexdigest() == sha and (size is None or len(data) == size)
    for k in ("corpus", "seq", "record_id", "kind", "format", "content_type", "delivered_bytes", "delivered_sha256",
              "captured_sha256", "sha256_matches_capture", "resource_uri", "capture"):
        assert k in meta, f"the meta block lost {k}: {sorted(meta)}"
    assert meta["delivered_sha256"] == meta["captured_sha256"] == sha and meta["sha256_matches_capture"] is True
    assert meta["content_type"].split(";")[0] == ctype.split(";")[0] and meta["seq"] == rec["seq"]   # the meta drops the charset
    res = next(p["resource"] for p in parts if p.get("type") == "resource")
    assert res["uri"] == meta["resource_uri"] and res["uri"].startswith(("qnz-pdf://courts/", "qnz-html://courts/"))
    assert res.get("mimeType") == ctype.split(";")[0]


def test_comment_and_substack_records_point_at_their_raw_file():
    """24 Nov 2026: estate-comments and estate-substack name no content type; their raw JSON is kept whole."""
    sha = "a" * 64
    for kind in ("comment_capture", "substack_post", "substack_comments", "substack_archive"):
        rec = {"kind": kind, "url": "https://x.substack.com/api/v1/posts/p", "capture": {"sha256": sha, "bytes": 3}}
        assert M.file_pointer(rec) == ("https://x.substack.com/api/v1/posts/p", M.UNTYPED, sha, 3)


def test_a_page_whose_seq_has_holes_is_taken_and_one_below_its_place_or_out_of_order_is_refused():
    # the provider, 25 November 2026: seq is a stable number with holes by design, cursor counts places
    recs = corpus_of("parliament-bills", 8)
    holed = [recs[0], recs[1], recs[4], recs[7]]                 # 2, 3, 5 and 6 withdrawn
    page = {"records": holed[2:], "cursor": 2, "next_cursor": 4, "total": 4}
    assert M.check_page(page, "parliament-bills", 2) == holed[2:]
    with pytest.raises(M.ShapeError, match="seq"):
        M.check_page({**page, "records": [recs[1], recs[4]]}, "parliament-bills", 2)    # seq 1 at place 2
    with pytest.raises(M.ShapeError, match="seq"):
        M.check_page({**page, "records": [recs[7], recs[4]]}, "parliament-bills", 2)


def test_a_withdrawal_that_leaves_holes_is_rewalked_and_the_next_arrival_and_change_are_taken(conn):
    served = {"parliament-bills": corpus_of("parliament-bills", 10)}
    server, lands = FakeServer(served), Lands()
    M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    del served["parliament-bills"][3:5]                          # withdrawn; seq 3 and 4 stay gone (councillor interests, 25 Nov)
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert not M.outcome(res) and "fewer than the 10 taken" in res["parliament-bills"]["error"]
    walk = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep, rewalk=True)["parliament-bills"]
    assert (walk["landed"], walk["held"], walk["cursor reset"]) == (0, 8, "10 to 8") and "error" not in walk
    assert _count(conn, "arrivals") == 10                        # no arrival row moved to another record's seq
    fresh = made_record("parliament-bills", 10, M.shapes()["parliament-bills"])
    served["parliament-bills"].append(fresh)
    rec = served["parliament-bills"][6]                          # seq 8, at place 6
    rec["title"], rec["updated_at"] = rec["title"] + " (amended)", "2099-01-01T00:00:00Z"
    after = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)["parliament-bills"]
    assert (after["landed"], after["to"]) == (1, 9) and "error" not in after
    assert after["changes"]["changes"] == 1 and after["changes"]["changed"] == 1   # seq 8 is above the cursor (9 places) less one


def test_a_caught_record_past_a_hole_is_asked_for_in_its_window_and_landed(conn):
    served = {"parliament-bills": corpus_of("parliament-bills", 10)}
    del served["parliament-bills"][2:4]                          # places 0..7 hold seq 0, 1, 4..9
    server, lands = FakeServer(served), Lands()
    M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    rec = served["parliament-bills"][5]                          # seq 7 at place 5
    conn.execute(f"DELETE FROM {TEST_SCHEMA}.arrivals WHERE seq = 7")
    conn.execute(f"INSERT INTO {TEST_SCHEMA}.catch (corpus, seq, record_id, stage, reason) "
                 "VALUES ('parliament-bills', 7, %s, 'land', 'made')", (rec["id"],))
    n = M.retry_caught(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert n == {"asked": 1, "landed": 1}
    assert _count(conn, "arrivals", "WHERE seq = 7") == 1


# ── the provider's resume point by seq (hermes-after-seq-live@2026-12-05) ────

def test_a_seq_page_is_checked_against_where_it_was_asked():
    recs = corpus_of("parliament-bills", 6)
    ok = {"records": recs[2:4], "next_after_seq": 3, "max_seq": 5}
    assert M.check_seq_page(ok, "parliament-bills", 1) == recs[2:4]
    assert M.check_seq_page({"records": recs[4:5], "next_after_seq": 5, "max_seq": 5}, "parliament-bills", 3)
    assert M.check_seq_page({"records": [], "next_after_seq": 5, "max_seq": 5}, "parliament-bills", 5) == []
    for bad in ({**ok, "records": [recs[3], recs[2]]}, {**ok, "next_after_seq": 2}, {**ok, "next_after_seq": 4},
                {**ok, "max_seq": 2}, {"records": recs[2:4], "next_after_seq": 3}):
        with pytest.raises(M.ShapeError):
            M.check_seq_page(bad, "parliament-bills", 1)
    with pytest.raises(M.ShapeError, match="not above 2"):
        M.check_seq_page(ok, "parliament-bills", 2)


def test_a_pull_by_seq_starts_where_the_cursor_left_off_and_a_withdrawal_below_it_skips_nothing(conn):
    served = {"parliament-bills": corpus_of("parliament-bills", 10)}
    server, lands = FakeServer(served), Lands()
    M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)      # by place, before the fix
    server.seq_feed = True
    first = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)["parliament-bills"]
    assert first["stopped"] == "nothing new" or (first["by"], first["landed"]) == ("seq", 0)
    # the first pull by seq asks the record at the place before the cursor once, then pages by seq
    fresh = [made_record("parliament-bills", s, M.shapes()["parliament-bills"]) for s in (10, 11)]
    served["parliament-bills"] += fresh
    got = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)["parliament-bills"]
    assert (got["by"], got["from_seq"], got["landed"], got["to_seq"]) == ("seq", 9, 2, 11), got
    assert M.Tables(conn, TEST_SCHEMA).seqs()["parliament-bills"] == (11, 11)
    # the provider deletes three below the resume point: the count falls, no seq moves, nothing is red or skipped
    server.max_seqs["parliament-bills"] = 11
    del served["parliament-bills"][2:5]
    newer = made_record("parliament-bills", 12, M.shapes()["parliament-bills"])
    served["parliament-bills"].append(newer)
    res = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert M.outcome(res), M.summary(res)
    r = res["parliament-bills"]
    assert (r["landed"], r["from_seq"], r["to_seq"]) == (1, 11, 12)
    assert lands.names[f"parliament-bills/{newer['id']}"]
    again = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)["parliament-bills"]
    assert again["stopped"] == "nothing new"


def test_a_withdrawn_run_at_the_top_completes_the_walk(conn):
    served = {"parliament-bills": corpus_of("parliament-bills", 6)}
    server, lands = FakeServer(served), Lands()
    server.seq_feed = True
    M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)
    assert M.Tables(conn, TEST_SCHEMA).seqs()["parliament-bills"] == (5, 5)
    served["parliament-bills"] += [made_record("parliament-bills", s, M.shapes()["parliament-bills"]) for s in (6, 7, 8)]
    server.max_seqs["parliament-bills"] = 8
    del served["parliament-bills"][-2:]                       # 7 and 8 issued, then withdrawn before we asked
    r = M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)["parliament-bills"]
    assert (r["landed"], r["to_seq"], r["stopped"]) == (1, 8, "end")
    assert M.pull_all(conn, client_for(server), TEST_SCHEMA, land=lands, sleep=no_sleep)["parliament-bills"]["stopped"] \
        == "nothing new"
