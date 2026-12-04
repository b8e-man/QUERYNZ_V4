"""What a court document's text cites and states, by its shape, no model (Arthur, 4 December 2026: "let's do the no
model needed stuff ... an addition to the document profile but we also want to apply it retroactively";
docs/research/court-judgments-contents-2026-12-04.md). One table, `courts.text_items`, rebuilt at every load beside
`courts_private.identifiers`, so every document the lane holds has the pass the night it lands, the old ones included.

The kinds:
  - `case_cited`: another judgment by its neutral citation ([2019] NZSC 61) or a Māori court's minute-book reference
    (330 Taitokerau MB 128); `normal` the citation with its spaces made single. The document's own citation is kept
    too (a running head prints it on every page); a surface leaves it out by the judgment's citation;
  - `report_cited`: a law report's citation ([2005] 3 NZLR 721, [2005] 1 ERNZ 808);
  - `statute`: an Act by its title and year (Employment Relations Act 2000), the words before the title that are not
    part of it ("under the", "Section 103 of the") taken off;
  - `section`: a section reference (s 103(1)(a), ss 12 and 13, section 4); `detail` the Act the same sentence names
    right after it ("of the Holidays Act 2003"), else NULL (the document's main Act, unstated);
  - `amount`: a dollar amount; `normal` the amount in dollars, as text (a "million" multiplied out); `detail` its sense
    from the nearest sense word just before it or just after it in the sentence: costs, disbursements, damages, compensation, reparation, fine, penalty,
    remuneration, interest, security, price, debt, or NULL; `ordered` true where the words before it order or award it
    ("ordered to pay", "is to pay", "award", "judgment for");
  - `date`: a date the text states in words (14 March 2026); `normal` the ISO date. A date in the words of a date of
    birth is left out (that is an identifying detail: courts_private.identifiers).

Each kind and `normal` (and `detail`) is one row per document, at the first page printing it, with how many times the
document prints it (`times`). Nothing here names a person: the values are citations, titles, sections, sums and dates.

    find(texts)                    [(kind, value, normal, detail, ordered, page, times)]
    rows(sha, texts, profile, version, read_from, now)   the table's rows for one document
"""
import datetime as dt
import re

READER = "registers.courts.textitems 1"
KINDS = ("case_cited", "report_cited", "statute", "section", "amount", "date")
#: the senses an amount takes from the words before it, first match wins (the order matters: "costs" before "damages"
#: since "costs of the damages claim" is costs)
SENSES = (
    ("disbursements", r"disbursements?"),
    ("costs", r"costs?\b(?!\s+of\s+(?:living|sale|repair))|scale\s+\d|category\s+[123]|2B\b|indemnity"),
    ("reparation", r"reparation|emotional harm"),
    ("compensation", r"compensation|hurt(?:,)?\s+(?:and\s+)?humiliation|s\s*123\(1\)\(c\)"),
    ("damages", r"damages"),
    ("fine", r"\bfined?\b|\bfines\b"),
    ("penalty", r"penalt(?:y|ies)|pecuniary"),
    ("remuneration", r"remuneration|wages?|salary|arrears|holiday pay|lost earnings|income"),
    ("interest", r"interest"),
    ("security", r"security for costs|\bsecurity\b|\bbond\b|\bbail\b"),
    ("price", r"purchase price|sale price|sold for|price of|valued? at|valuation"),
    ("debt", r"\bdebt\b|\bowed\b|\bowing\b|\bloan\b|\badvance\b|\bjudgment sum\b|outstanding"),
)
_SENSES = [(name, re.compile(rx, re.I)) for name, rx in SENSES]
_ORDERED = re.compile(r"\b(?:ordered? to pay|is to pay|are to pay|shall pay|must pay|pay(?:s)? the|to pay|awarded?|award of|"
                      r"judgment (?:is entered )?for|entered for|order(?:ed)? .{0,30}?\bpay|liable (?:to pay|for))\b", re.I)
_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
           "December")
_MONTH = {m: i for i, m in enumerate(_MONTHS, 1)}
NEUTRAL = re.compile(r"\[((?:19|20)\d\d)\]\s+(NZ[A-Za-z]{2,7})\s+(\d{1,6})\b")
MINUTE_BOOK = re.compile(r"\b(\d{1,4})\s+([A-Z][a-zāēīōū]+(?:\s+[A-Z][a-zāēīōū]+)?)\s+MB\s+(\d{1,4})\b")
REPORT = re.compile(r"\[((?:18|19|20)\d\d)\]\s+(?:(\d)\s+)?(NZLR|NZFLR|ERNZ|NZELR|NZELC|NZTC|NZCLC|NZAR|NZRMA|ELRNZ|NZCPR|NZBLC|"
                    r"NZCCLR|NZPC|CRNZ|TCLR|PRNZ|NZFRS|AC|QB|KB|Ch|WLR|All ER|HCA|CLR|UKSC|UKHL|EWCA Civ|EWCA Crim)\s+(\d{1,5})\b")
# an Act's title: capitalised words (and the short words a title carries), then Act and a year
_TITLE_WORD = r"(?:\(?[A-ZĀĒĪŌŪ][\w’'()\-āēīōū]*|of|and|the|for|in|on|to|o|ā|me|te)"
STATUTE = re.compile(rf"\b({_TITLE_WORD}(?:\s+{_TITLE_WORD}){{0,11}}?\s+Act\s+((?:18|19|20)\d\d))\b")
_LEAD = {"under", "the", "of", "in", "and", "to", "for", "on", "section", "sections", "s", "ss", "part", "schedule", "pursuant",
         "by", "see", "cf", "also", "this", "that", "its", "an", "a", "as", "is", "was", "per", "both", "former", "now", "with",
         "amended", "repealed", "replaced", "within", "unlike", "contrary", "breach", "breached"}
SECTION = re.compile(r"\b(?:ss?|sections?)\s+(\d{1,4}[A-Z]{0,3}(?:\(\d{1,3}[A-Za-z]?\))*(?:\([a-z]{1,5}\))*)(?![\w(])")
_SECTION_ACT = re.compile(rf"^[^.;]{{0,30}}?\bof\s+the\s+({_TITLE_WORD}(?:\s+{_TITLE_WORD}){{0,11}}?\s+Act\s+(?:18|19|20)\d\d)\b")
AMOUNT = re.compile(r"(?<![\w$])\$\s?(\d{1,3}(?:,\d{3})+|\d+)(\.\d{1,2})?(?:\s?(million|m|billion|bn)\b)?")
DATE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({'|'.join(_MONTHS)})\s+((?:18|19|20)\d\d)\b")
_BIRTH = re.compile(r"(?:born|birth|D\.?O\.?B\.?)\W{0,3}(?:on\W{0,2})?$", re.I)


def _space(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def statute_title(raw: str) -> str:
    """The Act's title: the match with the words before the title proper taken off ("under the Holidays Act 2003" →
    "Holidays Act 2003"); "" when nothing but the word Act and a year is left."""
    raw = _space(raw)
    if " and the " in raw:                      # "the High Court Rules and the Judicial Review Procedure Act 2016"
        raw = raw.rsplit(" and the ", 1)[1]
    words = raw.split(" ")
    while len(words) > 2 and (words[0].lower().strip("()") in _LEAD or not words[0].lstrip("(")[:1].isupper()
                              or (words[0].isupper() and len(words[0]) > 1 and words[1] in ("of", "the"))):
        words.pop(0)                             # "under the", "IN THE MATTER of the"
    title = " ".join(words)
    return title if re.match(r"^[A-ZĀĒĪŌŪ]", title) and len(words) > 2 and words[0] not in ("Act",) else ""


def amount_value(whole: str, cents: str, scale: str) -> str:
    n = float(whole.replace(",", "") + (cents or ""))
    n *= {"million": 1e6, "m": 1e6, "billion": 1e9, "bn": 1e9}.get((scale or "").lower(), 1)
    return f"{n:.2f}".rstrip("0").rstrip(".")


def sense(before: str, after: str = "") -> str:
    """An amount's sense: the sense word nearest it, in the 90 characters before it or the 30 after it up to the
    sentence's end ("$1.2 million in damages")."""
    after = re.split(r"[.;]", after, maxsplit=1)[0]
    best, dist = None, None
    for name, rx in _SENSES:
        for m in rx.finditer(before):
            d = len(before) - m.end()
            if dist is None or d < dist:
                best, dist = name, d
        for m in rx.finditer(after):
            if dist is None or m.start() < dist:
                best, dist = name, m.start()
    return best


def find(texts: dict) -> list:
    """[(kind, value as printed, normal, detail, ordered, first page, times)], in the order first printed."""
    got: dict = {}

    def add(kind, value, normal, detail, ordered, page):
        k = (kind, normal, detail)
        if k in got:
            got[k][6] += 1
            got[k][4] = got[k][4] or ordered
        else:
            got[k] = [kind, value, normal, detail, ordered, page, 1]

    for page in sorted(texts):
        text = texts[page] or ""
        for m in NEUTRAL.finditer(text):
            add("case_cited", _space(m.group(0)), f"[{m.group(1)}] {m.group(2)} {m.group(3)}", None, False, page)
        for m in MINUTE_BOOK.finditer(text):
            add("case_cited", _space(m.group(0)), f"{m.group(1)} {_space(m.group(2))} MB {m.group(3)}", None, False, page)
        for m in REPORT.finditer(text):
            vol = f"{m.group(2)} " if m.group(2) else ""
            add("report_cited", _space(m.group(0)), f"[{m.group(1)}] {vol}{m.group(3)} {m.group(4)}", None, False, page)
        for m in STATUTE.finditer(text):
            title = statute_title(m.group(1))
            if title:
                add("statute", title, title, None, False, page)
        for m in SECTION.finditer(text):
            act = _SECTION_ACT.match(text[m.end():m.end() + 160])
            title = statute_title(act.group(1)) if act else ""
            add("section", _space(m.group(0)), m.group(1), title or None, False, page)
        for m in AMOUNT.finditer(text):
            before = _space(text[max(0, m.start() - 90):m.start()])
            after = _space(text[m.end():m.end() + 30])
            add("amount", _space(m.group(0)), amount_value(m.group(1), m.group(2), m.group(3)), sense(before, after),
                bool(_ORDERED.search(re.split(r"[.;]\s", before)[-1][-80:])), page)
        for m in DATE.finditer(text):
            if _BIRTH.search(text[max(0, m.start() - 20):m.start()]):
                continue
            try:
                iso = dt.date(int(m.group(3)), _MONTH[m.group(2)], int(m.group(1))).isoformat()
            except ValueError:
                continue
            add("date", _space(m.group(0)), iso, None, False, page)
    return [tuple(v) for v in got.values()]


COLUMNS = ("key", "document", "kind", "value", "normal", "detail", "ordered", "times", "page", "place", "read_from",
           "reader", "profile", "profile_version", "loaded_at")


def rows(sha256: str, texts: dict, profile: str, version: int, read_from: str, now: str) -> list:
    """The table's rows for one document, keyed `<sha256>/item/<n>`, each a tuple in COLUMNS' order (a load holds
    about 30 a document for 113,000 documents: a tuple is a third of a dict's memory)."""
    return [(f"{sha256}/item/{n}", sha256, kind, value, normal, detail, ordered, times, page, f"by shape, page {page}",
             read_from or "text", READER, profile, version, now)
            for n, (kind, value, normal, detail, ordered, page, times) in enumerate(find(texts), 1)]
