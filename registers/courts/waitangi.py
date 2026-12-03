"""The Waitangi Tribunal's published reports: their Wai numbers and their inquiry district, read without a model
(the courts plan, tranche 7, 3 December 2026; card waitangi-tribunal-reports-are-held-and-not-read).

A report prints its title on page 1, often letter-spaced ("T E U R E W E R A"), and its Wai numbers on the title
page's back or in its list of claims (pages 4 to 12 in the 105 measured; none on pages 1 and 2 in 88 of them). The
inquiry district is one of the Tribunal's district inquiries, named in the title: a closed list (DISTRICTS), matched
on the title with macrons and case folded. A kaupapa (thematic) or urgent report names no district: None.

  wai_numbers(texts)   ["Wai 27", "Wai 2358", …] in the order printed, from the first WAI_PAGES pages
  title(texts)         page 1's words, the download lines dropped and letter-spacing closed
  district(texts)      the district inquiry the title names, or None
"""
import re
import unicodedata

WAI = re.compile(r"\bWai\s?(\d{1,5})\b", re.I)
WAI_PAGES = 20
#: the title is the first lines of page 1: further down an old report prints its claim and its printer ("Wellington")
TITLE_LINES = 4
DOWNLOADED = re.compile(r"Downloaded from www\.waitangi[-.]?tribunal\.govt\.nz", re.I)
#: the Tribunal's district inquiries (its own names; the report titles' forms beside them)
DISTRICTS = (
    ("Te Paparahi o Te Raki", ("te paparahi o te raki", "he whakaputanga me te tiriti", "te raki")),
    ("Muriwhenua", ("muriwhenua",)),
    ("Kaipara", ("kaipara",)),
    ("Hauraki", ("hauraki",)),
    ("Tāmaki Makaurau", ("tamaki makaurau", "orakei")),
    ("Tauranga Moana", ("tauranga moana",)),
    ("Central North Island", ("central north island", "he maunga rongo")),
    ("Te Urewera", ("te urewera",)),
    ("Te Rohe Pōtae", ("te rohe potae", "te mana whatu ahuru")),
    ("Whanganui", ("whanganui", "he whiritaunoka")),
    ("Taihape", ("taihape", "rangitikei")),
    ("Porirua ki Manawatū", ("porirua ki manawatu", "horowhenua")),
    ("Wairarapa ki Tararua", ("wairarapa",)),
    ("Te Whanganui a Tara", ("te whanganui a tara", "port nicholson")),
    ("Mohaka ki Ahuriri", ("mohaka ki ahuriri", "mohaka", "ahuriri")),
    ("Wairoa", ("wairoa",)),
    ("Tūranga", ("turanga",)),
    ("East Coast", ("east coast", "tairawhiti")),
    ("Mangatū", ("mangatu",)),
    ("Eastern Bay of Plenty", ("eastern bay of plenty", "whakatohea", "ngati awa", "te ika whenua")),
    ("Rotorua", ("rotorua",)),
    ("Taranaki", ("taranaki",)),
    ("Te Tau Ihu", ("te tau ihu", "northern south island")),
    ("Ngāi Tahu", ("ngai tahu",)),
    ("Rēkohu", ("rekohu", "chatham islands", "moriori")),
)


def fold(s: str) -> str:
    """Lower case, macrons and other marks dropped, whitespace single."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(c for c in s if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).strip().lower()


def wai_numbers(texts: dict) -> list:
    out = []
    for p in sorted(texts)[:WAI_PAGES]:
        for m in WAI.finditer(texts[p] or ""):
            w = f"Wai {int(m.group(1))}"
            if w not in out:
                out.append(w)
    return out


def _close_spacing(line: str) -> str:
    """"T E U R E W E R A" → "TEUREWERA" within a run of single letters; words stay apart where two spaces or more."""
    parts = re.split(r"\s{2,}", line.strip())
    out = []
    for part in parts:
        toks = part.split(" ")
        out.append("".join(toks) if len(toks) > 2 and all(len(t) == 1 for t in toks) else part)
    return " ".join(out)


def title(texts: dict) -> str:
    p1 = DOWNLOADED.sub("", texts.get(1) or "")
    lines = [_close_spacing(ln) for ln in p1.splitlines() if ln.strip()]
    return " ".join(lines[:TITLE_LINES])[:300]


def district(texts: dict):
    t = fold(title(texts))
    flat = t.replace(" ", "")
    for name, forms in DISTRICTS:
        for f in forms:
            if re.search(rf"\b{re.escape(f)}\b", t) or f.replace(" ", "") in flat:
                return name
    return None
