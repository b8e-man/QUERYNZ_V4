"""The passage rule (contract: docs/contracts/search.md, "Passages").

A text is cut into passages of about TARGET characters, never more than MAX, each starting OVERLAP characters before
the previous one ended. A cut falls on the last paragraph break, else sentence end, else space, inside the window
[TARGET - LOOK_BACK, TARGET]; failing that, the first one up to MAX; failing that, a hard cut at TARGET. A text of
MAX characters or fewer is one passage. A tail shorter than MIN_TAIL is folded into the passage before it when the
two fit in MAX. Only offsets are returned: the store never holds the text.

Why these numbers. The embedding profile serves bge-m3 with an 8,192-token context over 8 slots (support/scheduler/
profiles.toml), so one request may hold 1,024 tokens. English runs about 4 characters a token; dense figures and
names about 2. MAX = 2,000 characters therefore stays under 1,024 tokens even at 2 a token. TARGET and OVERLAP keep
the 1,500/200 the bulk embed job already uses (support/scheduler/embed.py), so its readings and this rule agree.
The rule is versioned: a change makes RULE new and every row is cut again (the store is regenerable)."""
from __future__ import annotations

import re
from dataclasses import dataclass

RULE = "p1"
TARGET = 1500
MAX = 2000
OVERLAP = 200
LOOK_BACK = 500
MIN_TAIL = 300

_PARA = re.compile(r"\n\s*\n")
_SENT = re.compile(r"[.!?;:][\"'”’)\]]*\s|\n")
_SPACE = re.compile(r"\s")


@dataclass(frozen=True)
class Passage:
    n: int              # from 0, in text order
    start: int          # offset of the first character in the text as the lane handed it in
    end: int            # offset one past the last character
    page: int | None    # the page the passage starts on, when the text has pages


def _last(rx, text: str, lo: int, hi: int) -> int | None:
    """The offset just after the last match of rx ending inside text[lo:hi], or None."""
    best = None
    for m in rx.finditer(text, lo, hi):
        best = m.end()
    return best


def _first(rx, text: str, lo: int, hi: int) -> int | None:
    m = rx.search(text, lo, hi)
    return m.end() if m else None


def _cut_at(text: str, start: int) -> int:
    hi = start + TARGET
    lo = max(start + 1, hi - LOOK_BACK)
    for rx in (_PARA, _SENT, _SPACE):
        at = _last(rx, text, lo, hi)
        if at and at > start:
            return at
    for rx in (_PARA, _SENT, _SPACE):
        at = _first(rx, text, hi, min(len(text), start + MAX))
        if at and at > start:
            return at
    return hi


def _page_of(pages, offset: int) -> int | None:
    page = None
    for p, at in pages:
        if at <= offset:
            page = p
        else:
            break
    return page


def cut(text: str, pages=()) -> list[Passage]:
    """The passages of `text`. `pages` is ((page, offset), ...) ascending: where each page starts in `text`."""
    text = text or ""
    if not text.strip():
        return []
    pages = tuple(sorted(pages, key=lambda p: p[1]))
    spans, start, n = [], 0, len(text)
    while start < n:
        if n - start <= MAX:
            spans.append((start, n))
            break
        end = _cut_at(text, start)
        if n - end < MIN_TAIL and n - start <= MAX:
            end = n
        spans.append((start, end))
        if end >= n:
            break
        nxt = max(start + 1, end - OVERLAP)
        sp = _SPACE.search(text, nxt, end)          # start on a word, not inside one
        start = sp.end() if sp else nxt
    if len(spans) > 1 and spans[-1][1] - spans[-1][0] < MIN_TAIL and spans[-1][1] - spans[-2][0] <= MAX:
        spans[-2:] = [(spans[-2][0], spans[-1][1])]
    out = []
    for s, e in spans:
        if text[s:e].strip():
            out.append(Passage(len(out), s, e, _page_of(pages, s) if pages else None))
    return out
