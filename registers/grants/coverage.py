"""One light per funder (Arthur, 3 December 2026: "make a plan to capture these"; durability of the grants plan,
docs/research/grants-plan-2026-12-03.md): for every grant-maker the lane reads, the newest period held against the
period it should hold by now, and the rows per year. A funder behind is red, and `check.outside` reports it; a funder
the plan names but the lane does not read yet is grey, never red (it is a gap declared, not a failure).

    funders(rows, today, societies)   [{funder, kind, newest, expected, by_year, light, why}]

`rows` are (grantor_key, grantor_as_published, committee, profile, period, grants) from the reading's grants table.
Pure: no database, no clock of its own."""
from __future__ import annotations

import datetime as dt
import re

NATIONAL = "dia-class4-grants-csv"
LOTTERY = "lottery-record-of-grants-page"
FUND = "community-matters-fund-record-of-grants"

#: the Lottery Grants Board's committees from 2026/27 (the board's new structure, Community Matters'
#: changes-to-lottery-grants-board-committee-structure; the seven 2026/27 round 1 records), keyed as `committee_key`
LOTTERY_COMMITTEES = {
    "national": "National",
    "upper north island": "Upper North Island",
    "central and western north island": "Central and Western North Island",
    "eastern north island": "Eastern North Island",
    "lower north island": "Lower North Island",
    "canterbury kaikoura and chatham islands": "Canterbury, Kaikōura and Chatham Islands",
    "rest of south island": "Rest of South Island",
}
#: the Department's own funds on Community Matters: how each counts its periods
FUNDS = {
    "Community and Volunteering Capability Fund": "calendar",
    "Community-led Development Programme": "financial",
}
#: grant-makers the plan names that the lane does not read yet (grey until their documents land and a profile reads
#: them); the order is the plan's rank by use
NOT_YET = (
    ("lottery-before-2026", "The Lottery committees' records before 2026/27 (the site keeps only the current year)"),
    ("tec", "The Tertiary Education Commission's funding of providers"),
    ("creative-nz", "Creative New Zealand's funding decisions"),
    ("sport-nz", "Sport New Zealand's investments"),
    ("tpk", "Te Puni Kōkiri's funding"),
    ("hrc", "The Health Research Council's contracts"),
    ("marsden", "The Marsden Fund's grants"),
    ("nz-on-air", "NZ On Air's funding decisions"),
    ("mbie-science", "MBIE's science funds (the Endeavour Fund and others)"),
    ("community-trusts", "The twelve community trusts' grants"),
)


#: grant-makers whose documents are landed and held unread (read.HELD_UNREAD): their light is "held", never "missing"
HELD = (
    ("kanoa", "growregions.govt.nz",
     "Kānoa: the Provincial Growth Fund, the Regional Infrastructure Fund and the other regional funds"),
)


def held_light(key: str, funder: str, addresses: list) -> dict:
    """A funder held unread: the documents landed, listed by count, none read into rows."""
    n = len(addresses or ())
    return {"funder": funder, "kind": "held unread", "newest": None, "expected": None, "by_year": {},
            "light": "held", "documents": n,
            "why": (f"{n} documents landed and held unread (CC BY-NC 4.0, ruling 195)" if n
                    else "asked of the provider (estate-grants-makers@2026-12-03b); nothing landed yet")}


def committee_key(name: str) -> str:
    s = (name or "").lower().replace("ō", "o").replace("ā", "a")
    s = re.sub(r"[^a-z ]", " ", s)
    s = re.sub(r"\b(lottery|fund|committee|round|one|two|\d+)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def year_of(period: str) -> str | None:
    """A period's year as its funder counts it: '2026/27' stays a financial year; '2021', '2017-07-01/2017-09-30'
    and '2024-10-14' are the calendar year they start in."""
    if not period:
        return None
    m = re.match(r"(\d{4})/(\d{2})\b", period)
    if m:
        return f"{m.group(1)}/{m.group(2)}"
    m = re.match(r"(\d{4})", period)
    return m.group(1) if m else None


def financial_year(today: dt.date, published_from_month: int = 12) -> str:
    """The newest financial year (July to June) whose first records should be out by `today`: a year's first round
    is published by December (2026/27 round 1, November 2026), so before then the year before is the newest due."""
    start = today.year if today.month >= 7 else today.year - 1
    if today.month >= 7 and today.month < published_from_month:
        start -= 1
    return f"{start}/{str(start + 1)[2:]}"


def calendar_year(today: dt.date, published_from_month: int = 10) -> str:
    """The newest calendar year a yearly file should carry by `today` (the national file: the year before, from
    October; the held file of 22 October 2026 carries 2025)."""
    return str(today.year - 1 if today.month >= published_from_month else today.year - 2)


def _light(funder, kind, by_year, expected, why_behind):
    newest = max(by_year) if by_year else None
    behind = newest is None or _order(newest) < _order(expected)
    return {"funder": funder, "kind": kind, "newest": newest, "expected": expected, "by_year": dict(sorted(by_year.items())),
            "light": "red" if behind else "green",
            "why": (why_behind if newest else "nothing held") if behind else "current"}


def _order(year: str) -> int:
    return int(year[:4]) + (1 if "/" in year else 0)      # 2026/27 runs to June 2027: after calendar 2026


def funders(rows, today: dt.date, societies: dict, held: dict = None) -> list:
    """`societies`: society key → name, the Department's own list (each society's grants are in its national file).
    `held`: HELD key → the addresses of its documents landed (the provider's copy)."""
    national, lottery, funds, society = {}, {}, {}, {}
    for grantor_key, grantor, committee, profile, period, n in rows:
        y = year_of(period)
        if y is None:
            continue
        if profile == NATIONAL:
            national[y] = national.get(y, 0) + n
        if profile == LOTTERY:
            k = committee_key(committee)
            lottery.setdefault(k, {})
            lottery[k][y] = lottery[k].get(y, 0) + n
        elif profile == FUND:
            funds.setdefault(grantor, {})
            funds[grantor][y] = funds[grantor].get(y, 0) + n
        elif grantor_key in societies:
            society.setdefault(grantor_key, {})
            y4 = y[:4]
            society[grantor_key][y4] = society[grantor_key].get(y4, 0) + n
    cal, fin = calendar_year(today), financial_year(today)
    out = [_light("The Department's national file of class 4 grants", "national file", national, cal,
                  "the Department's newer file is not held")]
    for k, name in LOTTERY_COMMITTEES.items():
        out.append(_light(f"Lottery {name} Committee", "lottery committee", lottery.get(k, {}), fin,
                          "this committee's newest record is not read"))
    for k in sorted(set(lottery) - set(LOTTERY_COMMITTEES)):
        out.append({**_light(f"Lottery {k} (a committee of the old structure)", "lottery committee", lottery[k], fin, ""),
                    "light": "green", "why": "a committee before 2026/27: no newer record due"})
    for fund, counts in FUNDS.items():
        out.append(_light(fund, "the Department's fund", funds.get(fund, {}),
                          cal if counts == "calendar" else _previous(fin), "this fund's newest record is not read"))
    for key, name in sorted(societies.items()):
        out.append(_light(name, "class 4 society", society.get(key, {}), cal,
                          "no grant of this year in the national file or the society's own lists"))
    for key, _, name in HELD:
        out.append(held_light(key, name, (held or {}).get(key)))
    for key, name in NOT_YET:
        out.append({"funder": name, "kind": "not read yet", "newest": None, "expected": None, "by_year": {},
                    "light": "grey", "why": "asked of the provider (grants plan, 3 December 2026); no reader yet"})
    return out


def _previous(fin: str) -> str:
    a = int(fin[:4]) - 1
    return f"{a}/{str(a + 1)[2:]}"


def problems(lights: list) -> list:
    return [f"{x['funder']}: newest {x['newest'] or 'none'}, {x['expected']} expected ({x['why']})"
            for x in lights if x["light"] == "red"]
