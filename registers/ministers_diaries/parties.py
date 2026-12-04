"""Who a minister met from outside the minister's own office, and what kind of engagement it was, by rules (no model):
the reading the Panoptic diaries page ranks access by (Arthur, 5 December 2026: "do the whole lot"; the plan in the
conversation of 5 December: who gets access, rounds, across the ministers, connections).

    activity(meeting)            the engagement's kind from the label a meeting title starts with
    read(meeting, attendees)     (activity, subject, [party]) for one entry

The activity, from the label before a title's colon ("MEET: Fonterra", "MEDIA: Newstalk ZB", "SPEAK: Faraday Annual
Conference") or a title's first words where it has none: meeting, media, event, visit, speech, call, cabinet,
officials, travel, house (the House's business), other. Measured 5 December 2026: 118,111 of 208,816 titles carry a
label; MEET alone is 57,530.

The parties, each once per entry by its folded name, kept in the order found:
  - from the title's subject (what follows the label, or "Meeting with X"), split as an attendees text is split
    (attendees.split); a piece counts when it names a body (a body's word, initials, a legal ending), when an attendee
    of the same entry names the same body (one folded name the start of the other: "Wenita Forest Products" and
    "Wenita Forest representatives"), or when the engagement is media (the outlet: "MEDIA: Newstalk ZB");
  - from the attendees: each organisation part the splitter gave (attendees.organisation), and each person
    attendee, with the person's organisation where the release prints one;
  - never the Crown's own ("MBIE Officials", "Ministers", "Cabinet Committee"), a group with no body ("Officials",
    "Invited guests"), a bare role, or a withheld attendee; a person is a party only where the release names them.

Each party carries a sector (`sector`): government, parliament, local government, iwi and Māori, union, business,
industry body, community, education, health, international, media, or other (a body the rules cannot place). The
sector is by words in the name and is a reading for ranking and grouping, never a fact about the body: the panes
say so.
"""
from __future__ import annotations

import re

from registers.ministers_diaries import attendees as A

READER = "registers.ministers_diaries.parties 2"

ACTIVITIES = ("meeting", "media", "event", "visit", "speech", "call", "cabinet", "officials", "travel", "house", "other")
#: a title's label → its activity; a label not here is read by its words (LABEL_WORDS)
LABELS = {
    "meet": "meeting", "meeting": "meeting", "hui": "meeting", "bilateral": "meeting", "catch-up": "meeting",
    "catch up": "meeting", "dinner": "meeting", "lunch": "meeting", "breakfast meeting": "meeting",
    "media": "media", "media interview": "media", "iv": "media", "interview": "media", "media iv": "media",
    "media i/vw": "media", "media/interview": "media", "radio interview": "media", "pre-record": "media", "film": "media",
    "media announcement": "media", "announcement": "media", "press conference": "media", "podcast": "media",
    "attend": "event", "event": "event", "host": "event", "open": "event", "launch": "event", "attend & speak": "speech",
    "attend and speak": "speech", "attend/speak": "speech", "speak/attend": "speech", "speak and attend": "speech",
    "speak": "speech", "speech": "speech", "speaking": "speech", "speaking event": "speech", "remarks": "speech",
    "visit": "visit", "site visit": "visit", "tour": "visit",
    "call": "call", "phone call": "call", "phone": "call", "phonecall": "call", "phone-call": "call",
    "phone meeting": "call", "teleconference": "call", "videoconference": "call", "zoom": "call", "zoom meet": "call",
    "zoom meeting": "call", "virtual meet": "call", "video meet": "call", "via zoom": "call", "teams meet": "call",
    "meet via ph": "call",
    "cabinet": "cabinet", "cabinet committee": "cabinet",
    "officials": "officials",
    "international travel": "travel", "overseas travel": "travel", "travel": "travel",
    "estimates": "house", "select committee": "house", "house": "house", "question time": "house",
}
#: a label's words when the label is not in LABELS ("MEET VIA TEAMS", "MEDIA: …"), first match wins
LABEL_WORDS = (("media", r"\b(?:media|interview|radio|podcast|press)\b"), ("call", r"\b(?:phone|call|zoom|teams|video)\b"),
               ("speech", r"\b(?:speak|speech|address|remarks|keynote)\b"), ("cabinet", r"\bcabinet\b"),
               ("visit", r"\bvisit\b"), ("travel", r"\btravel\b"), ("event", r"\b(?:attend|event|launch|open|host|ceremony)\b"),
               ("meeting", r"\b(?:meet|meeting|hui|bilateral|catch)\b"), ("officials", r"\bofficials\b"))
#: a title with no label: its own words
TITLE_WORDS = (("cabinet", r"^\s*(?:cabinet|cab\b|executive council)"), ("house", r"^\s*(?:house|question time|estimates|"
               r"select committee|caucus)"), ("officials", r"\bofficials\b"), ("media", r"\b(?:media|interview)\b"),
               ("travel", r"\b(?:travel|flight|fly|depart|arrive)\b"), ("call", r"\b(?:phone|call|zoom|video conference)\b"),
               ("speech", r"\b(?:speech|speak|address)\b"), ("visit", r"\bvisit\b"),
               ("meeting", r"\b(?:meet|meeting|hui|with)\b"))
LABEL = re.compile(r"^\s*([A-Za-zĀ-ū][A-Za-zĀ-ū &/'’.-]{0,30}?)\s*[:–—-]\s+(.*)$", re.S)
WITH = re.compile(r"^\s*(?:meet(?:ing)?|call|catch[- ]up|dinner|lunch|hui)\s+with\s+(.+)$", re.I | re.S)

SECTORS = ("government", "parliament", "local government", "iwi and Māori", "union", "business", "industry body",
           "community", "education", "health", "international", "media", "other")
_W = lambda rx: re.compile(rx, re.I)  # noqa: E731
#: the sector rules, first match wins: the order matters (an "NZ Herald" is media before "NZ" makes it anything)
SECTOR_RULES = (
    ("media", _W(r"\b(?:media|radio|tv|tvnz|rnz|news|newstalk|zb|herald|stuff|newsroom|the post|the press|odt|"
                 r"otago daily times|1news|one news|three ?news|newshub|the platform|the spinoff|spinoff|interest\.co|"
                 r"nbr|businessdesk|mediaworks|nzme|sky news|whakaata|māori television|maori television|te ao māori news|"
                 r"morning report|checkpoint|breakfast|am show|q\+a|q ?& ?a|the hui|the nation|magazine|podcast|"
                 r"journalist|reporter|editor|broadcast|bfm|the country|radio live|magic|more fm|the listener|"
                 r"reuters|bloomberg|abc|bbc|cnn|the guardian|sunday star|times)\b")),
    ("international", _W(r"\b(?:embassy|ambassador|high commission(?:er)?|consul(?:ate)?(?:[- ]general)?|"
                         r"delegation from|foreign minister|minister of (?:foreign|trade) of|his excellency|her excellency|"
                         r"oecd|united nations|\bun\b|wto|apec|world bank|imf|asean|european (?:union|commission)|"
                         r"governor of [a-z]+|prime minister of|president of|state secretary|secretary of state)\b")),
    ("parliament", _W(r"(?:\bmp\b|\bmps\b|member of parliament|\bcaucus\b|select committee|executive council|"
                      r"\bprime minister\b|multi[- ]?minister|\bministers?\b|parliamentary under[- ]secretary|"
                      r"national party|labour party|green party|act party|nz first|new zealand first|te pāti māori|"
                      r"te pati maori|opposition|speaker of the house|leader of the house|whip)")),
    ("local government", _W(r"\b(?:(?:city|district|regional|unitary) council|auckland council|chatham islands council|"
                            r"mayors?|lgnz|local government|councillors?|zone \d|auckland transport|watercare|"
                            r"community board|local board)\b")),
    ("union", _W(r"\b(?:union|ctu|council of trade unions|psa|e tū|e tu|nzno|nzei|ppta|first union|munz|rmtu|"
                 r"tertiary education union|nurses organisation|unite)\b")),
    ("iwi and Māori", _W(r"\b(?:iwi|hapū|hapu|rūnanga|runanga|rūnaka|runaka|marae|ngāti|ngati|ngāi|ngai|ngā|nga|"
                         r"tūhoe|tuhoe|tainui|kāhui|kahui|whānau ora|whanau ora|māori council|maori council|"
                         r"iwi chairs|post[- ]settlement|taumata|kīngitanga|kingitanga|waitaha|te rūnanga|tribal)\b")),
    ("government", _W(r"\b(?:ministry|department|treasury|inland revenue|commission(?:er)?|ombudsman|auditor[- ]general|"
                      r"reserve bank|crown|tribunal|court|police|defence force|nzdf|army|navy|air force|corrections|"
                      r"customs|health nz|te whatu ora|pharmac|acc|waka kotahi|nzta|kāinga ora|kainga ora|worksafe|"
                      r"fire and emergency|natural hazards|eqc|callaghan|nzte|tourism nz|tourism new zealand|"
                      r"education new zealand|maritime nz|civil aviation|caa|kiwirail|transpower|crown entity|"
                      r"governor[- ]general|officials?|public service|crown law|gcsb|nzsis|statistics nz|stats nz|"
                      r"te arawhiti|te puni kōkiri|te puni kokiri|whaikaha|oranga tamariki|regulator|"
                      r"productivity commission|infrastructure commission|te waihanga|financial markets authority|"
                      r"\bfma\b|commerce commission|invest nz|invest new zealand|crown infrastructure|"
                      r"crown irrigation|regional infrastructure fund)\b")),
    ("education", _W(r"\b(?:university|school|college|polytechnic|wānanga|wananga|kura|kōhanga|kohanga|institute of "
                      r"technology|te pūkenga|te pukenga|academy|students?|principals?|early childhood|kindergarten)\b")),
    ("health", _W(r"\b(?:hospital|health|medical|clinic|nurses|doctors|pharmacy|pharmaceutical|hospice|dental|"
                   r"cancer|diabetes|mental health|disability|surgeons|gp|primary care)\b")),
    ("industry body", _W(r"\b(?:association|federation|federated farmers|businessnz|business nz|business new zealand|"
                         r"chamber(?:s)? of commerce|dairynz|beef ?\+? ?lamb|hortnz|horticulture new zealand|"
                         r"retail nz|infrastructure nz|council of [a-z]+|institute of directors|employers|"
                         r"industry (?:council|group|body)|sector group|growers|forest owners|seafood new zealand|"
                         r"law society|bankers|insurance council|property council|master builders|"
                         r"canterbury employers|eca|nz initiative|new zealand initiative|business canterbury|"
                         r"business central|business south|grocery council|food and grocery|meat industry|"
                         r"winegrowers|nz winegrowers|federation|council\b)")),
    ("community", _W(r"\b(?:trust|foundation|charit(?:y|able)|society|incorporated|inc|community|salvation army|"
                     r"red cross|st john|hato hone|city mission|habitat|volunteer|rotary|lions|scouts|ngo|"
                     r"advocacy|network|coalition|alliance|forest ?& ?bird|forest and bird|greenpeace|"
                     r"surf life saving|club)\b")),
    ("business", _W(r"\b(?:limited|ltd|plc|pty|group|holdings|company|corporation|corp|partners|consulting|"
                    r"capital|bank|asb|anz|bnz|westpac|kiwibank|fonterra|zespri|air new zealand|spark|"
                    r"one nz|vodafone|fletcher|infratil|contact energy|meridian|mercury|genesis|z energy|"
                    r"energy|airport|port|ports|construction|developers?|investments?|ventures|technologies|"
                    r"software|airlines?|insurance|kpmg|deloitte|pwc|ey|ernst ?& ?young|chapman tripp|"
                    r"russell mcveagh|bell gully|minter ellison|simpson grierson|buddle findlay|"
                    r"farms?|vineyards?|wines?|mining|minerals|oil|gas|resources|forestry|forest products|"
                    r"retail|supermarkets?|foodstuffs|woolworths|countdown|the warehouse|microsoft|google|meta|"
                    r"amazon|apple|sap|oracle|ibm|accenture|stryker|carnival|revolut)\b")),
)


def activity(meeting: str) -> tuple:
    """(activity, the subject: what follows the label, or the title itself where it has none)."""
    m = (meeting or "").strip()
    if not m:
        return "other", ""
    w = WITH.match(m)
    if w:
        return ("call" if re.match(r"^\s*call", m, re.I) else "meeting"), w.group(1).strip()
    lab = LABEL.match(m)
    if lab and len(lab.group(1).split()) <= 4:
        label, rest = lab.group(1).strip().lower(), lab.group(2).strip()
        if label in LABELS:
            return LABELS[label], rest
        for name, rx in LABEL_WORDS:
            if re.search(rx, label):
                return name, rest
    for name, rx in TITLE_WORDS:
        if re.search(rx, m, re.I):
            return name, m
    return "other", m


def sector(name: str, kind: str = "organisation") -> str:
    n = " ".join((name or "").split())
    for s, rx in SECTOR_RULES:
        if rx.search(n):
            return s
    return "other"


def _named(piece: str) -> bool:
    """A body's name: a body's word, initials, a legal ending; never a group, a role, a person or a portfolio."""
    p = piece.strip()
    if not p or A.is_group(p) or A.is_role(p) or A.is_person(p) or A.is_crown(p) or A.WITHHELD.search(p):
        return False
    return A._named_body(p)


def _same(a: str, b: str) -> bool:
    """One folded name the start of the other, both at least 3 letters ("wenitaforest" and "wenitaforestproducts")."""
    if len(a) < 3 or len(b) < 3:
        return False
    return a.startswith(b) or b.startswith(a)


#: a media engagement's own words, never a party ("MEDIA: Stand-up", "Media stand up", "Press conference")
NOT_A_PARTY = re.compile(r"^(?:media\s+)?(?:stand[- ]?ups?|press\s+conference|press\s+conf|doorstop|presser|"
                         r"post[- ]cab(?:inet)?(?:\s+press\s+conference)?|media|interview|pre[- ]?record|announcement|"
                         r"organisers?|organizers?|hosts?|staff|guests|invited guests|attendees|others|various|tbc|tba|"
                         r".*\bministerial\b.*)$", re.I)
#: a count, never a party, except as a media engagement's own (Three is a broadcaster)
NUMBER = re.compile(r"^(?:one|two|three|four|five|six|seven|eight|nine|ten|\d+)$", re.I)
#: a word that leads a name in a title and is no part of it ("with Glenn McConnell")
LEADING = re.compile(r"^(?:with|w/|and|&)\s+", re.I)


def house_of(members: list, ministers: list = ()) -> frozenset:
    """The House's own people, folded: each member's full name, given and family name, and family name alone; and each
    minister as the diaries name them ("Hon Chris Bishop"). A person among them is no outside party."""
    out = set()
    for display in list(members) + list(ministers):
        words = A.core(display or "").split()
        if not words:
            continue
        out.add(A.fold(" ".join(words)))
        out.add(A.fold(words[-1]))
        if len(words) > 2:
            out.add(A.fold(f"{words[0]} {words[-1]}"))
    return frozenset(x for x in out if len(x) >= 3)


def read(meeting: str, attendee_rows: list, house: frozenset = frozenset()) -> tuple:
    """(activity, subject, parties): parties [(name, folded, kind, sector, via, person)], `person` the attendee's
    name as printed where the party is a body met through a named person ("Lucy Waterreus, Clubs NZ Chief
    Executive" → Clubs NZ, with Lucy Waterreus), else "". `house` (house_of): the House's people, never a party; a
    person named by one word is never one either. Every party of a media engagement is media."""
    act, subject = activity(meeting)
    out, seen = [], set()

    def add(name, kind, via, person=""):
        name = LEADING.sub("", " ".join((name or "").split()).strip(" ,;:.-–—")).strip()
        f = A.fold(A.core(name))
        if not name or len(f) < 2 or f in seen or NOT_A_PARTY.match(name) or (act != "media" and NUMBER.match(name)):
            return
        if A.is_crown(name) or A.is_group(name) or A.is_role(name):
            return
        if f in house or (len(A.core(name).split()) == 1 and (kind == "person" or f in house)):
            if kind == "person" or f in house:
                return                           # the House's own, or a surname alone
        if A.TITLE.match(name) and re.match(r"^(?:the\s+)?(?:rt\.?\s+)?hon", name, re.I):
            return                               # "Hon …": a minister or a member
        s = "media" if act == "media" else sector(name, kind)
        if s == "government" or (s == "parliament" and kind != "person"):
            return                               # the Crown's and the House's own: not an outside party
        seen.add(f)
        out.append((name, f, kind, s, via, person))

    orgs = [A.fold(r["organisation"]) for r in attendee_rows if r.get("organisation") and not r.get("crown")]
    orgs += [r["folded"] for r in attendee_rows if r.get("kind") == "organisation"]
    if subject and act not in ("cabinet", "officials", "house", "travel"):
        pieces, why = A.split(subject)
        for p in (pieces if not why else [{"attendee": subject, "kind": A.kind_of(subject)}]):
            text = p["attendee"]
            org = A.organisation_of_part(text) if p["kind"] in ("role", "group") else None
            cand = org or text
            f = A.fold(A.core(cand))
            if act == "media" or _named(cand) or any(_same(f, o) for o in orgs):
                if p["kind"] == "person" and act != "media":
                    add(cand, "person", "meeting")
                else:
                    add(cand, "organisation", "meeting")
    for r in attendee_rows:
        if r.get("crown") or r.get("kind") in ("crown", "withheld"):
            continue
        if r.get("organisation"):
            add(r["organisation"], "organisation", "attendees",
                A.core(r["attendee"].split(",")[0].split("(")[0]) if r.get("kind") == "person" else "")
        elif r.get("kind") == "organisation":
            add(r["attendee"], "organisation", "attendees")
        elif r.get("kind") == "person" and not re.match(r"^(?:the\s+)?(?:rt\.?\s+)?hons?\b", r["attendee"].strip(), re.I):
            add(A.core(r["attendee"]), "person", "attendees")
    return act, subject, out


PARTY_COLUMNS = ("key", "entry", "position", "name", "folded", "kind", "sector", "via", "person", "document", "page",
                 "place", "read_from", "reader", "profile", "profile_version", "loaded_at")
MEETING_COLUMNS = ("entry", "activity", "subject", "parties", "document", "page", "place", "read_from", "reader",
                   "profile", "profile_version", "loaded_at")


def rows(entry: dict, attendee_rows: list, house: frozenset = frozenset()) -> tuple:
    """(the entry's meetings row, its party rows), as tuples in MEETING_COLUMNS' and PARTY_COLUMNS' order, cited to
    the entry's document. An entry whose title or attendees name an address (the flags) gives its activity only."""
    flagged = entry.get("meeting_names_address") or entry.get("attendees_names_address")
    act, subject, parties = read(entry.get("meeting") or "", [] if flagged else attendee_rows, house)
    if flagged:
        parties, subject = [], ""
    stamp = (entry["document"], entry.get("page") or 1)
    tail = (entry.get("read_from") or "text", READER, entry["profile"], entry["profile_version"], entry["loaded_at"])
    meeting = (entry["key"], act, subject[:300], len(parties)) + stamp + ("record: meeting and attendees",) + tail
    out = [(f"{entry['key']}/party/{i}", entry["key"], i, name, f, kind, s, via, person or None) + stamp
           + (f"record: {via}",) + tail for i, (name, f, kind, s, via, person) in enumerate(parties, 1)]
    return meeting, out
