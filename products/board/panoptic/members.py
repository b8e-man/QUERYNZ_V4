"""A sitting member as Panoptic names them (Arthur, 5 December 2026: "the politicians should have the name, then if
they are a minister, the ministry, then if they are a local mp, the electorate, if not, list"):

    Chris Bishop · Minister of Housing, Transport · Hutt South
    Winston Peters · Minister of Foreign Affairs · list

- The name: as the record printed it, honours off ("Hon", "Rt Hon", "Dr"), else the roll's (pub.members.display_name)
  in ordinary case.
- The ministry: the offices the member held on the day, read from Parliament's own written-questions register
  (pub.parliament_written_questions: every question is addressed to a minister in a named office,
  `ministerial_display_name`, and answered by the member who holds it, `minister_name`). An office's holder on a day
  is the member named on the newest question to that office released on or before the day, within WINDOW days; a
  reshuffle moves the office with the next question. The estate holds no ministerial list of its own (the DPMC list is
  not captured) and the Beehive releases' portfolio tags are not paired with a minister, so the questions register is
  the official record held. Offices are ordered by how many questions they drew in the window (the busiest first),
  at most SHOWN areas, then "and N more".
- The electorate: the seat's electorate's name (pub.members.route 'electorate' or 'by-election', the electorate key
  to pub.electorates.name); a list seat reads "list".

Batched: `labels` reads the roll once (the seats asked and every seat sitting on the day) and the questions once,
whatever the number of members on the page.
"""
from __future__ import annotations

import datetime as dt
import re
import unicodedata

from products.board import db
from products.board.panoptic import case

WINDOW = 120            # days: an office not asked about for this long is not read as held
SHOWN = 4               # the most ministerial areas a label names before "and N more"
LONG = 60               # a title longer than this (the Lead Coordination Minister's) is cut at a word, with "…"
SEP = " · "
HONOURS = {"rt", "hon", "right", "honourable", "dr", "sir", "dame", "mr", "mrs", "ms", "miss"}
#: "Minister of X", "Associate Minister for Y", "Minister responsible for Z"; "Minister of State for ..." is a title whole
OFFICE = re.compile(r"^(associate\s+)?minister\s+(?!of\s+state\b)(responsible\s+for|of|for)\s+(.+)$", re.I)


def _fold(x: str) -> str:
    x = unicodedata.normalize("NFKD", x or "")
    x = "".join(c for c in x if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z' ]+", " ", x.replace("’", "'")).split())


def printed_name(name: str) -> str:
    """'Rt Hon Winston Peters' → 'Winston Peters'; 'Bishop, Hon Chris' → 'Chris Bishop'; honours off, case kept."""
    s = " ".join((name or "").split())
    surname, sep, rest = s.partition(", ")
    if sep:
        s = f"{rest} {surname}"
    words = s.split()
    while words and words[0].lower().strip(".") in HONOURS:
        words = words[1:]
    return case.display(" ".join(words))


def _word_case(w: str) -> str:
    """A roll surname word in ordinary case: "BISHOP" → "Bishop", "McKEE" → "McKee", "van" kept."""
    if w.isupper() and len(w) > 1:
        return w[0] + w[1:].lower()
    m = re.match(r"^([A-Z][a-z]+)([A-Z]{2,})$", w)
    return m.group(1) + m.group(2)[0] + m.group(2)[1:].lower() if m else w


def roll_name(name: str) -> str:
    """The roll's "SURNAME, Given Names" as "Given Surname" (the first given name only), in ordinary case."""
    surname, sep, rest = (name or "").partition(",")
    given = [w for w in rest.split() if w.lower().strip(".") not in HONOURS]
    first = _word_case(given[0]) if given else ""
    sur = " ".join("-".join(_word_case(p) for p in w.split("-")) for w in surname.split())
    return " ".join(x for x in (first, sur) if x) if sep else " ".join(_word_case(w) for w in (name or "").split())


def _key(name: str) -> tuple:
    """(given, surname) folded, from the roll's 'SURNAME, Given Names'."""
    surname, _, rest = (name or "").partition(",")
    given = [w for w in _fold(rest).split() if w not in HONOURS]
    return (given[0] if given else "", _fold(surname))


def match(printed: str, roll: list) -> str:
    """The seat key in `roll` [(key, roll name)] whose first given name is the printed name's first word and whose
    surname ends it ('Hon Brooke van Velden' is 'VAN VELDEN, Brooke'); "" where none or more than one."""
    words = [w for w in _fold(printed).split() if w not in HONOURS]
    if len(words) < 2:
        return ""
    whole = " ".join(words)
    got = {k for k, n in roll if _key(n)[0] == words[0] and _key(n)[1] and whole.endswith(" " + _key(n)[1])}
    return got.pop() if len(got) == 1 else ""


def clip(title: str) -> str:
    """A title over LONG characters cut at the last word that fits, with "…"."""
    if len(title) <= LONG:
        return title
    return title[:LONG].rsplit(" ", 1)[0].rstrip(",;'’") + "…"


def ministry(offices: list) -> str:
    """The offices (busiest first) as one phrase: the first SHOWN, whole titles first ("Prime Minister"), then
    "Minister of A, B", then "Associate Minister of C" (each group in the preposition of its first office), then
    "and N more"."""
    offices = [" ".join((o or "").split()) for o in offices if (o or "").strip()]
    whole, full, assoc = [], [], []
    for o in offices[:SHOWN]:
        m = OFFICE.match(o)
        if not m:
            whole.append(clip(o[0].upper() + o[1:]))
        else:
            (assoc if m.group(1) else full).append((" ".join(m.group(2).lower().split()), m.group(3)))
    parts = whole + [f"{head} {g[0][0]} " + ", ".join(a for _, a in g)
                     for head, g in (("Minister", full), ("Associate Minister", assoc)) if g]
    left = len(offices) - SHOWN
    return "; ".join(parts) + (f" and {left} more" if left > 0 else "")


def compose(name: str, offices: list, electorate: str) -> str:
    """name · ministry · electorate (or "list"), the ministry left out where the member held none."""
    return SEP.join(x for x in (name, ministry(offices), electorate or "list") if x)


def holds_day(seat: dict, day: dt.date) -> bool:
    """The seat holds `day`: from from_on, to ended_on (inclusive) or to_by (the next Parliament's first day, exclusive:
    lessons/a-term-that-ends-on-the-next-polling-day-covers-that-day-twice-so-read-its-end-as-exclusive.md)."""
    return (seat["from_on"] is not None and seat["from_on"] <= day
            and (seat.get("ended_on") is None or seat["ended_on"] >= day)
            and (seat.get("to_by") is None or seat["to_by"] > day))


def last_day(seat: dict, today: dt.date) -> dt.date:
    """The newest day the seat held, up to `today`."""
    ends = [today] + ([seat["ended_on"]] if seat.get("ended_on") else []) \
        + ([seat["to_by"] - dt.timedelta(days=1)] if seat.get("to_by") else [])
    return min(ends)


def offices_on(conn, day: dt.date, roll: list) -> tuple:
    """({seat key: [office, ...]}, {seat key: the name the register prints}) on `day`, busiest first, for the seats in
    `roll` [(key, roll name)]: one query."""
    got = db.rows(conn, "select office, holder, n from ("
                        " select ministerial_display_name as office, minister_name as holder,"
                        "  count(*) over (partition by ministerial_display_name, minister_name) as n,"
                        "  row_number() over (partition by ministerial_display_name"
                        "   order by question_released_on desc, question_number desc) as rk"
                        " from pub.parliament_written_questions where question_released_on > %s"
                        "  and question_released_on <= %s and coalesce(ministerial_display_name, '') <> ''"
                        "  and coalesce(minister_name, '') <> '') x where rk = 1",
                  (day - dt.timedelta(days=WINDOW), day))
    seats: dict = {}
    names: dict = {}
    for r in got:
        k = match(r["holder"], roll)
        if k:
            seats.setdefault(k, []).append((-int(r["n"] or 0), r["office"]))
            names.setdefault(k, r["holder"])
    return {k: [o for _, o in sorted(v)] for k, v in seats.items()}, names


def _roll(conn, seats: list, day: dt.date) -> list:
    """The seats `seats` and every seat sitting on `day`, each with its electorate's name: one query."""
    return db.rows(conn, "select m.key, m.name, m.display_name, m.route, m.from_on, m.to_by, m.ended_on, "
                         "e.name as electorate_name from pub.members m left join pub.electorates e on e.key = m.electorate "
                         "where m.key = any(%s) or (m.from_on <= %s and (m.ended_on is null or m.ended_on >= %s) "
                         "and (m.to_by is null or m.to_by > %s))", (list(seats), day, day, day))


def _where(r: dict) -> str:
    """The seat's electorate's name, or "" for a list seat."""
    return (r.get("electorate_name") or "") if r.get("route") in ("electorate", "by-election") else ""


def labels(conn, seats, day: dt.date, printed: dict = None) -> dict:
    """{seat key: "Name · Ministry · Electorate"} for the pub.members keys `seats` on `day`; `printed` {seat: the name
    as the record printed it} names them where given. Two queries whatever the number of seats; a key the roll does
    not hold is left out."""
    seats = sorted({s for s in seats if s})
    if not seats or day is None:
        return {}
    rows = _roll(conn, seats, day)
    by = {r["key"]: r for r in rows}
    roll = [(r["key"], r["name"]) for r in rows if holds_day(r, day)]
    held, holder = offices_on(conn, day, roll)
    printed = printed or {}
    out = {}
    for s in seats:
        r = by.get(s)
        if r is None:
            continue
        name = printed_name(printed.get(s) or holder.get(s) or "") or roll_name(r["name"])
        out[s] = compose(name, held.get(s, []) if holds_day(r, day) else [], _where(r))
    return out


def by_name(conn, names, day: dt.date) -> dict:
    """{printed name: label} for names as a record prints them ("Hon Ann Alpha", the diaries' minister), each the one
    seat sitting on `day` whose first given name and surname agree (match); a name no seat or two seats answer is left
    out. Two queries whatever the number of names."""
    names = sorted({n for n in names if n})
    if not names or day is None:
        return {}
    rows = _roll(conn, [], day)
    roll = [(r["key"], r["name"]) for r in rows if holds_day(r, day)]
    seat = {n: match(n, roll) for n in names}
    want = {s for s in seat.values() if s}
    if not want:
        return {}
    held, _ = offices_on(conn, day, roll)
    by = {r["key"]: r for r in rows}
    out = {}
    for n, s in seat.items():
        if s:
            out[n] = compose(printed_name(n), held.get(s, []), _where(by[s]))
    return out


def label(conn, seat: str, day: dt.date, printed: str = "") -> str:
    """One seat's label (labels for one); "" where the roll does not hold the seat."""
    return labels(conn, [seat], day, {seat: printed} if printed else None).get(seat, "")
