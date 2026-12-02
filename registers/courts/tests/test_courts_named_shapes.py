"""The courts plan's shapes (3 December 2026): a Waitangi record file named by its stamp, the Tenancy Tribunal's
orders and the courts' hearing lists named as no decision of this lane's, a chambers minute as a judgment."""
from registers.courts import read as R

WT = "https://forms.justice.govt.nz/search/Documents/WT/wt_DOC_36076449/"
BODY = {1: "Some evidence about the land block, written as a report with no stamp at its head.\n" * 3, 2: "More text.\n"}


def rec(url, texts=BODY):
    return R.recognise({"url": url}, b"%PDF", texts)


def test_wai_file_stamp_reads_the_file_name():
    assert R.wai_file_stamp(WT + "2358%2C%203.1.23.pdf") == "Wai 2358, #3.1.23"
    assert R.wai_file_stamp(WT + "Wai%2038%2C%20D022(a).pdf") == "Wai 38, #D22(a)"
    assert R.wai_file_stamp(WT + "Wai%201750,%206.2.004(b).pdf") == "Wai 1750, #6.2.4(b)"
    assert R.wai_file_stamp(WT + "Wai%201040,%20A048(d).xlsx") is None
    assert R.wai_file_stamp(WT + "Interim%20Report%20on%20ANZTPA%20Regime.pdf") is None
    # only on the Ministry's Waitangi search
    assert R.wai_file_stamp("https://example.govt.nz/WT/2358%2C%203.1.23.pdf") is None


def test_a_named_record_file_is_a_record_document_and_nothing_recognised_moves():
    assert rec(WT + "Wai%20215%2C%20A034.pdf")[0] == R.WAI_RECORD
    # a file that already has a shape keeps it: the name is read last
    stamped = {1: "Wai 2700, #A16(a)\n" + BODY[1], 2: ""}
    assert rec(WT + "Wai%20215%2C%20A034.pdf", stamped)[0] == R.WAI_RECORD
    assert "at the head of page 1" in rec(WT + "Wai%20215%2C%20A034.pdf", stamped)[1]


def test_tenancy_orders_and_hearing_lists_are_named_not_read():
    slug, why = rec("https://forms.justice.govt.nz/search/Documents/TTV2/PDF/2024_123.pdf")
    assert slug is None and why == R.NOT_OURS_TENANCY
    lists = {1: "THE EMPLOYMENT COURT OF NEW ZEALAND\nHEARINGS IN PERSON OR VIA REMOTE PARTICIPATION\n2 March 2026\n" * 2, 2: ""}
    assert rec("https://www.employmentcourt.govt.nz/assets/x.pdf", lists) == (None, R.NOT_OURS_LIST)
    notice = {1: "THE ENVIRONMENT COURT OF NEW ZEALAND\nNOTICE OF HEARING\nTAKE NOTICE that there is to be a sitting\n" * 2, 2: ""}
    assert rec("https://www.environmentcourt.govt.nz/assets/n.pdf", notice) == (None, R.NOT_OURS_LIST)


def test_a_chambers_minute_is_a_district_court_judgment():
    p1 = ("IN THE DISTRICT COURT\nAT WHAKATANE\n                                          [2022] NZDC 2176\n"
          "WORKSAFE NEW ZEALAND\nProsecutor\nv\nA LIMITED\nDefendant\nCHAMBERS MINUTE OF JUDGE A B SMITH\n"
          "[1]     The hearing is adjourned.\n")
    assert rec("https://www.justice.govt.nz/jdo_documents/x.pdf", {1: p1, 2: ""})[0] == R.NZDC
