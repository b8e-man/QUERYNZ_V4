"""The few words shown for a hit (contract: docs/contracts/search.md, "What a hit shows").

The text is read by key for the hits on screen only, cut to the passage the hit cites, and a window of WIDTH
characters is taken around the first query word in it. Anything shaped like a street address in that window is
replaced by WITHHELD (hard limit 15: a product never shows a home address; the shapes are products/report/rules.py's,
copied because support may not import a product). A suppressed name is not in the text at all: the lane withheld it
before the text was handed in (hard limit 16)."""
from __future__ import annotations

import re

WIDTH = 320
WITHHELD = "[address withheld]"
STREET = (r"(?:street|road|avenue|drive|place|lane|crescent|terrace|highway|parade|way|close|court|grove|rise|esplanade"
          r"|st|rd|ave|cres|tce|hwy|pl)")
ADDRESS_NUMBERED = re.compile(r"(?<![\d.,$/:-])\b\d{1,5}[a-z]?(?:/\d{1,5}[a-z]?)?(?![\d.,/])[\s,]+(?:[\w'’.-]+\s+){0,4}?"
                              + STREET + r"\b", re.I)
ADDRESS_POSTCODED = re.compile(r"\b" + STREET + r"\b\s*,\s*(?:[A-Za-z'’-]+,?\s+){1,3}\d{4}\b", re.I)
PO_BOX = re.compile(r"\b(?:p\.?\s?o\.?\s+box|private\s+bag)\s+\d+", re.I)


def address_shaped(text: str) -> bool:
    return any(rx.search(text or "") for rx in (ADDRESS_NUMBERED, ADDRESS_POSTCODED, PO_BOX))


def withhold(text: str) -> str:
    for rx in (ADDRESS_NUMBERED, ADDRESS_POSTCODED, PO_BOX):
        text = rx.sub(WITHHELD, text)
    return text


def terms(q: str) -> list:
    """The query's words, lower-cased, longest first; operators and quotes dropped."""
    words = {w.lower() for w in re.findall(r"[\w’'-]+", q or "") if w.lower() not in ("or", "and", "not") and len(w) > 1}
    return sorted(words, key=len, reverse=True)


def window(text: str, start: int, end: int, q: str = "", width: int = WIDTH) -> str:
    """The cited passage's window: centred on the first query word found in it, else its opening. Address shapes are
    withheld over the whole passage first, so one straddling the window's edge is withheld whole."""
    span = withhold((text or "")[start:end])
    at = None
    for t in terms(q):
        m = re.search(r"\b" + re.escape(t), span, re.I)
        if m and (at is None or m.start() < at):
            at = m.start()
    lo = 0 if at is None else max(0, at - width // 3)
    hi = min(len(span), lo + width)
    lo = max(0, min(lo, hi - width))
    if lo > 0:                                           # whole words at both ends
        sp = span.find(" ", lo)
        lo = sp + 1 if 0 <= sp < lo + 30 else lo
    if hi < len(span):
        sp = span.rfind(" ", lo, hi)
        hi = sp if sp > lo + width // 2 else hi
    return ("… " if lo > 0 else "") + " ".join(span[lo:hi].split()) + (" …" if hi < len(span) else "")
