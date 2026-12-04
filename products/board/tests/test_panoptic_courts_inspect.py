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


class Cur:
    def __init__(self, rows):
        self.rows = rows
        self.description = [(c,) for c in (list(rows[0]) if rows else ["x"])]

    def __iter__(self):
        return iter([tuple(r.values()) for r in self.rows])


class Conn:
    def __init__(self, j=None, doc=DOC, people=PEOPLE, links=()):
        self.j, self.doc, self.people, self.links = j or judgment(), doc, people, list(links)

    def execute(self, sql, params=()):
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
    assert list(s).index("What it decided") < list(s).index("Named in the judgment: judges") < list(s).index("How it was read")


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
