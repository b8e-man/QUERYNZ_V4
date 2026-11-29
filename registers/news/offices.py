"""The offices pass: each political or public office an article gives a person, completed (a trial; Arthur, 27 November
2026, on the office-rule set: "All MPs should have a party, and either 'list' for non-local MPs, or a specified
electorate"; "spokesperson must always be accompanied by an organisation on behalf of which they speak"; "'caretaker'
is a modifier like 'interim'"; "ex-Labour minister Michael Wood ... used to be a minister and a member of the labour
party"; "ministers dont have to be associated with a political party ... it is a governmental position"; "local mps can
be independent").

    python -m registers.news.offices trial [--run o1] [--workers 4]   the office-rule-1 set's articles, into live/news-trial/offices-<run>
    python -m registers.news.offices review [--run o1]                that run as the review set news-offices-<run>
    python -m registers.news.offices claims --run o2 --as o3          that run one claim a card, as news-offices-o3

A pass of its own after the read, like the subjects pass: it is given the article, the read's people and the roles the
read bound, and names each office as data (office, portfolio, body, electorate, list, qualifier, party). The read's own
roles prompt (tuned over tranches 1 to 6) is not changed. The gate: the office's words and every printed field must be in
the text. Not in the live read: a trial for Arthur's review.
"""
from __future__ import annotations

import concurrent.futures as cf
import json
import re
import sys
import time
from pathlib import Path

OUT = Path("/home/user/querynzv4-work/live/news-trial")
REVIEW = Path("/home/user/querynzv4-work/live/review")
GATE = "registers.news.offices 1"
OFFICES = ("member of parliament", "minister", "associate minister", "prime minister", "deputy prime minister",
           "party leader", "party co-leader", "party deputy leader", "party president", "spokesperson", "whip", "speaker",
           "mayor", "deputy mayor", "councillor", "candidate", "other")
QUALIFIERS = ("current", "former", "acting", "caretaker", "interim", "incoming", "outgoing", "designate")

PROMPT = """You name the political and public offices one New Zealand news article gives each person, as data. You are given the article, its people (with ids) and the roles a first reading found. Use only what the article prints; never add what you know from outside it.

For each office a person holds or held in the article, give:
- "who": the person's id.
- "office": one of member of parliament, minister, associate minister, prime minister, deputy prime minister, party leader, party co-leader, party deputy leader, party president, spokesperson, whip, speaker, mayor, deputy mayor, councillor, candidate, other.
- "words": the words that give the office, copied character for character from the article ("Labour's finance spokesperson", "National MP for Hamilton West", "caretaker Health Minister").
- "portfolio": for a minister or spokesperson, the area as printed ("Health", "climate change", "finance"), else null.
- "body": who the office is of, as printed: for a party leader or co-leader the party ("Green Party"); for a spokesperson the party or organisation they speak for; for a mayor or councillor the council ("Nelson City Council", "Nelson"); for a minister the government only when printed; else null.
- "party": the party the article says the person belongs to, as printed ("Labour", "National", "Te Pāti Māori"), "independent" when it says so, else null. A party's name before an office ("Labour minister", "ex-Labour minister") is the person's party. A minister needs no party.
- "electorate": for a member of parliament, the electorate as printed ("Hamilton West", "Northland"), else null.
- "list": true when the article calls the member a list MP, false when it gives an electorate, null when it says neither. "Local MP" with no electorate named is list null and electorate null.
- "qualifier": current, former, acting, caretaker, interim, incoming, outgoing or designate. "ex-" and "former" are former; "caretaker" is caretaker (it is never part of the office); "relieving" is acting.

One entry per office: a person who is an MP and a minister has two. An office the article only implies is not given. A person with no office in the article has no entry.
Answer with ONE JSON object {"offices": [...]}."""

#: o2 (27 November 2026), from Arthur's judgments of o1 (12 of 18 right): "other" hides the office ("the office is Māori
#: caucus chair"; "role: chair or committee chair"; "whats wrong with former climate ambassador?"), so every office carries
#: its title as printed; a person the article names by surname alone has none ("Jones ... drop it"); an activity is no
#: office ("co-chaired negotiations ... doesnt denote a conclusive office or role"); an organisation with its abbreviation
#: printed is written "name (ABBREVIATION)" ("NZNO should be in parentheses")
PROMPT_O2 = PROMPT.replace(
    '- "words": the words that give the office',
    '- "title": the office as a noun phrase, the words printed, without the person, the party or the body: "Māori caucus chair", "chair", "climate ambassador", "kaiwhakahaere", "Health Minister", "list MP". Always given; for "other" it is the office.\n'
    '- "words": the words that give the office').replace(
    '- "body": who the office is of, as printed:',
    '- "body": who the office is of, as printed (an organisation whose abbreviation the article prints is "name (ABBREVIATION)": "Tōpūtanga Tapuhi Kaitiaki o Aotearoa (NZNO)"):').replace(
    'One entry per office:',
    'Only a position a person holds or held, never a thing they did: "co-chaired negotiations" or "led the delegation" is no office. A person the article names by a surname alone ("Jones") gets no entry.\n'
    'One entry per office:')
PROMPTS = {"o1": PROMPT, "o2": PROMPT_O2}

SN = {"type": ["string", "null"]}
SCHEMA = {"type": "object", "properties": {"offices": {"type": "array", "items": {"type": "object", "properties": {
    "who": {"type": "string"}, "office": {"type": "string", "enum": list(OFFICES)}, "title": SN, "words": {"type": "string"},
    "portfolio": SN, "body": SN, "party": SN, "electorate": SN, "list": {"type": ["boolean", "null"]},
    "qualifier": {"type": "string", "enum": list(QUALIFIERS)}},
    "required": ["who", "office", "title", "words", "portfolio", "body", "party", "electorate", "list", "qualifier"]}}},
    "required": ["offices"]}


def _fold(s: str) -> str:
    import unicodedata
    s = "".join(c for c in unicodedata.normalize("NFKD", s or "") if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def gate(offices: list, text: str, people: set) -> tuple[list, list]:
    """Kept: a known person, the words in the text, each printed field in the text ("independent" excepted)."""
    t = _fold(text)
    kept, dropped = [], []
    for o in offices:
        if not isinstance(o, dict):
            continue
        why = None
        if o.get("who") not in people:
            why = "not a person of the article"
        elif not o.get("words") or _fold(o["words"]) not in t:
            why = "words not in the text"
        else:
            for f in ("portfolio", "body", "party", "electorate"):
                v = o.get(f)
                if v and not (f == "party" and _fold(v) == "independent") and _fold(v) not in t:
                    why = f"{f} not in the text"
                    break
        (dropped if why else kept).append({**o, **({"rule": why} if why else {})})
    return kept, dropped


def user_text(text: str, people: dict, roles: list) -> str:
    ps = "\n".join(f"{k}: {v.get('name')}" for k, v in people.items())
    rs = "\n".join(f"{r.get('who')}: {r.get('role')}" + (f" (of {r.get('of')})" if r.get("of") else "") for r in roles)
    return f"PEOPLE:\n{ps or '(none)'}\n\nROLES FOUND:\n{rs or '(none)'}\n\nARTICLE:\n{text}"


def one(text: str, got: dict, url: str, model: str, lane: str = "news-trial", prompt: str = None) -> dict:
    from registers.news.gold import trial as T
    t0 = time.monotonic()
    ents = got.get("entities") if isinstance(got.get("entities"), dict) else {}
    people = {k: v for k, v in ents.items() if isinstance(v, dict) and v.get("kind") == "person"}
    roles = [r for r in got.get("roles") or [] if isinstance(r, dict) and r.get("who") in people]
    out, raw = T._call(url, model, prompt or PROMPT, user_text(text, people, roles), SCHEMA, "offices", lane)
    kept, dropped = gate((T._parse(raw) or {}).get("offices") or [], text, set(people))
    return {"offices": kept, "dropped": dropped, "people": {k: v.get("name") for k, v in people.items()},
            "gate": GATE, "model": model, "seconds": round(time.monotonic() - t0, 1)}


def _articles() -> list[dict]:
    """The office-rule-1 set's articles: each with its text and its stored reading."""
    from support import db
    from support import reader as rd
    src = REVIEW / "office-rule-1.json"
    d = json.loads((src if src.exists() else REVIEW / "done" / "office-rule-1.json").read_text())
    keys = list(dict.fromkeys(q["article"] for q in d["questions"]))
    out = []
    with db.connect(db.READ_KEY, "querynz_v4") as c:
        for k in keys:
            r = c.execute("SELECT r.reading_key, r.title, t.text FROM pub.news_read r JOIN pub.news_read_text t USING (url_key) "
                          "WHERE r.url_key = %s", (k,)).fetchone()
            if r:
                out.append({"id": re.sub(r"[^a-z0-9]+", "-", k.lower())[:60], "url_key": k, "title": r[1], "text": r[2],
                            "got": json.loads(rd.Store().get(r[0]).text or "{}")})
    return out


def trial(run: str, url: str, model: str, workers: int, prompt: str = "o1") -> Path:
    out = OUT / f"offices-{run}"
    out.mkdir(parents=True, exist_ok=True)

    def go(a):
        p = out / f"{a['id']}.json"
        if p.exists():
            return a["id"], "kept"
        try:
            got = one(a["text"], a["got"], url, model, prompt=PROMPTS[prompt])
        except Exception as e:
            return a["id"], f"failed: {type(e).__name__}: {str(e)[:200]}"
        p.write_text(json.dumps({**got, "id": a["id"], "url_key": a["url_key"], "title": a["title"], "text": a["text"]},
                                ensure_ascii=False, indent=1))
        return a["id"], f"{len(got['offices'])} kept, {len(got['dropped'])} dropped, {got['seconds']} s"
    with cf.ThreadPoolExecutor(workers) as ex:
        for aid, how in ex.map(go, _articles()):
            print(aid, how, flush=True)
    return out


def describe(o: dict, people: dict) -> str:
    bits = [o["qualifier"] if o["qualifier"] != "current" else "", o["office"]]
    if o.get("title") and o["title"].lower() != o["office"]:
        bits.append(f"({o['title']})")
    if o.get("portfolio"):
        bits.append(f"· portfolio {o['portfolio']}")
    if o.get("body"):
        bits.append(f"· of {o['body']}")
    if o.get("party"):
        bits.append(f"· party {o['party']}")
    if o.get("electorate"):
        bits.append(f"· electorate {o['electorate']}")
    if o.get("list") is True:
        bits.append("· list")
    return f"{people.get(o['who'], o['who'])}: " + " ".join(b for b in bits if b)


_FOLD = str.maketrans({"’": "'", "‘": "'", "“": '"', "”": '"', "–": "-", "—": "-", " ": " "})


def _folded(s: str) -> tuple:
    """`s` lowercased, curly quotes and dashes made plain and each run of space one space, with the place in `s` of
    each folded character, so a match in the folded text maps back to the article's own characters."""
    import unicodedata
    out, at, space = [], [], False
    for i, ch in enumerate(s):
        ch = (unicodedata.normalize("NFKD", ch.translate(_FOLD))[:1] or ch).lower()     # "ā" is "a", one for one
        if ch.isspace():
            if space:
                continue
            ch, space = " ", True
        else:
            space = False
        out.append(ch)
        at.append(i)
    return "".join(out), at


def _find(s: str, words: str):
    """(start, end) of `words` in `s`, matched folded (case, curly quotes, spacing), or None."""
    f, at = _folded(s)
    w = _folded(words.strip())[0]
    i = f.find(w) if w else -1
    if i < 0:
        return None
    return at[i], at[i + len(w) - 1] + 1


def context_runs(text: str, offices: list, people: dict = None, title: str = None) -> list:
    """The article's own sentences that hold each office's words, the words marked, in the article's order: the sample
    the review page shows (Arthur, 27 November 2026: "the sample text rarely contains the relevant context"). Words found
    only in the headline show the headline; an office whose holder the sentence does not name brings the nearest
    sentence that does (`people`: the reading's {entity id: name}); words found nowhere are said so, never left out
    (Arthur, 29 November 2026: "regenerate the sample texts where it does not contain the information required")."""
    if text.startswith("HEADLINE:"):            # a trial's text: the headline and byline, a blank line, the article
        head, _, body = text.partition("\n\n")
        title = head.split("\n")[0].removeprefix("HEADLINE: ").strip()
    else:                                       # the read's text is the article alone; its headline comes apart
        body, title = text, (title or "").strip()
    spans = [(m.start(), m.end()) for m in re.finditer(r"[^.!?\n]+[.!?]?", body)]
    picked, in_title, nowhere = {}, [], []

    def sentence(i):
        return next(((a, b) for a, b in spans if a <= i < b), None)

    for o in offices:
        w = (o.get("words") or "").strip()
        if not w:
            continue
        got = _find(body, w)
        if got is None:
            t = _find(title, w)
            (in_title.append(t) if t else nowhere.append(w))
            continue
        span = sentence(got[0])
        if span is None:
            continue
        picked.setdefault(span, []).append(got)
        who = (people or {}).get(o.get("who")) if isinstance(o.get("who"), str) else None
        if who and _find(body[span[0]:span[1]], who) is None and _find(body[span[0]:span[1]], who.split()[-1]) is None:
            naming = [(a, b) for a, b in spans if _find(body[a:b], who.split()[-1])]
            if naming:
                a, b = min(naming, key=lambda ab: abs(ab[0] - got[0]))
                n = _find(body[a:b], who) or _find(body[a:b], who.split()[-1])
                picked.setdefault((a, b), []).append((a + n[0], a + n[1]))
    runs = []
    if in_title:
        pos = 0
        runs.append({"text": "Headline: "})
        for i, j in sorted(set(in_title)):
            if i < pos:
                continue
            runs += [{"text": title[pos:i]}, {"text": title[i:j], "mark": "role"}]
            pos = j
        runs.append({"text": title[pos:] + "\n"})
    for (a, b), marks in sorted(picked.items()):
        pos = a
        for i, j in sorted(set(marks)):
            if i < pos:
                continue
            runs += [{"text": body[pos:i]}, {"text": body[i:j], "mark": "role"}]
            pos = j
        runs += [{"text": body[pos:b].rstrip() + "\n"}]
    for w in nowhere:
        runs.append({"text": f"(not in the text: “{w}”)\n"})
    return [r for r in runs if r["text"]] or [{"text": "(no office in the text)"}]


#: o3 (Arthur, 30 November 2026, on o2: "I am only looking for the wrong ones. often there are too many to review in a
#: single review card ... we need to reduce the number in a review card and also try harder to ensure that the evidence
#: for the claim of office in in the sample text displayed"): one claim a card, asked only whether it is wrong, and the
#: claim in the fields of its office (on o2: "\"Minister\": portfolio, party, time frame"; "we have a new modifier:
#: associate"; "\"minister (Trade Minister)\" just minister. that is the office")
MODIFIERS = ("associate", "acting", "caretaker", "interim")
FIELDS = {"minister": ("modifier", "portfolio", "party", "when"),
          "prime minister": ("modifier", "party", "when"), "deputy prime minister": ("modifier", "party", "when"),
          "party leader": ("party", "when"), "party co-leader": ("party", "when"), "party deputy leader": ("party", "when"),
          "party president": ("party", "when"),
          "member of parliament": ("party", "electorate", "list", "when"), "candidate": ("party", "electorate", "when"),
          "spokesperson": ("portfolio", "for", "party", "when"), "whip": ("party", "when"), "speaker": ("party", "when"),
          "mayor": ("council", "when"), "deputy mayor": ("council", "when"), "councillor": ("council", "when"),
          "other": ("title", "of", "party", "when")}
_PLAIN = {"of", "for", "the", "and", "minister", "mp", "member", "parliament", "leader", "co", "deputy", "spokesperson",
          "mayor", "councillor", "prime", "party", "list", "ex", "s", "new", "zealand"}


def shape(o: dict) -> dict:
    """A claim in its office's fields: "associate minister" is the office minister with the modifier associate, the
    qualifier split into a modifier (acting, caretaker, interim) and a time (current, former, incoming, outgoing,
    designate), a portfolio the title alone carries ("sport minister") taken from it, and the title kept only where it
    says more than the office and its fields."""
    office, q = o.get("office") or "other", o.get("qualifier") or "current"
    mod = "associate" if office == "associate minister" else None
    office = "minister" if office == "associate minister" else office
    if q in MODIFIERS:
        mod = ", ".join(x for x in (mod, q) if x)
    when = q if q not in MODIFIERS else "current"
    port, body, title = o.get("portfolio"), o.get("body"), (o.get("title") or "").strip()
    known = set(_fold(" ".join(str(v) for v in (office, mod, port, body, o.get("party"), o.get("electorate"), q) if v)).split())
    rest = [w for w in _fold(title).split() if w not in _PLAIN and w not in known and w not in MODIFIERS]
    if not port and office in ("minister", "spokesperson") and rest:
        port, rest = " ".join(w for w in title.split() if _fold(w) in rest), []
    out = {"office": office, "modifier": mod, "portfolio": port, "party": o.get("party"),
           "electorate": o.get("electorate"), "list": o.get("list"), "when": when,
           "for": body, "council": body, "of": body, "title": title if (rest or office == "other") else None}
    keep = FIELDS.get(office, FIELDS["other"])
    return {"office": office, **({"title": out["title"]} if out["title"] and "title" not in keep else {}),
            **{f: out[f] for f in keep}}


def claim_lines(o: dict, who: str) -> list:
    """The claim as the card's runs: the holder, the office, then each of its fields, a field the article did not
    give shown as not given."""
    s = shape(o)
    runs = [{"text": who, "mark": "who"}, {"text": " · "}, {"text": s["office"], "mark": "role"}, {"text": "\n"}]
    for f, v in s.items():
        if f == "office":
            continue
        if f == "when":
            v = v + ("; start and end dates not read" if v == "former" else "")
        elif f == "list":
            f, v = "seat", {True: "list MP", False: "electorate MP"}.get(v)
        runs += [{"text": f"  {f}: "}, {"text": v, "mark": "org"} if v else {"text": "not given"}, {"text": "\n"}]
    return runs + [{"text": "  from the words: "}, {"text": o.get("words") or "", "mark": "role"}, {"text": "\n"}]


_ABBR = {"mr", "mrs", "ms", "dr", "st", "hon", "rt", "prof", "sr", "jr", "no", "gen", "lt", "col", "capt", "sgt", "inc",
         "ltd", "co", "vs", "eg", "ie", "mt", "ft", "sen", "rev", "gov", "corp", "dept", "est", "approx", "jan", "feb",
         "aug", "sept", "oct", "nov", "dec"}


def sentences(body: str) -> list:
    """(start, end) of each sentence: a break at a newline, or at . ! ? (and a closing quote) before a space and a
    capital, a quote or a digit, never after an abbreviation ("Dr.", "Hon.") or an initial ("J. Smith")."""
    out, a = [], 0
    for m in re.finditer(r"\n+|[.!?]+[\"'”’)\]]*(?=\s+[\"'“‘(\[]*[A-Z0-9ĀĒĪŌŪ]|[“‘][A-ZĀĒĪŌŪ])", body):
        if m.group(0)[0] != "\n":
            w = re.search(r"(\w+)$", body[a:m.start()])
            if w and (w.group(1).lower() in _ABBR or (len(w.group(1)) == 1 and w.group(1).isupper())):
                continue
        b = m.end() if m.group(0)[0] != "\n" else m.start()
        if body[a:b].strip():
            out.append((a + len(body[a:b]) - len(body[a:b].lstrip()), b))
        a = m.end()
    if body[a:].strip():
        out.append((a + len(body[a:]) - len(body[a:].lstrip()), len(body.rstrip())))
    return out


def _all(s: str, words: str, whole: bool = False) -> list:
    """Every (start, end) of `words` in `s`, matched folded; `whole`: at word edges only (a name)."""
    f, at = _folded(s)
    w = _folded((words or "").strip())[0]
    if not w:
        return []
    rx = (r"(?<![a-z0-9])" + re.escape(w) + r"(?![a-z0-9])") if whole else re.escape(w)
    return [(at[m.start()], at[m.end() - 1] + 1) for m in re.finditer(rx, f)]


def _names(who: str) -> list:
    """The holder's full name, then the surname (a hyphened or Māori surname whole), longest first."""
    parts = [p for p in re.split(r"\s+", (who or "").strip()) if p]
    return list(dict.fromkeys([" ".join(parts)] + ([parts[-1]] if len(parts) > 1 and len(parts[-1]) > 2 else [])))


def _aliases(o: dict) -> list:
    """Other ways the article may print the office, for a sentence that names the holder but not the claim's words:
    the title, and for a minister or spokesperson the portfolio either side of the office ("finance minister",
    "Minister of Finance")."""
    s, out = shape(o), [o.get("words"), o.get("title")]
    port, off = s.get("portfolio"), s["office"]
    if port and off in ("minister", "spokesperson"):
        out += [f"{port} {off}", f"{off} of {port}", f"{off} for {port}", f"{port} portfolio"]
    out += {"member of parliament": ["MP", "member of parliament"], "prime minister": ["prime minister", "PM"],
            "deputy prime minister": ["deputy prime minister"], "party co-leader": ["co-leader"],
            "party leader": ["leader"], "mayor": ["mayor"], "candidate": ["candidate", "standing"]}.get(off, [])
    return [a for a in dict.fromkeys(x.strip() for x in out if x and x.strip())]


def evidence(text: str, o: dict, who: str, title: str = None) -> dict:
    """The sentences of the article that support one claim: the office (its words, or a way the article prints it)
    with the holder named in the same sentence, else in the sentence before or after (a pronoun or a title alone:
    "The minister said"), each printed field beside them if a sentence naming the holder holds it. `how` says which:
    "same sentence", "headline", "next sentence", "none" (no sentence names the holder with the office: said plainly
    on the card, kept, for that is itself a sign the claim is wrong). Returns {"how", "runs", "missing"}."""
    if text.startswith("HEADLINE:"):
        head, _, body = text.partition("\n\n")
        title = head.split("\n")[0].removeprefix("HEADLINE: ").strip()
    else:
        body, title = text, (title or "").strip()
    spans = sentences(body)
    names = _names(who)
    words = (o.get("words") or "").strip()

    def named(s):                                 # (start, end) of the holder's name in body[s], or None
        for n in names:
            got = _all(body[s[0]:s[1]], n, whole=True)
            if got:
                return s[0] + got[0][0], s[0] + got[0][1]
        return None

    def office_in(s, forms):
        for f in forms:
            got = _all(body[s[0]:s[1]], f, whole=True) or (_all(body[s[0]:s[1]], f) if f == words else [])
            if got:
                return s[0] + got[0][0], s[0] + got[0][1]
        return None
    how, picked, marks = "none", [], []
    # the claim's own words first, at every place they stand, then the other forms of the office
    for forms in ([words], [a for a in _aliases(o) if a != words]):
        if how != "none" or not forms:
            break
        hits = [(i, office_in(s, forms)) for i, s in enumerate(spans)]
        hits = [(i, h) for i, h in hits if h]
        for i, h in hits:
            n = named(spans[i])
            if n:
                how, picked, marks = "same sentence", [i], [(h, "role"), (n, "who")]
                break
        if how == "none" and forms == [words]:
            for i, h in hits:
                for j in (i - 1, i + 1):
                    n = named(spans[j]) if 0 <= j < len(spans) else None
                    if n:
                        how, picked, marks = "next sentence", sorted([i, j]), [(h, "role"), (n, "who")]
                        break
                if how != "none":
                    break
    head_marks = []
    if how == "none" and title:
        h = next((x for f in [words] + _aliases(o) for x in _all(title, f, whole=f != words)[:1]), None)
        n = next((x for nm in names for x in _all(title, nm, whole=True)[:1]), None)
        if h and (n or (spans and named(spans[0]))):
            how = "headline"
            head_marks = [(h, "role")] + ([(n, "who")] if n else [])
            if not n:
                picked, marks = [0], [(named(spans[0]), "who")]
    if how == "none":                             # the claim's words where they stand, and the holder nowhere beside them
        hits = [i for i, s in enumerate(spans) if office_in(s, [words])]
        if hits:
            picked, marks = [hits[0]], [(office_in(spans[hits[0]], [words]), "role")]
    # each printed field: in the sentences shown, else in a sentence that names the holder (the nearest)
    missing = []
    for f in ("portfolio", "body", "party", "electorate"):
        v = o.get(f)
        if not v or (f == "party" and _fold(v) == "independent") or (f == "body" and v == o.get("party")):
            continue
        ab = re.match(r"^(.+?)\s*\(([^)]+)\)$", v)         # "name (ABBREVIATION)": either stands for it
        forms = [v] + ([ab.group(1), ab.group(2)] if ab else [])
        at = lambda i: next((x for fm in forms for x in _all(body[spans[i][0]:spans[i][1]], fm, whole=True)[:1]), None)
        mark = lambda i: [((spans[i][0] + at(i)[0], spans[i][0] + at(i)[1]), "org")] if at(i) else []
        if any(at(i) for i in picked) or (head_marks and any(_all(title, fm, whole=True) for fm in forms)):
            for i in picked:
                marks += mark(i)
            continue
        dist = lambda k: min(abs(k - p) for p in picked) if picked else k
        near = [i for i, s in enumerate(spans) if named(s) and at(i)]
        close = [i for i, s in enumerate(spans) if at(i) and dist(i) <= 3]
        if (near or close) and how != "none":
            i = min(near, key=dist) if near else min(close, key=dist)
            picked = sorted(set(picked) | {i})
            marks += ([(named(spans[i]), "who")] if near else []) + mark(i)
            if not near:
                missing.append(f"{f} “{v}”")
        else:
            missing.append(f"{f} “{v}”")
    if how == "none" and picked:                  # the nearest sentence that names the holder, if close, to judge by
        close = [i for i, s in enumerate(spans) if named(s) and abs(i - picked[0]) <= 3]
        if close:
            i = min(close, key=lambda k: abs(k - picked[0]))
            picked = sorted(set(picked) | {i})
            marks.append((named(spans[i]), "who"))
    runs = []
    if how == "none":
        runs.append({"text": f"No sentence in the article supports this: none names {who} with “{words}”.\n"})
    if head_marks:
        pos = 0
        runs.append({"text": "Headline: "})
        for (i, j), m in sorted(head_marks):
            if i >= pos:
                runs += [{"text": title[pos:i]}, {"text": title[i:j], "mark": m}]
                pos = j
        runs.append({"text": title[pos:] + "\n"})
    for k, i in enumerate(picked):
        a, b = spans[i]
        if k and i != picked[k - 1] + 1:
            runs.append({"text": "…\n"})
        pos = a
        for (x, y), m in sorted({mk for mk in marks if mk[0] and a <= mk[0][0] < b}):
            if x >= pos:
                runs += [{"text": body[pos:x]}, {"text": body[x:y], "mark": m}]
                pos = y
        runs.append({"text": body[pos:b] + "\n"})
    for f in missing:
        runs.append({"text": f"(the {f} is not in a sentence that names {who})\n"})
    return {"how": how, "runs": [r for r in runs if r["text"]], "missing": missing}


def claim_id(article: str, o: dict, who: str) -> str:
    """A card's id: the article and the claim (holder by name, not the reading's entity id), so an answer stays with
    its claim across rebuilds and a changed claim is a new card."""
    import hashlib
    key = json.dumps([article, who, {k: o.get(k) for k in ("office", "title", "words", "portfolio", "body", "party",
                                                            "electorate", "list", "qualifier")}], ensure_ascii=False, sort_keys=True)
    return "c-" + hashlib.sha256(key.encode()).hexdigest()[:12]


def review_claims(run: str, name: str) -> Path:
    """The run as a set of one claim a card (o3 on): the claim in its office's fields, the sentences that support it,
    and one question, is it wrong."""
    arts, qs = {}, []
    for p in sorted((OUT / f"offices-{run}").glob("*.json")):
        r = json.loads(p.read_text())
        arts[r["id"]] = {"title": r["title"], "site": "", "date": "", "body": r["text"], "tags": []}
        for o in r["offices"]:
            who = r["people"].get(o["who"], o["who"])
            ev = evidence(r["text"], o, who, r.get("title"))
            ask = claim_lines(o, who)
            if ev["how"] == "none":
                ask.append({"text": "No sentence in the article supports this.\n"})
            ask.append({"text": "Is any part of this claim wrong?"})
            qs.append({"id": claim_id(r["id"], o, who), "kind": "office", "label": "Office claims", "article": r["id"],
                       "ask": ask, "context": ev["runs"], "evidence": ev["how"], "claim": {**o, "who": who},
                       "choices": [{"key": "right", "label": "Not wrong"},
                                   {"key": "wrong", "label": "Wrong (note which part)"},
                                   {"key": "unsure", "label": "Can't tell from the article"}],
                       "sides": {"model": "right"}})
    p = REVIEW / f"{name}.json"
    p.write_text(json.dumps({"set": name, "title": f"News offices, trial {run}, one claim a card",
                             "about": "Each card is one office the trial reader claimed for one person, in the fields of "
                                      "its office, with the article's sentences that support it. Only whether it is "
                                      "wrong is asked.",
                             "made_by": "registers.news.offices", "run": run, "skipped": {},
                             "articles": arts, "questions": qs}, ensure_ascii=False, indent=1))
    return p


def review(run: str) -> Path:
    arts, qs = {}, []
    for p in sorted((OUT / f"offices-{run}").glob("*.json")):
        r = json.loads(p.read_text())
        arts[r["id"]] = {"title": r["title"], "site": "", "date": "", "body": r["text"], "tags": []}
        ask = [{"text": "Offices named:\n"}]
        for o in r["offices"]:
            ask += [{"text": "• "}, {"text": describe(o, r["people"]), "mark": "who"}, {"text": "  from: "},
                    {"text": o["words"], "mark": "role"}, {"text": "\n"}]
        if not r["offices"]:
            ask.append({"text": "(none)\n"})
        if r["dropped"]:
            ask.append({"text": "Dropped by the gate: " + "; ".join(f"{o.get('words')} ({o['rule']})" for o in r["dropped"]) + "\n"})
        ask.append({"text": "Are these the offices, complete and right?"})
        qs.append({"id": r["id"][:40], "kind": "offices", "label": "Offices", "article": r["id"], "ask": ask,
                   "context": context_runs(r["text"], r["offices"] + r["dropped"], r.get("people"), r.get("title")),
                   "choices": [{"key": "yes", "label": "Yes: right and complete"},
                               {"key": "wrong", "label": "One or more is wrong (note which)"},
                               {"key": "missing", "label": "One or more is missing (note what)"},
                               {"key": "both", "label": "Some wrong and some missing (note)"}],
                   "sides": {"model": "yes"}})
    name = f"news-offices-{run}"
    p = REVIEW / f"{name}.json"
    p.write_text(json.dumps({"set": name, "title": f"News offices, trial {run}",
                             "about": "A pass after the read that completes each political or public office: party, "
                                      "electorate or list, portfolio, who a spokesperson speaks for, and the qualifier "
                                      "(former, caretaker, acting). The twenty office-rule articles.",
                             "made_by": "registers.news.offices", "run": run, "skipped": {},
                             "articles": arts, "questions": qs}, ensure_ascii=False, indent=1))
    return p


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    def opt(k, d):
        return argv[argv.index(k) + 1] if k in argv else d
    from registers.news.gold import trial as T
    run = opt("--run", "o1")
    if argv[:1] == ["trial"]:
        print(trial(run, opt("--url", T.URL), opt("--model", T.MODEL), int(opt("--workers", "4")), opt("--prompt", "o1")))
    elif argv[:1] == ["review"]:
        print(review(run))
    elif argv[:1] == ["claims"]:
        print(review_claims(run, f"news-offices-{opt('--as', run)}"))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
