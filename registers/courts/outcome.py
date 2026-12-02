"""The outcome of a judgment that prints no lettered orders under its heading
(the High Court's, chiefly): read from its result section, or from a
sentencing's last pages, in the closed vocabulary of `caption.OUTCOME`
("application dismissed", "appeal allowed") and of SENTENCES ("sentence:
imprisonment"). No model; the words are never kept, only the vocabulary.

Card high-court-outcomes-are-not-read (Arthur, 3 December 2026: the courts
plan, docs/research/courts-plan-2026-12-03.md, tranche 3). Measured on a
fixed sample of the High Court's and the Court of Appeal's judgments: see
the plan.

  section(pages)        the text of the last result heading to the end, or ""
  read(pages, sentencing=False)   (outcome list, basis) basis: result section | sentence | None

A recited outcome of another court ("the District Court's application was
declined") is the risk: only the result section, the judgment's own last
part, is read, and in it only the court's own dispositive words.
"""
import re

from registers.courts import caption

VERSION = "registers.courts.outcome 1"

#: the heading of a judgment's own result: a line of its own, title or upper case, sometimes numbered or lettered
RESULT_HEAD = re.compile(
    r"^\s{0,12}(?:[A-Z]\.?\s+|\d{1,2}\.?\s+|\([a-z]\)\s+)?"
    r"(Result|Outcome|Disposition|Conclusions?|Orders?|Decision|Summary of (?:result|orders|conclusions)|"
    r"Result and (?:costs|orders)|Conclusion and (?:orders|result|costs)|Costs and result|Orders and costs|"
    r"RESULT|OUTCOME|DISPOSITION|CONCLUSIONS?|ORDERS?|RESULT AND (?:COSTS|ORDERS)|CONCLUSION AND (?:ORDERS|RESULT|COSTS))"
    r"\s*:?\s*$", re.M)
#: where the judgment's own text ends: the solicitors' block, a signature rule, the judge's signature line
END = re.compile(r"^\s*(?:Solicitors?\s*:|Counsel\s*:|_{5,}|-{5,}\s*$)", re.M)
#: "I dismiss the application", "I grant leave", "the appeal must be dismissed": the court's own words in the result
ACTIVE = re.compile(r"\b(?:I|We|the Court)\s+(?:therefore\s+|accordingly\s+|also\s+)?"
                    r"(dismiss|allow|grant|decline|quash|strike out|set aside|refuse|uphold)\s+"
                    r"(?:the\s+|this\s+|both\s+|each\s+|their\s+|his\s+|her\s+|its\s+|[\w’'-]+[’']s?\s+){0,3}?"
                    r"(cross-appeal|appeals?|applications?|claims?|proceedings?|charges?|conviction|sentence|"
                    r"leave to appeal|judicial review|review)\b", re.I)
PAST = {"dismiss": "dismissed", "allow": "allowed", "grant": "granted", "decline": "declined", "quash": "quashed",
        "strike out": "struck out", "set aside": "set aside", "refuse": "refused", "uphold": "upheld"}
MUST = re.compile(r"\b(cross-appeal|appeals?|applications?|claims?|proceedings?|charges?)\s+(?:must|should|will|is to|are to)\s+"
                  r"(?:therefore\s+|accordingly\s+)?be\s+(dismissed|allowed|granted|declined|struck out|set aside|refused)\b", re.I)
#: "the appeal succeeds", "the application fails": the court's verdict in its own words
VERDICT = re.compile(r"\b(cross-appeal|appeals?|applications?|claims?)\s+(?:therefore\s+|accordingly\s+|also\s+)?(succeeds?|fails?)\b", re.I)
VERDICT_WORD = {("appeal", True): "allowed", ("appeal", False): "dismissed", ("cross-appeal", True): "allowed",
                ("cross-appeal", False): "dismissed", ("application", True): "granted", ("application", False): "declined",
                ("claim", True): "upheld", ("claim", False): "dismissed"}
#: judgment for a party: "summary judgment is entered", "judgment is granted to the plaintiff", "there will be judgment for"
ENTERED = re.compile(r"\b(?:summary\s+)?judgment\s+(?:is|will be|is to be)\s+(?:entered|granted)\b|"
                     r"\bthere\s+(?:will|is to)\s+be\s+(?:summary\s+)?judgment\s+for\b", re.I)
#: the last numbered paragraphs, read when no result heading is printed
PARA_START = re.compile(r"^\s{0,12}\[(\d{1,4})\]\s", re.M)
TAIL_PARAS = 3
#: the words that impose a sentence ("I sentence you to", "you are sentenced to", "the end sentence is"), and the kind
#: of sentence in the words after them: the first kind named there, never the term or the name. Read in the last
#: paragraphs only, where the sentence is imposed (a sentencing discusses home detention and imprisonment before it)
IMPOSE = re.compile(r"\b(?:I\s+(?:therefore\s+|accordingly\s+|now\s+)?sentence\s+(?:you|him|her|them|each\s+of\s+you)|"
                    r"you\s+are\s+(?:therefore\s+|accordingly\s+|now\s+)?(?:each\s+)?sentenced|"
                    r"(?:he|she|they)\s+(?:is|are)\s+sentenced|the\s+(?:end|final|total)\s+sentence\s+(?:is|will\s+be))\b", re.I)
IMPOSE_WINDOW = 120
KINDS = (("life imprisonment", re.compile(r"\blife\s+imprisonment", re.I)),
         ("preventive detention", re.compile(r"\bpreventive\s+detention", re.I)),
         ("home detention", re.compile(r"\bhome\s+detention", re.I)),
         ("community detention", re.compile(r"\bcommunity\s+detention", re.I)),
         ("intensive supervision", re.compile(r"\bintensive\s+supervision", re.I)),
         ("community work", re.compile(r"\bcommunity\s+work", re.I)),
         ("supervision", re.compile(r"\bsupervision", re.I)),
         ("imprisonment", re.compile(r"\bimprisonment", re.I)),
         ("fine", re.compile(r"\bfine(?:d)?\b", re.I)))
DISCHARGES = (("discharged without conviction", re.compile(r"\bdischarged?\s+(?:you\s+)?without\s+conviction", re.I)),
              ("convicted and discharged", re.compile(r"\bconvicted\s+and\s+discharged", re.I)))


def section(pages: dict) -> str:
    """The text from the judgment's last result heading to its end (the solicitors' block), or ""."""
    order = sorted(pages)
    whole = "\n".join(pages[p] or "" for p in order)
    heads = list(RESULT_HEAD.finditer(whole))
    if not heads:
        return ""
    last = heads[-1]
    # a heading in the first fifth is the judgment's summary of its result, which the High Court prints too
    rest = whole[last.end():]
    cut = END.search(rest)
    return rest[:cut.start()] if cut else rest


def tail(pages: dict) -> str:
    """The judgment's last TAIL_PARAS numbered paragraphs, to its end (the solicitors' block), or ""."""
    whole = "\n".join(pages[p] or "" for p in sorted(pages))
    cut = END.search(whole, len(whole) // 2)
    body = whole[:cut.start()] if cut else whole
    starts = [m.start() for m in PARA_START.finditer(body)]
    if not starts:
        return ""
    return body[starts[-TAIL_PARAS] if len(starts) >= TAIL_PARAS else starts[0]:]


def _vocab(text: str) -> list:
    out = []
    for m in caption.OUTCOME.finditer(text):
        o = f"{m.group(1).lower()} {m.group(2).lower()}"
        if o not in out:
            out.append(o)
    for m in MUST.finditer(text):
        o = f"{m.group(1).lower()} {m.group(2).lower()}"
        if o not in out:
            out.append(o)
    for m in VERDICT.finditer(text):
        noun = m.group(1).lower()
        base = noun if noun == "cross-appeal" else noun.rstrip("s")
        o = f"{noun} {VERDICT_WORD[(base, m.group(2).lower().startswith('succeed'))]}"
        if o not in out:
            out.append(o)
    if ENTERED.search(text) and "judgment entered" not in out:
        out.append("judgment entered")
    for m in ACTIVE.finditer(text):
        noun = m.group(2).lower()
        noun = {"leave to appeal": "leave to appeal", "judicial review": "application for judicial review", "review": "application for judicial review"}.get(noun, noun)
        o = f"{noun} {PAST[m.group(1).lower()]}"
        if o not in out:
            out.append(o)
    return out


def sentences(pages: dict) -> list:
    """The kinds of sentence imposed in the judgment's last paragraphs, in the order imposed."""
    text = re.sub(r"\s+", " ", tail(pages))
    out = []
    for m in IMPOSE.finditer(text):
        window = text[m.end():m.end() + IMPOSE_WINDOW]
        hits = [(k.search(window).start(), kind) for kind, k in KINDS if k.search(window)]
        if hits:
            kind = min(hits)[1]
            if f"sentence: {kind}" not in out:
                out.append(f"sentence: {kind}")
    for kind, rx in DISCHARGES:
        if rx.search(text) and f"sentence: {kind}" not in out:
            out.append(f"sentence: {kind}")
    return out


def read(pages: dict, sentencing: bool = False) -> tuple:
    """(outcome list, basis) of a judgment with no orders read under its heading."""
    if sentencing:
        got = sentences(pages)
        if got:
            return got, "sentence"
    sec = section(pages)
    if sec:
        got = _vocab(re.sub(r"\s+", " ", sec))
        if got:
            return got, "result section"
    got = _vocab(re.sub(r"\s+", " ", tail(pages)))
    if got:
        return got, "last paragraphs"
    return [], None
