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
  - and, for a meeting, visit, event, speech or call, a piece whose folded core (a trailing Site, Plant, Office,
    Factory, HQ or Headquarters dropped) is the folded name, legal ending off, of exactly one current organisation of
    the registers (`registry_of`: pub.companies registered and not removed, the public sector's left out, and
    pub.charities registered): "VISIT: DB Breweries Site" → DB Breweries, its record carried as `register_ref`
    ("companies:<key>" or "charities:<key>"); never a piece of only generic, portfolio, place or group words;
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

#: 3 (5 December 2026, Arthur: "save it for overnight work"): a title's piece that is exactly one current register
#: organisation's name is a party, its record carried as `register_ref`
READER = "registers.ministers_diaries.parties 3"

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


#: the engagements whose title may name a register organisation (never cabinet, officials, the House, travel)
REGISTER_ACTS = ("meeting", "visit", "event", "speech", "call")
#: a trailing word that names a place of the body, not the body ("DB Breweries Site")
SITE = re.compile(r"\s+(?:site|plant|office|factory|hq|headquarters)\s*$", re.I)
#: words that alone are never a register organisation's name, however a company is named
_PLAIN = A.GENERIC | A.PORTFOLIO | A.PLACES | A.GROUP_WORDS | A.ROLE_WORDS | A.CROWN_GROUP | A.GROUP_LEAD | frozenset(
    "council board group trust society association foundation company limited ltd the of and for".split())


def _pieces(act: str, subject: str) -> list:
    """The title's pieces, as attendees.split gives them (the whole subject where it cannot split), each with `soft`:
    true where an "and", "&" or "+" borders it, which may sit inside a body's name ("Home and Community Health
    Association" is no "Home")."""
    if not subject or act in ("cabinet", "officials", "house", "travel"):
        return []
    pieces, why = A.split(subject)
    if why:
        return [{"attendee": subject, "kind": A.kind_of(subject), "soft": False}]
    soft = [bool(re.search(r"(?:^|\s)(?:and|&|\+)\s*$", p.get("sep_before") or "", re.I)) for p in pieces]
    return [{**p, "soft": soft[i] or (i + 1 < len(pieces) and soft[i + 1])} for i, p in enumerate(pieces)]


def register_core(piece: str) -> str:
    """A piece's folded core for the register lookup, a trailing place word dropped; "" where it may name none: the
    Crown's, a group, a role, a person, a piece of only generic, portfolio, place or group words, or a core of under
    four letters (initials are a namesake's as often as not: "SWA" is no "S W A Limited")."""
    p = SITE.sub("", " ".join((piece or "").split()).strip(" ,;:.-–—")).strip()
    p = LEADING.sub("", p).strip()
    if not p or A.is_crown(p) or A.is_group(p) or A.is_role(p) or A.is_person(p) or A.WITHHELD.search(p):
        return ""
    if NOT_A_PARTY.match(p) or NUMBER.match(p):
        return ""
    words = [w for w in re.split(r"[^a-z0-9āēīōū]+", p.lower()) if w]
    if not words or all(w in _PLAIN for w in words):
        return ""
    f = A.fold(A.core(p))
    return f if len(f) >= 4 else ""


def _lookups(act: str, subject: str):
    """(piece, its register_core) for each piece of a title the registers may name."""
    if act not in REGISTER_ACTS:
        return
    for p in _pieces(act, subject):
        if p["kind"] != "person" and not p["soft"]:
            org = A.organisation_of_part(p["attendee"]) if p["kind"] in ("role", "group") else None
            core = register_core(org or p["attendee"])
            if core:
                yield p, core


def title_cores(meeting: str) -> set:
    """Every register_core a title could look up: what the load reads the registers' names for, in one pass."""
    return {core for _, core in _lookups(*activity(meeting))}


def common_words(texts) -> frozenset:
    """Words the titles print in lower case at least twice ("home", "city", "data", "law"): a one-word title piece
    that is one of these is a common word, never a register organisation's name, however a company is called."""
    n = {}
    for t in texts:
        for w in re.findall(r"(?<![\w’'])[a-zāēīōū]{3,}(?![\w’'])", t or ""):
            n[w] = n.get(w, 0) + 1
    return frozenset(A.fold(w) for w, k in n.items() if k >= 2)


#: a Crown body's name the public sector register does not hold, whose namesake company a title never means
CROWN_NAMES = frozenset({"tepukenga"})
#: where a public sector body's name gives its short name first ("Te Pūkenga – New Zealand Institute of …")
HEAD = re.compile(r"\s+[–—-]\s+|\s*[–—]\s*|,\s+")


def registry_of(rows, common: frozenset = frozenset(), places: frozenset = frozenset()) -> dict:
    """folded name → (name, ref, sector) for a folded name exactly one organisation has, from rows (register, key,
    nzbn, name): register 'companies' (pub.companies, ref "companies:<key>") or 'charities' (pub.charities); a row of
    register 'public_sector' (the Crown's) is a name no party's record may have, by its whole name or its short name
    (HEAD). One organisation is one NZBN where it has one (an incorporated charity in both registers), else one key;
    its ref is the companies record where both hold it. Never a name that folds to a common word (common_words) or a
    place's name (`places`, folded: LINZ's gazetteer), nor the Crown's (attendees.is_crown, CROWN_NAMES)."""
    rows = list(rows)
    crown = set(CROWN_NAMES)
    for register, key, nzbn, name in rows:
        if register == "public_sector":
            crown |= {A.fold(name or ""), A.fold(HEAD.split(name or "")[0])}
    by = {}
    for register, key, nzbn, name in rows:
        f = A.fold(name or "")
        if (register == "public_sector" or len(f) < 4 or f in common or f in places or f in crown
                or A.is_crown(name or "")):
            continue
        by.setdefault(f, {}).setdefault(nzbn or f"{register}:{key}", []).append((register, key, name))
    out = {}
    for f, orgs in by.items():
        if len(orgs) != 1:
            continue
        register, key, name = sorted(next(iter(orgs.values())), key=lambda r: r[0] != "companies")[0]
        business = register == "companies" and not key.startswith(("charitable_trust_board/", "other_incorporated/"))
        out[f] = (name, f"{register}:{key}", "business" if business else "community")
    return out


def read(meeting: str, attendee_rows: list, house: frozenset = frozenset(), registry: dict = None) -> tuple:
    """(activity, subject, parties): parties [(name, folded, kind, sector, via, person, register_ref)], `person` the
    attendee's name as printed where the party is a body met through a named person ("Lucy Waterreus, Clubs NZ Chief
    Executive" → Clubs NZ, with Lucy Waterreus), else ""; `register_ref` the register record a title's piece is
    (registry_of), else None. `house` (house_of): the House's people, never a party; a person named by one word is
    never one either. Every party of a media engagement is media."""
    act, subject = activity(meeting)
    out, seen = [], set()

    def add(name, kind, via, person="", ref=None, ref_sector=None):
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
        if s == "other" and ref_sector:
            s = ref_sector                       # a body the words cannot place, placed by its register
        seen.add(f)
        out.append((name, f, kind, s, via, person, ref))

    orgs = [A.fold(r["organisation"]) for r in attendee_rows if r.get("organisation") and not r.get("crown")]
    orgs += [r["folded"] for r in attendee_rows if r.get("kind") == "organisation"]
    for p in _pieces(act, subject):
        text = p["attendee"]
        org = A.organisation_of_part(text) if p["kind"] in ("role", "group") else None
        cand = org or text
        f = A.fold(A.core(cand))
        hit = None
        if registry and act in REGISTER_ACTS and p["kind"] != "person" and not p["soft"]:
            core = register_core(cand)
            hit = registry.get(core) if core else None
        if hit:
            add(SITE.sub("", cand.strip()).strip(), "organisation", "meeting", ref=hit[1], ref_sector=hit[2])
        elif act == "media" or _named(cand) or any(_same(f, o) for o in orgs):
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


PARTY_COLUMNS = ("key", "entry", "position", "name", "folded", "kind", "sector", "via", "person", "register_ref",
                 "document", "page", "place", "read_from", "reader", "profile", "profile_version", "loaded_at")
MEETING_COLUMNS = ("entry", "activity", "subject", "parties", "document", "page", "place", "read_from", "reader",
                   "profile", "profile_version", "loaded_at")


def rows(entry: dict, attendee_rows: list, house: frozenset = frozenset(), registry: dict = None) -> tuple:
    """(the entry's meetings row, its party rows), as tuples in MEETING_COLUMNS' and PARTY_COLUMNS' order, cited to
    the entry's document. An entry whose title or attendees name an address (the flags) gives its activity only."""
    flagged = entry.get("meeting_names_address") or entry.get("attendees_names_address")
    act, subject, parties = read(entry.get("meeting") or "", [] if flagged else attendee_rows, house, registry)
    if flagged:
        parties, subject = [], ""
    stamp = (entry["document"], entry.get("page") or 1)
    tail = (entry.get("read_from") or "text", READER, entry["profile"], entry["profile_version"], entry["loaded_at"])
    meeting = (entry["key"], act, subject[:300], len(parties)) + stamp + ("record: meeting and attendees",) + tail
    out = [(f"{entry['key']}/party/{i}", entry["key"], i, name, f, kind, s, via, person or None, ref) + stamp
           + (f"record: {via}" + (" and the register" if ref else ""),) + tail
           for i, (name, f, kind, s, via, person, ref) in enumerate(parties, 1)]
    return meeting, out
