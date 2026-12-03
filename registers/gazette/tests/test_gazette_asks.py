"""The lane's standing request to the provider (ruling 194): every number below a year's highest that nobody holds,
in compact runs, the newest fortnight left to DigitalNZ; numbers only, never a notice's content. And the provider's
records read into the lane where neither the export nor DigitalNZ holds the notice."""
import datetime as dt
import json

from registers.gazette import asks
from registers.gazette import capture as C
from registers.gazette import read

EXPORT_SHA = "0" * 64
APPOINT = ("Pursuant to section 5 of the Example Act 2020, the Minister appoints Ann EXAMPLE as a member of the Example Board "
           "for a term of three years. Dated at Wellington this 20th day of October 2026. HON JANE MINISTER, Minister.")


class _Conn:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, *a):
        assert "FROM gazette.notices" in sql
        return self

    def fetchall(self):
        return self.rows


def test_runs_and_compact():
    held = {(2019, n) for n in (1, 2, 5, 9)} | {(2020, 1), (2020, 2)}
    r = asks.runs(held)
    assert r == {2019: [(3, 4), (6, 8)]} and asks.compact(r[2019]) == "3-4,6-8"
    assert asks.numbers(["2019-au12", "2019-GO3", "junk"]) == {(2019, 12), (2019, 3)}


def test_the_file_names_numbers_only_and_leaves_the_last_fortnight_to_digitalnz(tmp_path):
    rows = [(2019, 1, dt.date(2019, 1, 5)), (2019, 4, dt.date(2019, 1, 9)), (2019, 10, dt.date(2019, 2, 1)),
            (2026, 1, dt.date(2026, 1, 3)), (2026, 5, dt.date(2026, 11, 30))]
    p = tmp_path / "gazette.json"
    got = asks.write(_Conn(rows), path=str(p), now=dt.datetime(2026, 12, 3, tzinfo=dt.timezone.utc), answered={(2019, 7)})
    o = json.loads(p.read_text())
    assert o["missing_by_year"] == {"2019": "2-3,5-6,8-9"}, "2026's 2-4 sit below a notice of the last fortnight"
    assert o["missing"] == got["missing"] == 6 and o["corpus"] == asks.CORPUS and o["listed"] == 15
    assert set(o) == {"schema_version", "corpus", "source", "listed", "missing", "grace_days", "missing_by_year", "asked",
                      "request_id", "written_at"}, "no notice's content leaves in the file"
    # the shape checks.source_lights.lane_asks folds into the provider's page: a corpus and a positive whole `missing`
    assert isinstance(o["missing"], int) and o["missing"] > 0 and o["corpus"]


def _prov(nid, text=APPOINT, rid="r1", **kw):
    return {"id": rid, "notice_id": nid, "title": "Appointment of Members of the Example Board", "text": text,
            "published_on": "2019-05-02", "url": f"https://gazette.govt.nz/notice/id/{nid}", **kw}


def test_the_provider_s_record_reads_into_the_export_s_shape_and_a_never_published_number_is_answered():
    line, never = C.line_of_record(_prov("2019-GO2000"), "c" * 64)
    assert never is None and line["notice"] == "2019-go2000" and line["_document"] == "c" * 64
    assert line["_note"] == C.PROVIDER_NOTE and line["_provider"] and line["published_on"] == "2019-05-02"
    assert C.line_of_record(_prov("2019-go2001", text="", kind="not published"), "c" * 64) == (None, "2019-go2001")
    assert C.line_of_record({"id": "x", "url": "https://gazette.govt.nz/notice/id/2019-au5"}, "c" * 64) == (None, None), \
        "a record with no text is never a notice read empty"
    assert C.line_of_record({"id": "issue-12", "text": "an issue"}, "c" * 64) == (None, None)
    pf, _ = C.line_of_record({"id": "p9", "kind": "gazette_notice", "text": "x", "page_fields": {"Notice Number": "2019-AU7"}},
                             "c" * 64)
    assert pf["notice"] == "2019-au7", "the notice number from the provider's labelled fields"


def test_a_provider_notice_is_read_only_where_neither_the_export_nor_digitalnz_holds_it():
    held = {"notice": "2019-go1000", "article": "x", "old_article": "x", "url": "u",
            "title": "Appointment of Members of the Example Board", "published_on": "2019-03-10",
            "posted_on": "2019-03-10", "old_type": None, "text": APPOINT}
    export = (json.dumps(held) + "\n").encode()
    rec = {"id": 1, "title": "Appointment of Members of the Example Board", "dc_identifier": ["Notice Number: 2019-go1500"],
           "landing_url": "https://gazette.govt.nz/notice/id/2019-go1500", "date": ["2019-04-01T00:00:00Z"], "fulltext": APPOINT}
    page = json.dumps({"search": {"result_count": 1, "results": [rec]}}).encode()
    prov = [C.line_of_record(_prov(n, rid=n), "d" * 64)[0] for n in ("2019-go1000", "2019-go1500", "2019-go2000")]
    res = read.read(export, EXPORT_SHA, pages=[("a" * 64, page)], provider=prov)
    by = {r["filed"]["notice"]: r for r in res.notices}
    assert by["2019-go1000"]["document"] == EXPORT_SHA and by["2019-go1500"]["document"] == "a" * 64
    assert by["2019-go2000"]["document"] == "d" * 64 and by["2019-go2000"]["filed"]["source_note"] == C.PROVIDER_NOTE
    assert any(a["filed"]["notice"] == "2019-go2000" for a in res.appointments), "read by the same readers"
    assert res.counts["from_provider"] == 1 and res.counts["from_digitalnz"] == 1
