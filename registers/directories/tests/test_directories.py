"""registers/directories, on synthetic fixtures only (no record of either corpus existed on 6 December 2026). Every
name, address and phone number here is invented."""
import datetime as dt
import gzip
import json
import os
import re
import tomllib

import pytest

from registers.directories import capture, load, read

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(os.path.dirname(HERE))
UTC = dt.timezone.utc
SHA = {k: (k * 64)[:64] for k in "0123456789abcdef"}
WP = "https://www.whitepages.co.nz"
FETCHED = "2026-11-20T03:00:00Z"                     # the provider's fetch: dates no archived copy


def T(*a):
    return dt.datetime(*a, tzinfo=UTC)


def item(record, body=None, sha="1", file_sha="2", corpus="estate-whitepages", seq=1):
    return capture.Item(corpus=corpus, seq=seq, record_sha256=SHA[sha], record=record,
                        file_sha256=SHA[file_sha] if body is not None else None, body=body)


def page_record(url, ctype="text/html", **kw):
    return dict({"id": url, "kind": "page", "urls": [{"url": url, "via": []}], "content_type": ctype,
                 "capture": {"fetched_at": FETCHED, "sha256": SHA["2"]}, "fetched_at": FETCHED}, **kw)


def wayback(ts, path):
    return f"https://web.archive.org/web/{ts}id_/http://www.whitepages.co.nz{path}"


def warc(uri, date, payload, status=200, rtype="response"):
    http = f"HTTP/1.1 {status} OK\r\nContent-Type: text/html\r\n".encode()
    block = http + b"\r\n" + payload
    head = (f"WARC/1.0\r\nWARC-Type: {rtype}\r\nWARC-Target-URI: {uri}\r\nWARC-Date: {date}\r\n"
            f"WARC-Payload-Digest: sha1:{read.payload_digest(payload)}\r\nContent-Length: {len(block)}\r\n").encode()
    return gzip.compress(head + b"\r\n" + block + b"\r\n\r\n")


SITEMAP = (b'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
           b"<url><loc>https://www.whitepages.co.nz/listing/one</loc><lastmod>2026-01-02</lastmod></url>"
           b"<url><loc>https://www.whitepages.co.nz/listing/two</loc></url></urlset>")
SITEMAP_INDEX = (b'<?xml version="1.0"?><sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
                 b"<sitemap><loc>https://www.whitepages.co.nz/sitemap-1.xml</loc></sitemap></sitemapindex>")


def fake_reader(listings_by_payload):
    """A listing reader for the tests: the page's bytes name what it lists."""
    def r(payload, url, host, when):
        return [read.Listing(kind=k, name=n, address=a, phone=p, place=f"listing {i}")
                for i, (k, n, a, p) in enumerate(listings_by_payload.get(payload, []), 1)]
    return r


# ── recognition and dispatch ─────────────────────────────────────────────────────────────────────────────────────

def test_each_kind_is_recognised_from_its_address_type_or_first_bytes():
    assert read.recognise(page_record(f"{WP}/sitemap-residential-3.xml", "application/xml")) == "sitemap"
    assert read.recognise(page_record(f"{WP}/some/listing")) == "listing"
    assert read.recognise(page_record("https://yellow.co.nz/a/b")) == "listing"
    assert read.recognise(page_record("https://web.archive.org/cdx/search/cdx?url=whitepages.co.nz/*",
                                      "text/plain")) == "cdx"
    assert read.recognise(page_record(wayback("20140301120000", "/x"))) == "archived"
    assert read.recognise(page_record("https://index.commoncrawl.org/CC-MAIN-2019-04-index?url=yellow.co.nz",
                                      "application/json")) == "cc_index"
    assert read.recognise(page_record("https://data.commoncrawl.org/crawl-data/CC-MAIN-2019-04/x.warc.gz",
                                      "application/warc")) == "warc"
    # one index row as the record itself
    assert read.recognise({"urlkey": "nz,co,whitepages)/x", "timestamp": "20120101000000",
                           "original": "http://whitepages.co.nz/x"}) == "cdx"
    assert read.recognise({"urlkey": "nz,co,yellow)/x", "timestamp": "20200101000000",
                           "url": "https://yellow.co.nz/x", "filename": "crawl-data/CC-MAIN-2020-05/x.warc.gz"}) == "cc_index"
    # an archived copy named by fields rather than a replay address
    assert read.recognise(page_record(f"{WP}/x", archive="wayback", capture_timestamp="20130505050505")) == "archived"
    # by first bytes, where the address says nothing
    assert read.recognise({"id": "x", "url": "https://files.invalid/blob"}, b"WARC/1.0\r\n") == "warc"
    with pytest.raises(read.NotOurs):
        read.recognise({"id": "x", "url": "https://elsewhere.invalid/"}, b"hello")


def test_the_load_dispatches_each_kind_to_its_table_and_the_ledger_reconciles():
    cdx_body = (f"nz,co,whitepages)/a 20120101000000 http://www.whitepages.co.nz/a text/html 200 AAAA 100\n"
                f"nz,co,whitepages)/a 20130101000000 http://www.whitepages.co.nz/a text/html 200 BBBB 100\n"
                f"org,example)/ 20130101000000 http://example.org/ text/html 200 CCCC 9\n").encode()
    items = [
        item(page_record(f"{WP}/sitemap.xml", "application/xml"), SITEMAP, sha="1"),
        item(page_record("https://web.archive.org/cdx/search/cdx?url=whitepages.co.nz/*", "text/plain"), cdx_body,
             sha="3", file_sha="4"),
        item(page_record(f"{WP}/a"), b"<html>a page</html>", sha="5", file_sha="6"),
        item(page_record(f"{WP}/b"), None, sha="7"),                             # its file not landed yet
        item({"id": "z", "url": "https://elsewhere.invalid/"}, b"x", sha="8", file_sha="9"),
        item(dict(page_record(f"{WP}/c"), withdrawn=True), b"x", sha="a", file_sha="b"),
    ]
    got = load.reading(items)                                                    # the real reader: a stub
    led = {r["record_sha256"]: r for r in got["rows"]["read_documents"]}
    assert led[SHA["1"]]["state"] == "index read" and led[SHA["1"]]["urls"] == 2
    assert led[SHA["3"]]["state"] == "index read" and led[SHA["3"]]["copies"] == 2   # the other host's row dropped
    assert led[SHA["5"]]["state"] == "waiting: reader"                           # waits on the samples, not a fault
    assert led[SHA["7"]]["state"] == "waiting: file"
    assert led[SHA["8"]]["state"] == "set aside" and led[SHA["a"]]["state"] == "set aside"
    assert got["counts"]["records"] == 6 and got["counts"]["observations"] == 0
    assert len(got["rows"]["sitemap_urls"]) == 2 and len(got["rows"]["copies"]) == 3   # 2 CDX rows + the live page
    for r in got["rows"]["read_documents"]:
        assert r["reason"] is None or not re.search(r"whitepages|listing/", r["reason"])   # no value in a reason


def test_the_listing_reader_is_a_stub_that_waits_on_samples():
    with pytest.raises(read.WaitingOnSamples):
        read.read_listing_page(b"<html></html>", f"{WP}/x", "whitepages.co.nz", T(2026, 1, 1))
    with pytest.raises(read.WaitingOnSamples):
        read.listing_shape(f"{WP}/x")
    assert issubclass(read.WaitingOnSamples, NotImplementedError)


# ── the dating rule ──────────────────────────────────────────────────────────────────────────────────────────────

def test_a_copy_is_dated_by_its_capture_never_by_its_fetch():
    rec = page_record(wayback("20140301120000", "/x"))
    assert read.capture_at("archived", rec) == T(2014, 3, 1, 12, 0, 0)
    rec = page_record(f"{WP}/x", archive="wayback", capture_timestamp="20130505050505")
    assert read.capture_at("archived", rec) == T(2013, 5, 5, 5, 5, 5)
    body = warc(f"{WP}/x", "2019-01-17T08:09:10Z", b"<html/>")
    assert read.capture_at("warc", page_record("https://data.commoncrawl.org/x.warc.gz", "application/warc"),
                           body) == T(2019, 1, 17, 8, 9, 10)
    assert read.capture_at("listing", page_record(f"{WP}/x")) == T(2026, 11, 20, 3)   # a live copy: its capture
    # an archived copy naming no capture time is set aside, never dated by the fetch
    got = load.read_item(item(page_record(f"{WP}/x", archive="wayback", capture_timestamp="sometime"), b"<html/>"))
    assert got["ledger"]["state"] == "set aside" and got["ledger"]["capture_at"] is None
    assert "never dated by its fetch" in got["ledger"]["reason"]


def test_index_rows_carry_their_own_timestamps():
    cdx = read.read_cdx({}, json.dumps([list(read.CDX_COLUMNS),
                                        ["k", "20120203040506", "http://whitepages.co.nz/a", "text/html", "200",
                                         "sha1:ABCD", "10"]]).encode())
    assert cdx[0].capture_at == T(2012, 2, 3, 4, 5, 6) and cdx[0].digest == "ABCD" and cdx[0].status == 200
    cc = read.read_cc_index({}, b'nz,co,yellow)/a 20210102030405 {"url": "https://yellow.co.nz/a", "mime": '
                                b'"text/html", "status": "200", "digest": "EFGH", "length": "5", "offset": "7", '
                                b'"filename": "crawl-data/CC-MAIN-2021-04/x.warc.gz"}\n')
    assert cc[0].capture_at == T(2021, 1, 2, 3, 4, 5) and cc[0].archive == "commoncrawl" and cc[0].warc_offset == 7
    assert read.read_sitemap(gzip.compress(SITEMAP_INDEX)) == [(f"{WP}/sitemap-1.xml", None, True)]


def test_a_warc_record_s_payload_and_digest():
    payload = b"<html>listed</html>"
    body = warc(f"{WP}/x", "2019-01-17T08:09:10Z", payload)
    status, headers, got = read.warc_payload(body)
    assert status == 200 and got == payload and headers["content-type"] == "text/html"
    assert read.warc_payload(warc(f"{WP}/x", "2019-01-17T08:09:10Z", payload, rtype="request")) is None


# ── the two lists ────────────────────────────────────────────────────────────────────────────────────────────────

def _history():
    """One residential page read at its 2015 capture; the CDX names the same bytes in 2014 and 2016, other bytes in
    2017 and a 404 in 2018; a 2019 capture lists the same name at another address. A business page in Common Crawl."""
    p1, p2, p3 = b"<html>page one</html>", b"<html>page two</html>", b"<html>shop</html>"
    d1 = read.payload_digest(p1)
    cdx = "\n".join([f"k 20140101000000 http://www.whitepages.co.nz/p text/html 200 {d1} 1",
                     f"k 20160101000000 http://www.whitepages.co.nz/p/ text/html 200 {d1} 1",
                     "k 20170101000000 http://www.whitepages.co.nz/p text/html 200 ZZZZ 1",
                     f"k 20180101000000 http://www.whitepages.co.nz/p text/html 404 {d1} 1"]).encode()
    items = [
        item(page_record(wayback("20150101000000", "/p")), p1, sha="1", file_sha="2"),
        item(page_record("https://web.archive.org/cdx/search/cdx?url=whitepages.co.nz/p", "text/plain"), cdx,
             sha="3", file_sha="4"),
        item(page_record(wayback("20190101000000", "/p")), p2, sha="5", file_sha="6"),
        item(page_record("https://data.commoncrawl.org/crawl-data/x.warc.gz", "application/warc"),
             warc("https://yellow.co.nz/shop", "2020-06-01T00:00:00Z", p3), sha="7", file_sha="8",
             corpus="estate-yellow"),
    ]
    reader = fake_reader({
        p1: [("residential", "Example Person A", "1 Invented Street, Nowhere", "00 000 0001")],
        p2: [("residential", "Example Person A", "2 Imaginary Road, Nowhere", "00 000 0002")],
        p3: [("business", "Invented Shop Ltd", "1 Invented St, Nowhere", "00 000 0003")],
    })
    return items, reader


def test_the_spans_run_from_first_to_last_capture_of_the_same_bytes():
    items, reader = _history()
    got = load.reading(items, reader)
    obs = got["rows"]["observations"]
    first = sorted(o["capture_at"].year for o in obs if o["address"].startswith("1 Invented Street"))
    assert first == [2014, 2015, 2016]                        # not 2017 (other bytes) nor 2018 (a 404)
    assert {o["seen_by"] for o in obs if o["capture_at"].year == 2015} == {"its own bytes"}
    assert {o["seen_by"] for o in obs if o["capture_at"].year in (2014, 2016)} == {"the same digest"}
    occ = {(o["party_key"], o["address_key"]): o for o in got["rows"]["occupancy"]}
    a1 = occ[("residential/example person a", "1 invented street nowhere")]
    assert (a1["first_seen"], a1["last_seen"], a1["sightings"], a1["documents"]) == (T(2014, 1, 1), T(2016, 1, 1), 3, 1)
    a2 = occ[("residential/example person a", "2 imaginary road nowhere")]
    assert a2["first_seen"] == a2["last_seen"] == T(2019, 1, 1)
    # list 2: the address's occupiers, across kinds (the business's "St" is the residential's "Street")
    at1 = sorted(k[0] for k in occ if k[1] == "1 invented street nowhere")
    assert at1 == ["business/invented shop ltd", "residential/example person a"]


def test_a_residential_address_is_a_home_and_so_is_a_business_at_it():
    items, reader = _history()
    got = load.reading(items, reader)
    for o in got["rows"]["observations"]:
        assert o["address_is_home"], o["listing_kind"]            # the shop shares the residential address
    assert all(o["address_names_address"] for o in got["rows"]["observations"])
    shop = read.Listing("business", "Elsewhere Shop", "9 Other Street, Nowhere", None, "listing 1")
    page = {"url": "https://yellow.co.nz/s", "url_key": "yellow.co.nz/s", "source_host": "yellow.co.nz",
            "digests": {"Q"}, "capture_at": T(2020, 1, 1), "archive": "live", "digest": "Q", "document": SHA["9"],
            "record_sha256": SHA["9"], "listings": [shop], "profile": "p", "profile_version": 1}
    (o,) = load.sightings([page], [])
    assert not o["address_is_home"]                               # a business at no listed home is shown
    unproven = read.Listing("unknown", "Someone", "3 Invented Lane, Nowhere", None, "listing 1")
    (o,) = load.sightings([dict(page, listings=[unproven])], [])
    assert o["listing_kind"] == "residential" and o["address_is_home"]   # unproven: residential


def test_the_address_shape_flag():
    assert read.names_address("12 Invented Street, Nowhere") and read.names_address("PO Box 123, Nowhere")
    assert not read.names_address("12 Invented Street Limited")   # a company named for its address
    assert not read.names_address("Invented Shop") and not read.names_address(None)


# ── the published views (SQL, in a scratch schema of the sample database) ───────────────────────────────────────

def _db_or_skip():
    from support import db
    if os.environ.get("QV4_NO_DB") or not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no sample database environment here (QV4_NO_DB, or no credential file)")


def test_the_published_view_flags_a_residential_address_and_does_not_carry_it():
    """publish.sql is read: every view carries address_is_home beside the address and blanks a home's address."""
    sql = open(os.path.join(HERE, "publish.sql"), encoding="utf-8").read()
    for view in ("directory_listings", "directory_party_addresses"):
        body = sql.split(f"CREATE OR REPLACE VIEW pub.{view} AS", 1)[1].split(";", 1)[0]
        assert "CASE WHEN o.address_is_home THEN NULL ELSE o.address END AS address" in body or \
            "CASE WHEN c.address_is_home THEN NULL ELSE c.address END AS address" in body
        assert "address_is_home" in body and "address_names_address" in body
    occ = sql.split("CREATE OR REPLACE VIEW pub.directory_address_occupiers AS", 1)[1].split(";", 1)[0]
    assert "WHERE NOT c.address_is_home" in occ
    priv = open(os.path.join(HERE, "pub_private.sql"), encoding="utf-8").read()
    assert "address_is_home" in priv and not re.search(r"VIEW pub\.", priv)


def test_the_published_view_flags_a_residential_address_in_the_database():
    _db_or_skip()
    from support import db
    from registers.directories import check
    schema = "scratch_directories_test"
    items, reader = _history()
    shop = b"<html>a shop elsewhere</html>"
    items.append(item(page_record("https://yellow.co.nz/elsewhere"), shop, sha="c", file_sha="d", corpus="estate-yellow"))
    reader2 = lambda p, u, h, w: (reader(p, u, h, w) if p != shop else  # noqa: E731
                                  [read.Listing("business", "Elsewhere Shop", "9 Other Street, Nowhere", "00 000 0009",
                                                "listing 1")])
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as conn:
        try:
            conn.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
            load.build(conn, schema, items, reader2)
            conn.execute(load.sql("publish.sql", schema))
            conn.execute(load.sql("pub_private.sql", schema))
            rows = conn.execute(f"SELECT listing_kind, address, address_is_home, phone FROM {schema}.pub_directory_listings "
                                "ORDER BY capture_at").fetchall()
            res = [r for r in rows if r[0] == "residential"]
            assert res and all(r[1] is None and r[2] is True and r[3] is None for r in res)
            biz = [r for r in rows if r[0] == "business" and not r[2]]
            assert biz and all(r[1] is not None for r in biz)
            n = conn.execute(f"SELECT count(*) FROM {load.private_of(schema)}.pub_private_directory_listings WHERE address_is_home "
                             "AND address IS NOT NULL").fetchone()[0]
            assert n == len([r for r in rows if r[2]])                   # whole in the private view, flagged
            homes = conn.execute(f"SELECT count(*) FROM {schema}.pub_directory_address_occupiers "
                                 "WHERE address_is_home").fetchone()[0]
            assert homes == 0
            assert check.reading(conn, schema, pub=schema) == []
        finally:
            conn.rollback()


# ── the lane's shape, its profiles and its job ──────────────────────────────────────────────────────────────────

def test_the_lane_folder_meets_the_contract():
    from support import lane
    assert lane.check_folder(HERE) == []


def test_each_kind_has_a_draft_profile_with_recognition_markers():
    lines = [json.loads(x) for x in open(os.path.join(HERE, "profiles-proposed.jsonl"), encoding="utf-8") if x.strip()]
    by = {p["slug"]: p for p in lines}
    for kind, (slug, version) in read.PROFILE.items():
        p = by[slug]
        assert p["version"] == version and p["kind"] == "document-profile"
        assert p["status"] == "draft-until-samples", slug
        assert p["recognise"]["landmarks"], slug
    assert set(by) == {s for s, _ in read.PROFILE.values()}


def test_the_load_job_is_catalogued_and_off_until_the_corpora_are_served():
    jobs = tomllib.load(open(os.path.join(REPO, "support", "scheduler", "jobs.toml"), "rb"))["jobs"]
    j = jobs[load.JOB]
    assert j["enabled"] is False and j["command"] == ["python", "-m", "registers.directories.load", "--job"]
    pull = jobs["qv4-mcp-pull"]["command"]
    assert not set(capture.CORPORA) & {pull[i + 1] for i, x in enumerate(pull) if x == "--corpus"}


def test_the_lane_fetches_nothing():
    for n in os.listdir(HERE):
        if n.endswith(".py"):
            src = open(os.path.join(HERE, n), encoding="utf-8").read()
            assert not re.search(r"\b(fetchgate|requests|urllib\.request|httpx|playwright|socket)\b", src), n
