"""Panoptic's courts inspector (courts.inspect): a judgment shown as a document, the text reader's people by role, on a
fake connection. The names are made up; a withheld name is NULL as the lane publishes it, and a sentinel the lane would
never publish proves nothing reads it through."""
from __future__ import annotations

import datetime as dt

from products.board.panoptic import courts
from products.board.panoptic.domain import Inspection

D = dt.date(2026, 11, 30)
SHA = "a" * 64
SECRET = "SENTINEL HIDDEN NAME"


def judgment(**kw):
    r = {"key": "j1", "citation": "[2026] NZHC 1", "court": "NZHC", "court_name": "HIGH COURT", "case_numbers": ["CIV-1"],
         "judgment_date": D, "judges": ["Example J"], "heading": "A heading", "outcome": ["appeal dismissed"],
         "paragraphs": 40, "suppression": False, "suppression_kinds": [], "names_withheld": False, "case_slug": "acme-v-beta",
         "document": SHA, "page": 1, "source_url": "https://courts.example/j1.pdf", "read_from": "text",
         "reader": "registers.courts.caption 3", "profile": "courts-nzhc-civil-judgment", "profile_version": 3}
    r.update(kw)
    return r


PARTIES = [
    {"key": "j1/party/1", "position": 1, "role": "appellant", "name": "Acme Limited", "withheld": False, "anonymised": False,
     "crown": False, "capacity": None},
    {"key": "j1/party/2", "position": 2, "role": "respondent", "name": None, "withheld": True, "anonymised": False,
     "crown": False, "capacity": None},
]
PEOPLE = [
    {"key": f"{SHA}/person/1", "name": "Example J", "kind": "person", "role": "judge", "role_text": "Judge", "for_party": None,
     "page": 1, "suppressed": False},
    {"key": f"{SHA}/person/2", "name": "Cara Counsel", "kind": "person", "role": "counsel", "role_text": "counsel",
     "for_party": "the appellant", "page": 1, "suppressed": False},
    {"key": f"{SHA}/person/3", "name": None, "kind": "person", "role": "witness", "role_text": "witness", "for_party": None,
     "page": 4, "suppressed": True},
]
DOC = {"kind": "judgment_pdf", "summary": "The court dismissed the appeal.", "pages": 12, "text_chars": 30000,
       "model": "qwen4exp", "model_reader": "registers.courts.model_read 7", "profile": "courts-nzhc-civil-judgment",
       "profile_version": 3, "read_from": "text"}
CASE = {"key": "case1", "url": "https://courtsofnz.example/acme", "case_name": "Acme v Beta", "summary": "", "result": "Dismissed",
        "date_of_hearing": dt.date(2026, 10, 1), "suppression": None}


ITEMS = [
    {"kind": "amount", "value": "$4,500", "normal": "4500", "detail": "costs", "ordered": True, "times": 2, "page": 9},
    {"kind": "amount", "value": "$20,000", "normal": "20000", "detail": "damages", "ordered": True, "times": 1, "page": 9},
    {"kind": "amount", "value": "$100", "normal": "100", "detail": None, "ordered": False, "times": 1, "page": 3},
    {"kind": "statute", "value": "Holidays Act 2003", "normal": "Holidays Act 2003", "detail": None, "ordered": False, "times": 4, "page": 2},
    {"kind": "section", "value": "s 4", "normal": "4", "detail": "Holidays Act 2003", "ordered": False, "times": 1, "page": 2},
    {"kind": "section", "value": "s 9", "normal": "9", "detail": None, "ordered": False, "times": 1, "page": 3},
    {"kind": "case_cited", "value": "[2026] NZHC 1", "normal": "[2026] NZHC 1", "detail": None, "ordered": False, "times": 12, "page": 1},
    {"kind": "case_cited", "value": "[2019] NZSC 61", "normal": "[2019] NZSC 61", "detail": None, "ordered": False, "times": 3, "page": 4},
    {"kind": "case_cited", "value": "[2001] NZCA 9", "normal": "[2001] NZCA 9", "detail": None, "ordered": False, "times": 1, "page": 5},
    {"kind": "report_cited", "value": "[2005] 3 NZLR 721", "normal": "[2005] 3 NZLR 721", "detail": None, "ordered": False, "times": 1, "page": 5},
    {"kind": "date", "value": "1 March 2026", "normal": "2026-03-01", "detail": None, "ordered": False, "times": 1, "page": 2},
    {"kind": "date", "value": "9 May 2025", "normal": "2025-05-09", "detail": None, "ordered": False, "times": 1, "page": 2},
]


class Cur:
    def __init__(self, rows):
        self.rows = rows
        self.description = [(c,) for c in (list(rows[0]) if rows else ["x"])]

    def __iter__(self):
        return iter([tuple(r.values()) for r in self.rows])

    def fetchone(self):
        return tuple(self.rows[0].values()) if self.rows else None


class Conn:
    def __init__(self, j=None, doc=DOC, people=PEOPLE, links=(), mentions=()):
        self.j, self.doc, self.people, self.links = j or judgment(), doc, people, list(links)
        self.mentions = list(mentions)

    def execute(self, sql, params=()):
        if "from information_schema.tables" in sql:
            return Cur([{"x": 1}])
        if "join pub.court_judge_mentions m" in sql:
            return Cur(self.mentions)
        if "from pub.court_judges where key" in sql:
            return Cur([JUDGE] if params[0] == JUDGE["key"] else [])
        if "from pub.gazette_appointments" in sql:
            return Cur([{"key": "g1", "role": "barrister of Auckland a Judge of the High Court", "body": "Judge of the High Court",
                         "on": dt.date(2012, 3, 1)}])
        if "from pub.court_judge_mentions m join pub.court_people p" in sql:
            return Cur(JUDGMENTS_OF_JUDGE)
        if "from pub.court_judgments where key" in sql:
            return Cur([self.j] if params[0] == self.j["key"] else [])
        if "from pub.court_judgment_parties" in sql:
            return Cur(PARTIES)
        if "from pub.court_documents" in sql:
            return Cur([self.doc] if self.doc else [])
        if "from pub.court_people" in sql:
            return Cur(self.people)
        if "from pub.court_cases" in sql:
            return Cur([CASE])
        if "from pub.court_case_links" in sql:
            return Cur([{"label": "Judgment", "section": "Judgments", "href": "https://courtsofnz.example/j.pdf"}])
        if "from pub.court_text_items" in sql:
            return Cur(ITEMS)
        if "from pub.court_judgments where citation = any" in sql:
            return Cur([{"citation": "[2019] NZSC 61", "key": "sc61"}])
        if "from pub.links" in sql:
            want = set(params[0])
            return Cur([{"r": r, "n": 2} for r in self.links if r in want])
        raise AssertionError(f"unexpected query: {sql}")


def text(x: Inspection) -> str:
    return " ".join([x.title, x.when, x.why] + [f"{t} {h}" for t, h in x.links]
                    + [f"{h} " + " ".join(f"{l.text} {l.note} {l.ref} {l.href}" for l in ls) for h, ls in x.sections])


def sections(x: Inspection) -> dict:
    return {h: ls for h, ls in x.sections}


def test_a_judgment_shows_its_contents_by_role_not_its_dossier(monkeypatch):
    monkeypatch.setattr(courts, "_documents", lambda conn, shas: {})
    x = courts.inspect(Conn(links=[f"courts:{SHA}/person/2"]), "court_judgments:j1")
    s = sections(x)
    assert x.title.startswith("Acme Limited v") and "30 November 2026" in x.when and "[2026] NZHC 1" in x.when
    assert [l.text for l in s["What it decided"]][:2] == ["The court dismissed the appeal.", "appeal dismissed"]
    assert [l.text for l in s["Named in the judgment: judges"]] == ["Example J"]
    counsel = s["Named in the judgment: counsel"][0]
    assert counsel.text == "Cara Counsel" and "(for the appellant)" in counsel.note and "2 confirmed links" in counsel.note
    assert counsel.ref == f"court_people:{SHA}/person/2"
    assert "Not extracted yet" in s and "quotes" in s["Not extracted yet"][0].text
    assert [l.text for l in s["The case page"]][:2] == ["Acme v Beta", "Dismissed"]
    assert x.links[0] == ("judgment (the publisher's copy)", "https://courts.example/j1.pdf")
    assert list(s).index("What it decided") < list(s).index("Named in the judgment: judges")
    assert "How it was read" not in s


def test_a_withheld_name_is_suppressed_and_opens_nothing(monkeypatch):
    monkeypatch.setattr(courts, "_documents", lambda conn, shas: {})
    s = sections(courts.inspect(Conn(), "court_judgments:j1"))
    witness = s["Named in the judgment: witnesses"][0]
    assert witness.text == courts.SUPPRESSED_NAME and witness.ref == ""
    respondent = s["Parties as captioned"][1]
    assert respondent.text == courts.SUPPRESSED_NAME and respondent.ref == ""


def test_a_judgment_withholding_names_shows_no_summary_and_no_source(monkeypatch):
    monkeypatch.setattr(courts, "_documents", lambda conn, shas: {})
    x = courts.inspect(Conn(j=judgment(names_withheld=True), doc={**DOC, "summary": f"About {SECRET}."}), "court_judgments:j1")
    assert SECRET not in text(x)
    assert "summary not shown" in text(x)
    assert x.links[0] == (courts.NO_SOURCE_WITHHELD, "")


def test_an_unknown_key_says_so_and_an_unread_document_says_not_read(monkeypatch):
    monkeypatch.setattr(courts, "_documents", lambda conn, shas: {})
    assert "no judgment with this key" in courts.inspect(Conn(), "court_judgments:nope").why
    s = sections(courts.inspect(Conn(people=[]), "court_judgments:j1"))
    assert "not read yet" in s["Named in the judgment"][0].text


def test_what_the_judgment_cites_and_states_shows_money_first_and_opens_a_cited_judgment_held(monkeypatch):
    monkeypatch.setattr(courts, "_documents", lambda conn, shas: {})
    s = sections(courts.inspect(Conn(), "court_judgments:j1"))
    money = [(l.text, l.note) for l in s["Amounts"]]
    assert money[0] == ("$20,000", "ordered or awarded · damages · p. 9") and money[1][0] == "$4,500"
    assert money[2] == ("$100", "sense not stated · p. 3")
    acts = [(l.text, l.note) for l in s["Acts and sections"]]
    assert acts[0] == ("Holidays Act 2003", "s 4 · 4 mentions")
    assert acts[1] == ("sections, the Act not named in the sentence", "s 9")
    cases = {l.text: (l.note, l.ref) for l in s["Cases cited"]}
    assert "[2026] NZHC 1" not in cases, "the judgment's own citation is left out"
    assert cases["[2019] NZSC 61"] == ("3 times", "court_judgments:sc61")
    assert cases["[2001] NZCA 9"] == ("not held", "")
    assert [l.text for l in s["Law reports cited"]] == ["[2005] 3 NZLR 721"]
    assert s["Dates stated"][0].text == "2 dates, 2025-05-09 to 2026-03-01"


#: the judges by full name (registers/courts/judges.py; Arthur, 5 December 2026)
JUDGE = {"key": "j0123456789a", "name": "Anna Maree Example", "benches": ["senior"], "since": [dt.date(2012, 3, 1)],
         "notices": ["g1"], "mentions": 2}
JUDGMENTS_OF_JUDGE = [
    {"key": "k1", "citation": "[2020] NZHC 1", "judgment_date": dt.date(2020, 1, 1), "court": "NZHC", "court_name": None,
     "heading": "", "names_withheld": False, "judges": ["Example J"], "printed": "Example J"},
    {"key": "k2", "citation": "[2024] NZHC 2", "judgment_date": dt.date(2024, 1, 1), "court": "NZHC", "court_name": None,
     "heading": "", "names_withheld": False, "judges": ["Other J"], "printed": "EXAMPLE J"},
]


def test_a_joined_judge_is_shown_by_full_name_and_opens_the_judge():
    m = [{"document": SHA, "person": f"{SHA}/person/1", "printed": "Example J", "judge": JUDGE["key"],
          "judge_name": JUDGE["name"], "outcome": "joined", "candidates": [JUDGE["key"]]}]
    x = courts.inspect(Conn(mentions=m), "court_judgments:j1")
    judges = sections(x)["Named in the judgment: judges"]
    assert judges[0].text == "Anna Maree Example" and judges[0].ref == f"court_judges:{JUDGE['key']}"
    assert "printed as Example J" in judges[0].note


def test_an_ambiguous_judge_stays_as_printed_and_says_why():
    m = [{"document": SHA, "person": f"{SHA}/person/1", "printed": "Example J", "judge": None, "judge_name": None,
          "outcome": "ambiguous", "candidates": ["a", "b"]}]
    judges = sections(courts.inspect(Conn(mentions=m), "court_judgments:j1"))["Named in the judgment: judges"]
    assert judges[0].text == "Example J" and "2 judges of this name fit; not joined" in judges[0].note


def test_a_judge_opens_to_the_judgments_newest_first_and_the_notices():
    x = courts.inspect(Conn(), f"court_judges:{JUDGE['key']}")
    assert x.title == "Anna Maree Example" and x.when == "sat on 1 judgments held · cited or mentioned in 1"
    got = sections(x)
    assert [l.ref for l in got["Judgments the judge sat on"]] == ["court_judgments:k1"], "the caption's judges name them"
    assert [l.ref for l in got["Judgments that cite or mention the judge"]] == ["court_judgments:k2"]
    assert got["The judge"][0].ref == f"court_judges:{JUDGE['key']}", "the judge is watchable"
    assert all(l.watch == ("none",) for l in got["Judgments the judge sat on"]), "a judgment line is no watch"
    assert got["The Gazette's notices"][0].ref == "gazette_appointments:g1"
    assert "no judge" in courts.inspect(Conn(), "court_judges:nope").why
