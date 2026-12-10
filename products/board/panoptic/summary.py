"""The summary a product's report opens with (Arthur, 9 December 2026: "summary at the top with red flags first then
check the registers for potential blind spots and report failures that might not be in our registers - limitations of
our estate that undermine the value of the report to the customer").

Read top down, it answers in the order a reader needs:
  1. Red flags: the checks that found something, the most serious first.
  2. (What could not be checked: removed, 9 December 2026; the full report below keeps every check.)
  4. Blind spots: where our copy of a register is stale or incomplete today (the source lights), and the records a
     reader would expect that we do not hold, each said with what it means for this report.
  5. Checked and clear: what was looked at and found nothing, folded.
The full report follows below it, unchanged.
"""
from __future__ import annotations

import re

from products.board.panes import esc

#: a check in a reader's words (the rule's own text says the detail)
PLAIN = {
    "client-overlap": "Conflict with your own clients",
    "conflict-web": "Other companies its people sit on",
    "shared-boards": "The same people on several of those companies",
    "officers-of-record": "Its current directors",
    "holders-of-record": "Shareholders that are companies, nominees or trustees",
    "shared-office": "A registered office shared by many companies",
    "company-status": "Whether the company is still registered",
    "insolvency-notices": "Liquidation, receivership or administration notices",
    "repeat-insolvency": "Its people's other companies that failed",
    "agency-prosecutions": "A case with the Ministry for Primary Industries",
    "practitioner-repeat": "The same liquidator across its people's companies",
    "left-before-notice": "A person who left a company in the year before it failed",
    "amalgamation": "An amalgamation",
    "register-events": "Removed, restored or corrected by the Companies Office",
    "mortgagee-possession": "A lender taking possession of property",
    "prohibition": "A director banned from managing companies",
    "bankruptcy": "A bankruptcy",
    "practitioner-roles": "Its people acting as liquidators",
    "young-entity": "A newly registered company",
    "namesake-exposure": "Other people or companies with the same name",
    "walk-coverage": "How much of its network was read",
    "subject-hub": "It is a nominee, trustee or professional director",
    "hubs-met": "Nominee, trustee or professional-director companies in its network",
    "past-roles": "Companies its people left or that closed",
    "charity-officer-roles": "Charity and society roles",
    "charity-integrity-marks": "A disqualified charity officer",
    "court-judgments": "Court judgments naming it",
    "disciplinary-findings": "Lawyers' and conveyancers' disciplinary findings",
    "comcom-coverage": "Commerce Commission or Financial Markets Authority action",
    "insolvency-register": "The Insolvency Register",
    "professional-discipline": "Real estate or building practitioner discipline",
    "sanctions": "Sanctions lists",
    "other-regulators": "WorkSafe or Overseas Investment Office action",
    "securities-register": "Security registered over its assets (PPSR)",
    "political-money": "Political donations or loans",
    "group-standing": "Whether its records are joined as one party",
    "replaced-return": "Figures from a replaced return",
}
RANK = {"red": 0, "amber": 1, "info": 2}
#: checks the report does not show (Arthur, 9 December 2026: "Remove the conflict with your own clients")
REMOVED = frozenset({"client-overlap"})
#: why a finding matters, in a reader's words, said when it is opened (Arthur, 9 December 2026: "the worth a look
#: expansion is not human-readable")
WHY = {
    "holders-of-record": "Open each holder's own report to see who owns it.",
    "register-events": "The Companies Office has acted on the company's record: to remove it, restore it or correct it. "
                       "That is not a failure, but it can mean its filings lapsed or its record was wrong.",
    "court-judgments": "The party is named in these court or tribunal decisions. Being a party is not a finding against "
                       "anyone: open each to see who it was against and how it ended.",
    "comcom-coverage": "A regulator has named someone with this name in a case or warning. Check it is the same company or person.",
    "insolvency-notices": "A company here has been put into liquidation, receivership or administration.",
    "repeat-insolvency": "More than one company these people ran has failed.",
    "left-before-notice": "Someone left a company less than a year before it failed. It may mean nothing, or that they "
                          "saw it coming.",
    "practitioner-repeat": "The same liquidator wound up several of these people's companies. If the shareholders chose "
                           "them each time, the failures may have been planned.",
    "agency-prosecutions": "The Ministry for Primary Industries was on the other side of these cases.",
    "company-status": "Whether the company is still registered, or has been removed or put into liquidation.",
    "prohibition": "A director has been banned from managing companies.",
    "bankruptcy": "Someone with this name has been made bankrupt.",
    "insolvency-register": "Someone with this name is bankrupt or in a similar insolvency procedure.",
    "sanctions": "This name is on New Zealand's sanctions lists.",
    "shared-boards": "The same people sit together on several companies: they may act as a group.",
    "conflict-web": "Other companies its directors and shareholders are involved in.",
    "shared-office": "Many companies give the same registered office, often an accountant's or a formation agent's.",
    "young-entity": "The company was registered recently, so it has little history to check.",
    "mortgagee-possession": "A lender has taken, or moved to take, possession of property.",
    "disciplinary-findings": "A disciplinary tribunal has decided a case naming this name.",
    "professional-discipline": "A professional body has decided a case naming this name.",
    "other-regulators": "WorkSafe or the Overseas Investment Office has acted naming this name.",
    "political-money": "Donations or loans to a political party under this name.",
    "charity-integrity-marks": "A charity officer with this name has been disqualified.",
    "charity-officer-roles": "Roles in charities and incorporated societies held by the party's people, or by people "
                             "with the same names.",
    "practitioner-roles": "The party's people acting as liquidators or receivers of other companies.",
}

#: records a reader of this report would expect that the estate does not hold, and what each costs the report; the
#: measured ones say their measure (9 December 2026)
NOT_HELD = {
    "legal": (
        ("Past directors and shareholders",
         "held for about 33,500 of 756,000 companies; for the rest a person who left a company, or a company that was "
         "removed, is not seen, so the conflict web is today's only"),
        ("Most court and tribunal decisions",
         "held: the High Court (38,000 judgments), 152 of the Lawyers and Conveyancers Disciplinary Tribunal's decisions, "
         "135 of the Legal Complaints Review Officer's, 245 of the Tenancy Tribunal's and 204 of the Disputes "
         "Tribunal's; the District Court only 1,750, while the provider gathers its own pages; a party with no "
         "judgment here may still have been sued"),
        ("Ministry for Primary Industries prosecutions and animal-tracing (NAIT) enforcement",
         "MPI publishes no register of them; we read the court judgments with MPI as a party (194 held, few from the "
         "District Court, where most end) and the provider is gathering MPI's own releases"),
        ("Overseas registers",
         "an Australian or other overseas parent, director or judgment is not seen"),
    ),
    "farm": (
        ("Who settled or benefits from a family trust",
         "no public register records it; the title names the trustees only"),
        ("Partnerships and sole traders without a business number",
         "the business-number register lists only those that registered; the rest are found from the farmer's name"),
        ("Ministry for Primary Industries prosecutions and animal-tracing (NAIT) enforcement",
         "MPI publishes no register of them; we read the court judgments with MPI as a party, few from the District "
         "Court, where most end"),
    ),
}


#: the report's own words, said the way a reader says them (longest first)
WORDS = (
    ("the conflict web: ", ""),
    ("a person the rules confirm is the subject", "someone confirmed as the party"),
    ("the rules do not confirm is the subject", "not confirmed as the party"),
    ("name the subject or someone confirmed as the party", "name the party"),
    ("names the entity or someone confirmed as the party", "names the party"),
    ("party row(s) in a judgment the corpus holds", "court judgment(s) we hold"),
    ("the walk followed one step", "this report followed"),
    ("past the walk's limit", "past this report's limit"),
    ("the walk did not read every company it reached", "this report did not read every company it reached"),
    ("on the walk", "around it"), ("the walk", "this report"),
    ("holder(s) of record", "shareholders"), ("holders of record", "shareholders"), ("holder of record", "shareholder"),
    ("hub(s)", "nominee, trustee or professional-director companies"),
    ("only an officer's near link or name reaches, set apart", "share only a director's name"),
    ("officer(s)", "directors"),
    ("company(ies)", "companies"), ("listing(s)", "listings"), ("notice(s)", "notices"), ("name(s)", "names"),
    ("row(s)", "records"), ("the corpus holds", "we hold"), ("the corpus", "our copy"),
    ("a namesake", "someone with the same name"), ("namesake", "same-name"),
    ("the subject", "the party"), ("near row", "unconfirmed record"),
    ("as the register states it", ""), ("as it lists them today", "today"), ("no clear is given", "so this is not a clear"),
)


def plain(text: str) -> str:
    text = " ".join((text or "").split())
    text = re.sub(r"\s*\([^()]*until a rule confirms[^()]*\)", "", text)
    for a, b in WORDS:
        text = text.replace(a, b)
    return re.sub(r"\s+([,;:])", r"\1", re.sub(r"  +", " ", text)).strip()


def _cut(t: str) -> str:
    """The text up to its first colon or semicolon outside brackets."""
    depth = 0
    for i, ch in enumerate(t):
        depth += (ch == "(") - (ch == ")")
        if depth == 0 and ch in ":;" and t[i + 1:i + 2] == " ":
            return t[:i]
    return t


def first(text: str, found: bool = False) -> str:
    """The finding alone, plain: up to its first list or aside; for a check that found something but opens on what it
    did not find, the part after its "; and"."""
    t = plain(text)
    if found and re.match(r"(?i)no |none ", t) and "; and " in t:
        t = t.split("; and ", 1)[1]
    t = _cut(t).strip()
    return t[:1].upper() + t[1:]


def _li(text: str, note: str = "", cls: str = "") -> str:
    return (f'<li class="{cls}"><span class="sm-t">{esc(text)}</span>'
            + (f'<span class="sm-n">{esc(note)}</span>' if note else "") + "</li>")


#: the checks that measure the report's own reach, said with the blind spots and never as a red flag
ABOUT_REPORT = {"walk-coverage", "namesake-exposure", "hubs-met", "subject-hub", "group-standing", "replaced-return"}
SHORT = 240


def _short(text: str) -> str:
    """A check's own text, cut at a clause near SHORT letters; the whole text rides in the title."""
    text = " ".join((text or "").split())
    if len(text) <= SHORT:
        return text
    cut = max(text.rfind("; ", 0, SHORT), text.rfind(": ", 0, SHORT))
    return text[:cut if cut > 80 else SHORT].rstrip(" ;:,") + " …"


def names_to_compare(report: dict, most: int = 40) -> list:
    """[(group, [(name, note)], more)]: the party; its officers and holders, current then former; the companies its
    officers sit on; the people beside them there; a name only by its spelling set apart. Once each."""
    seen, groups = set(), []

    def take(rows):
        out = []
        for name, note in rows:
            name = (name or "").split(" · ")[0].strip()
            if name and name.lower() not in seen:
                seen.add(name.lower())
                out.append((name, note))
        return out
    subj = report.get("subject") or {}
    groups.append(("The party", take([(subj.get("title"), "")])))
    sec = {x.get("name"): x.get("items") or () for x in report.get("sections") or ()}
    people = [i for i in sec.get("officers", ()) if i.get("kind") in ("person", "organisation") and not i.get("suppressed")]
    now = [i for i in people if not (i.get("dates") or {}).get("end")]
    gone = [i for i in people if (i.get("dates") or {}).get("end")]
    groups.append(("Its directors and shareholders now", take((i.get("title"), (i.get("dates") or {}).get("text", ""))
                                                              for i in now)))
    groups.append(("Its former directors and shareholders", take((i.get("title"), (i.get("dates") or {}).get("text", ""))
                                                                 for i in gone)))
    web = [i for i in sec.get("web", ()) if not i.get("suppressed")]
    spelled = [i for i in web if str(i.get("rule") or "").startswith("name-only")]
    web = [i for i in web if i not in spelled]
    groups.append(("Other companies its directors sit on", take((i.get("title"), "") for i in web
                                                                if i.get("kind") == "organisation")))
    groups.append(("People on those other companies", take((i.get("title"), "") for i in web if i.get("kind") == "person")))
    groups.append(("Only the name matches: probably someone else", take((i.get("title"), "") for i in spelled)))
    return [(g, rows[:most], max(0, len(rows) - most)) for g, rows in groups if rows]


#: a register behind by less than this is not listed (Arthur, 9 December 2026: "if they are less than 3 days stale they
#: dont need a flag")
STALE_DAYS = 3
_WHEN = re.compile(r"(?:newest|since|at) (\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b")
_MON = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}


def behind_since(why: str, today):
    """The earliest date the light's reason names as when its copy went quiet or its trouble began; None when it names
    none (an incomplete copy, which no date makes fresh)."""
    import datetime as dt
    got = []
    for d, m in _WHEN.findall(why or ""):
        try:
            x = dt.date(today.year, _MON[m], int(d))
        except ValueError:
            continue
        got.append(x if x <= today else x.replace(year=today.year - 1))
    return min(got) if got else None


#: a register listed only when the report met one of its rows (Arthur, 9 December 2026: councillors' interests are not
#: relevant "if none of the directors or shareholders is a past or present councillor")
ONLY_IF_MET = {"councillor_interests": "councillor"}


def stale_registers(template, lights_now: dict, words: dict, report: dict = None, today=None) -> list:
    """[(register label, light, reason)] for the registers this report reads whose copy is not green today, less those
    behind by under STALE_DAYS and those whose rows the report never met."""
    import datetime as dt
    from products.board import catalogue as cat
    today = today or dt.date.today()
    views = {it.get("view") or "" for sec in (report or {}).get("sections") or () for it in sec.get("items") or ()}
    out, seen = [], set()
    for r in template.reads:
        v = cat.BY_NAME.get(r.view)
        reg = getattr(v, "register", None) if v else None
        if not reg or reg in seen:
            continue
        seen.add(reg)
        light, why = (lights_now.get(reg) or ("grey", "no light computed"))[:2]
        if light not in ("red", "orange"):
            continue
        if reg in ONLY_IF_MET and not any(ONLY_IF_MET[reg] in v for v in views):
            continue
        since = behind_since(why, today)
        if since is not None and (today - since).days < STALE_DAYS:
            continue
        out.append((words.get(reg, reg), light, why))
    return out


#: why a check could not be answered, in a reader's words: (pattern over the check's own text, the reason); the first
#: that matches says it (Arthur, 9 December 2026: "let's make the rest of the notes more human readable")
UNKNOWN = (
    (re.compile(r"walk (stopped|left|listed)|stopped before reading|past its limit|did not read every|not expanded", re.I),
     "This party is linked to more records than one report reads. The records left unread could hold the answer: "
     "start a report from the companies further out."),
    (re.compile(r"current roles only|past (directorships|officers|roles)|past .* not held", re.I),
     "For most companies we hold only today's directors and shareholders, so a company someone has left, or one "
     "since removed, cannot be checked yet."),
    (re.compile(r"District Court|holds a part|in part|the corpus holds", re.I),
     "We hold only some court and tribunal decisions, so finding none does not mean there are none."),
    (re.compile(r"private tables|stays in", re.I),
     "The record that would answer it names a private person and is kept out of reports."),
    (re.compile(r"not held|is not held|are not held", re.I),
     "We do not hold the register this needs."),
    (re.compile(r"no links are published|links", re.I),
     "The records that join this party to others are not ready, so this cannot be followed."),
)


def _n(pattern: str, text: str) -> str:
    m = re.search(pattern, text or "", re.I)
    return m.group(1) if m else ""


def reach(f: dict) -> str:
    """How far the report reached, said plainly, with the report's own numbers (Arthur, 9 December 2026)."""
    t, r = f.get("text") or "", f["rule"]
    if r == "walk-coverage":
        n = _n(r"(\d[\d,]*) past this report's limit|(?:left|and left) (\d[\d,]*)", plain(t)) or _n(r"(\d[\d,]*) past", t)
        return ((f"The report reached more companies than it reads; {n} were not read. " if n else
                 "The report did not read every company it reached. ")
                + "Start a report from any of them to see it.")
    if r == "namesake-exposure":
        n = _n(r"(\d[\d,]*) near records?", t)
        return ((f"{n} records here may belong to someone else with the same name; " if n else
                 "Some records here may belong to someone else with the same name; ")
                + "each says why it is listed and none is counted as the party's.")
    if r == "hubs-met":
        n = _n(r"^(\d[\d,]*)", t)
        return ((f"{n} nominee, trustee or professional-director companies are in its network. " if n else
                 "Nominee, trustee or professional-director companies are in its network. ")
                + "A link through one of them means little: they act for many.")
    if r == "subject-hub":
        n = _n(r"holds (\d[\d,]*) directorships", t)
        return ("This party is a professional director or nominee"
                + (f" ({n} directorships)" if n else "") + ", so sharing a board with it says little.")
    if r == "group-standing":
        return ("Some of its records may belong to two different people with the same name, so the joined records "
                "are listed as possible, not confirmed.")
    if r == "replaced-return":
        return "Some figures come from a return that was later replaced; the newer one is the one to read."
    return first(t, True)


def unknown_why(text: str) -> str:
    """The reason a check could not be answered, in plain words."""
    for pattern, why in UNKNOWN:
        if pattern.search(text or ""):
            return why
    return first(text, True) or "Not enough records to say."


def clear_list(report: dict) -> str:
    """The checks that found nothing, folded, for the addenda under the report box (Arthur, 10 December 2026)."""
    clear = [f for f in report.get("flags") or () if f["status"] == "clear" and f["rule"] not in ABOUT_REPORT
             and f["rule"] not in REMOVED]
    if not clear:
        return ""
    label = lambda f: PLAIN.get(f["rule"], f["rule"].replace("-", " ").capitalize())   # noqa: E731
    return (f'<details class="rs-more"><summary>Checked and nothing found ({len(clear)})</summary><ul class="sm-list">'
            + "".join(f'<li class="clear"><span class="sm-t">{esc(label(f))}</span></li>' for f in clear)
            + "</ul></details>")


#: the flags whose records are other companies that failed, listed company by company (Arthur, 10 December 2026)
FAILED_RULES = ("repeat-insolvency",)


def _when(d) -> str:
    return f"{d:%-d %b %Y}" if d else ""


def failed_companies(conn, cited: list, by_ref: dict) -> list:
    """The failed companies a flag cites, one entry each, newest notice first: its name and status, the party's people
    it was reached through, and its people, directors first, then shareholders, current before past (Arthur, 10
    December 2026: "list the failed companies and make them expandable to show the people involved. directors first,
    then shareholders")."""
    from products.board import db
    order, through = [], {}
    for it in cited:
        ref = it["ref"] if it.get("view") == "companies" else it.get("via")
        if not ref or not ref.startswith("companies:"):
            continue
        if ref not in through:
            order.append(ref)
            through[ref] = []
        o = by_ref.get(it.get("through") or "")
        if o and o.get("title") and o["title"] not in through[ref]:
            through[ref].append(o["title"])
    if not order:
        return []
    keys = [r.partition(":")[2] for r in order]
    co = {r["key"]: r for r in db.rows(conn, "SELECT key, name, status, removed_on FROM pub.companies WHERE key = ANY(%s)", (keys,))}
    ds, hs = {}, {}
    for r in db.rows(conn, "SELECT entity_key, key, full_name, role_type, appointed_on, ended_on, in_latest, suppressed "
                           "FROM pub.directors WHERE entity_key = ANY(%s) "
                           "ORDER BY in_latest DESC, appointed_on NULLS LAST, full_name", (keys,)):
        ds.setdefault(r["entity_key"], []).append(r)
    for r in db.rows(conn, "SELECT entity_key, key, name, shareholder_type, shares, in_latest, suppressed "
                           "FROM pub.shareholders WHERE entity_key = ANY(%s) "
                           "ORDER BY in_latest DESC, shares DESC NULLS LAST, name", (keys,)):
        hs.setdefault(r["entity_key"], []).append(r)
    out = []
    for ref, key in zip(order, keys):
        c = co.get(key) or {}
        out.append({"ref": ref, "name": c.get("name") or (by_ref.get(ref) or {}).get("title") or key,
                    "status": c.get("status") or "", "removed_on": c.get("removed_on"), "through": through[ref],
                    "directors": ds.get(key, []), "shareholders": hs.get(key, [])})
    return out


def failed_html(companies: list) -> str:
    """Each failed company folded; open, its directors then its shareholders, each opening the person's dossier."""
    from products.board.panoptic import report_sections as rs
    out = []
    for c in companies:
        bits = [b for b in (c["status"], f"removed {_when(c['removed_on'])}" if c["removed_on"] else "") if b]
        via = f'<p class="sm-via">Through {esc(", ".join(c["through"]))}</p>' if c["through"] else ""
        drows = [(rs._link(d["full_name"], f"directors:{d['key']}", whole=True),
                  esc((d["role_type"] or "Director").capitalize()),
                  esc(f'{_when(d["appointed_on"])} to {_when(d["ended_on"])}' if d["appointed_on"] and d["ended_on"]
                      else f'to {_when(d["ended_on"])}' if d["ended_on"]
                      else (f'from {_when(d["appointed_on"])}' if d["appointed_on"] else "") + ("" if d["in_latest"] else " (past)")
                      or ("current" if d["in_latest"] else "past")))
                 for d in c["directors"]]
        hrows = [(rs._link(h["name"], f"shareholders:{h['key']}", whole=True),
                  esc(f"{h['shares']:,} shares" if h["shares"] is not None else ""),
                  esc("current" if h["in_latest"] else "past")) for h in c["shareholders"]]
        body = (via
                + (f'<p class="rs-g">Directors <span class="n">{len(drows)}</span></p>'
                   + rs._table(("Name", "Role", "When"), drows) if drows else '<p class="rs-none">No directors held.</p>')
                + (f'<p class="rs-g">Shareholders <span class="n">{len(hrows)}</span></p>'
                   + rs._table(("Name", "Holding", "When"), hrows) if hrows else '<p class="rs-none">No shareholders held.</p>'))
        out.append(f'<li><details class="sm-co"><summary>{rs._link(c["name"], c["ref"], whole=True)}'
                   f'{(" <span class=\"sm-n\">" + esc(" · ".join(bits)) + "</span>") if bits else ""}</summary>{body}</details></li>')
    return '<ul class="sm-cos">' + "".join(out) + "</ul>"


def html(report: dict, product: str, template=None, lights_now: dict = None, words: dict = None, lead: str = "", conn=None) -> str:
    flags = report.get("flags") or []
    about = [f for f in flags if f["rule"] in ABOUT_REPORT and f["status"] == "fired"]
    flags = [f for f in flags if f["rule"] not in ABOUT_REPORT and f["rule"] not in REMOVED]
    red = [f for f in flags if f["status"] == "fired" and f["severity"] == "red"]
    amber = [f for f in flags if f["status"] == "fired" and f["severity"] == "amber"]
    noted = [f for f in flags if f["status"] == "fired" and f["severity"] not in ("red", "amber")]
    blocked = sorted((f for f in flags if f["status"] == "blocked"), key=lambda f: RANK.get(f["severity"], 3))
    clear = [f for f in flags if f["status"] == "clear"]
    label = lambda f: PLAIN.get(f["rule"], f["rule"].replace("-", " ").capitalize())   # noqa: E731

    def lines(fs, cls=None):
        return '<ul class="sm-list">' + "".join(
            f'<li class="{cls or "sev-" + f["severity"]}" title="{esc(f["text"])}"><span class="sm-t">{esc(label(f))}'
            f'</span><span class="sm-n">{esc(_short(plain(f["text"])))}</span></li>' for f in fs) + "</ul>"
    by_ref = {it["ref"]: it for sec in report.get("sections") or () for it in sec.get("items") or () if it.get("ref")}
    subj = report.get("subject") or {}
    if subj.get("ref"):
        by_ref.setdefault(subj["ref"], subj)

    def opened(fs):
        """Each flag folded: its line, and under it the records it cites, each opening the record's dossier (Arthur,
        9 December 2026: "Make the "worth a looks" and red flags expandable and make sure the contained records can be
        opened in an inspector/dossier pane")."""
        from products.board.panoptic import report_sections as rs
        out_ = []
        for f in fs:
            cited = []
            for ref in dict.fromkeys(f.get("citations") or ()):
                it = by_ref.get(ref)
                if it is not None and not it.get("suppressed"):
                    cited.append(it)
            why = WHY.get(f["rule"])
            if f["rule"] == "shared-office":     # the address is the finding, not its rows (Arthur, 9 December 2026)
                cited = [it for it in cited if it.get("view") == "company_addresses"]
                addrs = [p.strip() for p in plain(f["text"]).split(";")[:-1]]
                body = ('<ul class="sm-addr">' + "".join(f"<li>{esc(a)}</li>" for a in addrs) + "</ul>")
            elif f["rule"] in FAILED_RULES and conn is not None and cited:
                cos = failed_companies(conn, cited, by_ref)
                body = failed_html(cos) if cos else rs.records(cited)
                cited = cos or cited             # the count beside the line is the companies'
            else:
                body = rs.records(cited) if cited else f'<p class="sm-full">{esc(first(f["text"], True))}</p>'
            out_.append(f'<li class="sev-{f["severity"]}"><details class="sm-x"><summary><span class="sm-t">{esc(label(f))}'
                        f' <span class="n">{len(cited)}</span></span><span class="sm-n">{esc(why or first(f["text"], True))}</span>'
                        f"</summary>{body}</details></li>")
        return '<ul class="sm-list">' + "".join(out_) + "</ul>"
    # no "Summary" title; red flags and worth a look first, then who runs and owns it and their other companies
    # (`lead`) (Arthur, 9 December 2026)
    out = ['<section class="sm">']
    # 1. red flags, then what deserves a look
    head = f'<h3 class="sm-red">Red flags <span class="n">{len(red)}</span></h3>'
    sub = ('<p class="sm-sub">A company in liquidation, receivership or administration, a banned director, a bankruptcy, '
           'a sanctions listing, a prosecution. It is what the records say, not a judgment: open it to see the '
           'records.</p>')
    if red:
        out.append(head + sub + opened(red))
    else:   # none: folded (Arthur, 9 December 2026: "where there are no red flags, collapse it")
        out.append(f'<details class="sm-fold"><summary>{head}</summary>{sub}<p class="sm-none">None found in the '
                   'registers we hold. That is not a clear: the full report below '
                   'shows what each check read.</p></details>')
    # "for context" folded into "worth a look", after its own (Arthur, 9 December 2026)
    if amber or noted:
        out.append(f'<h3 class="sm-amber">Worth a look <span class="n">{len(amber) + len(noted)}</span></h3>'
                   + opened(amber + noted))
    out.append(lead)
    # 2. what could not be checked: removed from the summary (Arthur, 9 December 2026); the full report keeps each check
    # 4. blind spots: removed from the summary (Arthur, 9 December 2026); what we do not hold is tracked on the issues tab
    # 5. checked and clear: moved to the addenda under the box (Arthur, 10 December 2026; clear_list below)
    out.append('</section>')   # the footer line removed (Arthur, 9 December 2026)
    return "".join(out)


CSS = """
.paper.civic .sm{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:1rem 1.3rem;margin:0 0 1rem}
.paper.civic .sm>section:first-child{margin-top:0;padding-top:0;border:0;background:none}
.paper.civic .sm>section:first-child>h2:first-child{margin-top:0}
.paper.civic .sm h2{font:700 22px var(--head,Georgia,serif);margin:.2rem 0 .6rem}
.paper.civic .sm h3{font:700 16px var(--body);margin:1.1rem 0 .4rem;display:flex;gap:.5rem;align-items:baseline}
.paper.civic .sm h3 .n{font:12px var(--data);color:var(--mute)}
.paper.civic .sm-red{color:#a3261b}.paper.civic .sm-amber{color:#8a5a00}
.paper.civic .sm-list,.paper.civic .sm-names{list-style:none;margin:0;padding:0}
.paper.civic .sm-list li{display:flex;flex-direction:column;gap:.1rem;padding:.45rem .7rem;border-left:3px solid var(--line);
  margin:.3rem 0;background:#f7f9fb;border-radius:0 6px 6px 0}
.paper.civic .sm-list li.sev-red{border-left-color:#c0392b}.paper.civic .sm-list li.sev-amber{border-left-color:#d49a00}
.paper.civic .sm-list li.light-red{border-left-color:#c0392b}.paper.civic .sm-list li.light-orange{border-left-color:#e08a00}
.paper.civic .sm-list li.gap{border-left-color:#7a8796}.paper.civic .sm-list li.clear{border-left-color:#2e8b57}
.paper.civic .sm-t{font-weight:600;font-size:14px}
.paper.civic details.sm-fold>summary{cursor:pointer;list-style:none}
.paper.civic details.sm-fold>summary::-webkit-details-marker{display:none}
.paper.civic details.sm-fold>summary h3{display:inline-block}
.paper.civic details.sm-fold>summary h3::before{content:"▸ ";color:var(--mute)}
.paper.civic details.sm-fold[open]>summary h3::before{content:"▾ "}
.paper.civic details.sm-x summary{cursor:pointer;display:flex;flex-direction:column;gap:.1rem;list-style:none}
.paper.civic details.sm-x summary::-webkit-details-marker{display:none}
.paper.civic details.sm-x summary .sm-t::before{content:"▸ ";color:var(--mute)}
.paper.civic details.sm-x[open] summary .sm-t::before{content:"▾ "}
.paper.civic details.sm-x .sm-t .n{font:12px var(--data);color:var(--mute);font-weight:400}
.paper.civic .sm-full{margin:.5rem 0 .3rem;font-size:13.5px;line-height:1.45}
.paper.civic ul.sm-cos{list-style:none;margin:.4rem 0 .2rem;padding:0}
.paper.civic ul.sm-cos>li{display:block;border:0;border-top:1px solid var(--line);border-radius:0;background:none;padding:.35rem 0;margin:0}
.paper.civic details.sm-co>summary{cursor:pointer;list-style:none;font-size:14px}
.paper.civic details.sm-co>summary::-webkit-details-marker{display:none}
.paper.civic details.sm-co>summary::before{content:"\25b8  ";color:var(--mute)}
.paper.civic details.sm-co[open]>summary::before{content:"\25be  "}
.paper.civic details.sm-co>summary .sm-n{margin-left:.4rem}
.paper.civic details.sm-co>*:not(summary){margin-left:1.1rem}
.paper.civic .sm-via{font-size:12.5px;color:var(--mute);margin:.3rem 0}
.paper.civic ul.sm-recs{margin:.2rem 0 .3rem 1rem;padding:0;font-size:13.5px}
.paper.civic ul.sm-recs li{display:list-item;border:0;padding:.15rem 0;background:none}
.paper.civic .sm-when{color:var(--mute);font-size:12.5px;margin-left:.3rem}
.paper.civic .sm-n{font-size:12.5px;color:var(--mute)}
.paper.civic .sm-names{columns:2;column-gap:2rem}.paper.civic .sm-names li{padding:.15rem 0;font-size:14px;break-inside:avoid}
.paper.civic .sm-sub{font-size:13px;color:var(--mute);margin:.3rem 0}
.paper.civic .sm-none{font-size:14px;margin:.2rem 0}
.paper.civic .sm-g{font:600 13px var(--body);color:var(--ink);margin:.8rem 0 .2rem}
.paper.civic .sm-g .n{font:12px var(--data);color:var(--mute)}
.paper.civic .sm-clear summary{cursor:pointer;font-weight:600;margin-top:1rem}
.paper.civic .sm-foot{margin-top:1rem}
"""
