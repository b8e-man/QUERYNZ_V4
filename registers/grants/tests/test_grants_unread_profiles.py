"""The society layouts profiled, not read yet (society.UNREAD; the grants plan, tranche 4, 3 December 2026): each is a
document profile whose `recognise` is its entry, held both ways, and its marks recognise the first lines of its kind
and not another kind's. The first lines here are typed from the held files' first pages (unprofiled-heads, 3 December
2026); every name in them is invented."""
import re

import pytest

from registers.grants import society
from support import profiles

FIRST_LINES = {
    "society-air-rescue-picture-pages-pdf": ["Air Rescue Services Limited", "All Applications",
                                             "1st Apr 2020 to 30 Jun 2020",
                                             "Key - NFA - No funds available. IAP - Incomplete Application"],
    "society-milestone-grant-details-2020-pdf": ["Details of Grant Applications Milestone Foundation", "30/07/2020",
                                                 "Grant No. Applicant's Name Purpose Requested Approved Relati"],
    "society-milestone-recipients-numbered-2016-pdf": ["Milestone Foundation Recipients", "July 2016",
                                                       "Recipient Amount", "75, Kowhai Mentoring Trust $5,000.00"],
    "society-trust-aoraki-successful-year-sheet-pdf": ["SUCCESSFUL GRANT APPLICANTS April 2018 to March 2019",
                                                       "TIMARU SITES (Old Bank/Copper Bar/Queens Hotel)"],
    "society-trust-aoraki-unsuccessful-year-sheet-pdf": ["UNSUCCESSFUL GRANT APPLICANTS April 2019 - March 2020",
                                                         "Unsuccessful Grants 01-04-19 to 31-03-20 Reason Unsuccessful"],
    "society-trust-aoraki-funds-granted-poster-pdf": ["Funds Granted in August 2024",
                                                      "• Rata Track Trust - $14,453.14 • Kowhai Rugby - $2,000"],
    "society-trust-aoraki-month-grant-poster-pdf": ["YOUR TRUST AORAKI MAY GRANT", "KOWHAI ARCHERY CLUB $4,500.00 RECIPIANTS"],
    "society-trust-aoraki-supporting-locals-brochure-pdf": ["Supporting Locals", "More than $1.4m Distributed to",
                                                            "Local Organisations annually"],
    "society-we-care-period-approved-numbered-pdf": ["Grants Approved for the period 1 Jan 2023 - 31 Dec 2023",
                                                     "Organisation Category No. RequestedDate Approved"],
    "society-we-care-period-declined-numbered-pdf": ["Grants Declined for the period 1 Jan 2023 - 31 Dec 2023",
                                                     "Organisation Category No. Requested Date Declined"],
    "society-we-care-grant-results-approved-pdf": ["We Care Community Trust Limited", "Grant Results 2024 - Approved Results",
                                                   "NPC"],
    "society-we-care-declined-for-the-period-pdf": ["Grants Declined", "We Care Community Trust Limited",
                                                    "For the period 1 January 2024 to 31 December 2024"],
    "society-we-care-approved-report-ga-pdf": ["Application Amount Date Of NCP", "Grant Number Organisation Name Amount Granted",
                                               "Category 1 requested Approval CONFLICT",
                                               "GA250203-396C Kowhai Historical Society Arts"],
    "society-we-care-declined-report-ga-pdf": ["App Amount Date Of", "Organisation Name Grant Number Application Category 2",
                                               "Status requested Decline", "Declined Rata Intermediate School GA241030-2667 E"],
    "society-pelorus-declined-applications-report-pdf": ["Declined Applications Report for Pelorus Trust",
                                                         "Meeting date: 7 May 2021", "From: 1 Feb 2021 To: 10 May 2021"],
    "society-pelorus-year-accepted-pdf": ["Pelorus Trust", "Accepted Grants - October, 2023 To September, 2024",
                                          "Applicant Name Purpose Requested Approved Outcome"],
    "society-pelorus-year-declined-pdf": ["Pelorus Trust", "Declined Grants - October, 2023 To September, 2024",
                                          "Applicant Name Purpose Requested Outcome"],
}


def matches(marks, lines):
    return all(any(re.search(p, t) for t in lines) for p in marks["title"])


def test_every_unread_layout_has_first_lines_here():
    assert set(FIRST_LINES) == set(society.UNREAD)


@pytest.mark.parametrize("slug", sorted(society.UNREAD))
def test_its_profile_is_its_marks_both_ways(slug):
    p = profiles.profile(slug)
    assert p is not None, f"{slug}: no document profile"
    marks = society.UNREAD[slug]
    assert p["recognise"]["title"] == marks["title"]
    assert p["recognise"].get("words_max") == marks.get("words_max")
    assert p["applies_to"].startswith(marks["society"])


@pytest.mark.parametrize("slug", sorted(society.UNREAD))
def test_its_marks_recognise_its_kind_and_no_other(slug):
    assert matches(society.UNREAD[slug], FIRST_LINES[slug])
    others = [s for s, lines in FIRST_LINES.items() if s != slug and matches(society.UNREAD[slug], lines)]
    assert not others, f"{slug} also recognises {others}"


def test_an_unread_profile_is_never_a_reading_layout():
    assert not set(society.UNREAD) & set(society.LAYOUTS)


def test_the_society_of_every_unread_layout_is_known():
    from registers.grants import read
    assert {m["society"] for m in society.UNREAD.values()} <= set(read.SOCIETIES)
