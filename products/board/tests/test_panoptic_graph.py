"""Panoptic's graph for the dossier (panoptic/graph.py; Arthur, 5 December 2026, card 2026-12-05-panoptic-later.md item
7), on fake data: the data's shape, the categories, the ownership depth and its "+", cycles, joint parcels, the computed
shares, trustees and nominees, suppression, the node cap, and the section the dossier drops in. Every name here is made
up; HIDDEN is a suppressed holder's name and must never appear in anything the graph returns."""
from __future__ import annotations

import json
from decimal import Decimal

import pytest

from products.board import assets
from products.board.panoptic import graph as G

HIDDEN = "Zelda Unshown Example"


def company(key: str, name: str, status: str = "Registered") -> dict:
    return {"key": f"companies/{key}", "name": name, "nzbn": key, "number": key, "entity_type": "LTD", "status": status,
            "in_latest": True}


def holding(company_key: str, n: int, name: str, shares, parcel=None, kind: str = "individual", suppressed: bool = False) -> dict:
    return {"key": f"companies/{company_key}/shareholder/{n:04d}", "entity_key": f"companies/{company_key}",
            "shareholder_type": kind, "name": name, "holder_nzbn": None,     # the raw name even when suppressed: the worst case
            "shares": Decimal(shares), "parcel": parcel, "suppressed": suppressed, "extensive_shareholding": False}


class Fake:
    """The registers the ownership mode reads: companies by key and name, holdings by company."""

    def __init__(self, companies: list, holdings: list):
        self.by_key = {c["key"]: c for c in companies}
        self.holdings = holdings
        self.groups = {}

    def install(self, monkeypatch):
        monkeypatch.setattr(G, "read_row", lambda conn, view, key: dict(self.by_key[key]) if view == "companies" and key in self.by_key else None)
        monkeypatch.setattr(G, "group_of", lambda conn, ref: "")
        monkeypatch.setattr(G, "members", lambda conn, gid: [])
        monkeypatch.setattr(G, "hidden_of", lambda conn, ms: set())
        monkeypatch.setattr(G, "groups_of", lambda conn, refs: {r: self.groups[r] for r in refs if r in self.groups})
        monkeypatch.setattr(G, "holdings", lambda conn, keys: [h for h in self.holdings if h["entity_key"] in keys])
        monkeypatch.setattr(G, "companies_by_key", lambda conn, keys: {k: self.by_key[k] for k in keys if k in self.by_key})
        monkeypatch.setattr(G, "companies_by_nzbn", lambda conn, nzbns: {})
        monkeypatch.setattr(G, "held_by_names", lambda conn, names: [
            h for h in self.holdings if (h["name"] or "").upper() in {n.upper() for n in names if n}])
        monkeypatch.setattr(G, "held_rows", lambda conn, keys: [h for h in self.holdings if h["key"] in set(keys)])

        def by_name(conn, names):
            out = {}
            wanted = {n.upper() for n in names}
            for c in self.by_key.values():
                if c["name"].upper() in wanted:
                    out.setdefault(c["name"].upper(), []).append(c)
            return out
        monkeypatch.setattr(G, "companies_by_name", by_name)
        return self


@pytest.fixture
def group(monkeypatch):
    """Acme (the start) held 60 by Brook Holdings and 40 jointly by two people; Brook held by Example Trustees and a
    suppressed person; Example Trustees held by Acme again (a cycle)."""
    return Fake(
        [company("1", "ACME EXAMPLE LIMITED"), company("2", "BROOK HOLDINGS LIMITED"), company("3", "EXAMPLE TRUSTEES LIMITED")],
        [holding("1", 1, "BROOK HOLDINGS LIMITED", 60, "p1", "company"),
         holding("1", 2, "Ann Example", 40, "p2"), holding("1", 3, "Bob Example", 40, "p2"),
         holding("2", 1, "EXAMPLE TRUSTEES LIMITED", 75, "q1", "company"),
         holding("2", 2, HIDDEN, 25, "q2", suppressed=True),
         holding("3", 1, "ACME EXAMPLE LIMITED", 10, "r1", "company"),
         holding("3", 2, "Carol Example Nominees Limited", 90, "r2", "other")]).install(monkeypatch)


def by_id(x: dict) -> dict:
    return {n["id"]: n for n in x["nodes"]}


def test_ownership_draws_the_chain_with_computed_shares_joint_parcels_and_the_shape(group):
    x = G.data(None, "companies:companies/1", "ownership")
    assert x["ok"] and x["mode"] == "ownership" and x["depth"] == G.DEPTH and x["centre"] == "companies:companies/1"
    assert {"nodes", "edges", "notes", "categories", "stats", "took_ms"} <= set(x)
    n = by_id(x)
    assert n["companies:companies/1"]["centre"] and n["companies:companies/2"]["depth"] == 1
    up = [e for e in x["edges"] if e["from"] == "companies:companies/2" and e["to"] == "companies:companies/1"][0]
    assert up["cat"] == "shareholding" and up["label"].startswith("60%") and "(60 of 100 shares)" in up["label"]
    assert up["share"] == pytest.approx(0.6) and "computed" in up["computed"]
    parcel = n["parcel:companies/1:p2"]
    assert parcel["kind"] == "parcel" and parcel["label"] == "held jointly by 2"
    joint = [e for e in x["edges"] if e["to"] == "parcel:companies/1:p2"]
    assert len(joint) == 2 and all(e["label"] == "joint holder" for e in joint)
    assert any(e["from"] == "parcel:companies/1:p2" and e["label"].startswith("40%") for e in x["edges"])
    assert n["companies:companies/2"]["effective"] == pytest.approx(0.6)
    assert n["companies:companies/2"]["matched"].startswith("by name only")
    assert any("computed" in t and "never as filed" in t for t in x["notes"])
    json.loads(G.to_json(x))


def test_a_cycle_is_stopped_and_marked(group):
    x = G.data(None, "companies:companies/1", "ownership")
    n = by_id(x)
    assert x["stats"]["cycles"] == 1
    assert n["companies:companies/1"].get("cycle") is True
    back = [e for e in x["edges"] if e["from"] == "companies:companies/1" and e["to"] == "companies:companies/3"]
    assert back and back[0]["cycle"] is True and "cycle" in back[0]["label"]
    assert "effective" not in n["companies:companies/1"]
    assert not any(k.startswith("companies:companies/1") and v.get("more") for k, v in n.items())


def test_trustees_and_nominees_are_tagged_by_name_and_say_the_beneficiaries_are_not_on_the_register(group):
    n = by_id(G.data(None, "companies:companies/1", "ownership"))
    trustee = n["companies:companies/3"]
    assert "trustee" in trustee["tags"] and trustee["note"] == G.NO_BENEFICIARIES
    nominee = next(v for v in n.values() if "Nominees" in v["label"])
    assert "nominee" in nominee["tags"] and G.NO_BENEFICIARIES in nominee["note"] and "not followed" in nominee["note"]
    assert G.tags_of("Plain Example Limited") == []
    assert G.tags_of("EXAMPLE FAMILY TRUST") == ["trustee"] and G.tags_of("Example Custodians Limited") == ["nominee"]


def test_a_suppressed_holder_is_drawn_without_its_name_anywhere(group):
    x = G.data(None, "companies:companies/1", "ownership")
    text = G.to_json(x)
    assert HIDDEN not in text
    hidden = [v for v in x["nodes"] if v.get("suppressed")]
    assert hidden and all(v["label"] == G.SUPPRESSED and not v.get("href") for v in hidden)


def test_depth_ten_by_default_then_a_plus_on_the_edge_and_one_more_level(monkeypatch):
    chain = [company(str(i), f"LAYER {i} EXAMPLE LIMITED") for i in range(14)]
    holds = [holding(str(i), 1, f"LAYER {i + 1} EXAMPLE LIMITED", 100, f"p{i}", "company") for i in range(13)]
    Fake(chain, holds).install(monkeypatch)
    x = G.data(None, "companies:companies/0", "ownership")
    n = by_id(x)
    assert x["stats"]["levels"] == 10 and "companies:companies/10" in n and "companies:companies/11" not in n
    assert n["companies:companies/10"]["more"] is True and not n["companies:companies/9"].get("more")
    assert n["companies:companies/10"]["effective"] == pytest.approx(1.0)
    one = G.data(None, "companies:companies/10", "ownership", depth=1, down=0)        # the "+": owners only
    assert {"companies:companies/10", "companies:companies/11"} == set(by_id(one))
    held = G.data(None, "companies:companies/10", "ownership", depth=0, down=1)       # "its holdings, here"
    assert set(by_id(held)) == {"companies:companies/10", "companies:companies/9"}
    assert by_id(held)["companies:companies/9"]["depth"] == -1 and by_id(held)["companies:companies/9"]["down_more"]
    assert G.data(None, "companies:companies/0", "ownership", depth=3)["stats"]["levels"] == 3
    assert G.depth_of("x") == G.DEPTH and G.depth_of("99") == G.MAX_DEPTH and G.depth_of("0") == 1 and G.depth_of("0", least=0) == 0


def test_the_node_cap_says_more_not_drawn(group, monkeypatch):
    monkeypatch.setattr(G, "MAX_NODES", 4)
    x = G.data(None, "companies:companies/1", "ownership")
    assert len(x["nodes"]) == 4 and any(t.startswith("more not drawn") for t in x["notes"])


def test_ownership_needs_a_company(monkeypatch):
    monkeypatch.setattr(G, "read_row", lambda conn, view, key: {"key": key, "title": "Example sitting"})
    monkeypatch.setattr(G, "group_of", lambda conn, ref: "")
    x = G.data(None, "hansard_sittings:s1", "ownership")
    assert x["ok"] and any("starts from a company" in t for t in x["notes"])


# ── connections ──────────────────────────────────────────────────────────────────────────────────────────────────

ROWS = {
    "directors": {"companies/1/director/1": {"key": "companies/1/director/1", "full_name": "Ann Example", "entity_key": "companies/1",
                                              "in_latest": True, "suppressed": False}},
    "companies": {"companies/1": company("1", "ACME EXAMPLE LIMITED")},
    "hansard_speeches": {"sp1": {"key": "sp1", "speaker": "Ann Example", "title": "An example debate"}},
}


@pytest.fixture
def entity(monkeypatch):
    ms = [{"ref": "companies:companies/1/director/1", "view": "directors", "key": "companies/1/director/1", "register": "companies",
           "name": "Ann Example", "kind": "person"},
          {"ref": "hansard:sp1", "view": "hansard_speeches", "key": "sp1", "register": "hansard", "name": "Ann Example", "kind": "person"},
          {"ref": "companies:companies/9/shareholder/1", "view": "shareholders", "key": "companies/9/shareholder/1",
           "register": "companies", "name": HIDDEN, "kind": "person"},
          {"ref": "companies:companies/1/address/1", "view": "company_addresses", "key": "companies/1/address/1",
           "register": "companies", "name": "", "kind": "place"}]
    monkeypatch.setattr(G, "members", lambda conn, gid: [dict(m) for m in ms] if gid == "g1" else [])
    monkeypatch.setattr(G, "hidden_of", lambda conn, xs: {m["ref"] for m in xs if m["view"] == "shareholders"})
    monkeypatch.setattr(G, "rows_of", lambda conn, view, keys: {k: ROWS[view][k] for k in keys if k in ROWS.get(view, {})})
    monkeypatch.setattr(G, "pointing_at", lambda *a, **k: [])
    monkeypatch.setattr(G, "near_links", lambda conn, refs: [{"row_a": "hansard:sp1", "row_b": "hansard:sp2", "mine": "hansard:sp1",
                                                              "rule": "name-only@1"}])
    monkeypatch.setattr(G, "named", lambda conn, refs: {"hansard:sp2": ("hansard_speeches", "sp2")})
    ROWS["hansard_speeches"]["sp2"] = {"key": "sp2", "speaker": "Ann Exampel", "title": "Another debate"}
    return ms


def test_connections_draw_the_entitys_records_by_category_through_their_relations(entity):
    x = G.data(None, "entity:g1")
    assert x["ok"] and x["centre"] == "entity:g1"
    n = by_id(x)
    assert n["entity:g1"]["label"] == "Ann Example" and n["entity:g1"]["centre"]
    d = [e for e in x["edges"] if e["cat"] == "directorship"]
    assert d and d[0]["to"] == "companies:companies/1" and d[0]["label"] == "director of" and d[0]["via"] == "directors:companies/1/director/1"
    assert n["companies:companies/1"]["href"] == "/panoptic/dossier?d=companies%3Acompanies%2F1"
    h = [e for e in x["edges"] if e["cat"] == "hansard"]
    assert h and h[0]["to"] == "hansard_speeches:sp1"
    near = [e for e in x["edges"] if e["cat"] == "near"]
    assert near and near[0]["dashed"] and near[0]["grade"] == "near" and near[0]["home"] == "hansard"
    assert not any(v.get("view") == "company_addresses" for v in x["nodes"]), "never a place (hard limit 15)"
    assert HIDDEN not in G.to_json(x) and any("suppressed name left out" in t for t in x["notes"])


def test_the_categories_asked_for_are_the_only_ones_drawn(entity):
    x = G.data(None, "entity:g1", kinds=G.kinds_of(["directorship"]))
    assert {e["cat"] for e in x["edges"]} == {"directorship"}
    assert G.kinds_of(["nonsense"]) == set(G.KEYS) and G.kinds_of(["court,hansard"]) == {"court", "hansard"}


def test_categories_come_from_the_view_the_register_and_the_rule():
    c = G.category
    assert c("directors") == "directorship" and c("shareholders") == "shareholding"
    assert c("party_return_donors") == "donation" and c("gazette_appointments") == "appointment"
    assert c("court_judgment_parties") == "court" and c("minister_diary_attendees") == "diary"
    assert c("hansard_speeches") == "hansard" and c("parliament_written_questions") == "hansard"
    assert c("charity_officers") == "charity" and c("news_articles", "news") == "news"
    assert c("mp_expenses") == "other" and c("directors", grade="near") == "near"
    assert c("minister_diary_entries", rule="office-holder-on-the-date@1") == "appointment"
    assert [k for k, *_ in G.CATEGORIES if not _[-1]] == ["near"], "near matches are the one category off by default"


def test_nothing_is_drawn_from_a_suppressed_row_a_place_or_an_unknown_address(monkeypatch):
    monkeypatch.setattr(G, "read_row", lambda conn, view, key: {"key": key, "full_name": HIDDEN, "suppressed": True})
    x = G.data(None, "directors:companies/1/director/9")
    assert not x["ok"] and "suppressed" in x["why"] and HIDDEN not in G.to_json(x)
    assert "place" in G.data(None, "company_addresses:a1")["why"]
    assert not G.data(None, "nonsense:1")["ok"] and not G.data(None, "")["ok"]


# ── the section and the routes ───────────────────────────────────────────────────────────────────────────────────

def test_the_section_carries_the_boxes_the_mode_switch_and_its_own_script():
    s = G.section("companies:companies/1")
    assert 'class="pg-graph"' in s and 'data-ref="companies:companies/1"' in s and f'data-src="{G.JSON}"' in s
    for k, label, _, on in G.CATEGORIES:
        assert f'value="{k}"{" checked" if on else ""}>' in s and label in s
    assert 'data-mode="connections" aria-pressed="true"' in s and ">Beneficial ownership<" in s
    assert f'<script src="{assets.url("panoptic-graph.js")}" defer></script>' in s
    assert "<script>" not in s, "the board's policy runs no inline script"
    assert 'data-mode="ownership" aria-pressed="true"' in G.section("companies:companies/1", "ownership")
    assert 'data-ref=""' in G.section("<script>")


def test_the_script_is_served_and_names_no_address_off_the_box():
    body, kind = assets.read("panoptic-graph.js")
    assert kind.startswith("text/javascript")
    assert assets.addresses(body.decode("utf-8")) == []
    assert b"localStorage" in body and b"try" in body


def test_the_test_page_and_the_answer(monkeypatch):
    from products.board import panoptic
    page = panoptic.render(None, "/panoptic/graph", {"d": ["companies:companies/1"]})
    assert 'class="pg-graph"' in page and "Panoptic · Graph" in page
    assert "no entity or record named" in panoptic.render(None, "/panoptic/graph", {})
    seen = {}
    monkeypatch.setattr(G, "data", lambda conn, ref, mode, depth, kinds, down=1: seen.update(ref=ref, mode=mode, depth=depth, kinds=kinds, down=down) or {})
    G.answer(None, {"d": ["entity:g1"], "mode": ["ownership"], "depth": ["4"], "k": ["court"]})
    assert seen == {"ref": "entity:g1", "mode": "ownership", "depth": 4, "kinds": {"court"}, "down": G.DOWN}


def test_the_holdings_of_the_open_company_are_drawn_above_it_with_their_share_and_a_person_s_by_their_own_rows(monkeypatch):
    Fake([company("1", "ACME EXAMPLE LIMITED"), company("2", "BROOK HOLDINGS LIMITED"), company("3", "CARROW EXAMPLE LIMITED")],
         [holding("2", 1, "ACME EXAMPLE LIMITED", 30, "p1", "company"), holding("2", 2, "Ann Example", 70, "p2"),
          holding("3", 1, "ACME EXAMPLE LIMITED", 100, "q1", "company")]).install(monkeypatch)
    x = G.data(None, "companies:companies/1", "ownership")
    n = by_id(x)
    assert n["companies:companies/2"]["depth"] == -1 and n["companies:companies/3"]["depth"] == -1
    assert n["companies:companies/2"]["matched"].startswith("by the holder's name")
    e = [e for e in x["edges"] if e["from"] == "companies:companies/1" and e["to"] == "companies:companies/2"][0]
    assert e["down"] and e["label"].startswith("30%") and "(30 of 100 shares)" in e["label"]
    assert x["stats"]["held"] == 2 and any("Holdings above" in t for t in x["notes"])
    # a person: their own shareholder rows, the members of their group
    monkeypatch.setattr(G, "group_of", lambda conn, ref: "g1")
    monkeypatch.setattr(G, "members", lambda conn, gid: [{"ref": "r", "view": "shareholders", "key": "companies/2/shareholder/0002",
                                                          "name": "Ann Example", "kind": "person"}])
    monkeypatch.setattr(G, "read_row", lambda conn, view, key: {"key": key, "name": "Ann Example", "entity_key": "companies/2",
                                                                 "shareholder_type": "individual", "suppressed": False}
                        if view == "shareholders" else None)
    p = G.data(None, "shareholders:companies/2/shareholder/0002", "ownership", depth=0)
    assert any(e["to"] == "companies:companies/2" and e["label"].startswith("70%") for e in p["edges"])


def test_one_person_is_one_node_and_an_entity_is_drawn_as_its_company_record(group, monkeypatch):
    """Arthur, 8 December 2026: "we dont want to be displaying duplicate records". Two holdings one group holds are one
    node with both edges; a contested group and a suppressed row are never folded; an entity opened on ownership is drawn
    as its company record, one node."""
    group.holdings.append(holding("1", 4, "Ann E Example", 5, "p3"))
    group.groups = {"companies:companies/1/shareholder/0002": ("g-ann", False),
                    "companies:companies/1/shareholder/0004": ("g-ann", False),
                    "companies:companies/1/shareholder/0003": ("g-bob", True)}
    x = G.data(None, "companies:companies/1", "ownership")
    n = by_id(x)
    assert "entity:g-ann" in n and "shareholders:companies/1/shareholder/0002" not in n
    assert "shareholders:companies/1/shareholder/0004" not in n and x["stats"]["folded"] == 1
    assert n["entity:g-ann"]["href"].endswith("d=entity%3Ag-ann")
    ann = [e for e in x["edges"] if e["from"] == "entity:g-ann"]
    assert {e["to"] for e in ann} == {"parcel:companies/1:p2", "companies:companies/1"}
    assert "shareholders:companies/1/shareholder/0003" in n      # contested: kept apart
    assert HIDDEN not in G.to_json(x)
    monkeypatch.setattr(G, "members", lambda conn, gid: [{"ref": "companies:companies/1", "view": None,
                                                           "key": "companies/1", "register": "companies", "name": "", "kind": ""}]
                        if gid == "companies:companies/1" else [])
    y = G.data(None, "entity:companies:companies/1", "ownership")
    assert y["centre"] == "companies:companies/1"
    assert sum(1 for m in y["nodes"] if m["label"] == "ACME EXAMPLE LIMITED") == 1
