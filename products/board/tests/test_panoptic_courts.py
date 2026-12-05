"""Panoptic's courts domain (products/board/panoptic/courts.py): stories from the published judgments, on a fake
connection. The fixtures' names are made up; a withheld name is NULL as the lane publishes it, plus a sentinel the
lane would never publish, to prove nothing reads it through."""
from __future__ import annotations

import datetime as dt

from products.board.panoptic import courts
from products.board.panoptic.domain import Domain, Story

D = dt.date(2026, 11, 30)
SINCE, UNTIL = dt.date(2026, 11, 27), dt.date(2026, 12, 4)
SECRET = "SENTINEL HIDDEN NAME"


class Cur:
    def __init__(self, rows):
        self.rows = rows
        cols = list(rows[0]) if rows else ["x"]
        self.description = [(c,) for c in cols]

    def __iter__(self):
        return iter([tuple(r.values()) for r in self.rows])

    def fetchone(self):
        return tuple(self.rows[0].values()) if self.rows else None


def judgment(key, **kw):
    r = {"key": key, "citation": f"[2026] NZHC {key}", "court": "NZHC", "court_name": "HIGH COURT",
         "case_numbers": ["CIV-2026-404-1"], "judgment_date": D, "judges": "Example J", "heading": "A heading",
         "outcome": ["application dismissed"], "names_withheld": False, "suppression": False, "document": "a" * 64,
         "page": 1, "source_url": f"https://courts.example/{key}.pdf", "case_slug": None, "kind": "civil",
         "case_name": None, "case_suppressed": None}
    r.update(kw)
    return r


def party(judgment_key, position, role, name, **kw):
    r = {"key": f"{judgment_key}/party/{position}", "judgment": judgment_key, "position": position, "role": role,
         "name": name, "withheld": False, "anonymised": False, "crown": False}
    r.update(kw)
    return r


class Conn:
    def __init__(self, judgments=(), parties=(), people=(), links=(), mentions=None):
        self.judgments, self.parties, self.people, self.links = list(judgments), list(parties), list(people), list(links)
        self.mentions = mentions                # the judges joined (registers/courts/judges.py); None: not published
        self.calls = []

    def execute(self, sql, params=()):
        self.calls.append((sql, list(params or ())))
        if "from information_schema.tables" in sql:
            return Cur([{"x": 1}] if self.mentions is not None else [])
        if "join pub.court_judge_mentions m" in sql:
            return Cur([m for m in self.mentions if m["document"] in params[0]])
        if "from pub.court_judgments j" in sql:
            since, until = params[0], params[1]
            return Cur([j for j in self.judgments if since <= j["judgment_date"] <= until])
        if "from pub.court_judgment_parties where judgment = any" in sql:
            return Cur([p for p in self.parties if p["judgment"] in params[0]])
        if "from pub.court_people" in sql:
            return Cur([p for p in self.people if p["document"] in params[0]])
        if "from pub.links" in sql:
            want = set(params[0])
            n = {}
            for a, b in self.links:
                for r in (a, b):
                    if r in want:
                        n[r] = n.get(r, 0) + 1
            return Cur([{"r": r, "n": c} for r, c in n.items()])
        raise AssertionError(f"unexpected query: {sql}")


def no_store(monkeypatch):
    monkeypatch.setattr(courts, "_documents", lambda conn, shas: {})


def everything(s: Story) -> str:
    return " ".join([s.headline, s.blurb, s.section, s.source, s.source_label] + [n.text + " " + n.ref for n in s.names])


def test_the_domain_keeps_the_contract():
    assert isinstance(courts.DOMAIN, Domain) and courts.DOMAIN.key == "courts"
    assert courts.DOMAIN.date_column.endswith("judgment_date") and courts.DOMAIN.limits
    assert {f.key for f in courts.DOMAIN.filters} == {"court", "kind", "judge", "counsel"}
    assert ("NZCA", "Court of Appeal") in courts.DOMAIN.filters[0].choices(None)
    assert [k for k, _ in courts.DOMAIN.filters[1].choices(None)] == ["criminal", "employment", "civil", "not stated"]


def test_a_judgment_reads_a_v_b_with_its_court_outcome_and_source(monkeypatch):
    no_store(monkeypatch)
    conn = Conn([judgment("j1")], [party("j1", 1, "Plaintiff", "EXAMPLE HOLDINGS LIMITED"),
                                   party("j1", 2, "First Defendant", "PAT SAMPLE"),
                                   party("j1", 3, "Second Defendant", "LEE SAMPLE")],
                links=[("courts:j1/party/1", "companies:x"), ("courts:j1/party/2", "linz:y"), ("courts:j1/party/2", "z:z")])
    [s] = courts.stories(conn, SINCE, UNTIL, {}, 120)
    assert s.headline == "EXAMPLE HOLDINGS LIMITED v PAT SAMPLE and others"
    assert s.section == "High Court" and s.on == D and s.key == "j1"
    assert s.blurb.splitlines() == ["High Court · civil · application dismissed", "[2026] NZHC j1 · Example J"]
    assert s.source == "https://courts.example/j1.pdf" and "publisher" in s.source_label
    assert [(n.text, n.kind, n.ref) for n in s.names] == [
        ("EXAMPLE HOLDINGS LIMITED", "organisation", "court_judgment_parties:j1/party/1"),
        ("PAT SAMPLE", "person", "court_judgment_parties:j1/party/2"),
        ("LEE SAMPLE", "person", "court_judgment_parties:j1/party/3")]
    assert s.connections == 3 and ("court", "NZHC") in s.tags and ("kind", "civil") in s.tags
    links = [c for c in conn.calls if "pub.links" in c[0]]
    assert len(links) == 1, "one links query per page, not per story"


def test_a_suppressed_party_never_reaches_a_story_and_its_judgment_offers_no_source(monkeypatch):
    no_store(monkeypatch)
    conn = Conn([judgment("j2", names_withheld=True, suppression=True, heading=SECRET, case_name=SECRET, kind="criminal")],
                [party("j2", 1, "Prosecutor", "THE KING", crown=True),
                 party("j2", 2, "Defendant", None, withheld=True),
                 party("j2", 3, "Defendant", SECRET, withheld=True),
                 party("j2", 4, "Respondent", "[A]", anonymised=True)],
                links=[("courts:j2/party/2", "x:1"), ("courts:j2/party/3", "x:2")])
    [s] = courts.stories(conn, SINCE, UNTIL, {}, 120)
    assert SECRET not in everything(s)
    assert s.headline == "THE KING v [name suppressed] and others"
    assert [n.text for n in s.names] == ["THE KING"], "a withheld or anonymised party is never a name"
    assert s.source == "" and s.source_label == courts.NO_SOURCE_WITHHELD
    assert s.connections == 0, "a withheld party's links are not counted"


def test_without_parties_the_heading_is_used_only_where_no_name_is_withheld(monkeypatch):
    no_store(monkeypatch)
    conn = Conn([judgment("j3", heading=SECRET, names_withheld=True), judgment("j4", heading="Re an example trust")])
    s3, s4 = courts.stories(conn, SINCE, UNTIL, {}, 120)
    assert s3.headline == "Judgment [2026] NZHC j3" and SECRET not in everything(s3)
    assert s4.headline == "Re an example trust"


def test_the_captured_document_is_the_source_where_the_store_holds_it(monkeypatch):
    monkeypatch.setattr(courts, "_documents", lambda conn, shas: {"a" * 64: {"state": "served", "kind": "pdf"}})
    [s] = courts.stories(Conn([judgment("j5", page=3)]), SINCE, UNTIL, {}, 120)
    assert s.source == f"/doc/{'a' * 64}#page=3" and s.source_label == "judgment (captured copy)"


def test_filters_narrow_the_query_with_parameters(monkeypatch):
    no_store(monkeypatch)
    conn = Conn()
    courts.stories(conn, SINCE, UNTIL, {"court": "NZCA", "kind": "criminal", "name": "50%_x", "place": "Wellington",
                                        "q": "dismissed"}, 40)
    sql, params = conn.calls[0]
    assert "upper(j.court) = upper(%s)" in sql and "NZCA" in params
    assert courts.KIND_SQL + " = %s" in sql and "criminal" in params
    assert "p.name ilike %s" in sql and "%50\\%\\_x%" in params, "a name's wildcards are taken literally"
    assert "j.registry ilike %s" in sql and "%Wellington%" in params
    assert "not coalesce(j.names_withheld, false) and j.heading ilike %s" in sql, "a withheld heading is never searched"
    assert "NZCA" not in sql and "criminal'" not in sql.replace("then 'criminal'", ""), "values are parameters"
    assert params[-1] == 40


def test_a_judge_who_sat_and_counsel_as_printed_narrow_the_query(monkeypatch):
    no_store(monkeypatch)
    conn = Conn()
    courts.stories(conn, SINCE, UNTIL, {"judge": "abc123", "counsel": "M J Spoon"}, 40)
    sql, params = conn.calls[0]
    assert "m.judge = %s and m.outcome = 'joined'" in sql and "abc123" in params
    assert "j.judges ilike" in sql, "the judge sat: the judgment's own list of judges prints the surname"
    assert "cp.role = 'counsel'" in sql and "not coalesce(cp.suppressed, false)" in sql and "%M J Spoon%" in params
    assert "abc123" not in sql and "Spoon" not in sql
    assert [f.key for f in courts.DOMAIN.filters] == ["court", "kind", "judge", "counsel"]
    assert courts.judge_choices(None) == []


def test_the_date_window_is_honoured(monkeypatch):
    no_store(monkeypatch)
    conn = Conn([judgment("in", judgment_date=dt.date(2026, 12, 1)), judgment("old", judgment_date=dt.date(2026, 11, 1)),
                 judgment("edge", judgment_date=SINCE)])
    got = courts.stories(conn, SINCE, UNTIL, {}, 120)
    assert {s.key for s in got} == {"in", "edge"}
    sql, params = conn.calls[0]
    assert "j.judgment_date between %s and %s" in sql and params[:2] == [SINCE, UNTIL]


def test_an_empty_window_returns_nothing_and_asks_nothing_more(monkeypatch):
    no_store(monkeypatch)
    conn = Conn([judgment("old", judgment_date=dt.date(2020, 1, 1))])
    assert courts.stories(conn, SINCE, UNTIL, {}, 120) == []
    assert len(conn.calls) == 1


def test_versus_and_court_labels():
    assert courts.versus([party("x", 1, "Appellant", "A ONE"), party("x", 2, "Respondent", "B TWO")]) == "A ONE v B TWO"
    assert courts.versus([party("x", 1, "Applicant", "A ONE")]) == "A ONE"
    assert courts.court_label("NZERA", "") == "Employment Relations Authority"
    assert courts.court_label("", "", "Example MB 12") == "Māori Land Court"
    assert courts.court_label("NZXX", "") == "NZXX"


def test_a_story_names_its_joined_judges_so_a_watched_judge_finds_it(monkeypatch):
    no_store(monkeypatch)
    j = {"key": "j1", "citation": "[2026] NZHC 1", "court": "NZHC", "court_name": None, "case_numbers": [],
         "judgment_date": dt.date(2026, 3, 1), "judges": "Example J", "heading": "", "outcome": [], "names_withheld": False,
         "suppression": False, "document": "d" * 64, "page": 1, "source_url": "", "case_slug": None, "kind": "judgment",
         "case_name": None, "case_suppressed": None}
    m = [{"document": "d" * 64, "person": "p1", "printed": "Example J", "judge": "jk", "judge_name": "Anna Example",
          "outcome": "joined", "candidates": ["jk"]},
         {"document": "d" * 64, "person": "p2", "printed": "Judge Other", "judge": None, "judge_name": None,
          "outcome": "ambiguous", "candidates": ["a", "b"]}]
    got = courts.stories(Conn([j], mentions=m), dt.date(2026, 1, 1), dt.date(2026, 12, 1), {}, 10)
    assert [(n.text, n.ref) for n in got[0].names] == [("Anna Example", "court_judges:jk")]
    assert courts.stories(Conn([j]), dt.date(2026, 1, 1), dt.date(2026, 12, 1), {}, 10)[0].names == ()
