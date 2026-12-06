"""WHAT EACH CARD HOLDS, and the model server beside the old one (plan steps
2.7, 2.9, 2.15; hard limits 23 and 25).

The worker's card manager registers this box's cards from the probe, marks
the reserved ones (the carve-out's, step 2.9: never touched), and acts on
the planner's decisions for the rest: a `load` starts the new estate's own
model server on the card with the profile's weights and settings, waits
for it to answer, READS BACK the model it says it serves (a wrong model
answering was the old estate's 13.8%), measures the load time (rule 9) and
writes the swap to the ledger with the planner's reason; a `release` or a
`drain` changes the card's lease; an `unload` stops the server.

THE SERVER IS A CHILD OF THE WORKER, not a systemd unit: the card's state
lives in the scheduler's tables and the swap ledger, the worker supervises
the process, and a worker that dies takes its servers with it (the other
box's worker then loads what the queue needs there). The binary is the
estate's own copy (`support.installer` puts it beside the old build, never
over it); until it is installed the old build's path is used read-only,
which is allowed: it is a program, not the frozen product's servers.

Ports: 8110 + card index, far from the carve-out's 8020/8032/8090 and the
product's 8300/8301.

A STANDING SERVER IS NOT A CHILD (ruling 121). Radiance serves Flash-Next on
both of node2's cards from its own unit, `qv4-radiance`, so a boot brings it
back without a worker. Its profile names the unit, the port and the number
of cards; the manager asks that port every tick, reads the model back, and
marks the cards as holding the profile when it answers with the profile's
model, or as held and reserved when it does not (starting, stopped, wrong
model). The planner sees those cards as reserved and never plans them; a
load of a standing profile, or of a view on one, is never acted on. The
standing load is recorded in the swap ledger when this worker first sees
the server answer, with the time since the unit started when it saw the
server down before (a measured load), and a `died` line when it stops.

THE NIGHT WINDOW (ruling 129) is the one time the manager touches that unit.
Inside the hours of jobs.toml `[night_window]` (22:00 to 05:45 NZDT), when
page-reader work is queued and no piece of a view on the standing profile is
running or leased, the manager stops the unit, waits until the port is down
and the cards have released the model (measured with rocm-smi), and leaves
the window's card cold; the planner then loads the page reader there and
runs the pieces. When the page queue is empty, or a text-reader or review
piece is due, or the window closes, the page reader drains (never killed),
is unloaded, the unit is started again, the model is read back on its port,
and the cards are marked standing as today. Each stop and start is a `stop`
or `start` line in the swap ledger with its reason and the measured seconds;
a start that fails is a `failed` line, an alarm and a note in the inbox for
the integrator, and the manager tries again each tick. Outside the window
the unit is never stopped or planned. A marker file under <live> records a
stop until the start, so a worker restarted in between starts the unit
again rather than leaving it down. The clock half is `night.py`.

A PAGE READER BESIDE THE FROZEN PRODUCT'S OCR SERVER (card one-page-reader-
at-a-time-while-card-0-holds-the-ocr-server, 30 October). The standing
server's other card carries the frozen product's OCR server (:8032, about
5 GB; hard limit 23: never touched) and until 30 October was held reserved
for it all night, so the page backlog ran on one card while 20 GB sat free
on the other. Now, at the stop, each such card's free memory is read
(rocm-smi, after the standing model has released) and where it covers the
page profile's measured memory plus `BESIDE_HEADROOM_GB` the card is left
cold and NOT reserved, so the planner (rule 9: a bulk job takes every free
card) loads the page reader there too; where it does not cover, the card is
reserved for the OCR server as before, and the stop line says which. Only
the window's page profile may load on such a card: the tick's eligible set
is the page jobs while the window holds, and `apply` refuses any other
profile there. A load that fails on such a card (out of memory beside the
other server) reserves that card for the rest of the night and is NOT
remembered against the profile, so the window's own card keeps reading.
What rule 25 means here is written in spec.md: a card holds one model
profile OF OURS at a time; the OCR server is another estate's program, not
a profile, and the card's memory, measured, is the only thing that says
whether a profile of ours fits beside it. The worker spreads the pieces of
a pieced job, and its concurrent rows, over every card holding the profile
(`Worker.pick_card`), not the first.

ARTHUR'S WORD (card the-night-window-is-opened-by-a-commit-not-a-command):
`python -m support.scheduler night open [--until HH:MM]` and `night close`
write `NIGHT_WORD` under <live>/scheduler/; `_inside` hears it each tick and
the stop line names who gave it. Nothing in jobs.toml moves for it.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os
import re
import signal
import subprocess
import time

from support.scheduler import LIVE
from support.scheduler import night
from support.scheduler import policy
from support.scheduler import probe as pb
from support.scheduler import queue as q
from support.scheduler import registry as reg
from support.scheduler import runs
from support import appendline
from support.recipes import serving

PORT_BASE = 8110
LOAD_TIMEOUT_S = 900          # a 21 GB load from a cold page cache takes minutes
STOP_GRACE_S = 20             # the server hangs ~45 s after TERM; 20 s then KILL (old lesson)
LOGS = os.path.join(LIVE, "scheduler", "servers")
# the night window (ruling 129)
STOP_TIMEOUT_S = 150          # the unit's TimeoutStopSec (60) and podman's own 30, then the cards' release
START_TIMEOUT_S = 330         # the unit's TimeoutStartSec (300); Radiance answered in 21.6 s on 29 October
RELEASE_SLACK_GB = 2.0        # a card has released the model when its used memory is within this of (total - the model)
NIGHT_REST_S = 900            # after a start, no new stop for this long: a page row given back for two minutes is not a new night
# one box's own (5 November 2026): the mark says THIS box's standing unit was stopped; with `live` shared over NFS
# the other box must never start its own unit on it. A mark under the old shared name is still read (night_recover).
NIGHT_MARK = os.path.join(LIVE, "scheduler", f"night-window-{os.uname().nodename}.json")
NIGHT_MARK_BEFORE = os.path.join(LIVE, "scheduler", "night-window.json")
NIGHT_WORD = os.path.join(LIVE, "scheduler", "night-word.json")    # Arthur's word: `night open` / `night close`
BESIDE_HEADROOM_GB = 2.0      # a page profile loads beside another estate's server only with this much over its measured memory
INBOX_CARDS = os.environ.get("QV4_INBOX_CARDS") or "/home/user/querynzv4-work/inbox/cards"
_CATALOGUE = object()
#: where the card manager tells a standing unit which card units it stands (`<unit>-cards.env`, read by the unit's
#: EnvironmentFile as %S/qv4/...; 7 December 2026): on the box's own disk, so it outlives a reboot
STATE_DIR = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "qv4")


def server_binary(profile_programs: dict, prefer: str = None, profile: reg.Profile = None) -> str | None:
    """The estate's own program, as profiles.toml `[server] binary` says:
    the build from source ("built"), or the copy of the old build ("copy").
    One that is missing falls back to the other; the old build itself,
    read-only, only until the installer has put either beside it. A profile
    that names its own `binary` gets that program or nothing: TeleOCR's
    conversion loads only on the patched server, and the unpatched one
    standing in for it was the 19 October failure."""
    if profile is not None and profile.binary:
        return profile_programs.get(profile.binary)
    prefer = prefer or reg.server_binary_setting()
    order = ("qv4-llama-server-built", "qv4-llama-server") if prefer == "built" else ("qv4-llama-server", "qv4-llama-server-built")
    for name in order:
        if profile_programs.get(name):
            return profile_programs[name]
    return profile_programs.get("llama-server")


def server_argv(binary: str, prof: reg.Profile, card: int, port: int, models_dir: str = None) -> list[str]:
    """The llama-server command for a profile on a card. Geometry is
    DERIVED from the profile; the alias is the model name every call will
    demand."""
    weights = prof.weight_paths(models_dir)
    argv = [binary, "-m", weights[0], "-ngl", "999", *prof.serve_flags(), "--host", "127.0.0.1", "--port", str(port),
            "--alias", prof.model, "--metrics"]
    if len(weights) > 1:
        argv += ["--mmproj", weights[1]]
    argv += list(prof.flags)
    return argv


def unit_active_seconds(unit: str) -> float | None:
    """Seconds since a user unit last became active, from systemd's own
    monotonic clock; None when it cannot say."""
    try:
        r = subprocess.run(["systemctl", "--user", "show", "-p", "ActiveEnterTimestampMonotonic", "--value", unit],
                           capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.match(r"\s*(\d+)", r.stdout or "")
    if r.returncode or not m or int(m.group(1)) == 0:
        return None
    return round(time.clock_gettime(time.CLOCK_MONOTONIC) - int(m.group(1)) / 1e6, 1)


def systemctl_user(verb: str, unit: str, timeout: float = START_TIMEOUT_S + 30) -> int:
    """`systemctl --user <verb> <unit>`: the return code, non-zero on any
    failure. `start` and `stop` block until the unit is up or gone (the unit
    is Type=notify), so the measured seconds around a call are real."""
    try:
        r = subprocess.run(["systemctl", "--user", verb, unit], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return -1
    return r.returncode


# the reservation written on a `cards` row whose card the probe no longer lists (card
# the-probe-lists-the-processor-s-own-graphics-as-a-card): never planned; cleared when the card is listed again
STALE_WHY = ("the probe does not list this card: the row was written from a device that has gone "
             "(card the-probe-lists-the-processor-s-own-graphics-as-a-card)")


#: how long a standing server that was answering may give no answer before its cards are marked dead (1 November 2026)
STANDING_GRACE_S = 180.0
#: the watchdog (1 November 2026, Arthur: the cards working 95% of the time): a standing server dead this long while its
#: unit still runs and model work waits is restarted, and again no sooner than WATCH_RETRY_S after
WATCH_AFTER_S = 120.0
WATCH_RETRY_S = 900.0
#: one sample of the cards a minute (scheduler.card_samples): whether any card had work
SAMPLE_EVERY_S = 60.0
SAMPLES_DDL = """
CREATE TABLE IF NOT EXISTS {s}.card_samples (
    at                timestamptz NOT NULL DEFAULT now(),
    box               text NOT NULL,
    working           boolean,          -- a request in flight on a standing server, or a card held by a job; NULL = no answer
    standing          text,             -- the standing profile answering, if any
    requests_running  int,
    requests_waiting  int,
    cards_held        int,              -- cards a (non-standing) job holds
    model_work_queued int,              -- items of model-profile jobs waiting
    note              text,
    PRIMARY KEY (box, at)
);
"""

class Server:
    def __init__(self, proc: subprocess.Popen, prof: reg.Profile, card: int, port: int, started: float):
        self.proc, self.prof, self.card, self.port, self.started = proc, prof, card, port, started


class Manager:
    """One per worker. Pure decisions come from `policy.plan`; this performs
    them on this box's cards and keeps the `cards` table true."""

    def __init__(self, *, popen=None, ask=None, models_dir: str = None, log=None, reservations: list = None,
                 active_seconds=None, window=_CATALOGUE, systemctl=None, read_cards=None, clock=None, sleep=None,
                 mark: str = None, inbox: str = None, word: str = None, schedule=_CATALOGUE, state_dir: str = None):
        self.popen = popen or subprocess.Popen
        self.ask = ask or pb.ask_server
        self.models_dir = models_dir
        self.reservations = reservations if reservations is not None else reg.reservations()
        # the night window (ruling 129): the window from the catalogue, and what acting on it needs, all injectable
        self.window: night.Window | None = reg.night_window() if window is _CATALOGUE else window
        # the standing schedule (Arthur, 26 November 2026): which standing server this box stands at each hour
        self.schedule: night.Schedule | None = reg.standing_schedule() if schedule is _CATALOGUE else schedule
        self.standing_now: str | None = None         # the standing profile this box stands (schedule only)
        self.shift_state: str | None = None          # None | draining | starting: a swap of standing server under way
        self.shift_from: str | None = None
        self.shift_retry_at = 0.0
        # a standing server on fewer cards (jobs.toml [[standing.cards]]; Arthur, 7 December 2026)
        self.cards_state: str | None = None          # None | draining: a card unit about to stop for the planner
        self.cards_retry_at = 0.0
        self.state_dir = state_dir or STATE_DIR
        # the serving id of each server by (port, profile) (support.recipes.serving; Arthur, 26 November 2026: the
        # reader configuration recorded against the records it produces); a spawned server's at its load, a standing
        # server's the first time a piece asks, dropped when the card's server changes
        self.serving_ids: dict[tuple[int, str], str] = {}
        self.systemctl = systemctl or systemctl_user
        self.read_cards = read_cards or pb.cards
        self.clock = clock or time.monotonic
        self.sleep = sleep or time.sleep
        self.mark = mark or NIGHT_MARK
        self.word = word or NIGHT_WORD
        self.inbox = inbox or INBOX_CARDS
        self.night_state = "standing"                # standing | page | closing | restarting
        self.night_reason: str | None = None
        self.night_page_cards: list[int] = []        # the cards the page reader may load on tonight (the window's, then any beside)
        self.night_beside_cards: list[int] = []      # of those, the cards another estate's server also sits on
        self.night_hold_cards: list[int] = []        # the cards held reserved for the frozen product's OCR server
        self.night_word_said: str | None = None      # the word as last logged
        self.night_since: dt.datetime | None = None  # when the unit was stopped (the marker's `since`)
        self.night_rest_until = 0.0                  # epoch seconds before which no new stop is attempted
        self.night_alarmed = False                   # one alarm and one note per failed-start episode
        self.night_logged: set[str] = set()          # lines said once per state
        self.servers: dict[int, Server] = {}
        self.round_done: frozenset = frozenset()
        self.holder_since: dict[int, float] = {}
        self.failed_loads: dict[str, tuple] = {}     # profile → the box's programs when its load failed here
        self.active_seconds = active_seconds or unit_active_seconds
        self.standing_seen: dict[str, bool] = {}     # standing profile → answering at the last look (absent: not yet looked)
        self.standing_quiet: dict[str, float] = {}    # standing profile → when it first failed to answer, while it was up
        self.standing_died_at: dict[str, float] = {}  # standing profile → when mark_standing found it dead (not a deliberate stop)
        self.watch_restarted_at: dict[str, float] = {}
        self.sampled_at: float | None = None
        self.samples_ready = False
        self.skipped_loads: set[str] = set()         # standing profiles a planned load was refused for, logged once
        self.log = log
        self.worker = None

    # ── registration ─────────────────────────────────────────────────────────

    def start(self, worker) -> None:
        self.worker = worker
        self.log = self.log or worker.log
        self.register_cards(worker)
        self.standing_recover(worker)
        self.night_recover(worker)

    def register_cards(self, worker) -> None:
        """This box's cards, from the probe. A card this worker did not load
        is cold to it: a server left by an earlier worker is a stray (it
        answers on the card's port) and is reported, never adopted."""
        reserved = {r.key: r for r in self.reservations}
        live_others = {w["name"] for w in q.workers(worker.conn, worker.schema)
                       if w["name"] != worker.name and w["state"] == "up"
                       and (q.utcnow() - w["last_seen"]).total_seconds() < worker.alarm_after_s}
        owned_by_other = {c["card"]: c["worker"] for c in q.cards(worker.conn, worker.schema, worker.box)
                          if c["worker"] in live_others and not c["reserved"]}
        held_why = {c["card"]: c["reserved_why"] for c in q.cards(worker.conn, worker.schema, worker.box) if c["reserved"]}
        for c in worker.profile.get("cards") or []:
            key = f"{worker.box}:{c['index']}"
            if c["index"] in owned_by_other:
                # two workers on one box (the rehearsal): the first to register manages the card; the
                # other runs jobs on its profile but never loads or unloads there
                self.log(f"card {c['index']}: managed by {owned_by_other[c['index']]}; this worker runs jobs on it but does not place")
                continue
            fields = dict(memory_total_gb=c["memory_total_gb"], memory_used_gb=c["memory_used_gb"], product=c.get("product"),
                          worker=worker.name, profile=None, port=None, pid=None, holder=None, holder_since=None, draining=False,
                          slots=None, slots_busy=None)
            if key in reserved:
                fields.update(reserved=True, reserved_why=reserved[key].why)
            elif self.retired_standing_hold(worker, held_why.get(c["index"])):
                # a hold written for a standing server since taken out of profiles.toml (1 November 2026: both cards
                # held all night for a Radiance no longer there); any other reservation in the table stands
                fields.update(reserved=False, reserved_why=None)
                self.log(f"card {c['index']}: cleared a hold for a standing server no longer in profiles.toml: "
                         f"{held_why.get(c['index'])}")
            if key not in reserved and c["index"] not in self.servers:
                stray = self.ask(PORT_BASE + c["index"])
                if stray["healthy"]:
                    self.log(f"card {c['index']}: a stray server answers on :{PORT_BASE + c['index']} ({stray['served']!r}); "
                             f"not adopted, this worker will not use that port until it is gone")
                    q.record_swap(worker.conn, worker.schema, worker.box, c["index"], "stray", "a server this worker did not start "
                                  "answers on the card's port", served_model=stray["served"], by_worker=worker.name, ok=False)
            q.upsert_card(worker.conn, worker.schema, worker.box, c["index"], **fields)
        self.reconcile_listing(worker)
        self.mark_standing(worker)

    @staticmethod
    def retired_standing_hold(worker, why) -> bool:
        """`why` is mark_standing's hold for a standing profile that profiles.toml no longer has as standing."""
        m = re.match(r"\S+ holds this card for (\S+);", why or "")
        if not m:
            return False
        p = worker.profiles.get(m.group(1))
        return p is None or not p.standing

    def reconcile_listing(self, worker) -> None:
        """Keep the `cards` rows true to the probe's listing. A row whose card
        the probe no longer lists is reserved with `STALE_WHY`, so the planner
        never loads there (30 October: the processor's own graphics was listed
        for one tick, its row stayed, and the page reader ran on the
        processor); that reservation, and only that one, is cleared when the
        card is listed again. A failed probe (None) is not data and marks
        nothing. Another live worker's cards are left alone."""
        listed = worker.profile.get("cards")
        if listed is None:
            return
        idx = {c["index"] for c in listed}
        fixed = {r.key for r in self.reservations}
        live_others = {w["name"] for w in q.workers(worker.conn, worker.schema)
                       if w["name"] != worker.name and w["state"] == "up"
                       and (q.utcnow() - w["last_seen"]).total_seconds() < worker.alarm_after_s}
        for row in q.cards(worker.conn, worker.schema, worker.box):
            if row["worker"] in live_others and not row["reserved"]:
                continue
            if row["card"] not in idx and row["reserved_why"] != STALE_WHY:
                self.log(f"card {row['card']}: not listed by the probe ({row['product']!r}, {row['memory_total_gb']} GB)"
                         f"{'; the hand reservation is replaced' if row['reserved'] else ''}; the row is reserved so it is "
                         f"never planned")
                q.upsert_card(worker.conn, worker.schema, worker.box, row["card"], reserved=True, reserved_why=STALE_WHY,
                              worker=worker.name)
            elif row["card"] in idx and row["reserved_why"] == STALE_WHY and f"{worker.box}:{row['card']}" not in fixed:
                self.log(f"card {row['card']}: listed by the probe again; the stale reservation is cleared")
                q.upsert_card(worker.conn, worker.schema, worker.box, row["card"], reserved=False, reserved_why=None,
                              worker=worker.name)

    # ── standing servers (ruling 121) ────────────────────────────────────────

    def standing_profiles(self, worker) -> list[reg.Profile]:
        """The standing servers this box runs: the profile's program is here; under a schedule, only the one this box
        stands now (the others share its port and are stopped)."""
        progs = worker.profile.get("programs") or {}
        out = [p for p in worker.profiles.values() if p.standing and progs.get(p.binary)]
        if self.schedule is None:
            return out
        return [p for p in out if p.name == self.standing_now]

    def standing_recover(self, worker, now: dt.datetime = None) -> None:
        """Which scheduled standing server this box stands, at the worker's start: the one whose model answers on its
        port, else the one due now (the shift tick then starts it)."""
        if self.schedule is None:
            return
        progs = worker.profile.get("programs") or {}
        for name in sorted(self.schedule.profiles()):
            p = worker.profiles.get(name)
            if p is None or not p.standing or not progs.get(p.binary):
                continue
            a = self.ask(p.port)
            if a["healthy"] and a["served"] == p.model:
                self.standing_now = name
                self.log(f"standing: {p.unit} answers with {p.model} on :{p.port}; this box stands {name}")
                return
        self.standing_now = self.schedule.due(worker.box, now or dt.datetime.now(dt.timezone.utc))
        self.log(f"standing: no scheduled server answers; this box stands {self.standing_now} (due now)")

    def shift_tick(self, worker, now: dt.datetime, demands: dict) -> None:
        """At a shift's edge (jobs.toml [standing]): stop giving the outgoing server's views new pieces (its cards
        draining), wait for this box's pieces of them to finish, stop its unit until the cards release it, start the
        due one and read its model back. Each stop and start is a swap-ledger line (hard limit 25). A pause of the
        page reader's window (night_state not standing) holds the shift until it is over."""
        if self.schedule is None or self.night_state != "standing" or self.standing_now is None:
            return
        due = self.schedule.due(worker.box, now)
        progs = worker.profile.get("programs") or {}
        new, old = worker.profiles.get(due), worker.profiles.get(self.shift_from or self.standing_now)
        if new is None or not new.standing or not progs.get(new.binary) or old is None:
            return
        if self.shift_state is None:
            if due == self.standing_now:
                return
            self.shift_state, self.shift_from = "draining", self.standing_now
            self.night_logged.discard("shift-wait")
            self.log(f"standing: {due} is due on {worker.box}; {old.name}'s cards drain, then {old.unit} stops")
        idx = sorted(c["index"] for c in worker.profile.get("cards") or []
                     if f"{worker.box}:{c['index']}" not in {r.key for r in self.reservations})[
            :max(self.stand_count(worker, old), self.stand_count(worker, new))]
        if self.shift_state == "draining":
            for card in idx:
                q.upsert_card(worker.conn, worker.schema, worker.box, card, draining=True)
            views = self._views(worker, old.name)
            with worker.lock:
                running = sorted(r.jt.name for r in worker.running.values() if r.jt.profile in views)
            if running:
                self._once("shift-wait", f"standing: {old.name} drains; {running[0]} still has pieces in flight here")
                return
            before = self.read_cards()
            t0 = self.clock()
            rc = self.systemctl("stop", old.unit)
            released = self._wait_released(old, idx, before=before)
            secs = round(self.clock() - t0, 1)
            why = f"standing schedule: {due} is due on {worker.box}; {old.unit} stopped for {new.unit}"
            for card in idx:
                q.record_swap(worker.conn, worker.schema, worker.box, card, "stop", why, from_profile=old.name,
                              by_worker=worker.name, ok=rc == 0 and released,
                              detail=f"systemctl stop exit {rc}; released in {secs}s" if released else
                              f"systemctl stop exit {rc}; not released after {secs}s")
                q.upsert_card(worker.conn, worker.schema, worker.box, card, profile=None, port=None, pid=None,
                              holder=None, draining=False, slots=None, slots_busy=None, reserved=True,
                              reserved_why=f"standing schedule: {old.unit} stopped, {new.unit} starting", worker=worker.name)
            self.standing_seen.pop(old.name, None)
            self.standing_quiet.pop(old.name, None)
            self.standing_died_at.pop(old.name, None)
            if not released:
                self.log(f"standing: {old.unit} stopped (exit {rc}) but the cards had not released it after {secs}s; "
                         f"{new.unit} waits a tick")
                self.shift_state = "starting"
                self.shift_retry_at = self.clock() + 60
                return
            self.shift_state = "starting"
        if self.shift_state == "starting":
            if self.clock() < self.shift_retry_at:
                return
            t0 = self.clock()
            rc = self.systemctl("restart", new.unit)     # restart, not start: a unit left active under an older file
            self.serving_ids.pop((new.port, new.name), None)   # the unit may run a newer file than when last asked
            served = self._wait_standing(new)
            secs = round(self.clock() - t0, 1)
            ok = served == new.model
            for card in idx[:self.stand_count(worker, new)]:
                q.record_swap(worker.conn, worker.schema, worker.box, card, "load",
                              f"standing schedule: {new.unit} serves {new.model} on :{new.port} across "
                              f"{self.stand_count(worker, new)} card(s)",
                              from_profile=self.shift_from, to_profile=new.name, by_worker=worker.name,
                              load_seconds=secs if ok else None, served_model=served, ok=ok,
                              detail=f"systemctl restart exit {rc}; {served!r} read back in {secs}s")
            if not ok:
                self.shift_retry_at = self.clock() + 120
                self.log(f"standing: {new.unit} did not answer with {new.model} (exit {rc}, {served!r} after {secs}s); "
                         f"tried again in two minutes")
                return
            self.log(f"standing: {worker.box} stands {new.name} ({new.unit}, {secs}s); {self.shift_from} stopped")
            self.standing_now, self.shift_state, self.shift_from = new.name, None, None
            self.standing_seen[new.name] = True      # the load is recorded above; mark_standing marks the cards

    def standing_cards(self, worker, prof: reg.Profile) -> list[int]:
        return [i for i in self._box_cards(worker) if i not in self.servers][:self.stand_count(worker, prof)]

    def _box_cards(self, worker) -> list[int]:
        reserved = {r.key for r in self.reservations}
        return sorted(c["index"] for c in worker.profile.get("cards") or [] if f"{worker.box}:{c['index']}" not in reserved)

    # ── a standing server on fewer cards (Arthur, 7 December 2026: "run it on one gpu") ───────────────────────────

    def stand_count(self, worker, prof) -> int:
        """The cards this box stands `prof` on: jobs.toml [[standing.cards]] for the box, when the profile is one
        server a card (card_unit); else all its cards."""
        n = self.schedule.cards_for(worker.box) if self.schedule is not None else None
        if n is None or not getattr(prof, "card_unit", None):
            return prof.cards
        return max(1, min(prof.cards, n))

    def cards_env_path(self, prof) -> str:
        stem = prof.unit[:-len(".service")] if prof.unit.endswith(".service") else prof.unit
        return os.path.join(self.state_dir, f"{stem}-cards.env")

    def _write_cards_env(self, prof, units: list[str] | None) -> None:
        """Tell the unit which card units its next start brings up: the file when it stands on fewer cards, none
        (the unit's own default, every card) when it stands on all. Written only when it changes."""
        path = self.cards_env_path(prof)
        want = f"QV4_STANDING_CARDS={' '.join(units)}\n" if units else None
        try:
            with open(path, encoding="utf-8") as f:
                have = f.read()
        except OSError:
            have = None
        if have == want:
            return
        try:
            if want is None:
                os.remove(path)
            else:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path + ".tmp", "w", encoding="utf-8") as f:
                    f.write(want)
                os.replace(path + ".tmp", path)
            self.night_logged.discard("cards-env")
            self.log(f"standing cards: {path} " + (f"names {' '.join(units)}" if units else "removed (every card)"))
        except OSError as e:
            self._once("cards-env", f"standing cards: {path} not written: {type(e).__name__}: {e}")

    def _card_busy(self, worker, card: int) -> str | None:
        """A job running here on the profile the worker loaded on `card`."""
        s = self.servers.get(card)
        if s is None:
            return None
        with worker.lock:
            running = sorted(r.jt.name for r in worker.running.values() if r.jt.profile == s.prof.name)
        return running[0] if running else None

    def _wait_card(self, prof, card: int, timeout: float = START_TIMEOUT_S) -> str | None:
        t0, last = self.clock(), None
        while True:
            a = self.ask(prof.card_port + card)
            if a["healthy"] and a["served"] == prof.model:
                return a["served"]
            last = a["served"] or last
            if self.clock() - t0 >= timeout:
                return last
            self.sleep(2)

    def cards_tick(self, worker) -> None:
        """jobs.toml [[standing.cards]] (Arthur, 7 December 2026): a box stands its standing server on its first n
        cards. A card past n: the server's cards drain (its views start no new piece here), then that card's own unit
        stops and the card is left free and NOT reserved, so the planner's rules place a profile on it. A card within
        n whose unit is down (the line removed): the profile the planner put there finishes its pieces, is unloaded,
        and the card's unit starts and is read back. Each stop, unload and start is a swap-ledger line (hard limit
        25). Acts only while the box stands the server as scheduled and its proxy unit runs: a stopped unit is never
        started here."""
        if self.schedule is None or self.shift_state is not None or self.night_state != "standing" or self.standing_now is None:
            return
        prof = worker.profiles.get(self.standing_now)
        progs = worker.profile.get("programs") or {}
        if prof is None or not prof.standing or not getattr(prof, "card_unit", None) or not progs.get(prof.binary):
            return
        idx = self._box_cards(worker)[:prof.cards]
        n = self.stand_count(worker, prof)
        keep, free = idx[:n], idx[n:]
        unit = {k: prof.card_unit.format(card=k) for k in idx}
        self._write_cards_env(prof, [unit[k] for k in keep] if free else None)
        if self.systemctl("is-active", prof.unit) != 0:
            self.cards_state = None
            return
        cfg = f"jobs.toml [[standing.cards]]: {worker.box} stands {prof.name} on {n} of its {prof.cards} card(s)"
        up = [k for k in free if self.systemctl("is-active", unit[k]) == 0]
        if up:
            if self.cards_state is None:
                self.cards_state = "draining"
                self.night_logged.discard("cards-wait")
                self.log(f"standing cards: {cfg}; {prof.name}'s cards drain, then {', '.join(unit[k] for k in up)} stops")
            for card in idx:
                if card not in self.servers:
                    q.upsert_card(worker.conn, worker.schema, worker.box, card, draining=True)
            views = self._views(worker, prof.name)
            with worker.lock:
                running = sorted(r.jt.name for r in worker.running.values() if r.jt.profile in views)
            if running:
                self._once("cards-wait", f"standing cards: {prof.name} drains; {running[0]} still has pieces in flight here")
                return
            for k in up:
                rc = self.systemctl("stop", unit[k])
                q.record_swap(worker.conn, worker.schema, worker.box, k, "stop",
                              f"{cfg}; {unit[k]} stopped, the card is free for the planner", from_profile=prof.name,
                              by_worker=worker.name, ok=rc == 0, detail=f"systemctl stop exit {rc}")
                q.upsert_card(worker.conn, worker.schema, worker.box, k, profile=None, port=None, pid=None, holder=None,
                              draining=False, slots=None, slots_busy=None, reserved=False, reserved_why=None,
                              worker=worker.name)
                runs.placement(f"{worker.box}:{k}", "stop", None, cfg, prof.name)
                self.log(f"standing cards: card {k}: {unit[k]} stopped (exit {rc}); the card is free for the planner")
            for k in keep:
                q.upsert_card(worker.conn, worker.schema, worker.box, k, draining=False)
            self.cards_state = None
            return
        self.cards_state = None
        rows = {c["card"]: c for c in q.cards(worker.conn, worker.schema, worker.box)}
        for k in free:
            # stopped before this worker looked (a reboot, an earlier worker): the row must not say the server holds it
            if k not in self.servers and (rows.get(k) or {}).get("profile") == prof.name:
                q.upsert_card(worker.conn, worker.schema, worker.box, k, profile=None, port=None, pid=None, holder=None,
                              draining=False, slots=None, slots_busy=None, reserved=False, reserved_why=None,
                              worker=worker.name)
        if self.clock() < self.cards_retry_at:
            return
        for k in keep:
            if self.systemctl("is-active", unit[k]) == 0:
                continue
            s = self.servers.get(k)
            if s is not None:
                busy = self._card_busy(worker, k)
                q.upsert_card(worker.conn, worker.schema, worker.box, k, reserved=True,
                              reserved_why=f"{cfg}: {unit[k]} returns to this card once {s.prof.name} is unloaded")
                if busy:
                    self._once(f"cards-back-{k}", f"standing cards: card {k} returns to {prof.name} once {busy} "
                                                  f"finishes its pieces on {s.prof.name}")
                    continue
                self.unload(worker, k, f"{cfg}: {unit[k]} returns to the card")
            t0 = self.clock()
            rc = self.systemctl("start", unit[k])
            served = self._wait_card(prof, k)
            secs = round(self.clock() - t0, 1)
            ok = served == prof.model
            q.record_swap(worker.conn, worker.schema, worker.box, k, "load",
                          f"{cfg}; {unit[k]} serves {prof.model} on :{prof.card_port + k} behind {prof.unit}",
                          to_profile=prof.name, by_worker=worker.name, load_seconds=secs if ok else None,
                          served_model=served, ok=ok, detail=f"systemctl start exit {rc}; {served!r} read back in {secs}s")
            self.night_logged.discard(f"cards-back-{k}")
            if not ok:
                self.cards_retry_at = self.clock() + 120
                q.upsert_card(worker.conn, worker.schema, worker.box, k, profile=None, port=None, pid=None, holder=None,
                              draining=False, slots=None, slots_busy=None, reserved=True,
                              reserved_why=f"{cfg}: {unit[k]} started (exit {rc}) but did not answer with {prof.model}; "
                                           f"tried again in two minutes")
                self.log(f"standing cards: card {k}: {unit[k]} did not answer with {prof.model} ({served!r}); "
                         f"tried again in two minutes")
                return
            q.upsert_card(worker.conn, worker.schema, worker.box, k, profile=prof.name, port=prof.port, pid=None,
                          holder=None, draining=False, slots=prof.slots, slots_busy=None, reserved=False,
                          reserved_why=None, worker=worker.name)
            runs.placement(f"{worker.box}:{k}", "standing", None, cfg, prof.name)
            self.log(f"standing cards: card {k}: {unit[k]} answers with {prof.model} ({secs}s); {prof.name} stands on it again")

    def mark_standing(self, worker) -> None:
        """Read each standing server's model back and mark its cards."""
        if self.shift_state is not None or self.cards_state is not None:
            return                    # a scheduled swap holds the cards; shift_tick (or cards_tick) marks them
        for prof in self.standing_profiles(worker):
            if self.night_holds(prof.name):
                continue              # the night window holds its cards; night_tick marks them (ruling 129)
            a = self.ask(prof.port)
            up = bool(a["healthy"]) and a["served"] == prof.model
            was = self.standing_seen.get(prof.name)
            if up:
                self.standing_quiet.pop(prof.name, None)
                self.standing_died_at.pop(prof.name, None)
            elif was is True and not a["served"]:
                # a server that was up and now gives no answer at all may be in one of its pauses (Radiance stops logging
                # and answering for 20 s and more under load, 1 November 2026: 13 false deaths on 31 October, and the
                # card marked dead from 16:00 to 21:25 while it answered thousands of requests). It is dead only after
                # STANDING_GRACE_S of silence; a wrong model answering is never a pause
                first = self.standing_quiet.setdefault(prof.name, self.clock())
                if self.clock() - first < STANDING_GRACE_S:
                    continue
            idx = self.standing_cards(worker, prof)
            for card in idx:
                if up:
                    q.upsert_card(worker.conn, worker.schema, worker.box, card, profile=prof.name, port=prof.port, pid=None,
                                  holder=None, draining=False, slots=prof.slots, slots_busy=None, reserved=False,
                                  reserved_why=None, worker=worker.name)
                else:
                    why = (f"{prof.unit} holds this card for {prof.name}; it answers on :{prof.port} with {a['served']!r}, "
                           f"not {prof.model!r}" if a["served"] else f"{prof.unit} holds this card for {prof.name}; "
                           f"not answering on :{prof.port}")
                    if self.night_state == "restarting" and self.window and prof.name == self.night_standing():
                        why += "; it did not start again after the night window (ruling 129); the worker tries again each tick"
                    q.upsert_card(worker.conn, worker.schema, worker.box, card, profile=None, port=None, pid=None, holder=None,
                                  draining=False, slots=None, slots_busy=None, reserved=True, reserved_why=why,
                                  worker=worker.name)
            if up and was is not True:
                seconds = self.active_seconds(prof.unit) if was is False else None
                for card in idx:
                    q.record_swap(worker.conn, worker.schema, worker.box, card, "load",
                                  f"standing: {prof.unit} serves {prof.model} on :{prof.port} across {len(idx)} card(s)",
                                  to_profile=prof.name, by_worker=worker.name, load_seconds=seconds, served_model=a["served"],
                                  ok=True, detail="seen answering after it was down" if was is False else "seen answering")
                runs.placement(",".join(f"{worker.box}:{c}" for c in idx), "standing", None, f"{prof.unit} answering", prof.name)
                self.log(f"cards {idx}: {prof.name} answering on :{prof.port} ({prof.unit})"
                         + (f", {seconds:.0f}s after the unit started" if seconds is not None else ""))
            elif not up and was is True:
                for card in idx:
                    q.record_swap(worker.conn, worker.schema, worker.box, card, "died",
                                  f"standing: {prof.unit} stopped answering with {prof.model}", from_profile=prof.name,
                                  by_worker=worker.name, served_model=a["served"], ok=False)
                self.log(f"cards {idx}: {prof.name} not answering on :{prof.port}; held for {prof.unit}")
                self.standing_died_at[prof.name] = self.clock()
            self.standing_seen[prof.name] = up

    # ── the tick ─────────────────────────────────────────────────────────────

    def held(self, worker, now_s: float) -> list[policy.Held]:
        out = []
        for c in q.cards(worker.conn, worker.schema, worker.box):
            if c["worker"] != worker.name and not c["reserved"]:
                continue                      # another worker's card on this box
            if c["reserved"] or (c["profile"] in worker.profiles and worker.profiles[c["profile"]].standing):
                # a fixed reservation, or a standing server's card: never planned
                out.append(policy.Held(f"{worker.box}:{c['card']}", None, reserved=True, loaded=c["profile"]))
                continue
            in_flight = 0
            if c["card"] in self.servers and c["port"]:
                a = self.ask(c["port"])
                if a["total"]:
                    in_flight = a["total"] - max(a["free"], 0)
            # a job this worker is running against the card's profile is in flight whether or not
            # it has a request open at this instant: the card is not swapped under it; a pieced row
            # counts its pieces in flight (31 October), at least one
            with worker.lock:
                busy_jobs = sum(max(1, getattr(r, "in_flight", 0)) for r in worker.running.values()
                                if r.jt.profile and r.jt.profile == c["profile"])
            in_flight = max(in_flight, busy_jobs)
            out.append(policy.Held(f"{worker.box}:{c['card']}", c["holder"], since=self.holder_since.get(c["card"], now_s),
                                   draining=bool(c["draining"]), in_flight=in_flight, loaded=c["profile"]))
        return out

    @staticmethod
    def _programs_key(worker) -> tuple:
        return tuple(sorted((k, v or None) for k, v in (worker.profile.get("programs") or {}).items()))

    def claimable(self, worker) -> set[str]:
        """The job types this box could ever claim: enabled, every required
        program present (the probe's eligibility, the same test the worker's
        claim applies), and not on a profile whose load failed here while the
        box's programs have been as they are now. The planner sees no other
        demand, so rule 6 never discards a working profile for a row nobody
        here may take (19 October: three swaps for TeleOCR's row 74)."""
        key = self._programs_key(worker)
        progs = worker.profile.get("programs") or {}
        out = set()
        for jt in worker.registry.values():
            if not jt.enabled or pb.missing_programs(worker.profile, jt.requires):
                continue
            if jt.profile and self.failed_loads.get(jt.profile) == key:
                continue
            prof = reg.server_of(worker.profiles, jt.profile) if jt.profile in worker.profiles else None
            if prof is not None and prof.binary and not progs.get(prof.binary):
                continue                  # its profile's own server is not on this box
            out.add(jt.name)
        return out

    # ── the cards' working time (1 November 2026) ─────────────────────────────

    def model_work(self, worker, demands: dict) -> int:
        """Items of model-profile jobs waiting (queued, or pieces left on leased rows)."""
        return sum(int(getattr(d, "depth", 0) or 0) for job, d in (demands or {}).items()
                   if job in worker.registry and worker.registry[job].profile)

    def watchdog(self, worker, demands: dict) -> None:
        """Restart a standing server that mark_standing found dead WATCH_AFTER_S ago, when its unit still runs (a hang,
        not a deliberate stop: a stopped unit is never started here), the night window does not hold it and model work
        waits. Every restart is a swap-ledger line (hard limit 25)."""
        for prof in self.standing_profiles(worker):
            died = self.standing_died_at.get(prof.name)
            if died is None or self.night_holds(prof.name) or self.clock() - died < WATCH_AFTER_S:
                continue
            last = self.watch_restarted_at.get(prof.name)
            if last is not None and self.clock() - last < WATCH_RETRY_S:
                continue
            waiting = self.model_work(worker, demands)
            if not waiting or self.systemctl("is-active", prof.unit) != 0:
                continue
            silent = round(self.clock() - died + STANDING_GRACE_S)
            self.watch_restarted_at[prof.name] = self.clock()
            rc = self.systemctl("restart", prof.unit)
            for card in self.standing_cards(worker, prof):
                q.record_swap(worker.conn, worker.schema, worker.box, card, "start",
                              f"watchdog: {prof.unit} silent about {silent} s with its unit running and {waiting} model "
                              f"item(s) waiting; restarted", from_profile=prof.name, to_profile=prof.name,
                              by_worker=worker.name, ok=rc == 0, detail=f"systemctl restart exit {rc}")
            self.log(f"watchdog: {prof.unit} restarted after about {silent} s of silence (exit {rc})")

    def sample(self, worker, demands: dict) -> None:
        """One row a minute in card_samples: whether any card on this box had work. A standing server is working when
        it reports a request in flight; a card a job holds is working. A server in one of its pauses gives no metrics:
        the row records working NULL, and the report reads it as the row before it."""
        if self.sampled_at is not None and self.clock() - self.sampled_at < SAMPLE_EVERY_S:
            return
        self.sampled_at = self.clock()
        running = waiting = None
        standing = None
        for prof in self.standing_profiles(worker):
            if not self.standing_seen.get(prof.name) and prof.name not in self.standing_quiet:
                continue
            standing = prof.name
            text = pb.get(f"http://127.0.0.1:{prof.port}/metrics", timeout=5.0)
            if text:
                running = sum(int(float(x)) for x in re.findall(r"^vllm:num_requests_running\{[^}]*\}\s+(\S+)", text, re.M))
                waiting = sum(int(float(x)) for x in re.findall(r"^vllm:num_requests_waiting\{[^}]*\}\s+(\S+)", text, re.M))
        try:
            held = sum(1 for c in q.cards(worker.conn, worker.schema, worker.box)
                       if c.get("holder") and not c.get("reserved"))
        except Exception:  # noqa: BLE001 — a sample is a measurement, never a reason for the tick to fail
            held = None
        working = True if (running or held) else (False if running == 0 or (standing is None and held == 0) else None)
        try:
            if not self.samples_ready:
                worker.conn.execute(SAMPLES_DDL.format(s=worker.schema))
                self.samples_ready = True
            worker.conn.execute(
                f"INSERT INTO {worker.schema}.card_samples (box, working, standing, requests_running, requests_waiting, "
                f"cards_held, model_work_queued) VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING",
                (worker.box, working, standing, running, waiting, held, self.model_work(worker, demands)))
        except Exception as e:  # noqa: BLE001
            self.log(f"card sample not written: {type(e).__name__}: {str(e)[:120]}")

    def tick(self, worker, now) -> None:
        now_s = now.timestamp()
        self._reap_dead_servers(worker)
        self.reconcile_listing(worker)
        demands = q.demands(worker.conn, worker.schema, worker.registry, now=now)
        self.night_tick(worker, now, demands)
        self.shift_tick(worker, now, demands)
        self.cards_tick(worker)
        self.mark_standing(worker)
        self.watchdog(worker, demands)
        self.sample(worker, demands)
        measured = q.measured_load_seconds(worker.conn, worker.schema)
        profiles = {n: (p if p.load_seconds is not None or n not in measured else
                        reg.Profile(**{**p.__dict__, "load_seconds": measured[n]})) for n, p in worker.profiles.items()}
        held = self.held(worker, now_s)
        if not held:
            return
        eligible = self.claimable(worker)
        if self.night_state == "page":
            eligible &= self._jobs_on(worker, {self.window.profile})     # the window's card is for the page reader
        elif self.night_state == "closing":
            eligible -= self._jobs_on(worker, {self.window.profile})     # nothing new is placed while it drains
        decisions, self.round_done = policy.plan(now=now_s, held=held, queues=demands, registry=worker.registry,
                                                 profiles=profiles, rules=worker.rules, round_done=self.round_done,
                                                 eligible=eligible)
        for d in decisions:
            self.apply(worker, d, now_s)
        if self.night_state == "closing":
            # a release above clears the flag, and the worker claims after this tick: the page cards stay draining
            # until the page reader is unloaded, so a piece given back is not claimed again on them
            for card in self.night_page_cards:
                q.upsert_card(worker.conn, worker.schema, worker.box, card, draining=True)

    def _reap_dead_servers(self, worker) -> None:
        for card, s in list(self.servers.items()):
            if s.proc.poll() is not None:
                self.log(f"card {card}: the server for {s.prof.name} exited ({s.proc.returncode}); card is cold")
                runs.placement(f"{worker.box}:{card}", "died", None, f"server exited {s.proc.returncode}", s.prof.name)
                q.record_swap(worker.conn, worker.schema, worker.box, card, "died", f"server exited {s.proc.returncode}",
                              from_profile=s.prof.name, by_worker=worker.name, ok=False)
                q.upsert_card(worker.conn, worker.schema, worker.box, card, profile=None, port=None, pid=None, holder=None,
                              draining=False, slots=None, slots_busy=None)
                self.serving_ids.pop((s.port, s.prof.name), None)
                del self.servers[card]

    # ── the serving record (support.recipes.serving) ─────────────────────────

    def serving_for(self, worker, prof: reg.Profile, port: int) -> str:
        """The serving id a reading made on `port` carries: the server's record hashed and appended to the servings
        ledger. A standing server's is worked out the first time a piece asks; one that cannot be worked out says
        so ("unmeasured: why") and is asked again next time, never passed as a known serving."""
        key = (port, prof.name)
        sid = self.serving_ids.get(key)
        if sid and not sid.startswith(serving.UNMEASURED):
            return sid
        if prof.standing:
            sid = self._serving_record(lambda: serving.standing(prof, box=worker.box, models_dir=self.models_dir),
                                       worker.box, prof.name)
        else:
            sid = sid or f"{serving.UNMEASURED}: no record of the server on :{port}"
        self.serving_ids[key] = sid
        return sid

    def _serving_record(self, build, box: str, name: str) -> str:
        try:
            return serving.record(build(), box=box)
        except Exception as e:                   # an unreadable unit or ledger: the reading says so, the piece runs
            if self.log:                        # set at start(); a manager asked before it has no log yet
                self.log(f"serving record of {name}: {type(e).__name__}: {e}")
            return f"{serving.UNMEASURED}: {type(e).__name__}: {e}"[:200]

    # ── the night window (ruling 129) ────────────────────────────────────────

    def night_profile(self, worker) -> reg.Profile | None:
        """The standing profile the window may stop, when this box runs it."""
        w = self.window
        if w is None:
            return None
        prof = worker.profiles.get(self.night_standing())
        if prof is None or not prof.standing or not (worker.profile.get("programs") or {}).get(prof.binary):
            return None
        return prof

    def night_holds(self, name: str) -> bool:
        """Whether the window holds this standing profile's cards right now."""
        return self.window is not None and name == self.night_standing() and self.night_state in ("page", "closing")

    def night_standing(self) -> str | None:
        """The standing profile the window stops: under a schedule the one this box stands, else the window's own."""
        if self.schedule is not None:
            return self.standing_now
        return self.window.standing if self.window else None

    def _jobs_on(self, worker, profiles: set[str]) -> set[str]:
        return {n for n, jt in worker.registry.items() if jt.profile in profiles}

    def _views(self, worker, standing: str) -> set[str]:
        return {n for n, p in worker.profiles.items() if p.on == standing}

    def _page_depth(self, worker, demands: dict) -> int:
        """Pieces waiting for the window's profile, among the job types this box may claim."""
        jobs = self._jobs_on(worker, {self.window.profile}) & self.claimable(worker)
        return sum(demands[n].depth for n in jobs if n in demands)

    def _page_running(self, worker) -> int:
        with worker.lock:
            return sum(1 for r in worker.running.values() if r.jt.profile == self.window.profile)

    def _views_busy(self, worker, demands: dict, standing: str) -> str | None:
        """A piece of a view on the standing server running here or leased anywhere: the stop waits."""
        views = self._views(worker, standing)
        with worker.lock:
            running = sorted(r.jt.name for r in worker.running.values() if r.jt.profile in views)
        if running:
            return f"{running[0]} is running here"
        leased = sorted(n for n in self._jobs_on(worker, views) if n in demands and demands[n].leased > 0)
        if leased:
            return f"{leased[0]} has {demands[leased[0]].leased} row(s) leased"
        return None

    def _views_due(self, worker, demands: dict, standing: str, now_s: float) -> str | None:
        """A view piece that is due (rule 8: someone waiting, or due within the horizon): the window closes early."""
        views = self._views(worker, standing)
        for n in sorted(self._jobs_on(worker, views)):
            d = demands.get(n)
            if d is None or d.depth <= 0:
                continue
            if d.cls == "waiting":
                return f"{n} has {d.depth} waiting-class piece(s) queued"
            if d.cls == "due" and d.due_at is not None and d.due_at - now_s <= worker.rules.due_horizon_seconds:
                return f"{n} is due in {max(0.0, d.due_at - now_s):.0f}s"
        return None

    def _text_first(self, worker, demands: dict, standing: str, now: dt.datetime) -> str | None:
        """Ruling 177 (15 November 2026): the window is open at every hour, but outside the ruling-129 hours text work
        comes first. Any text-reader or review piece queued, of any class, keeps the standing server up (or brings it
        back); the page reader takes the cards only while no text work waits. Inside the old hours the night is the
        page reader's as before (a bulk `whenever` text queue does not close it)."""
        w = self.window
        if w is None or not w.always or night.in_window(now, dataclasses.replace(w, always=False)):
            return None
        views = self._views(worker, standing)
        for n in sorted(self._jobs_on(worker, views)):
            d = demands.get(n)
            if d is not None and d.depth > 0:
                return f"{n} has {d.depth} piece(s) queued, and outside {w.start} to {w.end} text work comes first (ruling 177)"
        return None

    def _once(self, key: str, msg: str) -> None:
        if key not in self.night_logged:
            self.night_logged.add(key)
            self.log(msg)

    def read_word(self) -> dict | None:
        """Arthur's word on the window, from `NIGHT_WORD`; None when there is
        none or it cannot be read (a torn file is silence, not a window)."""
        try:
            with open(self.word, encoding="utf-8") as f:
                wd = json.load(f)
        except (OSError, ValueError):
            return None
        return wd if isinstance(wd, dict) else None

    def _inside(self, now: dt.datetime) -> tuple[bool, str | None]:
        """Inside the window, by the clock and by the word. A stale word is
        removed and said once; a word that decides is said once."""
        wd, passed = self.read_word(), None
        if wd is not None and not night.word_holds(wd, now):
            try:
                os.remove(self.word)
            except OSError:
                pass
            if wd.get("state") in night.WORD_STATES:
                passed = f"the word ({night.describe(wd, self.window)}) has run out"
            self.log(f"night window: the word in {self.word} ({wd.get('state')!r} by {wd.get('by')!r}, until "
                     f"{wd.get('until_local') or wd.get('until')}) has passed; removed")
            wd = None
        inside, line = night.inside(now, self.window, wd)
        if passed and not inside and self.night_state in ("page", "closing"):
            line = passed                  # an early open that ran out before the clock's window: the close says so
        said = line or (night.describe(wd, self.window) if wd else None)
        if said != self.night_word_said:
            self.night_word_said = said
            if said:
                self.log(f"night window: {said}")
        return inside, line

    def night_tick(self, worker, now: dt.datetime, demands: dict) -> None:
        """One look at the clock and the queue: open the window, close it, or keep trying to start the unit."""
        if self.shift_state is not None:
            return    # a scheduled swap of standing server is under way (shift_tick)
        w, prof = self.window, self.night_profile(worker)
        if w is None or prof is None:
            return
        only = getattr(worker, "only_profiles", None)
        if only and w.profile not in only and self.night_state == "standing":
            return    # this box never takes page work, so its standing server is never stopped for it (6 November 2026)
        now_s = now.timestamp()
        inside, word_line = self._inside(now)
        if self.night_state == "standing":
            if not inside or now_s < self.night_rest_until:
                return
            depth = self._page_depth(worker, demands)
            if depth <= 0:
                return
            busy = self._views_busy(worker, demands, prof.name) or self._text_first(worker, demands, prof.name, now)
            if busy:
                self._once("busy", f"night window: {depth} page piece(s) wait but {busy}; {prof.unit} stays up")
                return
            if not self.standing_seen.get(prof.name):
                self._once("down", f"night window: {prof.unit} is not answering on :{prof.port}, so there is nothing to "
                                   f"stop; the page reader waits for it (ruling 121: the worker does not start it)")
                return
            self._night_stop(worker, prof, now, depth, word_line)
        elif self.night_state == "page":
            reason = None
            if not inside:
                reason = word_line or f"the window closed at {w.end} {w.timezone}"
            elif self._page_depth(worker, demands) <= 0:
                reason = "the page queue is empty"
            else:
                reason = self._views_due(worker, demands, prof.name, now_s) or self._text_first(worker, demands, prof.name, now)
            if reason is None:
                return
            self.night_state, self.night_reason = "closing", reason
            self.night_logged.clear()
            self.log(f"night window: closing ({reason}); {w.profile} drains and {prof.unit} starts again")
            self._night_close(worker, prof, now)
        elif self.night_state == "closing":
            self._night_close(worker, prof, now)
        elif self.night_state == "restarting":
            if self.standing_seen.get(prof.name):
                self.log(f"night window: {prof.unit} is answering again; cards standing as today")
                self._night_done(now)
                return
            self._night_start(worker, prof, now)

    def _wait_released(self, prof: reg.Profile, idx: list[int], timeout: float = STOP_TIMEOUT_S,
                       before: list[dict] | None = None) -> bool:
        """True once the port is down and each card has released the model:
        its used memory has fallen by the model's measured share, within
        RELEASE_SLACK_GB, from what it was before the stop (`before`, read
        from the box just before); with no such reading, to within the
        slack of total less the model's share, which assumes nothing else
        of size sits on the card. A card read that fails is not data: then
        the port alone decides, as `systemctl stop` blocks until the
        container is gone."""
        t0 = self.clock()
        need = (prof.memory_gb or 0.0)
        was = {c.get("index"): c.get("memory_used_gb") for c in (before or []) if c.get("memory_used_gb") is not None}
        while True:
            a = self.ask(prof.port)
            cards = self.read_cards()
            freed = cards is None or all(
                c.get("memory_used_gb") is None or c.get("memory_total_gb") is None
                or c["memory_used_gb"] <= (was[c["index"]] if c.get("index") in was else c["memory_total_gb"]) - need + RELEASE_SLACK_GB
                for c in cards if c.get("index") in idx)
            if not a["healthy"] and freed:
                return True
            if self.clock() - t0 >= timeout:
                return False
            self.sleep(2)

    def _wait_standing(self, prof: reg.Profile, timeout: float = START_TIMEOUT_S) -> str | None:
        """The model the port answers with once it is the profile's, or the
        last thing it answered with when the timeout passes."""
        t0 = self.clock()
        last = None
        while True:
            a = self.ask(prof.port)
            if a["healthy"] and a["served"] == prof.model:
                return a["served"]
            last = a["served"] or last
            if self.clock() - t0 >= timeout:
                return last
            self.sleep(2)

    def covers(self, reading: dict | None, prof: reg.Profile) -> tuple[bool, str]:
        """Whether a card's free memory, as read from the box, covers a
        profile's measured memory plus the headroom; and the figures, for
        the ledger. No reading, or no measured figure, does not cover."""
        if reading is None or reading.get("memory_total_gb") is None or reading.get("memory_used_gb") is None:
            return False, "the card's memory could not be read"
        if prof.memory_gb is None:
            return False, f"{prof.name} has no measured memory_gb"
        free = round(float(reading["memory_total_gb"]) - float(reading["memory_used_gb"]), 1)
        need = round(float(prof.memory_gb) + BESIDE_HEADROOM_GB, 1)
        figures = (f"{free:.1f} GB free of {reading['memory_total_gb']} GB; {prof.name} needs {prof.memory_gb} GB "
                   f"+ {BESIDE_HEADROOM_GB} GB headroom = {need:.1f} GB")
        return free >= need, figures

    def _night_stop(self, worker, prof: reg.Profile, now: dt.datetime, depth: int, word_line: str | None = None) -> None:
        w = self.window
        idx = self.standing_cards(worker, prof)
        if w.card not in idx:
            self._once("card", f"night window: card {w.card} is not one of {prof.name}'s cards {idx}; the window cannot open")
            return
        why = (f"night window (ruling 129): {depth} page piece(s) queued for {w.profile}, no text-reader or review piece "
               f"running or leased; {prof.unit} stopped for the page reader on card {w.card}"
               + (f"; {word_line}" if word_line else ""))
        self.log(f"night window: stopping {prof.unit}: {depth} page piece(s) queued for {w.profile}")
        before = self.read_cards()                     # what each card held with the standing model on it
        t0 = self.clock()
        rc = self.systemctl("stop", prof.unit)
        released = self._wait_released(prof, idx, before=before) if rc == 0 else False
        seconds = round(self.clock() - t0, 1)
        if not released:
            detail = f"systemctl stop returned {rc}" if rc else f"the cards still hold the model after {seconds:.0f}s"
            for card in idx:
                q.record_swap(worker.conn, worker.schema, worker.box, card, "failed", why, from_profile=prof.name,
                              by_worker=worker.name, load_seconds=seconds, ok=False, detail=detail)
            self.log(f"night window: stop of {prof.unit} FAILED: {detail}; starting it again, no new stop for {NIGHT_REST_S}s")
            self.systemctl("reset-failed", prof.unit)
            self.systemctl("start", prof.unit)
            self.standing_seen[prof.name] = False          # mark_standing records its return as a measured load
            self.night_rest_until = now.timestamp() + NIGHT_REST_S
            return
        # the other cards: another estate's server sits on each (the frozen product's OCR server); the card's
        # memory, read now that the standing model has gone, says whether the page profile fits beside it
        page_prof = worker.profiles.get(w.profile)
        readings = {c.get("index"): c for c in (self.read_cards() or [])}
        beside, hold, verdicts = [], [], {}
        for card in idx:
            if card == w.card:
                continue
            ok, figures = self.covers(readings.get(card), page_prof) if page_prof else (False, f"no profile {w.profile!r}")
            verdicts[card] = figures
            (beside if ok else hold).append(card)
        for card in idx:
            if card == w.card:
                detail = f"{prof.unit} stopped; the cards released {prof.model} in {seconds:.1f}s; the page reader takes this card"
            elif card in beside:
                detail = (f"{prof.unit} stopped; the cards released {prof.model} in {seconds:.1f}s; the frozen product's OCR "
                          f"server stays on this card and {verdicts[card]}: {w.profile} may load beside it")
            else:
                detail = (f"{prof.unit} stopped; the cards released {prof.model} in {seconds:.1f}s; held for the frozen "
                          f"product's OCR server: {verdicts[card]}, which does not cover it")
            q.record_swap(worker.conn, worker.schema, worker.box, card, "stop", why, from_profile=prof.name,
                          by_worker=worker.name, load_seconds=seconds, ok=True, detail=detail)
        runs.placement(",".join(f"{worker.box}:{c}" for c in idx), "stop", None, why, prof.name)
        cold = dict(profile=None, port=None, pid=None, holder=None, holder_since=None, draining=False, slots=None,
                    slots_busy=None, worker=worker.name)
        for card in hold:
            q.upsert_card(worker.conn, worker.schema, worker.box, card, reserved=True,
                          reserved_why=f"night window: held for the frozen product's OCR server (:8032, hard limit 23) while "
                                       f"{prof.unit} is stopped; its free memory does not cover {w.profile} ({verdicts[card]})",
                          **cold)
        for card in [w.card] + beside:
            q.upsert_card(worker.conn, worker.schema, worker.box, card, reserved=False, reserved_why=None, **cold)
        self.night_page_cards, self.night_beside_cards, self.night_hold_cards = [w.card] + beside, beside, hold
        self.night_since = now
        self.standing_seen[prof.name] = False
        self.night_state, self.night_reason, self.night_alarmed = "page", None, False
        self.night_logged.clear()
        self._write_mark(worker, prof, now, why)
        self.log(f"night window: {prof.unit} stopped in {seconds:.1f}s; card {w.card} free for {w.profile}"
                 + (f", card(s) {beside} free for it beside the OCR server" if beside else "")
                 + (f", card(s) {hold} held for the OCR server" if hold else ""))

    def _hold_beside(self, worker, card: int, detail: str) -> None:
        """A load beside the other estate's server failed: that card is held
        for the rest of the night; the window's own card keeps reading."""
        w = self.window
        self.night_beside_cards = [c for c in self.night_beside_cards if c != card]
        self.night_page_cards = [c for c in self.night_page_cards if c != card]
        if card not in self.night_hold_cards:
            self.night_hold_cards.append(card)
        q.upsert_card(worker.conn, worker.schema, worker.box, card, reserved=True, profile=None, port=None, pid=None,
                      holder=None, holder_since=None, draining=False, slots=None, slots_busy=None, worker=worker.name,
                      reserved_why=f"night window: held for the frozen product's OCR server (:8032, hard limit 23); a load of "
                                   f"{w.profile} beside it failed ({detail}); not tried again tonight")
        self.log(f"card {card}: the load of {w.profile} beside the OCR server failed ({detail}); the card is held for the "
                 f"rest of the night and card(s) {self.night_page_cards} keep reading")
        prof = self.night_profile(worker)
        if self.night_state in ("page", "closing") and prof is not None and self.night_since is not None:
            self._write_mark(worker, prof, self.night_since, f"{w.profile} failed to load beside the OCR server on card {card}")

    def _night_close(self, worker, prof: reg.Profile, now: dt.datetime) -> None:
        w, page = self.window, list(self.night_page_cards)
        if page and self._page_running(worker):
            for card in page:
                q.upsert_card(worker.conn, worker.schema, worker.box, card, draining=True)
            self._once("drain", f"night window: a {w.profile} piece is in flight on card(s) {page}; draining, not killing, "
                                f"before {prof.unit} starts")
            return
        for card in page:
            self.unload(worker, card, f"night window: {self.night_reason}; {prof.unit} starts again")
        self._night_start(worker, prof, now)

    def _night_start(self, worker, prof: reg.Profile, now: dt.datetime) -> None:
        idx = self.standing_cards(worker, prof)
        why = f"night window (ruling 129): {self.night_reason}; {prof.unit} started again"
        self.log(f"night window: starting {prof.unit}: {self.night_reason}")
        t0 = self.clock()
        self.systemctl("reset-failed", prof.unit)          # three failed starts in ten minutes would otherwise refuse a fourth
        rc = self.systemctl("start", prof.unit)
        served = self._wait_standing(prof) if rc == 0 else None
        seconds = round(self.clock() - t0, 1)
        if served == prof.model:
            for card in idx:
                q.upsert_card(worker.conn, worker.schema, worker.box, card, profile=prof.name, port=prof.port, pid=None,
                              holder=None, holder_since=None, draining=False, slots=prof.slots, slots_busy=None,
                              reserved=False, reserved_why=None, worker=worker.name)
                q.record_swap(worker.conn, worker.schema, worker.box, card, "start", why, to_profile=prof.name,
                              by_worker=worker.name, load_seconds=seconds, served_model=served, ok=True,
                              detail=f"{prof.unit} answering with {served!r} on :{prof.port} after {seconds:.1f}s")
            runs.placement(",".join(f"{worker.box}:{c}" for c in idx), "start", None, why, prof.name)
            self.standing_seen[prof.name] = True
            self.log(f"night window: {prof.unit} answering again in {seconds:.1f}s; cards {idx} standing as today")
            self._night_done(now)
            return
        if rc:
            detail = f"systemctl start returned {rc}"
        elif served:
            detail = f"after {seconds:.0f}s :{prof.port} answers with {served!r}, not {prof.model!r}"
        else:
            detail = f"not answering on :{prof.port} after {seconds:.0f}s"
        for card in idx:
            q.record_swap(worker.conn, worker.schema, worker.box, card, "failed", why, to_profile=prof.name,
                          by_worker=worker.name, load_seconds=seconds, served_model=served, ok=False, detail=detail)
            q.upsert_card(worker.conn, worker.schema, worker.box, card, profile=None, port=None, pid=None, holder=None,
                          holder_since=None, draining=False, slots=None, slots_busy=None, reserved=True,
                          reserved_why=f"{prof.unit} holds this card for {prof.name}; it did not start again after the "
                                       f"night window ({detail}); the worker tries again each tick", worker=worker.name)
        self.standing_seen[prof.name] = False
        self.night_state = "restarting"
        self.log(f"night window: {prof.unit} did NOT start again: {detail}; trying again each tick")
        if not self.night_alarmed:
            self.night_alarmed = True
            note = self._night_note(worker, prof, now, detail)
            worker.alarm(f"qv4 {worker.box}: {prof.unit} did not start after the night window",
                         f"{detail}; the text reader and review have no card until it answers; the worker tries again "
                         f"each tick; the integrator's note is {note}")

    def _night_done(self, now: dt.datetime) -> None:
        self.night_state, self.night_reason = "standing", None
        self.night_page_cards, self.night_beside_cards, self.night_hold_cards = [], [], []
        self.night_logged.clear()
        self.night_alarmed = False
        self.night_rest_until = now.timestamp() + NIGHT_REST_S
        try:
            os.remove(self.mark)
        except OSError:
            pass

    def _write_mark(self, worker, prof: reg.Profile, now: dt.datetime, why: str) -> None:
        """The stop, on disk until the start: a worker restarted in between
        finds it and starts the unit again instead of leaving it down."""
        try:
            os.makedirs(os.path.dirname(self.mark), exist_ok=True)
            with open(self.mark, "w", encoding="utf-8") as f:
                json.dump({"unit": prof.unit, "standing": prof.name, "page_card": self.window.card,
                           "page_cards": self.night_page_cards, "beside_cards": self.night_beside_cards,
                           "hold_cards": self.night_hold_cards, "since": now.isoformat(timespec="seconds"),
                           "worker": worker.name, "why": why}, f, indent=1)
        except OSError as e:
            self.log(f"night window: could not write {self.mark}: {e}")

    def night_recover(self, worker) -> None:
        """At start: a marker left by a stop with no start means the window
        held the cards when the last worker died. The unit is started again
        on the first tick, whatever the clock says."""
        if not os.path.exists(self.mark):
            before = NIGHT_MARK_BEFORE if self.mark == NIGHT_MARK else None
            if before and os.path.exists(before) and os.uname().nodename == "node2":
                os.replace(before, self.mark)     # the only box that wrote the shared name
                self.log(f"night window: {before} moved to {self.mark}")
            else:
                return
        try:
            with open(self.mark, encoding="utf-8") as f:
                m = json.load(f)
        except (OSError, ValueError):
            m = {}
        prof = self.night_profile(worker)
        if prof is None:
            self.log(f"night window: {self.mark} says {m.get('unit', '?')} was stopped by {m.get('worker', '?')} and not "
                     f"started again, but this catalogue has no window for it; the integrator starts it")
            worker.alarm(f"qv4 {worker.box}: {m.get('unit', 'a standing unit')} may be down",
                         f"the night window's marker is on disk with no window in the catalogue to act on it; check the unit")
            return
        self.night_page_cards = list(m.get("page_cards") or [m.get("page_card", self.window.card)])
        self.night_beside_cards = list(m.get("beside_cards") or [])
        self.night_hold_cards = list(m.get("hold_cards") or [])
        self.night_state = "closing"
        self.night_reason = f"the worker restarted while the window held the cards (stopped {m.get('since', '?')})"
        self.log(f"night window: {self.mark} found; {prof.unit} starts again on the first tick")

    def _night_note(self, worker, prof: reg.Profile, now: dt.datetime, detail: str) -> str:
        """A note for the integrator in the inbox (outside git), the way a
        question session leaves a fault: the integrator files the card. It
        names the unit, the failure and the commands to look with, and
        nothing about any person."""
        local = now.astimezone(self.window.zone) if self.window else now
        path = os.path.join(self.inbox, f"{local:%Y-%m-%d}-{prof.unit.replace('.service', '')}-did-not-start-after-the-night-window.md")
        lines = [
            f"# {prof.unit} did not start again after the night window (ruling 129)",
            "kind: blocker",
            f"raised: {local:%Y-%m-%d %H:%M %Z} by the worker {worker.name} on {worker.box} (support.scheduler.cards)",
            f"blocks: every text-reader and review job (no card holds {prof.name}); the board's chat pane says the model "
            f"is not running (ruling 122)",
            "",
            f"The card manager stopped {prof.unit} inside the night window for the page reader and could not start it "
            f"again: {detail}. It keeps trying each tick (reset-failed, then start, then the model read back on "
            f":{prof.port} for up to {START_TIMEOUT_S} s), holds the standing cards reserved meanwhile, and records "
            f"each try as a failed swap. This note is written once per episode.",
            "",
            "On node2, in /home/user/querynzv4:",
            "",
            f"    systemctl --user status {prof.unit}",
            f"    journalctl --user -u {prof.unit} -n 80 --no-pager",
            "    rocm-smi --showpids",
            "    .venv/bin/python -m support.scheduler status | head -60",
            "",
            "A stray server on a card (rocm-smi lists it) would leave Radiance short of its pool; the frozen "
            "product's OCR server (querynz-vision-ocr, :8032) is never the thing to stop.",
            "",
        ]
        text = "\n".join(lines)
        try:
            os.makedirs(self.inbox, exist_ok=True)
            appendline.append(path, text)
        except OSError as e:
            self.log(f"night window: could not write the integrator's note {path}: {e}")
        return path

    # ── acting ───────────────────────────────────────────────────────────────

    def apply(self, worker, d: policy.Decision, now_s: float) -> None:
        card = int(d.card.rsplit(":", 1)[1])
        if d.action == policy.KEEP:
            return
        prof = worker.profiles.get(d.profile)
        if d.action == policy.LOAD and prof is not None and (prof.standing or prof.on):
            # its own unit serves it; the worker starts no server for it, on any card
            if d.profile not in self.skipped_loads:
                self.log(f"card {card}: a load of {d.profile} is not acted on: "
                         f"{reg.server_of(worker.profiles, d.profile).unit} serves it")
                self.skipped_loads.add(d.profile)
            return
        if d.action == policy.LOAD and card in self.night_beside_cards and self.window and d.profile != self.window.profile:
            # another estate's server sits on this card: only the window's page profile goes beside it
            self._once(f"beside-{card}-{d.profile}", f"card {card}: a load of {d.profile} is not acted on: the frozen "
                       f"product's OCR server sits on this card and only {self.window.profile} may load beside it")
            return
        runs.placement(d.card, d.action, d.job_type, d.why, d.profile)
        if d.action == policy.DRAIN:
            q.upsert_card(worker.conn, worker.schema, worker.box, card, draining=True)
            q.record_swap(worker.conn, worker.schema, worker.box, card, "drain", d.why, from_profile=d.profile, job=d.job_type,
                          by_worker=worker.name, ok=True)
            return
        if d.action == policy.RELEASE:
            q.upsert_card(worker.conn, worker.schema, worker.box, card, holder=None, holder_since=None, draining=False)
            self.holder_since.pop(card, None)
            q.record_swap(worker.conn, worker.schema, worker.box, card, "release", d.why, from_profile=d.profile,
                          by_worker=worker.name, ok=True)
            return
        if d.action == policy.HANDOVER:
            q.upsert_card(worker.conn, worker.schema, worker.box, card, holder=d.job_type, draining=False)
            self.holder_since[card] = now_s
            q.record_swap(worker.conn, worker.schema, worker.box, card, "handover", d.why, from_profile=d.profile,
                          to_profile=d.profile, job=d.job_type, by_worker=worker.name, ok=True)
            return
        if d.action == policy.LOAD:
            self.load(worker, card, d, now_s)

    def _failed(self, worker, card: int, prof: reg.Profile, d: policy.Decision, detail: str, remember: bool = True, **more) -> bool:
        """A load that did not happen or did not come up: ledgered, logged,
        and (unless the fault is a stray on the port, which goes away on its
        own) remembered so the profile is not tried again on this box until
        the probe's programs change."""
        self.log(f"card {card}: load of {prof.name} FAILED: {detail}")
        q.record_swap(worker.conn, worker.schema, worker.box, card, "failed", d.why, to_profile=prof.name, job=d.job_type,
                      by_worker=worker.name, ok=False, detail=detail, **more)
        if card in self.night_beside_cards:
            # beside another estate's server the fault is the card's room, not the profile: hold the card, not the profile
            self._hold_beside(worker, card, detail)
        elif remember:
            self.failed_loads[prof.name] = self._programs_key(worker)
        return False

    def load(self, worker, card: int, d: policy.Decision, now_s: float) -> bool:
        prof = worker.profiles[d.profile]
        was = self.servers.get(card)
        # what can be known without touching the card is checked BEFORE the resident profile is
        # discarded (19 October: a working page-reader was unloaded three times for a load that failed)
        binary = server_binary(worker.profile.get("programs") or {}, profile=prof)
        if not binary:
            return self._failed(worker, card, prof, d, f"no model server program {prof.binary!r} on this box" if prof.binary
                                else "no model server program on this box")
        missing = [w for w in prof.weight_paths(self.models_dir) if not os.path.exists(w)]
        if missing:
            return self._failed(worker, card, prof, d, f"weights missing: {missing}")
        if was is not None:
            self.unload(worker, card, f"making room for {prof.name}: {d.why}")
        port = PORT_BASE + card
        busy = self.ask(port)
        if busy["healthy"]:
            # a server this worker did not start answers on the card's port: starting another would fail to
            # bind, and reading the stray's answer as our own would call the wrong model ready
            return self._failed(worker, card, prof, d, f"port {port} is busy: a stray server answers with {busy['served']!r}; "
                                f"not started", remember=False, served_model=busy["served"])
        argv = server_argv(binary, prof, card, port, self.models_dir)
        os.makedirs(LOGS, exist_ok=True)
        logf = open(os.path.join(LOGS, f"{worker.box}-card{card}.log"), "ab")
        # the copied binary's RUNPATH still names the old build's folder; LD_LIBRARY_PATH
        # is searched first, so the estate's own libraries beside the binary are the ones loaded
        # (the build from source carries $ORIGIN and needs no such help; `[server] binary` chooses)
        # ONE device filter only: HIP_VISIBLE_DEVICES and ROCR_VISIBLE_DEVICES set together filter
        # twice (index 1 of a one-card list is nothing) and the server falls back to the processor
        env = dict(os.environ, HIP_VISIBLE_DEVICES=str(card),
                   LD_LIBRARY_PATH=os.path.dirname(binary) + (":" + os.environ["LD_LIBRARY_PATH"] if os.environ.get("LD_LIBRARY_PATH") else ""))
        t0 = time.monotonic()
        self.log(f"card {card}: loading {prof.name} ({prof.model}, {prof.geometry}) on :{port}: {d.why}")
        try:
            proc = self.popen(argv, env=env, stdout=logf, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
        except OSError as e:
            return self._failed(worker, card, prof, d, f"{type(e).__name__}: {e}")
        served, seconds = self._wait_ready(proc, port, prof)
        if served != prof.model:
            detail = f"after {seconds:.0f}s the card answered with {served!r}, not {prof.model!r}" if served else \
                     f"not healthy after {seconds:.0f}s"
            self._stop(proc)
            q.upsert_card(worker.conn, worker.schema, worker.box, card, profile=None, port=None, pid=None, holder=None)
            return self._failed(worker, card, prof, d, detail, load_seconds=seconds, served_model=served)
        self.servers[card] = Server(proc, prof, card, port, t0)
        self.serving_ids[(port, prof.name)] = self._serving_record(lambda: serving.spawned(prof, argv, binary, self.models_dir),
                                                                   worker.box, prof.name)
        self.holder_since[card] = now_s
        q.upsert_card(worker.conn, worker.schema, worker.box, card, profile=prof.name, port=port, pid=proc.pid,
                      server_started_at=q.utcnow(), holder=d.job_type, draining=False, slots=prof.slots, slots_busy=0,
                      worker=worker.name)
        q.record_swap(worker.conn, worker.schema, worker.box, card, "load", d.why, from_profile=was.prof.name if was else None,
                      to_profile=prof.name, job=d.job_type, by_worker=worker.name, load_seconds=seconds, served_model=served,
                      ok=True, detail=f"server {binary}")
        self.log(f"card {card}: {prof.name} ready in {seconds:.0f}s, serving {served!r} from {binary}")
        return True

    def _wait_ready(self, proc, port: int, prof: reg.Profile, timeout: float = LOAD_TIMEOUT_S) -> tuple[str | None, float]:
        t0 = self.clock()
        while self.clock() - t0 < timeout:
            if proc.poll() is not None:
                return None, self.clock() - t0
            a = self.ask(port)
            if a["healthy"] and a["served"]:
                return a["served"], self.clock() - t0
            self.sleep(2)
        return None, self.clock() - t0

    def _stop(self, proc) -> None:
        for sig in (signal.SIGTERM, signal.SIGKILL):
            try:
                proc.send_signal(sig)
                proc.wait(timeout=STOP_GRACE_S)
                return
            except subprocess.TimeoutExpired:
                continue
            except Exception:  # noqa: BLE001
                return

    def unload(self, worker, card: int, why: str) -> None:
        s = self.servers.pop(card, None)
        if s is None:
            return
        self.serving_ids.pop((s.port, s.prof.name), None)
        self.log(f"card {card}: unloading {s.prof.name}: {why}")
        runs.placement(f"{worker.box}:{card}", "unload", None, why, s.prof.name)
        self._stop(s.proc)
        q.record_swap(worker.conn, worker.schema, worker.box, card, "unload", why, from_profile=s.prof.name, by_worker=worker.name,
                      ok=True)
        q.upsert_card(worker.conn, worker.schema, worker.box, card, profile=None, port=None, pid=None, holder=None,
                      draining=False, slots=None, slots_busy=None)
        self.holder_since.pop(card, None)

    def stop_all(self, worker, why: str = "worker stopping") -> None:
        for card in list(self.servers):
            self.unload(worker, card, why)
