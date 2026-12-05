"""The ministers' diaries as Panoptic shows them across ministers (Arthur, 5 December 2026: "lets come up with a new
format for the ministers diaries ... represent multiple diaries usefully" and, of the plan, "do the whole lot").

Four tabs beside the diary itself (diaries.py), each read from the lane's rules reading of who from outside each
meeting was with (`pub.minister_diary_parties`, `pub.minister_diary_meetings`; registers/ministers_diaries/parties.py):

  - Who gets access: each outside party, ranked by how many ministers it met in the window, then by meetings; a
    section per sector, media last. The model is the access rankings of Integrity Watch EU and Open Access UK, and
    RNZ's and the Grattan Institute's diary studies: who keeps getting face time, across ministers.
  - Rounds: one party meeting three or more ministers within 14 days (a sector working through a decision); media
    left out.
  - Across the ministers: a grid, a minister a row and a week a column, each cell the outside meetings that week; a
    week after the minister's newest released day is grey ("not released"), never zero.
  - Connections: a meeting whose attendee the links lane has confirmed as a row of another register (a company, a
    charity, a donor), with what that row is.

Diaries are released monthly and in arrears, so every tab's window, when none is asked, is the 13 weeks ending on the
newest day any release covers (`window`). A sector is the lane's reading by words, for grouping, never a fact about
the body. Nothing here reads a location, and an entry whose meeting or attendees name an address has no party
(the lane leaves them out) and is never a connection.
"""
from __future__ import annotations

import datetime as dt
import re
import html as _html

from products.board import db
from products.board.panoptic.domain import Domain, Filter, Inspection, Line, Name, Story
from products.board.panoptic import members

WEEKS = 13
ROUND_DAYS, ROUND_MINISTERS = 14, 3
SECTION_ORDER = ("business", "industry body", "iwi and Māori", "union", "community", "education", "health",
                 "local government", "international", "parliament", "other", "media")
LIMITS = ("Who a minister met is read by rules from each meeting's title and attendees (registers/ministers_diaries/"
          "parties.py): an outside party is a body, or a person the release names, never a ministry, officials, the "
          "House's members or a bare group; its sector is a reading by words, for grouping, never a fact about the body. "
          "Diaries are released monthly and in arrears, so the window, unless one is asked, is the 13 weeks ending on "
          "the newest released day. A diary records formal engagements only: a body absent here may have met a "
          "minister in a way no diary shows.")


def esc(x) -> str:
    return _html.escape(str(x if x is not None else ""), quote=True)


def heading(sector: str) -> str:
    s = sector or "other"
    return s[:1].upper() + s[1:]


def bare(minister: str) -> str:
    """'Hon Nicola Willis' → 'Nicola Willis' (the diaries' own form, titles off)."""
    m = (minister or "").strip()
    for t in ("Rt Hon ", "Hon Dr ", "Hon "):
        if m.startswith(t):
            return m[len(t):]
    return m


def newest(conn) -> dt.date | None:
    got = db.rows(conn, "select max(entry_on) as d from pub.minister_diary_entries where entry_on <= current_date")
    return got[0]["d"] if got else None


def window(conn, today: dt.date) -> tuple:
    """The 13 weeks ending on the newest released day (today where nothing is released)."""
    until = min(newest(conn) or today, today)
    return until - dt.timedelta(weeks=WEEKS) + dt.timedelta(days=1), until


def _filters(f: dict, alias: str = "p") -> tuple:
    sql, params = "", []
    if f.get("minister"):
        sql += f" and {alias}.minister = %s"
        params.append(f["minister"])
    if f.get("sector"):
        sql += f" and {alias}.sector = %s"
        params.append(f["sector"])
    for k in ("name", "q"):
        if f.get(k):
            sql += f" and {alias}.name ilike %s"
            params.append("%" + f[k].replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%")
    return sql, params


def ministers(conn) -> list:
    return [(r["minister"], r["minister"]) for r in db.rows(
        conn, "select distinct minister from pub.minister_diary_entries where entry_on >= current_date - 730 "
              "and coalesce(minister, '') <> '' order by minister")]


def sectors(conn) -> list:
    return [(s, heading(s)) for s in SECTION_ORDER]


# ── who gets access ────────────────────────────────────────────────────────────────────────────────────────────

def access(conn, since, until, f: dict, limit: int) -> list:
    where, params = _filters(f)
    rows = db.rows(conn,
                   "select p.folded, mode() within group (order by p.name) as name, "
                   "mode() within group (order by p.sector) as sector, mode() within group (order by p.kind) as kind, "
                   "count(distinct p.entry) as meetings, count(distinct p.minister) as ministers, "
                   "array_agg(distinct p.minister) as who, array_agg(distinct p.portfolio) as portfolios, "
                   "max(p.entry_on) as last, max(p.register_ref) as register_ref from pub.minister_diary_parties p "
                   "where p.entry_on between %s and %s" + where +
                   " group by p.folded order by ministers desc, meetings desc, p.folded limit %s",
                   [since, until] + params + [limit])
    out = []
    for r in rows:
        who = sorted(bare(m) for m in r["who"] if m)
        met = f"met {r['ministers']} ministers" if r["ministers"] > 1 else f"met {who[0] if who else 'a minister'}"
        blurb = (f"{r['meetings']} {'meeting' if r['meetings'] == 1 else 'meetings'}"
                 + (f" · {', '.join(who[:5])}{' and others' if len(who) > 5 else ''}" if r["ministers"] > 1 else "")
                 + "\n" + ", ".join(sorted(x for x in r["portfolios"] if x)[:4]))
        out.append(Story(key=r["folded"], on=r["last"], headline=f"{r['name']} {met}", blurb=blurb,
                         section=heading(r["sector"]), connections=r["ministers"],
                         names=(Name(r["name"], r["kind"], r.get("register_ref") or ""),),
                         inspect=f"diary_party:{r['folded']}", tags=(("sector", r["sector"]),)))
    return out


# ── rounds ─────────────────────────────────────────────────────────────────────────────────────────────────────

def rounds_in(meetings: list, days: int = ROUND_DAYS, least: int = ROUND_MINISTERS) -> list:
    """[(first day, last day, [(day, minister)])]: from one party's meetings [(day, minister)], each run of meetings
    within `days` of the run's first that reaches `least` ministers, taken greedily, no meeting in two rounds."""
    ms = sorted(meetings)
    out, i = [], 0
    while i < len(ms):
        j = i
        while j + 1 < len(ms) and (ms[j + 1][0] - ms[i][0]).days <= days:
            j += 1
        run = ms[i:j + 1]
        if len({m for _, m in run}) >= least:
            out.append((run[0][0], run[-1][0], run))
            i = j + 1
        else:
            i += 1
    return out


def rounds(conn, since, until, f: dict, limit: int) -> list:
    where, params = _filters(f)
    rows = db.rows(conn, "select p.folded, p.name, p.sector, p.kind, p.minister, p.entry_on from pub.minister_diary_parties p "
                         "where p.entry_on between %s and %s and p.sector <> 'media'" + where +
                         " order by p.folded, p.entry_on", [since - dt.timedelta(days=ROUND_DAYS), until] + params)
    by: dict = {}
    for r in rows:
        by.setdefault(r["folded"], []).append(r)
    out = []
    for folded, rs in by.items():
        name, sector, kind = rs[0]["name"], rs[0]["sector"], rs[0]["kind"]
        for first, last, run in rounds_in([(r["entry_on"], r["minister"]) for r in rs]):
            if not since <= last <= until:
                continue
            who = list(dict.fromkeys(bare(m) for _, m in run))
            span = (last - first).days + 1
            out.append(Story(key=f"{folded}:{first.isoformat()}", on=last,
                             headline=f"{name} met {len(who)} ministers in {span} {'day' if span == 1 else 'days'}",
                             blurb="; ".join(f"{bare(m)} {d.day} {d:%b}" for d, m in run[:8]) + ("…" if len(run) > 8 else ""),
                             section=heading(sector), connections=len(who), names=(Name(name, kind),),
                             inspect=f"diary_party:{folded}", tags=(("sector", sector),)))
    out.sort(key=lambda s: (-s.connections, -s.on.toordinal()))
    return out[:limit]


# ── across the ministers ───────────────────────────────────────────────────────────────────────────────────────

def _monday(d: dt.date) -> dt.date:
    return d - dt.timedelta(days=d.weekday())


#: what a diary prints in its portfolio column that is not a portfolio
NOT_PORTFOLIO = {"ministerial", "minister", "ministers", "all", "attend", "attendees", "with", "officials", "general",
                 "electorate", "mp", "local mp", "nzf", "cross-portfolio", "party", "personal", "private", "other",
                 "n/a", "na", "-"}
PORTFOLIOS_SHOWN = 4


def portfolio_parts(text) -> list:
    """The portfolios one entry names: "Biosecurity, Food Safety & Assoc Agriculture" is three; "Assoc" is
    "Associate"; a word the diaries print that is not a portfolio ("Ministerial", "All") is none."""
    t = re.sub(r"\s*\?\s*$", "", (text or "").strip())
    if not t or t.lower().startswith("withheld"):
        return []
    out = []
    for p in re.split(r"\s*(?:,|&|/|;|\.\s|\band\b(?=\s+(?:assoc|associate)\b))\s*", t, flags=re.I):
        p = re.sub(r"^(?:assoc|aasociate|āssociate)\.?\s+", "Associate ", p.strip(), flags=re.I)
        p = re.sub(r"\s*\?$", "", p)
        if p and p.lower() not in NOT_PORTFOLIO and len(p) > 2:
            out.append(p)
    return out


def portfolios(conn, since, until) -> dict:
    """{minister: [portfolio, ...]}: the portfolios a minister's entries in the window name, most entries first,
    those named at least twice (one stray line is not a portfolio), at most PORTFOLIOS_SHOWN."""
    n: dict = {}
    for r in db.rows(conn, "select minister, portfolio, count(*) as n from pub.minister_diary_entries "
                           "where entry_on between %s and %s and coalesce(portfolio, '') <> '' group by 1, 2",
                     [since, until]):
        for p in portfolio_parts(r["portfolio"]):
            got = n.setdefault(r["minister"], {})
            k = p.lower()
            name, c = got.get(k, (p, 0))
            got[k] = (name, c + r["n"])
    return {m: [name for name, c in sorted(ps.values(), key=lambda x: (-x[1], x[0])) if c >= 2][:PORTFOLIOS_SHOWN]
            for m, ps in n.items()}


def grid(conn, since, until, f: dict, open_href) -> str:
    """A minister a row, a week a column; a cell the outside meetings (a party named, media left out), its title the
    week's whole count; a week after the minister's newest released day grey. A cell opens the Diary tab on that
    minister's week."""
    weeks = []
    w = _monday(since)
    while w <= until:
        weeks.append(w)
        w += dt.timedelta(days=7)
    where, params = ("", []) if not f.get("minister") else (" and m.minister = %s", [f["minister"]])
    cells = db.rows(conn, "select m.minister, date_trunc('week', m.entry_on)::date as wk, count(*) as total, "
                          "count(*) filter (where m.parties > 0 and m.activity <> 'media') as outside, "
                          "count(*) filter (where m.activity = 'media') as media "
                          "from pub.minister_diary_meetings m where m.entry_on between %s and %s" + where +
                          " group by 1, 2", [weeks[0], until] + params)
    held = portfolios(conn, weeks[0], until)
    released = {r["minister"]: r["last"] for r in db.rows(
        conn, "select minister, max(entry_on) as last from pub.minister_diary_entries group by 1")}
    by: dict = {}
    for c in cells:
        by.setdefault(c["minister"], {})[c["wk"]] = c
    if not by:
        return '<p class="why">no diary entry in this window</p>'
    order = sorted(by, key=lambda m: (-sum(c["outside"] for c in by[m].values()), m))
    top = max((c["outside"] for m in by.values() for c in m.values()), default=1) or 1
    head = "".join(f'<th title="week of {d:%-d %B %Y}">{d:%-d %b}</th>' for d in weeks)
    body = []
    said = members.by_name(conn, list(by), until)
    for m in order:
        # the minister as Panoptic names a politician (members.py: name · ministry · electorate, on the window's last
        # day); a minister the roll cannot place keeps the portfolios their entries name
        name, _, rest = (said.get(m) or "").partition(members.SEP)
        what = rest or ", ".join(held.get(m) or [])
        row = [f'<th class="dg-who">{esc(name or bare(m))}' + (f'<span class="dg-port">{esc(what)}</span>' if what else "")
               + "</th>"]
        last = released.get(m)
        for d in weeks:
            c = by[m].get(d)
            if last is None or d > last:
                row.append('<td class="dg-none" title="not released yet">·</td>')
                continue
            n = c["outside"] if c else 0
            level = 0 if n == 0 else min(4, 1 + int(4 * n / (top + 1)))
            title = (f"week of {d:%-d %B}: {n} outside meetings, {c['media'] if c else 0} media, "
                     f"{c['total'] if c else 0} entries in all")
            href = open_href(tab="diary", minister=m, since=d.isoformat(), until=(d + dt.timedelta(days=6)).isoformat())
            row.append(f'<td class="dg-l{level}" title="{esc(title)}"><a href="{esc(href)}">{n or ""}</a></td>')
        total = sum(c["outside"] for c in by[m].values())
        row.append(f'<td class="dg-sum">{total}</td>')
        body.append("<tr>" + "".join(row) + "</tr>")
    css = ("<style>.dg-wrap{overflow-x:auto;margin:.6rem 0}.dg{border-collapse:collapse;font:12px system-ui,sans-serif}"
           ".dg th,.dg td{padding:.18rem .3rem;text-align:center;border:1px solid #3a3730;min-width:1.9rem}"
           ".dg th.dg-who{text-align:left;white-space:nowrap;font-weight:500}.dg td a{color:inherit;text-decoration:none;"
           "display:block}.dg-none{color:#6b665c;background:#24221e}.dg-l0{background:#1c1b18}.dg-l1{background:#3b3524}"
           ".dg-l2{background:#5e5130}.dg-l3{background:#8a7238;color:#fff}.dg-l4{background:#b8933b;color:#111}"
           ".dg-sum{font-weight:600}.dg-port{display:block;font-weight:400;font-size:11px;color:#9a948a;white-space:normal;"
           "max-width:22rem}</style>")
    key = ('<p class="pp-filter">Each cell: the minister\'s meetings that week with a named outside party (media left '
           'out); darker is more. Beside each minister, their offices on the window\'s last day (Parliament\'s written-questions register, '
           'busiest first) and their electorate or "list"; a minister the roll cannot place shows the portfolios their '
           'entries name, most first. "·" is a week after the minister\'s newest released diary. A cell opens that week '
           'of the diary.</p>')
    return (css + key + '<div class="dg-wrap"><table class="dg"><thead><tr><th></th>' + head + "<th>total</th></tr></thead>"
            "<tbody>" + "".join(body) + "</tbody></table></div>")


# ── connections ───────────────────────────────────────────────────────────────────────────────────────────────

def connections(conn, since, until, f: dict, limit: int) -> list:
    """A meeting whose attendee the links lane confirmed as a row of another register; the story names what it is."""
    from products.board import catalogue as cat, panes, search
    from products.board.panoptic import centre_of
    where, params = "", []
    if f.get("minister"):
        where, params = " and a.minister = %s", [f["minister"]]
    # an attendee the lane's parties reading counts as an outside party of that meeting: never "Organiser", a
    # ministry or a member, whatever the links lane has tied such a word to
    att = db.rows(conn, "select a.key, a.entry, a.attendee, a.minister, a.portfolio, a.entry_on "
                        "from pub.minister_diary_attendees a where a.entry_on between %s and %s "
                        "and a.kind in ('organisation', 'person') and not a.meeting_names_address "
                        "and not a.attendees_names_address and exists (select 1 from pub.minister_diary_parties p "
                        "where p.entry = a.entry and (p.folded = a.folded or p.name = a.organisation))" + where,
                  [since, until] + params)
    refs = {f"ministers_diaries:{a['key']}": a for a in att}
    if not refs:
        return []
    links = db.rows(conn, "select row_a, row_b, rule from pub.links where grade = 'confirmed' and "
                          "(row_a = any(%s) or row_b = any(%s))", (list(refs), list(refs)))
    by: dict = {}
    for l in links:
        mine, other = (l["row_a"], l["row_b"]) if l["row_a"] in refs else (l["row_b"], l["row_a"])
        if other.startswith("ministers_diaries:"):
            continue                            # a diary row to a diary row: the same name again, not a connection
        by.setdefault(mine, []).append(other)
    needle = " ".join((f.get(k) or "") for k in ("name", "q")).strip().lower()
    out = []
    for mine, others in sorted(by.items(), key=lambda kv: (-refs[kv[0]]["entry_on"].toordinal(), kv[0])):
        a = refs[mine]
        if needle and needle not in (a["attendee"] or "").lower():
            continue
        what, regs = [], []
        for o in others[:3]:
            c = centre_of(conn, o)
            view, _, key = c.partition(":")
            v = cat.BY_NAME.get(view)
            r = search.row(conn, view, key) if v else None
            if v is not None and r is not None and not panes.is_suppressed(v, r):
                what.append(f"{panes.title_of(v, r)} ({v.register.replace('_', ' ')})")
                regs.append(v.register)
        if not what:
            continue
        out.append(Story(key=mine, on=a["entry_on"], headline=f"{bare(a['minister'])} met {a['attendee']}",
                         blurb="On the registers: " + "; ".join(what) + (f"\n{a['portfolio']}" if a.get("portfolio") else ""),
                         section=heading(regs[0].replace("_", " ")), connections=len(others),
                         names=(Name(a["attendee"], "organisation", f"minister_diary_attendees:{a['key']}"),),
                         inspect=f"minister_diary_attendees:{a['key']}"))
        if len(out) >= limit:
            break
    return out


# ── a party, whole ────────────────────────────────────────────────────────────────────────────────────────────

def party_ref(register_ref, folded: str) -> str:
    """What a party's line opens: the register record its title named (`register_ref`, `companies:<key>` or
    `charities:<key>`: the board's row; parties 3, 5 December 2026), else the party whole (`diary_party:<folded>`)."""
    return register_ref or f"diary_party:{folded}"


def party_lines(conn, entry: str) -> tuple:
    """One entry's outside parties, in the order the lane found them, each opening its register record where its
    title named one, else the party whole."""
    rows = db.rows(conn, "select name, folded, kind, sector, person, register_ref from pub.minister_diary_parties "
                         "where entry = %s order by position", (entry,))
    return tuple(Line(r["name"], " · ".join(x for x in (r["sector"], "on the register" if r.get("register_ref") else "",
                                                          f"met through {r['person']}" if r.get("person") else "") if x),
                      ref=party_ref(r.get("register_ref"), r["folded"]),
                      watch=() if r.get("register_ref") else ("none",)) for r in rows)


#: what record.inspect's open_href is given here: an address marked so its line can be given back as a ref
_OPEN = "\x00open:"


def entry(conn, ref: str) -> Inspection:
    """A diary entry whole (record.inspect), its outside parties drawn as party lines (party_lines) in place of the
    party rows beneath it. Each line record.inspect gave an address is given back as the row it opens (`ref`, no
    watch), so the shell opens it in this inspector as before."""
    from products.board.panoptic import record
    x = record.inspect(conn, ref, lambda r: _OPEN + r)

    def back(ln):
        if ln.href.startswith(_OPEN):
            return Line(ln.text, ln.note, ref=ln.href[len(_OPEN):], watch=ln.watch or ("none",))
        return ln
    sections, drawn = [], False
    parties = party_lines(conn, ref.partition(":")[2])
    for heading, lines in x.sections:
        if heading == "minister diary parties under it":
            heading, lines, drawn = "Outside parties", parties, True
        sections.append((heading, tuple(back(ln) for ln in lines)))
    if parties and not drawn:
        sections.append(("Outside parties", parties))
    return Inspection(title=x.title, when=x.when, links=x.links, sections=tuple(sections), why=x.why)


def inspect(conn, ref: str):
    """Every diary meeting with one outside party (`diary_party:<folded>`), all releases, in one list newest first,
    each naming the minister met and opening its diary entry, and the register record its title named where it did; a
    diary entry (`minister_diary_entries:<key>`) whole, its parties opening so (entry). A row of another view is left
    to the record inspector."""
    view, _, folded = ref.partition(":")
    if view == "minister_diary_entries" and folded:
        return entry(conn, ref)
    if view != "diary_party":
        return None
    rows = db.rows(conn, "select p.entry, p.name, p.sector, p.kind, p.person, p.activity, p.minister, p.portfolio, "
                         "p.entry_on, p.time, p.register_ref, e.meeting, e.meeting_names_address "
                         "from pub.minister_diary_parties p "
                         "join pub.minister_diary_entries e on e.key = p.entry where p.folded = %s "
                         "order by p.entry_on desc, p.minister limit 1000", (folded,))
    if not rows:
        return Inspection(title=folded, why="no diary meeting with this party: the diaries were reloaded or it is gone")
    names = list(dict.fromkeys(r["name"] for r in rows))
    by: dict = {}
    for r in rows:
        by.setdefault(r["minister"], []).append(r)
    first, last = rows[-1]["entry_on"], rows[0]["entry_on"]
    sections = [("In short", (Line(f"{len(rows)} meetings with {len(by)} ministers, {first:%-d %B %Y} to {last:%-d %B %Y}"),
                              Line(f"sector (a reading by words): {rows[0]['sector']}"),
                              *((Line("as released: " + "; ".join(names[:8])),) if len(names) > 1 else ())))]
    # one list, newest first, each meeting naming the minister met (Arthur, 5 December 2026: "list the meetings from
    # most recent to oldest, noting the minister they met with"); the ministers and their counts in short above
    sections[0] = (sections[0][0], sections[0][1] + (Line("ministers met: " + "; ".join(
        f"{bare(m)} {len(rs)}" for m, rs in sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0])))),))
    refs = list(dict.fromkeys(r.get("register_ref") for r in rows if r.get("register_ref")))
    if refs:                                    # the record a title named (parties 3): it opens in this inspector
        sections[0] = (sections[0][0], sections[0][1] + tuple(
            Line(f"on the register: {names[0]}", rr.partition(":")[0], ref=rr) for rr in refs))
    sections.append((f"Meetings, newest first", tuple(
        Line(f"{r['entry_on']:%-d %b %Y} · {bare(r['minister'])} · {r['activity']}"
             + ("" if r["meeting_names_address"] else f" · {r['meeting'] or ''}"),
             " · ".join(x for x in (r["portfolio"], r["time"], f"with {r['person']}" if r["person"] else "") if x),
             ref=f"minister_diary_entries:{r['entry']}", watch=("none",)) for r in rows[:500])
        + ((Line(f"and {len(rows) - 500} older"),) if len(rows) > 500 else ())))
    return Inspection(title=names[0], when=f"{len(rows)} diary meetings", sections=tuple(sections))


FILTERS = (Filter("minister", "Minister", "choice", ministers), Filter("sector", "Sector", "choice", sectors))

ACCESS = dict(key="diaries", label="Ministers' diaries", stories=access, filters=FILTERS, limits=LIMITS,
              sections=tuple(heading(s) for s in SECTION_ORDER), default_window=window, common=("name", "q"),
              date_column="minister_diary_parties.entry_on, the meeting's day; a party's story is placed on its last "
                          "meeting in the window")
ROUNDS = Domain(key="diaries", label="Ministers' diaries · Rounds", stories=rounds, filters=FILTERS, limits=LIMITS,
                sections=tuple(heading(s) for s in SECTION_ORDER), default_window=window, common=("name", "q"),
                date_column="the round's last meeting day")
GRID = Domain(key="diaries", label="Ministers' diaries · Across the ministers", stories=lambda *a, **k: [],
              filters=(Filter("minister", "Minister", "choice", ministers),), limits=LIMITS, default_window=window,
              common=(), page=grid, date_column="minister_diary_meetings.entry_on, by week (Monday)")
CONNECTIONS = Domain(key="diaries", label="Ministers' diaries · Connections", stories=connections,
                     filters=(Filter("minister", "Minister", "choice", ministers),), default_window=window,
                     common=("name", "q"), lead=False,
                     limits=("A connection is the links lane's confirmed link from a diary attendee to a row of another "
                             "register; a name the lane has not confirmed is not here. ") + LIMITS,
                     date_column="minister_diary_attendees.entry_on, the meeting's day")
