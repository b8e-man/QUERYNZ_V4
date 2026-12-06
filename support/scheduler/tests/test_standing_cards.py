"""A standing server on fewer cards (Arthur, 7 December 2026: "run it on one gpu"): jobs.toml [[standing.cards]]
stands a box's standing server on its first n cards. The card manager drains its views, stops the other cards' own
units and leaves those cards free and unreserved, so the planner's rules place a bulk profile there; with the row
removed it unloads what the planner put there and starts the card units again. Every stop, unload and load is a
swap-ledger line (hard limit 25)."""
from __future__ import annotations

import pathlib
import threading

import pytest

from support.scheduler import cards, night, policy
from support.scheduler import registry as reg
from support.scheduler import worker as wk

HERE = pathlib.Path(reg.__file__).resolve().parent


# ── the configuration ────────────────────────────────────────────────────────

def test_the_shipped_line_stands_node1_on_one_card_and_node2_on_both():
    s = reg.shipped_standing_schedule()
    assert s.cards_for("node1") == 1 and s.cards_for("node2") is None
    p = reg.profiles()["qwen38-27b"]
    assert p.card_unit == "qv4-radiance-card@{card}.service" and p.card_port == 8070 and p.cards == 2
    jobs = (HERE / "jobs.toml").read_text(encoding="utf-8")
    assert ("Arthur 7 December 2026: run the embedding on one gpu; remove when qv4-search-embed is done") in jobs


def _problems(jobs_text: str, tmp_path) -> list[str]:
    jp = tmp_path / "jobs.toml"
    jp.write_text(jobs_text, encoding="utf-8")
    saved = reg.standing_schedule
    reg.standing_schedule = reg.shipped_standing_schedule
    try:
        return reg.problems(jp, HERE / "profiles.toml")
    finally:
        reg.standing_schedule = saved


def test_the_check_passes_the_shipped_line_and_refuses_a_bad_one(tmp_path):
    jobs = (HERE / "jobs.toml").read_text(encoding="utf-8")
    line = 'box = "node1"\ncards = 1'
    assert line in jobs
    assert not [p for p in _problems(jobs, tmp_path) if "standing" in p]
    assert any("cards 0 is not a whole number" in p for p in _problems(jobs.replace(line, 'box = "node1"\ncards = 0'), tmp_path))
    assert any("3 cards is more than qwen38-27b's 2" in p for p in
               _problems(jobs.replace(line, 'box = "node1"\ncards = 3'), tmp_path))
    # node2 stands Flash-Next by night: one server across both cards, so it cannot stand on one
    assert any("flash-next is one server across 2 cards" in p for p in
               _problems(jobs.replace(line, 'box = "node2"\ncards = 1'), tmp_path))


def test_removing_the_line_leaves_every_box_on_all_its_cards(tmp_path):
    jobs = (HERE / "jobs.toml").read_text(encoding="utf-8")
    start = jobs.index("[[standing.cards]]")
    end = jobs.index("[[standing.shift]]")
    jp = tmp_path / "jobs.toml"
    jp.write_text(jobs[:start] + jobs[end:], encoding="utf-8")
    s = reg.shipped_standing_schedule(jp)
    assert s.cards_for("node1") is None and s.cards == ()


# ── the card manager ─────────────────────────────────────────────────────────

class P:
    def __init__(self):
        self.name, self.model, self.unit, self.port, self.cards = "dense", "qwen38-27b", "qv4-radiance.service", 8060, 2
        self.binary, self.standing, self.on, self.memory_gb, self.slots = "radiance", True, None, 27.0, 16
        self.card_unit, self.card_port = "qv4-radiance-card@{card}.service", 8070


class V:
    def __init__(self, name, on):
        self.name, self.on, self.standing, self.binary, self.card_unit = name, on, False, None, None


class J:
    def __init__(self, name, profile):
        self.name, self.profile = name, profile


class R:
    def __init__(self, jt):
        self.jt = jt


class W:
    def __init__(self):
        self.conn, self.schema, self.box, self.name = object(), "s", "node1", "node1"
        self.profiles = {"dense": P(), "news": V("news", "dense"), "embedding": V("embedding", None)}
        self.registry = {"qv4-news-read": J("qv4-news-read", "news"), "qv4-search-embed": J("qv4-search-embed", "embedding")}
        self.profile = {"programs": {"radiance": "/u"},
                        "cards": [{"index": 0, "memory_total_gb": 31.9, "memory_used_gb": 31.0},
                                  {"index": 1, "memory_total_gb": 31.9, "memory_used_gb": 31.0}]}
        self.running, self.lock, self.logs = {}, threading.Lock(), []
        self.log = self.logs.append


class Box:
    """The box's units, the cards table and the swap ledger, faked together."""
    def __init__(self):
        self.active = {"qv4-radiance.service", "qv4-radiance-card@0.service", "qv4-radiance-card@1.service"}
        self.calls, self.rows, self.swaps = [], {}, []

    def systemctl(self, verb, unit, timeout=None):
        if verb == "is-active":
            return 0 if unit in self.active else 3
        self.calls.append((verb, unit))
        if verb == "stop":
            self.active.discard(unit)
        elif verb in ("start", "restart"):
            self.active.add(unit)
        return 0

    def ask(self, port):
        if port == 8060:
            up = "qv4-radiance.service" in self.active and any(f"card@{k}" in u for u in self.active for k in (0, 1))
        else:
            up = f"qv4-radiance-card@{port - 8070}.service" in self.active
        return {"port": port, "served": "qwen38-27b" if up else None, "free": -1, "total": 0, "healthy": up}

    def upsert(self, conn, schema, box, card, **f):
        self.rows.setdefault(card, {"box": box, "card": card, "reserved": False, "reserved_why": None, "profile": None,
                                    "port": None, "holder": None, "draining": False, "worker": "node1"}).update(f)

    def cards(self, conn, schema, box=None):
        return [dict(self.rows[k]) for k in sorted(self.rows)]

    def swap(self, conn, schema, box, card, action, why, **kw):
        self.swaps.append((card, action, why, kw))


@pytest.fixture
def kit(tmp_path, monkeypatch):
    box = Box()
    monkeypatch.setattr(cards.q, "upsert_card", box.upsert)
    monkeypatch.setattr(cards.q, "cards", box.cards)
    monkeypatch.setattr(cards.q, "record_swap", box.swap)
    schedule = night.Schedule(default="dense", cards=(("node1", 1),))
    m = cards.Manager(ask=box.ask, models_dir="/m", reservations=[], window=None, schedule=schedule,
                      systemctl=box.systemctl, read_cards=lambda: None, clock=lambda: 0.0, sleep=lambda s: None,
                      active_seconds=lambda u: 17.0, state_dir=str(tmp_path / "state"))
    w = W()
    m.log = w.log
    m.standing_now = "dense"
    for k in (0, 1):
        box.upsert(None, "s", "node1", k, profile="dense", port=8060, worker="node1")
    m.standing_seen["dense"] = True
    return m, w, box, tmp_path / "state" / "qv4-radiance-cards.env"


def test_one_card_the_views_drain_then_card_1_stops_and_is_free_not_reserved(kit):
    m, w, box, env = kit
    w.running = {1: R(w.registry["qv4-news-read"])}
    m.cards_tick(w)
    assert m.cards_state == "draining" and box.calls == [], "a news piece in flight: nothing is stopped"
    assert box.rows[0]["draining"] and box.rows[1]["draining"], "the views start no new piece on either card"
    assert env.read_text() == "QV4_STANDING_CARDS=qv4-radiance-card@0.service\n", "the unit's next start brings up card 0 only"
    m.mark_standing(w)
    assert box.rows[0]["draining"], "mark_standing never undoes the drain"
    w.running = {}
    m.cards_tick(w)
    assert box.calls == [("stop", "qv4-radiance-card@1.service")], "only the card's own unit: the proxy stays up"
    assert m.cards_state is None
    assert [(c, a) for c, a, _, _ in box.swaps] == [(1, "stop")] and "[[standing.cards]]" in box.swaps[0][2]
    assert box.rows[1]["profile"] is None and box.rows[1]["reserved"] is False and not box.rows[1]["draining"]
    assert box.rows[0]["draining"] is False
    assert m.standing_cards(w, w.profiles["dense"]) == [0]
    m.mark_standing(w)
    assert box.rows[1]["profile"] is None, "mark_standing marks card 0 only"
    m.cards_tick(w)
    assert len(box.calls) == 1, "nothing more to do: the next tick is quiet"


def test_the_freed_card_is_planned_for_the_bulk_profile_and_card_0_is_not(kit):
    m, w, box, env = kit
    m.cards_tick(w)
    m.mark_standing(w)
    held = m.held(w, 0.0)
    by = {h.card: h for h in held}
    assert by["node1:0"].reserved and not by["node1:1"].reserved and by["node1:1"].loaded is None
    registry, profiles, rules = reg.load(), reg.profiles(), reg.queueing()
    decisions, _ = policy.plan(now=0.0, held=held, queues={"qv4-search-embed": policy.Demand(depth=40)},
                               registry=registry, profiles=profiles, rules=rules, eligible={"qv4-search-embed"})
    d = {x.card: x for x in decisions}
    assert d["node1:1"].action == policy.LOAD and d["node1:1"].profile == "embedding", d
    assert d["node1:0"].action == policy.KEEP


class Proc:
    def __init__(self):
        self.signals = []

    def poll(self):
        return None

    def send_signal(self, s):
        self.signals.append(s)

    def wait(self, timeout=None):
        return 0


def _embedding_on_card_1(m, w, box):
    m.cards_tick(w)
    m.mark_standing(w)
    emb = reg.profiles()["embedding"]
    m.servers[1] = cards.Server(Proc(), emb, 1, cards.PORT_BASE + 1, 0.0)
    box.upsert(None, "s", "node1", 1, profile="embedding", port=cards.PORT_BASE + 1, holder="qv4-search-embed")
    w.running = {7: R(w.registry["qv4-search-embed"])}


def test_removing_the_line_unloads_the_bulk_profile_after_its_pieces_and_restarts_card_1(kit):
    m, w, box, env = kit
    _embedding_on_card_1(m, w, box)
    assert env.exists()
    m.schedule = night.Schedule(default="dense")             # the line removed, the catalogue reread
    m.cards_tick(w)
    assert not env.exists(), "the unit's next start brings up every card again"
    assert box.rows[1]["reserved"] is True, "the planner plans the card no more; the embedding claims no new piece"
    assert 1 in m.servers and ("start", "qv4-radiance-card@1.service") not in box.calls, "its piece finishes first"
    assert [p.card for p in m.held(w, 0.0) if p.reserved] == ["node1:0", "node1:1"]
    w.running = {}
    m.cards_tick(w)
    assert 1 not in m.servers and box.calls[-1] == ("start", "qv4-radiance-card@1.service")
    acts = [(c, a) for c, a, _, _ in box.swaps]
    assert acts[-2:] == [(1, "unload"), (1, "load")], acts
    assert box.swaps[-1][3]["ok"] is True and box.swaps[-1][3]["served_model"] == "qwen38-27b"
    assert box.rows[1]["profile"] == "dense" and box.rows[1]["reserved"] is False
    assert m.standing_cards(w, w.profiles["dense"]) == [0, 1]
    m.mark_standing(w)
    assert box.rows[1]["profile"] == "dense"


def test_a_card_unit_that_does_not_answer_is_held_and_retried_later(kit):
    m, w, box, env = kit
    m.cards_tick(w)
    m.schedule = night.Schedule(default="dense")
    m._wait_card = lambda prof, card, timeout=0: None
    m.cards_tick(w)
    assert box.swaps[-1][1] == "load" and box.swaps[-1][3]["ok"] is False
    assert box.rows[1]["reserved"] is True
    starts = box.calls.count(("start", "qv4-radiance-card@1.service"))
    box.active.discard("qv4-radiance-card@1.service")
    m.cards_tick(w)
    assert box.calls.count(("start", "qv4-radiance-card@1.service")) == starts, "retried after two minutes, not every tick"


def test_a_stopped_proxy_is_never_started_and_nothing_acts_while_the_night_window_holds(kit):
    m, w, box, env = kit
    box.active.discard("qv4-radiance.service")
    m.cards_tick(w)
    assert box.calls == []
    box.active.add("qv4-radiance.service")
    m.night_state = "page"
    m.cards_tick(w)
    assert box.calls == []


def test_a_box_with_no_line_stands_on_all_its_cards_and_touches_nothing(kit):
    m, w, box, env = kit
    m.schedule = night.Schedule(default="dense")
    m.cards_tick(w)
    assert box.calls == [] and box.swaps == [] and not env.exists()
    assert m.standing_cards(w, w.profiles["dense"]) == [0, 1]


# ── the worker: the view's streams follow the cards ─────────────────────────

def test_the_news_reader_keeps_half_its_streams_on_one_card(monkeypatch):
    profs = reg.profiles()
    jt = reg.load()["qv4-news-read"]
    w = wk.Worker.__new__(wk.Worker)
    w.profiles, w.running, w.lock = profs, {}, threading.Lock()
    rows = [{"card": 0, "profile": "qwen38-27b", "port": 8060, "draining": False, "reserved": False},
            {"card": 1, "profile": "qwen38-27b", "port": 8060, "draining": False, "reserved": False}]
    w.cards_here = lambda: rows
    r = wk.Running.__new__(wk.Running)
    r.jt = jt
    assert w.in_flight_cap(r) == 16
    rows[1] = {"card": 1, "profile": "embedding", "port": 8111, "draining": False, "reserved": False}
    assert w.in_flight_cap(r) == 8
