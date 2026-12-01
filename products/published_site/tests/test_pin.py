"""A build is pinned to a frozen release's listing: hashes in, folders counted, a bad file refused."""
import json

import pytest

from products.published_site import pin


def write(tmp_path, version, rows, files=None):
    p = tmp_path / f"{version}.jsonl"
    with open(p, "w", encoding="utf-8") as f:
        f.write(json.dumps({"version": version, "listed_at": "2026-10-20T07:30:00+13:00", "root": "/x/staging",
                            "files": len(rows) if files is None else files, "bytes": 3}) + "\n")
        for r in rows:
            f.write(json.dumps(r) + "\n")
    return str(p)


def test_a_listing_loads_its_hashes_and_folders(tmp_path):
    p = write(tmp_path, "2026-10-20T0620", [
        {"path": "ec-donations/a.pdf", "bytes": 1, "mtime": "x", "sha256": "a" * 64},
        {"path": "ec-donations/b.pdf", "bytes": 1, "mtime": "x", "sha256": "b" * 64},
        {"path": "linz/c.csv", "bytes": 1, "mtime": "x", "sha256": "c" * 64}])
    L = pin.load(p)
    assert L.version == "2026-10-20T0620" and L.files == 3
    assert L.holds("a" * 64) and not L.holds("d" * 64) and not L.holds(None)
    assert L.folders == {"ec-donations": 2, "linz": 1}
    assert pin.versions(str(tmp_path)) == ["2026-10-20T0620"] and pin.latest(str(tmp_path)) == "2026-10-20T0620"


def test_a_short_or_headerless_listing_is_refused(tmp_path):
    p = write(tmp_path, "v1", [{"path": "a/b", "bytes": 1, "mtime": "x", "sha256": "a" * 64}], files=2)
    with pytest.raises(ValueError, match="header says 2"):
        pin.load(p)
    q = tmp_path / "v2.jsonl"
    q.write_text(json.dumps({"path": "a/b", "sha256": "a" * 64}) + "\n")
    with pytest.raises(ValueError, match="not a release listing"):
        pin.load(str(q))
    assert pin.latest(str(tmp_path / "nowhere")) is None


class Views:
    def __init__(self, **views):
        self._cache = {}
        self.views = views

    def get(self, view):
        return self._cache.get(view) or self.views.get(view.split(".")[1], [])


def totals_row(key, document, **kw):
    return {"key": key, "document": document, "page": 1, "place": "declaration", "year": 2023, "surname": "RUSH", "electorate": "Ōtaki",
            "party": "ACT New Zealand", "status": "unlisted", "replaced_by": None, "placed_by": "spreadsheet name", "donations": 12.0,
            "expenses": 3.0, "loans": 0.0, "commission_donations": 0.0, "commission_expenses": 0.0, "commission_loans": None,
            "commission_file": "a" * 64, "commission_key": "a" * 64 + "/254", "read_from": "text", **kw}


def test_a_return_that_came_after_the_listing_is_shown_as_the_commission_row_the_listing_holds():
    """27 November 2026: nine returns landed after the listing; the view had withdrawn their Commission rows, so nine
    candidates with a nil return showed none and the candidate-money gate refused every build."""
    from products.published_site import build as B
    listing = pin.Listing(version="v", listed_at="x", root="/x", files=2, bytes=1, hashes=frozenset({"a" * 64, "c" * 64}))
    rows = [totals_row("b" * 64 + "/declaration", "b" * 64),                      # arrived after the listing
            totals_row("c" * 64 + "/declaration", "c" * 64, commission_key=None, commission_file=None),   # held
            totals_row("d" * 64 + "/declaration", "d" * 64, commission_key="e" * 64 + "/1", commission_file="e" * 64),  # spreadsheet not held
            totals_row("f" * 64 + "/declaration", "f" * 64, status="replaced", replaced_by="g", commission_key="a" * 64 + "/9")]
    t = Views(candidate_return_totals=rows)
    left = B.pin_tables(t, listing)["pub.candidate_return_totals"]
    kept = {r["key"]: r for r in t._cache["pub.candidate_return_totals"]}
    assert set(kept) == {"a" * 64 + "/254", "c" * 64 + "/declaration"}
    c = kept["a" * 64 + "/254"]
    assert c["document"] == "a" * 64 and c["read_from"] == "commission" and c["status"] == "current" and c["sheet_row"] == 254
    assert c["donations"] is None and c["expenses"] is None and c["commission_donations"] == 0.0, "the late return's own figures are not shown"
    assert left == {"rows": 4, "kept": 2, "left_out": 3, "commission_rows": 1}
