"""Products: the use cases, each a Panoptic page (Arthur, 9 December 2026: "new dropdown. "Products". first item in that
dropdown is usecase 2").

A product here is a subject report run with its use case's template (products/report, products/templates): a name is
searched, a row chosen, and the report drawn on that row. The report is the one the board's subject report tab draws
(subject_report.py) with its template fixed; its links are kept on this page.
"""
from __future__ import annotations

import datetime as dt

import re
import urllib.parse

from products.board.panes import esc

PATH = "/panoptic/products"
#: (key, use case number, label, template): the drop-down's order
#: Deep Search (Arthur, 9 December 2026: "call it "Deep Search""): use case 2, the legal counterparty and conflict check,
#: with use case 3, banking director history, folded in; it runs the legal template
PRODUCTS = (("legal", "2, 3 and 4", "Organisation Deep Search", "legal"),)   # renamed 9 December 2026   # 4, agriculture, folded in 9 December 2026
BY_KEY = {p[0]: p for p in PRODUCTS}

#: who each product is for and the problem it solves, in plain words, shown folded at the top of its page (Arthur,
#: 9 December 2026: "an expandable section that explains the customer and problem we are addressing in very simple terms")
ABOUT = {
    "legal": {
        "who": (
            "Law firms, before they agree to act for a new client or against a new opposing party (use case 2).",
            "Banks and other lenders, before they lend to a company or a person (use case 3).",
            "Rural suppliers and lenders, and farmers and their accountants, before giving credit to a farm business or "
            "trading with one (use case 4).",
        ),
        "problem": (
            "Before taking someone on, each of these customers has to know who they would really be dealing with: "
            "who runs and owns the company, what other companies those people run or used to run, and whether any of "
            "them is in trouble (being wound up, banned, bankrupt, sanctioned, or in court).",
            "A law firm needs this because it may not act for someone if it already acts for, or against, them or the "
            "people closely tied to them: that is a conflict of interest.",
            "A bank needs it because a borrower whose people have run companies that failed, or who stepped down just "
            "before a failure, is a higher risk.",
            "A rural supplier needs it because a farm business that has been prosecuted by the Ministry for Primary "
            "Industries, or whose people keep winding up companies with the same liquidator, may not pay.",
            "Today a clerk or analyst does this by hand, searching the Companies Office, the Gazette, the Insolvency "
            "Register, court decisions and more, one site at a time.",
        ),
        "gives": (
            "The party first, then red flags: anything serious found about the company or its people.",
            "What could not be checked, so nothing missing is mistaken for a clear.",
            "Every company its people have run, and how each ended, including anyone who left in the year before a "
            "company failed, and the same liquidator turning up across their failed companies.",
            "Court cases with the Ministry for Primary Industries.",
            "The land the company and its people hold, and who holds it with them: many farms and family businesses "
            "are not companies, and a family trust's land is held in its trustees' names.",
            "Where our records are thin, so the customer knows what this report cannot see.",
            "Underneath, every record found, with its source.",
        ),
        "not": ("It never says there is no conflict, and it never says a loan or credit is safe: it says what the public "
                "records hold, and where they are thin. It cannot see who benefits from a trust: no public register "
                "records that."),
    },
}


def about(key: str) -> str:
    a = ABOUT.get(key)
    if not a:
        return ""
    return ('<details class="pr-about"><summary>Who this is for, and the problem it solves</summary>'
            '<p><strong>Who it is for.</strong></p><ul>' + "".join(f"<li>{esc(x)}</li>" for x in a["who"]) + "</ul>"
            '<p><strong>The problem.</strong></p>' + "".join(f"<p>{esc(x)}</p>" for x in a["problem"])
            + '<p><strong>What this report gives them.</strong></p><ul>'
            + "".join(f"<li>{esc(x)}</li>" for x in a["gives"]) + "</ul>"
            + f'<p><strong>What it does not do.</strong> {esc(a["not"])}</p></details>')


CSS = """
.paper.civic .pr-about{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:.7rem 1.1rem;
  margin:.6rem 0 .4rem;font-size:14.5px;line-height:1.5;max-width:52rem}
.paper.civic .pr-subj{border-bottom:1px solid var(--line);padding:.2rem 0 .9rem;margin:0 0 1rem}
.paper.civic .pr-subj .pr-k{font:600 11.5px var(--body);text-transform:uppercase;letter-spacing:.06em;color:var(--mute);margin:0}
.paper.civic .pr-subj h2{font:700 28px var(--head,Georgia,serif);margin:.2rem 0 .3rem}
.paper.civic .pr-subj .pr-meta{font-size:14px;color:var(--mute);margin:0}
.paper.civic .pr-pending{display:flex;flex-wrap:wrap;gap:.5rem;align-items:flex-start;margin:.7rem 0 0}
.paper.civic .pr-media{margin:.6rem 0}.paper.civic .pr-media summary{cursor:pointer;font-weight:600}
.paper.civic .pr-media ul{margin:.4rem 0 0 1.1rem;padding:0}
.paper.civic .pr-csv{font-size:13.5px;margin:.2rem 0 .8rem}
.paper.civic .pr-history{font-size:13px;color:var(--mute);border-left:3px solid var(--line);padding:.3rem .7rem;margin:0 0 1rem}
.paper.civic .pr-ppsr{margin:0}
.paper.civic .pr-ppsr summary{display:inline-block;cursor:pointer;list-style:none;font:600 13px var(--body);
  padding:.4rem .8rem;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink)}
.paper.civic .pr-ppsr summary::-webkit-details-marker{display:none}
.paper.civic .pr-ppsr p{margin:.45rem 0 0;font-size:13.5px;color:var(--mute)}
.paper.civic .pr-about summary{cursor:pointer;font:600 14.5px var(--body);color:var(--accent)}
.paper.civic .pr-about p{margin:.5rem 0}.paper.civic .pr-about ul{margin:.3rem 0 .6rem 1.1rem;padding:0}
.paper.civic .pr-find{display:flex;flex-wrap:wrap;gap:.6rem;align-items:flex-end;margin:.8rem 0 1rem}
.paper.civic .pr-find label{display:flex;flex-direction:column;gap:.2rem;font-size:12px;color:var(--mute)}
.paper.civic .pr-find input{font:14px var(--body);padding:.4rem .55rem;border:1px solid var(--line);border-radius:6px;
  background:var(--paper);color:var(--ink);min-width:22rem}
.paper.civic .pr-find input[name=since]{min-width:8rem}
.paper.civic .pr-find button{font:600 13px var(--body);padding:.45rem .9rem;border:0;border-radius:6px;background:var(--ink);
  color:var(--paper);cursor:pointer}
.paper.civic .pr-body,.paper.civic .pr-find{min-width:min(80rem,calc(100vw - 4rem));box-sizing:border-box}
.paper.civic .pr-body{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:1rem 1.2rem}
"""


def href(key: str, **q) -> str:
    q = {k: v for k, v in q.items() if v}
    return f"{PATH}/{key}" + ("?" + urllib.parse.urlencode(q) if q else "")


def menu_items(on: str = "") -> list:
    """The drop-down's links."""
    return [f'<a class="{"on" if key == on else ""}" data-d="products" href="{esc(href(key))}">'
            f'<div class="t">{n} · {esc(label)}</div></a>' for key, n, label, _ in PRODUCTS]


def label_of(key: str) -> str:
    """The product's name as the page heads it."""
    p = BY_KEY.get(key)
    return p[2] if p else ""


def short_of(key: str) -> str:
    """The product as the closed drop-down says it: its use case's number."""
    p = BY_KEY.get(key)
    return f"use cases {p[1]}" if p and " " in str(p[1]) else f"use case {p[1]}" if p else ""


_SR_LINK = re.compile(r'(href|action)="/subject-report(?:\?([^"]*))?"')


def kept_here(body: str, key: str) -> str:
    """The report's own links (to the board's subject report tab) made this product's page, the template dropped."""
    def to(m):
        qs = urllib.parse.parse_qs((m.group(2) or "").replace("&amp;", "&"), keep_blank_values=True)
        q = {k: (v[0] if v else "") for k, v in qs.items() if k != "template" and not k.startswith("c")}
        return f'{m.group(1)}="{esc(href(key, **q))}"'
    return _SR_LINK.sub(to, body)


_STATUS = re.compile(r":\s*(.+)$")


def subject_head(report: dict) -> str:
    """The party the report is about, first and large (Arthur, 9 December 2026: "put the company that is the subject of
    the report at the top of the report section"): its name, what the register says of it, its dates, its dossier."""
    from products.board.panoptic import report_sections as rs
    subj = report.get("subject") or {}
    name = (subj.get("title") or "").split(" · ")[0].strip()
    if not name:
        return ""
    st = subj.get("statement") or ""
    said = st[len(name):].lstrip(" :") if st.startswith(name) else ""
    d = subj.get("dates") or {}
    when = (f"registered {rs._when(d['start'])}" if d.get("start") and subj.get("kind") == "organisation"
            else rs._span(subj))
    ref = subj.get("ref") or report.get("ref") or ""
    dossier = rs.DOSSIER + "?" + urllib.parse.urlencode({"d": rs.dossier_d(ref)}) if ref else ""
    return ('<div class="pr-subj"><p class="pr-k">This report is about</p>'
            f'<h2>{esc(name)}</h2><p class="pr-meta">' + " · ".join(esc(x) for x in (said, when) if x)
            + (f' · <a href="{esc(dossier)}">its dossier</a>' if dossier else "") + "</p>" + PPSR + "</div>")


#: the connected parties as a spreadsheet, for a law firm's conflict check against its own client list (Arthur, 10
#: December 2026: "an export option that gives a csv of connected parties with only the information the law firm needs")
CSV_PATH = "/panoptic/products/parties.csv"
PARTY_VIEWS = {"directors": "Director", "shareholders": "Shareholder", "society_officers": "Society officer",
               "charity_officers": "Charity officer", "company_lookup_roles": "Director (past)",
               "company_lookup_holdings": "Shareholder (past)"}
CSV_HEAD = ("Name", "Person or organisation", "Role", "Company or body", "How connected to the party", "From", "To",
            "Current", "Certainty", "Register")


def _iso(d) -> str:
    return d.isoformat() if hasattr(d, "isoformat") else (str(d) if d else "")


def parties(report: dict) -> list:
    """The party, then every person and organisation the report connects to it, one row each: their name, their role
    and in which company or body, how they are connected, the dates, and whether the connection is confirmed or only a
    same name. Names only: no address, no date of birth (hard limit 15); a suppressed name is left out (hard limit 16)."""
    subj = report.get("subject") or {}
    sref = subj.get("ref") or ""
    by_ref = {it["ref"]: it for sec in report.get("sections") or () for it in sec.get("items") or () if it.get("ref")}
    out = [(subj.get("title") or "", "organisation" if sref.startswith("companies:") else (subj.get("kind") or ""),
            "The party", "", "The party itself", "", "", "", "confirmed", "")]
    seen = set()
    for sec in report.get("sections") or ():
        for it in sec.get("items") or ():
            role = PARTY_VIEWS.get(it.get("view"))
            if not role or it.get("suppressed") or it.get("ref") in seen:
                continue
            seen.add(it.get("ref"))
            row = it.get("row") or {}
            if it.get("through"):
                o = (by_ref.get(it["through"]) or {}).get("title") or "one of its officers"
                how = f"through {o}, an officer of the party"
            elif it.get("via") == sref:
                how = "the party's own " + role.lower()
            else:
                how = "linked to the party"
            current = row.get("in_latest")
            out.append((it.get("title") or "", it.get("kind") or "", role, it.get("entity_title") or "", how,
                        _iso(row.get("appointed_on") or row.get("started_on")), _iso(row.get("ended_on")),
                        "" if current is None else ("yes" if current and not row.get("ended_on") else "no"),
                        "same name only" if it.get("near_link") or it.get("grade") == "near" else "confirmed",
                        "Companies Office" if it.get("view", "").startswith("compan") or it.get("view") in
                        ("directors", "shareholders") else (it.get("view") or "").replace("_", " ")))
    return out


def parties_csv(report: dict, extra: list = ()) -> bytes:
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(CSV_HEAD)
    w.writerows(parties(report))
    w.writerows(extra)              # the party's land's co-owners (land.parties)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")       # the mark Excel reads as UTF-8 (macrons)


def build_for(conn, key: str, ref: str):
    """The report a product builds for `ref`, as its page builds it."""
    from products.report import build, connections, template
    from products.board.panoptic import report_sections
    t = template.by_name(BY_KEY[key][3])
    kind, settings = connections.settings_for(conn, ref, None)
    report = build.build(conn, ref, t, walker=connections.walker(settings, kind, stage=t.stage))
    report_sections.bind(report)
    return report


WORDS_FILE = "/usr/share/dict/words"
_COMMON: set = set()
#: a brand word is searched alone only where few companies begin with it (Fonterra: 49 on 11 December 2026)
BRAND_MOST = 100


def brand_word(conn, name: str) -> str:
    """A company's leading word as the news uses it alone ("FONTERRA CO-OPERATIVE GROUP LIMITED" → "Fonterra"; Arthur,
    11 December 2026, until companies are grouped into enterprises): only a word of six letters or more that is no
    English word (the system's word list: "Warehouse", "Spark", "Contact" never) and begins few companies' names."""
    from products.board.panoptic import in_news
    if not _COMMON:
        try:
            _COMMON.update(w.strip().lower() for w in open(WORDS_FILE, encoding="utf-8", errors="ignore"))
        except OSError:
            return ""                           # no word list: no word is known to be a brand
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z'-]*", in_news.core(name)) if w.lower() not in ("the", "nz")]
    if not words or len(words[0]) < in_news.MIN_NAME or words[0].lower() in _COMMON:
        return ""
    w = words[0]
    if " ".join(words) == w:                    # the name is the word: searched already
        return ""
    n = conn.execute("SELECT count(*) FROM pub.companies WHERE in_latest AND name LIKE %s",
                     (w.upper() + " %",)).fetchone()[0]
    return w.capitalize() if n <= BRAND_MOST else ""


def media(conn, report: dict) -> str:
    """Media mentions of the party, folded, under its registered office (Arthur, 11 December 2026): the dossier's news
    search (in_news): a company's name alone; a person's name beside one of their companies."""
    from products.board import panoptic
    from products.board.panoptic import in_news
    subj = report.get("subject") or {}
    name = (subj.get("title") or "").strip()
    if not name or subj.get("suppressed"):
        return ""
    person = subj.get("kind") == "person"
    also = ()
    if person:
        also = tuple(dict.fromkeys(it.get("entity_title") for sec in report.get("sections") or ()
                                   for it in sec.get("items") or () if it.get("entity_title")))[:20]
    try:
        lines, why = in_news.find(conn, [(name, "person" if person else "organisation")], also=also)
    except Exception as e:                      # the section is said, never the report lost
        lines, why = [], f"the news search could not be read ({type(e).__name__})"
    brand = ""
    if not person:
        try:
            brand = brand_word(conn, name)
            if brand:
                more, _ = in_news.find(conn, [(brand, "organisation")])
                seen = {ln.ref for ln in lines}
                lines = lines + [ln for ln in more if ln.ref not in seen][:in_news.MOST]
        except Exception:                       # a keyword search that fails leaves the name's own
            brand = ""
    try:                                        # the tone toward it, between the title and the list (11 December 2026)
        from products.board.panoptic import tones
        c = tones.counted(conn, {"me": ("", [subj.get("ref")] if subj.get("ref") else [],
                                        [name] + ([brand] if brand else []))}, None, None)["me"]
        tone = tones.bar(c) if sum((c.get("tones") or {}).values()) else ""
    except Exception:                           # a tone that cannot be read never stops the report
        tone = ""
    items = "".join(f'<li><a href="{esc(panoptic.href("news", {}, open=ln.ref))}">{esc(ln.text)}</a> '
                    f'<span class="small">{esc(ln.note)}</span></li>' for ln in lines)
    return (f'<details class="pr-media"><summary>Media mentions <span class="small">{len(lines)}</span></summary>'
            + tone + (f'<p class="small">Includes articles that say only "{esc(brand)}", which may be about a '
                      f'related company.</p>' if brand else "") + (f"<ul>{items}</ul>" if lines else f'<p class="small">{esc(why)}</p>') + "</details>")


def ownership_graph(report: dict) -> str:
    """A company's graph, opened on its beneficial ownership, under its directors' and shareholders' other companies
    (Arthur, 10 December 2026); nothing for a person. It reads nothing until the page loads (graph.json)."""
    from products.board.panoptic import graph
    ref = (report.get("subject") or {}).get("ref") or ""
    if not ref.startswith("companies:") or not graph.parse(ref):
        return ""
    return graph.section(ref, "ownership")


#: the most companies one report asks the register about (the report's company and its people's other companies)
ASK_AT_MOST = 60
_ASKED: dict = {}                               # nzbn -> the day this board last asked for it


def history_nzbns(report: dict) -> list:
    """The report's company and every company its people's own rows reach, as business numbers."""
    out = []
    ref = (report.get("subject") or {}).get("ref") or ""
    if ref.startswith("companies:companies/"):
        out.append(ref.split("/")[1])
    for sec in report.get("sections") or ():
        for it in sec.get("items") or ():
            if it.get("view") in ("directors", "shareholders") and it.get("through") and not it.get("near_link"):
                ek = str((it.get("row") or {}).get("entity_key") or "")
                if ek.startswith("companies/"):
                    out.append(ek.split("/")[1])
    return [n for n in dict.fromkeys(out) if n.isdigit()]


def ask_history(conn, report: dict, today: dt.date = None) -> int:
    """Asks the register for the past directors of the report's companies not answered yet, so they arrive the same day
    rather than in the backfill's turn (Arthur, 10 December 2026: "can we speed this up?"); the count asked. Through
    the product login's one published function; the monitor answers within about three hours."""
    from products.board import db
    today = today or dt.date.today()
    want = [n for n in history_nzbns(report) if _ASKED.get(n) != today][:ASK_AT_MOST]
    if not want:
        return 0
    held = {r[0] for r in conn.execute("SELECT DISTINCT nzbn FROM companies.calls WHERE nzbn = ANY(%s) AND status IN "
                                       "(200, 404)", (want,)).fetchall()}
    ask = [n for n in want if n not in held]
    if ask:
        with db.scan_connect() as pc:
            for n in ask:
                pc.execute("SELECT pub.request_company_check(%s, NULL, 'panoptic-deep-search')", (n,))
    for n in want:
        _ASKED[n] = today
    return len(ask)


def history_note(conn, today: dt.date = None) -> str:
    """How much of the register's director history is held, and when it will be whole at the pace of the last seven
    days (Arthur, 10 December 2026: "add a note indicating the expected completion date")."""
    today = today or dt.date.today()
    answered, registered, _ = conn.execute("SELECT * FROM pub.company_history_coverage").fetchone()
    week = conn.execute("SELECT count(*) FROM companies.calls WHERE why = 'history' AND at > now() - interval '7 days'"
                        ).fetchone()[0]
    left = max(0, registered - answered)
    pct = 100 * answered / registered if registered else 0
    if not left:
        return ""
    when = ""
    if week:
        done = today + dt.timedelta(days=int(left / (week / 7)) + 1)
        when = f" At the present pace it will be complete for every registered company by about {done:%-d %B %Y}."
    return (f'<p class="pr-history">Past directors come from the Companies Office\'s own history, which we have for '
            f'{answered:,} of {registered:,} registered companies so far ({pct:.0f}%).{when} Until then a company\'s '
            f'earlier directors, and companies its people left before they failed, may be missing. This report has asked '
            f'for its own companies\' histories; they arrive within about three hours.</p>')


#: per-subject searches we will never hold whole, kept as mock-ups that say "Feature pending." (Arthur, 9 December 2026:
#: "ppsr is retired as a feature but has a mock up button on the report that can be clicked and says "feature pending."";
#: then the credit report, the criminal record check and watch-list screening beside it, the motor vehicle check left off)
PENDING = ("Search the Personal Property Securities Register", "Credit report", "Criminal record check",
           "Politically exposed person and watch-list screening")
#: the paid searches the report can connect to on request (Arthur, 10 December 2026: "make a note that it is a paid service
#: that can easily be connected")
PAID = {"Search the Personal Property Securities Register":
            "A paid search, charged per search, that can be connected to this report: the securities registered over "
            "this company's assets would then show here.",
        "Credit report":
            "A paid service from a credit bureau, charged per report, that can be connected to this report: its credit "
            "history and score would then show here."}
PPSR = ('<div class="pr-pending">' + "".join(
    f'<details class="pr-ppsr"><summary>{esc(x)}</summary><p>{esc(PAID.get(x, "Feature pending."))}</p></details>'
    for x in PENDING) + "</div>")


def page(conn, key: str, qs: dict) -> str:
    from products.board.panoptic import page as front
    p = BY_KEY.get(key)
    if p is None:
        return (front.mast("Panoptic · Products", "the use cases", "QueryNZ")
                + '<ul class="pp-lines">' + "".join(f'<li class="pp-line">{a}</li>' for a in menu_items()) + "</ul>")
    _, n, label, tname = p

    def one(k: str, most: int = 300) -> str:
        return ((qs.get(k) or [""])[0] or "").strip()[:most]
    q, ref, since = one("q", 200), one("ref", 600), one("since", 10)
    out = [f"<style>{CSS}</style>", front.mast(f"Panoptic · {label}", short_of(key), "QueryNZ"), about(key),
           f'<form class="pr-find" method="get" action="{esc(href(key))}"><label>person, company or organisation'
           f'<input type="search" name="q" value="{esc(q)}" placeholder="a name, as a register files it" autofocus></label>'
           f'<label title="rows dated on or after this day are marked new">new since<input name="since" '
           f'value="{esc(since)}" placeholder="YYYY-MM-DD"></label><button type="submit">search</button></form>']
    if not q and not ref:
        out.append('<p class="po-why">Type a name and choose a row: the report starts from it.</p>')
        return "".join(out)
    from products.board import subject_report as sr
    from products.report import build, connections, memo, search, template
    try:
        if ref:
            t = template.by_name(tname)
            kind, settings = connections.settings_for(conn, ref, None)
            report = build.build(conn, ref, t, since=since or None,
                                 walker=connections.walker(settings, kind, stage=t.stage))
            from products.board.panoptic import report_sections
            report_sections.bind(report)
            try:                                # the report's gaps for the issues tab (Deep Search plan, step 0)
                from products.board import state
                state.record_gaps(key, report)
            except Exception:                   # a gap not recorded never stops the report
                pass
            try:                                # its companies' past directors asked for now (10 December 2026)
                ask_history(conn, report)
            except Exception:                   # an ask that fails never stops the report
                pass
            try:                                # its names asked of the business-number register (10 December 2026)
                from products.board.panoptic import business
                business.ask(conn, report)
            except Exception:
                pass
            try:
                hnote = history_note(conn)
            except Exception:
                hnote = ""
            body = report_sections.body(report, sr.in_tab(memo.html_body(report), tname))
            from products.board import lights
            from products.board.panoptic import summary
            from products.board import catalogue
            report["media_html"] = media(conn, report)
            top = summary.html(report, key, t, lights.current(), dict(catalogue.REGISTERS), lead=report_sections.about(report) + report_sections.others(report) + ownership_graph(report), conn=conn)
            csv_link = (f'<p class="pr-csv"><a href="{esc(CSV_PATH + "?" + urllib.parse.urlencode({"p": key, "ref": ref}))}" '
                        f'download>Download the connected parties (CSV)</a> for your conflict check: every person and '
                        f'company tied to this party.</p>')
            try:                                # the party's and its people's land (Arthur, 10 December 2026)
                from products.board.panoptic import land
                ltext = f"<style>{land.CSS}</style>" + land.html(land.gather(conn, report))
            except Exception:                   # a land read that fails never stops the report
                ltext = ""
            try:                                # sole traders, partnerships and trusts under its names
                from products.board.panoptic import business
                ltext += f"<style>{business.CSS}</style>" + business.html(business.gather(conn, report))
            except Exception:
                pass
            body = (f"<style>{summary.CSS}{report_sections.CSS}</style>" + subject_head(report) + csv_link + top + hnote
                    + ltext + body)   # "Records found" removed, 9 December 2026
        else:
            body = sr.in_tab(memo.search_results(q, search.search(conn, q, hide_removed=True), tname, since), tname)
            body = ('<p class="po-why">Removed companies, and the directors and shareholders of removed companies, '
                    'are not listed.</p>') + body
    except Exception as e:                      # the page says what failed
        conn.rollback()
        from products.board.panoptic import error_line
        return "".join(out) + f'<p class="po-why">the report could not be drawn: {esc(error_line(e))}</p>'
    body = kept_here(body, key)
    if q:                                       # the term travels on, so "back" keeps it
        body = body.replace(f'{href(key)}?ref=', f'{href(key)}?q={urllib.parse.quote(q)}&amp;ref=')
    out.append(f'<div class="pr-body">{body}</div>')
    return "".join(out)
