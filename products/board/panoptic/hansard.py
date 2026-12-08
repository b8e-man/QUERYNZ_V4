"""Panoptic's Parliament domain (docs/research/panoptic-plan-2026-12-04.md): what the House did, as a front page.

A story is one of two things:
- a section of a sitting day (pub.hansard_day_sections, the hansard-day split of every daily PDF the store holds,
  2003 onwards; Arthur, 5 December 2026: the old estate's copy, pub.hansard_sections, held 137 days and its drafts of
  22 and 23 September 2026 stop at question time): a bill's debate, a question for oral answer, a general debate, the
  House's own business. Headline the section's title (a bill's stage under the bill the section before it names),
  blurb the kind of business and how many members spoke, names the members who spoke (pub.hansard_day_turns, the
  roster's name), each opened on the board as the House seat a confirmed link joins the turn to (`house:<pub.members
  key>`, rule member-on-the-day; never matched here by name, plan 4.9). The inspector shows the section's text, cut
  from the stored record by the same split (registers.hansard.split, pure), and its speakers in order.
- a written question (pub.parliament_written_questions): "X asked the Minister of Y: ...". A question text the lane
  flags as naming an address is never printed (hard limit 15).

The front page is batched by sitting day (Arthur, 4 December 2026): a section per day, newest first, its stories in
the House's own order (section_index), and no lead story; the written questions follow in one section of their own,
newest released first (they are released on days the House does not sit). The kind of business (Bills, Questions for
oral answer, Debates, The House) is each story's tag and the `kind` filter. A section of the day with no member's
turn, no bill and no debate (the karakia, the Clerk reading the papers) is not a story.

Connections: the confirmed links (pub.links) the story's members have to registers other than the House's own
(hansard, parliament, house), read in one query per page; a member's own speech turns and questions never count.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import re

from products.board import db
from products.board.panoptic import members as politicians
from products.board.panoptic.domain import Domain, Filter, Name, Story

#: a section's inspector address: Panoptic's own, read by `inspect` below (no catalogued row carries the text)
OWN_REF = "hansard_day"

#: the section headings, in the front page's order; the `kind` filter's values are their keys
KINDS = (("bills", "Bills"), ("oral", "Questions for oral answer"), ("debates", "Debates"), ("house", "The House"),
         ("written", "Written questions"))
SECTION = dict(KINDS)
OWN_REGISTERS = ["hansard", "parliament", "house"]   # a member's links inside the House's own registers never count
CAP = 1500          # the most rows of one kind a page reads before it filters
SEAT_RULE = "member-on-the-day%"
DEBATE_WORDS = ("debate", "motions", "urgency", "valedictory", "maiden statement", "ministerial statement",
                "obituar", "budget statement")
ORAL_WORDS = ("oral question", "amended answers", "urgent question")
BILL_WORDS = ("bills", "committee of the whole", "house in committee", "introduction of bills")
WQ_TITLE = re.compile(r"^\s*\d+\s*\(\d{4}\)\.\s*(.+?)\s+to the\s+", re.I)
NOT_SHOWN = "the question's text is not shown: the lane flags it as naming an address"


def business(proceeding: str, bill_title: str) -> str:
    """The kind of business a section is, one of KINDS' keys (never 'written')."""
    p = (proceeding or "").strip().lower()
    if (bill_title or "").strip():
        return "bills"
    if any(w in p for w in ORAL_WORDS):
        return "oral"
    if p.startswith(BILL_WORDS) or any(w in p for w in BILL_WORDS[1:3]):
        return "bills"
    if any(w in p for w in DEBATE_WORDS):
        return "debates"
    return "house"


def speaker_name(as_read: str) -> str:
    """The old roster's "Surname, Hon First" as "Hon First Surname"."""
    s = (as_read or "").strip()
    surname, sep, rest = s.partition(", ")
    return f"{rest} {surname}".strip() if sep else s


#: a section whose heading is only a bill's stage: its bill is the one the section before it names
STAGE = re.compile(r"^(first|second|third) reading|^in committee|^committee of the whole|^referral to select committee"
                   r"|^legislative statement|^consideration of|^instruction to|^procedural motion|^report of", re.I)


def carried(rows: list) -> list:
    """The sections with a stage's bill carried from the section before it on the same day (the daily PDF prints the
    bill once, over its first stage: "PLANNING BILL — Legislative Statement", then "Third Reading")."""
    out, last = [], {}
    for r in rows:
        r = dict(r)
        bill = (r.get("bill_title") or "").strip()
        day = r.get("sitting_on")
        if bill:
            last[day] = bill
        elif STAGE.match((r.get("subject") or "").strip()) and last.get(day):
            r["bill_title"] = last[day]
        out.append(r)
    return out


def headline_of(kind: str, proceeding: str, subject: str, bill_title: str, first: str = "") -> str:
    subject = (subject or "").strip()
    proceeding = (proceeding or "").strip()
    if kind == "bills":
        bill = (bill_title or "").strip()
        if bill and subject and bill.lower() not in subject.lower():
            return f"{bill} — {subject}"            # a stage under its bill: "PLANNING BILL — Third Reading"
        return subject if bill and subject else (bill or subject or proceeding or "A bill")
    if kind == "oral":
        what = f"an oral question: {subject}" if subject else "an oral question"
        return f"{first} asked {what}" if first else what[0].upper() + what[1:]
    if subject and proceeding and subject.lower() != proceeding.lower() and kind == "house":
        return f"{proceeding}: {subject}"
    return subject or proceeding or "The House"


def _date(x) -> str:
    return f"{x.day} {x:%B %Y}" if isinstance(x, dt.date) else str(x or "")


def _words(x: str) -> list:
    return [w for w in re.split(r"[^\w']+", (x or "").lower()) if w]


def _has_words(text: str, value: str) -> bool:
    hay = (text or "").lower()
    return all(w in hay for w in _words(value))


def _seats(conn, refs: list) -> dict:
    """{turn or question ref: house seat key}, the confirmed member-on-the-day links; one query for every ref given."""
    if not refs:
        return {}
    out = {}
    for r in db.rows(conn, "select row_a, row_b from pub.links where grade = 'confirmed' and rule like %s "
                           "and (row_a = any(%s) or row_b = any(%s))", (SEAT_RULE, refs, refs)):
        a, b = r["row_a"], r["row_b"]
        if a.startswith("house:") and b in refs:
            out[b] = a[len("house:"):]
        elif b.startswith("house:") and a in refs:
            out[a] = b[len("house:"):]
    return out


HONOURS = {"rt", "hon", "right", "honourable", "dr", "sir", "dame", "mr", "mrs", "ms", "miss"}


def _surname_first(name: str) -> tuple:
    """("bishop", "chris") from the roster's "Bishop, Hon Chris" or the register's "BISHOP, Chris"."""
    surname, _, rest = (name or "").partition(",")
    given = [w for w in re.sub(r"[.’']", "", rest).lower().split() if w not in HONOURS]
    return " ".join(surname.lower().split()), (given[0] if given else "")


def seats_on_day(conn, roster_names: list, day) -> dict:
    """{roster name: pub.members key} for the members who sat on `day` (Arthur, 5 December 2026: "why are these names
    not linked"): the split's roster name ("Jones, Hon Shane") is the seat whose surname and first given name agree
    ("JONES, Shane Geoffrey") and whose term holds the day (from_on to ended_on), the latest such seat; one seat only,
    never a guess between two. The register holds the 2020 and 2023 Parliaments: an earlier day links nobody. The
    links lane's member-on-the-day links join the old copy's turns, whose keys the split's do not share."""
    if day is None:
        return {}
    return {n: k for (_, n), k in seats_on_days(conn, {day: roster_names}).items()}


def seats_on_days(conn, by_day: dict) -> dict:
    """{(day, roster name): pub.members key} for {day: [roster name]}, as seats_on_day reads each day; one query for
    every day given."""
    by_day = {d: sorted(set(n for n in ns if n)) for d, ns in by_day.items() if d is not None}
    by_day = {d: ns for d, ns in by_day.items() if ns}
    if not by_day:
        return {}
    rows = db.rows(conn, "select key, name, from_on, ended_on from pub.members where from_on <= %s "
                         "and (ended_on is null or ended_on >= %s)", (max(by_day), min(by_day)))
    out = {}
    for day, names in by_day.items():
        by: dict = {}
        for m in rows:
            if m["from_on"] <= day and (m["ended_on"] is None or m["ended_on"] >= day):
                by.setdefault(_surname_first(m["name"]), []).append(m)
        for n in names:
            got = by.get(_surname_first(n), [])
            if got:
                latest = max(m["from_on"] for m in got)
                best = [m for m in got if m["from_on"] == latest]
                if len(best) == 1:
                    out[(day, n)] = best[0]["key"]
    return out


def _members(conn, keys) -> dict:
    keys = sorted(set(k for k in keys if k))
    if not keys:
        return {}
    return {r["key"]: r for r in db.rows(conn, "select key, display_name, name_key, party, electorate from pub.members "
                                                "where key = any(%s)", (keys,))}


def connections(conn, refs, own=OWN_REGISTERS) -> dict:
    """{ref: confirmed links to registers outside `own`}: one query for the page."""
    refs = sorted(set(r for r in refs if r))
    if not refs:
        return {}
    got = db.rows(conn, "select ref, count(*) as n from ("
                        " select row_a as ref from pub.links where row_a = any(%s) and grade = 'confirmed'"
                        "   and split_part(row_b, ':', 1) <> all(%s)"
                        " union all"
                        " select row_b from pub.links where row_b = any(%s) and grade = 'confirmed'"
                        "   and split_part(row_a, ':', 1) <> all(%s)) x group by ref", (refs, list(own), refs, list(own)))
    return {r["ref"]: int(r["n"]) for r in got}


def _keep(story: Story, people: list, f: dict) -> bool:
    """The filters a story's own fields answer: member, party, name, place, word."""
    member = (f.get("member") or "").strip()
    if member:
        ok = any(p["name_key"] == member.lower() or _has_words(p["as_read"], member) for p in people)
        if not ok:
            return False
    party = (f.get("party") or "").strip()
    if party and not any((p["party"] or "").lower() == party.lower() for p in people):
        return False
    name = (f.get("name") or "").strip()
    if name and not any(_has_words(n.text, name) for n in story.names):
        return False
    place = (f.get("place") or "").strip()
    if place and not any(_has_words(p["electorate"].replace("-", " ").replace("/", " "), place) for p in people) \
            and not _has_words(story.headline, place):
        return False
    q = (f.get("q") or "").strip()
    if q and not _has_words(f"{story.headline} {story.blurb}", q):
        return False
    return True


def _person(as_read: str, seat: str, members: dict) -> dict:
    m = members.get(seat) or {}
    return {"as_read": as_read, "seat": seat, "name_key": (m.get("name_key") or "").lower(), "party": m.get("party") or "",
            "electorate": m.get("electorate") or ""}


def debates(conn, since: dt.date, until: dt.date, f: dict) -> list:
    """[(Story, [person])] for the sitting days' sections in the window."""
    kind = (f.get("kind") or "").strip()
    if kind == "written":
        return []
    # every section of the days in the window, in the House's order (a word filter is the stories' own, below: a
    # bill's stage takes its name from the section before it)
    sql = ("select key, sitting_on, section_index, proceeding, subject, bill_title, turns, url "
           "from pub.hansard_day_sections where sitting_on between %s and %s "
           "order by sitting_on desc, section_index limit %s")
    sections = [s for s in carried(db.rows(conn, sql, (since, until, CAP)))
                if not kind or business(s["proceeding"], s["bill_title"]) == kind]
    if not sections:
        return []
    days = sorted({s["sitting_on"] for s in sections})
    turns = {}
    for t in db.rows(conn, "select key, sitting_on, section_index, ordinal, member_name, label_as_read "
                           "from pub.hansard_day_turns where sitting_on = any(%s) and member_id is not null "
                           "order by sitting_on, section_index, ordinal", (days,)):
        t = dict(t)
        t["member_name"] = (t.get("member_name") or "").strip() or (t.get("label_as_read") or "").strip()
        if t["member_name"]:
            turns.setdefault((t["sitting_on"], t["section_index"]), []).append(t)
    pdfs = {r["sitting_on"]: r for r in db.rows(conn, "select sitting_on, document from pub.hansard_days "
                                                      "where sitting_on = any(%s) and document <> ''", (days,))}
    # a turn's seat is the seat held that day by the roster name (seats_on_day, as the inspector reads it), for every
    # day of the page at once. Never the links lane's member-on-the-day links: they join the old copy's turns, whose
    # keys the split's reuse for other turns ("2026-09-23/10/1" is Ryan Hamilton in the split, Chris Hipkins in the
    # old copy), so a link would name the wrong member
    by_day: dict = {}
    for ts in turns.values():
        for t in ts:
            by_day.setdefault(t["sitting_on"], []).append(t["member_name"])
    on_day = seats_on_days(conn, by_day)
    seats = {f"hansard:{t['key']}": on_day[(t["sitting_on"], t["member_name"])] for ts in turns.values() for t in ts
             if (t["sitting_on"], t["member_name"]) in on_day}
    members = _members(conn, seats.values())
    out = []
    for s in sections:
        mine = turns.get((s["sitting_on"], s["section_index"]), [])
        k = business(s["proceeding"], s["bill_title"])
        if not mine and not (s["bill_title"] or "").strip() and not (k == "debates" and (s["turns"] or 0) > 0):
            continue                                    # the karakia, the Clerk, a heading: no member, no bill, no debate
        people, seen = [], set()
        for t in mine:
            who = t["member_name"].strip()
            if who in seen:
                continue
            seen.add(who)
            people.append(_person(who, seats.get(f"hansard:{t['key']}", ""), members))
        what = SECTION[k] if k != "house" else ((s["proceeding"] or "").strip() or "The House")
        n = len(people)
        blurb = f"{what}. " + (f"{n} member{'s' if n != 1 else ''} spoke in {len(mine)} turn{'s' if len(mine) != 1 else ''}."
                                if n else "No member's turn is held for this section.")
        parties = sorted({p["party"] for p in people if p["party"]})
        pdf = pdfs.get(s["sitting_on"])
        if pdf:
            source, label = f"/doc/{pdf['document']}", f"Hansard daily PDF, {_date(s['sitting_on'])}"
        elif s.get("url"):
            source, label = s["url"], f"Hansard transcript, {_date(s['sitting_on'])} (hansard.parliament.nz)"
        else:
            source, label = "", "not held"
        story = Story(
            key=f"hansard:{s['key']}", on=s["sitting_on"], inspect=f"hansard_day:{s['key']}",
            headline=headline_of(k, s["proceeding"], s["subject"], s["bill_title"],
                                 speaker_name(people[0]["as_read"]) if people else ""),
            blurb=blurb, section=day_heading(s["sitting_on"]),
            names=tuple(Name(speaker_name(p["as_read"]), "person", f"house:{p['seat']}" if p["seat"] else "")
                        for p in people[:8]),
            source=source, source_label=label,
            tags=(("kind", k),) + tuple(("party", p) for p in parties))
        out.append((story, people, s["section_index"]))
    return out


def day_heading(d: dt.date) -> str:
    """A sitting day's section heading: "Tuesday 23 September 2026"."""
    return f"{d:%A} {d.day} {d:%B %Y}"


def written(conn, since: dt.date, until: dt.date, f: dict) -> list:
    """[(Story, [person])] for the written questions released in the window."""
    kind = (f.get("kind") or "").strip()
    if kind and kind != "written":
        return []
    sql = ("select key, title, minister_name, ministerial_display_name, question_number, question_year, "
           "question_released_on, reply_present, question_text, question_text_names_address, document, citation_url "
           "from pub.parliament_written_questions where question_released_on between %s and %s")
    params = [since, until]
    q = (f.get("q") or "").strip()
    if q:
        sql += " and (title ilike %s or ministerial_display_name ilike %s or (question_text ilike %s and not question_text_names_address))"
        params += [f"%{q}%"] * 3
    member = (f.get("member") or "").strip()
    for w in _words(member)[-1:]:                       # the surname narrows the read; the seat decides below
        sql += " and (title ilike %s or minister_name ilike %s)"
        params += [f"%{w}%"] * 2
    sql += " order by question_released_on desc, question_number desc limit %s"
    params.append(CAP)
    rows = db.rows(conn, sql, tuple(params))
    if not rows:
        return []
    refs = [f"parliament:{r['key']}#{part}" for r in rows for part in ("asker", "minister")]
    seats = _seats(conn, refs)
    members = _members(conn, seats.values())
    out = []
    for r in rows:
        m = WQ_TITLE.match(r["title"] or "")
        asker = m.group(1).strip() if m else ""
        aseat, mseat = seats.get(f"parliament:{r['key']}#asker", ""), seats.get(f"parliament:{r['key']}#minister", "")
        if not asker:
            asker = (members.get(aseat) or {}).get("display_name") or "A member"
        office = (r["ministerial_display_name"] or "").strip() or "Minister"
        office = office[0].upper() + office[1:]
        head = f"{asker} asked the {office}"
        text = " ".join((r["question_text"] or "").split())
        if r["question_text_names_address"]:
            head += f" ({NOT_SHOWN})"
        elif text:
            head += ": " + (text if len(text) <= 160 else text[:157].rstrip() + "...")
        number = f"{r['question_number']} ({r['question_year']})"
        blurb = f"Written question {number}. " + ("The reply is held." if r["reply_present"] else "No reply held yet.")
        minister = (r["minister_name"] or "").strip()
        if minister:
            blurb += f" Minister: {minister}."
        people = [_person(asker, aseat, members)]
        names = [Name(asker, "person", f"house:{aseat}" if aseat else "")]
        if minister:
            people.append(_person(minister, mseat, members))
            names.append(Name(minister, "person", f"house:{mseat}" if mseat else ""))
        if r.get("citation_url"):
            source, label = r["citation_url"], f"written question {number}"
        elif r.get("document"):
            source, label = f"/doc/{r['document']}", f"written question {number} (the API's record)"
        else:
            source, label = "", "not held"
        parties = sorted({p["party"] for p in people if p["party"]})
        story = Story(key=f"parliament:{r['key']}", on=r["question_released_on"], inspect=f"parliament_written_questions:{r['key']}", headline=head, blurb=blurb,
                      section=SECTION["written"], names=tuple(names), source=source, source_label=label,
                      tags=(("kind", "written"),) + tuple(("party", p) for p in parties))
        out.append((story, people, 0))
    return out


def _share(groups: list, limit: int) -> list:
    """Each group's head (already newest first), every group its fair share of `limit`, the unused shares passed on."""
    groups = [g for g in groups if g]
    chosen, left = [], limit
    for i, g in enumerate(groups):
        share = -(-left // (len(groups) - i))          # the earlier sections round up
        others = sum(len(x) for x in groups[i + 1:])
        take = max(share, left - others)
        chosen += g[:take]
        left -= len(g[:take])
    return chosen


def named(found: list, conn) -> list:
    """The stories with each member who holds a seat named as Panoptic names a politician (members.labels: "Chris
    Bishop · Minister of Housing, Transport · Hutt South"), on the newest day the page's stories hold; one read of the
    roll and one of the questions register for the page."""
    days = [st.on for g in found for st, _, _ in g if st.on]
    printed = {p["seat"]: p["as_read"] for g in found for _, people, _ in g for p in people if p["seat"]}
    if not days or not printed:
        return found
    said = politicians.labels(conn, printed, max(days), printed)

    def relabel(n):
        return dataclasses.replace(n, text=said[n.ref[6:]]) if n.ref.startswith("house:") and n.ref[6:] in said else n
    return [[(dataclasses.replace(st, names=tuple(relabel(n) for n in st.names)), people, i) for st, people, i in g]
            for g in found]


def stories(conn, since: dt.date, until: dt.date, f: dict, limit: int) -> list:
    """Sitting days newest first, each in the House's order, then the written questions newest first. The limit is
    shared between the kinds of business (each kind's newest kept), so one busy kind does not crowd out the rest."""
    f = f or {}
    found = named([debates(conn, since, until, f), written(conn, since, until, f)], conn)
    refs = {f"house:{p['seat']}" for g in found for _, people, _ in g for p in people if p["seat"]}
    counts = connections(conn, refs)
    by_kind = {key: [] for key, _ in KINDS}
    index = {}
    for g in found:
        for story, people, i in g:
            if not _keep(story, people, f):
                continue
            n = sum(counts.get(f"house:{s}", 0) for s in {p["seat"] for p in people if p["seat"]})
            by_kind[dict(story.tags)["kind"]].append(dataclasses.replace(story, connections=n))
            index[story.key] = i
    for kept in by_kind.values():
        kept.sort(key=lambda s: (s.on, -index[s.key]), reverse=True)
    out = _share(list(by_kind.values()), limit)
    out.sort(key=lambda s: (dict(s.tags)["kind"] == "written", -s.on.toordinal(), index[s.key]))
    return out


def newest(conn) -> dict:
    """The newest day each source holds, for the empty-window line: {'sitting': date|None, 'written': date|None}."""
    got = db.rows(conn, "select (select max(sitting_on) from pub.hansard_day_sections) as sitting, "
                        "(select max(question_released_on) from pub.parliament_written_questions) as written")
    return got[0] if got else {"sitting": None, "written": None}


def empty(conn, since=None, until=None, f=None) -> str:
    n = newest(conn)
    return (f"Nothing in this window. The newest sitting day held is {n.get('sitting') or 'none'} and the newest "
            f"written question {n.get('written') or 'none'}: the new Parliament's sittings are asked of the provider "
            "(estate-parliament-since-election@2026-12-04).")


def members_choice(conn) -> list:
    """The members holding a seat (no end on the roll), by name; the value is the roll's name key."""
    rows = db.rows(conn, "select distinct name_key, display_name, party from pub.members "
                         "where to_by is null and ended_on is null and name_key <> '' order by display_name")
    return [(r["name_key"], f"{r['display_name']} ({r['party']})" if r["party"] else r["display_name"]) for r in rows]


def parties_choice(conn) -> list:
    rows = db.rows(conn, "select distinct party from pub.members where to_by is null and ended_on is null "
                         "and party <> '' order by party")
    return [(r["party"], r["party"]) for r in rows]


def kinds_choice(conn=None) -> list:
    return list(KINDS)


LIMITS = ("Hansard is placed by the sitting day, a written question by the day Parliament released it. Measured 4 "
          "December 2026: the newest sitting day held is 23 September 2026 and the newest written question 1 October "
          "2026; the House rose before the 7 November election and the provider's last capture of the daily PDFs was "
          "26 October, so a sitting of the new Parliament is not yet held and a recent week reads empty. Sections are "
          "the hansard-day split of each daily PDF (2003 onwards), each section's text cut from the stored record; a "
          "section with no member's turn, no bill and no debate is not a story. A member is named on the board only where a confirmed link joins the turn to a House "
          "seat; party and member filters read that seat, so a turn without one is found by the name as printed only. "
          "Connections count a member's confirmed links outside Hansard, Parliament and the House rolls.")

def _paragraphs(lines: list) -> list:
    """pdftotext's layout lines as paragraphs: a blank line or a speaker's line starts one, the rest join."""
    out, cur = [], []
    for raw in lines:
        x = " ".join(raw.split())
        if not x:
            if cur:
                out.append(" ".join(cur))
                cur = []
            continue
        cur.append(x)
    if cur:
        out.append(" ".join(cur))
    return out


def section_text(conn, row: dict) -> list:
    """The section's paragraphs, cut from the day's stored record by the hansard-day split; [] when it cannot be."""
    import json
    from registers.hansard.split import split as cut
    from support.docstore import landing
    sha = row.get("document") or ""
    if not sha:
        return []
    rec = json.loads(landing.read_bytes(sha))
    day = cut(rec.get("text") or "", str(row["sitting_on"]))
    i = int(row["section_index"])
    if not 0 <= i < len(day.sections):
        return []
    sec = day.sections[i]
    cuts = [0] + [t.start for t in sec.turns if t.start > 0] + [len(sec.lines)]   # a paragraph a speech turn
    return [" ".join(_paragraphs(sec.lines[a:b])) for a, b in zip(cuts, cuts[1:]) if _paragraphs(sec.lines[a:b])]


def member(conn, key: str):
    """A House seat's own inspector (`members:<key>`): the row whole (record.inspect), titled as Panoptic names a
    politician on the seat's newest day (members.label); the rows it names open in the Hansard inspector."""
    from products.board.panoptic import href, record
    x = record.inspect(conn, f"members:{key}", lambda r: href(DOMAIN.key, {}, open=r))
    got = db.rows(conn, "select from_on, to_by, ended_on from pub.members where key = %s", (key,))
    said = politicians.label(conn, key, politicians.last_day(got[0], dt.date.today())) if got else ""
    return dataclasses.replace(x, title=said) if said else x


def inspect(conn, ref: str):
    """`hansard_day:<section key>`: the section's heading, its speakers in order and its text."""
    from products.board.panoptic.domain import Inspection, Line
    view, _, key = ref.partition(":")
    if view == "members" and key:
        return member(conn, key)
    if view != OWN_REF or not key:
        return None
    rows = db.rows(conn, "select key, sitting_on, section_index, heading, proceeding, subject, bill_title, turns, url, "
                         "document from pub.hansard_day_sections where key = %s", (key,))
    if not rows:
        return Inspection(title="This section is not held", sections=(("", (Line(key),)),))
    r = rows[0]
    near = carried(db.rows(conn, "select key, sitting_on, section_index, subject, bill_title from pub.hansard_day_sections "
                                 "where sitting_on = %s and section_index <= %s order by section_index",
                           (r["sitting_on"], r["section_index"])))
    bill = next((x["bill_title"] for x in near if x["key"] == key), r.get("bill_title"))
    k = business(r["proceeding"], bill)
    turns = db.rows(conn, "select key, ordinal, member_name, label_as_read, role_text from pub.hansard_day_turns "
                          "where sitting_on = %s and section_index = %s order by ordinal",
                    (r["sitting_on"], r["section_index"]))
    seats = seats_on_day(conn, [t["member_name"] for t in turns if t["member_name"]], r["sitting_on"])
    who_spoke: dict = {}                            # each speaker once, in the order of their first turn
    for t in turns:
        who = speaker_name(t["member_name"]) if t["member_name"] else (t["label_as_read"] or "")
        x = who_spoke.setdefault(who, {"n": 0, "role": "", "seat": "", "printed": not t["member_name"]})
        x["n"] += 1
        x["role"] = x["role"] or (t["role_text"] or "")
        x["seat"] = x["seat"] or seats.get(t["member_name"] or "", "")
    # a member holding a seat named as Panoptic names a politician (members.py) on the day; the role the record prints
    # over the turn stays beside it ("as printed: Minister of Finance")
    printed = {x["seat"]: who for who, x in who_spoke.items() if x["seat"]}
    said = politicians.labels(conn, printed, r["sitting_on"], printed)
    speakers = tuple(Line(said.get(x["seat"], who),
                          " · ".join(y for y in (f"as printed: {x['role']}" if x["role"] and x["seat"] in said else x["role"],
                                                 f"{x['n']} turn{'s' if x['n'] != 1 else ''}",
                                                 "as printed" if x["printed"] else "") if y),
                          ref=f"house:{x['seat']}" if x["seat"] else "", kind="person") for who, x in who_spoke.items())
    try:
        text = tuple(Line(p) for p in section_text(conn, r))
    except Exception as e:                          # a record that cannot be read or split: said, never blank
        text = (Line(f"the text could not be cut from the stored record: {type(e).__name__}"),)
    sections = (("Speakers, in order", speakers),) if speakers else ()
    sections += (("The text", text or (Line("no text under this heading"),)),)
    links = tuple(x for x in ((f"the daily PDF, {_date(r['sitting_on'])}", r.get("url") or ""),
                              ("the stored record", f"/doc/{r['document']}" if r.get("document") else "")) if x[1])
    head = headline_of(k, r["proceeding"], r["subject"], bill)
    when = " · ".join(x for x in (day_heading(r["sitting_on"]), (r["proceeding"] or "").strip()) if x)
    return Inspection(title=head, when=when, links=links, sections=sections)


DOMAIN = Domain(
    key="hansard", label="Hansard", date_column="hansard_day_sections.sitting_on; parliament_written_questions.question_released_on",
    stories=stories,
    filters=(Filter("member", "Member", "choice", members_choice), Filter("party", "Party", "choice", parties_choice),
             Filter("kind", "Kind of business", "choice", kinds_choice)),
    limits=LIMITS, sections=(), empty=empty, lead=False, ordered=True, inspect=inspect)
