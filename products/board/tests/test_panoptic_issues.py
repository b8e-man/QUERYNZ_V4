"""Panoptic's issues: gathered from the lights, five acted on a day, a paused host left for Arthur (9 December 2026)."""
import datetime as dt

from products.board.panoptic import issues as I

TODAY = dt.date(2026, 12, 9)
REGS = {"companies": "Companies", "gazette": "Gazette notices", "building_practitioners": "Building practitioners",
        "councillor_interests": "Councillors"}
LIGHTS = {"lights": [
    {"register": "companies", "light": "red", "reasons": [
        "the fetch gate holds api.business.govt.nz since 9 Dec 10:06: 3 transport failures in a row, the last TimeoutError",
        "qv4-companies-history's last run failed at 9 Dec 18:05"]},
    {"register": "gazette", "light": "orange", "reasons": ["208,535 of 212,464 notices by the Gazette's own numbering"]},
    {"register": "building_practitioners", "light": "red", "reasons": [
        "the provider's copy of estate-building_practitioners has had nothing new since 1 Dec 23:13"]},
    {"register": "councillor_interests", "light": "red", "reasons": [
        "qv4-councillor-interests-load has not run since the job before it finished at 8 Dec 13:04"]},
    {"register": "elsewhere", "light": "red", "reasons": ["not read by Panoptic"]}]}


def test_each_cause_finds_its_remedy():
    got = {(i["register"], i["remedy"], i["target"]) for i in I.gather(LIGHTS, REGS, TODAY)}
    assert ("companies", "retries", "api.business.govt.nz") in got        # tried again by itself (10 December 2026)
    assert ("companies", "rerun", "qv4-companies-history") in got
    assert ("councillor_interests", "rerun", "qv4-councillor-interests-load") in got
    assert ("building_practitioners", "provider", "") in got and ("gazette", "provider", "") in got
    assert not any(r == "elsewhere" for r, _, _ in got)


def test_five_a_day_never_a_persons_and_never_a_rerun_behind_a_paused_host():
    iss = I.gather(LIGHTS, REGS, TODAY, (("Overseas registers", "not seen"), ("MPI", "the provider is gathering")))
    chosen = I.choose(iss, set())
    assert len(chosen) <= I.DAILY and all(i["remedy"] in ("provider", "rerun") for i in chosen)
    assert not any(i["target"] == "qv4-companies-history" for i in chosen)       # its host is paused: it retries first
    assert not any(i["label"] == "Overseas registers" for i in chosen)           # listed only
    assert chosen[0]["register"] == "building_practitioners"                     # red and longest behind
    rested = {i["issue_id"] for i in chosen}
    assert not set(i["issue_id"] for i in I.choose(iss, rested)) & rested


def test_a_provider_ask_names_no_future_date():
    i = [x for x in I.gather(LIGHTS, REGS, TODAY) if x["register"] == "building_practitioners"][0]
    body = str(I.ask_body(i, TODAY))
    import re
    dates = [dt.date.fromisoformat(d) for d in re.findall(r"\d{4}-\d{2}-\d{2}", body)]
    assert dates and all(d <= TODAY for d in dates)


def test_the_tab_puts_what_needs_arthur_first_one_item_a_host():
    seen = I.gather(LIGHTS, {**REGS, "societies": "Societies"},
                    TODAY) + I.gather({"lights": [{"register": "societies", "light": "red", "reasons": [
                        "the fetch gate holds api.business.govt.nz since 9 Dec 10:06: 3 transport failures"]}]},
                                      {"societies": "Societies"}, TODAY)
    held = {"api.business.govt.nz": {"host": "api.business.govt.nz", "state": "held", "at": "2026-12-09T10:06:59+13:00",
                                     "why": "3 transport failures in a row, the last TimeoutError", "kind": "transport"}}
    tos = [{"host": "api.business.govt.nz", "why": "TimeoutError: The read operation timed out", "in_row": n,
            "seconds": 30.0, "at": "2026-12-09T10:0%d:00+13:00" % n} for n in (1, 2, 3)]
    h = I.page_body(seen, [], TODAY, held=held, timeouts=tos)
    # 10 December 2026: paused hosts at the top, tried again by itself, the week's timeouts logged; nothing for Arthur
    assert h.index("Paused after timeouts") < h.index("Needs you") < h.index("Every open issue")
    assert "support.fetchgate clear" not in h and "Companies; Societies" in h and "10 Dec 10:06" in h
    assert "<td>3</td>" in h and "30 s" in h and "10:00 (3)" in h


def test_the_report_no_longer_lists_registers_behind():
    from products.board.panoptic import summary as S
    from products.board.tests.test_panoptic_summary import report

    class T:
        reads = ()
    assert "Registers whose copy is behind" not in S.html(report(), "legal", T(), {"companies": ("red", "x")}, {})


def test_the_reports_gaps_are_ranked_by_how_many_companies_each_met():
    # the Deep Search plan, step 0 (Arthur, 10 December 2026)
    import datetime as dt
    from products.board.panoptic import issues as I
    at = dt.datetime(2026, 12, 10, 14, 5)
    gaps = [{"rule": "repeat-insolvency", "status": "blocked", "subjects": 12, "times": 15, "last": at,
             "said": "the past officers are not held"},
            {"rule": "walk-coverage", "status": "fired", "subjects": 3, "times": 3, "last": at,
             "said": "the walk left 157 past this report's limit"}]
    h = I.gaps_part(gaps)
    assert "What reports could not check" in h and h.index(">12<") < h.index(">3<")
    assert "could not run" in h and "reach" in h and "10 Dec 14:05" in h
    assert "No report has met a gap" in I.gaps_part([])
    body = I.page_body([], [], dt.date(2026, 12, 10), gaps)
    assert body.index("Needs you") < body.index("What reports could not check") < body.index("Acted on today")
