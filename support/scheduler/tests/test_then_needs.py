"""A follower held back when nothing it reads moved (30 November 2026: node1
wrote 120-150 GB of WAL a day against a 64 GB budget, every qv4-mcp-pull
queueing every lane load, each a wipe and refill, with nothing new; row 8391,
29 November: "courts: 101887→101887 ... nothing new", qv4-courts-load queued).

On the fake worker of test_chain: a job with `then_needs` is given
QV4_MOVED, writes {"moved": [...]} there, and its named followers are
queued only when one of their keys moved, or when they have not finished
ok for THEN_AT_LEAST_S (the daily run); a follower not named, a run that
wrote nothing, and a run that failed behave as before. The catalogue check
refuses the shapes that would be silently ignored."""
from __future__ import annotations

import dataclasses
import datetime as dt
import json
import os

import pytest

from support.scheduler import queue as rq
from support.scheduler import registry as reg
from support.scheduler import runner
from support.scheduler import worker as wk
from support.scheduler.tests.test_chain import FakeQueue, run_to_end
from support.scheduler.tests.test_night_window import PROFILES

JOBS = """
version = 1
[queueing]
slice_seconds = 3600
drain_not_kill = true
min_queue_to_evict = 8
max_wait_seconds = 1800
piece_seconds = 300
due_horizon_seconds = 7200
memory_reserve_gb = 24
lease_seconds = 90
policy = "priority-ordered-round-robin"

[jobs.qv4-pull]
needs = "processor"
memory_gb = 1.0
deadline_s = 900
query_timeout_s = 300
class = "due"
priority = 1
command = ["true"]
every_s = 21600
then = ["qv4-always", "qv4-load-a", "qv4-load-b"]

[jobs.qv4-pull.then_needs]
qv4-load-a = ["c1"]
qv4-load-b = ["c2", "c3"]

[jobs.qv4-always]
needs = "processor"
memory_gb = 0.3
deadline_s = 600
query_timeout_s = 300
priority = 2
command = ["true"]

[jobs.qv4-load-a]
needs = "processor"
memory_gb = 0.3
deadline_s = 600
query_timeout_s = 300
priority = 3
command = ["true"]

[jobs.qv4-load-b]
needs = "processor"
memory_gb = 0.3
deadline_s = 600
query_timeout_s = 300
priority = 4
command = ["true"]
"""


class MovedRunner:
    """`runner.run` without a child: writes `self.moved` to the run's QV4_MOVED (None: writes nothing) and
    returns `self.result`."""

    def __init__(self):
        self.moved: list | None = []
        self.raw: str | None = None
        self.result = runner.Result(0, 0.1, 10, "ok")
        self.envs: list[dict] = []

    def __call__(self, argv, *, env=None, **kw):
        self.envs.append(dict(env or {}))
        path = (env or {}).get("QV4_MOVED")
        if path and self.raw is not None:
            with open(path, "w", encoding="utf-8") as f:
                f.write(self.raw)
        elif path and self.moved is not None:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"moved": self.moved}, f)
        return self.result


@pytest.fixture
def fake(tmp_path, monkeypatch):
    fq, fr = FakeQueue(), MovedRunner()
    monkeypatch.setattr(wk, "q", fq)
    monkeypatch.setattr(wk.runner, "run", fr)
    monkeypatch.setattr(wk.tempfile, "gettempdir", lambda: str(tmp_path))
    (tmp_path / "jobs.toml").write_text(JOBS)
    (tmp_path / "profiles.toml").write_text(PROFILES)
    registry = reg.load(tmp_path / "jobs.toml")
    logs, alarms = [], []
    w = wk.Worker("node2", "node2", registry=registry, profiles=reg.profiles(tmp_path / "profiles.toml"),
                  rules=reg.queueing(tmp_path / "jobs.toml"), connect=lambda: None,
                  alarm=lambda t, b: alarms.append((t, b)), log=logs.append)
    w.profile = {"programs": {}, "memory_total_gb": 125, "cores": 32}
    monkeypatch.setattr(w, "cards_here", lambda: [])
    monkeypatch.setattr(w, "available_gb", lambda: 50.0)
    w.logs, w.alarms = logs, alarms
    return w, fq, fr, tmp_path


def done_row(fq, job, hours_ago):
    """A finished ok row of `job`, `hours_ago` back."""
    qid = fq.enqueue(None, "s", job)
    fq.rows[qid].update(state="done", outcome="ok", finished_at=rq.utcnow() - dt.timedelta(hours=hours_ago))
    return qid


def pull(w, fq):
    qid = fq.enqueue(None, "s", "qv4-pull", registry=w.registry)
    run_to_end(w, qid)
    return qid, fq.rows[qid]["detail"].split(" | ")


def test_the_shipped_catalogue_declares_the_pulls_corpora_once_and_each_one_it_takes():
    jts = reg.load()
    assert reg.problems() == []
    p = jts["qv4-mcp-pull"]
    taken = {p.command[i + 1] for i, x in enumerate(p.command) if x == "--corpus"}
    held = dict(p.then_needs)
    assert set(held) <= set(p.then), "a follower held back is one the pull queues"
    for load, corpora in held.items():
        assert set(corpora) <= taken, (load, set(corpora) - taken)
    # the lanes' own names for the corpora they read (one place declares the map; these say it is the right one)
    from registers.beehive import capture as beehive
    from registers.council_minutes import capture as council_minutes
    from registers.councillor_interests import capture as councillor_interests
    from registers.courts import capture as courts
    from registers.hansard import capture as hansard
    from registers.parliament import capture as parliament
    assert held == {"qv4-courts-load": (courts.CORPUS,), "qv4-council-minutes-load": council_minutes.MCP_CORPORA,
                    "qv4-councillor-interests-load": councillor_interests.MCP_CORPORA,
                    "qv4-beehive-load": (beehive.CORPUS,), "qv4-hansard-load": hansard.CORPORA,
                    "qv4-parliament-load": parliament.CORPORA}
    # the courts reader reads what waits, and the news load also takes the old estate's copy: both follow every pull
    assert p.needs_of("qv4-courts-read") is None and p.needs_of("qv4-news-load") is None


def test_a_pull_that_moved_nothing_queues_only_the_followers_not_held_and_says_why(fake):
    w, fq, fr, tmp = fake
    a, b = done_row(fq, "qv4-load-a", 2), done_row(fq, "qv4-load-b", 17)
    qid, lines = pull(w, fq)
    path = fr.envs[0]["QV4_MOVED"]
    assert os.path.dirname(path) == str(tmp) and os.path.basename(path) == f"qv4-moved-{fr.envs[0]['QV4_RUN_ID']}.json"
    assert lines == [f"then: qv4-always queued as row {qid + 1}",
                     "then: qv4-load-a not queued: nothing new in c1",
                     "then: qv4-load-b not queued: nothing new in c2, c3"]
    assert [r["job"] for r in fq.rows.values() if r["state"] == "queued"] == ["qv4-always"]
    assert not list(tmp.glob("qv4-moved-*")), "the worker removes the file it read"


def test_a_pull_that_moved_a_followers_corpus_queues_it(fake):
    w, fq, fr, tmp = fake
    done_row(fq, "qv4-load-a", 1), done_row(fq, "qv4-load-b", 1)
    fr.moved = ["c3", "elsewhere"]
    qid, lines = pull(w, fq)
    assert lines == [f"then: qv4-always queued as row {qid + 1}", "then: qv4-load-a not queued: nothing new in c1",
                     f"then: qv4-load-b queued as row {qid + 2}"]


def test_a_follower_held_back_still_runs_once_a_day(fake):
    w, fq, fr, tmp = fake
    done_row(fq, "qv4-load-a", rq.THEN_AT_LEAST_S / 3600 + 1)      # no row of qv4-load-b ever finished ok
    failed = fq.enqueue(None, "s", "qv4-load-b")
    fq.rows[failed].update(state="failed", outcome="failed", finished_at=rq.utcnow())
    qid, lines = pull(w, fq)
    assert lines == [f"then: qv4-always queued as row {qid + 1}",
                     f"then: qv4-load-a queued as row {qid + 2} (nothing new in c1; its daily run, last ok 19 h ago)",
                     f"then: qv4-load-b queued as row {qid + 3} (nothing new in c2, c3; its daily run, last ok never)"]


def test_one_in_flight_is_kept_for_a_follower_whose_corpus_moved(fake):
    w, fq, fr, tmp = fake
    fr.moved = ["c1"]
    running = fq.enqueue(None, "s", "qv4-load-a")
    fq.rows[running]["state"] = "leased"
    done_row(fq, "qv4-load-b", 1)
    qid, lines = pull(w, fq)
    assert lines[1:] == [f"then: qv4-load-a already running as row {running}", "then: qv4-load-b not queued: nothing new in c2, c3"]


def test_a_run_that_wrote_nothing_or_nonsense_queues_every_follower_as_before(fake):
    w, fq, fr, tmp = fake
    done_row(fq, "qv4-load-a", 1), done_row(fq, "qv4-load-b", 1)
    fr.moved = None
    qid, lines = pull(w, fq)
    assert lines == [f"then: qv4-always queued as row {qid + 1}", f"then: qv4-load-a queued as row {qid + 2}",
                     f"then: qv4-load-b queued as row {qid + 3}"]
    for r in list(fq.rows.values()):
        if r["state"] == "queued" and r["job"] != "qv4-pull":
            r["state"] = "cancelled"
    fr.raw = '{"moved": "c1"}'
    qid, lines = pull(w, fq)
    assert len(lines) == 3 and all("queued as row" in x for x in lines)
    assert any("is not {\"moved\": [keys]}" in m for m in w.logs)
    assert not list(tmp.glob("qv4-moved-*"))


def test_a_failed_pull_queues_nothing_as_before(fake):
    w, fq, fr, tmp = fake
    fr.result = runner.Result(1, 0.1, 10, "failed", "exit 1")
    fr.moved = ["c1", "c2"]
    qid, lines = pull(w, fq)
    assert fq.rows[qid]["state"] == "failed" and "then" not in fq.rows[qid]["detail"]
    assert [r["job"] for r in fq.rows.values()] == ["qv4-pull"]
    assert not list(tmp.glob("qv4-moved-*")), "the file of a failed run is removed too"


def test_only_a_job_with_then_needs_is_given_the_file(fake):
    w, fq, fr, tmp = fake
    qid = fq.enqueue(None, "s", "qv4-always", registry=w.registry)
    run_to_end(w, qid)
    assert "QV4_MOVED" not in fr.envs[-1]


def test_then_held_on_its_own(tmp_path):
    (tmp_path / "jobs.toml").write_text(JOBS)
    jt = reg.load(tmp_path / "jobs.toml")["qv4-pull"]
    now = rq.utcnow()
    recent = now - dt.timedelta(hours=1)
    assert rq.then_held(jt, "qv4-load-a", None, recent, now) == (False, ""), "nothing reported: as before"
    assert rq.then_held(jt, "qv4-always", [], recent, now) == (False, ""), "not named: as before"
    assert rq.then_held(jt, "qv4-load-a", ["c1"], recent, now) == (False, "")
    assert rq.then_held(jt, "qv4-load-a", [], recent, now) == (True, "then: qv4-load-a not queued: nothing new in c1")
    edge = now - dt.timedelta(seconds=rq.THEN_AT_LEAST_S)
    assert rq.then_held(jt, "qv4-load-a", [], edge, now)[0] is False
    assert rq.then_held(jt, "qv4-load-a", [], edge + dt.timedelta(seconds=1), now)[0] is True
    assert rq.THEN_AT_LEAST_S + 6 * 3600 <= 24 * 3600, "with a pull every six hours a held load waits at most a day"


def problems(tmp_path, text):
    (tmp_path / "j.toml").write_text(text)
    (tmp_path / "p.toml").write_text(PROFILES)
    return reg.problems(tmp_path / "j.toml", tmp_path / "p.toml")


def test_check_refuses_then_needs_it_could_not_honour(tmp_path):
    assert problems(tmp_path, JOBS) == []
    bad = JOBS.replace('qv4-load-b = ["c2", "c3"]', 'qv4-load-b = ["c2", "c3"]\nqv4-load-c = ["c4"]\nqv4-always = []')
    assert problems(tmp_path, bad) == ["qv4-pull: then_needs names 'qv4-load-c', which its then does not",
                                       "qv4-pull: then_needs for 'qv4-always' names no key (a list of what must have moved)"]
    pieced = JOBS.replace('command = ["true"]\nevery_s = 21600', 'command = ["true"]\npieces = true\npieces_command = ["x"]\nevery_s = 21600')
    assert "qv4-pull: then_needs on a job cut into pieces: only a job run once reports what moved" in problems(tmp_path, pieced)


def test_the_jobtype_stays_hashable():
    jt = reg.load()["qv4-mcp-pull"]
    hash(jt.then_needs)
    assert dataclasses.replace(jt).then_needs == jt.then_needs
