"""Panoptic's shell (products/board/panoptic/__init__.py, page.py): two fake domains, no database."""
from __future__ import annotations

import dataclasses
import datetime as dt

import pytest

from products.board import panoptic
from products.board.panoptic import domain as dm
from products.board.panoptic.domain import Domain, Filter, Name, Story

TODAY = dt.date(2026, 12, 4)
SEEN: list = []


def _stories(conn, since, until, f, limit):
    SEEN.append((since, until, dict(f), limit))
    return [
        Story("a", TODAY - dt.timedelta(days=3), "Old but connected", section="High Court", connections=5,
              source="/doc/" + "a" * 64, source_label="judgment PDF", tags=(("court", "High Court"),),
              names=(Name("Acme Limited", "organisation", "companies:123"), Name("A Person", "person"))),
        Story("b", TODAY - dt.timedelta(days=1), "Newest, connected too", section="District Court", connections=5),
        Story("c", TODAY, "Newest of all", section="High Court", connections=1, source="/doc/" + "c" * 64,
              source_label="judgment PDF", inspect="court_judgments:c-key"),
        Story("d", TODAY - dt.timedelta(days=2), "In a section not named", section="Tribunal"),
        Story("e", TODAY - dt.timedelta(days=1), "<script>alert(1)</script>", blurb='a "quoted" & <b>bold</b> blurb',
              section="District Court", source='javascript:"x"<', source_label="<i>label</i>",
              tags=(("court", "<img src=x>"),), names=(Name("<b>N</b>", "person", "x:<1>"),)),
    ]


def _choices(conn):
    return [("high", "High Court"), ("district", "District Court")]


COURTS = Domain(key="courts", label="Courts", date_column="pub.court_judgments.decided_on", stories=_stories,
                filters=(Filter("court", "Court", "choice", _choices), Filter("kind", "Kind of case", "text")),
                limits="Judgments only.", sections=("District Court", "High Court"))


def _raises(conn, since, until, f, limit):
    raise RuntimeError("relation pub.gazette_notices does not exist\nLINE 1: ...")


GAZETTE = Domain(key="gazette", label="Gazette", date_column="pub.gazette_notices.published_on", stories=_raises)


@pytest.fixture(autouse=True)
def two(monkeypatch):
    SEEN.clear()
    monkeypatch.setattr(panoptic, "domains", lambda: ([COURTS, GAZETTE], {}))


def test_the_index_shows_each_domains_lead_and_its_next_stories_and_a_raising_domain_does_not_crash_it():
    """Arthur, 5 December 2026 ("all of them"): the index shows stories, not counts."""
    html = panoptic.render(None, "/panoptic", {}, today=TODAY)
    assert 'data-tab="panoptic"' in html and 'class="on" data-tab="panoptic"' in html
    courts = html[html.index('<section class="pp-dom" data-d="courts">'):html.index('<section class="pp-dom" data-d="gazette">')]
    assert '<h2><a href="/panoptic/courts">Courts</a><span class="n">5 stories</span></h2>' in courts
    assert '<h3>Newest, connected too</h3>' in courts, "the lead: the most connections"
    assert courts.count('class="pp-line"') == 3, "and the next three as lines"
    assert '>Open Courts</a>' in courts
    gazette = html[html.index('<section class="pp-dom" data-d="gazette">'):]
    assert 'Could not be read: RuntimeError: relation' in gazette
    assert html.index('data-d="courts"') < html.index('data-d="gazette"')


def test_the_lead_is_the_most_connections_then_the_newest_and_sections_keep_the_domains_order():
    html = panoptic.render(None, "/panoptic/courts", {}, today=TODAY)
    assert '<nav class="po-row">' in html and 'class="on" data-d="courts" href="/panoptic/courts"' in html
    top = html.index('<section class="pp-top">')
    h = lambda name: html.index(f"<h2><span>{name}</span>")  # noqa: E731
    assert html.index("Newest, connected too", top) < h("District Court"), "5 connections, newer of two"
    assert 'class="pp-story lead"' in html and "<h3>Newest, connected too</h3>" in html
    assert 'href="#sec-district-court">District Court</a>' in html, "the sections beside the lead"
    assert h("District Court") < h("High Court") < h("Tribunal")
    high = html[h("High Court"):h("Tribunal")]
    assert high.index("Newest of all") < high.index("Old but connected"), "newest first within a section"
    assert html.count("Newest, connected too") == 1, "the lead is shown once"
    assert "Known limits: Judgments only. Stories are placed by pub.court_judgments.decided_on." in html


def test_a_section_draws_three_stories_then_lines_and_folds_repeats_about_one_organisation():
    from products.board.panoptic.domain import Name
    xs = [Story(f"s{i}", TODAY - dt.timedelta(days=i), f"Story {i}", section="New directors",
                names=(Name(f"Person {i}", "person"), Name("Ryman Healthcare Limited" if i in (4, 6) else f"Co {i}", "organisation")))
          for i in range(8)]
    d = dataclasses.replace(COURTS, group=True)
    html = panoptic.section(d, "New directors", xs, {}, panoptic.linker(None))
    assert html.count('class="pp-story ') == 3 and "Story 0" in html and "Story 2" in html
    assert html.count('<li class="pp-line grp">') == 1 and "Ryman Healthcare Limited</span><span class=\"n\">2 stories" in html
    assert html.count('<li class="pp-line" data-key=') == 3 + 2, "3, 5, 7 alone; 4 and 6 inside the fold"
    off = panoptic.section(dataclasses.replace(COURTS, group=False), "x", xs, {}, panoptic.linker(None))
    assert 'pp-line grp' not in off
    crown = [dataclasses.replace(x, names=(Name("The King", "organisation"),)) for x in xs]
    assert 'pp-line grp' not in panoptic.section(d, "x", crown, {}, panoptic.linker(None)), "the Crown never groups"


def test_a_domain_without_a_lead_draws_its_sections_as_columns_and_keeps_an_empty_one(monkeypatch):
    cols = dataclasses.replace(COURTS, lead=False, columns=True, sections=("Court of Record", "District Court", "High Court"))
    monkeypatch.setattr(panoptic, "domains", lambda: ([cols, GAZETTE], {}))
    html = panoptic.render(None, "/panoptic/courts", {}, today=TODAY)
    assert "lead story" not in html and 'pp-story lead' not in html
    assert '<div class="pp-cols">' in html
    h = lambda name: html.index(f"<h2><span>{name}</span>")  # noqa: E731
    assert h("Court of Record") < h("District Court") < h("High Court")
    empty = html[h("Court of Record"):h("District Court")]
    assert "none in this window" in empty
    assert html.count("Newest, connected too") == 1


def test_lead_of_breaks_ties_by_date_then_the_domains_order():
    s = [Story("x", TODAY, "x"), Story("y", TODAY, "y"), Story("z", TODAY - dt.timedelta(days=1), "z", connections=1)]
    assert panoptic.lead_of(s).key == "z"
    assert panoptic.lead_of(s[:2]).key == "x"
    assert panoptic.lead_of([]) is None


def test_a_story_shows_its_names_as_board_links_its_tags_as_filters_and_its_source():
    html = panoptic.render(None, "/panoptic/courts", {"since": ["2026-11-01"]}, today=TODAY)
    assert '<a href="/?q=Acme+Limited&amp;d=companies%3A123">Acme Limited</a><span class="sep"> · </span><span class="nm">A Person</span>' in html
    assert '<a href="/panoptic/courts?since=2026-11-01&amp;court=High+Court">High Court</a>' in html
    assert '<a href="/doc/' + "a" * 64 + '" target="_blank" rel="noopener noreferrer">judgment PDF</a>' in html
    assert "3 Dec 2026 · no source held" in html


def test_a_raising_domain_is_one_line_on_its_page():
    html = panoptic.render(None, "/panoptic/gazette", {}, today=TODAY)
    assert '<p class="po-why">Gazette could not be read: RuntimeError: relation pub.gazette_notices does not exist</p>' in html
    assert "LINE 1" not in html and "Known limits: none recorded" in html


def test_an_unknown_domain_and_a_broken_module_are_lines(monkeypatch):
    assert "no domain called nowhere yet" in panoptic.render(None, "/panoptic/nowhere", {}, today=TODAY)
    monkeypatch.setattr(panoptic, "domains", lambda: ([COURTS], {"parliament": "SyntaxError: bad"}))
    assert "the parliament domain could not be loaded: SyntaxError: bad" in panoptic.render(None, "/panoptic", {}, today=TODAY)


def test_the_window_defaults_to_the_last_seven_days_and_reads_since_and_until():
    assert dm.window({}, TODAY) == (TODAY - dt.timedelta(days=7), TODAY)
    assert dm.window({"until": "2026-11-30"}, TODAY) == (dt.date(2026, 11, 23), dt.date(2026, 11, 30))
    assert dm.window({"since": "2026-12-03", "until": "2026-12-01"}, TODAY) == (dt.date(2026, 12, 1), dt.date(2026, 12, 3))
    assert dm.window({"since": "not a date"}, TODAY) == (TODAY - dt.timedelta(days=7), TODAY)
    panoptic.render(None, "/panoptic/courts", {}, today=TODAY)
    assert SEEN[0][:2] == (TODAY - dt.timedelta(days=7), TODAY) and SEEN[0][3] == dm.LIMIT


def test_a_thin_week_shows_the_newest_stories_and_says_so(monkeypatch):
    """Fewer than FULL stories in the last DAYS and no dates asked: the newest within LOOKBACK, with a note."""
    def thin(conn, since, until, f, limit):
        SEEN.append((since, until, dict(f), limit))
        old = [Story(f"o{i}", dt.date(2026, 9, 23) - dt.timedelta(days=i), f"Sitting {i}") for i in range(30)]
        return [s for s in old if since <= s.on <= until]
    d = Domain(key="hansard", label="Hansard", date_column="sitting_on", stories=thin,
               empty=lambda conn, since, until, f: "the newest sitting held is 23 September")
    monkeypatch.setattr(panoptic, "domains", lambda: ([d], {}))
    html = panoptic.render(None, "/panoptic/hansard", {}, today=TODAY)
    assert SEEN[1][0] == TODAY - dt.timedelta(days=panoptic.LOOKBACK)
    assert ("The last 7 days hold nothing (the newest sitting held is 23 September). This page shows the newest 30, "
            "from 25 Aug 2026 to 23 Sep 2026.") in html
    assert 'value="2026-08-25"' in html and 'value="2026-09-23"' in html
    SEEN.clear()
    html = panoptic.render(None, "/panoptic/hansard", {"until": ["2026-12-04"]}, today=TODAY)
    assert len(SEEN) == 1 and "This page shows the newest" not in html     # dates asked: the window as asked


def test_filters_are_passed_through_and_drawn_in_the_bar():
    qs = {"since": ["2026-11-20"], "until": ["2026-11-27"], "name": ["Acme"], "place": ["Nelson"], "q": ["fraud"],
          "court": ["district"], "kind": ["civil"], "stray": ["dropped"]}
    html = panoptic.render(None, "/panoptic/courts", qs, today=TODAY)
    since, until, f, limit = SEEN[-1]
    assert (since, until) == (dt.date(2026, 11, 20), dt.date(2026, 11, 27))
    assert f == {"since": "2026-11-20", "until": "2026-11-27", "name": "Acme", "place": "Nelson", "q": "fraud",
                 "court": "district", "kind": "civil"}, "the window, the common filters and the domain's own; nothing else"
    assert '<select name="court"><option value="">any</option><option value="high">High Court</option>' \
           '<option value="district" selected>District Court</option></select>' in html
    assert '<input type="text" name="kind" value="civil"' in html and '<input type="date" name="since" value="2026-11-20">' in html
    for c in dm.COMMON:
        assert f'name="{c.key}"' in html


def test_no_story_field_is_printed_unescaped():
    html = panoptic.render(None, "/panoptic/courts", {}, today=TODAY)
    for raw in ("<script>alert(1)", "<b>bold</b>", "<i>label</i>", "<img src=x>", "<b>N</b>", 'javascript:"x"<'):
        assert raw not in html, raw
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert "a &quot;quoted&quot; &amp; &lt;b&gt;bold&lt;/b&gt; blurb" in html
    assert 'href="javascript:&quot;x&quot;&lt;"' in html and "&lt;i&gt;label&lt;/i&gt;" in html


def test_the_real_domains_load_in_order_and_a_missing_module_is_skipped(monkeypatch):
    monkeypatch.undo()                          # the real domains(), not the two fakes
    ds, broken = panoptic.domains()
    assert not broken, broken
    keys = [d.key for d in ds]
    assert "news" in keys and keys == [k for k in panoptic.ORDER if k in keys]
    monkeypatch.setattr(panoptic, "ORDER", ("no_such_domain", "news"))
    assert [d.key for d in panoptic.domains()[0]] == ["news"] and panoptic.domains()[1] == {}


def test_news_is_the_paper_on_the_contract():
    from products.board.panoptic import news
    from products.board.tests import test_paper as tp
    from products.board import paper
    got = news.stories(tp.Conn(20), TODAY - dt.timedelta(days=7), TODAY, {"publisher": "RNZ.co.nz"}, 120, store=tp.Store())
    assert len(got) == 20 and all(isinstance(s, Story) for s in got)
    s = got[0]
    assert s.source == "https://www.rnz.co.nz/0" and s.picture == "/paper/picture?k=rnz.co.nz%2F0"
    assert ("publisher", "rnz.co.nz") in s.tags and s.section == "business"
    assert set(news.DOMAIN.sections) == {d for d, _ in paper.DESKS} | {paper.MORE}
    named = news.stories(tp.Conn(20), TODAY - dt.timedelta(days=7), TODAY, {"name": "hurrell"}, 120, store=tp.Store())
    assert len(named) == 10
    worded = news.stories(tp.Conn(20), TODAY - dt.timedelta(days=7), TODAY, {"q": "story <3>"}, 120, store=tp.Store())
    assert [x.key for x in worded] == ["rnz.co.nz/3"]


def test_an_empty_window_says_the_domains_own_line_and_a_raising_one_falls_back(monkeypatch):
    import dataclasses

    def none(conn, since, until, f, limit):
        return []
    said = dataclasses.replace(GAZETTE, stories=none,
                               empty=lambda conn, since, until, f: "the newest release covers to 31 August 2026")
    monkeypatch.setattr(panoptic, "domains", lambda: ([said], {}))
    html = panoptic.render(None, "/panoptic/gazette", {}, today=TODAY)
    assert '<p class="why">the newest release covers to 31 August 2026</p>' in html
    broke = dataclasses.replace(said, empty=lambda *a: 1 / 0)
    monkeypatch.setattr(panoptic, "domains", lambda: ([broke], {}))
    html = panoptic.render(None, "/panoptic/gazette", {}, today=TODAY)
    assert "no gazette story from 27 Nov 2026 to 4 Dec 2026 with these filters" in html


def test_a_domain_shows_and_receives_only_the_common_filters_it_applies(monkeypatch):
    import dataclasses
    noplace = dataclasses.replace(COURTS, common=("name", "q"))
    monkeypatch.setattr(panoptic, "domains", lambda: ([noplace], {}))
    html = panoptic.render(None, "/panoptic/courts", {"place": ["Nelson"], "name": ["Acme"]}, today=TODAY)
    assert 'name="place"' not in html and 'name="name"' in html and 'name="q"' in html
    assert "place" not in SEEN[-1][2] and SEEN[-1][2]["name"] == "Acme"


def test_a_name_ref_opens_the_row_on_the_boards_own_route():
    from urllib.parse import parse_qs, urlsplit
    from products.board import dossier, server
    ref = "companies:9429000000000"
    u = urlsplit(panoptic.linker(None)(Name("Acme Limited", "organisation", ref)))
    assert u.path == "/" and parse_qs(u.query)["d"] == [ref], "the page that opens a row's dossier reads d="
    assert server.parse_centre(ref) == dossier.parse(ref) == ref


class Found:
    """A connection whose pub.names knows one lane ref and whose members view holds one key."""
    names = {"house:m-7": ("members", "m-7")}

    def execute(self, sql, params=()):
        rows, cols = [], ["x"]
        if "information_schema" in sql:
            rows = [(1,)]
        elif "from pub.names" in sql:
            cols = ["view", "key"]
            rows = [self.names[params[0]]] if params[0] in self.names else []
        elif "pub.court_judgment_parties" in sql and params and params[0] == "abc/party/1":
            rows = [(1,)]
        return type("C", (), {"description": [(c,) for c in cols],
                              "fetchone": lambda _s: rows[0] if rows else None,
                              "fetchall": lambda _s: rows, "__iter__": lambda _s: iter(rows)})()


def test_a_lane_ref_resolves_to_the_boards_centre_and_one_that_does_not_is_plain_text(monkeypatch):
    from products.board import catalogue as cat
    assert panoptic.centre_of(Found(), "house:m-7") == "members:m-7", "pub.names places a lane ref"
    monkeypatch.setattr(cat, "views_of", lambda register: [cat.BY_NAME["court_judgment_parties"]] if register == "courts" else [])
    assert panoptic.centre_of(Found(), "courts:abc/party/1") == "court_judgment_parties:abc/party/1", "else the register's view"
    assert panoptic.centre_of(Found(), "courts:nowhere") == "" and panoptic.centre_of(Found(), "house:gone") == ""
    assert panoptic.centre_of(None, "house:m-7") == "", "no connection: nothing to resolve by"
    stories = [Story("s", TODAY, "Two names", names=(Name("A Member", "person", "house:m-7"),
                                                       Name("Gone Person", "person", "house:gone")))]
    monkeypatch.setattr(panoptic, "domains", lambda: ([dm.Domain("courts", "Courts", "d", lambda *a: stories)], {}))
    html = panoptic.render(Found(), "/panoptic/courts", {}, today=TODAY)
    assert '<a href="/?q=A+Member&amp;d=members%3Am-7">A Member</a><span class="sep"> · </span><span class="nm">Gone Person</span></div>' in html


def test_a_blurbs_two_lines_are_a_line_break_each_escaped(monkeypatch):
    stories = [Story("s", TODAY, "h", blurb="first <line>\nsecond & last")]
    monkeypatch.setattr(panoptic, "domains", lambda: ([dm.Domain("courts", "Courts", "d", lambda *a: stories)], {}))
    assert "<p>first &lt;line&gt;<br>second &amp; last</p>" in panoptic.render(None, "/panoptic/courts", {}, today=TODAY)


def test_an_old_domain_key_opens_the_domain_it_became(monkeypatch):
    d = Domain(key="hansard", label="Hansard", date_column="sitting_on", stories=_stories)
    monkeypatch.setattr(panoptic, "domains", lambda: ([d], {}))
    html = panoptic.render(None, "/panoptic/parliament", {}, today=TODAY)
    assert "no domain called" not in html and "Panoptic · Hansard" in html


def test_an_ordered_domain_keeps_its_own_section_and_story_order():
    d = dataclasses.replace(COURTS, lead=False, ordered=True)
    s = [Story(key=k, on=on, headline=k, section=sec) for k, on, sec in (
        ("a", dt.date(2026, 9, 23), "Wed"), ("b", dt.date(2026, 9, 23), "Wed"), ("c", dt.date(2026, 9, 22), "Tue"),
        ("w", dt.date(2026, 9, 30), "Written questions"))]
    got = panoptic.arrange(d, s)
    assert [(n, [x.key for x in xs]) for n, xs in got] == [("Wed", ["a", "b"]), ("Tue", ["c"]), ("Written questions", ["w"])]


def test_a_story_with_a_row_opens_the_inspector_beside_the_page_and_keeps_its_document_in_the_by_line(monkeypatch):
    from products.board.panoptic import record
    from products.board.panoptic.domain import Inspection
    monkeypatch.setattr(record, "inspect", lambda conn, ref, open_href: Inspection(title=f"held data of {ref}"))
    html = panoptic.render(None, "/panoptic/courts", {}, today=TODAY)
    assert '<a class="go" href="/panoptic/courts?open=court_judgments%3Ac-key"><h3>Newest of all</h3>' in html
    assert 'href="/doc/' + "c" * 64 + '"' in html, "the document stays in the by-line"
    assert '<aside class="pp-insp">' not in html
    opened = panoptic.render(None, "/panoptic/courts", {"open": ["court_judgments:c-key"]}, today=TODAY)
    assert '<div class="pp-split open">' in opened and "held data of court_judgments:c-key" in opened
    assert '<a class="close" href="/panoptic/courts" title="close">' in opened
    bad = panoptic.render(None, "/panoptic/courts", {"open": ["nosuchview:1"]}, today=TODAY)
    assert '<aside class="pp-insp">' not in bad, "an address that is not a catalogued row opens nothing"


def test_a_domain_inspection_is_drawn_as_the_document_not_the_dossier(monkeypatch):
    from products.board.panoptic.domain import Inspection, Line
    seen = []

    def look(conn, ref):
        seen.append(ref)
        return Inspection(title="A v <B>", when="1 December 2026", links=(("judgment", "/doc/" + "c" * 64),),
                          sections=(("Named in the judgment: counsel", (Line("Cara", "for <A>", ref="court_people:x"),)),
                                    ("Not extracted yet", ())))
    inspected = dataclasses.replace(COURTS, inspect=look)
    monkeypatch.setattr(panoptic, "domains", lambda: ([inspected, GAZETTE], {}))
    html = panoptic.render(None, "/panoptic/courts", {"open": ["court_judgments:c-key"]}, today=TODAY)
    pane = html[html.index('<aside class="pp-insp">'):]
    assert seen == ["court_judgments:c-key"]
    assert "<h2>A v &lt;B&gt;</h2>" in pane and '<h3>Named in the judgment: counsel <span class="n">1</span></h3>' in pane
    assert 'href="/panoptic/courts?open=court_people%3Ax">Cara</a>' in pane and "for &lt;A&gt;" in pane, \
        "a named row opens in the inspector, not on the board"
    assert "<h3>Not extracted yet</h3><p class=\"note\">none</p>" in pane
    assert "open on the board, with its graph" in pane


def test_a_domain_with_tabs_draws_them_and_a_tab_is_its_own_page_on_the_parents_address(monkeypatch):
    """Arthur, 5 December 2026: the company notices move to Companies, under a Gazette tab."""
    def notices(conn, since, until, f, limit):
        SEEN.append(("tab", dict(f)))
        return [Story("n1", TODAY, "Liquidator appointed: Acme Limited", section="Insolvency: liquidator appointed",
                      inspect="gazette_notices:gazette/2026-ln1")]
    tab = Domain(key="courts", label="Courts · Gazette", date_column="pub.gazette_notices.published_on", stories=notices,
                 filters=(Filter("kind", "Notice kind", "text"),), limits="Notices only.")
    parent = dataclasses.replace(COURTS, tab_label="Register", tabs=(("gazette", "Gazette", tab),))
    monkeypatch.setattr(panoptic, "domains", lambda: ([parent, GAZETTE], {}))
    plain = panoptic.render(None, "/panoptic/courts", {"since": ["2026-11-01"]}, today=TODAY)
    assert '<nav class="pp-tabs"><a class="on" href="/panoptic/courts?since=2026-11-01">Register</a>' in plain
    assert '<a class="" href="/panoptic/courts?since=2026-11-01&amp;tab=gazette">Gazette</a>' in plain
    assert "Newest of all" in plain and "Liquidator appointed" not in plain
    html = panoptic.render(None, "/panoptic/courts", {"tab": ["gazette"], "kind": ["receivership"], "court": ["high"]},
                           today=TODAY)
    assert '<a class="on" href="/panoptic/courts?tab=gazette">Gazette</a>' in html
    assert "Liquidator appointed: Acme Limited" in html and "Newest of all" not in html
    assert ("tab", {"kind": "receivership", "tab": "gazette"}) in SEEN, "the tab's own filters, not the parent's"
    assert '<input type="hidden" name="tab" value="gazette">' in html and "Known limits: Notices only." in html
    assert 'href="/panoptic/courts?kind=receivership&amp;tab=gazette&amp;open=gazette_notices%3Agazette%2F2026-ln1"' in html
    unknown = panoptic.render(None, "/panoptic/courts", {"tab": ["nope"]}, today=TODAY)
    assert "Newest of all" in unknown, "an unknown tab is the domain itself"


def test_panoptic_wears_the_civic_theme_with_its_own_fonts_and_the_paper_tab_does_not():
    """Arthur, 5 December 2026: "lets go civic and source serif". The fonts come from the board itself (no address
    off the box), latin-ext included for macrons; the domain colour is set by the page's data-domain."""
    from products.board import assets
    from products.board.panoptic import theme
    css = theme.css()
    assert "font-family:'Source Serif 4'" in css and "U+0100-02BA" in css
    assert "http" not in css, "every font from /static/"
    for _, latin, ext, _ in theme.FONTS:
        assert latin in assets.FILES and ext in assets.FILES and assets.read(latin)[1] == "font/woff2"
    assert all(f'[data-domain="{k}"]' in css for k in theme.DOMAIN_COLOURS)
    from products.board import paper
    assert ".paper.civic" not in paper.CSS
