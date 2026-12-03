"""Ruling 196 (Arthur, 3 December 2026): `office-holder-on-the-date@1`. A dated row that is a minister's office is held by
the one minister whose own diary release for the row's month lists the portfolio by its own name; "Associate Health" is
never "Health"; several ministers listing it, another source naming another holder, or a month with no release leave the
row unresolved and counted (the conflict watch); an undated row is untouched. Fast tests on the rule and the readings;
one slow test of the build step, check item 14 and measurement 15 on the real engine (a sample-database schema, rolled
back)."""
import datetime as dt
import os

import pytest

import links
from links import build, rows, rules

D = dt.date


def _rel(ref, months=1):
    return {"ref": ref, "key": ref.split(":", 1)[1], "file_name": ref.split(":", 1)[1], "document": "sha-" + ref[-2:],
            "month": None, "months": months, "first_on": None, "last_on": None}


def _listed(*entries):
    """{(portfolio, month): {minister: [release]}} the way the build reads it, from (minister, portfolios as printed,
    month, release ref)."""
    out: dict = {}
    for minister, printed, month, ref in entries:
        for p in {rules.release_portfolio(x) for x in printed} - {None}:
            out.setdefault((p, month), {}).setdefault(minister, []).append(_rel(ref))
    return out


ROW = {"ref": "courts:j1/party/2", "name": "THE MINISTER OF HEALTH", "day": D(2024, 3, 18)}
WINDOW = ("2017-10", "2026-08")


def _judge(row=ROW, listed=None, months=frozenset({"2024-03"}), others=()):
    return rules.office_holder(row, listed or {}, set(months), WINDOW, list(others))


# ── the readings ─────────────────────────────────────────────────────────

@pytest.mark.parametrize("office, portfolio", [
    ("THE MINISTER OF HEALTH", "health"), ("Minister for Courts and Tribunals", "courts and tribunals"),
    ("Prime Minister", "prime minister"), ("The Prime Minister", "prime minister"),
    ("Minister of Finance (New Zealand)", "finance"), ("Minister for Arts, Culture & Heritage", "arts culture and heritage"),
    ("Associate Minister of Health", None), ("Deputy Prime Minister", None), ("Attorney-General", None)])
def test_an_office_reads_as_its_portfolio_and_an_associate_or_deputy_as_none(office, portfolio):
    assert rules.portfolio_of(office) == portfolio


@pytest.mark.parametrize("printed, portfolio", [
    ("Health", "health"), ("Associate Health", None), ("Associate. Social Development", None), ("Withheld under OIA", None),
    ("All", None), ("Ministerial", None), ("PM", "prime minister"), ("Prime Minister", "prime minister"),
    ("Arts, Culture and Heritage", "arts culture and heritage")])
def test_a_diary_lists_a_portfolio_by_its_own_name_only(printed, portfolio):
    assert rules.release_portfolio(printed) == portfolio


@pytest.mark.parametrize("a, b", [
    ("Hon Dr Ayesha Verrall", "The Honourable Dr Ayesha Jennifer Verrall"),
    ("Rt Hon Chris Hipkins", "The Right Honourable Christopher John Hipkins"),
    ("Hon Damien O'Connor", "The Honourable Damien Peter O’Connor"),
    ("Hon Judith Collins KC", "The Honourable Judith Anne Collins")])
def test_one_minister_as_the_diaries_the_questions_and_the_gazette_print_her(a, b):
    assert rules.family_of(a) == rules.family_of(b) is not None


def test_a_gazette_appointment_names_each_office_it_gives():
    got = build.gazette_offices("the Offices of Deputy Prime Minister, Minister of Finance, Minister for Infrastructure, and "
                                "Minister for Arts, Culture and Heritage")
    assert [rules.portfolio_of(o) for o in got] == [None, "finance", "infrastructure", "arts culture and heritage"]
    assert build.gazette_offices("the Offices of Prime Minister and Minister for National Security and Intelligence") == \
        ["Prime Minister", "Minister for National Security and Intelligence"]


def test_the_readings_on_a_day_are_the_nearest_questions_in_the_month_and_the_last_appointment_within_a_term():
    wq = {("health", "2024-03"): {D(2024, 3, 4): {"Hon A": "q1"}, D(2024, 3, 19): {"Hon Dr Shane Reti": "q2"}}}
    gz = {"health": [(D(2020, 11, 6), "The Honourable Andrew James Little", "g0"),
                     (D(2023, 11, 27), "The Honourable Dr Shane Reti", "g1")]}
    got = {r["source"]: r for r in build.readings_on("health", D(2024, 3, 18), wq, gz)}
    assert got["parliament_written_questions"]["holders"] == ["Hon Dr Shane Reti"]
    assert got["gazette_appointments"]["holders"] == ["The Honourable Dr Shane Reti"]
    # an appointment older than a term is no reading of the day
    assert build.readings_on("health", D(2024, 3, 18), {}, {"health": gz["health"][:1]}) == []


# ── the rule ─────────────────────────────────────────────────────────────

def test_one_holder_resolves_to_the_holders_release_with_the_document_and_month():
    listed = _listed(("Hon Dr Shane Reti", ["Health", "Pacific Peoples"], "2024-03", "ministers_diaries:reti-2024-03.pdf"))
    got, p, holders, link, against = _judge(listed=listed)
    assert (got, p, holders, against) == (rules.HOLDER_ONE, "health", ["Hon Dr Shane Reti"], [])
    other, j = link
    assert other == "ministers_diaries:reti-2024-03.pdf"
    assert (j["rule"], j["grade"], j["reason"]) == (rules.RULE_OFFICE_HOLDER, "confirmed", None)
    assert j["evidence"]["release"]["file_name"] == "reti-2024-03.pdf" and j["evidence"]["month"] == "2024-03"
    assert j["evidence"]["holder"] == "Hon Dr Shane Reti" and j["evidence"]["office"] == "THE MINISTER OF HEALTH"


def test_associate_health_never_counts_as_health():
    listed = _listed(("Hon Dr Shane Reti", ["Health"], "2024-03", "ministers_diaries:reti.pdf"),
                     ("Hon Casey Costello", ["Associate Health", "Customs"], "2024-03", "ministers_diaries:costello.pdf"),
                     ("Hon Matt Doocey", ["Associate Health"], "2024-03", "ministers_diaries:doocey.pdf"))
    got, _, holders, link, _ = _judge(listed=listed)
    assert got == rules.HOLDER_ONE and holders == ["Hon Dr Shane Reti"] and link[0] == "ministers_diaries:reti.pdf"
    # an associate alone is no holder: the portfolio is not listed by its own name
    only = _listed(("Hon Casey Costello", ["Associate Health"], "2024-03", "ministers_diaries:costello.pdf"))
    got, _, holders, link, _ = _judge(listed=only)
    assert (got, holders, link) == (rules.HOLDER_NOT_LISTED, [], None)
    assert _judge(row=dict(ROW, name="Associate Minister of Health"), listed=only)[0] == rules.HOLDER_NOT_PORTFOLIO


def test_several_ministers_listing_the_portfolio_leave_the_row_unresolved_and_counted():
    listed = _listed(("Hon Dr Ayesha Verrall", ["Health"], "2023-11", "ministers_diaries:v.pdf"),
                     ("Hon Dr Shane Reti", ["Health"], "2023-11", "ministers_diaries:r.pdf"))
    got, _, holders, link, _ = _judge(row=dict(ROW, day=D(2023, 11, 20)), listed=listed, months={"2023-11"})
    assert (got, holders, link) == (rules.HOLDER_SEVERAL, ["Hon Dr Ayesha Verrall", "Hon Dr Shane Reti"], None)
    assert got in rules.HOLDER_CONFLICTS


def test_another_source_naming_another_holder_is_a_conflict_and_the_row_is_not_resolved():
    listed = _listed(("Hon Aupito William Sio", ["Health", "Pacific Peoples"], "2024-03", "ministers_diaries:sio.pdf"))
    wq = {"source": "parliament_written_questions", "holders": ["Hon Andrew Little"], "families": {"little"}, "evidence": {}}
    got, _, holders, link, against = _judge(listed=listed, others=[wq])
    assert (got, link, against) == (rules.HOLDER_OTHER_SOURCE, None, [wq]) and got in rules.HOLDER_CONFLICTS
    # a source that agrees changes nothing, and is named in the evidence
    agrees = dict(wq, holders=["Hon Aupito William Sio"], families={"sio"})
    got, _, _, link, against = _judge(listed=listed, others=[agrees])
    assert got == rules.HOLDER_ONE and against == [] and link[1]["evidence"]["other_sources_agreeing"] == ["parliament_written_questions"]


def test_a_month_with_no_release_is_counted_and_a_month_outside_the_diaries_is_not_a_conflict():
    listed = _listed(("Hon Dr Shane Reti", ["Health"], "2024-03", "ministers_diaries:r.pdf"))
    assert _judge(row=dict(ROW, day=D(2024, 5, 2)), listed=listed, months={"2024-03"})[0] == rules.HOLDER_NO_RELEASE
    got = _judge(row=dict(ROW, day=D(2007, 5, 17)), listed=listed)[0]
    assert got == rules.HOLDER_OUTSIDE and got not in rules.HOLDER_CONFLICTS


def test_an_undated_row_is_untouched():
    listed = _listed(("Hon Dr Shane Reti", ["Health"], "2024-03", "ministers_diaries:r.pdf"))
    assert _judge(row=dict(ROW, day=None), listed=listed) == (rules.HOLDER_UNDATED, None, [], None, [])


# ── the build, check item 14 and measurement 15 on the real engine ───────

class _NoCommit:
    def __init__(self, conn):
        self.conn = conn

    def commit(self):
        pass

    def __getattr__(self, name):
        return getattr(self.conn, name)


def _insert(conn, s, register, view, key, name, day):
    rec = rows.row_record(register, view, (key, name, None, day, None, None, None, "doc", False, None, None, None))
    conn.execute(f"INSERT INTO {s}.rows (ref, register, view, key, kind, name_filed, given, middle, family, name_key, fl_key, full_key, "
                 f"has_middle, entity_ref, started_on, ended_on, election, electorate, politician, document, part_of, suppressed) "
                 f"VALUES ({', '.join(['%s'] * 22)})", rec)
    return rec[0]


@pytest.mark.slow
def test_the_build_resolves_one_holder_watches_the_conflicts_and_check_fourteen_goes_red_on_a_planted_fault():
    import support.db as db
    from links import check, measure
    if not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no credential file on this box")
    s = "scratch_links_office_holder_test"
    diaries = [("reti-2024-03.pdf", "Hon Dr Shane Reti", ["Health"], "2024-03-01", "2024-03-31"),
               ("costello-2024-03.pdf", "Hon Casey Costello", ["Associate Health"], "2024-03-01", "2024-03-31"),
               ("willis-2024-03.pdf", "Hon Nicola Willis", ["Finance"], "2024-03-01", "2024-03-31"),
               ("verrall-2023-11.pdf", "Hon Dr Ayesha Verrall", ["Health"], "2023-11-01", "2023-11-26"),
               ("reti-2023-11.pdf", "Hon Dr Shane Reti", ["Health"], "2023-11-27", "2023-11-30"),
               ("brown-2024-03.pdf", "Hon Simeon Brown", ["Police"], "2024-03-01", "2024-03-31")]
    offices = [("j1/party/2", "THE MINISTER OF HEALTH", D(2024, 3, 18)),          # one holder: Reti
               ("j2/party/2", "MINISTER OF HEALTH", D(2023, 11, 20)),             # two list Health in the month
               ("j3/party/2", "MINISTER OF FINANCE", D(2024, 3, 5)),              # the questions name another
               ("j4/party/2", "MINISTER OF HEALTH", None),                        # undated: untouched
               ("j5/party/2", "Associate Minister of Health", D(2024, 3, 18))]   # an associate's office: no portfolio
    readings = ({("finance", "2024-03"): {D(2024, 3, 5): {"Hon Grant Robertson": "q9"}}}, {})
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as raw:
        conn = _NoCommit(raw)
        try:
            conn.execute(f"CREATE SCHEMA {s}")
            conn.execute(links.ddl(s))
            conn.execute("CREATE TEMP TABLE diaries_196 (key text, minister text, portfolios text[], first_on date, last_on date, "
                         "file_name text, document text, month text, months integer)")
            for key, minister, ports, f, t in diaries:
                conn.execute("INSERT INTO diaries_196 VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 1)",
                             (key, minister, ports, f, t, key, "sha-" + key, f[:7]))
                _insert(conn, s, "ministers_diaries", "minister_diary_releases", key, minister, D.fromisoformat(t))
            refs = {key: _insert(conn, s, "courts", "court_judgment_parties", key, name, day) for key, name, day in offices}
            kinds = dict(conn.execute(f"SELECT key, kind FROM {s}.rows WHERE view = 'court_judgment_parties'").fetchall())
            assert set(kinds.values()) == {"office"}, kinds
            got = build.office_holder_links(conn, s, readings=readings, diaries="diaries_196")
            assert got["links"] == 1 and got["office_rows_undated"] == 1
            assert got["rows"] == {rules.HOLDER_ONE: 1, rules.HOLDER_SEVERAL: 1, rules.HOLDER_OTHER_SOURCE: 1,
                                   rules.HOLDER_NOT_PORTFOLIO: 1}, got["rows"]
            stored = conn.execute(f"SELECT row_a, row_b, grade, evidence->>'holder', evidence->'release'->>'document' FROM {s}.links").fetchall()
            assert stored == [(refs["j1/party/2"], "ministers_diaries:reti-2024-03.pdf", "confirmed", "Hon Dr Shane Reti", "sha-reti-2024-03.pdf")]
            watch = {r[0]: r[1:] for r in conn.execute(f"SELECT ref, conflict, diary_holders, other_source, other_holders FROM {s}.holder_conflicts").fetchall()}
            assert watch == {refs["j2/party/2"]: (rules.HOLDER_SEVERAL, ["Hon Dr Ayesha Verrall", "Hon Dr Shane Reti"], None, None),
                             refs["j3/party/2"]: (rules.HOLDER_OTHER_SOURCE, ["Hon Nicola Willis"], "parliament_written_questions",
                                                  ["Hon Grant Robertson"])}
            # the undated row and the conflicting rows carry no link of the rule
            linked = {r for a, b in conn.execute(f"SELECT row_a, row_b FROM {s}.links").fetchall() for r in (a, b)}
            assert not linked & {refs["j2/party/2"], refs["j3/party/2"], refs["j4/party/2"], refs["j5/party/2"]}
            c = check.check_ruling_196(conn, s)
            assert c[0]["ok"] and c[0]["links"] == 1, c
            assert c[1]["measurement"] and c[1]["ok"] and c[1]["conflict_rows"] == {
                rules.HOLDER_OTHER_SOURCE + " (parliament_written_questions)": 1, rules.HOLDER_SEVERAL: 1}, c
            m = measure.m15_ruling_196(conn, s)
            assert m["resolved"] == 1 and m["rows_in_conflict"] == 2
            assert m["conflicts"] == {rules.HOLDER_SEVERAL: 1, rules.HOLDER_OTHER_SOURCE: {"parliament_written_questions": 1}}
            assert m["samples"][0]["holder"] == "Hon Dr Shane Reti" and m["samples"][0]["date"] == "2024-03-18"
            # planted: a row in conflict resolved anyway
            conn.execute(f"INSERT INTO {s}.links (row_a, row_b, rule, evidence, grade) VALUES (%s, %s, %s, '{{}}', 'confirmed')",
                         (*links.pair(refs["j3/party/2"], "ministers_diaries:willis-2024-03.pdf"), rules.RULE_OFFICE_HOLDER))
            r = check.check_ruling_196(conn, s)[0]
            assert (r["rows_resolved_in_conflict"], r["ok"]) == (1, False)
        finally:
            raw.rollback()
