"""The class 4 societies' own grants lists (Gambling Act 2003, s 110(4)), as
files: one layout per society's export, each a profile recognised by shape
and read from the text layer by word boxes (`pdftable`). The society is both
the publisher and the grantor of every row. A recipient is kept as printed
(a name the society cut short with '…' stays cut short) and never looked
up. Milestone's contact person and the applicant's description are kept
privately (`private`, grants_private), never on a published table or view.
Every year a list carries is read (ruling 195: no 2017 floor).

Each layout in `LAYOUTS` says: the society; the title lines that mark it and
give its period or decision date; the column heads, left to right; the anchor
column (every row has a figure there); how a wrapped cell is aligned; how a
row's status is told; and which column is the purpose as printed, if any.

    recognise(data)                 the profile slug, or None
    read_file(data, sha, slug)      Reading (read.Reading)
"""
import datetime as dt
import itertools
import re

from registers.grants import pdftable, read

READER = "registers.grants.society 8"   # 8: 17 layouts profiled, not read (UNREAD, 3 Dec 2026); 7: no 2017 floor (ruling 195, 3 Dec 2026); 6: read.py, capture.py and check.py changed beside it (record footnotes, the copy's records seeded, one light per funder, 3 Dec 2026); 5: check.py changed beside it (calendar-year periods only, 30 Nov 2026); 4: read.py changed beside it (the Department's funds, 25 Nov 2026); 14-15 November 2026: six layouts; the private columns kept;
#   3 (25 November): check.py, whose STREET flags the private values, changed (the private count); the reading did not
MONTHS = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                      "dec"), 1)}
_DAY = r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]{3,9})\.?,?\s+(\d{4})"


def a_day(text: str):
    """'1st July 2025', '31 Dec 2019', '16 December 2025' → date, or None."""
    m = re.fullmatch(_DAY, (text or "").strip())
    if not m or m.group(2)[:3].lower() not in MONTHS:
        return None
    try:
        return dt.date(int(m.group(3)), MONTHS[m.group(2)[:3].lower()], int(m.group(1)))
    except ValueError:
        return None


_FIGURE = re.compile(r"(?<![\w.])-?\$?\s?-?\d[\d,]*(?:\.\d{1,2})?(?![\w.])")


def money(text: str):
    """'$ 5,865.00', '$27,720.33', '$0.00', '2948.5' → float; a cell with a word beside its one figure (a name's
    tail the text layer set in the amount column) → that figure; none, or two figures (rows run together) → None."""
    found = _FIGURE.findall(text or "")
    return read.amount(re.sub(r"\s+", "", found[0])) if len(found) == 1 else None


def status_by_word(row: dict, layout: dict) -> str:
    """Air Rescue to June 2023 and Milestone to 2020 print the decision as a word: APPROVED, FULLY APPROVED,
    APPROVED-PARTIAL, PARTIALLY APPROVED or PARTIALLY DECLINED (a part granted), DECLINED; DEFERRED is no decision.
    Milestone's 2016 and 2017 lists say APPROVED IN FULL, APPROVED IN PART, PARTIAL APPROVED or PARTIAL APPROVAL. Two words in one row are two applications the text layer ran together: no status."""
    w = _clean(row.get("decision")).upper()
    if w in ("APPROVED", "PARTIALLY DECLINED", "PARTIALLY APPROVED", "APPROVED-PARTIAL", "FULLY APPROVED",
             "CONDITIONALLY APPROVED", "PARTIAL APPROVED", "PARTIAL APPROVAL", "APPROVED IN FULL", "APPROVED IN PART"):
        return "Accepted"
    return "Declined" if w in ("DECLINED", "DECLINE") else ""


def status_by_code(row: dict, layout: dict) -> str:
    """Air Rescue and Pelorus print a decision code: [A1] or [A2] approved in full or in part, [Dn] declined."""
    codes = re.findall(r"\[([AD])\d\]", row.get("reason", ""))
    if codes:
        return "Accepted" if codes[0] == "A" else "Declined"
    return layout.get("default_status") or ""


PELORUS_STOP = [r"^Reasons for (?:Partial )?Decline\b"]
PELORUS_SKIP = [r"^Pelorus Trust$", r"^\w+day, \d{1,2} \w+ \d{4}$", r"^Pelorus Trust \|", r"^Powered by\b",
                r"^\d+ of \d+$"]
PELORUS_PUBLISHED_HEADS = {"app": "App No", "recipient": "Applicant Name", "category": "Grant Category",
                           "requested": "Requested", "compliant": "Compliant", "granted": "Approved",
                           "declined": "Declined", "reason": "Reason for", "interest": "Relationship"}
#: no head for "Declined Partial or Full": its words stand on the head's third line, and a head found there would put
#: the table's first line (a wrapped name's first half) under the head (pdftable takes one more line after the head);
#: "Partial" or "Full" is read into the declined cell, beside its figure
PELORUS_PUBLISHED_SKIP = [r"^\d{1,2} [A-Za-z]{3} \d{4} \d{1,2}:\d{2}:\d{2}\b", r"^Page \d+ of \d+$"]
PELORUS_PUBLISHED_STOP = [r"^Reasons for partial or declined funding\b"]
#: Milestone's export of 2022 to 2026 (grants system, one month a file): its second column is the applicant's contact
#: person, and its short description is the applicant's own prose (it names people and venues' streets): both are
#: kept privately (`private`: grants_private, never a published column; Arthur, 15 November 2026), each value with
#: a flag where its shape names a street address; the purpose is the system's own word for it ("App Purpose")
_MSF_TITLE = (r"^(?:Milestone|MSF)(?: NPC)? Grant (?:Outcomes?|Details)(?: Outcome)?(?: (?:of|in|for))? "
              r"(?P<m>[A-Za-z]{3,9}) (?P<y4>20\d\d)$")


def _msf_heads():
    """The head rows the export printed, each left to right: the contact column (first, so a file that prints one is
    never read by a head without it), the outcome, the compliant amount and the short description come and go from
    month to month."""
    out = []
    for contact, desc, outcome, compliant in itertools.product((True, False), ("App Short Description", "App Description"),
                                                               (True, False), (True, False)):
        h = {"app": "App Ref", "contact": "Applicant"} if contact else {"app": "App Ref"}
        h.update({"recipient": "Org Trading Name", "purpose": "App Purpose", "description": desc})
        if outcome:
            h["reason"] = "Outcome"
        h["requested"] = "Requested"
        if compliant:
            h["compliant"] = "Compliant"
        h["granted"] = "Approved"
        h["interest"] = ["Conflict", "Confilict", "Of"]        # "Conflict" may stand two lines above the head row
        out.append(h)
    return out


#: Milestone's lists of 2020 to 2022 (a spreadsheet, one month a file): heads centred over left-set text, so the
#: text-columns' edges are where their text starts (`shift`); a contact column in some months, and the applicant's own
#: prose under "Purpose" (it names people and streets: 17 street-shaped of 679), both read for their edges only
_MSF_OLD_TITLE = r"^(?:Milestone(?: Foundation)?|MSF) Grants? ?(?:Details)? (?P<m>[A-Za-z]{3,9}) (?P<y4>20\d\d)$"


def _msf_old_heads():
    out = []
    for contact, compliant, outcome, interest in itertools.product((True, False), repeat=4):
        h = {"app": "Grant"}
        if contact:
            h["contact"] = "Contact"
        h.update({"recipient": ["Applicant's Name", "Applicants Name"], "description": "Purpose", "requested": "Requested"})
        if compliant:
            h["compliant"] = "Compliance"
        h["granted"] = "Approved"
        if outcome:
            h["reason"] = "Outcome"
        if interest:
            h["interest"] = ["Conflict", "Relationship"]
        out.append(h)
    return out


LAYOUTS = {
    "society-air-rescue-decisions-pdf": {
        "society": "air-rescue-services",
        "title": [r"^Air Rescue Services Limited$", r"^All Applications$"],
        "period": r"^(?P<a>" + _DAY + r")\s+(?:to|-)\s+(?P<b>" + _DAY + r")$",
        "heads": {"recipient": "Organisation Name", "requested": ["Amount Requested", "Requested"],
                  "granted": "Amount Approved", "decision": "Declined/Partially", "reason": "Reason", "tla": "Org TLA", "interest": "Interest"},
        "anchor": "requested", "align": "bottom", "status": status_by_word, "purpose": None,
    },
    "society-air-rescue-applications-pdf": {
        "society": "air-rescue-services",
        "title": [r"^Air Rescue Services Limited$", r"^All Applications$"],
        "period": r"^(?P<a>" + _DAY + r")\s+(?:to|-)\s+(?P<b>" + _DAY + r")$",
        "heads": {"recipient": "Organisation Name", "requested": "Requested", "granted": "Amount Approved",
                  "reason": "Reason", "tla": "Org TLA", "interest": "Interest"},
        "heads_also": [{"recipient": "Organisation Name", "requested": "Requested", "granted": "Amount Approved",
                        "reason": "Reason", "tla": "Org TLA", "date": "Meeting Date", "interest": "Interest"}],
        "absent": ["Declined/Partially"],
        "anchor": "requested", "align": "bottom", "status": status_by_code, "purpose": None,
    },
    "society-agt-quarter-distributions-pdf": {
        "society": "aotearoa-gaming-trust",
        "title": [r"^Aotearoa Gaming Trust Grants (?P<q>[1-4]) ?(?:st|nd|rd|th) Quarter (?P<y>20\d\d)$"],
        "heads": {}, "edges": {"recipient": 0.0, "granted": 465.0},
        "skip": [r"^Aotearoa Gaming Trust Grants \d", r"^The Aotearoa Gaming Trust acknowledges", r"^raising of these funds"],
        "anchor": "granted", "align": "bottom", "status": lambda row, layout: "Accepted", "purpose": None,
    },
    "society-pelorus-approved-pdf": {
        "society": "pelorus-trust",
        "title": [r"^Pelorus Trust Grant Results$", r"^(?P<d>" + _DAY + r") - Approved Results$"],
        "heads": {"app": "App #", "recipient": "Organisation Name", "category": "Category", "requested": "Requested",
                  "granted": "Approved", "reason": ["Reason for", "Reason"], "interest": "NPC"},
        "skip": PELORUS_SKIP, "stop": PELORUS_STOP,
        "anchor": "requested", "align": "top", "status": status_by_code, "purpose": None,
        "totals": True, "total_is": ["granted"],
    },
    "society-pelorus-declined-pdf": {
        "society": "pelorus-trust",
        "title": [r"^Pelorus Trust Grant Results$", r"^(?P<d>" + _DAY + r") - Declined Applications$"],
        "heads": {"app": "App #", "recipient": "Organisation Name", "category": "Category", "requested": "Declined",
                  "reason": ["Reason for", "Reason"], "interest": "NPC"},
        "skip": PELORUS_SKIP, "stop": PELORUS_STOP,
        "anchor": "requested", "align": "top", "status": lambda row, layout: "Declined", "purpose": None,
        "totals": True, "total_is": ["requested"],
    },
    # the Pelorus export of October 2020 to September 2023 ("Published Approved Report" / "Published Declined Report"): one meeting, a
    # head over three lines, names wrapped about their row's middle (the application number and the figures on the
    # middle line), the head repeated on every page with its own edges, a "Meeting Total:" line, a legend of reasons
    "society-pelorus-published-approved-pdf": {
        "society": "pelorus-trust",
        "title": [r"^Published Approved Report for Pelorus Trust$", r"^Meeting date: (?P<d>" + _DAY + r")$"],
        "heads": PELORUS_PUBLISHED_HEADS,
        "skip": PELORUS_PUBLISHED_SKIP, "stop": PELORUS_PUBLISHED_STOP,
        "anchor": "requested", "align": "centred", "purpose": None, "totals": True,
        "status": lambda row, layout: "Accepted" if money(row.get("granted")) else "Declined",
    },
    "society-pelorus-published-declined-pdf": {
        "society": "pelorus-trust",
        "title": [r"^Published Declined Report for Pelorus Trust$", r"^Meeting date: (?P<d>" + _DAY + r")$"],
        "heads": PELORUS_PUBLISHED_HEADS,
        "skip": PELORUS_PUBLISHED_SKIP, "stop": PELORUS_PUBLISHED_STOP,
        "anchor": "requested", "align": "centred", "purpose": None, "totals": True,
        "status": lambda row, layout: "Accepted" if money(row.get("granted")) else "Declined",
    },
    "society-milestone-recipients-pdf": {
        "society": "milestone-foundation",
        "title": [r"^Milestone Foundation Recipients$", r"^(?P<m>[A-Za-z]{3,9}) (?P<y4>20\d\d)\b"],
        "heads": {"recipient": "Organisation Name", "app": "Grant No", "category": "Category",
                  "requested": "Requested", "compliant": "Compliant", "granted": ["Approved", "ApprovedAmount"],
                  "decision": "Decision", "reason": "Reason for full/part decline",
                  "interest": ["Relationship", "Conflict of Interest", "Conflict", "Con"]},
        "heads_also": [
            {"recipient": "Organisation Name", "tla": "TLA", "app": "Grant No", "category": "Category",
             "requested": "Requested", "compliant": "Compliant", "granted": ["Approved", "ApprovedAmount"],
             "decision": "Decision", "reason": "Reason for full/part decline",
             "interest": ["Relationship", "Conflict of Interest", "Conflict", "Con"]},
            {"recipient": "Organisation Name", "tla": "TLA", "app": "Grant No", "category": "Category",
             "requested": "Requested", "compliant": "Compliant", "granted": ["Approved", "ApprovedAmount"],
             "decision": "Decision", "reason": "Reason for full/part decline"},
            {"recipient": "Organisation Name", "app": "Grant No", "category": "Category",
             "requested": "Requested", "compliant": "Compliant", "granted": ["Approved", "ApprovedAmount"],
             "decision": "Decision", "reason": "Reason for full/part decline"}],
        "anchor": "requested", "align": "middle", "purpose": None, "total_lines": "word", "totals": True,
        "status": status_by_word,
    },
    "society-milestone-grant-outcomes-pdf": {
        "society": "milestone-foundation",
        "title": [_MSF_TITLE],
        "heads": _msf_heads()[0], "heads_also": _msf_heads()[1:],
        "private": ["contact", "description"],
        "skip": [r"^NPC$"],
        "head_tail": r"^(?:(?:App|Amount|Interest|Of|Name|Description|Outcome|Conflict|Approved|Requested|"
                     r"Compliant)\s*)+$",                         # the head's own lines, up to four under its row
        "anchor": "requested", "align": "middle", "purpose": "purpose", "totals": True,
        "total_is": ["requested", "granted"], "total_lines": "word", "app_wraps": True,
        "status": lambda row, layout: (status_by_code(row, layout) or
                                       ("Accepted" if money(row.get("granted")) else "Declined")),
    },
    "society-milestone-grant-details-pdf": {
        "society": "milestone-foundation",
        "title": [_MSF_OLD_TITLE],
        "heads": _msf_old_heads()[0], "heads_also": _msf_old_heads()[1:],
        "private": ["contact", "description"], "shift": ["contact", "recipient", "description", "reason", "interest"],
        "anchor": "requested", "align": "top", "purpose": None, "totals": True,
        "total_is": ["requested", "compliant", "granted"],
        "status": lambda row, layout: "Accepted" if money(row.get("granted")) else "Declined",
    },
    # Milestone's monthly lists of 2016 and 2017: the 2018 to 2020 list's columns, its reason head over two lines
    # ("Reason for full/part" / "decline"), its conflict head "Relationship" or "Interest", the compliant amount not
    # always printed
    "society-milestone-recipients-2017-pdf": {
        "society": "milestone-foundation",
        "title": [r"^Milestone Foundation Recipients$", r"^(?P<m>[A-Za-z]{3,9}) (?P<y4>201[67])\b"],
        "heads": {"recipient": "Organisation Name", "app": "Grant No", "category": "Category",
                  "requested": "Requested", "compliant": "Compliant", "granted": "Approved",
                  "decision": "Decision", "reason": "Reason for full/part", "interest": ["Relationship", "Interest"]},
        "heads_also": [{"recipient": "Organisation Name", "app": "Grant No", "category": "Category",
                        "requested": "Requested", "granted": "Approved", "decision": "Decision",
                        "reason": "Reason for full/part", "interest": ["Relationship", "Interest"]}],
        "absent": ["Reason for full/part decline"],
        "anchor": "requested", "align": "middle", "purpose": None, "total_lines": "word", "totals": True,
        "status": status_by_word,
    },
    "society-we-care-quarter-approved-pdf": {
        "society": "we-care-community-trust",
        "title": [r"^Grants Approved for the period (?P<a>" + _DAY + r") - (?P<b>" + _DAY + r")$"],
        "heads": {"recipient": "Organisation", "category": "Category", "requested": "Requested",
                  "granted": "Approved", "declined": "Declined", "reason": "Reason"},
        "stop": [r"^Less Refunds received\b"],
        "anchor": "requested", "align": "bottom", "purpose": None, "totals": True, "total_is": ["requested",
                                                                                                "granted", "declined"],
        "status": lambda row, layout: "Accepted" if money(row.get("granted")) else "Declined",
    },
    # We Care's declined lists of 2022 and 2023, quarter by quarter: the approved list's form, a decision word beside
    # the amount declined ("Fully Declined"), a reason by number and its legend after the table
    "society-we-care-quarter-declined-pdf": {
        "society": "we-care-community-trust",
        "title": [r"^Grants Declined for the period (?P<a>" + _DAY + r") - (?P<b>" + _DAY + r")$"],
        "heads": {"recipient": "Organisation", "category": "Category", "requested": "Requested",
                  "declined": "Declined", "reason": "Reason"},
        "stop": [r"^\w+ for Declined Applications$"],
        "anchor": "requested", "align": "bottom", "purpose": None, "totals": True,
        "total_is": ["requested", "declined"],
        "status": lambda row, layout: "Declined",
    },
    "society-new-horizon-approved-pdf": {
        "society": "new-horizon-community-trust",
        "title": [r"^NEW HORIZON COMMUNITY TRUST$"],
        "period": r"^GRANTS APPROVED (?P<a>" + _DAY + r") - (?P<b>" + _DAY + r")$",
        "heads": {"sno": "S.No:", "app": "Grant No:", "recipient": "Organisation Name", "granted": "Amount Paid",
                  "paid": "Date Paid", "reason": "Reason", "interest": "Interests"},
        "skip": [r"^Grants Approved \d", r"^Accepted Accepted$", r"^in Full in Part$"],
        "anchor": "sno", "anchor_kind": "number", "align": "middle", "edge_mode": ["paid", "reason"], "purpose": None,
        "totals": True, "total_is": ["granted"], "total_lines": "word",
        "status": lambda row, layout: "Accepted",
    },
    "society-new-horizon-unsuccessful-pdf": {
        "society": "new-horizon-community-trust",
        "title": [r"^NEW HORIZON COMMUNITY TRUST$"],
        "period": r"^UNSUCCESSFUL GRANT APPLICATIONS (?P<a>" + _DAY + r") - (?P<b>" + _DAY + r")$",
        "heads": {"sno": "S.No:", "recipient": "ORGANISATION NAME", "app": "GRANT No.", "reason": "Decline Reason"},
        "anchor": "sno", "anchor_kind": "number", "align": "middle", "edge_mode": "gap", "purpose": None,
        "status": lambda row, layout: "Declined",
    },
    "society-trust-aoraki-meeting-outcome-pdf": {
        "society": "trust-aoraki",
        "title": [r"^Trust Aoraki Limited\b", r"^Grant Meeting Outcome - (?P<d>" + _DAY + r")\b"],
        "heads": {"app": "App Reference", "recipient": "Applicant Name", "category": "Category", "tla": "Originating",
                  "funding_tla": "Funding", "decision": "Status", "requested": "Requested", "compliant": "Compliant",
                  "declined": "Declined", "granted": "Approved", "reason": "Outcome", "interest": "NPC"},
        "skip": [r"^Trust Aoraki Limited \w+day, ", r"^Trust Aoraki Limited \|", r"^Powered by\b", r"^\d+ of \d+$",
                 r"^\d{3}(?:\.\d+)? - [A-Z][\w ,()'-]*$", r"^TLA TLA Conflicts$", r"^\d+ application\(s\)"],
        "stop": [r"^Reasons for partial or\b"],
        "summary": {"count_all": r"^Applications (\d+)\b", "count_accepted": r"^Approved (\d+)\b",
                    "count_declined": r"^Declined (\d+)\b", "total_requested": r"Total Requested (\$[\d,.]+)",
                    "total_granted": r"Total Approved (\$[\d,.]+)"},
        "anchor": "requested", "align": "top", "purpose": None,
        "status": lambda row, layout: {"FUNDED": "Accepted", "DECLINED": "Declined"}.get(
            _clean(row.get("decision")).upper().split(" ")[0], ""),
    },
    "society-trust-aoraki-successful-applications-pdf": {
        "society": "trust-aoraki",
        "title": [r"^Trust Aoraki Successful Applications (?P<m>[A-Za-z]{3,9}) (?P<yy>\d{2})$"],
        "heads": {"app": "Fund Ref", "recipient": "Org Trading Name", "tla": "App Benefiting TLA",
                  "purpose": "App Purpose", "requested": "App Requested Amount", "granted": "App Approved Amount"},
        "sections": [r"^Trust Aoraki (?:Successful|Declined) Applications \w+ \d{2}$"],
        "anchor": "requested", "align": "middle", "purpose": "purpose", "totals": True,
        "total_is": ["requested", "granted"], "total_not_section": "Declined",
        "status": lambda row, layout: "Accepted" if money(row.get("granted")) else "Declined",
    },
}
QUARTER = {"1": ("01-01", "03-31"), "2": ("04-01", "06-30"), "3": ("07-01", "09-30"), "4": ("10-01", "12-31")}
TITLE_LINES = 14       # the title, the period and the key stand in a page's first lines


def _title_match(lines: list, layout: dict):
    """{group: text} from the layout's title patterns, each matched by some line among the first, or None."""
    got = {}
    texts = [re.sub(r"\s+", " ", ln.text).strip() for ln in lines[:TITLE_LINES]]
    for pat in layout["title"]:
        m = next((m for m in (re.search(pat, t, re.I) for t in texts) if m), None)
        if m is None:
            return None
        got.update({k: v for k, v in m.groupdict().items() if v})
    if layout.get("period"):
        m = next((m for m in (re.search(layout["period"], t, re.I) for t in texts) if m), None)
        if m is None:
            return None
        got.update(a=m.group("a"), b=m.group("b"))
    return got


def _heads(layout: dict) -> list:
    return [layout["heads"]] + layout.get("heads_also", [])


def _head(lines: list, heads: dict, layout: dict):
    """The layout's head line, unless it carries a head the layout says it has not (the rule says what it is NOT)."""
    found = pdftable.find_head(lines, heads, layout.get("edge_mode", "left"))
    if found is None:
        return None
    i = found[0]
    near = " ".join(ln.text for ln in lines[max(0, i - 1):i + 1]).lower()
    if any(a.lower() in near for a in layout.get("absent", [])):
        return None
    return found


def recognise(data: bytes, ws: list = None):
    """A PDF with a text layer whose first page carries a layout's title lines and its row of column heads."""
    if not data.startswith(b"%PDF"):
        return None
    ws = pdftable.words(data) if ws is None else ws
    first = pdftable.pages_of([w for w in ws if w.page == min((w.page for w in ws), default=1)])
    lines = next(iter(first.values()), [])
    for slug, layout in LAYOUTS.items():
        if _title_match(lines, layout) is None:
            continue
        if layout.get("edges") or any(_head(lines, h, layout) is not None for h in _heads(layout)):
            return slug
    return None


_MONTH = r"[A-Za-z]{3,9}"
#: layouts profiled, not read yet (profiles before readers: Arthur, 26 September 2026; the grants plan of 3 December
#: 2026, tranche 4): slug → the society and the marks its first page carries (every pattern matched by one of the first
#: TITLE_LINES lines; `words_max`, the most words on the whole text layer). Each slug is a document profile in
#: support/profiles/profiles.jsonl whose `recognise` is this entry (tests/test_grants_unread_profiles.py holds both
#: ways). A file one of these recognises is set aside as "recognised, no reader yet", never as a layout unknown.
UNREAD = {
    "society-air-rescue-picture-pages-pdf": {
        "society": "air-rescue-services", "words_max": 200,
        "title": [r"^Air Rescue Services Limited$", r"^All Applications$", r"^Key - NFA - No funds available"]},
    "society-milestone-grant-details-2020-pdf": {
        "society": "milestone-foundation",
        "title": [r"^Details of Grant Applications Milestone Foundation\b", r"\bGrant No\. Applicant's Name Purpose Requested\b"]},
    "society-milestone-recipients-numbered-2016-pdf": {
        "society": "milestone-foundation",
        "title": [r"^Milestone Foundation Recipients$", r"^" + _MONTH + r" 2016$", r"^Recipient Amount$",
                  r"^\d+, .+ \$[\d,]+\.\d\d$"]},
    "society-trust-aoraki-successful-year-sheet-pdf": {
        "society": "trust-aoraki",
        "title": [r"^SUCCESSFUL GRANT APPLICANTS " + _MONTH + r" \d{4} to " + _MONTH + r" \d{4}$"]},
    "society-trust-aoraki-unsuccessful-year-sheet-pdf": {
        "society": "trust-aoraki",
        "title": [r"^UNSUCCESSFUL GRANT APPLICANTS " + _MONTH + r" \d{4} - " + _MONTH + r" \d{4}$"]},
    "society-trust-aoraki-funds-granted-poster-pdf": {
        "society": "trust-aoraki",
        "title": [r"^Funds Granted in " + _MONTH + r" \d{4}\b", r"^• "]},
    "society-trust-aoraki-month-grant-poster-pdf": {
        "society": "trust-aoraki",
        "title": [r"^YOUR TRUST AORAKI [A-Z]+ GRANT$", r"\$[\d,]+\.\d\d"]},
    "society-trust-aoraki-supporting-locals-brochure-pdf": {
        "society": "trust-aoraki",
        "title": [r"^Supporting Locals$", r"\bDistributed to\b"]},
    "society-we-care-period-approved-numbered-pdf": {
        "society": "we-care-community-trust",
        "title": [r"^Grants Approved for the period \d{1,2} [A-Za-z]{3,9} \d{4} - \d{1,2} [A-Za-z]{3,9} \d{4}$",
                  r"^Organisation Category No\. Requested ?Date Approved\b"]},
    "society-we-care-period-declined-numbered-pdf": {
        "society": "we-care-community-trust",
        "title": [r"^Grants Declined for the period \d{1,2} [A-Za-z]{3,9} \d{4} - \d{1,2} [A-Za-z]{3,9} \d{4}$",
                  r"^Organisation Category No\. Requested Date Declined\b"]},
    "society-we-care-grant-results-approved-pdf": {
        "society": "we-care-community-trust",
        "title": [r"^We Care Community Trust Limited$", r"^Grant Results \d{4} - Approved Results$"]},
    "society-we-care-declined-for-the-period-pdf": {
        "society": "we-care-community-trust",
        "title": [r"^Grants Declined$", r"^We Care Community Trust Limited$",
                  r"^For the period \d{1,2} [A-Za-z]{3,9} \d{4} to \d{1,2} [A-Za-z]{3,9} \d{4}$"]},
    "society-we-care-approved-report-ga-pdf": {
        "society": "we-care-community-trust",
        "title": [r"^Application Amount Date Of NCP$", r"^Grant Number Organisation Name Amount Granted$",
                  r"^GA\d{6}-\w+ "]},
    "society-we-care-declined-report-ga-pdf": {
        "society": "we-care-community-trust",
        "title": [r"^App Amount Date Of$", r"^Organisation Name Grant Number Application Category", r"^Declined .+ GA\d{6}-"]},
    "society-pelorus-declined-applications-report-pdf": {
        "society": "pelorus-trust",
        "title": [r"^Declined Applications Report for Pelorus Trust$", r"^Meeting date: " + _DAY + r"$"]},
    "society-pelorus-year-accepted-pdf": {
        "society": "pelorus-trust",
        "title": [r"^Pelorus Trust$", r"^Accepted Grants - " + _MONTH + r", \d{4} To " + _MONTH + r", \d{4}$",
                  r"^Applicant Name Purpose Requested Approved Outcome$"]},
    "society-pelorus-year-declined-pdf": {
        "society": "pelorus-trust",
        "title": [r"^Pelorus Trust$", r"^Declined Grants - " + _MONTH + r", \d{4} To " + _MONTH + r", \d{4}$",
                  r"^Applicant Name Purpose Requested Outcome$"]},
}


def recognise_unread(data: bytes, ws: list = None):
    """The slug of a profiled layout no reader reads yet whose marks the first page carries, or None."""
    if not data.startswith(b"%PDF"):
        return None
    ws = pdftable.words(data) if ws is None else ws
    first = pdftable.pages_of([w for w in ws if w.page == min((w.page for w in ws), default=1)])
    texts = [re.sub(r"\s+", " ", ln.text).strip() for ln in next(iter(first.values()), [])[:TITLE_LINES]]
    for slug, marks in UNREAD.items():
        if marks.get("words_max") is not None and len(ws) > marks["words_max"]:
            continue
        if all(any(re.search(p, t) for t in texts) for p in marks["title"]):
            return slug
    return None


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "")).strip()


#: the private row's columns: the grant it belongs to, and each private column as printed with its address flag
PRIVATE_COLUMNS = ("grant_key", "document", "page", "place", "application_as_published", "contact_as_published",
                   "contact_address_shaped", "description_as_published", "description_address_shaped", "reader",
                   "profile", "profile_version")


def private_row(grant: dict, cells: dict, cols) -> dict:
    """One row of `grants_private.society_row_details` for a grant read from a layout with private columns: each
    value as printed (whitespace closed up, as every published cell), null where the row printed none, and a flag
    where its shape names a street address (check.STREET, the published views' own test)."""
    from registers.grants import check
    out = {"grant_key": grant["key"], **{k: grant[k] for k in ("document", "page", "place",
                                                                 "application_as_published", "reader", "profile",
                                                                 "profile_version")}}
    for col in ("contact", "description"):
        v = _clean(cells.get(col)) or None if col in cols else None
        out[f"{col}_as_published"] = v
        out[f"{col}_address_shaped"] = bool(v and check.STREET.search(v))
    return out


def read_file(data: bytes, sha: str, slug: str) -> read.Reading:
    layout = LAYOUTS[slug]
    p = read.profile(slug)
    out = read.Reading(slug, int(p["version"]))
    ws = pdftable.words(data)
    first_lines = next(iter(pdftable.pages_of([w for w in ws if w.page == 1]).values()), [])
    title = _title_match(first_lines, layout) or {}
    heads = layout["heads"] if layout.get("edges") else next(
        h for h in _heads(layout) if _head(first_lines, h, layout) is not None)
    t = pdftable.table(data, heads, layout["anchor"], layout["align"], ws=ws, edges=layout.get("edges"),
                       skip=layout.get("skip", ()), stop=layout.get("stop", ()), sections=layout.get("sections", ()),
                       anchor_kind=layout.get("anchor_kind", "money"), mode=layout.get("edge_mode", "left"),
                       total_lines=layout.get("total_lines", "figures"), head_tail=layout.get("head_tail"),
                       shift=tuple(layout.get("shift", ())))
    for row in t.rows:                                     # a column kept privately: off the row, into its own
        row["private"] = {}
        for col in layout.get("private", ()):
            row["private"][col] = row.pop(col, None)
            row["anchor_cells"].pop(col, None)
    decided = a_day(title["d"]) if title.get("d") else None
    start, end = (a_day(title.get("a")), a_day(title.get("b"))) if title.get("a") else (decided, decided)
    if title.get("m") and title["m"][:3].lower() in MONTHS:
        y, m = int(title["y4"]) if title.get("y4") else 2000 + int(title["yy"]), MONTHS[title["m"][:3].lower()]
        start = dt.date(y, m, 1)
        end = dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1)
    if title.get("q"):
        a, b = QUARTER[title["q"]]
        start, end = dt.date.fromisoformat(f"{title['y']}-{a}"), dt.date.fromisoformat(f"{title['y']}-{b}")
    if start is None or end is None:
        raise ValueError(f"{slug}: the title gives no period or decision date")
    period = decided.isoformat() if decided else f"{start.isoformat()}/{end.isoformat()}"
    found = None if layout.get("edges") else _head(first_lines, heads, layout)
    above = first_lines[:4] if found is None else first_lines[:min(4, max(found[0], 1))]
    out.stated = {"title": " / ".join(_clean(ln.text) for ln in above), "period": period,   # never a row's cell
                  "pages": t.pages, "pages_with_head": t.pages_with_head, "other_lines": len(t.other)}
    for _, figures in t.totals:                            # the list's own total, printed as a line of figures
        if layout.get("total_is") and len(figures) == len(layout["total_is"]):
            out.stated.update({f"total_{col}": f for col, f in zip(layout["total_is"], figures)})
            out.notes["the list's own total line"] += 1
    for key, pat in layout.get("summary", {}).items():     # a file of several meetings prints one summary each
        found = [m.group(1) for m in (re.search(pat, _clean(text)) for _, text in t.other) if m]
        if found:
            out.stated[key] = (str(sum(int(x) for x in found)) if key.startswith("count_")
                               else f"${sum(money(x) for x in found):,.2f}")
    if t.text_pages < t.pages:
        out.notes["pages with no text layer (a scan): their rows are not read"] += t.pages - t.text_pages
    out.records = len(t.rows)
    grantor = read.SOCIETIES[layout["society"]][0]
    measured = []                  # every row's printed figures, decided or not: what a printed total covers
    for i, row in enumerate(t.rows, 1):
        place = f"page {row['page']}, row {i}"
        if not (layout.get("totals") and not _clean(row.get("recipient"))):
            measured.append((row.get("requested"), row.get("granted"), row.get("section")))
        if layout.get("totals") and not _clean(row.get("recipient")):
            for col in ("requested", "granted"):
                if row["anchor_cells"].get(col):
                    out.stated["total_" + col] = row["anchor_cells"][col]
            out.notes["the list's own total line"] += 1
            out.records -= 1
            continue
        name = _clean(row.get("recipient"))
        if not name:
            out.set_aside.append({"document": sha, "place": place, "stage": "read", "reason": "no recipient named"})
            continue
        if name.endswith(("...", "…")):
            out.notes["a name the publisher cut short, kept as printed"] += 1
        status = layout["status"](row, layout)
        if status not in ("Accepted", "Declined"):
            out.set_aside.append({"document": sha, "place": place, "stage": "read",
                                  "reason": "no decision code the layout knows"})
            continue
        requested = _clean(row.get("requested"))
        granted = _clean(row.get("granted"))
        g = money(granted)
        if status == "Accepted" and not g:
            out.notes["approved by its code with no amount approved"] += 1
        out.grants.append({
            "key": f"grants/{layout['society']}/{sha[:16]}/{i}",
            "publisher_key": layout["society"], "grantor_key": layout["society"], "grantor_as_published": grantor,
            "committee": None,
            "recipient_as_published": name, "recipient_final_as_published": None,
            "recipient_kind": read.recipient_kind(name, None, None),
            "nzbn_as_published": None, "nzbn": None, "charity_number_as_published": None, "charity_number": None,
            "status": status,
            "amount_requested_as_published": requested or None, "amount_granted_as_published": granted or None,
            "amount_nzd": g if status == "Accepted" and g else None,
            "multi_year": None,
            "purpose_as_published": _clean(row.get(layout["purpose"])) or None if layout["purpose"] else None,
            "category_1": _clean(row.get("category")) or None, "category_2": None,
            "decided_on": decided or a_day(_clean(row.get("date"))),
            "decided_on_as_published": title.get("d") or _clean(row.get("date")) or None,
            "period": period, "round": None,
            "is_refund": None, "refunded_on": None, "refunded_on_as_published": None,
            "amount_refunded_as_published": None, "benefits": None,
            "territorial_authority": _clean(row.get("tla")) or None,
            "other_territorial_authority": None, "region": None,
            "application_as_published": (re.sub(r"-\s+", "-", _clean(row.get("app"))) if layout.get("app_wraps")
                                         else _clean(row.get("app"))) or None,
            "reason_as_published": _clean(row.get("reason")) or None,
            "interest_as_published": _clean(row.get("interest")) or None,
            "document": sha, "page": row["page"], "place": place, "read_from": "text", "reader": READER,
            "profile": slug, "profile_version": out.version,
        })
        if layout.get("private"):
            out.private.append(private_row(out.grants[-1], row["private"], layout["private"]))
    counted = [m for m in measured if layout["total_not_section"] not in (m[2] or "")] \
        if layout.get("total_not_section") else measured
    for k, col in enumerate(("requested", "granted")):
        out.stated[f"rows_{col}"] = round(sum(money(m[k]) or 0 for m in counted), 2)
    read._reconcile(out)
    return out
