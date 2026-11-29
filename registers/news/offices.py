"""The offices pass: each political or public office an article gives a person, completed (a trial; Arthur, 27 November
2026, on the office-rule set: "All MPs should have a party, and either 'list' for non-local MPs, or a specified
electorate"; "spokesperson must always be accompanied by an organisation on behalf of which they speak"; "'caretaker'
is a modifier like 'interim'"; "ex-Labour minister Michael Wood ... used to be a minister and a member of the labour
party"; "ministers dont have to be associated with a political party ... it is a governmental position"; "local mps can
be independent").

    python -m registers.news.offices trial [--run o1] [--workers 4]   the office-rule-1 set's articles, into live/news-trial/offices-<run>
    python -m registers.news.offices review [--run o1]                that run as the review set news-offices-<run>
    python -m registers.news.offices claims --run o2 --as o3          that run one claim a card, as news-offices-o3
    python -m registers.news.offices trial --run o4 --prompt o4 [--more keys.json]   with each office's time evidence
    python -m registers.news.offices observe --run o4                  its observations stored, its terms derived
    python -m registers.news.offices claims --run o4 --as o4 --carry news-offices-o3   cards, o3's answers carried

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
#: 2 (30 November 2026, o4): an office's start and end words must be in the text too, else the time is dropped and the
#: office kept
GATE = "registers.news.offices 2"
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
#: o4 (Arthur, 30 November 2026, on o2: "\"former\" indicates that this was in the past and is no longer, so the
#: timeframe field needs to be able to record and represent this along side other key information like start date but
#: in the absence of all required information, like true end date"; asked whether to read start and end dates: "yes.
#: but this is a field that may require updating over time as the information will mostly come in piecemeal"): the
#: article's own time evidence for each office, its words copied; the dates are worked out from the words by `resolve`,
#: never taken from the model
PROMPT_O4 = PROMPT_O2.replace(
    'One entry per office:',
    'For each office, the time the article itself gives for it, for this person, and nothing else:\n'
    '- "start": the words that say when the person took this office, copied character for character ("appointed in March 2023", "since 2017", "newly appointed", "elected in 2020", "between 2006 and 2010"), else null.\n'
    '- "start_date": that start only as precisely as the words give it: "2023-03", "2017", "2020-10-17"; a relative phrase ("last year", "in March") counted from the PUBLISHED date; null when the words give no date ("newly appointed").\n'
    '- "end": the words that say when the person left or will leave this office ("between 2006 and 2010", "resigned last year", "until 2020", "lost the seat in 2023"), else null. "former" or "ex-" alone is not an end: it is the qualifier.\n'
    '- "end_date": that end as precisely as the words give it, else null.\n'
    'A date the article gives for something else (an event, a vote, a speech) is not the office\'s start or end.\n'
    'One entry per office:')
PROMPTS = {"o1": PROMPT, "o2": PROMPT_O2, "o4": PROMPT_O4}

SN = {"type": ["string", "null"]}
SCHEMA = {"type": "object", "properties": {"offices": {"type": "array", "items": {"type": "object", "properties": {
    "who": {"type": "string"}, "office": {"type": "string", "enum": list(OFFICES)}, "title": SN, "words": {"type": "string"},
    "portfolio": SN, "body": SN, "party": SN, "electorate": SN, "list": {"type": ["boolean", "null"]},
    "qualifier": {"type": "string", "enum": list(QUALIFIERS)}},
    "required": ["who", "office", "title", "words", "portfolio", "body", "party", "electorate", "list", "qualifier"]}}},
    "required": ["offices"]}
TIME = ("start", "start_date", "end", "end_date")
_item = SCHEMA["properties"]["offices"]["items"]
SCHEMA_O4 = {**SCHEMA, "properties": {"offices": {"type": "array", "items": {
    **_item, "properties": {**_item["properties"], **{f: SN for f in TIME}}, "required": _item["required"] + list(TIME)}}}}
SCHEMAS = {"o4": SCHEMA_O4}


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


def gate_time(offices: list, text: str) -> list:
    """o4: an office's start or end whose words are not in the text loses that time (words and date both), with the
    rule beside it as `time_dropped`; the office itself is kept, for its own gate has passed it."""
    t = _fold(text)
    out = []
    for o in offices:
        o = dict(o)
        for side in ("start", "end"):
            w = o.get(side)
            if w and _fold(w) not in t:
                o.setdefault("time_dropped", []).append({side: w, f"{side}_date": o.get(f"{side}_date"),
                                                         "rule": f"{side} words not in the text"})
                o[side], o[f"{side}_date"] = None, None
        out.append(o)
    return out


def user_text(text: str, people: dict, roles: list, published: str = None) -> str:
    ps = "\n".join(f"{k}: {v.get('name')}" for k, v in people.items())
    rs = "\n".join(f"{r.get('who')}: {r.get('role')}" + (f" (of {r.get('of')})" if r.get("of") else "") for r in roles)
    pub = f"PUBLISHED: {published}\n\n" if published else ""
    return f"{pub}PEOPLE:\n{ps or '(none)'}\n\nROLES FOUND:\n{rs or '(none)'}\n\nARTICLE:\n{text}"


def one(text: str, got: dict, url: str, model: str, lane: str = "news-trial", prompt: str = None,
        schema: dict = None, published: str = None) -> dict:
    from registers.news.gold import trial as T
    t0 = time.monotonic()
    ents = got.get("entities") if isinstance(got.get("entities"), dict) else {}
    people = {k: v for k, v in ents.items() if isinstance(v, dict) and v.get("kind") == "person"}
    roles = [r for r in got.get("roles") or [] if isinstance(r, dict) and r.get("who") in people]
    out, raw = T._call(url, model, prompt or PROMPT, user_text(text, people, roles, published), schema or SCHEMA,
                       "offices", lane)
    kept, dropped = gate((T._parse(raw) or {}).get("offices") or [], text, set(people))
    if schema is SCHEMA_O4:
        kept = gate_time(kept, text)
    return {"offices": kept, "dropped": dropped, "people": {k: v.get("name") for k, v in people.items()},
            "gate": GATE, "model": out.get("model") or model, "seconds": round(time.monotonic() - t0, 1)}


def _article_id(k: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", k.lower())[:60]


def _articles(more: list = None) -> list[dict]:
    """The office-rule-1 set's articles, then `more` (url keys): each with its text, its publication date and its
    stored reading."""
    from support import db
    from support import reader as rd
    src = REVIEW / "office-rule-1.json"
    d = json.loads((src if src.exists() else REVIEW / "done" / "office-rule-1.json").read_text())
    keys = list(dict.fromkeys([q["article"] for q in d["questions"]] + list(more or [])))
    out = []
    with db.connect(db.READ_KEY, "querynz_v4") as c:
        for k in keys:
            r = c.execute("SELECT r.reading_key, r.title, t.text, r.published_at::date FROM pub.news_read r "
                          "JOIN pub.news_read_text t USING (url_key) WHERE r.url_key = %s", (k,)).fetchone()
            if r:
                out.append({"id": _article_id(k), "url_key": k, "title": r[1], "text": r[2],
                            "published": r[3].isoformat() if r[3] else None,
                            "got": json.loads(rd.Store().get(r[0]).text or "{}")})
    return out


def trial(run: str, url: str, model: str, workers: int, prompt: str = "o1", more: list = None) -> Path:
    out = OUT / f"offices-{run}"
    out.mkdir(parents=True, exist_ok=True)

    def go(a):
        p = out / f"{a['id']}.json"
        if p.exists():
            return a["id"], "kept"
        try:
            got = one(a["text"], a["got"], url, model, prompt=PROMPTS[prompt], schema=SCHEMAS.get(prompt),
                      published=a["published"] if prompt in SCHEMAS else None)
        except Exception as e:
            return a["id"], f"failed: {type(e).__name__}: {str(e)[:200]}"
        p.write_text(json.dumps({**got, "id": a["id"], "url_key": a["url_key"], "title": a["title"],
                                 "published": a["published"], "prompt": prompt, "text": a["text"]},
                                ensure_ascii=False, indent=1))
        return a["id"], f"{len(got['offices'])} kept, {len(got['dropped'])} dropped, {got['seconds']} s"
    with cf.ThreadPoolExecutor(workers) as ex:
        for aid, how in ex.map(go, _articles(more)):
            print(aid, how, flush=True)
    if prompt in SCHEMAS:
        print(observe(run))
    return out


# ── an office's time (o4; Arthur, 30 November 2026: "yes. but this is a field that may require updating over time as
# the information will mostly come in piecemeal"). Each article's time evidence for one office of one person is an
# observation, kept as read and never rewritten; the office's term is worked out from all of them by `term`. ──

MONTHS = {m: i + 1 for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august",
                                         "september", "october", "november", "december"))}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())}, sept=9)
_MON = r"(january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sept|sep|oct|nov|dec)(?![a-z])\.?"
_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10}
_TOKEN = re.compile(
    r"(?P<dmy>\b(?P<d1>[0-3]?\d)(?:st|nd|rd|th)? (?:of )?" + _MON.replace("(", "(?P<m1>", 1) + r",? (?P<y1>(?:19|20)\d\d)\b)"
    r"|(?P<mdy>\b" + _MON.replace("(", "(?P<m2>", 1) + r" (?P<d2>[0-3]?\d)(?:st|nd|rd|th)?,? (?P<y2>(?:19|20)\d\d)\b)"
    r"|(?P<my>\b" + _MON.replace("(", "(?P<m3>", 1) + r",? (?P<y3>(?:19|20)\d\d)\b)"
    r"|(?P<y>\b(?P<y4>(?:19|20)\d\d)\b(?:\s?[-–/]\s?(?P<y5>(?:19|20)?\d\d)\b)?)"
    r"|(?P<rel>\b(?:last|this|next|earlier this|later this) (?:year|month)\b)"
    r"|(?P<ago>\b(?P<n>\d+|one|two|three|four|five|six|seven|eight|nine|ten) years? ago\b)"
    r"|(?P<day>\b(?:yesterday|today)\b)"
    r"|(?P<inm>\b(?:in|since|until|from|by|last) " + _MON.replace("(", "(?P<m4>", 1) + r"(?! ?[0-3]?\d\b)(?!,? (?:19|20)\d\d))",
    re.I)


def _ymd(y: int, m: int = None, d: int = None) -> dict:
    if d:
        return {"date": f"{y:04d}-{m:02d}-{d:02d}", "precision": "day"}
    if m:
        return {"date": f"{y:04d}-{m:02d}", "precision": "month"}
    return {"date": f"{y:04d}", "precision": "year"}


def dates_in(words: str, published: str = None) -> list:
    """Every date the words give, in their order, each only as precise as the words: {"date", "precision"}. A relative
    phrase ("last year", "in March", "two years ago", "yesterday") is counted from `published` (YYYY-MM-DD) and is
    nothing without it. A weekday, "last week", "recently" and "newly" give no date."""
    import datetime as dt
    pub = dt.date.fromisoformat(published[:10]) if published else None
    out = []
    for m in _TOKEN.finditer(words or ""):
        g = m.groupdict()
        try:
            if g["dmy"]:
                out.append(_ymd(int(g["y1"]), MONTHS[g["m1"].lower()], int(g["d1"])))
            elif g["mdy"]:
                out.append(_ymd(int(g["y2"]), MONTHS[g["m2"].lower()], int(g["d2"])))
            elif g["my"]:
                out.append(_ymd(int(g["y3"]), MONTHS[g["m3"].lower()]))
            elif g["y"]:
                out.append(_ymd(int(g["y4"])))
                if g["y5"]:                                   # "2006-10", "2006–2010": a range of years
                    y5 = int(g["y5"]) if len(g["y5"]) == 4 else int(g["y4"][:2] + g["y5"])
                    if y5 > int(g["y4"]):
                        out.append(_ymd(y5))
            elif not pub:
                continue
            elif g["rel"]:
                r = g["rel"].lower()
                if r.endswith("year"):
                    out.append(_ymd(pub.year + (-1 if r.startswith("last") else 1 if r.startswith("next") else 0)))
                else:
                    k = pub.year * 12 + pub.month - 1 + (-1 if r.startswith("last") else 1 if r.startswith("next") else 0)
                    out.append(_ymd(k // 12, k % 12 + 1))
            elif g["ago"]:
                n = g["n"].lower()
                out.append(_ymd(pub.year - (int(n) if n.isdigit() else _NUM[n])))
            elif g["day"]:
                out.append(_ymd(*(pub - dt.timedelta(days=1 if g["day"].lower() == "yesterday" else 0)).timetuple()[:3]))
            elif g["inm"]:                                    # "in March": the last March on or before publication
                mo = MONTHS[g["m4"].lower()]
                out.append(_ymd(pub.year if mo <= pub.month else pub.year - 1, mo))
        except (ValueError, KeyError):
            continue
    return out


def resolve(words: str, published: str = None, side: str = "start") -> dict:
    """The date `words` give for one side of an office: the first date for a start, the last for an end ("between
    2006 and 2010"), with the precision the words have; {"date": None} when they give none ("newly appointed")."""
    got = dates_in(words, published)
    if not got:
        return {"date": None, "precision": None}
    return got[0] if side == "start" else got[-1]


def identity(o: dict, who: str) -> dict:
    """What makes two articles' claims the same office of the same person: the holder by name, the office, its
    modifier, its portfolio, who or what it is of, and the party where the party is what the office is of (a party's
    leader, whip or spokesperson); a minister's or an MP's party is about the person, not the office."""
    s = shape(o)
    off = s["office"]
    party_office = off.startswith("party ") or off in ("whip", "spokesperson")
    key = {"who": who, "office": off, "modifier": s.get("modifier"), "portfolio": s.get("portfolio"),
           "of": o.get("body") if off not in ("member of parliament", "candidate") else s.get("electorate"),
           "party": o.get("party") if party_office else None,
           "title": s.get("title") if off == "other" else None}
    return {k: v for k, v in key.items() if v}


def identity_key(ident: dict) -> str:
    return json.dumps({k: _fold(v) if isinstance(v, str) else v for k, v in ident.items()}, sort_keys=True)


def observation(o: dict, who: str, article: str, published: str, run: str) -> dict:
    """One article's time evidence for one office claim: the status as of the article's date (current, former,
    incoming, outgoing, designate) with its words, and the start and end the article states, each with its words,
    its date worked out from the words and the model's own date beside it (never used)."""
    import hashlib
    s = shape(o)
    side = lambda k: ({"words": o[k], **resolve(o[k], published, k), "model_date": o.get(f"{k}_date")}
                      if o.get(k) else None)
    ob = {"article": article, "published": published, "identity": identity(o, who), "status": s["when"],
          "status_words": o.get("words"), "start": side("start"), "end": side("end"), "run": run, "reader": GATE}
    ob["id"] = "ob-" + hashlib.sha256(json.dumps([article, identity_key(ob["identity"]), ob["status"], ob["start"],
                                                  ob["end"]], sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    return ob


def store(path: Path, obs: list) -> int:
    """Observations added to the JSON-lines file at `path`, never rewritten: one already held (by id) is left as it
    is. Returns how many were added."""
    held = set()
    if path.exists():
        held = {json.loads(line)["id"] for line in path.read_text().splitlines() if line.strip()}
    new = [o for o in obs if o["id"] not in held and not held.add(o["id"])]
    with path.open("a") as f:
        for o in new:
            f.write(json.dumps(o, ensure_ascii=False, sort_keys=True) + "\n")
    return len(new)


def _span(date: str) -> tuple:
    """The first and last day a date of any precision covers, as ISO strings."""
    import calendar
    p = date.split("-")
    if len(p) == 3:
        return date, date
    if len(p) == 2:
        return f"{date}-01", f"{date}-{calendar.monthrange(int(p[0]), int(p[1]))[1]:02d}"
    return f"{date}-01-01", f"{date}-12-31"


def _agree(a: str, b: str) -> bool:
    """Two stated dates agree when one lies within the other ("2023" and "2023-03"); "2023-03" and "2023-05" do not."""
    (a0, a1), (b0, b1) = _span(a), _span(b)
    return (a0 <= b0 and b1 <= a1) or (b0 <= a0 and a1 <= b1)


def _stated(obs: list, side: str) -> list:
    """The stated dates for one side, grouped where they agree: each group its most precise date, the words and the
    articles behind it; the group most articles state first. A stated side with no date ("newly appointed") is a
    group of its own with date None."""
    groups = []
    for ob in obs:
        x = ob.get(side)
        if not x:
            continue
        g = next((g for g in groups if (g["date"] is None) == (x["date"] is None)
                  and (x["date"] is None or _agree(g["date"], x["date"]))), None)
        if g is None:
            g = {"date": x["date"], "precision": x["precision"], "words": [], "articles": set()}
            groups.append(g)
        elif x["date"] and len(x["date"]) > len(g["date"]):
            g["date"], g["precision"] = x["date"], x["precision"]
        if x["words"] not in g["words"]:
            g["words"].append(x["words"])
        g["articles"].add(ob["article"])
    for g in groups:
        g["articles"] = len(g["articles"])
    return sorted(groups, key=lambda g: (g["date"] is None, -g["articles"], g["date"] or ""))


def term(obs: list) -> dict:
    """An office's term from all its observations, across articles (a pure function).

    status: what the latest article says (current, former ...); both, when articles of that one date differ.
    start: the stated start (agreeing statements one; disagreeing ones all kept, the first the best supported, the rest
      `conflicts`); with no dated start stated, "by" the earliest date the office was held (an article calling it
      current, or a stated end).
    end: the stated end likewise; with none, "not before" the latest date it was held and, once an article calls it
      former, "by" the date of the first such article on or after that.
    Each carries the words behind it and how many articles support it."""
    held = {}                                        # date -> {article: words} the office was held on that date
    for ob in obs:
        if ob["status"] in ("current", "outgoing") and ob.get("published"):
            held.setdefault(ob["published"], {})[ob["article"]] = ob.get("status_words")
    formers = sorted((ob["published"], ob["article"], ob.get("status_words")) for ob in obs
                     if ob["status"] == "former" and ob.get("published"))

    def bound(date, arts, words, how):
        prec = {3: "day", 2: "month", 1: "year"}[len(date.split("-"))]
        return {"kind": how, "date": date, "precision": prec, "articles": len(set(arts)), "words": list(dict.fromkeys(words))}

    out = {"identity": obs[0]["identity"] if obs else {}, "observations": len(obs),
           "articles": len({ob["article"] for ob in obs})}
    dated = sorted((ob for ob in obs if ob.get("published")), key=lambda ob: ob["published"])
    if dated:
        last = dated[-1]["published"]
        said = sorted({ob["status"] for ob in dated if ob["published"] == last})
        out["status"] = said[0] if len(said) == 1 else " and ".join(said)
        out["status_as_of"] = last
    starts = _stated(obs, "start")
    sd = [g for g in starts if g["date"]]
    if sd:
        out["start"] = {"kind": "stated", **sd[0]}
        if len(sd) > 1:
            out["start"]["conflicts"] = sd[1:]
    else:
        ends_at = [(ob["end"]["date"], ob["article"], ob["end"]["words"]) for ob in obs if ob.get("end") and ob["end"]["date"]]
        cands = [(d, a, w) for d, arts in held.items() for a, w in arts.items()] + ends_at
        if cands:                                    # the earliest, a stated end's date kept as precise as it was
            first = min((c[0] for c in cands), key=lambda d: _span(d)[0])
            got = [c for c in cands if c[0] == first]
            out["start"] = bound(first, [c[1] for c in got], [c[2] for c in got if c[2]], "by")
    if starts and not sd or (sd and any(g["date"] is None for g in starts)):
        out.setdefault("start", {"kind": "stated"})["undated"] = [w for g in starts if g["date"] is None for w in g["words"]]
    ends = [g for g in _stated(obs, "end") if g["date"]]
    if ends:
        out["end"] = {"kind": "stated", **ends[0]}
        if len(ends) > 1:
            out["end"]["conflicts"] = ends[1:]
    else:
        e = {}
        hd = dict(held)
        for ob in obs:                               # a stated start is a date it was held
            if ob.get("start") and ob["start"]["date"]:
                hd.setdefault(ob["start"]["date"], {})[ob["article"]] = ob["start"]["words"]
        latest = max(hd, key=lambda d: _span(d)[1]) if hd else None
        if hd:
            e["not_before"] = bound(latest, list(hd[latest]), [w for w in hd[latest].values() if w], "not before")
        after = [f for f in formers if not hd or f[0] >= _span(latest)[0]]
        if after:
            d = after[0][0]
            got = [f for f in after if f[0] == d]
            e["by"] = bound(d, [f[1] for f in got], [f[2] for f in got if f[2]], "by")
        before = [f for f in formers if hd and f[0] < _span(latest)[0]]
        if before:                                    # called former, then held again later: kept and shown
            e["former_before_held"] = [{"date": f[0], "words": f[2]} for f in before]
        undated = [w for g in _stated(obs, "end") if g["date"] is None for w in g["words"]]
        if undated:
            e["undated"] = undated
        if e:
            out["end"] = {"kind": "bounds", **e}
    return out


def terms(obs: list) -> list:
    """Every office's term, the observations grouped by identity."""
    by = {}
    for ob in obs:
        by.setdefault(identity_key(ob["identity"]), []).append(ob)
    return [term(v) for v in by.values()]


def _q(ws) -> str:
    return ", ".join(f"“{w}”" for w in ws if w)


def show_side(t: dict, side: str) -> str:
    """One side of a term in words: "2023-03, stated: “appointed in March 2023” (1 article)", "by 2026-11-25 (held
    then: “Health Minister Simeon Brown”; 1 article)", "not before 2026-11-25 ... · by 2026-11-28: “former”"."""
    x = t.get(side)
    if not x:
        return "nothing in the article"
    n = lambda k: f"{k} article{'s' if k != 1 else ''}"
    if x["kind"] == "stated" and x.get("date"):
        s = f"{x['date']} ({x['precision']}), stated: {_q(x['words'])} ({n(x['articles'])})"
        for c in x.get("conflicts", []):
            s += f"; but {c['date']} stated: {_q(c['words'])} ({n(c['articles'])})"
        return s + (f"; also {_q(x['undated'])}, no date" if x.get("undated") else "")
    if x["kind"] == "by":
        return (f"not stated; held by {x['date']} (" + (f"{_q(x['words'])}; " if x["words"] else "") + f"{n(x['articles'])})"
                + (f"; stated with no date: {_q(x['undated'])}" if x.get("undated") else ""))
    if x["kind"] == "stated":
        return f"stated with no date: {_q(x.get('undated') or [])}"
    bits = []
    if x.get("not_before"):
        b = x["not_before"]
        bits.append(f"not before {b['date']} (held then" + (f": {_q(b['words'])}" if b["words"] else "") + f"; {n(b['articles'])})")
    if x.get("by"):
        b = x["by"]
        bits.append(f"by {b['date']} (called former" + (f": {_q(b['words'])}" if b["words"] else "") + f"; {n(b['articles'])})")
    for f in x.get("former_before_held", []):
        bits.append(f"called former on {f['date']} yet held later")
    if x.get("undated"):
        bits.append(f"stated with no date: {_q(x['undated'])}")
    return "not stated; " + " · ".join(bits)


def observe(run: str) -> Path:
    """The run's observations added to offices-<run>/observations.jsonl (never rewritten) and every office's term
    written beside them (terms.json, regenerable)."""
    d = OUT / f"offices-{run}"
    obs = []
    for p in sorted(d.glob("*.json")):
        if p.name == "terms.json":
            continue
        r = json.loads(p.read_text())
        for o in r["offices"]:
            obs.append(observation(o, r["people"].get(o["who"], o["who"]), r["id"], r.get("published"), run))
    store(d / "observations.jsonl", obs)
    held = [json.loads(x) for x in (d / "observations.jsonl").read_text().splitlines() if x.strip()]
    (d / "terms.json").write_text(json.dumps(terms(held), ensure_ascii=False, indent=1, default=list))
    return d / "observations.jsonl"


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


def claim_lines(o: dict, who: str, when: dict = None) -> list:
    """The claim as the card's runs: the holder, the office, then each of its fields, a field the article did not
    give shown as not given. `when` (o4 on): this article's term of the office, {"own": term, "across": term or
    None}, shown as its status, start and end, each with its words."""
    s = shape(o)
    runs = [{"text": who, "mark": "who"}, {"text": " · "}, {"text": s["office"], "mark": "role"}, {"text": "\n"}]
    for f, v in s.items():
        if f == "office":
            continue
        if f == "when" and when:
            t = when["own"]
            runs += [{"text": "  when: "}, {"text": f"{t.get('status', v)}", "mark": "org"},
                     {"text": f" as of the article's date, {t['status_as_of']}\n" if t.get("status_as_of") else "\n"},
                     {"text": "  start: "}, {"text": show_side(t, "start")}, {"text": "\n"},
                     {"text": "  end: "}, {"text": show_side(t, "end")}, {"text": "\n"}]
            a = when.get("across")
            if a and a["articles"] > 1:
                runs += [{"text": f"  across {a['articles']} articles of the trial: start {show_side(a, 'start')}; "
                                  f"end {show_side(a, 'end')}\n"}]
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


def _mark_runs(runs: list, words: str, mark: str) -> tuple:
    """`runs` with the first unmarked place of `words` marked; (runs, True) when found, else (runs, False)."""
    for k, r in enumerate(runs):
        if r.get("mark"):
            continue
        got = _find(r["text"], words)
        if got:
            i, j = got
            t = r["text"]
            return runs[:k] + [x for x in ({"text": t[:i]}, {"text": t[i:j], "mark": mark}, {"text": t[j:]}) if x["text"]] \
                + runs[k + 1:], True
    return runs, False


def shows(runs: list, words: str) -> bool:
    """Whether the displayed runs hold `words` (matched folded): the check that a card shows its date's sentence."""
    return bool(words) and _find("".join(r.get("text") or "" for r in runs), words) is not None


def time_evidence(text: str, o: dict, who: str, runs: list, title: str = None) -> list:
    """The card's sentences with the sentence that gives each stated start and end added (its words marked "quote"):
    marked where the sentences shown already hold them, else the article's sentence holding them, the one that names
    the holder first, after "When: "."""
    body = text.partition("\n\n")[2] if text.startswith("HEADLINE:") else text
    spans = sentences(body)
    for side in ("start", "end"):
        w = (o.get(side) or "").strip()
        if not w:
            continue
        runs, found = _mark_runs(runs, w, "quote")
        if found or shows(runs, w):
            continue
        hits = [(a, b) for a, b in spans if _find(body[a:b], w)]
        if not hits:
            t = (title or "").strip()
            got = _find(t, w) if t else None
            runs += ([{"text": "When (headline): " + t[:got[0]]}, {"text": t[got[0]:got[1]], "mark": "quote"},
                      {"text": t[got[1]:] + "\n"}] if got else [{"text": f"(not in the text: “{w}”)\n"}])
            continue
        a, b = next(((a, b) for a, b in hits if any(_all(body[a:b], n, whole=True) for n in _names(who))), hits[0])
        i, j = _find(body[a:b], w)
        runs += [{"text": "When: " + body[a:a + i]}, {"text": body[a + i:a + j], "mark": "quote"}, {"text": body[a + j:b] + "\n"}]
    return [r for r in runs if r["text"]]


def review_claims(run: str, name: str, carried: dict = None) -> Path:
    """The run as a set of one claim a card (o3 on): the claim in its office's fields, the sentences that support it,
    and one question, is it wrong. A run read with its times (o4 on) shows each claim's status, start and end from
    its own article, the trial's other articles beside them, and the sentence each stated date stands in.
    `carried`: {question id: answer} from an earlier set, recorded on the card it carries to (`carry` adds them)."""
    arts, qs = {}, []
    d = OUT / f"offices-{run}"
    obs_path = d / "observations.jsonl"
    held = [json.loads(x) for x in obs_path.read_text().splitlines() if x.strip()] if obs_path.exists() else []
    across = {identity_key(t["identity"]): t for t in terms(held)}
    for p in sorted(d.glob("*.json")):
        if p.name == "terms.json":
            continue
        r = json.loads(p.read_text())
        timed = r.get("prompt") in SCHEMAS
        arts[r["id"]] = {"title": r["title"], "site": "", "date": r.get("published") or "", "body": r["text"], "tags": []}
        for o in r["offices"]:
            who = r["people"].get(o["who"], o["who"])
            ev = evidence(r["text"], o, who, r.get("title"))
            when, runs = None, ev["runs"]
            if timed:
                ob = observation(o, who, r["id"], r.get("published"), run)
                when = {"own": term([ob]), "across": across.get(identity_key(ob["identity"]))}
                runs = time_evidence(r["text"], o, who, list(runs), r.get("title"))
            ask = claim_lines(o, who, when)
            if ev["how"] == "none":
                ask.append({"text": "No sentence in the article supports this.\n"})
            ask.append({"text": "Is any part of this claim wrong?"})
            qid = claim_id(r["id"], o, who)
            q = {"id": qid, "kind": "office", "label": "Office claims", "article": r["id"],
                 "ask": ask, "context": runs, "evidence": ev["how"], "claim": {**o, "who": who},
                 "choices": [{"key": "right", "label": "Not wrong"},
                             {"key": "wrong", "label": "Wrong (note which part)"},
                             {"key": "unsure", "label": "Can't tell from the article"}],
                 "sides": {"model": "right"}}
            if when:
                q["term"] = when["own"]
            # an earlier answer holds only for the same claim whose times are as they were then (o3 read none)
            if carried and qid in carried and not (o.get("start") or o.get("end")):
                q["carried"] = carried[qid]
            qs.append(q)
    p = REVIEW / f"{name}.json"
    p.write_text(json.dumps({"set": name, "title": f"News offices, trial {run}, one claim a card",
                             "about": "Each card is one office the trial reader claimed for one person, in the fields of "
                                      "its office, with the article's sentences that support it. Only whether it is "
                                      "wrong is asked." + (" Each office's time: current or former as of the article's "
                                      "date, and its start and end, stated by the article or bounded by its date, each "
                                      "with its words." if held else ""),
                             "made_by": "registers.news.offices", "run": run, "skipped": {},
                             "articles": arts, "questions": qs}, ensure_ascii=False, indent=1, default=str))
    return p


def carry(name: str, earlier: str) -> int:
    """Each card of set `name` that carries an answer from set `earlier` answered so in `name`, added (board.answers is
    only ever added to), the note saying where it came from; a card already answered in `name` is left as it is."""
    from products.board import state
    d = json.loads((REVIEW / f"{name}.json").read_text())
    now = state.answers(name)
    n = 0
    for q in d["questions"]:
        a = q.get("carried")
        if a and q["id"] not in now:
            state.answer(name, q["id"], a["choice"], f"carried from {earlier} ({str(a.get('made_at'))[:16]})"
                         + (f": {a['note']}" if a.get("note") else ""))
            n += 1
    return n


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
        more = json.loads(Path(opt("--more", "")).read_text()) if "--more" in argv else []
        print(trial(run, opt("--url", T.URL), opt("--model", T.MODEL), int(opt("--workers", "4")), opt("--prompt", "o1"),
                    [m["url_key"] if isinstance(m, dict) else m for m in more]))
    elif argv[:1] == ["review"]:
        print(review(run))
    elif argv[:1] == ["claims"]:
        name, earlier = f"news-offices-{opt('--as', run)}", opt("--carry", None)
        got = None
        if earlier:
            from products.board import state
            got = {k: {**v, "made_at": str(v["made_at"])} for k, v in state.answers(earlier).items()}
        print(review_claims(run, name, got))
        if earlier:
            print(f"{carry(name, earlier)} answers carried from {earlier}")
    elif argv[:1] == ["observe"]:
        print(observe(run))
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
