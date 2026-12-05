"""Panoptic's inspector for any record or document (record.inspect; Arthur, 4 December 2026: "an inspector ... that has
all the data we have about the record/document"), and the article inspector (news.inspect), on fake data. Every name and
value here is made up; SECRET is a column the catalogue does not list, so a suppressed row must never show it."""
from __future__ import annotations

import datetime as dt

import pytest

from products.board import catalogue as cat, db, links_view, search
from products.board import panoptic as P
from products.board.panoptic import news, record
from products.board.panoptic.domain import Domain, Inspection

SECRET = "SENTINEL UNLISTED VALUE"
CHANGE = {"key": "c1", "kind": "director", "before": "", "after": "Ann Example", "subject": "Ann Example",
          "entity_key": "companies/1", "effective_on": dt.date(2026, 12, 1), "seen_on": dt.date(2026, 12, 2),
          "suppressed": False, "document": "d" * 64, "extra_column": SECRET, "reader": "registers.companies.read 3"}
ENTITY = {"key": "companies/1", "name": "Acme Limited"}


def opens(ref: str) -> str:
    return f"/open?{ref}"


@pytest.fixture
def fake(monkeypatch):
    rows = {("company_changes", "c1"): dict(CHANGE), ("company_lookups", "companies/1"): ENTITY}
    monkeypatch.setattr(search, "row", lambda conn, view, key: rows.get((view, key)))
    monkeypatch.setattr(search, "children", lambda conn, v, r, limit=200: [])
    monkeypatch.setattr(db, "rows", lambda conn, sql, params=(): [])
    monkeypatch.setattr(links_view, "links_of", lambda conn, ref: {
        "built": True, "why": "", "near": [], "related": [],
        "confirmed": [{"other": "companies:companies/1", "register": "companies", "rule": "nzbn@1", "relation": None}]})
    monkeypatch.setattr(P, "centre_of", lambda conn, ref: "company_lookups:companies/1")
    from support.docstore import landing
    monkeypatch.setattr(landing, "names_of", lambda sha, conn: ["entity-detail.json"])
    return rows


def sections(x: Inspection) -> dict:
    return {h: ls for h, ls in x.sections}


def test_a_record_shows_every_field_every_other_column_its_parent_its_document_and_its_links(fake):
    x = record.inspect(None, "company_changes:c1", opens)
    s = sections(x)
    assert "kind: director" in [l.text for l in s["Fields"]]
    assert f"extra_column: {SECRET}" in [l.text for l in s["Everything else the view holds"]]
    assert s["Entity"][0].href == "/open?company_lookups:companies/1"
    assert ("the captured document", "/doc/" + "d" * 64) in x.links
    assert "The captured document" not in s and "How it was read" not in s, "Arthur, 5 December 2026: not in the inspector"
    link = s["Confirmed links to other registers"][0]
    # a count opening the dossier, not the list (Arthur, 5 December 2026: "61 confirmed links: open the dossier")
    assert link.text == "1 confirmed link: open the dossier"
    assert link.href == "/panoptic/dossier?d=company_changes%3Ac1"
    assert "effective on 1 December 2026" in x.when


def test_a_suppressed_record_shows_only_its_catalogued_fields_and_no_links(fake):
    fake[("company_changes", "c1")]["suppressed"] = True
    x = record.inspect(None, "company_changes:c1", opens)
    s = sections(x)
    assert "Suppressed" in s and "Everything else the view holds" not in s
    assert SECRET not in repr(x)
    assert not any(h.startswith("Confirmed links") for h in s)


def test_an_unknown_row_or_view_says_so(fake):
    assert "no row with this key" in record.inspect(None, "company_changes:nope", opens).why
    assert "not a published view's row" in record.inspect(None, "no_such_view:1", opens).why


def test_the_shell_opens_the_record_where_the_domain_has_no_inspector_of_its_own(fake):
    d = Domain(key="companies", label="Companies", date_column="x", stories=lambda *a, **k: [])
    html = P.inspector(d, None, "company_changes:c1", {})
    assert "Everything else the view holds" in html and "open on the board, with its graph" in html
    mine = Domain(key="companies", label="Companies", date_column="x", stories=lambda *a, **k: [],
                  inspect=lambda conn, ref: None)
    assert "Everything else the view holds" in P.inspector(mine, None, "company_changes:c1", {})


def test_the_address_opens_a_catalogued_row_or_an_article_and_nothing_else():
    assert P.opened({"open": ["company_changes:c1"]}) == "company_changes:c1"
    assert P.opened({"open": ["news_read:example.nz/a"]}) == "news_read:example.nz/a"
    assert P.opened({"open": ["entity:g1"]}) == "" and P.opened({"open": ["bogus:1"]}) == ""


def test_every_domain_story_names_a_row_its_inspector_can_open():
    """Each domain's story constructors set `inspect` to a catalogued view (or the news article ref)."""
    import inspect as pyinspect
    from products.board import paper
    from products.board.panoptic import companies, councils, diaries, gazette, hansard
    for mod in (companies, councils, diaries, gazette, hansard, paper):
        src = pyinspect.getsource(mod)
        refs = [part.split(":", 1)[0] for part in src.split('inspect=f"')[1:]]
        assert refs, mod.__name__
        for view in refs:
            assert view in cat.BY_NAME or view in P.OWN_REFS, (mod.__name__, view)


def test_an_article_shows_its_names_quotes_roles_tones_subjects_and_text(monkeypatch):
    a = {"url_key": "example.nz/a", "url": "https://example.nz/a", "host": "example.nz", "title": "A headline",
         "author": "A Writer", "published_at": dt.datetime(2026, 12, 3, 9, 0), "opening": "It began.", "outcome": "read",
         "model": "m", "reader": "r 1", "capture_sha256": "e" * 64}

    def rows(conn, sql, params=()):
        if "from pub.news_read where" in sql:
            return [a] if params[0] == a["url_key"] else []
        if "from pub.news_entities" in sql:
            return [{"entity": "e1", "name": "Acme Limited", "kind": "organisation", "mentions": 3, "in_headline": True,
                     "quoted": False, "in_role": False, "office": False},
                    {"entity": "e2", "name": "Bo Example", "kind": "person", "mentions": 1, "in_headline": False,
                     "quoted": True, "in_role": True, "office": False}]
        if "from pub.news_ties" in sql:
            return [{"entity": "e1", "entity_id": "companies:companies/1", "status": "tied", "candidates": 1, "rule": "name"}]
        if "from pub.news_read_items" in sql:
            return [{"kind": "quotes", "n": 0, "kept": True, "rule": "",
                     "item": {"speaker": "e2", "text": "We will appeal", "form": "direct", "about": ["e1"]}},
                    {"kind": "roles", "n": 0, "kept": True, "rule": "", "item": {"who": "e2", "role": "director", "of": "e1"}},
                    {"kind": "sentiment", "n": 0, "kept": True, "rule": "",
                     "item": {"from": "e2", "toward": "e1", "value": "negative", "evidence": "It was poor."}}]
        if "from pub.news_subjects" in sql:
            return [{"subject": "courts", "said": "Courts", "broad": True}]
        if "from pub.news_read_text" in sql:
            return [{"text": "First paragraph.\n\nSecond paragraph."}]
        raise AssertionError(sql)
    monkeypatch.setattr(db, "rows", rows)
    x = news.inspect(None, "news_read:example.nz/a")
    s = sections(x)
    assert x.title == "A headline" and x.links[0] == ("the article (example.nz)", "https://example.nz/a")
    names = {l.text: l for l in s["Named in the article"]}
    assert names["Acme Limited"].ref == "companies:companies/1" and names["Bo Example"].ref == ""
    assert s["Quotes"][0].text == "Bo Example: “We will appeal”" and "about Acme Limited" in s["Quotes"][0].note
    assert s["Roles"][0].text == "Bo Example: director of Acme Limited"
    assert s["Tones"][0].text == "Bo Example toward Acme Limited: negative"
    assert [l.text for l in s["The text, as captured"]] == ["First paragraph.", "Second paragraph."]
    assert news.inspect(None, "court_judgments:j1") is None
    assert "no article" in news.inspect(None, "news_read:missing").why
