"""Against the real published tables through the session reader (slow):
the outside check is green, a search is quick, a four-pane walk renders,
the search tab marks a macron-folded word in the registers checked only,
and the graph tab draws a busy row quickly with every far end real."""
import re
import urllib.parse
import time
from html import unescape

import pytest

from products.board import catalogue as cat
from products.board import assets, check, collapse, db, graph, links_view, panes, people, search, server

pytestmark = pytest.mark.slow


def test_the_outside_check_is_green():
    with db.read_connect() as conn:
        assert check.problems(conn) == []


def test_a_search_answers_within_two_seconds():
    with db.read_connect() as conn:
        t = time.time()
        res = search.search(conn, "Graeme Hart")
        assert time.time() - t < 2.0
        assert "party_returns" in res or "disclosures" in res


def test_a_person_pane_renders_with_namesakes_apart():
    with db.read_connect() as conn:
        d = db.rows(conn, "select key from pub.directors where not coalesce(suppressed, false) order by key limit 1")[0]["key"]
        html = server.render("", server.parse_path(f"directors:{d}|person:directors:{d}"), conn=conn)
    assert html.count('<section class="pane') == 4 and "Possible namesakes, apart" in html     # the left pane, the results, two panes


def test_the_search_tab_marks_maori_as_maori_in_the_registers_checked_only():
    with db.read_connect() as conn:
        html = server.render("Maori", [], conn=conn, boxes=search.Boxes(False, ("iwi_directory",)))
    results = html[html.index('id="results"'):]
    assert "<mark>Māori</mark>" in results                        # "Maori" typed marks "Māori" filed
    assert "· iwi_directory_entities</div>" not in results            # ruling 117 (2): a card names no view
    assert "Registered political parties" not in results           # an unchecked register is not searched


def test_the_graph_of_a_busy_company_is_quick_and_every_far_end_is_a_row():
    with db.read_connect() as conn:
        c = db.rows(conn, "select entity_key from pub.directors group by 1 order by count(*) desc limit 1")[0]["entity_key"]
        t = time.time()
        g = graph.build(conn, "", centre=f"companies:{c}")
        assert time.time() - t < 5.0
        assert g["drawn"]["role"] >= 1 and len(g["nodes"]) <= graph.MAX_NODES
        for nid in g["nodes"]:                                  # an entity stands for its rows in hand (ruling 120)
            for rid in check.rows_drawn(g, nid):
                view, _, key = rid.partition(":")
                assert search.row(conn, view, key) is not None, rid


def test_the_field_search_is_quick_and_a_last_name_is_a_whole_word():
    with db.read_connect() as conn:
        t = time.time()
        res = search.search(conn, "", limit=search.RESULTS_LIMIT, fields={"first": "Graeme", "last": "Hart"})
        assert time.time() - t < 3.0
        names = [n for reg, hits in res.items() if reg != "held" for v, _, rows in hits for r in rows for n in check._names(v, r)]
    assert names and all("hart" in cat.fold_term(n).replace(",", " ").split() for n in names)


def test_near_matches_render_closed_below_the_results_within_three_seconds():
    """A reversed name where the order is stated (the directors' parts) is near;
    on a form that fixes none (the party donors, ruling 85) it is exact."""
    with db.read_connect() as conn:
        t = time.time()
        html = server.render("", [], conn=conn, boxes=search.Boxes(True, (), (("first", "James"), ("last", "Taylor"))))
        assert time.time() - t < 3.0
        mills = server.render("", [], conn=conn, boxes=search.Boxes(True, (), (("first", "Phillip"), ("last", "Mills"))))
    exact, below = html.split('<details class="near" id="near">')
    assert "directors" in below and "near: given name and surname reversed" in below
    assert "narrowed by: first name" in exact
    scripts = re.findall(r'<script\b[^>]*\bsrc="([^"]*)"', html)                    # ruling 108: the graph beside the results,
    assert scripts == [assets.url("tabs.js")] + [assets.url(n) for n in assets.SCRIPTS] + [assets.url("chat.js")]  # the board's own files alone; ruling 122's pane last
    exact, below = mills.split('<details class="near" id="near">')
    assert "party_return_donors" in exact and "near: given name and surname reversed" not in below


def test_every_links_rule_in_pub_links_has_its_words():
    """Ruling 84: each rule id pub.links carries is in catalogue.RULE_WORDS,
    so no edge falls back to "links rule <id>" on the live data."""
    with db.read_connect() as conn:
        rules = {r["rule"] for r in db.rows(conn, "select distinct rule from pub.links")}
    assert rules
    lacking = sorted(r for r in rules if r.partition("@")[0] not in cat.RULE_WORDS)
    assert not lacking, lacking


def test_a_known_donor_with_returns_in_two_years_gets_one_party_edge_whose_total_equals_its_listed_addends():
    """Ruling 86 (3), on the live tables: check.gift_problems reads the
    rendered list under the party and the register's own sum."""
    with db.read_connect() as conn:
        centre = check.known_donor(conn)
        assert centre
        g = graph.build(conn, "", centre=centre)
        assert check.gift_problems(conn) == []
    money = [e for e in g["edges"] if e["kind"] == "money"]
    assert len(money) == 1 and money[0]["b"].startswith("parties:")
    donors = [n for n in g["nodes"] if any(r.split(":", 1)[0] in cat.GIFT_OF for r in check.rows_drawn(g, n))]
    assert len(donors) == 1                                                             # one donor node, not one per row
    assert len(money[0]["addends"]) >= 2


def test_a_known_cited_document_opens_from_its_source_link_and_a_wrong_sha_does_not():
    """Rulings 86 (4) and 88, on the live store: check.doc_problems answers each case."""
    with db.read_connect() as conn:
        assert check.doc_problems(conn) == []


def test_a_cited_document_of_every_cited_source_opens():
    """Ruling 88: no source is refused; the party returns among those a row cites."""
    with db.read_connect() as conn:
        by_source = check.cited_by_source(conn)
        assert "party_returns" in by_source and "house" in by_source
        for source, (sha, kind) in by_source.items():
            assert check.opened_problems(conn, sha, kind, source) == [], source


def test_a_directors_row_shows_its_companys_name_not_its_key():
    """Ruling 92 (2), live: the company field reads the company's name, linked, the key on hover."""
    with db.read_connect() as conn:
        d = db.rows(conn, "select d.key, d.entity_key, c.name from pub.directors d join pub.companies c on c.key = d.entity_key "
                          "where not coalesce(d.suppressed, false) order by d.key desc limit 1")[0]
        html = server.render("", [f"directors:{d['key']}"], conn=conn)
    from products.board import panes
    assert f'title="{panes.esc(d["entity_key"])}">{panes.esc(d["name"])}</a>' in html
    assert f"<td>{d['entity_key']}</td>" not in html


def test_the_near_names_button_answers_200_and_lists_counts():
    """Ruling 92 (4), live over HTTP: the button's GET (`near=1`) answers 200 with the pane and its counts."""
    import re
    import threading
    import urllib.request
    httpd = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{httpd.server_address[1]}/?q=garry+payinda&all=1&near=1"
        with urllib.request.urlopen(url, timeout=60) as r:
            assert r.status == 200
            html = r.read().decode()
    finally:
        httpd.shutdown()
    pane = html[html.index('id="near-names"'):html.index('id="results"')]
    assert re.search(r'<h3>garry payinda <span class="count">[\d,]+ rows</span></h3>', pane)
    assert re.search(r'</a> <span class="count">[1-9][\d,]*</span>', pane)       # at least one variant, with its count


def test_a_registers_table_answers_with_100_rows_and_its_count():
    """Ruling 92 (5), live: the directors table, 100 one-line rows and the count of all rows."""
    import re
    with db.read_connect() as conn:
        n = db.rows(conn, "select count(*) as n from pub.directors")[0]["n"]
        t = time.time()
        html = server.render("", [], conn=conn, boxes=search.Boxes(table="directors"))
        assert time.time() - t < 5.0
    tab = html[html.index('id="table"'):]
    assert f"{n:,} rows in directors" in tab and len(re.findall(r"<tr><td", tab)) == 100


def test_both_field_modes_against_the_same_fixture_rows():
    """Ruling 92 (6): four fixture rows in a temporary table of pub.directors' shape (gone with the connection),
    searched by the board's own SQL under "all" and "any" (first Garry, last Payinda, year 2020)."""
    import datetime as dt
    rows = [("a", "Garry", "PAYINDA", dt.date(2020, 3, 1)),      # all three
            ("b", "Garry", "SMITH", dt.date(2019, 3, 1)),        # first only
            ("c", "Ann", "PAYINDA", dt.date(2018, 3, 1)),        # last only
            ("d", "Ann", "SMITH", dt.date(2001, 3, 1))]          # none
    fields = {"first": "Garry", "last": "Payinda", "year": "2020"}
    got = {}
    with db.read_connect() as conn:
        conn.execute("create temporary table directors (like pub.directors)")
        for key, first, last, on in rows:
            conn.execute("insert into pg_temp.directors (key, first_name, last_name, full_name, appointed_on, suppressed) "
                         "values (%s, %s, %s, %s, %s, false)", (key, first, last, f"{first} {last}", on))
        for mode in (search.ALL, search.ANY):
            sql, params = search.view_sql(cat.BY_NAME["directors"], [], None, 50, fields=fields, mode=mode)
            got[mode] = {r["key"]: r for r in db.rows(conn, sql.replace("from pub.directors", "from pg_temp.directors"), params)}
    assert sorted(got[search.ALL]) == ["a"]
    assert sorted(got[search.ANY]) == ["a", "b", "c"]
    said = lambda k: sorted(f[len("_matched_"):] for f, x in got[search.ANY][k].items() if f.startswith("_matched_") and x)
    assert said("a") == ["first", "last", "year"] and said("b") == ["first"] and said("c") == ["last"]


def test_removed_companies_against_fixture_rows_under_both_settings():
    """Ruling 93: five fixture rows in a temporary table of pub.companies' shape (gone with the connection),
    searched by the board's own SQL with "show removed companies" unticked and ticked, at a limit of two."""
    rows = [("a", "Registered"), ("b", "REMOVED"), ("c", " dissolved"), ("d", "In Liquidation"), ("e", None)]
    got = {}
    with db.read_connect() as conn:
        conn.execute("create temporary table companies (like pub.companies)")
        for key, status in rows:
            conn.execute("insert into pg_temp.companies (key, name, status) values (%s, %s, %s)",
                         (key, f"FIXTURE FLETCHER {key.upper()} LIMITED", status))
        for removed in (False, True):
            sql, params = search.view_sql(cat.BY_NAME["companies"], ["fixture", "fletcher"], None, 2, removed=removed)
            got[removed] = db.rows(conn, sql.replace("from pub.companies", "from pg_temp.companies"), params)
        sql, params = search.view_sql(cat.BY_NAME["companies"], ["fixture", "fletcher", "c"], None, 2, removed=False)
        only_removed = db.rows(conn, sql.replace("from pub.companies", "from pg_temp.companies"), params)
    assert [r["key"] for r in got[False]] == ["a", "d"] and got[False][0]["total"] == 3 and got[False][0]["hidden"] == 2
    assert [r["key"] for r in got[True]] == ["a", "b"] and got[True][0]["total"] == 5 and "hidden" not in got[True][0]
    assert len(only_removed) == 1 and only_removed[0]["key"] is None and only_removed[0]["hidden"] == 1


def test_the_tabbed_search_answers_within_two_seconds_in_both_states():
    """Ruling 108: the search with the results pane's tabs, and the entity state's gathering and entity search on top
    of it, inside the search's floor."""
    with db.read_connect() as conn:
        regs = search.held_registers(db.pub_views(conn))
        t = time.time()
        res = search.search(conn, "Graeme Hart", limit=search.RESULTS_LIMIT, registers=regs, tabs=True)
        rows_state = time.time() - t
        hits = [(v, r) for reg in regs for v, _, rs in res.get(reg, []) for r in rs]
        ents = people.gather(conn, hits, people.named_groups(conn, "Graeme Hart", registers=regs))
        both = time.time() - t
    assert res["tabs"] == search.BOX and rows_state < 2.0 and both < 2.0, (rows_state, both)
    assert ents["entity"] and ents["named"]                       # he is gathered, and found by name


def test_the_entity_search_finds_a_group_no_row_of_the_list_heads():
    """Ruling 108 (3): with every register's list cut to one row, the groups found by name are still listed."""
    with db.read_connect() as conn:
        regs = search.held_registers(db.pub_views(conn))
        res = search.search(conn, "Graeme Hart", limit=1, registers=regs, tabs=True)
        hits = [(v, r) for reg in regs for v, _, rs in res.get(reg, []) for r in rs]
        named = people.named_groups(conn, "Graeme Hart", registers=regs)
        ents = people.gather(conn, hits, named)
    in_hand = set(ents["group"].values())
    assert set(ents["named"]) - in_hand                            # a group no row in hand falls in, found by its rows' name
    for gid in set(ents["named"]) - in_hand:
        assert ents["entity"][gid]["label"] and ents["entity"][gid]["centre"]


def test_a_succession_is_one_frame_in_both_states_within_the_floor():
    """Ruling 106 (2): a company of links-3's sample, centred, draws its lineage frame in date order with its people
    on both, in the graph's one state (ruling 120), and the lineage step costs the graph little (one query by key, and
    one more for a chain's new ends)."""
    from products.board import lineage
    with db.read_connect() as conn:
        centre, links = check.lineage_case(conn)
        assert centre and links
        t = time.time()
        g = graph.build(conn, "", centre=centre)
        assert time.time() - t < 2.0
        f = next(f for f in g["lineage"] if f["companies"])
        assert len(set(f["companies"])) == len(f["companies"]) >= 2 and f["people"]
        t = time.time()
        found = lineage.chain(conn, [links_ref for l in links for links_ref in (l["row_a"], l["row_b"])])
        assert time.time() - t < 0.5 and found


def test_the_lineage_check_goes_red_when_a_frame_merges_its_companies(monkeypatch):
    """Item 24 can fail on the real tables: two companies of the frame drawn as one node."""
    from products.board import lineage
    real = lineage.relabel

    def merged(frames, node_of):
        out = real(frames, node_of)
        for f in out:
            f["companies"] = [f["companies"][0]] * len(f["companies"])
        return out
    monkeypatch.setattr(people.lineage, "relabel", merged)
    with db.read_connect() as conn:
        assert any("merged" in p for p in check.lineage_problems(conn))


def test_the_dossier_of_the_largest_group_and_of_graeme_hart_answers_well_inside_the_floor():
    """Ruling 110: the dossier reads by row key and group id; its cost for the largest group (30,836 rows on 28 October,
    read by view past dossier.MANY_AT: 0.52 s, where gathering every row took 4.4 s and a 58.7 MB page)
    and for every group and lone row of "Graeme Hart", and on top of a search page with it open."""
    from products.board import dossier
    with db.read_connect() as conn:
        gid = db.rows(conn, "select group_id from pub.groups group by 1 order by count(*) desc, 1 limit 1")[0]["group_id"]
        hart = [people.entity_id(r["group_id"]) for r in db.rows(conn, "select distinct g.group_id from pub.names n join pub.groups g "
                                                                       "on g.row_key = n.ref where n.fl_key = 'graeme hart' order by 1")]
        hart += [f"{r['view']}:{r['key']}" for r in db.rows(conn, "select n.view, n.key from pub.names n left join pub.groups g on g.row_key = n.ref "
                                                                  "where n.fl_key = 'graeme hart' and g.row_key is null order by 1, 2 limit 3")]
        assert len(hart) >= 3
        for d in [people.entity_id(gid)] + hart:
            t = time.time()
            x = dossier.gather(conn, d)
            page = dossier.pane(x)
            assert time.time() - t < 1.0, d
            assert x["kind"] in ("entity", "row") and x["rows"] and 'id="d-rows"' in page   # money only when filed (10 December 2026)
        boxes = search.FIRST
        t = time.time()
        server.render("Graeme Hart", [], conn=conn, boxes=boxes)
        plain = time.time() - t
        t = time.time()
        page = server.render("Graeme Hart", [], conn=conn, boxes=boxes, chosen=hart[0])
        assert time.time() - t < plain + 0.5 and 'id="d-rows"' in page and "matching here" not in page


def test_the_dossier_check_goes_red_when_a_disclosure_is_added_to_the_year(monkeypatch):
    """Item 25 against the live tables, with the dossier's money made to add what it must only list."""
    from products.board import dossier
    with db.read_connect() as conn:
        assert check.dossier_problems(conn) == []
        real = dossier.addends
        monkeypatch.setattr(dossier, "addends", lambda x: [dict(a, not_added="") if a["amount"] is not None else a for a in real(x)])
        assert any("sums" in p for p in check.dossier_problems(conn))


def test_the_dossier_check_goes_red_when_a_view_drops_out_of_the_largest_group_s_count(monkeypatch):
    """Item 25 against the live tables, past dossier.MANY_AT: each view's count is held to the group's rows counted apart."""
    from products.board import dossier
    with db.read_connect() as conn:
        n = db.rows(conn, "select count(*) as n from pub.groups group by group_id order by 1 desc limit 1")[0]["n"]
        assert n > dossier.MANY_AT
        real = dossier.counted
        monkeypatch.setattr(dossier, "counted", lambda conn, gid: (lambda c: dict(c, views=c["views"][:-1]))(real(conn, gid)))
        found = check.dossier_problems(conn)
        assert any("does not count each of its catalogued rows once across its views" in p for p in found)


def test_the_entities_only_check_goes_red_when_a_row_reaches_the_results_pane(monkeypatch):
    """Item 26 can fail on the real tables: a row in no group listed by its card, as before ruling 111."""
    from products.board import panes
    with db.read_connect() as conn:
        assert check.entities_only_problems(conn) == []
        monkeypatch.setattr(panes, "lone_hit", lambda q, v, r, words, boxes=None, why="", tick=False: panes.hit(q, v, r, words, boxes, why))
        assert any("row cards outside a dossier" in p for p in check.entities_only_problems(conn))


def test_a_saved_path_from_before_and_the_graph_tab_s_old_address_still_open(monkeypatch):
    """Ruling 111 (2): a path saved before the graph tab left the bar opens from the saved list as it did, and the
    tab's old address, as a bookmark holds it, answers 303 to the search page on the same query and state with the
    graph drawn beside the results and the dossier of its centre under it; so does /?tab=graph. On a scratch
    server on 127.0.0.1, the saved path planted in this session's scratch schema in the sample."""
    import http.client
    import threading
    import urllib.parse
    from products.board import state
    from support import db as sdb
    schema = "scratch_board_12"
    monkeypatch.setattr(db, "STATE", f"querynz_v4_sample/{schema}")
    with sdb.connect(sdb.OWNER_KEY, "querynz_v4_sample") as c:
        c.execute(f"create schema if not exists {schema}")
        c.commit()
    state.apply()
    with db.read_connect() as conn:
        key = db.rows(conn, "select key from pub.party_return_donors where donor ilike 'graeme%%hart%%' order by key limit 1")[0]["key"]
    name = f"before board-12 {time.time():.0f}"
    state.save_path(name, "Graeme Hart", [f"party_return_donors:{key}"])
    httpd = server.Server(("127.0.0.1", 0), server.Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def get(path):
        c = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=60)
        c.request("GET", path)
        r = c.getresponse()
        return r.status, r.getheader("Location"), r.read().decode("utf-8")
    try:
        status, _, saved = get("/saved")
        assert status == 200
        link = re.search(r'<a class="row" href="([^"]*)">' + re.escape(name) + "</a>", saved).group(1).replace("&amp;", "&")
        status, _, page = get(link)
        assert status == 200 and 'id="results"' in page and "row not found" not in page and "<h3>Citation</h3>" in page
        old = "/graph?" + urllib.parse.urlencode([("q", "Graeme Hart"), ("all", "1"), ("g", "rows"),
                                                  ("c", f"party_return_donors:{key}")])
        status, to, _ = get(old)
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(to).query)
        assert status == 303 and to.startswith("/?") and qs["q"] == ["Graeme Hart"] and "g" not in qs     # ruling 120
        assert qs["d"] == [f"party_return_donors:{key}"] and qs["gv"] == ["1"]
        status, _, landed = get(to)
        side = landed[landed.index('<div class="sidecol">'):]
        assert status == 200 and 'data-inline="1"' in side and 'id="dossier"' in side and ">graph</a>" not in landed
        assert check.inline_data(side).get("mode") == "entities" and check.inline_data(side)["nodes"]
        status, to, _ = get("/?tab=graph&q=hart")
        assert status == 303 and urllib.parse.parse_qs(urllib.parse.urlsplit(to).query) == {"q": ["hart"], "all": ["1"], "gv": ["1"]}
    finally:
        httpd.shutdown()


def test_lloyd_budd_s_rows_pub_names_does_not_hold_fold_with_his_entity_by_name():
    """The fix of 28 October: with "a shared first and last name" ticked, a row the links lane's name table lacks is
    keyed from its own Name columns, so the charity officer and the five celebrants (filed surname, given names) fold
    into one entry with the links lane's entity. Since ruling 114 the lane reads both views, so the
    rows may arrive already in the entity's group; either way each tab that lists him shows one Lloyd Budd and no stray row.
    The fold is a tab's own (9 November 2026): rows filing the name whole in no order (land titles, the Real Estate
    Authority's decisions, a minister's diary) are listed under "other", where his entity is not, and fold there apart."""
    with db.read_connect() as conn:
        page = server.render("lloyd budd", [], conn=conn, boxes=search.FIRST._replace(collapse=("name",)))
    tabs = re.findall(r'<div class="ftab" id="ftab-([a-z]+)">(.*?)(?=<div class="ftab" id=|</div>\s*</section>|\Z)', page, re.S)
    his = {t: {unescape(d) for d in re.findall(r'class="hit entity(?: folded)?"[^>]* data-dossier="([^"]*)"', seg)}
           for t, seg in tabs}
    with_him = {t: es for t, es in his.items() if any(people.entity_id(LLOYD) in urllib.parse.unquote(e) for e in es)}
    assert {"first", "last"} <= set(with_him), sorted(his)
    for t, es in with_him.items():
        assert len(es) == 1, (t, es)


def test_a_board_made_name_key_equals_pub_names_key_for_the_rows_pub_names_holds():
    """row_name_keys reads a row as the links lane does: on directors rows (parts) and candidates rows (a whole name,
    the Commission's "SURNAME, Given"), its keys are pub.names' own."""
    with db.read_connect() as conn:
        for view, where in (("directors", "last_name ilike 'budd'"), ("candidates", "name ilike 'budd,%%'")):
            v = cat.BY_NAME[view]
            rows = db.rows(conn, f"select *, {v.key_col} as key from pub.{view} where {where} limit 60")
            names = {n["ref"]: n for n in db.rows(conn, "select ref, kind, fl_key, full_key, has_middle from pub.names where ref = any(%s)",
                                                 ([links_view.ref(v, r["key"]) for r in rows],))}
            seen = 0
            for r in rows:
                n = names.get(links_view.ref(v, r["key"]))
                if n and n["kind"] == "person" and not panes.is_suppressed(v, r):
                    assert collapse.row_name_keys(v, r) == (n["fl_key"], n["full_key"], n["has_middle"]), r["key"]
                    seen += 1
            assert seen, view


LLOYD = "charities:charities/officers/1684473"


def test_lloyd_budd_s_dossier_reads_as_facts_folded_by_what_the_rows_say():
    """Ruling 117 (1) and (2), live: his five rows are three facts, the five celebrant lists one near entry,
    the candidacy another; no entry names a register, a view or a row count. Registers published since add near
    entries of the name (a land title, a Real Estate Authority decision, a minister's diary, 9 November 2026): each
    is near, never a fact, and each says what its row says, never the row's title ("name · key")."""
    from products.board import dossier
    with db.read_connect() as conn:
        t = time.time()
        x = dossier.gather(conn, people.entity_id(LLOYD))
        page = dossier.pane(x, "lloyd budd", search.FIRST)
        took = time.time() - t
    says = [unescape(re.sub(r"<[^>]+>", "", s)) for s in re.findall(r'<div class="say">(.*?)</div>', page)]
    assert "Director and shareholder of BUDD CONSULTANCY LIMITED since 4 December 2025" in says
    assert "Trustee of Keystone New Zealand Property Education Trust since 11 March 2025" in says
    assert "Lloyd Budd: marriage celebrant, listed 2020 to 2025" in says
    assert any(s.startswith("Lloyd Sam BUDD: candidate, Whangārei, 2026") for s in says)
    # 24 November 2026: the links rebuild confirmed his role and holding in a second company through the company
    # lookups (full-name@1, "Lloyd Sam BUDD"), one fact once its body is found by the entity's key
    assert "Director and shareholder of WHAU VALLEY HOLDINGS LIMITED 11 July 2006 to 21 April 2008" in says
    assert page.count('<li class="fact"') == 3 and page.count('<li class="fact near"') >= 2
    assert "five Gazette lists" in page and took < 2.0
    near_says = [unescape(re.sub(r"<[^>]+>", "", s)) for li in re.findall(r'<li class="fact near">(.*?)</li>', page, re.S)
                 for s in re.findall(r'<div class="say">(.*?)</div>', li)]
    assert near_says and not [s for s in near_says if " · " in s], near_says        # every near entry has its register's line
    for s in says:
        assert not re.search(r"\b\d+ rows?\b|registers?\b|single-row|gazette_celebrants|charity_officers|directors\b", s), s


def test_lloyd_budd_s_results_say_what_he_is_never_counts_or_views():
    """Ruling 117 (2), live: the entity card reads what he is; the single-row cards read what their row says."""
    with db.read_connect() as conn:
        page = server.render("lloyd budd", [], conn=conn, boxes=search.FIRST)
    results = page[page.index('id="results"'):page.index('class="sidecol"') if 'class="sidecol"' in page else len(page)]
    whats = [unescape(re.sub(r"<[^>]+>", "", w)) for w in re.findall(r'<div class="what">(.*?)</div>', results)]
    assert "director and shareholder, charity trustee" in whats
    assert len({w for w in whats if w.startswith("marriage celebrant, listed")}) == 5          # each tab lists them; five lists, five days
    assert any(w.startswith("candidate, ") for w in whats)
    assert not re.search(r"\d rows?, \d registers?|1 row, 1 register|single-row entity", results)


def test_lloyd_budd_s_entity_graph_is_one_drawing_from_every_row_and_in_both_states():
    """Ruling 117 (4), live: opened from his charity officer's row, his director's row or his shareholder's row,
    with the name fold and without, the entity is one node standing for one row, joined to his charity and his
    company; the fold lifts every plain node and line to its folded ends and adds none."""
    e, fid = people.entity_id(LLOYD), collapse.PREFIX + people.entity_id(LLOYD)
    seen = {}
    with db.read_connect() as conn:
        centres = sorted(f"{m['view']}:{m['key']}" for m in people.members_of(conn, [LLOYD])[LLOYD])
        assert len(centres) == 5          # his charity row, BUDD CONSULTANCY's director and shareholder rows, and
                                          # the lookups' role and holding in WHAU VALLEY HOLDINGS (24 November 2026)
        for cl in ((), ("name",)):
            for c in centres:
                t = time.time()
                d = server.graph_answer("lloyd budd", c, conn=conn, boxes=search.FIRST._replace(collapse=cl))
                assert time.time() - t < 2.0
                seen[(cl, c)] = ({n["id"]: n["view"] for n in d["nodes"]}, {(l["source"], l["target"], l["kind"]) for l in d["edges"]}, d)
    for cl, me in (((), e), (("name",), fid)):
        drawings = [seen[(cl, c)][:2] for c in centres]
        assert all(x == drawings[0] for x in drawings), cl                          # the same from every row
        nodes, lines = drawings[0]
        assert cl or nodes[me] == "charity_officers"                                # his first row by ref stands for him; a fold is typed whole
        ends = {b for a, b, k in lines if a == me and k == "role"} | {a for a, b, k in lines if b == me and k == "role"}
        assert {n for n in ends if n.startswith("charities:")} and {n for n in ends if n.startswith("companies:")}
    pn, pl, _ = seen[((), centres[0])]
    fn, fl, fd = seen[(("name",), centres[0])]
    members = set(next(n for n in fd["nodes"] if n["id"] == fid)["members"])
    to = {nid: (fid if nid in members else nid) for nid in pn}
    assert set(to.values()) == set(fn) and {(to[a], to[b], k) for a, b, k in pl if to[a] != to[b]} == fl


def ticked_in(res: str) -> dict:
    """{tick box value: the name its result shows} for each result carrying a tick box."""
    out = {}
    for a in re.findall(r"<article .*?</article>", res, re.S):
        t = re.search(r'class="tick" name="hk" value="([^"]*)"', a)
        if t:
            out[unescape(t.group(1))] = unescape(re.sub(r"<[^>]+>", "", re.search(r"<strong>(.*?)</strong>", a).group(1)))
    return out


def test_rank_group_folds_by_hand_into_one_entry_and_one_node_and_the_rest_stay_apart():
    """Ruling 119 on the real tables: the search "Rank Group" offers a tick
    box on each organisation and none on a person or a document; the group
    Rank Group Limited, the five RANK GROUP LIMITED holder rows and the
    Commerce Commission party, ticked, fold into one entry and one graph
    node, collapsed here by hand, and the other Rank Group companies stay
    apart; the address reopens it."""
    import urllib.parse
    with db.read_connect() as conn:
        plain = server.render("Rank Group", [], conn=conn)
        ticks = ticked_in(plain[plain.index('id="results"'):])
        (group,) = [t for t, name in ticks.items() if t.startswith(people.ENTITY) and name.startswith("Rank Group Limited")]
        holders = sorted(t for t, name in ticks.items() if t.startswith("shareholders:") and name == "RANK GROUP LIMITED")
        comcom = sorted(t for t in ticks if t.startswith("commerce_commission_parties:"))
        fold = (group, *holders, *comcom)
        companies = sorted(set(ticks) - set(fold))         # the other Rank Group organisations: 14 on 29 October
        assert len(holders) == 5 and len(comcom) >= 1 and len(companies) >= 10, (len(holders), len(comcom), len(companies))   # comcom: 1 on 29 Oct, 2 on 30 Oct (the lane's data moves)
        assert not [t for t in ticks if t.startswith(("directors:", "minister_diary_entries:", "gazette_notices:", "beehive_releases:",
                                                      "beehive_release_ministers:", "beehive_release_annotations:"))]
        mentions = [t for t in ticks if t.startswith("beehive_people:")]    # a release's mentions mix people and bodies: a body only
        kinds = {r["ref"]: r["kind"] for r in db.rows(conn, "select ref, kind from pub.names where ref = any(%s)",
                                                       ([links_view.ref(cat.BY_NAME["beehive_people"], t.split(":", 1)[1]) for t in mentions],))}
        assert all(kinds.get(links_view.ref(cat.BY_NAME["beehive_people"], t.split(":", 1)[1])) == "organisation" for t in mentions), kinds
        boxes = search.boxes_of(urllib.parse.parse_qs("all=1&" + urllib.parse.urlencode([("hk", m) for m in fold])))
        t = time.time()
        page = server.render("Rank Group", [], conn=conn, boxes=boxes, graph_open=True)
        took = time.time() - t
        g = graph.build(conn, "Rank Group", regs=search.selection(boxes, search.held_registers(db.pub_views(conn))), hand=boxes.hand)
        res = page[page.index('id="results"'):page.index('<div class="sidecol">')]
        lead = unescape(re.search(r'<article class="hit entity folded" data-graph="([^"]*)"', res).group(1))
        centre = urllib.parse.parse_qs(urllib.parse.urlsplit(lead).query)["c"][0]
        t = time.time()
        clicked = graph.build(conn, "", centre=centre, hand=search.boxes_of(urllib.parse.parse_qs(urllib.parse.urlsplit(lead).query)).hand)
        took_click = time.time() - t
        elsewhere = graph.build(conn, "", centre=companies[0], hand=boxes.hand)
    assert [n["fold"]["members"] for n in clicked["nodes"].values() if n.get("fold")] == [list(fold)]   # the entry's click opens the fold
    assert not [n for n in elsewhere["nodes"].values() if n.get("fold") and n["fold"]["by"] == ["hand"]]
    assert took_click < 5.0, took_click
    res = page[page.index('id="results"'):page.index('<div class="sidecol">')]
    assert "collapsed here by hand; not a link" in res and 'class="hit entity folded"' in res
    left = ticked_in(res)
    assert not set(fold) & set(left) and set(companies) <= set(left)                    # the other companies stay apart, still offered
    folds = [n for n in g["nodes"].values() if n.get("fold")]
    assert len(folds) == 1 and folds[0]["fold"]["words"] == "collapsed here by hand; not a link"
    assert set(folds[0]["fold"]["members"]) == set(fold), sorted(set(fold) ^ set(folds[0]["fold"]["members"]))
    assert not set(companies) & set(folds[0]["fold"]["members"])
    assert took < 10.0, took


def test_a_path_saved_with_a_fold_by_hand_reopens_folded(monkeypatch):
    """Ruling 119: a path saved while a fold by hand is open keeps it; from the
    saved list it reopens folded. The path planted in this session's scratch schema in the sample."""
    import urllib.parse
    from products.board import state
    from support import db as sdb
    schema = "scratch_board_14"
    monkeypatch.setattr(db, "STATE", f"querynz_v4_sample/{schema}")
    with sdb.connect(sdb.OWNER_KEY, "querynz_v4_sample") as c:
        c.execute(f"create schema if not exists {schema}")
        c.commit()
    state.apply()
    state.apply()                                                                       # applied twice, as the integrator may: no error
    with db.read_connect() as conn:
        plain = server.render("Rank Group", [], conn=conn)
        ticks = ticked_in(plain[plain.index('id="results"'):])
        fold = sorted(t for t, name in ticks.items() if t.startswith("shareholders:") and name == "RANK GROUP LIMITED")
        boxes = search.boxes_of(urllib.parse.parse_qs("all=1&" + urllib.parse.urlencode([("hk", m) for m in fold])))
        name = f"rank by hand {time.time():.0f}"
        state.save_path(name, "Rank Group", [fold[0]], urllib.parse.urlencode(boxes.params()))
        saved = panes.paths_pane(state.paths(conn))
        link = unescape(re.search(r'<a class="row" href="([^"]*)">' + re.escape(name) + "</a>", saved).group(1))
        qs = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)
        page = server.render("Rank Group", server.parse_path(qs["p"][0]), conn=conn, boxes=search.boxes_of(qs))
    assert search.boxes_of(qs).hand == boxes.hand and len(fold) == 5
    assert "collapsed here by hand; not a link" in page[page.index('id="results"'):]
