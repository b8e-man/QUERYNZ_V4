"""The catalogue's clock is New Zealand's, and a job held to one box says why (3 December 2026).

`at_utc` times were written in summer time (UTC+13); on 4 April 2027 each would have moved an hour earlier by the
local clock and thirteen captures would have started outside their own off-peak hours every night
(cards/jobs-timed-in-utc-for-nzdt-hours-fall-outside-them-in-nzst.md). `at_local` holds the wall-clock time.

A pin (`boxes = [...]`) leaves the job dark when that box dies (ruling 145: either box takes over), so each one
carries its reason on its line."""
from __future__ import annotations

import datetime as dt
import importlib
import pathlib
import re
import zoneinfo

from support.scheduler import queue as q
from support.scheduler import registry as reg
from support.scheduler.tests.test_registry import files, job, profile

NZ = zoneinfo.ZoneInfo("Pacific/Auckland")
UTC = dt.timezone.utc
SUMMER = dt.date(2026, 12, 10)     # a Thursday in NZDT (+13)
WINTER = dt.date(2027, 6, 10)      # a Thursday in NZST (+12)


def _jt(times):
    return reg.JobType(needs=None, description="", priority=1, cls="due", command=("true",), requires=(), every_s=0,
                       at_utc=(), nice=0, wanted=0, pieces=False, item_seconds=None, enabled=True,
                       at_local=tuple(times))


def test_no_job_in_the_catalogue_is_timed_in_utc():
    utc = sorted(n for n, jt in reg.load().items() if jt.at_utc)
    assert utc == [], f"timed in UTC, so April moves them an hour: {utc}; write at_local (New Zealand time)"


def test_a_local_time_is_the_same_wall_clock_hour_in_summer_and_winter():
    jt = _jt(["21:00"])
    for day, utc_hour in ((SUMMER, 8), (WINTER, 9)):
        noon = dt.datetime.combine(day, dt.time(12), tzinfo=NZ).astimezone(UTC)
        nxt = q.next_slot(jt, noon)
        assert nxt.astimezone(NZ).hour == 21 and nxt.hour == utc_hour, (day, nxt)
        assert q.slot_for(jt, nxt) == nxt and q.slot_for(jt, nxt - dt.timedelta(minutes=1)) == nxt - dt.timedelta(days=1)


def test_the_april_change_moves_nothing():
    """NZDT ends 03:00 on Sunday 4 April 2027: the run before and the run after are both at 21:00 local, 25 hours
    apart in UTC."""
    jt = _jt(["21:00"])
    before = q.next_slot(jt, dt.datetime(2027, 4, 3, 0, 0, tzinfo=UTC))
    after = q.next_slot(jt, before)
    assert before.astimezone(NZ).strftime("%d %H:%M") == "03 21:00"
    assert after.astimezone(NZ).strftime("%d %H:%M") == "04 21:00"
    assert after - before == dt.timedelta(hours=25)


def test_a_time_the_spring_change_skips_still_runs_once():
    """02:30 does not exist on Sunday 26 September 2027 (02:00 becomes 03:00): the slot still comes, once, and the
    slots stay in order across the change."""
    jt = _jt(["02:30", "21:00"])
    t, seen = dt.datetime(2027, 9, 25, 0, 0, tzinfo=UTC), []
    for _ in range(6):
        t = q.next_slot(jt, t)
        seen.append(t)
    assert seen == sorted(set(seen)) and len(seen) == 6
    assert sum(1 for s in seen if s.astimezone(NZ).date() == dt.date(2027, 9, 26) and s.astimezone(NZ).hour < 4) == 1


def test_several_local_times_a_day_and_the_clock_string():
    jt = _jt(["09:00", "21:00"])
    assert q.clock_of(jt) == "local 09:00,21:00"
    at = dt.datetime.combine(WINTER, dt.time(10), tzinfo=NZ).astimezone(UTC)
    assert q.slot_for(jt, at).astimezone(NZ).hour == 9 and q.next_slot(jt, at).astimezone(NZ).hour == 21


def test_the_catalogue_check_reads_at_local(tmp_path):
    j, p = files(tmp_path, job(needs="processor", extra='at_local = ["21:00", "25:00"]'), profile())
    assert any("at_local '25:00' is not HH:MM" in x for x in reg.problems(j, p))
    j, p = files(tmp_path, job(needs="processor", extra='at_local = "21:00"\nevery_s = 600'), profile())
    assert any("one of every_s, at_utc or at_local" in x for x in reg.problems(j, p))
    j, p = files(tmp_path, job(needs="processor", extra='at_local = "21:00"'), profile())
    jt = reg.load(j)["qv4-a"]
    assert jt.at_local == ("21:00",) and jt.timetabled and jt.daily == ("21:00",)


def _windowed():
    """(job, its local start times, its own module's off_peak) for each enabled job timed by the clock whose own
    module refuses to fetch outside a window."""
    out = []
    for name, jt in reg.load().items():
        if not (jt.enabled and jt.daily) or len(jt.command) < 3 or jt.command[1] != "-m":
            continue
        try:
            mod = importlib.import_module(jt.command[2])
        except Exception:  # noqa: BLE001 — a module that does not import is another test's failure
            continue
        if callable(getattr(mod, "off_peak", None)):
            # the companies monitor's day runs keep the backfill's hours (10 December 2026)
            hours = mod.history_off_peak if "--requests" in jt.command and hasattr(mod, "history_off_peak") else mod.off_peak
            out.append((name, jt, hours))
    return out


def test_each_windowed_job_starts_inside_its_own_hours_in_summer_and_in_winter():
    """Measured 3 November 2026: thirteen captures inside their window in NZDT and outside it in NZST. The start a
    minute after each slot, on a Thursday (the Companies Office's Wednesday maintenance aside), in both seasons."""
    found = _windowed()
    assert len(found) >= 8, [n for n, _, _ in found]
    bad = []
    for name, jt, off_peak in found:
        inside = {}
        for day in (SUMMER, WINTER):
            midnight = dt.datetime.combine(day, dt.time(0), tzinfo=NZ).astimezone(UTC)
            starts = [q.next_slot(jt, midnight)]
            for _ in range(len(jt.daily) - 1):
                starts.append(q.next_slot(jt, starts[-1]))
            inside[day] = sorted(s.astimezone(NZ).strftime("%H:%M") for s in starts
                                 if off_peak((s + dt.timedelta(minutes=1)).astimezone(NZ)))
        if inside[SUMMER] != inside[WINTER] or not inside[SUMMER]:
            bad.append(f"{name}: inside its hours at {inside[SUMMER] or 'none'} in summer, "
                       f"{inside[WINTER] or 'none'} in winter")
    assert not bad, bad


def test_a_job_held_to_one_box_says_why_on_its_line():
    """Five jobs are pinned to node2 because their files are on node2's disk; each says so. A new pin with no reason
    fails here (ruling 145; the failover plan, docs/research/failover-plan-2026-12-03.md)."""
    text = (pathlib.Path(reg.__file__).parent / "jobs.toml").read_text(encoding="utf-8")
    pins = [l for l in text.splitlines() if re.match(r"\s*boxes\s*=\s*\[", l)]
    assert pins, "the catalogue holds no pin: drop this test's floor"
    short = [l for l in pins if len(l.partition("#")[2].split()) < 6]
    assert not short, f"a pin with no reason on its line: {short}"
    pinned = sorted(n for n, jt in reg.load().items() if jt.boxes)
    assert len(pinned) == len(pins), (pinned, len(pins))
