"""THE STANDING SERVER'S NIGHT WINDOW (ruling 129, 30 October 2026): the
clock half, pure.

Flash-Next on Radiance holds both of node2's cards all day (ruling 121) and
the page reader (GLM-OCR, 4.8 GB) fits on neither beside it. So between
22:00 and 05:45 NZDT, when page-reader work is queued and no text-reader or
review piece is running or leased, the card manager may stop `qv4-radiance`,
load the page reader on one card for the queued pieces, and start the unit
again when the page queue is empty, or a text piece is due, or the window
ends, whichever is first. The frozen release runs at 06:15 and never calls
Flash-Next. Outside the window the standing server is never stopped or
planned: ruling 121 holds.

This module says only WHETHER A MOMENT IS INSIDE THE WINDOW and where its
edges fall, from the hours in jobs.toml's `[night_window]` section. The
hours are local time in a named zone (NZDT and NZST both), because the
window is placed against the frozen release's local clock, not UTC; the
manager's clock is UTC, as every time in the scheduler is. The acting half
is `cards.Manager.night_tick`.

ARTHUR'S WORD ON THE WINDOW (card the-night-window-is-opened-by-a-commit-
not-a-command, 30 October): `python -m support.scheduler night open
[--until HH:MM]` and `night close` on node2 write one small file under
<live>/scheduler/ (`cards.NIGHT_WORD`), the word: `open` makes the moment
count as inside the window from now until the window would close anyway
(or until HH:MM local, if that is sooner); `closed` makes the rest of an
open window count as outside. The word names who gave it, and the swap
ledger's stop line repeats that. The hours in jobs.toml are never edited
for it, and nothing is committed or released. A word whose `until` has
passed is stale and means nothing. `word()` builds one, `inside()` reads
the clock and the word together; both pure.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import zoneinfo


@dataclasses.dataclass(frozen=True)
class Window:
    start: str          # HH:MM local, the window opens
    end: str            # HH:MM local, the window closes (may be past midnight: 22:00 to 05:45)
    timezone: str       # the zone the hours are read in (Pacific/Auckland)
    standing: str       # the standing profile whose unit may be stopped (flash-next)
    profile: str        # the profile loaded in its place (page-reader)
    card: int           # the card index the profile is loaded on; the standing server's other card stays free
    always: bool = False  # ruling 177 (15 November 2026): open at every hour; the hours are not read

    @property
    def zone(self) -> dt.tzinfo:
        return zoneinfo.ZoneInfo(self.timezone)

    @property
    def crosses_midnight(self) -> bool:
        return _minutes(self.end) <= _minutes(self.start)

    def __str__(self) -> str:
        hours = "every hour (ruling 177)" if self.always else f"{self.start} to {self.end} {self.timezone}"
        return f"{hours}: {self.standing} stopped for {self.profile} on card {self.card}"


def _minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def valid_hhmm(s: str) -> bool:
    parts = str(s).split(":")
    return len(parts) == 2 and all(p.isdigit() for p in parts) and 0 <= int(parts[0]) < 24 and 0 <= int(parts[1]) < 60


def known_zone(name: str) -> bool:
    try:
        zoneinfo.ZoneInfo(name)
    except (zoneinfo.ZoneInfoNotFoundError, ValueError, TypeError):
        return False
    return True


def local(now: dt.datetime, w: Window) -> dt.datetime:
    """`now` in the window's zone. A naive moment is taken as UTC, as the
    scheduler's clock is."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)
    return now.astimezone(w.zone)


def in_window(now: dt.datetime, w: Window) -> bool:
    """Whether `now` falls inside the window: from its start, inclusive, to
    its end, exclusive, on the local clock; a window that crosses midnight
    wraps."""
    if w.always:
        return True                        # ruling 177: the cards are never left idle for the clock
    t = local(now, w)
    m = t.hour * 60 + t.minute
    s, e = _minutes(w.start), _minutes(w.end)
    if s == e:
        return False                       # an empty window: never open
    if s < e:
        return s <= m < e
    return m >= s or m < e


def closes_at(now: dt.datetime, w: Window) -> dt.datetime:
    """The next moment the window closes, at or after `now`, in UTC. Inside
    the window that is the current window's end; outside it, the end of the
    next window. A window open at every hour never closes by the clock: a day on, so a word (`night close`)
    holds a day."""
    if w.always:
        return local(now, w).astimezone(dt.timezone.utc) + dt.timedelta(days=1)
    t = local(now, w)
    e = _minutes(w.end)
    end_today = t.replace(hour=e // 60, minute=e % 60, second=0, microsecond=0)
    if end_today <= t:
        end_today = (end_today + dt.timedelta(days=1)).replace(hour=e // 60, minute=e % 60)
    return end_today.astimezone(dt.timezone.utc)


def opens_at(now: dt.datetime, w: Window) -> dt.datetime:
    """The next moment the window opens, at or after `now`, in UTC."""
    if w.always:
        return local(now, w).astimezone(dt.timezone.utc)
    t = local(now, w)
    s = _minutes(w.start)
    start_today = t.replace(hour=s // 60, minute=s % 60, second=0, microsecond=0)
    if start_today < t:
        start_today = (start_today + dt.timedelta(days=1)).replace(hour=s // 60, minute=s % 60)
    return start_today.astimezone(dt.timezone.utc)


# ── Arthur's word: open early, close early ───────────────────────────────────

WORD_STATES = ("open", "closed")


def _parse(iso: str | None) -> dt.datetime | None:
    try:
        t = dt.datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def word(state: str, now: dt.datetime, w: Window, by: str, until_local: str | None = None, host: str = "") -> dict:
    """The word as written: `open` holds until the window would close anyway
    (`closes_at`), or until `until_local` (HH:MM in the window's zone, the
    next such minute) when that is sooner; `closed` holds until the same
    close. `capped` says when an asked-for hour was later than the close."""
    if state not in WORD_STATES:
        raise ValueError(f"a word is one of {WORD_STATES}, not {state!r}")
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)
    close = closes_at(now, w)
    until, capped = close, False
    if until_local:
        if not valid_hhmm(until_local):
            raise ValueError(f"--until {until_local!r} is not HH:MM")
        t = local(now, w)
        m = _minutes(until_local)
        asked = t.replace(hour=m // 60, minute=m % 60, second=0, microsecond=0)
        if asked <= t:
            asked += dt.timedelta(days=1)
        asked = asked.astimezone(dt.timezone.utc)
        if asked < close:
            until = asked
        else:
            capped = True
    return {"state": state, "at": now.astimezone(dt.timezone.utc).isoformat(timespec="seconds"),
            "until": until.isoformat(timespec="seconds"), "by": by, "host": host, "capped": capped,
            "until_local": until.astimezone(w.zone).strftime("%H:%M %Z")}


def word_holds(wd: dict | None, now: dt.datetime) -> bool:
    """Whether a word still speaks: a known state, and its `until` not yet
    passed. Anything else (no file, a torn file, a stale word) is silence."""
    if not wd or wd.get("state") not in WORD_STATES:
        return False
    until = _parse(wd.get("until"))
    if now.tzinfo is None:
        now = now.replace(tzinfo=dt.timezone.utc)
    return until is not None and now < until


def describe(wd: dict, w: Window) -> str:
    """One line for the ledger and the log: who, what, when, until when."""
    at = _parse(wd.get("at"))
    when = at.astimezone(w.zone).strftime("%H:%M %Z") if at else "?"
    verb, cmd = ("opened early", "night open") if wd.get("state") == "open" else ("closed early", "night close")
    return f"{verb} by {wd.get('by') or '?'} at {when} ({cmd}), until {wd.get('until_local') or wd.get('until')}"


def inside(now: dt.datetime, w: Window, wd: dict | None = None) -> tuple[bool, str | None]:
    """Whether the moment counts as inside the window once the word is
    heard: the clock's answer, overridden by a word that still holds. The
    second value names the word when it decided, else None."""
    by_clock = in_window(now, w)
    if not word_holds(wd, now):
        return by_clock, None
    if wd["state"] == "open":
        return True, (None if by_clock else describe(wd, w))
    return False, (describe(wd, w) if by_clock else None)


# ── the standing schedule (Arthur, 26 November 2026) ─────────────────────────
# "The answer is always a scheduled configuration change based on document profiles": a box stands one standing
# server at a time, the one its schedule names for the hour. By day every box stands Qwen 3.8 27B, every card on the
# media read; by night one box stands Flash-Next for the lanes it reads better (the spot check of 26 November:
# Hansard, beehive, council minutes). The card manager swaps the unit at the edge (cards.py, shift_tick).

@dataclasses.dataclass(frozen=True)
class Shift:
    box: str            # the box this shift applies to
    start: str          # HH:MM local
    end: str            # HH:MM local (may be past midnight)
    profile: str        # the standing profile the box stands inside the shift
    timezone: str = "Pacific/Auckland"

    @property
    def window(self) -> Window:
        return Window(start=self.start, end=self.end, timezone=self.timezone, standing=self.profile, profile="", card=-1)


@dataclasses.dataclass(frozen=True)
class Schedule:
    default: str                    # the standing profile outside every shift
    shifts: tuple = ()              # Shift, in order: the first that holds the hour wins
    # (box, n): the box stands its standing server on its first n cards only, the rest free for the planner
    # (`[[standing.cards]]`; Arthur, 7 December 2026: "run it on one gpu"). A box not named stands it on all its cards.
    cards: tuple = ()

    def due(self, box: str, now: dt.datetime) -> str:
        """The standing profile `box` stands at `now`."""
        for s in self.shifts:
            if s.box == box and in_window(now, s.window):
                return s.profile
        return self.default

    def profiles(self) -> set:
        return {self.default} | {s.profile for s in self.shifts}

    def profiles_of(self, box: str) -> set:
        """The standing profiles `box` may stand at some hour."""
        return {self.default} | {s.profile for s in self.shifts if s.box == box}

    def cards_for(self, box: str) -> int | None:
        """How many cards `box` stands its standing server on; None = all the profile's cards."""
        for b, n in self.cards:
            if b == box and isinstance(n, int) and not isinstance(n, bool):
                return n
        return None
