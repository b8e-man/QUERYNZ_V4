"""The courts plan's tranches 5 and 7 (3 December 2026): the tribunals' odd citations and own words, the Authority's
and the Employment Court's early numbers, the Waitangi Tribunal's older reports, papers and series; a report's Wai
numbers and inquiry district."""
from registers.courts import read as R
from registers.courts import waitangi as W


def rec(url, p1, p2=""):
    return R.recognise({"url": url}, b"%PDF", {1: p1, 2: p2})


CAPTION = "IN THE MATTER OF          a referral under s 48 of the Act\nBETWEEN            AB\nAND                CD\n"


def test_own_numbers_take_the_odd_citations():
    assert R.own_number("Decision No: [2023] NZIACDT [9]") == ("NZIACDT", "[2023] NZIACDT 9")
    assert R.own_number("(2024) NZSSAA 01") == ("NZSSAA", "[2024] NZSSAA 1")
    assert R.own_number("[2024] LASDP 01") == ("NZLASDP", "[2024] NZLASDP 1")
    assert R.own_number("NZARLA [2025] 43-47") == ("NZARLA", "[2025] NZARLA 43-47")
    assert R.own_number("[2024] NZWHT AUCKLAND 01") == ("NZWHT", "[2024] NZWHT Auckland 1")
    assert R.own_number("[2016] NZERA Auckland 409") == ("NZERA", "[2016] NZERA Auckland 409")
    # what it took before stands
    assert R.own_number("[2014] NZARLA PH 207") == ("NZARLA", "[2014] NZARLA PH 207")


def test_tribunals_by_their_numbers_and_their_words():
    p1 = "IMMIGRATION ADVISERS COMPLAINTS AND DISCIPLINARY TRIBUNAL\nDecision No: [2023] NZIACDT [9]\n" + CAPTION
    assert rec("https://www.justice.govt.nz/a.pdf", p1)[0] == R.TRIBUNAL
    wht = "IN THE WEATHERTIGHT HOMES TRIBUNAL\n[2024] NZWHT AUCKLAND 01\nBETWEEN   A\nFINAL DETERMINATION\n" * 2
    assert rec("https://www.justice.govt.nz/b.pdf", wht)[0] == R.TRIBUNAL
    dt = "(Disputes Tribunal Act 1988)\nORDER OF DISPUTES TRIBUNAL\nDistrict Court\nThe Tribunal orders:\nA is to pay B.\n"
    assert rec("https://www.justice.govt.nz/c.pdf", dt)[0] == R.TRIBUNAL
    ceit = "INSURANCE TRIBUNAL\nIN THE MATTER OF    CANTERBURY EARTHQUAKES INSURANCE\nTRIBUNAL ACT 2019\nBETWEEN   A\nDECISION OF C D\n"
    assert rec("https://www.justice.govt.nz/d.pdf", ceit)[0] == R.TRIBUNAL
    era = "N THE EMPLOYMENT RELATIONS AUTHORITY\n[2016] NZERA Auckland 409\nBETWEEN    A\nMember of Authority:   B\n"
    assert rec("https://determinations.era.govt.nz/e.pdf", era)[0] == R.ERA


def test_early_determinations_by_their_label_or_file_name():
    assert R.era_number("Determination: AA 171/07") == "AA 171/07"
    assert R.era_number("nothing", "https://determinations.era.govt.nz/assets/elawpdf/2007/x/ca-124_07.pdf") == "CA 124/07"
    p1 = "THIS DETERMINATION\nBEFORE THE EMPLOYMENT RELATIONS AUTHORITY\nBETWEEN     A\nDATE OF DETERMINATION   25 October 2007\n"
    assert rec("https://determinations.era.govt.nz/assets/elawpdf/2007/x/ca-124_07.pdf", p1)[0] == R.ERA_EARLY


def test_the_employment_courts_old_numbers():
    p1 = ("IN THE EMPLOYMENT COURT\nAUCKLAND                       AC 17B/08\nIN THE MATTER OF   an injunction\n"
          "BETWEEN    A LIMITED\nHearing:       26 August 2008\nCourt:         Chief Judge B\n")
    assert rec("https://www.employmentcourt.govt.nz/assets/AC-17B.08-A-v-B.pdf", p1)[0] == "courts-judgment"


def test_waitangi_older_reports_papers_and_series():
    old = "WAITANGI TRIBUNAL\nWAI 264\nREPORT ON WELLINGTON RAILWAY LANDS\nThe Tribunal resolved.\n"
    assert rec("https://forms.justice.govt.nz/search/Documents/WT/wt_DOC_1/Report.pdf", old)[0] == R.WAI_REPORT
    spaced = "Downloaded from www.waitangi.tribunal.govt.nz\nNGAI TAHU REPORT\nWAI 27\n" * 2
    assert rec("https://forms.justice.govt.nz/search/Documents/WT/wt_DOC_2/NT.pdf", spaced)[0] == R.WAI_REPORT
    paper = "IN THE WAITANGI TRIBUNAL\nWAI 898\nIN THE MATTER   of the Treaty of Waitangi Act 1975\nNOTICE OF CHANGE\n"
    assert rec("https://forms.justice.govt.nz/search/Documents/WT/wt_DOC_3/Notice.pdf", paper)[0] == R.WAI_RECORD
    news = "Te Roopu Whakamana i te Tiriti\nTRIBUNAL MEMBERS HONOURED\nsome newsletter text\n" * 2
    assert rec("https://waitangitribunal.govt.nz/assets/Te-Manutukutuku/Te-Manutukutuku-Issue-27.pdf", news) == (None, R.NOT_YET_WAI_SERIES)


def test_a_media_statement_is_a_release():
    assert rec("https://www.courtsofnz.govt.nz/assets/a.pdf", "MEDIA STATEMENT\nChief Justice welcomes appointments\n" * 2)[0] == R.RELEASE


def test_a_reports_wai_numbers_and_district():
    texts = {1: "Downloaded from www.waitangitribunal.govt.nz\nT E   U R E W E R A\nDownloaded from www.waitangitribunal.govt.nz\n",
             2: "", 5: "Wai 894\nand Wai 36, Wai 894\n"}
    assert W.wai_numbers(texts) == ["Wai 894", "Wai 36"]
    assert W.title(texts).startswith("TE UREWERA") or W.title(texts).startswith("T E")
    assert W.district(texts) == "Te Urewera"
    # a kaupapa report names no district; an old report's printer is not its district
    assert W.district({1: "THE PETROLEUM REPORT\n"}) is None
    assert W.district({1: "Report of the Waitangi Tribunal on a Claim\nWai 19\nby A\nfor B\nWellington, Government Printer\n"}) is None


def test_the_report_profile_lists_the_inquiry():
    from registers.courts import extracts
    assert extracts.produces(R.WAI_REPORT)["inquiry"] == ("rules", None)
    assert "inquiry" not in extracts.produces(R.WAI_RECORD)
    assert extracts.problems() == []
