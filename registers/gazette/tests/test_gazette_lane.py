"""The gazette lane's tests (step 4.1). The celebrant reader's rules are
tested on small texts shaped like the Registrar-General's (every name and
address invented); the filled sample is tested against the row contract,
the catch log, the private address table and the outside check. No model
is called."""
import datetime as dt
import json
import os

import pytest

from support import db, lane, rowcontract, sample
from registers.gazette import appointments as AP
from registers.gazette import bankruptcies as BK
from registers.gazette import celebrants as K
from registers.gazette import creditors as CR
from registers.gazette import dissolutions as DS
from registers.gazette import check, notices, read
from registers.gazette import liquidations as LQ
from registers.gazette import overseas as OV
from registers.gazette import possessions as PS
from registers.gazette import companyacts as CA
from registers.gazette import prohibitions as PR
from registers.gazette import receiverships as RC
from registers.gazette import register as RG
from registers.gazette import removals as RM
from registers.gazette import restorations as RS
from registers.gazette import windingup as WU

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
LANE = os.path.join(REPO, "registers", "gazette")
SIG = "Dated at Wellington this 2nd day of May 2016. JANE EXAMPLE, Registrar-General."
PUB_S8 = ("Pursuant to the provisions of section 8 of the Marriage Act 1955, the following names of marriage celebrants "
          "within the meaning of the said Act are published for general information:")


def _names(r):
    return [(x.surname, x.given_names, x.organisation, x.address) for x in r.records]


def test_the_lane_folder_is_complete():
    assert lane.check_folder(LANE) == []


# --- recognising a celebrant list ---------------------------------------------

def test_a_bankruptcy_list_has_the_shape_and_not_the_subject_word():
    t = "Example, Ann, unemployed.Sample, Bob, retired.Test, Cy, builder.Dated this 1st day of May 2016."
    assert K.recognise("Bankruptcies", t) == []


def test_a_society_named_for_celebrants_is_not_a_list_of_them():
    t = "Pursuant to section 28 of the Incorporated Societies Act 1908, the Example Celebrants Society Incorporated is dissolved."
    assert K.recognise("Dissolution of Incorporated Societies", t) == []


def test_the_title_or_the_head_with_the_act_recognises_it():
    assert K.recognise("Marriage Celebrants for 2016 Notice No. 3", "x")
    assert K.recognise("LIST OF MARRIAGE", PUB_S8 + "Able, Ann, Baptist.")


# --- the shapes ------------------------------------------------------------------

def test_stops_records_run_together_with_their_organisation_and_a_leading_particle():
    r = K.read(PUB_S8 + "Aroha, Mere Ana, Example Church.Brown, Tama, Anglican.du Plessis, Pieter, Baptist." + SIG)
    assert r.mode == "stops" and r.action == "publication" and r.statute == "Marriage Act 1955 s 8"
    assert _names(r) == [("Aroha", "Mere Ana", "Example Church", None), ("Brown", "Tama", "Anglican", None),
                         ("du Plessis", "Pieter", "Baptist", None)]


def test_an_address_list_without_stops_ends_each_record_where_the_town_runs_into_the_next_surname():
    # the old capture dropped each line break: "…, ExampletownBaker, Ben, …" (card, 3 December 2026; every name invented)
    t = (PUB_S8 + "Able, Ann Marie, 1 Example Street, ExampletownBaker, Ben, 2A Sample Road, Sampleton, "
         "WellingtonCarter, Cy, 3 Other Road, Othertown " + SIG)
    r = K.read(t)
    assert r.mode == "address" and r.unread == []
    assert [(x.surname, x.given_names, x.organisation) for x in r.records] == [
        ("Able", "Ann Marie", None), ("Baker", "Ben", None), ("Carter", "Cy", None)]
    assert all(x.address for x in r.records) and "Example Street" not in repr([(x.surname, x.given_names) for x in r.records])


def test_a_marked_list_that_prints_addresses_starts_each_record_at_its_letters():
    t = ("Pursuant to section 29 of the Civil Union Act 2004 and section 7A of the Marriage Act 1955, the following list of "
         "independent celebrants is published for general information. CU = Civil Union Celebrant M = Independent Marriage "
         "Celebrant CU M Able, Ann, 1 Example Street, Exampletown M Baker, Ben, 2 Sample Road, SampletonCU Carter, Cy, "
         "3 Other Road, Othertown" + SIG)
    r = K.read(t)
    assert r.mode == "address" and r.unread == []
    assert [(x.surname, x.given_names, x.marks) for x in r.records] == [
        ("Able", "Ann", "CU M"), ("Baker", "Ben", "M"), ("Carter", "Cy", "CU")]
    assert all(x.address for x in r.records)


def test_an_address_list_keeps_every_third_field_private_a_bare_town_included():
    t = ("Pursuant to the provisions of sections 26 and 27 of the Civil Union Act 2004, the following persons have been "
         "appointed as civil union celebrants for the period 24 July 2014 to 31 January 2015:Able, Ann Marie, 1 Example "
         "Street, Exampletown.Baker, Ben, 2A Sample Road, Sampleton, Wellington.Carter, Cy, Exampletown." + SIG)
    r = K.read(t)
    assert r.mode == "address" and r.action == "appointment"
    assert (r.period_from, r.period_to) == ("24 July 2014", "31 January 2015")
    assert [x.organisation for x in r.records] == [None, None, None]
    assert [x.surname for x in r.records] == ["Able", "Baker", "Carter"]
    assert all(x.address for x in r.records)


def test_a_located_field_in_a_list_of_organisations_is_still_private():
    r = K.read(PUB_S8 + "Able, Ann, Baptist.Baker, Ben, Anglican.Carter, Cy, 3 Test Street, Town.Doe, Dee, Methodist." + SIG)
    assert r.mode == "stops"
    assert [(x.organisation, bool(x.address)) for x in r.records] == [
        ("Baptist", False), ("Anglican", False), (None, True), ("Methodist", False)]


def test_a_chain_cuts_at_the_last_word_and_keeps_a_particle_with_the_surname():
    t = ("Pursuant to the provisions of section 11 of the Marriage Act 1955, the following names of marriage celebrants "
         "within the meaning of the said Act are published for general information: Able, Ann Baker, Ben van Dijk, "
         "Carl Doe, Dee Dated at Wellington this 14th day of January 2021. JANE EXAMPLE, Registrar-General.")
    r = K.read(t)
    assert r.mode == "chain" and r.unread == []
    assert [(x.surname, x.given_names) for x in r.records] == [
        ("Able", "Ann"), ("Baker", "Ben"), ("van Dijk", "Carl"), ("Doe", "Dee")]


def test_a_glued_annual_list_under_its_printed_header_cuts_at_the_glue_and_not_inside_mcdonald():
    t = ("This list of marriage celebrants, under the Marriage Act 1955, is published for general information and comes "
         "into force on 31 January 2022.JANE EXAMPLE, Registrar-General.Pursuant to the provisions of sections 8 and 10 "
         "of the Marriage Act 1955, the following persons have been appointed as Marriage Celebrants.Surname, First "
         "Name’Aho, Sione’Ake, MeleAble, Jean PaulMcDonald, Sue (Su)’Uta, Tevita")
    r = K.read(t)
    assert r.action == "annual list" and r.mode == "chain"
    assert [(x.surname, x.given_names) for x in r.records] == [
        ("’Aho", "Sione"), ("’Ake", "Mele"), ("Able", "Jean Paul"), ("McDonald", "Sue (Su)"), ("’Uta", "Tevita")]
    assert {x.split for x in r.records[1:]} == {"glue"}


def test_a_marked_list_is_cut_by_its_letters_and_keeps_them():
    t = ("Pursuant to the provisions of sections 26 and 27 of the Civil Union Act 2004, the persons named in the list with "
         "a “CU” before his or her name have been appointed as civil union celebrants for the period 1 May 2019 to 30 April "
         "2020.CU = Civil Union Celebrant M = Independent Marriage Celebrant M CU Able, Ann M Baker, Ben Carl M, CU van "
         "Dijk, Dee" + SIG)
    r = K.read(t)
    assert r.mode == "marked" and r.unread == []
    assert [(x.surname, x.given_names, x.marks) for x in r.records] == [
        ("Able", "Ann", "M CU"), ("Baker", "Ben Carl", "M"), ("van Dijk", "Dee", "M CU")]


def test_a_marked_list_that_prints_addresses_is_read_by_its_letters_the_addresses_private():
    t = ("CU = Civil Union Celebrant M = Independent Marriage Celebrant M CU Able, Ann, 12 Example Street, Town M Baker, "
         "Ben, 3 Test Road, Town" + SIG)
    r = K.read(t)
    assert r.mode == "address" and [(x.surname, x.given_names, x.marks) for x in r.records] == [
        ("Able", "Ann", "M CU"), ("Baker", "Ben", "M")]
    assert [x.address for x in r.records] == ["12 Example Street, Town", "3 Test Road, Town"]


def test_a_printed_table_is_set_aside_whole():
    r = K.read("LIST OF MARRIAGE CELEBRANTS Name of Celebrant Name of Organisation Able, Ann Bee Methodist Baker, Ben Baptist")
    assert r.mode == "table" and r.records == [] and r.unread


def test_a_printed_table_is_cut_by_the_organisations_the_delimited_lists_print():
    orgs = K.organisations(["Anglican Church in Aotearoa", "Anglican Church in Aotearoa", "Example Church of New Zealand",
                            "Example Church of New Zealand", "Lone Org Name", "Catholic"] + ["Catholic"] * 3)
    assert orgs == ["Anglican Church in Aotearoa", "Example Church of New Zealand"]      # one record or one word: not taken
    head = "Name of Celebrant Name of Organisation"
    glued = (head + "Example, Ann Bea Anglican Church in AotearoaSample, Bob Example Church of New ZealandLane, Cy Dee "
             "Unknown Fellowship Trust Other, Di Anglican Church in Aotearoa")
    r = K.read(glued, orgs)
    assert r.mode == "table" and [(x.surname, x.given_names, x.organisation) for x in r.records] == [
        ("Example", "Ann Bea", "Anglican Church in Aotearoa"), ("Sample", "Bob", "Example Church of New Zealand")]
    assert [w for p, w in r.unread if p != "action"] == ["no known organisation fits the chunk",
                                                         "its surname was in a chunk the reader could not cut"]
    apart = head + "Example, Ann Bea Anglican Church in Aotearoa, Sample, Bob Example Church of New Zealand"
    assert [(x.surname, x.organisation) for x in K.read(apart, orgs).records] == [
        ("Example", "Anglican Church in Aotearoa"), ("Sample", "Example Church of New Zealand")]
    assert K.read(glued).records == [] and K.read(glued).mode == "table"


def test_an_address_list_with_no_stops_and_no_join_takes_the_first_name_and_never_guesses_the_next():
    t = (PUB_S8 + " Able, Ann, 12 Example Street, Town Baker, Ben, 3 Test Road, Town " + SIG)
    r = K.read(t)
    assert [(x.surname, x.given_names) for x in r.records] == [("Able", "Ann")]
    assert [p for p, w in r.unread] == ["record 1"] and "runs into the next" in r.unread[0][1]


# --- the action ------------------------------------------------------------------

def test_the_action_is_the_notice_s_own_words():
    rem = "it is hereby notified that the following names will be removed from the list of marriage celebrants"
    app = "the following persons have been appointed as civil union celebrants"
    pub = "are published for general information"
    assert K.action(rem) == "removal" and K.action(app) == "appointment" and K.action(pub) == "publication"
    assert K.action(app + ". This list is published for general information") == "annual list"
    assert K.action(rem + app) is None


def test_a_list_that_removes_and_appoints_gives_no_rows_only_a_catch_log_line():
    t = ("Pursuant to section 13 of the Marriage Act 1955, the following names will be removed from the list of marriage "
         "celebrants and the following persons have been appointed:Able, Ann, Baptist.Baker, Ben, Anglican.Carter, Cy, Methodist." + SIG)
    line = {"notice": "2016-go9", "article": "a", "old_article": "a", "url": "u", "title": "Marriage Celebrants for 2016 Notice No. 9",
            "published_on": "2016-05-05", "posted_on": "2016-05-05", "old_type": "celebrant", "text": t}
    res = read.read((json.dumps(line) + "\n").encode(), "0" * 64)
    assert res.celebrants == [] and res.notices[0]["filed"]["status"] == "set aside"
    assert any(stage == "celebrants" and "more than one thing" in why for _, stage, why in res.set_aside)


# --- the notices -----------------------------------------------------------------

def test_the_number_is_the_gazette_s_own_and_a_second_capture_is_set_aside():
    assert notices.number("2025-go7375") == (2025, "go", 7375) and notices.number("x") is None
    a = {"notice": "2025-pn1", "article": "a", "old_article": "b"}
    b = {"notice": "2025-pn1", "article": "b", "old_article": "b"}
    kept, others = notices.pick([a, b])
    assert kept is b and [o for o, _ in others] == [a] and "old classifier" in others[0][1]


def test_the_reading_reconciles_and_keys_are_stable_across_reads():
    t = PUB_S8 + "Able, Ann, Baptist.Baker, Ben, Anglican.Carter, Cy, Methodist." + SIG
    base = {"url": "u", "published_on": "2016-05-05", "posted_on": None, "old_type": None}
    lines = [{**base, "notice": "2016-go1", "article": "a", "old_article": "a", "title": "Marriage Celebrants for 2016 Notice No. 1", "text": t},
             {**base, "notice": "2016-go1", "article": "z", "old_article": "a", "title": "Marriage Celebrants for 2016 Notice No. 1", "text": t + " "},
             {**base, "notice": "2016-al2", "article": "c", "old_article": "c", "title": "Example Limited (in liquidation)", "text": "Notice of Appointment of Liquidator"}]
    data = ("\n".join(json.dumps(l) for l in lines) + "\n").encode()
    one, two = read.read(data, "0" * 64), read.read(data, "0" * 64)
    assert one.counts["notices"] == 2 and one.counts["captured_twice"] == 1 and one.counts["celebrants"] == 3
    assert [r["key"] for r in one.celebrants] == [r["key"] for r in two.celebrants]
    assert {r["filed"]["format"] for r in one.notices} == {"gazette-celebrant-list", "gazette-liquidator-appointment"}
    assert read.read(data, "0" * 64, only={"2016-al2"}).counts["notices"] == 1


# --- the outside check -------------------------------------------------------------

def _closed_years() -> list:
    """A notice for every closed year, and one under each company-notice section, each read by its profile."""
    rows = [(f"{y}-al1", "Example Limited", check.LIQUIDATION) for y in range(check.CLOSED_FROM, check.CLOSED_TO + 1)]
    titles = {"rectification": "Notice of Intention to Correct Register", "amalgamation": "Notice of Amalgamation Proposal",
              "transfer out": "Notice of Transfer of Registration", "deed of company arrangement": "Deed of Company Arrangement"}
    return rows + [(f"2016-{c}{7 + i}", titles.get(kind, "Notice of Intention to Restore Example Limited"), profile)
                   for i, (kind, (code, profile, floor)) in enumerate(check.COMPANY.items()) for c in check.codes(code)] + [
        ("2016-ba7", "Bankruptcies", check.BANKRUPTCY[0])]


def test_the_check_fails_on_a_numbered_celebrant_notice_the_lane_did_not_read():
    rows = _closed_years()
    good = rows + [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
                   ("2016-ot5", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION)]
    assert check.failed(check.figures(good)) == []
    bad = good + [("2016-go9", "Marriage Celebrants for 2016 Notice No. 3", "not read")]
    assert any("2016-go9" in w for w in check.failed(check.figures(bad)))
    assert any("2003" in w for w in check.failed(check.figures([r for r in good if not r[0].startswith("2003")])))
    f = check.figures(good)
    assert f["celebrants"][("Marriage", 2016)]["printed"] == 2 and f["celebrants"][("Marriage", 2016)]["held"] == 1


# --- director prohibitions (every name and address invented) ---------------------

PRO = ("Pursuant to Section 385 of the Companies Act 1993To: Ann Bea Example.Of: 12 Sample Street, Exampletown.Pursuant to "
       "section 385(1) of the Companies Act 1993,I, Cy Officer, Deputy Registrar of Companies, hereby prohibit Ann Bea Example "
       "from being a director or promoter of, or being concerned in, or taking part, whether directly or indirectly, in the "
       "management of any company for a period of four years and six months as from the date ofthis notice.Dated at "
       "Wellington this 23rd of May 2016.Cy Officer, Deputy Registrar of Companies.")


def test_a_prohibition_reads_its_person_term_and_start_and_keeps_the_address_apart():
    assert PR.recognise("Notice Prohibiting Person From Managing Companies", PRO)
    r = PR.read(PRO)
    assert (r.action, r.statute, r.months, r.permanent) == ("prohibition", "Companies Act 1993 s 385(1)", 54, False)
    assert (r.dated_on, r.starts_on, r.starts_basis) == ("2016-05-23", "2016-05-23", "date of the notice")
    assert PR.ends_on(r.starts_on, r.months) == "2020-11-23"
    [p] = r.persons
    assert (p.name, p.address, p.named_twice) == ("Ann Bea Example", "12 Sample Street, Exampletown", True)
    assert r.unread == []


def test_hereby_prohibit_under_another_act_is_not_a_director_prohibition():
    t = ("Pursuant to section 25(1)(a) of the Misuse of Drugs Act 1975, I, Cy Officer, hereby prohibit the prescribing of "
         "all controlled drugs by Ann Example, medical practitioner of Exampletown. Dated at Wellington this 2nd day of May 2016.")
    assert PR.recognise("Prohibition of the Prescribing of Controlled Drugs", t) == []


def test_a_banning_order_names_two_people_and_a_court_order_can_be_permanent():
    t = ("Pursuant to Section 108 of the Financial Markets Conduct Act 2013 To: Ann (Annie) Example Of: Exampletown To: Bob "
         "Sample Of: Sampleton Court Case: Financial Markets Authority v Example Pursuant to section 517 of the Financial "
         "Markets Conduct Act 2013, the High Court makes a banning order on 3 May 2025 prohibiting Ann (Annie) Example and Bob "
         "Sample from, for a period of nine years from the date the banning order was made: being a director or promoter of "
         "an entity. Dated at Auckland this 21st day of May 2025. Dee Clerk, Deputy Registrar of the High Court at Auckland.")
    r = PR.read(t)
    assert r.action == "banning order" and r.months == 108 and (r.starts_on, r.starts_basis) == ("2025-05-03", "stated")
    assert [(p.name, p.also_known_as, p.address, p.named_twice) for p in r.persons] == [
        ("Ann Example", "Annie", "Exampletown", True), ("Bob Sample", None, "Sampleton", True)]
    c = ("Pursuant to Section 383 of the Companies Act 1993 To: Bob Sample Of: 3 Test Road, Town. Pursuant to section 383(1) "
         "of the Companies Act 1993, I, Cy Officer, Deputy Registrar of Companies, hereby give notice that by order of the High "
         "Court at Auckland, Bob Sample is permanently prohibited from being a director or promoter of a company. The order "
         "took effect from 9 March 2020. Dated at Wellington this 10th day of March 2020. Cy Officer, Deputy Registrar of Companies.")
    r = PR.read(c)
    assert (r.action, r.permanent, r.months, r.starts_on) == ("court order", True, None, "2020-03-09") and r.unread == []


def test_a_revocation_names_nobody_and_the_revoked_notice_s_person_is_not_published():
    rev = ("The undersigned hereby revokes, in full, the Notice Prohibiting Person From Managing Companies published in the "
           "New Zealand Gazette, 8 January 2026, Notice No. 2026-ot41, as it was published in error and incorrectly identified "
           "the prohibited person as Wrong Person. Under section 385 of the Companies Act 1993. Dated at Wellington this 20th "
           "day of January 2026. Cy Officer, Deputy Registrar of Companies.")
    r = PR.read(rev)
    assert r.action == "revocation" and r.persons == [] and r.acts_on == ["2026-ot41"]
    base = {"url": "u", "posted_on": None, "old_type": None, "old_article": None}
    lines = [{**base, "notice": "2026-ot41", "article": "a", "title": "Notice Prohibiting Person From Managing Companies",
              "published_on": "2026-01-08", "text": PRO},
             {**base, "notice": "2026-ot144", "article": "b", "title": "Revocation of Notice—Notice Prohibiting Person From "
              "Managing Companies", "published_on": "2026-01-21", "text": rev}]
    res = read.read(("\n".join(json.dumps(l) for l in lines) + "\n").encode(), "0" * 64)
    [p] = res.prohibitions
    assert (p["filed"]["superseded_by"], p["filed"]["superseded_how"]) == ("2026-ot144", "revoked")
    assert "Wrong" not in json.dumps(res.prohibitions) and res.prohibition_addresses[0][0] == p["key"]
    assert r.in_error and p["filed"]["superseded_in_error"] is True, "the source's correction is a flag"
    [k] = [k for k in res.kept if k["notice"] == "2026-ot144"]
    assert k["kind"] == "the revocation's words" and "Wrong Person" in k["value"], "its words are kept privately (ruling 142)"
    assert {n["filed"]["status"] for n in res.notices} == {"read"}
    view = open(os.path.join(LANE, "publish.sql"), encoding="utf-8").read()
    assert "THEN NULL" not in view and "CASE WHEN withheld_by" not in view, "a revoked or annulled name is a flag (ruling 142)"


def test_two_notices_captured_as_one_text_are_both_read():
    second = PRO.replace("Ann Bea Example", "Bob Sample").replace("12 Sample Street", "3 Test Road")
    r = PR.read(PRO + second)
    assert [p.name for p in r.persons] == ["Ann Bea Example", "Bob Sample"] and r.months == 54
    differ = PR.read(PRO + second.replace("four years and six months", "two years"))
    assert differ.persons == [] and differ.unread


def test_the_check_fails_on_a_titled_prohibition_not_read_and_an_unmarked_revocation():
    rows = _closed_years()
    rows += [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
             ("2026-ot41", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION),
             ("2026-ot144", "Revocation of Notice", check.PROHIBITION)]
    assert check.failed(check.figures(rows, [("2026-ot144", "2026-ot41")], ["2026-ot41"])) == []
    assert any("not marked" in w or "do not say so" in w for w in check.failed(check.figures(rows, [("2026-ot144", "2026-ot41")], [])))
    assert any("2026-ot9" in w for w in check.failed(check.figures(rows, [("2026-ot144", "2026-ot9")], ["2026-ot9"])))
    bad = rows + [("2020-ot1", "Notice Prohibiting Person From Managing Companies", "not read")]
    assert any("2020-ot1" in w for w in check.failed(check.figures(bad)))


# --- liquidators' appointments (every name invented) ---------------------------

LIQ = ("Notice of Appointment of Liquidator Company Number: 1234567 Notice is hereby given that, in accordance with section "
       "241(2)(a) of the Companies Act 1993, the shareholders of the above-named company, on 9 May 2016 at 10.30am, appointed "
       "Ann Bee Example, insolvency practitioner of Exampletown, as liquidator of the above-named company. Dated this 10th day "
       "of May 2016. A. B. EXAMPLE, Liquidator. Address of Liquidator: Example and Co Limited, PO Box 1, Exampletown. "
       "Phone: (09) 987 6543.")


def test_a_liquidator_s_appointment_reads_company_appointer_date_and_signature_and_keeps_the_contact_lines_privately():
    assert LQ.recognise("al", "x", "y") and not LQ.recognise("go", "Appointment of Liquidator", LIQ)
    r = LQ.read("SMITH AND JONES LIMITED (in liquidation)", LIQ)
    assert [(c.name, c.number, c.appointed_on, c.appointed_at) for c in r.companies] == [
        ("SMITH AND JONES LIMITED", "1234567", "2016-05-09", "10.30am")]
    assert (r.shape, r.appointed_by, r.statute, r.dated_on) == ("notice", "shareholders", "Companies Act 1993 s 241(2)(a)", "2016-05-10")
    assert [(x.name, x.role, x.named_in_body) for x in r.liquidators] == [("A. B. EXAMPLE", "Liquidator", "surname")]
    assert "Box" not in repr((r.companies, r.liquidators)) and "6543" not in repr((r.companies, r.liquidators))
    assert [(p, k) for p, k, _ in r.private] == [("signature", "the lines after the signature")]
    assert "PO Box 1" in r.private[0][2] and "6543" in r.private[0][2], "the contact lines are kept whole (ruling 142)"


def test_a_title_is_cut_only_where_every_part_ends_in_a_suffix():
    assert LQ.split_names("ABLE LIMITED, BAKER AND SONS LIMITED and CARTER LTD (all in liquidation)") == (
        ["ABLE LIMITED", "BAKER AND SONS LIMITED", "CARTER LTD"], [])
    assert LQ.split_names("Corrigendum—ABLE LIMITED and BAKER HOLDINGS") == (["ABLE LIMITED"], ["BAKER HOLDINGS"])
    assert LQ.split_names("ABLE PARTNERS (in liquidation)") == (["ABLE PARTNERS"], [])
    assert LQ.split_names("ABLE LIMITED (in receivership and") == (["ABLE LIMITED"], [])


def test_a_bracket_that_is_the_name_s_own_stays_and_a_status_or_defined_term_goes():
    assert LQ.split_names("ABLE (2019) LIMITED and BAKER (N.Z.) LIMITED (in liquidation)") == (
        ["ABLE (2019) LIMITED", "BAKER (N.Z.) LIMITED"], [])
    assert LQ.split_names('Able Holdings Limited ("the company")') == (["Able Holdings Limited"], [])
    assert LQ.split_names("ABLE LIMITED (formerly ABLE (NORTH) LIMITED) (In Receivership)") == (["ABLE LIMITED"], [])
    stop = ("The Official Assignee is administering the following liquidations:1 May 2014ABLE LIMITED (in receivership)."
            "BAKER LIMITED (formerly CARTER (2001) LIMITED).DELTA LIMITED.")
    assert [c.name for c in LQ.read("Liquidations", stop).companies] == ["ABLE LIMITED", "BAKER LIMITED", "DELTA LIMITED"]


def test_the_register_joins_by_printed_number_else_by_a_name_alive_that_day_and_never_by_a_near_one():
    d = dt.date
    idx = RG.Index([("c/1", "companies", "0001234", "ABLE LIMITED", d(2001, 1, 1), d(2012, 1, 1)),
                    ("c/2", "companies", "2222", "BAKER & SONS LTD", d(2005, 1, 1), None),
                    ("c/3", "companies", "3333", "CARTER LIMITED", d(1990, 1, 1), d(1999, 1, 1)),
                    ("c/4", "companies", "4444", "CARTER LIMITED", d(2003, 1, 1), None),
                    ("c/5", "companies", "5555", "DELTA LIMITED", d(2000, 1, 1), None),
                    ("c/6", "companies", "6666", "DELTA LIMITED", d(2001, 1, 1), None),
                    ("s/7", "other_incorporated", "7777", "RĀKETE TENNIS CLUB INCORPORATED", d(1980, 1, 1), None)])
    assert idx.match("ABLE LIMITED", "1234", "2010-05-01") == ("c/1", RG.NUMBER)
    assert idx.match("ABLE (NORTH) LIMITED", "1234", "2010-05-01") == ("c/1", RG.NUMBER_NAME_DIFFERS)
    assert idx.match('Baker and Sons Limited ("the company")', None, "2010-05-01") == ("c/2", RG.NAME)
    assert idx.match("CARTER LIMITED", None, "2010-05-01") == ("c/4", RG.NAME)
    assert idx.match("CARTER LIMITED", "9999", "1995-05-01") == ("c/3", RG.NAME_NUMBER_NOT_HELD)
    assert idx.match("CARTER LIMITED", None, "2001-05-01") == (None, RG.NOT_ALIVE)
    assert idx.match("DELTA LIMITED", None, "2010-05-01") == (None, RG.SEVERAL)
    assert idx.match("DELTA LIMITED", None, None, 2000) == ("c/5", RG.NAME)
    assert idx.match("ABLE LIMITED", None, None, 2013) == (None, RG.NOT_ALIVE)
    assert idx.match("ABEL LIMITED", None, "2010-05-01") == (None, RG.NOT_HELD)
    assert idx.match("Rakete Tennis Club Inc", "7777", "2010-05-01") == ("s/7", RG.NAME_NUMBER_NOT_HELD)


def test_the_dates_below_go_to_each_company_and_a_bare_title_takes_its_companies_from_them():
    t = ("Notice of Appointment of Liquidator Ann Example was appointed liquidator of the following companies on the dates and "
         "times below:9 May 2016ABLE LIMITED (in liquidation) at 10.30am.BAKER LIMITED (in liquidation) at 11.00am.10 May "
         "2016CARTER LIMITED (in liquidation) at 9.00am.Address of Liquidator: Example and Co Limited, PO Box 1, Town.")
    r = LQ.read("Appointment of Liquidator", t)
    assert [(c.name, c.appointed_on, c.appointed_at) for c in r.companies] == [
        ("ABLE LIMITED", "2016-05-09", "10.30am"), ("BAKER LIMITED", "2016-05-09", "11.00am"),
        ("CARTER LIMITED", "2016-05-10", "9.00am")]
    assert r.dates_per_company and [x.name for x in r.liquidators] == ["Ann Example"]


def test_the_official_assignee_s_lists_both_ways():
    bar = ("The Official Assignee is administering the following liquidations: ABLE LIMITED | 1 May 2022 BAKER & SONS "
           "LIMITED | 2 May 2022 If you claim a security interest in any assets, contact us.")
    r = LQ.read("Liquidations", bar)
    assert r.shape == "list" and [(c.name, c.appointed_on, c.date_basis) for c in r.companies] == [
        ("ABLE LIMITED", "2022-05-01", "list date"), ("BAKER & SONS LIMITED", "2022-05-02", "list date")]
    assert [x.name for x in r.liquidators] == ["Official Assignee"]
    stop = ("The Official Assignee is administering the following liquidations:1 May 2014ABLE LIMITED. BAKER LIMITED.2 May "
            "2014CARTER LIMITED. Telephone: 0508 467 658.")
    assert [(c.name, c.appointed_on) for c in LQ.read("Appointment of Liquidator", stop).companies] == [
        ("ABLE LIMITED", "2014-05-01"), ("BAKER LIMITED", "2014-05-01"), ("CARTER LIMITED", "2014-05-02")]


def test_an_unsigned_notice_names_its_liquidator_from_the_operative_sentence_and_a_bad_signature_is_logged():
    t = ("Notice of Appointment of Liquidator On 9 May 2016 at 2.00pm, it was resolved by special resolution of the "
         "shareholders, pursuant to section 241(2)(a) of the Companies Act 1993, that ABLE LIMITED be liquidated and that Ann "
         "Bee Example, insolvency practitioner of Town, be appointed liquidator for the purpose. Direct enquiries to Ann.")
    r = LQ.read("ABLE LIMITED", t)
    assert [(x.name, x.role) for x in r.liquidators] == [("Ann Bee Example", "named as appointed")]
    bad = LQ.read("ABLE LIMITED", "Ann Example was appointed liquidator. Dated this 1st day of May 2016. For and on behalf of "
                                  "Example Insolvency Limited, Liquidators.")
    assert bad.liquidators == [] and bad.unread == [("signature", "the signature is not a list of names")]


def test_the_check_fails_on_an_al_notice_not_read_as_an_appointment():
    rows = _closed_years()
    rows += [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
             ("2016-ot5", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION)]
    assert check.failed(check.figures(rows)) == []
    assert any("2016-al9" in w for w in check.failed(check.figures(rows + [("2016-al9", "X Limited", "not read")])))


def test_the_check_fails_below_the_register_s_floors_and_when_the_register_was_never_joined():
    rows = _closed_years()
    rows += [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
             ("2016-ot5", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION)]
    good = {RG.NAME: 900, RG.NUMBER: 99, RG.NUMBER_NAME_DIFFERS: 1, RG.NOT_HELD: 20}
    assert check.failed(check.figures(rows, joined=good)) == []
    assert any("below 97%" in w for w in check.failed(check.figures(rows, joined={**good, RG.NOT_HELD: 40})))
    assert any("printed company numbers" in w for w in check.failed(check.figures(rows, joined={**good, RG.NUMBER_NAME_DIFFERS: 5})))
    assert any("never joined" in w for w in check.failed(check.figures(rows, joined={None: 1020})))


# --- removals and winding-up applications (every name and address invented) -----------

def test_a_liquidator_s_removal_notice_reads_its_companies_ground_and_objection_date():
    t = ("Notice of Intention to Remove Companies From the Register Pursuant to Section 320 of the Companies Act 1993 Ann "
         "Example, liquidator of the companies, hereby gives notice that, pursuant to section 318(1)(e) of the Companies Act "
         "1993 and having filed with the Registrar the final report on the liquidation, it is intended to remove the "
         "companies from the New Zealand Register. Any objection to the removal must be delivered to the Registrar by 9 "
         "June 2023. Dated this 1st day of May 2023. Ann Example, Liquidator.")
    r = RM.read("ABLE (2019) LIMITED and BAKER LIMITED (both in liquidation)", t)
    assert (r.shape, [c.name for c in r.companies]) == ("notice", ["ABLE (2019) LIMITED", "BAKER LIMITED"])
    assert (r.action, r.ground, r.by_whom) == ("intention to remove", "liquidation completed", "liquidator")
    assert (r.event_on, r.event_basis, r.dated_on) == ("2023-06-09", "objections by", "2023-05-01")
    assert RM.recognise("ds", "", "") and not RM.recognise("al", "", "")


def test_the_registrar_s_list_is_cut_at_each_suffix_and_one_bad_row_costs_only_itself():
    head = ("I intend to remove the following companies from the Register under section 318(1)(d) of the Companies Act "
            "1993.I am satisfied that the companies have ceased to carry on business.")
    tail = (" Unless, under section 321 of the Companies Act 1993, written objection is delivered to the Registrar by 9 June "
            "2023, the Registrar may remove the companies. Dated this 2nd day of May 2023. Cy Officer, Registrar of Companies.")
    title = "Notice of Intention to Remove Companies From the Register"
    r = RM.read(title, head + "(THE) DESIGN LIMITED.ABLE TRUSTEES LIMITED.BAKER TRUST LIMITED.CARTER HOLDINGS TRUST.A stray "
                "line of words LIMITED.DELTA LIMITED PARTNERSHIP.EPSILON (NZ) LIMITED 6306902 LIMITED" + tail)
    assert r.shape == "list" and [(c.name, c.number) for c in r.companies] == [
        ("(THE) DESIGN LIMITED", None), ("ABLE TRUSTEES LIMITED", None), ("BAKER TRUST LIMITED", None),
        ("CARTER HOLDINGS TRUST", None), ("DELTA LIMITED PARTNERSHIP", None), ("EPSILON (NZ) LIMITED", None),
        ("6306902 LIMITED", None)]
    assert (r.by_whom, r.ground) == ("Registrar", "ceased business")
    assert [w for p, w in r.unread] == ["a list row that is not a company name"]
    numbered = RM.read(title, head + "ABLE LIMITED 1234567 BAKER (NZ) LIMITED 7654321 CARTER LIMITED PARTNERSHIP 2345678" + tail)
    assert [(c.name, c.number) for c in numbered.companies] == [
        ("ABLE LIMITED", "1234567"), ("BAKER (NZ) LIMITED", "7654321"), ("CARTER LIMITED PARTNERSHIP", "2345678")]
    words = RM.read(title, "I intend to remove the companies listed below. Dated this 2nd day of May 2023. Cy Officer, "
                    "Registrar of Companies.")
    assert words.companies == [] and [w for p, w in words.unread] == ["the capture holds the notice's words and not its list"]


def test_a_winding_up_application_reads_court_reference_hearing_and_plaintiff_and_keeps_its_address_privately():
    t = ("This document notifies you that: On 3 March 2014, an application for putting ABLE (2019) LIMITED into liquidation "
         "was filed in the High Court at Auckland. Its reference number is CIV-2014-404-123. The application is to be heard "
         "by the High Court at Auckland on Monday 21 April 2014 at 10.00am. The plaintiff is Commissioner of Inland "
         "Revenue, whose address for service is 12 Sample Street, Exampletown.")
    r = WU.read("Advertisement of Application for Putting Company into Liquidation", t)
    assert [c.name for c in r.companies] == ["ABLE (2019) LIMITED"] and r.action == "application to put into liquidation"
    assert (r.filed_on, r.court, r.reference) == ("2014-03-03", "High Court at Auckland", "CIV-2014-404-123")
    assert (r.event_on, r.event_at, r.event_basis, r.party) == ("2014-04-21", "10.00am", "hearing", "Commissioner of Inland Revenue")
    assert "Sample" not in repr(r.companies) and "Sample" not in (r.party or "")
    assert r.private == [("plaintiff", "address for service", "whose address for service is 12 Sample Street, Exampletown")] \
        or [k for _, k, v in r.private if "12 Sample Street, Exampletown" in v] == ["address for service"], \
        "the address for service is kept for the private twin (ruling 142)"
    old = WU.read("Advertisement", "Take notice that on the 9th day of August 2004, an application for putting into "
                  "liquidation C.G.S Limited by the High Court was filed in the High Court at Auckland.")
    assert [c.name for c in old.companies] == ["C.G.S Limited"] and old.filed_on == "2004-08-09"


def test_a_receivership_reads_action_date_appointer_and_receivers_and_never_publishes_a_person_as_a_company():
    t = ("Notice of Appointment of Receivers and Managers Pursuant to Section 8 of the Receiverships Act 1993 Notice is hereby "
         "given that on 9 May 2016, Ann Example and Bob Sample, chartered accountants of Town, were appointed as receivers and "
         "managers of the property of ABLE (2019) LIMITED by Baker Finance Limited under the powers contained in a general "
         "security agreement. Dated this 10th day of May 2016. Ann Example and Bob Sample, Receivers and Managers. Address: "
         "Level 2, 12 Sample Street, Town.")
    r = RC.read("ABLE (2019) LIMITED (in receivership)", t)
    assert [c.name for c in r.companies] == ["ABLE (2019) LIMITED"] and r.action == "appointment"
    assert (r.event_on, r.event_basis, r.by_whom, r.statute) == ("2016-05-09", "appointment", "Baker Finance Limited",
                                                                 "Receiverships Act 1993 s 8")
    assert [(x.name, x.role) for x in r.people] == [("Ann Example", "Receivers and Managers"), ("Bob Sample", "Receivers and Managers")]
    assert "Sample Street" not in repr(r)
    ceased = RC.read("Notice of Ceasing to Act as Receiver", "Notice is hereby given that I ceased to act as receiver of "
                     "BAKER LIMITED on 3 June 2017. Dated this 5th day of June 2017. Cy Example, Receiver.")
    assert (ceased.action, ceased.event_on, ceased.event_basis) == ("ceased to act", "2017-06-03", "ceased to act")
    assert [c.name for c in ceased.companies] == ["BAKER LIMITED"]
    person = RC.read("ANN BEA EXAMPLE and CARTER LIMITED (in receivership)", t)
    who = RC.read("ANN BEA EXAMPLE, BOB EXAMPLE, CARTER HOLDINGS LIMITED", t)
    lone = RC.read("ANN BEA EXAMPLE", t)
    assert lone.companies == [] and who.companies == [] and any(p == "subject" for p, w in lone.unread + who.unread)
    assert [c.name for c in person.companies] == ["ANN BEA EXAMPLE and CARTER LIMITED"]   # as printed: an "and" name is the notice's


def test_notices_to_creditors_and_administrations_read_their_action_and_its_own_date():
    md = CR.CreditorsNotice.read("ABLE (2019) LIMITED (in liquidation)", "Notice to Creditors to Prove Debts or Claims. The "
                                 "liquidator fixes 9 June 2016 as the day on or before which the creditors are to prove their "
                                 "debts or claims. Dated this 1st day of May 2016. Ann Example, Liquidator.")
    assert ([c.name for c in md.companies], md.action, md.event_on, md.event_basis) == (
        ["ABLE (2019) LIMITED"], "creditors to prove", "2016-06-09", "claims by")
    assert md.people == [] and CR.CreditorsNotice.recognise("md", "", "") and not CR.Administration.recognise("md", "", "")
    aa = CR.Administration.read("BAKER LIMITED (administrators appointed)", "Notice of Appointment of Administrators. Notice is "
                                "given that on 3 March 2020, pursuant to section 239I of the Companies Act 1993, Ann Example and "
                                "Bob Sample were appointed administrators of the company. Ann Example and Bob Sample, "
                                "Administrators. Telephone: 09 123 4567.")
    assert (aa.action, aa.event_on, aa.statute) == ("appointment of administrators", "2020-03-03", "Companies Act 1993 s 239I")
    assert [(x.name, x.role) for x in aa.people] == [("Ann Example", "Administrators"), ("Bob Sample", "Administrators")]
    assert "4567" not in repr(aa)


def test_the_check_fails_on_a_ds_or_aw_notice_not_taken_by_its_profile():
    rows = _closed_years() + [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
                              ("2016-ot5", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION)]
    assert check.failed(check.figures(rows)) == []
    assert any("2016-ds9" in w for w in check.failed(check.figures(rows + [("2016-ds9", "X Limited", "not read")])))
    assert any("2016-ba9" in w for w in check.failed(check.figures(rows + [("2016-ba9", "In Bankruptcy", "not read")])))
    assert any("annulment" in w for w in check.failed(check.figures(rows, annulled_shown=1)))
    joined = {"removal": {RG.NAME: 90, RG.NOT_HELD: 10}, "winding-up application": {RG.NAME: 99, RG.NOT_HELD: 1}}
    assert [w for w in check.failed(check.figures(rows, company_joined=joined)) if "removal" in w]


# --- overseas companies (cb; every name invented) -------------------------------------

def test_an_overseas_company_is_its_title_less_the_branch_and_reads_its_action_number_and_day():
    r = OV.read("ABLE WIDGETS PTY LTD (New Zealand branch)", "Notice of Intention to Cease to Carry on Business in New "
                "Zealand Company No.: 1234567 Notice is hereby given, pursuant to section 343(1)(a) of the Companies Act 1993, "
                "that on 30 June 2021 the above-named company will cease to carry on business in New Zealand. Dated this 1st "
                "day of May 2021. Example Lawyers, PO Box 1, Auckland.")
    assert ([(c.name, c.number) for c in r.companies], r.action, r.event_on, r.event_basis, r.statute, r.by_whom) == (
        [("ABLE WIDGETS PTY LTD", "1234567")], "ceasing to carry on business", "2021-06-30", "ceases",
        "Companies Act 1993 s 343(1)(a)", "the company")
    assert OV.name_of('Baker Inc. (the "overseas company")') == "Baker Inc"
    assert OV.name_of("Cobalt (Australia) Pty Limited (formerly Dune Pty Limited)") == "Cobalt (Australia) Pty Limited"
    assert OV.name_of("Delta Pty Ltd (ACN 012 345 678)") == "Delta Pty Ltd"
    assert OV.recognise("cb", "", "") and not OV.recognise("ds", "", "")


def test_an_overseas_notice_that_names_no_company_or_no_action_is_a_catch_log_line():
    r = OV.read("Notice of Intention of Overseas Company Ceasing to Carry on Business in New Zealand", "The company will cease "
                "to carry on business in New Zealand.")
    assert r.companies == [] and ("title", "the title is not the company's name") in r.unread
    r = OV.read("ECHO PTY LTD", "Notice is hereby given that the company has changed its address.")
    assert r.action is None and r.unread and [c.name for c in r.companies] == ["ECHO PTY LTD"]
    r = OV.read("FOXTROT LIMITED", "Notice is given that the company intends to be deregistered and removed from the overseas "
                "register three months from the date of this notice.")
    assert r.action == "application for removal"


# --- restorations (ot; every name and address invented) ---------------------------------

def test_a_restoration_list_takes_each_company_and_keeps_each_applicant_privately():
    text = ("Section 329 of the Companies Act 1993 Take notice that the Registrar of Companies proposes to restore the following "
            "companies to the Register, on the application of the persons named below, on the grounds that such companies were "
            "carrying on business at the time of removal:ABLE WIDGETS LIMITED. 1234567. Applicant: Ann Example, 1 Sample "
            "Street, Exampleton 9999.Baker & Co. Limited. Applicant: Bob Sample, PO Box 2, Wellington.Cobalt Company, Limited. "
            "AK. 765432. Applicant: Example Lawyers Limited, PO Box 3, Auckland 1010.Any person who wishes to object must do so "
            "by 20 June 2003. Dated this 1st day of June 2003.")
    r = RS.read("Notice of Intention to Restore Companies to the Register", text)
    assert [(c.name, c.number) for c in r.companies] == [("ABLE WIDGETS LIMITED", "1234567"), ("Baker & Co. Limited", None),
                                                         ("Cobalt Company, Limited", "765432")]
    assert (r.action, r.by_whom, r.event_on, r.event_basis, r.unread) == (
        "intention to restore", "Registrar", "2003-06-20", "objections by", [])
    assert not any(w in repr(r.companies) for w in ("Example", "Sample", "Street", "Box", "Exampleton"))
    got = {p: v for p, k, v in r.private if k == "applicant as printed"}
    assert set(got) == {"company 1", "company 2", "company 3"}, "each company's applicant is kept (ruling 142)"
    assert "Ann Example" in got["company 1"] and "Baker" not in got["company 1"]
    assert "Bob Sample" in got["company 2"] and "Cobalt" not in got["company 2"]
    assert "Example Lawyers" in got["company 3"] and "object" not in got["company 3"]


def test_a_one_company_restoration_with_no_colon_and_a_row_that_is_not_a_name():
    r = RS.read("Notice of Intention to Restore Company to the Register", "Section 329 of the Companies Act 1993 Take notice "
                "that the Registrar proposes to restore the following company to the Register, on the application of the person "
                "named below, on the grounds that it was carrying on business at the time of removal. DELTA (2019) LIMITED. "
                "Applicant: Ann Example, 1 Sample Road, Exampleton.")
    assert [c.name for c in r.companies] == ["DELTA (2019) LIMITED"] and r.unread == [("list", "the list's end is not where the reader expects it")]
    r = RS.read("Notice of Intention to Restore Companies", "proposes to restore the following companies: ECHO LIMITED. Applicant: "
                "Ann Example, 1 Sample Road, Exampleton.the company's papers. Applicant: Bob Sample. Dated 1 May 2004.")
    assert [c.name for c in r.companies] == ["ECHO LIMITED"] and r.unread[0][1] == "the text before an applicant does not end in a company's name"
    assert RS.recognise("ot", "Notice of Intention to Restore Companies", "") and not RS.recognise("ot", "Notice Prohibiting Person", "x")
    assert not RS.recognise("ds", "Notice of Intention to Restore Companies", "")


def test_the_check_asks_only_the_restorations_of_section_ot_of_the_restoration_profile():
    rows = _closed_years() + [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
                              ("2016-ot5", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION)]
    assert check.failed(check.figures(rows + [("2016-ot98", "Notice of Intention to Extend Time for Registration of Charge", "not read")])) == []
    assert any("2016-ot9" in w for w in check.failed(check.figures(rows + [("2016-ot9", "Notice of Intention to Restore Companies", "not read")])))
    joined = {"dissolution": {RG.NUMBER: 80, RG.NUMBER_NAME_DIFFERS: 20}}
    assert any("printed company numbers" in w for w in check.failed(check.figures(rows, company_joined=joined)))
    assert not [w for w in check.failed(check.figures(rows, company_joined={"dissolution": {RG.NUMBER: 90, RG.NUMBER_NAME_DIFFERS: 10}}))
                if "dissolution" in w]


# --- a mortgagee's entry into possession (gn; every name, address and number invented) ---------

GOODS = ("In the matter of section 156(1)(a)(ii) of the Property Law Act 2007 and in the matter of mortgage over goods dated "
         "1 September 2022 over the mortgaged goods described below. Able Finance Limited (1234567), the mortgagee under the "
         "Security Agreement, hereby gives notice that it has entered into possession of the mortgaged goods described below "
         "with effect from 15 August 2025. Description of Mortgaged Goods 2019 Example Ute, Registration No.: ZZZ999, VIN: "
         "EXAMPLEVIN0000001. Address of Mortgagee The address to which communications relating to the mortgaged goods may be "
         "addressed is Able Finance Limited, 1 Sample Street, Exampleton. Signed by ANN EXAMPLE.")
GLUED = ("In the matter of section 156 of the Property Law Act 2007, and in the matter of mortgage 1234567.1 (North Auckland "
         "Land Registry), Identifier 123456 (\"the mortgage\"), and in the matter of Ann Example and Bob Example Baker "
         "Custodians (Pacific) Limited (\"the mortgagee\" under the mortgage) hereby gives notice that it has entered into "
         "possession of the mortgaged land described below with effect from 5 April 2011.The description of the mortgaged "
         "land is 1 Sample Road, Exampleton, being all the land in certificate of title NA1A/1.The address to which "
         "communications relating to the mortgaged land may be addressed is Baker Custodians (Pacific) Limited, PO Box 1.")
PERSON = ("To: Ann Example and Bob Example. In the matter of section 156 of the Property Law Act 2007, notice is given that "
          "on 3 March 2012 Cobalt Bank Limited, as mortgagee under mortgage 7654321.1, entered into possession of the property "
          "situated at 2 Sample Avenue, Exampleton, being the land in certificate of title WN1/2. Dated 4 March 2012.")
PRIVATE = ("Ann", "Bob", "Example", "Sample", "Exampleton", "ZZZ999", "EXAMPLEVIN", "NA1A", "WN1/2")


def _possession_export(lines):
    return "\n".join(json.dumps({"notice": n, "title": t, "text": x, "published_on": "2012-03-05", "url": f"u/{n}",
                                  "article": i, "old_article": i}) for i, (n, t, x) in enumerate(lines, 1)).encode()


def test_a_goods_possession_reads_its_lender_number_day_and_keeps_the_goods_apart():
    r = PS.read("Public Notice of Entry into Possession of Mortgaged Goods", GOODS)
    assert (r.mortgagee.name, r.mortgagee.kind, r.mortgagee.number) == ("Able Finance Limited", "company", "1234567")
    assert (r.asset, r.action, r.entered_on, r.entered_basis, r.unread) == (
        "goods", "entry into possession", "2025-08-15", "with effect from", [])
    assert r.statute == "Property Law Act 2007 s 156(1)(a)(ii)" and r.mortgagor is None and not r.mortgagor_printed
    assert "ZZZ999" in r.registration and "EXAMPLEVIN0000001" in r.registration and "Example Ute" in r.property


def test_a_lender_that_runs_on_from_the_borrowers_is_shown_only_as_the_register_holds_it():
    r = PS.read("Notice of Entry into Possession of Mortgaged Land", GLUED)
    assert r.glued and r.mortgagee.name.endswith("Baker Custodians (Pacific) Limited") and r.entered_on == "2011-04-05"
    idx = RG.Index([("c/1", "companies", "100", "BAKER CUSTODIANS (PACIFIC) LIMITED", "2000-01-01", None)])
    assert PS.join(idx, r.mortgagee, r.entered_on, 2011, glued=True)[:2] == ("Baker Custodians (Pacific) Limited", "c/1")
    assert PS.join(RG.Index([]), r.mortgagee, r.entered_on, 2011, glued=True)[0] is None
    idx = RG.Index([("c/2", "companies", "200", "ABLE CUSTODIANS LIMITED", "2000-01-01", None)])
    assert PS.join(idx, PS.Party("Able Custodians", "company"), "2011-01-01", 2011) == ("Able Custodians", "c/2", RG.NAME_LIMITED)


def test_no_property_registration_or_person_reaches_a_published_possession_row():
    from registers.gazette import load as L
    export = _possession_export([("2012-gn1", "Notice of Entry into Possession of the Property at 2 Sample Avenue, Exampleton", PERSON),
                                 ("2011-gn2", "Notice of Entry into Possession of Mortgaged Land", GLUED),
                                 ("2025-gn3", "Public Notice of Entry into Possession of Mortgaged Goods", GOODS)])
    for idx in (None, RG.Index([("c/9", "companies", "9", "COBALT BANK LIMITED", "2000-01-01", None)])):
        res = read.read(export, "0" * 64)
        private = L.join_possessions(res, idx)
        shown = repr([r["filed"] for r in res.possessions]) + repr([n["filed"] for n in res.notices]) + repr(res.set_aside)
        assert not [w for w in PRIVATE if w in shown], idx
        by = {r["filed"]["notice"]: r["filed"] for r in res.possessions}
        assert by["2012-gn1"]["mortgagor_kind"] == "person" and by["2012-gn1"]["mortgagor"] is None
        assert by["2012-gn1"]["entered_on"] == "2012-03-03" and by["2012-gn1"]["property_held"]
        assert by["2011-gn2"]["mortgagee"] is None and by["2025-gn3"]["mortgagee"] == "Able Finance Limited"
        assert {k for k, *_ in private} == {"gazette/2012-gn1/possession", "gazette/2011-gn2/possession", "gazette/2025-gn3/possession"}
        assert {n["filed"]["notice"]: n["filed"]["title"] for n in res.notices}["2012-gn1"] == "Notice of Entry into Possession of the Property"
    assert by["2012-gn1"]["mortgagee"] == "Cobalt Bank Limited" and by["2012-gn1"]["mortgagee_register_key"] == "c/9"


def test_possession_is_recognised_by_section_and_title_and_never_takes_unclaimed_property_or_a_receiver():
    assert PS.recognise("gn", "Notice of Entry into Possession of Mortgaged Goods", "")
    assert PS.recognise("gn", "Able Finance Limited", "Able Finance Limited has entered into possession of the mortgaged goods")
    assert not PS.recognise("gn", "Unclaimed Property", "possession of the mortgaged land")
    assert not PS.recognise("gn", "Notice of Appointment of Receiver of Mortgaged Property", "")
    assert not PS.recognise("ds", "Notice of Entry into Possession of Mortgaged Goods", "")
    assert PS.public_title("Notice of Entry into Possession of Properties 12 and 14 Sample Road") == "Notice of Entry into Possession of Properties"


def test_the_possession_check_fails_on_an_unread_notice_a_numbered_title_a_shown_person_or_a_low_share():
    rows = _closed_years() + [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
                              ("2016-ot5", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION)]
    ok = [("company", RG.NUMBER, True, "not printed", False)] * 90 + [("company", RG.NOT_HELD, True, "person", False)] * 10
    assert check.failed(check.figures(rows, taken=ok)) == []
    bad = check.failed(check.figures(rows + [("2016-gn7", "Notice of Entry into Possession of Mortgaged Land", "not read"),
                                             ("2016-gn8", "Notice of Entry into Possession at 1 Sample Road", check.POSSESSION)],
                                      taken=ok + [("company", RG.NUMBER, True, "person", True)]))
    assert any("2016-gn7" in w for w in bad) and any("2016-gn8" in w for w in bad) and any("borrower who is a person" in w for w in bad)
    low = [("company", RG.NOT_HELD, False, "not printed", False)] * 30 + [("not read", None, True, "not printed", False)] * 10
    low = check.failed(check.figures(rows, taken=ok + low))
    assert any("name their lender" in w for w in low) and any("day of entry" in w for w in low) and any("possession lenders" in w for w in low)
    assert check.failed(check.figures(rows + [("2016-gn9", "Unclaimed Property", "not read")], taken=ok)) == []


# --- the Registrar's other ot notices (every name, number and address invented) -------------

RECTIFY = ("I intend to rectify the New Zealand Register of Companies in terms of section 360A(1)(a) of the Companies Act 1993 "
           "in relation to the following companies on the application of the following persons, by deleting incorrect documents "
           "and otherwise adjusting the Register.ABLE WIDGETS LIMITED (1234567) – rectification will be by the following: Remove "
           "the particulars of director dated 3 October 2019 that Annabel Mary Example was appointed as director. The effect being "
           "Robert James Sample remains the sole shareholder, of 12 Sample Street, Exampleton 9999. (Application by Annabel Mary "
           "Example) BAKER (2019) LIMITED (in liquidation) (7654321) – to remove a change of registered office address to 3 Sample "
           "Road, Exampleton. (Application by Cobalt Lawyers Limited) Any person who wishes to object must do so by 7 October 2024 "
           "being not less than 20 working days after the date of this notice. Dated this 9th day of September 2024.")
GIVEN = ("Annabel", "Mary", "Robert", "James", "Sample Street", "Sample Road", "Exampleton", "9999")


def test_a_rectification_keeps_each_company_and_its_people_by_initials_and_never_an_address():
    assert CA.Rectification.recognise("ot", "Notice of Intention to Correct Register", RECTIFY)
    r = CA.Rectification.read("Notice of Intention to Correct Register", RECTIFY)
    assert [(c.name, c.number) for c in r.companies] == [("ABLE WIDGETS LIMITED", "1234567"), ("BAKER (2019) LIMITED", "7654321")]
    a, b = r.companies
    assert a.people == "A. M. Example; R. J. Sample" and a.party == "A. M. Example" and a.ground == "director; shareholding"
    assert b.people is None and b.party == "Cobalt Lawyers Limited" and b.ground == "address"
    assert (r.event_on, r.event_basis, r.statute, r.unread) == ("2024-10-07", "objections by", "Companies Act 1993 s 360A(1)(a)", [])
    assert not [w for w in GIVEN if w in repr(r)]
    assert CA.initials("Ana van der Example") == "A. van der Example" and CA.initials("J. M. Example") == "J. M. Example"


def test_an_amalgamation_marks_the_company_that_continues_and_a_transfer_says_where_it_goes():
    r = CA.Amalgamation.read("ABLE HOLDINGS LIMITED and BAKER LIMITED", "Public Notice of Amalgamation Proposal Pursuant to Section "
                             "221(4)(b) of the Companies Act 1993 It is proposed that Able Holdings Limited and Baker Limited amalgamate. "
                             "On amalgamation, Baker Limited will continue as the amalgamated company. Copies of the amalgamation proposal "
                             "are available at Level 1, 2 Sample Street, Exampleton. Dated 1 May 2020.")
    assert [(c.name, c.role) for c in r.companies] == [("ABLE HOLDINGS LIMITED", "amalgamating company"), ("BAKER LIMITED", "amalgamated company")]
    assert r.unread == [] and "Sample" not in repr(r)
    t = CA.TransferOut.read("Cobalt Pacific Limited", "Public Notice of Intention to Transfer Registration of Company to Other "
                            "Jurisdiction. Cobalt Pacific Limited hereby gives notice that after the 3rd day of June 2021 it intends to "
                            "apply under section 343 of the Companies Act 1993 to be removed from the New Zealand Register in connection "
                            "with becoming incorporated under the law in force in the British Virgin Islands. Dated 1 May 2021.")
    assert [c.name for c in t.companies] == ["Cobalt Pacific Limited"] and t.ground == "British Virgin Islands"
    assert (t.event_on, t.event_basis) == ("2021-06-03", "applies after")
    assert not CA.Amalgamation.recognise("ot", "Notice of Intention to Restore Companies", "proposes to restore the following")
    assert not CA.Rectification.recognise("ds", "Notice of Intention to Correct Register", "")


def test_the_check_floors_the_ot_kinds_and_a_kind_titled_by_its_companies_is_seen_by_its_rows():
    rows = _closed_years() + [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
                              ("2016-ot5", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION)]
    assert any("2016-ot97" in w for w in check.failed(check.figures(rows + [("2016-ot97", "Notice of Intention to Correct Register", "not read")])))
    assert check.failed(check.figures(rows + [("2016-ot99", "Notice of Intention to Restore Company and to Correct the Register",
                                               "gazette-restoration-notice")])) == []
    joined = {"transfer out": {RG.NAME: 95, RG.NOT_HELD: 5}, "rectification": {RG.NUMBER: 70, RG.NUMBER_NAME_DIFFERS: 30}}
    why = check.failed(check.figures(rows, company_joined=joined))
    assert not [w for w in why if "transfer out" in w or "section ot" in w] and any("printed company numbers" in w for w in why)


# --- society and trust board dissolutions (is, ct; every name invented) ----------------------

def test_a_dissolution_list_cuts_at_each_number_and_drops_the_old_office_letters():
    r = DS.read("Dissolution of Incorporated Societies", "Section 28(1) of the Incorporated Societies Act 1908 The Registrar of "
                "Incorporated Societies is satisfied that these societies are no longer carrying on their operations and hereby "
                "declares them to be dissolved:ABLE TENNIS CLUB INCORPORATED 1234567.Baker Society (N.Z.) Inc. 765432.COBALT "
                "CLUB INCORPORATED AK. I.S. 222333.Dated this 3rd day of May 2021. Ann Example, Assistant Registrar of "
                "Incorporated Societies.")
    assert [(c.name, c.number) for c in r.companies] == [("ABLE TENNIS CLUB INCORPORATED", "1234567"),
                                                         ("Baker Society (N.Z.) Inc", "765432"), ("COBALT CLUB INCORPORATED", "222333")]
    assert (r.action, r.statute, r.unread) == ("dissolution", "Incorporated Societies Act 1908 s 28(1)", [])


def test_a_revocation_dates_each_body_and_a_list_with_no_numbers_is_cut_by_its_days():
    r = DS.read("Revocation of Dissolution of Incorporated Societies", "The Registrar is satisfied that the dissolution of these "
                "societies ought to be revoked and has declared accordingly: DELTA CLUB INCORPORATED (3 May 2004). ECHO SOCIETY "
                "INCORPORATED (12 June 2005). With this publication these societies are revived. Dated this 1st day of May 2010.")
    assert [(c.name, c.number, c.event_on) for c in r.companies] == [("DELTA CLUB INCORPORATED", None, "2004-05-03"),
                                                                     ("ECHO SOCIETY INCORPORATED", None, "2005-06-12")]
    assert (r.action, r.event_basis) == ("revocation of dissolution", "dissolved on")
    assert DS.recognise("ct", "Dissolution of Charitable Trust Boards", "") and not DS.recognise("ot", "Dissolution of X", "")
    assert not DS.recognise("is", "Notice of Direction for the Disposition of Surplus Assets of a Dissolved Society", "")
    assert not DS.recognise("ct", "Notice of Application for Approval of a Scheme", "")


# --- bankruptcies (every name and address invented) ----------------------------------

def test_the_older_adjudication_list_reads_people_by_day_and_keeps_every_address_apart():
    t = ("The following persons were adjudicated bankrupt on the dates and times below:9 May 2004EXAMPLE, Ann Bea, sales "
         "assistant, of 12 Sample Street, Exampletown, formerly of 3 Other Road, Town, at 10.30 a.m.SAMPLE, Bob and SAMPLE, "
         "Cara, farmers, of R.D. 2, Exampletown, at 11.00 a.m.10 May 2004LANE, Dee, of 4 Sample Avenue, Town")
    assert BK.kind_of("ba", "In Bankruptcy", t) == BK.LIST and BK.kind_of("al", "In Bankruptcy", t) is None
    r = BK.read(BK.LIST, "In Bankruptcy", t)
    got = [(p.surname, p.given_names, p.occupation, p.event_on, p.event_at) for p in r.persons]
    assert got == [("EXAMPLE", "Ann Bea", "sales assistant", "2004-05-09", "10.30 a.m"),
                   ("SAMPLE", "Bob", "farmers", "2004-05-09", "11.00 a.m"), ("SAMPLE", "Cara", "farmers", "2004-05-09", "11.00 a.m"),
                   ("LANE", "Dee", None, "2004-05-10", None)]
    assert r.persons[0].address == "12 Sample Street, Exampletown" and r.persons[0].formerly == "3 Other Road, Town"
    assert r.unread == []


def test_the_newer_lists_cut_between_endings_and_a_name_that_reads_as_an_address_is_set_aside():
    t = ("The Official Assignee advises the following no asset procedures:Example, Ann (also known as Sample, Ann), 12 "
         "Sample Street, Town – 9 May 2012.Sample, Bob – 3 Other Road, Town – 10 May 2012.Sample Street, Exampletown, "
         "Town – 11 May 2012.Lane, Cara Dee, 4 Sample Avenue, Town – 12 May 2012.")
    assert BK.kind_of("ba", "No Asset Procedures", t) == BK.NAP
    r = BK.read(BK.NAP, "No Asset Procedures", t)
    assert [(p.surname, p.given_names, p.also_known_as, p.event_on) for p in r.persons] == [
        ("Example", "Ann", "Sample, Ann", "2012-05-09"), ("Sample", "Bob", None, "2012-05-10"), ("Lane", "Cara Dee", None, "2012-05-12")]
    assert r.persons[1].address == "3 Other Road, Town" and r.kind == "no asset procedure"
    assert [w for p, w in r.unread] == [BK.ADDRESSY]
    assert [(p, k) for p, k, _ in r.private] == [("after person 2", "a record not cut")] and \
        "Sample Street, Exampletown" in r.private[0][2], "the record set aside is kept whole privately (ruling 142)"


def test_an_annulment_names_its_person_and_the_reading_withholds_them_on_every_earlier_row():
    t = ("Notice of Annulment of Adjudication Pursuant to section 309(1)(a) of the Insolvency Act 2006 The adjudication of "
         "bankruptcy, made on 9 May 2010, of EXAMPLE, Ann Bea, of 12 Sample Street, Exampletown, was annulled by order of "
         "the High Court at Auckland on 3 June 2011.")
    assert BK.kind_of("ba", "Notice of Annulment of Adjudication", t) == BK.NOTICE
    r = BK.read(BK.NOTICE, "Notice of Annulment of Adjudication", t)
    assert r.kind == "annulment" and [(p.surname, p.given_names) for p in r.persons] == [("EXAMPLE", "Ann Bea")]
    assert r.persons[0].address == "12 Sample Street, Exampletown" and r.court == "High Court at Auckland"
    lines = [{"article": "a1", "notice": "2010-ba5", "title": "Bankruptcies", "published_on": "2010-05-20", "url": "u",
              "text": "The Official Assignee advises the following bankruptcies:Example, Ann Bea, 12 Sample Street, Town – 9 May "
                      "2010.Sample, Bob, 3 Other Road, Town – 9 May 2010."},
             {"article": "a2", "notice": "2011-ba7", "title": "Notice of Annulment of Adjudication", "published_on": "2011-06-10",
              "url": "u", "text": t}]
    data = "\n".join(json.dumps(l) for l in lines).encode()
    res = read.read(data, "0" * 64)
    by = {(b["filed"]["notice"], b["filed"]["surname"]): b["filed"]["withheld_by"] for b in res.bankruptcies}
    assert by == {("2010-ba5", "Example"): "2011-ba7", ("2010-ba5", "Sample"): None, ("2011-ba7", "EXAMPLE"): "2011-ba7"}
    assert {k for k, a, f in res.bankruptcy_addresses} == {b["key"] for b in res.bankruptcies}
    assert "Sample Street" not in json.dumps([b["filed"] for b in res.bankruptcies])


# --- appointments (every name invented) -----------------------------------------------

def test_an_appointment_reads_body_term_and_each_appointee_and_keeps_where_they_live_privately():
    t = ("Pursuant to section 28 of the Example Act 2004, Her Excellency the Governor-General, acting on the advice of the "
         "Minister, has been pleased to appoint Ann Bea Example, of Exampletown, as a member and Deputy Chairperson; Dr Bob "
         "Sample, of Town, as a member; and The Honourable Cara Dee Example as Chairperson, for a term commencing on 1 July "
         "2016 and expiring on 30 June 2019. Dated at Wellington this 3rd day of June 2016.")
    assert AP.recognise("go", "Appointment of Members to the Example Board", t) and not AP.recognise("al", "Appointment of Members", t)
    r = AP.read("Appointment of Members to the Example Board", t)
    assert (r.body, r.by_whom, r.statute, r.starts_on, r.ends_on) == (
        "Example Board", "Governor-General", "Example Act 2004 s 28", "2016-07-01", "2019-06-30")
    assert [(p.name, p.role) for p in r.people] == [("Ann Bea Example", "a member and Deputy Chairperson"),
                                                    ("Dr Bob Sample", "a member"), ("The Honourable Cara Dee Example", "Chairperson")]
    assert "Exampletown" not in repr(r.people) and r.unread == []
    assert r.private == [("appointee 1", "where the appointee lives", "of Exampletown"),
                         ("appointee 2", "where the appointee lives", "of Town")], "kept for the private twin (ruling 142)"
    first = AP.read("Appointment to the Example Authority", "Pursuant to section 9 of the Example Act 2000, the Minister has "
                    "appointed to the Example Authority Board Ann Example and Bob Sample as members for a term of three years.")
    assert [p.name for p in first.people] == ["Ann Example", "Bob Sample"] and first.by_whom == "a Minister"
    role = AP.read("Appointment to the Example Board", "The Minister hereby appoints a commissioner for the Example Board.")
    assert role.people == [] and [w for p, w in role.unread] == ["the notice names no appointee the reader can take"]


def test_appointees_whose_lines_the_old_capture_ran_together_are_read_one_by_one():
    # the old estate stored a notice's lines with nothing between them (card: appointees run together, 3 December 2026)
    glued = ("Pursuant to section 9 of the Example Act 2000, the Minister has been pleased toappointAnn Bea Example of "
             "ExampletownBob Sample of Othertown as members of the Example Board for a term of three years.")
    r = AP.read("Appointment of Members to the Example Board", glued)
    assert [p.name for p in r.people] == ["Ann Bea Example", "Bob Sample"]
    assert "Exampletown" not in repr(r.people) and "Othertown" not in repr(r.people)
    assert AP.unglue("Ann McDonald and Bo MacKenzie, PhD") == "Ann McDonald and Bo MacKenzie, PhD", "a surname's own capital"
    assert AP.unglue("appointDr.Ann Example") == "appoint\nDr. Ann Example"
    # a name glued to the words that join it to its office (5 December 2026: "Heathto"); a name that ends so is whole
    assert [p.name for p in AP.read("Appointment of a Judge", "has been pleased to appoint The Honourable Ann Bea "
                                    "Exampleto be a Judge of the High Court.").people] == ["The Honourable Ann Bea Example"]
    assert AP.unglue("appoint Bob Sampleas a member and Cara Sampleto the board") == \
        "appoint Bob Sample as a member and Cara Sample to the board"
    for whole in ("appoint Ann Thomas a member", "appoint Bo Pinto a member", "appoint Mrs Cara Maniapoto as commissioner",
                  "appoint Ann Exampleto act"):
        assert AP.unglue(whole) == whole, whole
    provisions = AP.read("Appointment to the Example Board", "The Minister hereby reappoints: Ann Example 9(1)(a) Bob Sample "
                         "9(1)(b) as members of the Example Board for terms of office expiring on 1 May 2020.")
    assert [p.name for p in provisions.people] == ["Ann Example", "Bob Sample"]
    table = AP.read("Appointment of Members of Conservation Boards", "The Minister hereby appoints the persons named "
                    "hereunder as members of the specified boards for a term commencing on 1 July 2000:\nExample "
                    "Conservation Board Member appointed Residence\nAnn Example Exampletown\nBob Sample Othertown")
    assert table.people == [], "a table's rows print where each member lives: never read into a name"


def test_the_ratchets_fail_a_lane_that_loses_what_it_read_or_held_and_a_section_no_family_names():
    rows = _closed_years() + [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
                              ("2016-ot5", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION)]
    f = check.figures(rows)
    assert check.failed(f) == []
    assert f["sections"]["go"] == (1, 1) and f["sections"]["al"][0] == check.CLOSED_TO - check.CLOSED_FROM + 1
    lost = check.ratchets(f)
    assert any("a notice once held was lost" in w for w in lost), "a sample is never ratcheted: the floor is the whole lane's"
    fewer = check.figures(rows + [(f"2016-go{n}", "Notice", "not read") for n in range(10, 20)])
    assert any(w.startswith("section go:") for w in check.ratchets(fewer))
    assert any("2026-zz4" in w or "section zz" in w for w in check.failed(check.figures(rows + [("2026-zz4", "Notice", "not read")])))
    floors = {k: (100, 100) for k in check.SECTION_FLOOR}
    whole = {"numbering": {2000: (check.CLOSED_HELD_FLOOR, check.CLOSED_HELD_FLOOR)}, "sections": floors}
    assert check.ratchets(whole) == []


def test_the_appointments_outside_check_wants_honourable_appointees_to_be_members():
    rows = _closed_years() + [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
                              ("2016-ot5", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION),
                              ("2022-go8", "Appointment to the Example Board", check.APPOINTMENT)]
    members = ["Example, Ann", "Bob Sample"]
    ok = [("2022-go8", "The Honourable Ann Example", "Minister"), ("2022-go9", "The Honourable Bob Sample", None),
          ("2022-go9", "The Honourable Cy Judge", "a Judge of the High Court"), ("2019-go9", "The Honourable Di Other", None)]
    assert check.failed(check.figures(rows, appointees=ok, members=members)) == []
    bad = ok + [("2022-go7", "The Honourable Di Other", None)]
    assert any("Members of Parliament" in w for w in check.failed(check.figures(rows, appointees=bad, members=members)))
    assert any("2022-go3" in w for w in check.failed(check.figures(rows + [("2022-go3", "Appointment of a Member", "not read")])))
    assert check.failed(check.figures(rows, tables={"rows": 10, "named_elsewhere": 8})) == []
    assert any("printed celebrant tables" in w for w in check.failed(check.figures(rows, tables={"rows": 10, "named_elsewhere": 6})))


# --- the filled sample ---------------------------------------------------------------

def _schema() -> str:
    for base in (os.environ.get("CLAUDE_PROJECT_DIR"), REPO):
        try:
            with open(os.path.join(base or "", ".scope"), encoding="utf-8") as f:
                for line in f:
                    if line.startswith("name:"):
                        return sample.scratch_name(line.split(":", 1)[1].strip())
        except OSError:
            continue
    return "scratch_gate_gazette"


@pytest.fixture(scope="module")
def filled():
    if os.environ.get("QV4_NO_DB") or not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no sample database environment here (QV4_NO_DB, or no credential file)")
    schema = _schema()
    sample.fill_schema(schema, lambda: db.connect(db.OWNER_KEY, "querynz_v4_sample"), REPO, log=lambda *a: None)
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as conn:
        def q(sql):
            cur = conn.execute(sql)
            return [dict(zip([d[0] for d in cur.description], r)) for r in cur]
        yield {"schema": schema, "conn": conn,
               "notices": q(f"SELECT * FROM {schema}.gazette_notices ORDER BY key"),
               "celebrants": q(f"SELECT * FROM {schema}.gazette_celebrants ORDER BY key"),
               "aside": q(f"SELECT * FROM {schema}.gazette_set_aside"),
               "private": q(f"SELECT key FROM {schema}_private.gazette_celebrant_addresses"),
               "prohibitions": q(f"SELECT * FROM {schema}.gazette_prohibitions ORDER BY key"),
               "prohibition_private": q(f"SELECT key, formerly FROM {schema}_private.gazette_prohibition_addresses"),
               "liquidations": q(f"SELECT * FROM {schema}.gazette_liquidations ORDER BY key"),
               "liquidators": q(f"SELECT * FROM {schema}.gazette_liquidators ORDER BY key"),
               "company_notices": q(f"SELECT * FROM {schema}.gazette_company_notices ORDER BY key"),
               "bankruptcies": q(f"SELECT * FROM {schema}.gazette_bankruptcies ORDER BY key"),
               "appointments": q(f"SELECT * FROM {schema}.gazette_appointments ORDER BY key"),
               "possessions": q(f"SELECT * FROM {schema}.gazette_possessions ORDER BY key"),
               "possession_private": q(f"SELECT key, mortgagee IS NOT NULL AS lender, mortgagor IS NOT NULL AS borrower, "
                                       f"property IS NOT NULL AS property, registration IS NOT NULL AS registration "
                                       f"FROM {schema}_private.gazette_possession_details"),
               "bankruptcy_private": q(f"SELECT key, address IS NOT NULL AS a, formerly IS NOT NULL AS f "
                                       f"FROM {schema}_private.gazette_bankruptcy_addresses"),
               "uncut": q(f"SELECT key, col FROM {schema}_private.gazette_uncut")}


def test_every_listed_notice_is_held_once_and_the_second_capture_is_a_catch_log_line(filled):
    from registers.gazette import sample as S
    listed = S.notices_of(sample.read_list(os.path.join(LANE, "sample.list")))
    assert {n["notice"] for n in filled["notices"]} == listed
    assert sum(1 for a in filled["aside"] if "captured twice" in a["reason"]) == 1


def test_each_case_reads_as_its_comment_says(filled):
    by = {n["notice"]: n for n in filled["notices"]}
    assert by["2004-go1177"]["status"] == "set aside" and by["2014-go6947"]["status"] == "set aside"
    assert by["2018-ba414"]["format"] == check.BANKRUPTCY[2] and by["2002-is8379"]["format"] == "gazette-society-dissolution"
    assert by["2025-al4914"]["format"] == check.LIQUIDATION
    assert by["2003-go5183"]["format"] == "not read"
    shapes = {}
    for c in filled["celebrants"]:
        shapes.setdefault(c["notice"], set()).add(c["list_shape"])
    assert shapes["2016-go3394"] == {"stops"} and shapes["2007-go3988"] == {"address"}
    assert shapes["2024-go4242"] == {"chain"} and shapes["2022-go134"] == {"chain"} and shapes["2025-go486"] == {"marked"}
    assert {c["action"] for c in filled["celebrants"] if c["notice"] == "2013-go541"} == {"annual list"}
    for n in by.values():
        assert n["records"] == sum(1 for c in filled["celebrants"] + filled["prohibitions"] + filled["liquidations"]
                                   + filled["company_notices"] + filled["bankruptcies"] + filled["appointments"]
                                   + [p for p in filled["possessions"] if p["mortgagee_kind"] != "not read"]
                                   if c["notice"] == n["notice"])


def test_an_address_is_private_and_no_published_row_carries_one(filled):
    addressed = {c["key"] for c in filled["celebrants"] if c["list_shape"] == "address"}
    assert addressed and addressed <= {p["key"] for p in filled["private"]}
    assert all(c["organisation"] is None for c in filled["celebrants"] if c["key"] in addressed)
    assert not set(filled["celebrants"][0]) & {"address", "text"}
    assert "text" not in filled["notices"][0]


def test_every_row_keeps_the_row_contract(filled):
    today = dt.date.today()
    for t in ("notices", "celebrants", "prohibitions", "liquidations", "liquidators"):
        for r in filled[t]:
            row = {k: r[k] for k in ("key", "document", "page", "place", "reader", "profile", "profile_version", "read_from")}
            row["loaded_at"] = r["loaded_at"].isoformat()
            row["filed"] = {k: (v.isoformat() if v else None) for k, v in r.items() if k.endswith("_on")}
            assert rowcontract.validate(row, today) == [], (t, r["key"])


def test_the_outside_check_reads_every_numbered_celebrant_notice_in_the_sample(filled):
    f = check.figures([(n["notice"], n["title"], n["format"]) for n in filled["notices"]])
    assert f["celebrants"] and all(c["not_recognised"] == [] for c in f["celebrants"].values())


def test_the_published_views_build_on_the_lane_s_tables(filled):
    from registers.gazette import load as L
    schema, conn = filled["schema"], filled["conn"]
    conn.execute(L.sql("publish.sql", schema, shared=True).replace("pub.", f"{schema}.gazette_pub_"))
    n = conn.execute(f"SELECT count(*) FROM {schema}.gazette_pub_gazette_celebrants").fetchone()[0]
    cols = [d[0] for d in conn.execute(f"SELECT * FROM {schema}.gazette_pub_gazette_notices LIMIT 0").description]
    conn.rollback()
    assert n == len(filled["celebrants"]) and "text" not in cols and "old_type" not in cols


def test_each_prohibition_case_reads_as_its_comment_says(filled):
    by = {}
    for p in filled["prohibitions"]:
        by.setdefault(p["notice"], []).append(p)
    notice = {n["notice"]: n for n in filled["notices"]}
    listed = [n for n, x in notice.items() if x["format"] == check.PROHIBITION]
    assert len(listed) == 14 and all(notice[n]["status"] == "read" for n in listed)
    assert len(by["2001-ot4091"]) == 2 and len(by["2025-ot2761"]) == 2 and "2026-ot144" not in by
    assert by["2020-ot2060"][0]["permanent"] and by["2020-ot2060"][0]["action"] == "court order"
    assert by["2025-ot2761"][0]["action"] == "banning order"
    assert by["2003-ot2411"][0]["starts_basis"] == "date of the notice" and by["2009-ot3019"][0]["dated_on"]
    assert by["2007-ot3193"][0]["also_known_as"]
    assert [(p["superseded_by"], p["superseded_how"]) for p in by["2018-ot756"]] == [("2018-ot1357", "revoked and replaced")]
    assert [(p["superseded_by"], p["superseded_how"]) for p in by["2021-ot4635"]] == [("2024-ot3010", "varied")]
    assert [(p["superseded_by"], p["superseded_how"]) for p in by["2026-ot41"]] == [("2026-ot144", "revoked")]
    assert notice["2026-ot144"]["supersedes"] == "2026-ot41" and by["2024-ot3010"][0]["action"] == "variation"
    assert all(p["named_twice"] for ps in by.values() for p in ps)


def test_a_prohibited_person_s_address_is_private_and_a_revoked_person_is_not_published(filled):
    keys = {p["key"] for p in filled["prohibitions"]}
    priv = {p["key"]: p["formerly"] for p in filled["prohibition_private"]}
    assert keys == set(priv) and any(priv.values())
    assert not set(filled["prohibitions"][0]) & {"address", "text"}
    from registers.gazette import load as L
    schema, conn = filled["schema"], filled["conn"]
    conn.execute(L.sql("publish.sql", schema, shared=True).replace("pub.", f"{schema}.gazette_pub_"))
    shown = {n: (name is not None, how) for n, name, how in conn.execute(
        f"SELECT notice, name, superseded_how FROM {schema}.gazette_pub_gazette_prohibitions "
        "WHERE notice IN ('2026-ot41', '2018-ot756', '2021-ot4635')").fetchall()}
    conn.rollback()
    # ruling 142: a revoked notice's person is shown with the revocation as the flag, never blanked
    assert all(named for named, _ in shown.values()), "a revoked person's name is kept in the view"
    assert shown["2026-ot41"][1] and shown["2018-ot756"][1] and shown["2021-ot4635"][1] not in ("revoked", "revoked and replaced")


def test_the_outside_check_passes_on_the_sample_s_prohibitions(filled):
    rows = [(n["notice"], n["title"], n["format"]) for n in filled["notices"]]
    acted = [(n["notice"], n["supersedes"]) for n in filled["notices"] if n["supersedes"]]
    marked = {p["notice"] for p in filled["prohibitions"] if p["superseded_by"]}
    p = check.figures(rows, acted, marked)["prohibitions"]
    assert p["read"] == 14 and p["titled_not_read"] == [] and p["named_not_held_or_read"] == [] and p["named_not_marked"] == []


def test_each_liquidation_case_reads_as_its_comment_says(filled):
    notice = {n["notice"]: n for n in filled["notices"]}
    cos, lqs = {}, {}
    for c in filled["liquidations"]:
        cos.setdefault(c["notice"], []).append(c)
    for x in filled["liquidators"]:
        lqs.setdefault(x["notice"], []).append(x)
    al = [n for n in notice if "-al" in n]
    assert len(al) == 17 and all(notice[n]["format"] == check.LIQUIDATION for n in al)
    assert notice["2008-al1658"]["status"] == "read" and len(cos["2008-al1658"]) == 1 and "(" not in cos["2008-al1658"][0]["company"]
    assert notice["2023-al2971"]["status"] == notice["2004-al5366"]["status"] == "read, part set aside"
    assert {c["shape"] for c in cos["2021-al1462"] + cos["2014-al776"]} == {"list"}
    assert all(c["date_basis"] == "list date" for c in cos["2021-al1462"] + cos["2014-al776"])
    assert len(cos["2015-al5604"]) > 1 and all(c["appointed_on"] and c["appointed_at"] for c in cos["2015-al5604"])
    assert cos["2000-al3116"] and len(cos["2001-al3161"]) > 1 and " AND " in cos["2012-al2125"][0]["company"].upper()
    assert any(x["named_in_body"] == "surname" for x in lqs["2010-al6298"])
    assert any(x["name"].isupper() for x in lqs["2025-al3664"])
    assert {x["role"] for x in lqs["2026-al5824"]} == {"named as appointed"} and "2023-al2971" not in lqs
    assert cos["2021-al1257"][0]["corrigendum"] and cos["2009-al6197"][0]["appointed_by"] == "court"
    assert cos["2022-al3874"][0]["appointed_by"] == "board" and cos["2023-al647"][0]["company_number"]
    assert any(a["stage"] == "liquidations" and "2004-al5366" in a["item"] for a in filled["aside"])


def test_no_liquidation_row_carries_an_address_and_the_check_passes_on_the_sample(filled):
    assert not set(filled["liquidations"][0]) & {"address", "text", "phone", "email"}
    assert not set(filled["liquidators"][0]) & {"address", "text", "phone", "email"}
    f = check.figures([(n["notice"], n["title"], n["format"]) for n in filled["notices"]])
    assert f["liquidations"]["filed"] == 17 and f["liquidations"]["not_read"] == []


def test_each_removal_and_winding_up_case_reads_as_its_comment_says(filled):
    notice = {n["notice"]: n for n in filled["notices"]}
    cos = {}
    for c in filled["company_notices"]:
        cos.setdefault(c["notice"], []).append(c)
    for code, (sec, profile, floor) in ((c, v) for c, v in check.COMPANY.items()):
        held = [n for n in notice if any(f"-{c}" in n for c in check.codes(sec))
                and (code not in check.TITLED or check.TITLED[code](notice[n]["title"]))]
        assert all(notice[n]["format"] == profile for n in held)
        assert any(n["format"] == profile for n in notice.values()), profile     # a kind titled by its companies' names is held too
    assert [c["action"] for c in cos["2009-ds4850"]] == ["liquidation completed"] * 2
    assert cos["2009-ds4850"][0]["ground"] == "liquidation completed" and cos["2009-ds4850"][0]["by_whom"] == "liquidator"
    assert cos["2020-ds1992"][0]["by_whom"] == "director" and cos["2020-ds1992"][0]["company_number"]
    assert (cos["2000-ds5347"][0]["by_whom"], cos["2000-ds5347"][0]["ground"]) == ("shareholder", "ceased business")
    assert notice["2026-ds1418"]["status"] == "set aside" and "2026-ds1418" not in cos
    assert notice["2025-ds6436"]["status"] == "read, part set aside" and len(cos["2025-ds6436"]) > 10
    assert cos["2018-ds3187"][0]["action"] == "restoration"
    assert {c["shape"] for c in cos["2017-ds5980"]} == {"list"} and not any(c["company_number"] for c in cos["2017-ds5980"])
    assert len(cos["2018-ds2319"]) > 3 and all(c["company_number"] for c in cos["2018-ds2319"])
    assert all(c["event_basis"] == "objections by" and c["event_on"] for c in cos["2017-ds5980"] + cos["2018-ds2319"])
    for n in ("2004-aw5582", "2008-aw1458", "2021-aw801"):
        c = cos[n][0]
        assert c["kind"] == "winding-up application" and c["court"] and c["filed_on"] and c["event_basis"] == "hearing"
        assert c["party"]
    assert cos["2008-aw1889"][0]["party"] is None
    assert [(c["kind"], c["action"], c["shape"]) for c in cos["2021-cb10"]] == [
        ("overseas company", "ceasing to carry on business", "notice")]
    assert len(cos["2003-ot1127"]) > 5 and all(c["company_number"] and c["kind"] == "restoration" for c in cos["2003-ot1127"])
    assert cos["2022-ot1005"] and all(c["event_basis"] == "objections by" for c in cos["2022-ot1005"])
    assert len(cos["2021-is1244"]) > 3 and {(c["kind"], c["action"]) for c in cos["2021-is1244"]} == {("dissolution", "dissolution")}
    assert all(c["company_number"] and c["register_match"] for c in cos["2021-is1244"])
    assert {c["action"] for c in cos["2002-is8379"]} == {"revocation of dissolution"} and cos["2002-ct1324"]
    assert len(cos["2017-cb4477"]) > 3 and {(c["action"], c["by_whom"]) for c in cos["2017-cb4477"]} == {("intention to remove", "Registrar")}
    assert any(a["stage"] == "winding-up application" and "2008-aw1889" in a["item"] for a in filled["aside"])
    assert not set(filled["company_notices"][0]) & {"address", "text", "phone", "email"}
    assert [c["action"] for c in cos["2008-ar2467"]] == ["ceased to act"] * 2
    assert cos["2000-ar1621"][0]["by_whom"] not in (None, "court", "security instrument")
    assert cos["2000-ar4936"][0]["people"] == 2 and cos["2000-ar4936"][0]["by_whom"] == "security instrument"
    assert cos["2000-ar2556"] and cos["2013-ar2626"][0]["action"] == "appointment; ceased to act"
    assert notice["2015-ar86"]["status"] == "set aside" and "2015-ar86" not in cos
    assert cos["2007-ar826"][0]["by_whom"] == "court"
    assert [cos[n][0]["action"] for n in ("2002-md818", "2004-md5626", "2008-md2017", "2009-md4962")] == [
        "creditors to prove", "meeting of creditors", "watershed meeting", "dividend"]
    assert cos["2002-md818"][0]["event_basis"] == "claims by" and cos["2004-md5626"][0]["event_at"]
    assert cos["2010-aa6416"][0]["action"] == "appointment of administrators" and cos["2022-aa13"][0]["people"] == 2
    assert cos["2013-aa1428"][0]["action"] == "watershed meeting" and cos["2024-aa2898"][0]["action"] == "deed of company arrangement"


def test_each_bankruptcy_case_reads_as_its_comment_says_and_no_address_is_published(filled):
    notice = {n["notice"]: n for n in filled["notices"]}
    ppl = {}
    for b in filled["bankruptcies"]:
        ppl.setdefault(b["notice"], []).append(b)
    assert all(notice[n]["format"] in check.BANKRUPTCY for n in notice if "-ba" in n)
    assert notice["2018-ba414"]["status"] == "read" and ppl["2018-ba414"][0]["kind"] == "annulment"   # set aside until 30 November 2026
    assert ppl["2018-ba414"][0]["withheld_by"] == "2018-ba414"
    assert ppl["2000-ba5766"][0]["withheld_by"] == "2000-ba5766" and ppl["2000-ba5766"][0]["kind"] == "annulment"
    assert ppl["2000-ba5071"][0]["occupation"] and len(ppl["2000-ba5451"]) == 3
    assert {b["kind"] for b in ppl["2014-ba250"]} == {"adjudication"} and len(ppl["2014-ba250"]) >= 3
    assert {b["kind"] for b in ppl["2008-ba1160"] + ppl["2018-ba2005"]} == {"no asset procedure"}
    assert all(b["event_on"] for b in ppl["2014-ba250"] + ppl["2008-ba1160"] + ppl["2018-ba2005"])
    annul = ppl["2002-ba3634"][0]
    assert annul["kind"] == "annulment" and annul["withheld_by"] == "2002-ba3634"
    assert ppl["2015-ba2664"][0]["kind"] == "discharge"
    private = {p["key"]: p for p in filled["bankruptcy_private"]}
    assert private[ppl["2000-ba5071"][0]["key"]]["f"]
    assert not set(filled["bankruptcies"][0]) & {"address", "formerly", "text"}
    with filled["conn"].cursor() as cur:
        cur.execute(f"CREATE TEMP VIEW pub_b AS {open(os.path.join(REPO, 'registers/gazette/publish.sql')).read().split('CREATE OR REPLACE VIEW pub.gazette_bankruptcies AS')[1].split(';')[0].replace('gazette.bankruptcies', filled['schema'] + '.gazette_bankruptcies')}")
        cur.execute("SELECT surname IS NOT NULL, given_names IS NOT NULL, withheld_by IS NOT NULL FROM pub_b "
                    "WHERE notice = '2002-ba3634'")
        assert cur.fetchall() == [(True, True, True)], "an annulled bankrupt's name is kept, flagged (ruling 142)"


def test_each_appointment_case_reads_as_its_comment_says(filled):
    notice = {n["notice"]: n for n in filled["notices"]}
    ppl = {}
    for a in filled["appointments"]:
        ppl.setdefault(a["notice"], []).append(a)
    one = ppl["2013-go3998"][0]
    assert one["by_whom"] == "Governor-General" and one["starts_on"] and one["ends_on"] and one["body"]
    assert ppl["2025-go1725"][0]["by_whom"] == "a Minister" and ppl["2001-vr3940"]
    assert notice["2020-vr2940"]["status"] == "read, part set aside" and len(ppl["2018-go3750"]) == 3
    assert ppl["2023-vr1151"][0]["name"].startswith("The Honourable")
    assert notice["2011-go3789"]["status"] == "set aside" and "2011-go3789" not in ppl
    assert not set(filled["appointments"][0]) & {"address", "place_of_residence", "text"}


def test_each_possession_case_reads_as_its_comment_says_and_nothing_private_is_published(filled):
    by = {p["notice"]: p for p in filled["possessions"]}
    notice = {n["notice"]: n for n in filled["notices"]}
    assert by["2025-gn4818"]["asset"] == "goods" and by["2025-gn4818"]["entered_basis"] == "with effect from"
    assert by["2025-gn4818"]["mortgagee"] and by["2025-gn4818"]["mortgagee_number"]
    assert by["2001-gn8009"]["mortgagor_kind"] == "person" and by["2001-gn8009"]["mortgagor"] is None
    assert by["2017-gn5054"]["mortgagee"] is None or by["2017-gn5054"]["mortgagee_register_key"]
    assert by["2026-gn652"]["mortgagee_kind"] == "not read" and notice["2026-gn652"]["status"] == "set aside"
    assert by["2002-gn1558"]["action"] == "receipt of income" and by["2026-gn5382"]["mortgagor_kind"] == "company"
    assert not any(ch.isdigit() for ch in notice["2000-gn5377"]["title"])
    private = {p["key"]: p for p in filled["possession_private"]}
    assert private[by["2001-gn8009"]["key"]]["borrower"] and private[by["2025-gn4818"]["key"]]["registration"]
    assert not set(filled["possessions"][0]) & {"property", "registration", "address", "text"}


def test_each_ot_case_reads_as_its_comment_says_and_people_are_initials_only(filled):
    rows = {}
    for c in filled["company_notices"]:
        rows.setdefault(c["notice"], []).append(c)
    notice = {n["notice"]: n for n in filled["notices"]}
    rect = rows["2025-ot4755"]
    assert all(r["kind"] == "rectification" and r["company_number"] for r in rect) and any(r["people_named"] for r in rect)
    for r in filled["company_notices"]:
        for p in [x for x in (r["people_named"] or "").split("; ") if x]:
            assert CA.INITIALLED.fullmatch(p), r["key"]
    assert len(rows["2004-ot3433"]) >= 3 and notice["2001-ot6620"]["status"] == "set aside"
    assert [r["role"] for r in rows["2026-ot739"]].count("amalgamated company") == 1
    assert notice["2026-ot4909"]["status"] == "read, part set aside" and rows["2026-ot4909"]
    assert rows["2026-ot5669"][0]["kind"] == "transfer out" and rows["2026-ot5669"][0]["ground"]
    assert rows["2008-ot6435"][0]["kind"] == "deed of company arrangement"


# --- published text cut before any property it names (every name, number and address invented) -----------

def test_a_property_is_cut_from_the_text_and_a_highway_a_date_or_a_company_s_name_is_not():
    from registers.gazette import cut
    assert cut.public("Land Taken for Road at 12 Sample Street, Exampleton") == "Land Taken for Road"
    assert cut.public("Land Acquired, 12, 14 and 16 SAMPLE ROAD, Exampleton") == "Land Acquired"
    assert cut.public("Notice of Entry into Possession of the Property situated at 2/14A Sample Avenue") == \
        "Notice of Entry into Possession of the Property"
    assert cut.public("Land Taken in Lot 2 DP 12345, Exampleton") == "Land Taken in"
    assert cut.public("Declaring Land at 7 Sample, Exampleton to be Road") == "Declaring Land"
    assert cut.public("Example Holdings Limited, of 3 Sample Example") == "Example Holdings Limited"
    assert cut.public("12 Sample Street") == ""
    for kept in ("Land Acquired for State Highway 2 Sample Road, Exampleton District",
                 "12 SAMPLE STREET LIMITED (in liquidation)", "12 Sample Street Holdings (2005) Limited",
                 "Section 12 of the Companies Act 1993", "Resource Management Act 1991 Sample Road Order",
                 "Meeting at 10 am", "Notice as at 1 July 2024", "Classification Notice 2023 No AB12"):
        assert cut.public(kept) == kept and not cut.find(kept), kept


def test_every_published_text_is_cut_at_the_read_and_the_uncut_kept_for_the_private_table():
    export = _possession_export([("2024-ln1", "Land Taken for Road at 12 Sample Street, Exampleton", "Pursuant to section 20."),
                                 ("2024-ln2", "Land Acquired for State Highway 2 Sample Road", "Pursuant to section 20."),
                                 ("2012-gn1", "Notice of Entry into Possession of the Property at 2 Sample Avenue, Exampleton",
                                  PERSON)])
    res = read.read(export, "0" * 64)
    title = {n["filed"]["notice"]: n["filed"]["title"] for n in res.notices}
    assert title == {"2024-ln1": "Land Taken for Road", "2024-ln2": "Land Acquired for State Highway 2 Sample Road",
                     "2012-gn1": "Notice of Entry into Possession of the Property"}
    assert {(k, c) for k, c, v in res.uncut} == {("gazette/2024-ln1", "title"), ("gazette/2012-gn1", "title")}
    assert all("Sample" in v for k, c, v in res.uncut) and res.counts["cut"] == 2


def test_a_company_or_a_plaintiff_run_on_into_an_address_is_cut_and_a_list_of_names_too():
    from registers.gazette import cut
    res = read.Result(company_notices=[
        {"key": "gazette/2007-aw1/company/1", "filed": {"notice": "2007-aw1", "company": "EXAMPLE LIMITED at 12 Sample Street",
                                                        "party": "Ann Example, 3 Sample Road, Exampleton",
                                                        "people": ["A Example", "B Example of 4 Sample Lane"],
                                                        "event_on": "2007-01-02"}},
        {"key": "gazette/2007-ds1/company/1", "filed": {"notice": "2007-ds1", "company": "12 SAMPLE STREET LIMITED"}}])
    uncut = cut.rows(res)
    f = res.company_notices[0]["filed"]
    assert (f["company"], f["party"], f["people"]) == ("EXAMPLE LIMITED", "Ann Example", ["A Example", "B Example"])
    assert res.company_notices[1]["filed"]["company"] == "12 SAMPLE STREET LIMITED"
    assert sorted(c for k, c, v in uncut) == ["company", "party", "people"] and f["event_on"] == "2007-01-02"


def test_the_check_fails_on_a_published_text_that_names_a_property():
    rows = _closed_years() + [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
                              ("2016-ot5", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION)]
    clean = [("notices", "title", "2016-ln1", "Land Taken for Road"),
             ("company_notices", "company", "2016-ds1", "12 SAMPLE STREET LIMITED")]
    assert check.failed(check.figures(rows, texts=clean)) == []
    bad = check.failed(check.figures(rows, texts=clean + [("notices", "title", "2016-ln2", "Land at 12 Sample Street"),
                                                          ("company_notices", "party", "2016-aw3", "Ann Example, Lot 2 DP 12345")]))
    assert any(w.startswith("notices.title: 1 ") and "2016-ln2" in w for w in bad)
    assert any(w.startswith("company_notices.party: 1 ") and "2016-aw3" in w for w in bad)
    assert not any("Sample" in w or "12345" in w for w in bad)


def test_no_published_text_in_the_sample_names_a_property_and_the_cut_cases_read_as_their_comments_say(filled):
    from registers.gazette import cut
    for t in ("notices", "celebrants", "prohibitions", "liquidations", "liquidators", "company_notices", "bankruptcies",
              "appointments", "possessions"):
        for r in filled[t]:
            for col, v in r.items():
                if col not in cut.SKIP and isinstance(v, (str, list)):
                    assert not any(cut.find(x) for x in ([v] if isinstance(v, str) else v) if isinstance(x, str)), (t, col, r["notice"])
    uncut = {(k.split("/")[1], c) for k, c in ((u["key"], u["col"]) for u in filled["uncut"])}
    title = {n["notice"]: n["title"] for n in filled["notices"]}
    assert ("2026-ln978", "title") in uncut and title["2026-ln978"]
    assert ("2013-ds409", "title") in uncut and title["2013-ds409"] == ""
    assert ("2026-ds85", "company") in uncut and ("2007-aw4110", "party") in uncut
    assert not {n for n, c in uncut} & {"2025-ln1660", "2026-ds4648"}



def test_a_suppressed_notice_is_taken_by_its_flag_and_not_by_a_profile():
    """4 November 2026: a notice the Gazette suppresses is kept whole privately with its row flagged `suppressed`
    (ruling 142); two such `ba` notices held the load red as not taken by a bankruptcy profile."""
    from registers.gazette.read import SUPPRESSED
    good = _closed_years() + [("2016-go5", "Marriage Celebrants for 2016 Notice No. 2", check.CELEBRANT),
                              ("2016-ot5", "Notice Prohibiting Person From Managing Companies", check.PROHIBITION)]
    assert check.failed(check.figures(good + [("2012-ba4936", "", SUPPRESSED), ("2016-al9", "", SUPPRESSED)])) == []
    assert any("2012-ba4936" in w for w in check.failed(check.figures(good + [("2012-ba4936", "", "not read")])))


def test_an_annulment_with_no_address_between_the_name_and_the_verb_names_its_person():
    """30 November 2026: 37 of the notices set aside say "of Ann Bea EXAMPLE was annulled" or "against EXAMPLE, Ann Bea
    was annulled"; nothing but an annulment is read by this form."""
    for said in ("dated 9 May 2010 of Ann Bea Example was annulled, pursuant to", "dated 9 May 2010 against Example, Ann Bea was annulled at"):
        r = BK.Reading()
        BK._notice("Notice of Order Annulling an Adjudication", f"The Order of Adjudication {said} section 309 of the Insolvency Act 2006.", r)
        assert [(p.surname, p.given_names) for p in r.persons] == [("Example", "Ann Bea")] and r.kind == "annulment"
    r = BK.Reading()
    BK._notice("Notice", "The Order of Adjudication dated 9 May 2010 of the High Court was annulled.", r)
    assert r.persons == [] and r.unread
