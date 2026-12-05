"""Register capitals set in ordinary case for Panoptic's headlines and names (Arthur, 5 December 2026: "all of them",
from docs/research/panoptic-design-2026-12-05.html, item 4).

Display only: "CWBR LIMITED: Registered to In Liquidation" reads "CWBR Limited: Registered to In Liquidation" on a story,
and the inspector, every filter and every search keep the register's own form. A word in capitals is set with an
initial capital when it has a vowel and is not a known initialism (ACRONYMS) or a Roman numeral; a small word ("OF",
"AND") goes lower case after the first; a word with no vowel ("GW", "ZB", "CWBR") stays as printed, so an initialism the list
does not know is left alone rather than misread. Mixed-case words are never touched.
"""
from __future__ import annotations

import re

#: capitals that are an initialism or a name as printed, never recased (upper case; a session adds as it meets them)
ACRONYMS = frozenset("""
ACC ACT ANZ ASB BNZ CEO CFO COO DOC EU FMA GST IAG IRD KPMG LGNZ LINZ MBIE MOE MOH MPI MSD NZ NZDF NZME NZTA NZX NZCA NZHC
NZSC NZEMPC NZERA NZFC OIA RNZ TVNZ UK UN USA WHO NATO OECD APEC ASEAN BHP AMP IHC SPCA YMCA YWCA RSA RSE PGF CCC NIWA
ESR AUT AI NCEA PPTA NZEI NZCTU ETU EPMU NZQA ERO ECAN ACP TPK NZTE QC KC SC JJ MP MPS PM DPM SOE CRI DHB PHO RMA
""".split())
ROMAN = re.compile(r"^(?=[MDCLXVI])M{0,3}(C[MD]|D?C{0,3})(X[CL]|L?X{0,3})(I[XV]|V?I{0,3})$")
WORD = re.compile(r"[A-Za-zĀĒĪŌŪāēīōū'’]+")
VOWEL = re.compile(r"[AEIOUĀĒĪŌŪ]")
SMALL = frozenset({"AND", "OF", "THE", "FOR", "IN", "ON", "AT", "TO", "BY", "WITH"})


def _word(m: re.Match, first: bool, after_recased: bool) -> str:
    w = m.group(0)
    core = w.replace("'", "").replace("’", "")
    if not core.isupper() or core in ACRONYMS or not VOWEL.search(core):
        return w
    if len(core) == 1:                          # "O" between recased words is Māori "o" (of); any other letter an initial
        return w.lower() if core == "O" and after_recased and not first else w
    if ROMAN.match(core) and len(core) >= 2 and core not in ("DI", "MI", "LI", "VI", "MIX", "DIV", "CIVIL"):
        return w
    if core in SMALL and not first:
        return w.lower()
    out = w[0] + w[1:].lower()
    return re.sub(r"(?<=['’])([a-zāēīōū])(?=[a-zāēīōū]{2,})", lambda x: x.group(1).upper(), out)   # O'BRIEN → O'Brien


def _caps(w: str) -> bool:
    core = w.replace("'", "").replace("’", "")
    return len(core) >= 2 and core.isupper()


def display(text: str) -> str:
    """`text` with register capitals set in ordinary case; everything else as given. A word in capitals is register
    capitals when it is in a run of two or more such words ("FRANKEL CONSULTANTS LIMITED"), or follows a capitalised
    word as a surname does ("David John SAX"); a lone initialism in a sentence ("reform of the RMA", "potential EAG
    members") is left as printed."""
    if not text or not any(c.isupper() for c in text):
        return text or ""
    ms = list(WORD.finditer(text))
    words = [m.group(0) for m in ms]
    shout = [False] * len(ms)
    for i, w in enumerate(words):
        if not _caps(w):
            continue
        run = (i > 0 and _caps(words[i - 1])) or (i + 1 < len(words) and _caps(words[i + 1]))
        prev = words[i - 1] if i > 0 else ""
        after_name = (len(prev) > 1 and prev[:1].isupper() and prev[1:].islower()) or (len(prev) == 1 and prev.isupper()
                                                                                       and i > 1 and words[i - 2][:1].isupper())
        shout[i] = run or after_name
    out, pos, recased = [], 0, False
    for i, m in enumerate(ms):
        out.append(text[pos:m.start()])
        w = m.group(0)
        one = len(w) == 1 and w == "O" and recased and 0 < i < len(ms) - 1 and shout[i + 1]
        got = _word(m, i == 0, recased) if (shout[i] or one) else w
        recased = got != w
        out.append(got)
        pos = m.end()
    out.append(text[pos:])
    return "".join(out)
