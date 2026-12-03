"""Several monthly packages laid one over the other (ruling 186, 1 December 2026). Invented names and zips; no database."""
import contextlib
import hashlib
import io
import zipfile

import pytest

from registers.companies import capture, check, load, monthly, read
from registers.companies.tests.test_companies_package import AUG, CORE, JUL, OCT, PSHA, SHA, _export, _runs, _zip

NOV, NSHA = "companies-2026-11", "2" * 64


def _both(part, lines, runs, oct_zip, nov_zip):
    # given out of order on purpose: they are laid by label
    return read.read(part, _export(part, lines, runs), SHA, package=[(NOV, nov_zip, NSHA), (OCT, oct_zip, PSHA)])


def test_november_over_october_keeps_the_role_october_had_and_no_end_date_is_written():
    def d(n, last):
        return f"9429000000001,EXAMPLE LIMITED,01/0{n}/2019,X,,{last},,,"
    r = _both("directors", [], _runs("directors", 0, 0),
              _zip({"companies_director.csv": [d(1, "Stays"), d(2, "Leaves")]}),
              _zip({"companies_director.csv": [d(1, "Stays"), d(3, "Joins")]}))
    by = {x["filed"]["last_name"]: x for x in r.rows["directors"]}

    def window(k):
        return by[k]["filed"]["first_file"], by[k]["filed"]["last_file"], by[k]["filed"]["in_latest"], by[k]["document"]
    assert window("Stays") == (OCT, NOV, True, NSHA)
    assert window("Leaves") == (OCT, OCT, False, PSHA)
    assert window("Joins") == (NOV, NOV, True, NSHA)
    assert all(x["filed"]["ended_on"] is None for x in by.values())


def test_an_entity_changed_twice_keeps_both_states_and_a_body_dropped_is_not_in_the_latest():
    def e(status):
        return f"9429000000001,11,Example Limited,01/01/2020,,LTD,{status}"
    s = "9429000000009,99,Old Society,Incorporated Society,REGISTERED,01/01/1951,,,,,,,,,,,,"
    line = {"t": "entity", "register": "companies", "nzbn": "9429000000001", "number": "11", "name": "Example Limited",
            "type": "LTD", "status": "A", "registered_on": "2020-01-01", "removed_on": None, "files": [JUL, AUG],
            "last_file": AUG}
    r = _both("entities", [line], _runs("entities", 1, 1),
              _zip({"companies_core_data.csv": [e("B")], "other_incorporated_entities_core_data.csv": [s, s]}),
              _zip({"companies_core_data.csv": [e("C")]}))
    assert [(x["filed"]["file"], x["filed"]["status"]) for x in r.rows["entity_states"]] == [(AUG, "A"), (OCT, "B")]
    by = {x["filed"]["register"]: x["filed"] for x in r.rows["entities"]}
    assert by["companies"]["status"] == "C" and by["companies"]["last_file"] == NOV
    assert (by["other_incorporated"]["last_file"], by["other_incorporated"]["in_latest"]) == (OCT, False)
    assert [(i, c) for i, _, w, c in r.set_aside if "already gave" in w] == [(f"{PSHA}/{OCT}", 1)]


def test_an_insolvency_line_keeps_its_key_and_one_that_left_is_a_row_no_longer_current():
    a = "9429000000001,EXAMPLE LIMITED,05/03/2020,Liquidation,,Pat,,One,05/03/2020,,FIRM,"
    b = "9429000000001,EXAMPLE LIMITED,05/03/2020,Liquidation,,Pat,,Two,05/03/2020,,FIRM,"
    closed = b.replace("05/03/2020,,FIRM", "05/03/2020,01/10/2026,FIRM")
    o, n = _zip({"companies_insolvency.csv": [a, b]}), _zip({"companies_insolvency.csv": [a, closed]})
    before = {x["filed"]["appointee"]: x["key"] for x in read.read_package((OCT, o, PSHA)).rows["insolvencies"]}
    r = read.read_package([(OCT, o, PSHA), (NOV, n, NSHA)])
    after = {x["filed"]["appointee"]: x for x in r.rows["insolvencies"] if x["filed"]["in_latest"]}
    assert after["Pat One"]["key"] == before["Pat One"] and after["Pat One"]["filed"]["last_file"] == NOV
    assert after["Pat Two"]["key"] != before["Pat Two"] and after["Pat Two"]["document"] == NSHA
    (left,) = [x for x in r.rows["insolvencies"] if not x["filed"]["in_latest"]]
    assert left["key"] == before["Pat Two"] and (left["document"], left["filed"]["last_file"]) == (PSHA, OCT)
    assert left["filed"]["vacated_on"] is None and left["place"] == "companies_insolvency.csv line 3"
    assert r.set_aside == [] and r.counts["not_in_the_latest"] == r.counts["insolvencies.not_in_latest"] == 1


def test_the_latest_package_s_private_lines_are_whole_and_an_earlier_one_s_kept_where_it_differs():
    cols = ("document", "place", "nzbn", "gst_number", "file")
    given = {"o": [("1", "A"), ("2", "B")], "n": [("1", "A"), ("1", "A"), ("2", "C")]}

    def rows(data, label, sha, only=None):
        for i, (nzbn, g) in enumerate(given[data]):
            yield {"document": sha, "place": str(i), "nzbn": nzbn, "gst_number": g, "file": label}
    got = list(load._latest_first([(OCT, "o", PSHA), (NOV, "n", NSHA)], rows, cols))
    assert [(x[2], x[3], x[4]) for x in got] == [("1", "A", NOV), ("1", "A", NOV), ("2", "C", NOV), ("2", "B", OCT)]


def test_a_file_that_gives_no_row_is_counted_and_no_gst_number_is_in_the_reason():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("companies_core_data.csv", CORE + "\n")
        z.writestr("companies_gst.csv", "NZBN,ENTITY_NAME,START_DATE,GST_NUMBER\n9429000000001,X,01/01/2020,999-INVENTED\n")
        z.writestr("companies_website.csv", "NZBN,WEBSITE\n1,a\n2,b\n")
        z.writestr("new.csv", "A\n1\n")
    got = {n: (w, c) for n, w, c in monthly.unread_lines(buf.getvalue())}
    assert {n: c for n, (w, c) in got.items()} == {"companies_gst.csv": 1, "companies_website.csv": 2, "new.csv": 1}
    assert "private" in got["companies_gst.csv"][0] and "does not know" in got["new.csv"][0]
    assert not any("INVENTED" in w for w, _ in got.values())
    (g,) = monthly.gst_rows(buf.getvalue(), NOV, NSHA)
    assert (g["nzbn"], g["started_on"], g["gst_number"]) == ("9429000000001", "2020-01-01", "999-INVENTED")
    assert set(load.GST_COLUMNS) == set(g)


def test_a_pinned_package_inside_the_folder_zip_is_taken_out_by_its_hash(tmp_path, monkeypatch):
    inner = _zip({})
    path = tmp_path / "folder.zip"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("f/agreement.pdf", b"x")
        z.writestr("f/other.zip", b"y")
        z.writestr("f/pkg.zip", inner)
    kept = path.read_bytes()
    sha = hashlib.sha256(inner).hexdigest()
    monkeypatch.setattr(monthly, "PACKAGES", {NOV: ("pkg.zip", sha, "2026-12-01T00:00:00+13:00", "2026-11-02")})
    landed = []

    class Ref:
        sha256 = sha
    monkeypatch.setattr(capture, "land", lambda data, **k: landed.append(data) or (Ref, True))

    def land():
        return capture.land_package(str(path), connect=lambda: contextlib.nullcontext(None), log=lambda s: None)
    assert land() == NOV
    assert landed == [inner] and path.read_bytes() == kept
    monkeypatch.setattr(monthly, "PACKAGES", {})
    with pytest.raises(LookupError):
        land()


def test_the_package_check_fails_when_one_line_is_not_accounted_for():
    want = check.PACKAGE_LINES[NOV]

    class Conn:
        off = 0

        def execute(self, q, args=()):
            part = next((p for p, t in check._PART_TABLE.items() if f"FROM {t} " in q), None)
            n = (NOV if "max(last_file)" in q else
                 want["vanished"][part] if "NOT in_latest" in q else
                 want["package"] if "set_aside" in q and args[0] == "package" else
                 0 if "set_aside" in q else
                 want[part] - (self.off if part == "directors" else 0))
            return type("R", (), {"fetchone": lambda s: (n,)})()
    c = Conn()
    assert check.package_failed(c, lambda n: n)[1] == []
    c.off = 1
    assert check.package_failed(c, lambda n: n)[1] == [
        f"{NOV} directors: {want['directors']:,} lines, {want['directors'] - 1:,} accounted for"]


def test_publish_puts_back_another_lane_s_view_on_the_wiped_tables():
    """1 December 2026: the publish would have taken pub.insolvency_companies, which only its own lane makes again."""
    from support import db
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as conn:
        conn.execute("CREATE SCHEMA scratch_pub")
        conn.execute("CREATE SCHEMA scratch_lane")
        conn.execute("CREATE TABLE scratch_lane.entities (a int)")
        conn.execute("CREATE VIEW scratch_pub.mine AS SELECT a FROM scratch_lane.entities")
        conn.execute("CREATE VIEW scratch_pub.theirs AS SELECT a + 1 AS b FROM scratch_pub.mine")
        conn.execute("COMMENT ON VIEW scratch_pub.theirs IS 'it''s theirs'")
        conn.execute("GRANT SELECT ON scratch_pub.theirs TO PUBLIC")
        got = load.other_views(conn, "scratch_lane", own=("scratch_pub.mine",))
        assert [v[0] for v in got] == ["scratch_pub.theirs"] and got[0][3] == ["GRANT SELECT ON scratch_pub.theirs TO PUBLIC"]
        conn.execute("ALTER VIEW scratch_pub.theirs RENAME TO theirs_before")
        load.put_back(conn, got)
        conn.execute("INSERT INTO scratch_lane.entities VALUES (1)")
        assert conn.execute("SELECT b FROM scratch_pub.theirs").fetchone()[0] == 2
        assert conn.execute("SELECT obj_description('scratch_pub.theirs'::regclass, 'pg_class')").fetchone()[0] == "it's theirs"
        conn.rollback()
    assert "pub.companies" in load.own_views() and "pub.insolvency_companies" not in load.own_views()


def test_a_package_s_file_row_carries_the_package_s_own_date_and_its_rows():
    """3 December 2026 (card the-companies-lane-publishes-no-list-of-its-monthly-files)."""
    got = []

    class Conn:
        def execute(self, q, args=()):
            got.append((q, args))
            return type("R", (), {"fetchone": lambda s: ("2026-07-10",)})()
    load.monthly_files(Conn(), "s", False, [("entities", SHA, "e")], [(NOV, b"", NSHA)],
                       {("entities", JUL): 5, ("entities", NOV): 7, ("directors", NOV): 3, ("shareholders", NOV): 4})
    rows = [a for q, a in got if q.startswith("INSERT")]
    assert rows[0][:6] == (JUL, capture.EXPORTS["entities"][0], SHA, "2026-07-10", load.EXPORT_CUT_BASIS, None)
    assert rows[-1] == (NOV, monthly.PACKAGES[NOV][0], NSHA, monthly.PACKAGES[NOV][3], load.PACKAGE_CUT_BASIS,
                        monthly.PACKAGES[NOV][2], 7, 3, 4)
    assert len(rows) == 2              # August is not read here
