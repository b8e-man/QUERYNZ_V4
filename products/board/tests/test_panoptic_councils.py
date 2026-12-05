"""Panoptic's councils domain (products/board/panoptic/councils.py) on a fake connection: invented councils and members,
no real names. The fake answers each query from fixture rows, applying the window and the filters the domain passes."""
import datetime as dt
import re

from products.board.panoptic import councils as C, domain

D1, D2, OLD, LATER = dt.date(2026, 11, 20), dt.date(2026, 11, 25), dt.date(2026, 10, 1), dt.date(2026, 12, 8)
SINCE, UNTIL = dt.date(2026, 11, 18), dt.date(2026, 11, 25)

MEETINGS = [
    dict(key="m1", council="Avon District Council", body="Council", meeting_date=D2, kind="meeting", minutes_held="landed",
         minutes_sha256="c" * 64, minutes_url="", listing_url="https://avon.example/", document="d" * 64),
    dict(key="m2", council="Brook City Council", body="Finance Committee", meeting_date=D1, kind="meeting",
         minutes_held="landed", minutes_sha256="e" * 64, minutes_url="", listing_url="", document=""),
    dict(key="m3", council="Avon District Council", body="Planning Workshop", meeting_date=D1, kind="workshop",
         minutes_held="no minutes listed", minutes_sha256="", minutes_url="", listing_url="https://avon.example/",
         document="f" * 64),
    dict(key="m4", council="Brook City Council", body="Council", meeting_date=OLD, kind="meeting", minutes_held="landed",
         minutes_sha256="1" * 64, minutes_url="", listing_url="", document=""),
    dict(key="m5", council="Brook City Council", body="Hearing Panel", meeting_date=LATER, kind="hearing",
         minutes_held="no minutes listed", minutes_sha256="", minutes_url="", listing_url="", document=""),
    dict(key="m6", council="Brook City Council", body="Bare Listing", meeting_date=D1, kind="meeting",
         minutes_held="no minutes listed", minutes_sha256="", minutes_url="", listing_url="https://brook.example/",
         document="9" * 64),
]
DOCUMENTS = [   # m3 has an agenda and an attachment, listed not held; m6 has nothing: it is not a story
    dict(meeting_key="m3", kind="agenda", format="pdf", file="PW_20261120_AGN.PDF", url="https://avon.example/PW_AGN.PDF",
         sha256=None),
    dict(meeting_key="m3", kind="agenda attachments", format="pdf", file="PW_20261120_ATT.PDF",
         url="https://avon.example/PW_ATT.PDF", sha256=None),
    dict(meeting_key="m1", kind="agenda", format="pdf", file="CO_20261127_AGN.PDF", url="https://avon.example/CO_AGN.PDF",
         sha256="a" * 64),    # m1's minutes are held: it is a Minutes story only
]
ATTENDANCE = [
    dict(key="h1/a1", meeting_key="m1", seq=1, name="Mayor Ash", role="Mayor", attendance="present"),
    dict(key="h1/a2", meeting_key="m1", seq=2, name="Councillor Birch", role="Councillor", attendance="present"),
    dict(key="h1/a3", meeting_key="m1", seq=3, name="Councillor Cedar", role="Councillor", attendance="apology"),
    dict(key="h1/a4", meeting_key="m1", seq=4, name="Staff Officer Dune", role="Officer", attendance="in attendance"),
    dict(key="h2/a1", meeting_key="m2", seq=1, name="Councillor Elm", role="Chair", attendance="present"),
]
DECLARATIONS = [
    dict(key="h1/d1", meeting_key="m1", seq=1, member="Councillor Birch", item="8.4", part="open",
         text="Councillor Birch declared an interest in item 8.4 as a trustee of the Avon Trust.", text_names_address=False),
    dict(key="h1/d2", meeting_key="m1", seq=2, member="Mayor Ash", item="9", part="open",
         text="Mayor Ash declared an interest; she lives at 2 Example Road.", text_names_address=True),
    dict(key="h1/d3", meeting_key="m1", seq=3, member="Councillor Hidden", item="12", part="public excluded",
         text="Excluded.", text_names_address=False),
]
RESOLUTIONS = [
    dict(meeting_key="m1", seq=1, item_title="Annual Plan", outcome="CARRIED"),
    dict(meeting_key="m1", seq=2, item_title="Heritage Review", outcome="LOST"),
    dict(meeting_key="m2", seq=1, item_title="Rates Review", outcome="CARRIED"),
]
LINKS = [dict(row_a="companies:x1", row_b="council_minutes:h1/a2", grade="confirmed"),
         dict(row_a="companies:x2", row_b="council_minutes:h1/a2", grade="confirmed"),
         dict(row_a="council_minutes:h1/a1", row_b="council_minutes:h1/d2", grade="confirmed"),
         dict(row_a="companies:x3", row_b="council_minutes:h2/a1", grade="near")]


class Cur:
    def __init__(self, rows, cols):
        self.description = [(c,) for c in cols]
        self._rows = [tuple(r.get(c) for c in cols) for r in rows]

    def __iter__(self):
        return iter(self._rows)


def cols_of(sql):
    return [c.split(" as ")[-1].strip() for c in re.match(r"select (?:distinct )?(.*?) from ", sql, re.S).group(1).split(", ")]


class Fake:
    def __init__(self):
        self.sql = []

    def execute(self, sql, params=()):
        self.sql.append(sql)
        if "from pub.council_meetings where meeting_date between" in sql:
            rest = list(params[2:-1])
            rows = [m for m in MEETINGS if params[0] <= m["meeting_date"] <= params[1]]
            for col in re.findall(r"and (council|kind) (?:=|ilike) %s", sql):
                v = rest.pop(0)
                rows = [m for m in rows if (v.strip("%").lower() in m[col].lower() if "%" in v else m[col] == v)]
            if "and minutes_held = 'landed'" in sql:
                rows = [m for m in rows if m["minutes_held"] == "landed"]
            if "and minutes_held is distinct from 'landed'" in sql:
                rows = [m for m in rows if m["minutes_held"] != "landed"]
            if "'copied_from', 'infocouncil') = %s" in sql:
                rows = [m for m in rows if (m.get("copied_from") or "infocouncil") == params[-2]]
            return Cur(rows, cols_of(sql))
        if "from pub.council_meeting_documents" in sql:
            return Cur([d for d in DOCUMENTS if d["meeting_key"] in params[0]], cols_of(sql))
        if "from pub.council_meeting_attendance" in sql:
            return Cur([a for a in ATTENDANCE if a["meeting_key"] in params[0]], cols_of(sql))
        if "from pub.council_meeting_declarations" in sql:
            return Cur([d for d in DECLARATIONS if d["meeting_key"] in params[0] and d["part"] != "public excluded"],
                       cols_of(sql))
        if "from pub.council_resolutions where meeting_key" in sql:
            out = {}
            for r in RESOLUTIONS:
                if r["meeting_key"] in params[0]:
                    o = out.setdefault(r["meeting_key"], {"meeting_key": r["meeting_key"], "n": 0, "lost": 0, "items": []})
                    o["n"] += 1
                    o["lost"] += r["outcome"].lower().startswith("lost")
                    o["items"].append(r["item_title"])
            return Cur(list(out.values()), ["meeting_key", "n", "lost", "items"])
        if sql.startswith("select ref"):
            refs, own = set(params[0]), params[1]
            n = {}
            for l in LINKS:
                if l["grade"] != "confirmed":
                    continue
                for me, other in ((l["row_a"], l["row_b"]), (l["row_b"], l["row_a"])):
                    if me in refs and other.split(":")[0] != own:
                        n[me] = n.get(me, 0) + 1
            return Cur([{"ref": k, "n": v} for k, v in n.items()], ["ref", "n"])
        if "select distinct council" in sql:
            return Cur([{"council": c} for c in sorted({m["council"] for m in MEETINGS})], ["council"])
        if "select distinct kind" in sql:
            return Cur([{"kind": c} for c in sorted({m["kind"] for m in MEETINGS})], ["kind"])
        if "as meeting" in sql:
            return Cur([{"meeting": D2, "minutes": D2}], ["meeting", "minutes"])
        raise AssertionError(sql)


def run(f=None, since=SINCE, until=UNTIL, limit=domain.LIMIT, conn=None):
    return C.stories(conn or Fake(), since, until, f or {}, limit)


def test_contract():
    assert isinstance(C.DOMAIN, domain.Domain) and C.DOMAIN.key == "councils"
    assert {x.key for x in C.DOMAIN.filters} == {"council", "paper", "kind", "source"}
    assert "meeting_date" in C.DOMAIN.date_column and "25 November 2026" in C.DOMAIN.limits


def test_window_and_meeting_story():
    got = run()
    # m4, m5 outside; m6 has neither agenda nor minutes, so it is not a story
    assert [s.key for s in got] == ["council_minutes:m1", "council_minutes:m2", "council_minutes:m3"]
    m1 = got[0]
    assert m1.section == "Minutes" and m1.headline == "Avon District Council: Council"
    assert m1.source == "/doc/" + "c" * 64 and m1.source_label == "minutes PDF"
    first, second = m1.blurb.split("\n")
    assert first.startswith("Declared an interest: Councillor Birch (item 8.4), Mayor Ash (item 9)")
    assert "trustee of the Avon Trust" in first
    assert second == "2 resolutions, 1 lost; 2 present, 1 apology or absence."
    assert [n.text for n in m1.names] == ["Councillor Birch", "Mayor Ash", "Councillor Cedar"]   # no staff, no excluded part
    assert all(n.ref == "" for n in m1.names)
    assert m1.connections == 2                      # Birch's two company links; a link inside the minutes, a near one: never
    assert ("declarations", "1") in m1.tags


def test_no_address_and_no_excluded_declaration():
    text = " ".join(s.headline + " " + s.blurb + " " + " ".join(n.text for n in s.names) for s in run())
    assert "Example Road" not in text and "Hidden" not in text and "Excluded" not in text
    m1 = run()[0]
    # the flagged text is never printed, even when it is the first one
    blurb = C.blurb_of([DECLARATIONS[1]], 0, 0, [], "landed")
    assert "Example Road" not in blurb and C.NOT_SHOWN in blurb
    assert m1.connections >= 0


def test_meeting_without_minutes_and_without_declarations():
    got = {s.key: s for s in run()}
    m2, m3 = got["council_minutes:m2"], got["council_minutes:m3"]
    assert m2.headline == "Brook City Council: Finance Committee — Rates Review"
    assert m2.blurb == "1 resolution; 1 present; no declaration of interest."
    assert m3.headline == "Avon District Council: Planning Workshop (workshop)"
    assert m3.section == "Agendas" and m2.section == "Minutes"
    assert m3.blurb == "Agenda published with 1 attachment; minutes not yet listed."
    assert m3.source == "https://avon.example/PW_AGN.PDF" and m3.source_label == "agenda (the council's site)"
    assert ("paper", "agenda") in m3.tags and ("paper", "minutes") in m2.tags


def test_filters():
    assert [s.key for s in run({"council": "Brook City Council"})] == ["council_minutes:m2"]
    assert [s.key for s in run({"kind": "workshop"})] == ["council_minutes:m3"]
    assert [s.key for s in run({"place": "avon"})] == ["council_minutes:m1", "council_minutes:m3"]
    assert [s.key for s in run({"name": "elm"})] == ["council_minutes:m2"]
    assert [s.key for s in run({"q": "heritage"})] == ["council_minutes:m1"]
    assert run({"council": "Nowhere Council"}) == []
    assert [s.key for s in run({"paper": "agenda"})] == ["council_minutes:m3"]
    assert [s.key for s in run({"paper": "minutes"})] == ["council_minutes:m1", "council_minutes:m2"]


def test_empty_window_and_limit():
    conn = Fake()
    assert run(since=dt.date(2026, 12, 1), until=dt.date(2026, 12, 4), conn=conn) == []
    assert len(conn.sql) == 1                       # nothing read past the empty window
    assert C.newest(conn) == {"meeting": D2, "minutes": D2}
    assert len(run(limit=1)) == 1


def test_section_order():
    got = run()
    assert C.DOMAIN.sections == ("Agendas", "Minutes")
    assert C.DOMAIN.lead is False and C.DOMAIN.columns is True
    assert all(s.section in C.DOMAIN.sections for s in got)
    assert [s.on for s in got] == sorted((s.on for s in got), reverse=True)


def test_choices_and_parameters():
    conn = Fake()
    assert C.councils_choice(conn) == [("Avon District Council", "Avon District Council"),
                                       ("Brook City Council", "Brook City Council")]
    assert ("workshop", "workshop") in C.kinds_choice(conn)
    run({"council": "x'; drop table y; --", "q": "o'brien", "place": "a'b"}, conn=conn)
    assert not any("drop table" in s or "o'brien" in s or "a'b" in s for s in conn.sql)


def test_a_meeting_with_minutes_is_never_also_an_agenda():
    got = {s.key: s for s in run()}
    m1 = got["council_minutes:m1"]
    assert m1.section == "Minutes" and m1.source_label == "minutes PDF"
    assert sum(1 for s in run() if s.key == "council_minutes:m1") == 1


PROVIDED = dict(key="provider/fen-regional-council/2026-11-24/rivers-committee", council="Fen Regional Council",
                body="Rivers Committee", meeting_date=dt.date(2026, 11, 24), kind="meeting", minutes_held="landed",
                minutes_sha256="7" * 64, minutes_url="https://fen.example/rc.pdf", listing_url=None, document="8" * 64,
                copied_from="provider")


def test_a_council_only_the_provider_s_copy_names_is_shown_its_source_said(monkeypatch):
    import sys
    monkeypatch.setattr(sys.modules[__name__], "MEETINGS", MEETINGS + [PROVIDED])
    got = {s.key: s for s in run()}
    s = got[f"council_minutes:{PROVIDED['key']}"]
    assert s.section == "Minutes" and s.blurb == "Minutes held (the provider's copy); not yet read."
    assert s.source == "/doc/" + "7" * 64 and s.source_label == "minutes PDF (the provider's copy)"
    assert ("source", "provider") in s.tags and ("council", "Fen Regional Council") in s.tags
    only = run({"source": "provider"})
    assert [x.key for x in only] == [s.key], "the Copied from filter keeps the provider's meetings"
    assert s.key not in {x.key for x in run({"source": "infocouncil"})}, "a meeting with no column counts as the listing's"
    assert ("Fen Regional Council", "Fen Regional Council") in C.councils_choice(Fake())


def test_the_limits_line_no_longer_says_twenty_one_councils_are_all_there_is():
    assert "all 78" in C.LIMITS and "not read" in C.LIMITS
    assert [f.key for f in C.DOMAIN.filters][-1] == "source"
