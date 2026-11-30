"""Every gate beside the snapshot gate is shown failing on a planted defect, so a green gate means something."""
import json
import os

import pytest

from products.published_site import build as B
from products.published_site import gates, paths, read, redact, version
from products.published_site.tests import fixtures as X
from products.published_site.tests.test_pin import write as write_listing


@pytest.fixture
def built(monkeypatch, tmp_path):
    monkeypatch.setattr(read, "Tables", X.FakeTables)
    monkeypatch.setattr(read, "product_connect", lambda: X.NoConn())
    monkeypatch.setattr(read, "read_connect", lambda: X.NoConn())
    monkeypatch.setattr(read, "document_names", lambda conn, hashes: {h: [f"{h[:6]}.pdf"] for h in hashes if h})
    monkeypatch.setattr(gates, "GATES", [g for g in gates.GATES if g[0] not in ("commission",)])
    os.makedirs(tmp_path / "listings")
    rows = [{"path": f"ec-donations/{h[:4]}.pdf", "bytes": 1, "mtime": "x", "sha256": h} for h in X.D.values()]
    write_listing(tmp_path / "listings", "2026-10-20T0620", rows)
    out = str(tmp_path / "out")
    ok, stamp, lines = B.build("2026-10-20T0620", out, stamp="2026-10-20T0900", listings_folder=str(tmp_path / "listings"), log=lambda s: None)
    assert ok, lines
    return out, os.path.join(out, "v", stamp)


def plant(vdir, rel, change):
    p = os.path.join(vdir, rel)
    with open(p, encoding="utf-8") as f:
        obj = json.load(f)
    change(obj)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(obj, f)


def test_the_address_gate_sees_a_street_a_box_and_a_rural_delivery(built):
    out, vdir = built
    assert gates.addresses(vdir)[0]
    for text in ("12 Queen Street, Auckland 1010", "PO Box 1234, Wellington", "RD 3 Kaiapoi", "4/18 Kōwhai Rd"):
        plant(vdir, paths.path("home"), lambda o, t=text: o.update({"basis": {"parties": t}}))
        ok, line = gates.addresses(vdir)
        assert not ok and "data/home.json at basis.parties" in line and text not in line, (text, line)
    plant(vdir, paths.path("home"), lambda o: o.update({"basis": {"parties": "one figure per year"}}))
    assert gates.addresses(vdir)[0]


def test_the_suppression_gate_and_the_redaction(built):
    out, vdir = built
    forms = [redact.form_key("Jane Q Donor")]
    ok, line = gates.suppressed(vdir, {"suppressed_forms": forms})
    assert not ok and "still carry a suppressed form" in line
    page = json.load(open(os.path.join(vdir, paths.path("donor", "Jane Q Donor"))))
    red, n = redact.redact(page, forms)
    assert n >= 2 and red["name"] == redact.MARK and red["history"][0]["donor_filed"] == redact.MARK
    assert red["history"][0]["amount"] == page["history"][0]["amount"] and red["totals"] == page["totals"]
    assert redact.find(red, forms) == 0
    assert gates.suppressed(vdir, {"suppressed_forms": []})[0]


def test_the_donor_fold_gate_misses_a_page_and_a_shared_key(built):
    out, vdir = built
    assert gates.donor_fold(vdir)[0]
    os.remove(os.path.join(vdir, paths.path("donor", "Jane Q Donor")))
    ok, line = gates.donor_fold(vdir)
    assert not ok and "has no donor page" in line
    plant(vdir, paths.path("donor", "Big Co Limited"), lambda o: o.update({"name_key": "open year giver"}))
    ok, line = gates.donor_fold(vdir)
    assert "share the name key" in line


class FakeConn:
    def __init__(self, rows):
        self.rows = rows

    def execute(self, sql, params=()):
        return iter(self.rows)


def test_the_commission_gate_reads_the_table_again_and_sees_a_wrong_figure(built):
    out, vdir = built
    table = [("ACT New Zealand", 2023, 40000.0, 1), ("ACT New Zealand", 2026, 25000.0, 1), (None, 2026, 5.0, 1)]
    ok, line = gates.commission(vdir, {"conn": FakeConn(table), "years": list(range(2017, 2027))})
    assert ok and "2 party-years" in line and "unresolved" in line, line
    plant(vdir, paths.path("home"), lambda o: [p.update({"disclosed_by_year": {"2023": 1.0, "2026": 25000.0}}) for p in o["parties"] if p["key"] == X.A])
    ok, line = gates.commission(vdir, {"conn": FakeConn(table), "years": list(range(2017, 2027))})
    assert not ok and "ACT New Zealand 2023: version $1.00, the Commission's table $40,000.00" in line
    assert not gates.commission(vdir, {"years": [2017]})[0]


def _first_row(o, **change):
    o["history"][0].update(change)
    o["totals"]["total"] = sum(r["amount"] for r in o["history"] if r["counts"])


def test_the_compare_gate_refuses_a_fall_unless_allowed(built, tmp_path):
    import shutil
    out, vdir = built
    prev = str(tmp_path / "prev")
    shutil.copytree(vdir, prev)
    assert gates.compare(vdir, {"previous": prev})[0]
    page = paths.path("donor", "Jane Q Donor")
    plant(prev, page, lambda o: _first_row(o, amount=99999.0))
    ok, line = gates.compare(vdir, {"previous": prev})
    assert not ok and "0 row(s) gone, 1 fell" in line, line
    ok, line = gates.compare(vdir, {"previous": prev, "allow_drop": True})
    assert ok and "(--allow-drop)" in line
    assert gates.compare(vdir, {})[0]
    assert not gates.compare(vdir, {"previous": str(tmp_path / "nothing")})[0]
    # a row that vanished is a fall though another row makes the page's total up
    shutil.rmtree(prev)
    shutil.copytree(vdir, prev)
    plant(vdir, page, lambda o: o["history"][0].update({"ref": "party_returns:another"}))
    ok, line = gates.compare(vdir, {"previous": prev})
    assert not ok and "1 row(s) gone, 0 fell" in line and "1 new" in line, line


def test_the_compare_gate_passes_a_fold_and_a_renamed_page_and_never_a_total_its_rows_do_not_make(built, tmp_path):
    """Four days refused in October: pages renamed and folded, every cited row still there."""
    import shutil
    out, vdir = built
    prev = str(tmp_path / "prev")
    shutil.copytree(vdir, prev)
    page, other = paths.path("donor", "Jane Q Donor"), paths.path("donor", "Big Co Limited")
    with open(os.path.join(vdir, page), encoding="utf-8") as f:
        jane = json.load(f)
    os.remove(os.path.join(vdir, page))
    def fold(o):
        o["history"] += jane["history"]
        o["totals"]["total"] += jane["totals"]["total"]
        o["name_key"] = "big co"
    plant(vdir, other, fold)
    ok, line = gates.compare(vdir, {"previous": prev})
    assert ok and "0 row(s) gone, 0 fell ($0.00 in all)" in line, line
    plant(vdir, other, lambda o: o["totals"].update({"total": 1.0}))
    ok, line = gates.compare(vdir, {"previous": prev, "allow_drop": True})
    assert not ok and "total other than their rows" in line


def test_the_compare_gate_takes_a_covered_disclosure_as_sighted_and_an_uncounted_return_row_as_a_fall(built, tmp_path):
    import shutil
    out, vdir = built
    prev = str(tmp_path / "prev")
    shutil.copytree(vdir, prev)
    page = paths.path("donor", "Jane Q Donor")
    for source, fine in (("disclosure", True), ("return", False)):
        plant(prev, page, lambda o: _first_row(o, source=source, counts=True))
        plant(vdir, page, lambda o: _first_row(o, source=source, counts=False))
        ok, line = gates.compare(vdir, {"previous": prev})
        assert ok is fine, (source, line)


def test_a_second_build_compares_against_the_first(built, monkeypatch):
    out, vdir = built
    plant(vdir, paths.path("donor", "Jane Q Donor"), lambda o: _first_row(o, amount=99999.0))
    ok, stamp, lines = B.build("2026-10-20T0620", out, stamp="2026-10-20T0901", listings_folder=os.path.join(os.path.dirname(out), "listings"), log=lambda s: None)
    assert not ok and any("FAIL  compare" in l for l in lines)
    rows = [json.loads(l) for l in open(os.path.join(out, "RELEASES.jsonl"))]
    assert rows[-1]["action"] == "refused"
    ok, stamp, lines = B.build("2026-10-20T0620", out, stamp="2026-10-20T0902", listings_folder=os.path.join(os.path.dirname(out), "listings"),
                               log=lambda s: None, allow_drop=True)
    assert ok


def test_the_statements_gate_recounts_the_lane_by_sql(built):
    out, vdir = built
    ctx = {"conn": X.NoConn(), "years": list(range(2017, 2027))}
    ok, line = gates.statements(vdir, ctx)
    assert ok and "1 parties' statements" in line, line
    rel = paths.path("subject", "party", "ACT New Zealand")
    plant(vdir, rel, lambda o: o["financials"].pop())
    ok, line = gates.statements(vdir, ctx)
    assert not ok and "page lists 1 statement(s)" in line, line
    plant(vdir, rel, lambda o: o["financials"].append({"filed_year": 2025, "figures": {"income": {"amount": 1.0}}}))
    ok, line = gates.statements(vdir, ctx)
    assert not ok and "income" in line
    assert not gates.statements(vdir, {"conn": None, "years": [2017]})[0]


def test_the_name_keys_gate_sees_a_key_the_name_lacks_and_a_residence_word(built):
    out, vdir = built
    ok, line = gates.name_keys(vdir)
    assert ok and "keys match the name beside them" in line
    plant(vdir, paths.path("donor", "Big Co Limited"), lambda o: o.update({"name_key": "big co limited sunny village"}))
    ok, line = gates.name_keys(vdir)
    assert not ok and "2 word(s) the name lacks" in line and "sunny" not in line and "data/donor/big-co-limited" in line
    plant(vdir, paths.path("donor", "Big Co Limited"), lambda o: o.update({"name_key": "big co limited"}))
    plant(vdir, paths.path("home"), lambda o: o["donors"].__setitem__(0, dict(o["donors"][0], name_key="big co limited retirement village")))
    ok, line = gates.name_keys(vdir)
    assert not ok and "data/home.json at donors[].name_key" in line and "village" not in line
    plant(vdir, paths.path("home"), lambda o: o["donors"].__setitem__(0, dict(o["donors"][0], name_key="big co limited", name="Big Co Limited Rest Home")))
    ok, line = gates.name_keys(vdir)
    assert not ok and "a residence word in a name field" in line and "Rest Home" not in line
    plant(vdir, paths.path("home"), lambda o: o["donors"].__setitem__(0, dict(o["donors"][0], name="Big Co Limited")))
    assert gates.name_keys(vdir)[0]


def test_the_gate_s_residence_vocabulary_is_the_comparison_s():
    """The site may not import checks/ (imports run one way), so the vocabulary is copied and held equal here."""
    import re
    src = open(os.path.join(os.path.dirname(gates.__file__), "..", "..", "checks", "comparison.py"), encoding="utf-8").read()
    m = re.search(r"^RESIDENCE_WORDS = (\(.*?\))$", src, re.M | re.S)
    assert m, "checks/comparison.py has no RESIDENCE_WORDS tuple"
    assert tuple(eval(m.group(1))) == gates.RESIDENCE_WORDS
