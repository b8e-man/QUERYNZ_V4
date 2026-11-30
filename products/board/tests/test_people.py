"""The people state (ruling 105), on a fixture: rows in one group become one
node, edges are lifted to their group ends with duplicates dropped and their
rows kept, a row in no group is a lone row, a near link is one hop and
dashed with its reason, a contested group is marked, a decision shows on its
line, and a suppressed row is never gathered (hard limit 16)."""
import pytest

from products.board import catalogue as cat
from products.board import graph, people


def node(view, key, matched, order, **row):
    return {"v": cat.BY_NAME[view], "row": {"key": key, **row}, "matched": matched, "centre": False, "order": order, "parent": None}


def ref(view, key):
    return f"{cat.BY_NAME[view].register}:{key}"


D1, D2, D3, S1 = "c/1/director/a", "c/2/director/b", "c/3/director/c", "c/4/director/s"


def rows_graph():
    g = {"nodes": {}, "edges": [], "drawn": {k: 0 for k, _, _ in cat.EDGE_KINDS}, "not_drawn": {k: 0 for k, _, _ in cat.EDGE_KINDS},
         "matched_total": 4, "unresolved": 0, "centre": ""}
    g["nodes"]["directors:" + D1] = node("directors", D1, True, 0, full_name="Jane Mary Hart")
    g["nodes"]["directors:" + D2] = node("directors", D2, True, 1, full_name="Jane Hart")
    g["nodes"]["directors:" + D3] = node("directors", D3, True, 2, full_name="Joe Hart")
    g["nodes"]["directors:" + S1] = node("directors", S1, True, 3, full_name="Hidden Hart", suppressed=True)
    g["nodes"]["companies:c/9"] = node("companies", "c/9", False, 4, name="ACME LIMITED")
    for d in (D1, D2, D3, S1):
        g["edges"].append({"kind": "role", "a": "directors:" + d, "b": "companies:c/9", "label": "director of", "cite": "directors:" + d, "rule": None})
    g["drawn"]["role"] = 4
    return g


@pytest.fixture
def reads(monkeypatch):
    grp = {ref("directors", D1): ("G1", True), ref("directors", D2): ("G1", True), ref("directors", S1): ("G1", True)}
    members = {"G1": [{"ref": ref("directors", k), "view": "directors", "key": k, "register": "companies", "name": n, "kind": "person"}
                      for k, n in ((D1, "Jane Mary Hart"), (D2, "Jane Hart"), (S1, "Hidden Hart"))]
                     + [{"ref": "mp_interests:x", "view": "mp_interests", "key": "x", "register": "mp_interests", "name": "Jane M Hart", "kind": "person"}]}
    far = ref("directors", "c/8/director/f")
    nears = [{"mine": ref("directors", D3), "row_a": ref("directors", D3), "row_b": far, "rule": "name-only@1",
              "reason": "same first and last name, no middle", "decision": "", "total": 12}]
    monkeypatch.setattr(people, "groups_of", lambda conn, refs: {r: grp[r] for r in refs if r in grp})
    monkeypatch.setattr(people, "members_of", lambda conn, gids: {g: members[g] for g in gids})
    monkeypatch.setattr(people, "suppressed_refs", lambda conn, ms: {m["ref"] for m in ms if m["name"] == "Hidden Hart"})
    monkeypatch.setattr(people, "near_of", lambda conn, refs: [l for l in nears if l["mine"] in refs])
    monkeypatch.setattr(people, "resolve_refs", lambda conn, refs, m=None: {
        far: (cat.BY_NAME["directors"], {"key": "c/8/director/f", "full_name": "Joseph Hart"})} if far in refs else {})
    monkeypatch.setattr(people, "decisions_of", lambda conn, refs: [
        {"row_a": ref("directors", D3), "row_b": far, "verdict": "not the same", "made_by": "correction:c1", "made_at": None}])
    return grp


def test_rows_in_one_group_are_one_node_labelled_by_the_fullest_shown_name(reads):
    p = people.fold(None, rows_graph())
    e = p["nodes"]["entity:G1"]
    assert e["entity"]["in_hand"] == ["directors:" + D1, "directors:" + D2]
    assert e["title"] == "Jane Mary Hart"                    # three words beat two; the suppressed row's name never counts
    assert e["entity"]["count"] == "3 rows, 2 registers" and e["entity"]["contested"]
    assert "directors:" + D1 not in p["nodes"] and "directors:" + D2 not in p["nodes"]


def test_a_row_in_no_group_is_a_lone_row_and_a_suppressed_row_is_kept_apart(reads):
    p = people.fold(None, rows_graph())
    assert p["nodes"]["directors:" + D3]["lone"] and not p["nodes"]["directors:" + D3].get("entity")
    s = p["nodes"]["directors:" + S1]
    assert s["apart"] and not s["lone"] and not s.get("entity")
    assert "Hidden Hart" not in repr({k: v for k, v in p["nodes"].items() if k != "directors:" + S1})


def test_edges_are_lifted_to_their_group_ends_duplicates_dropped_rows_kept(reads):
    p = people.fold(None, rows_graph())
    roles = [e for e in p["edges"] if e["kind"] == "role"]
    ends = sorted((e["a"], e["b"]) for e in roles)
    assert ends == sorted([("entity:G1", "companies:c/9"), ("directors:" + D3, "companies:c/9"), ("directors:" + S1, "companies:c/9")])
    lifted = next(e for e in roles if e["a"] == "entity:G1")
    assert [r[2] for r in lifted["rows"]] == ["directors:" + D1, "directors:" + D2]     # which rows: its pane lists them
    assert p["drawn"]["role"] == 3


def test_near_is_one_hop_dashed_with_its_reason_and_never_merged(reads):
    p = people.fold(None, rows_graph())
    near = [e for e in p["edges"] if e["kind"] == people.NEAR]
    assert len(near) == 1 and near[0]["label"] == "same first and last name, no middle"
    assert near[0]["a"] == "directors:" + D3 and near[0]["b"] == "directors:c/8/director/f"
    assert p["nodes"]["directors:c/8/director/f"]["lone"]          # pulled in as its own node
    assert p["not_drawn"][people.NEAR] == 2                         # 12 near links, 10 drawn per row
    assert p["decisions"][tuple(sorted(("directors:" + D3, "directors:c/8/director/f")))][0]["verdict"] == "not the same"
    lns = graph.lines(p)
    data = graph.answer(p, "hart")
    e = next(x for x in data["edges"] if x["kind"] == people.NEAR)
    assert e["dashed"] and "not the same" in e["title"]
    assert not any(x["kind"] == people.CONFIRMED for x in data["edges"])     # confirmed links live inside an entity
    assert len(lns) == len(data["edges"])


def test_without_groups_every_row_is_lone_and_the_rows_graph_is_unchanged(monkeypatch):
    for f in ("groups_of", "near_of", "decisions_of", "resolve_refs"):
        monkeypatch.setattr(people, f, lambda *a, **k: {} if f in ("groups_of", "resolve_refs") else [])
    monkeypatch.setattr(people, "members_of", lambda conn, gids: {})
    monkeypatch.setattr(people, "suppressed_refs", lambda conn, ms: set())
    g = rows_graph()
    p = people.fold(None, g)
    assert set(p["nodes"]) == set(g["nodes"]) and len(p["edges"]) == len(g["edges"])
    assert g["nodes"]["directors:" + D1].get("lone") is None              # the rows graph itself is never written


def test_the_fullest_name_is_most_words_then_most_letters_then_first():
    assert people.fullest(["Jane Hart", "Jane Mary Hart", "Jane Marie Hart", ""]) == "Jane Marie Hart"
    assert people.fullest(["A B", "A B"]) == "A B" and people.fullest([]) == ""
    # ruling 183: a person's title and a bracketed number at the end are not counted; an organisation's words all are
    assert people.fullest(["Little, Hon Andrew", "Andrew James Little"], person=True) == "Andrew James Little"
    assert people.fullest(["Roe, Kim (2)", "Roe, Kim"], person=True) == "Roe, Kim"
    assert people.fullest(["ROE LIMITED", "ROE LIMITED (2)"]) == "ROE LIMITED (2)"
    assert people.fullest(["Hon Pat Roe"], person=True) == "Hon Pat Roe"       # a title is left uncounted, the name is as a register printed it


def test_the_people_answer_carries_the_state_its_entities_and_their_open_hrefs(reads):
    from products.board import search
    boxes = search.Boxes(False, ("companies",))
    data = graph.answer(people.fold(None, rows_graph()), "hart", boxes)
    assert data["mode"] == "entities"
    kinds = {n["id"]: n["kind"] for n in data["nodes"]}
    assert kinds["entity:G1"] == "entity" and kinds["directors:" + D3] == "lone" and kinds["directors:" + S1] == "apart"
    e = next(n for n in data["nodes"] if n["id"] == "entity:G1")
    assert e["open"].startswith("/graph.json?open=G1&") and "r=companies" in e["open"] and e["contested"]
    assert e["pane"].startswith("/?") and "entity%3AG1" in e["pane"] and e["count"] == "3 rows, 2 registers"
    lone = next(n for n in data["nodes"] if n["id"] == "directors:" + D3)
    assert "r=companies" in lone["grow"] and "g=" not in lone["grow"]     # a lone row grows its one hop with the boxes
    role = next(x for x in data["edges"] if x["source"] == "entity:G1")
    assert [p[0] for p in role["causes"][0]["rows"]] == ["Jane Mary Hart", "Jane Hart"]
    assert "Hidden Hart" not in graph.to_json(data)


def test_an_opened_entity_answers_its_rows_as_children_joined_by_the_rule(monkeypatch):
    v = cat.BY_NAME["directors"]
    rows = [(ref("directors", k), v, {"key": k, "full_name": n}) for k, n in ((D1, "Jane Mary Hart"), (D2, "Jane Hart"))]
    ent = {"group_id": "G1", "rows": rows, "decisions": [],
           "links": [{"row_a": rows[0][0], "row_b": rows[1][0], "rule": "full-name@1", "grade": "confirmed", "reason": None},
                     {"row_a": rows[0][0], "row_b": "elsewhere:x", "rule": "name-only@1", "grade": "near", "reason": "r"}]}
    data = graph.opened(ent, "hart")
    assert data["entity"] == "entity:G1" and data["shown"] == data["total"] == 2
    assert all(n["parent"] == "entity:G1" and n["kind"] == "child" for n in data["nodes"])
    assert len(data["edges"]) == 1 and data["edges"][0]["words"] == cat.rule_words("full-name@1") and not data["edges"][0]["dashed"]
    assert graph.opened(None, "hart")["nodes"] == []


def test_the_entity_pane_lists_the_rows_the_rules_with_evidence_and_the_near_with_reasons():
    from products.board import panes
    v = cat.BY_NAME["directors"]
    a, b = ref("directors", D1), ref("directors", D2)
    rows = [(a, v, {"key": D1, "full_name": "Jane Mary Hart"}), (b, v, {"key": D2, "full_name": "Jane Hart"})]
    far = ref("directors", "c/8/director/f")
    ent = {"group_id": a, "rows": rows, "near_total": 3,
           "describe": {"label": "Jane Mary Hart", "count": "2 rows, 1 register", "contested": True, "number": ""},
           "links": [{"row_a": a, "row_b": b, "rule": "full-name@1", "grade": "confirmed", "reason": None,
                      "evidence": {"as_filed": ["JANE MARY HART", "Jane Mary Hart"], "middle": "mary"}}],
           "near": [{"mine": a, "row_a": a, "row_b": far, "rule": "name-only@1", "reason": "no middle name to compare"}],
           "decisions": [{"row_a": a, "row_b": far, "verdict": "not the same", "made_by": "correction:c1", "made_at": None}],
           "far": {far: (v, {"key": "c/8/director/f", "full_name": "Joseph Hart"})}}
    html = panes.entity_pane(ent, "hart", ["entity:" + a])
    assert "<h2>Jane Mary Hart</h2>" in html and "not a link" in html and "2 rows, 1 register" in html and "contested" in html
    assert html.count('class="row"') >= 5                               # two rows, the pair's two ends, the near row
    assert "same first, middle and last name" in html and "as filed: JANE MARY HART, Jane Mary Hart" in html
    assert "no middle name to compare" in html and "Joseph Hart" in html and "not the same by correction:c1" in html
    assert "and 2 more near links" in html
    assert "no group has that id" in panes.entity_pane(None, "hart", [])


def test_an_entity_step_rides_the_path():
    from products.board import server
    assert server.parse_path("entity:companies:c/1|directors:k|entity:") == ["entity:companies:c/1", "directors:k"]


def test_an_entity_s_merged_causes_cite_the_latest_filing_never_one_not_in_the_latest_file(reads):
    """The card of 29 October, fault 2: two rows of one entity assert one connection; the row found first is the
    July filing, not in the latest file, and the August one is cited."""
    g = rows_graph()
    g["nodes"]["directors:" + D1]["row"].update(in_latest=False, last_file="companies-2026-07")
    g["nodes"]["directors:" + D2]["row"].update(in_latest=True, last_file="companies-2026-08")
    lifted = next(e for e in people.fold(None, g)["edges"] if e["a"] == "entity:G1")
    assert lifted["cite"] == "directors:" + D2 and [r[2] for r in lifted["rows"]] == ["directors:" + D1, "directors:" + D2]
    assert people.filing({"row": {"in_latest": None, "last_file": None}}) > people.filing({"row": {"in_latest": False, "last_file": "z"}})


def test_a_coupled_donors_part_ref_is_read_through_the_names_table(monkeypatch):
    """Ruling 73: one person of a coupled donation is `<donor ref>#<n>`; the row is the donor's."""
    from products.board import catalogue as cat, chat, db, links_view, search, server
    names = {"party_returns:k/A/1#1": ("party_return_donors", "k/A/1"), "parliament:q1#asker": ("parliament_written_questions", "q1"),
             "party_returns:gone#1": ("no_such_view", "gone")}
    rows = {("party_return_donors", "k/A/1"): {"key": "k/A/1"}, ("parliament_written_questions", "q1"): {"key": "q1"}}
    monkeypatch.setattr(db, "has_relation", lambda conn, schema, name: True)
    monkeypatch.setattr(db, "rows", lambda conn, sql, params=(): [dict(zip(("view", "key"), names[params[0]]))] if params[0] in names else [])
    monkeypatch.setattr(db, "pub_views", lambda conn: {"party_return_donors", "parliament_written_questions"})
    monkeypatch.setattr(search, "row", lambda conn, view, key: rows.get((view, key)))
    monkeypatch.setattr(links_view, "view_for", lambda conn, register, key: next((v for v in cat.views_of(register) if (v.name, key) in rows), None))
    resolve = server.resolver(None)
    for ref, (view, key) in list(names.items())[:2]:
        v, r = resolve(ref)
        assert (v.name, r["key"]) == (view, key)
    assert resolve("party_returns:k/A/1")[1] == {"key": "k/A/1"}, "a ref the names table lacks is found by its register"
    assert resolve("party_returns:k/A/9#1") is None
    known = chat.resolver(None)
    for cited in ("party_returns:k/A/1#1", "party_return_donors:k/A/1#1", "party_return_donors:k/A/1"):
        assert known(cited) == "party_return_donors:k/A/1", cited
    assert known("party_return_donors:k/A/9#1") is None and known("party_returns:gone#1") is None
    part, = chat.parts("[party_returns:k/A/1#1]", known)
    assert part["c"] == "party_returns:k/A/1#1" and part["href"].endswith("party_return_donors%3Ak%2FA%2F1")
