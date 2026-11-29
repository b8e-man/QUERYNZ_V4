"""What a pull moved, written for the worker (30 November 2026: every pull
queued every lane load, each a wipe and refill of its tables, with nothing
new; node1's WAL ran at 120-150 GB a day against 64). A corpus moved when a
record landed or was caught, a change landed, or a file landed; the list
goes to QV4_MOVED, and jobs.toml `then_needs` holds back a load whose
corpora did not move."""
from __future__ import annotations

import json

from support import mcpsource as M


def quiet(name, n=101887):
    """A corpus as pull_all reports one with nothing new (row 8391's courts line, 29 November)."""
    return {"corpus": name, "from": n, "to": n, "pages": 0, "landed": 0, "held": 0, "caught": 0, "drift": 0,
            "total": n, "stopped": "nothing new", "source_cursor": n,
            "changes": {"since": "2026-11-28T00:00:00Z", "changes": 0, "changed": 0, "unchanged": 0, "caught": 0,
                        "drift": 0, "pages": 0, "stopped": "end"}}


def test_nothing_new_moves_nothing():
    res = {"courts": quiet("courts"), "beehive": quiet("beehive", 5)}
    assert "courts: 101887→101887 of 101887, 0 landed, 0 held, 0 caught, 0 drift (nothing new)" in M.summary(res)
    assert M.moved(res) == []


def test_a_record_landed_caught_or_changed_or_a_file_landed_moves_its_corpus():
    landed = {**quiet("a"), "landed": 3, "to": 101890}
    caught = {**quiet("b"), "caught": 1}
    changed = {**quiet("c"), "changes": {**quiet("c")["changes"], "changed": 2, "unchanged": 7}}
    unchanged = {**quiet("d"), "held": 4, "changes": {**quiet("d")["changes"], "unchanged": 9}}
    files = {**quiet("e"), "files": {"landed": 1, "held": 0, "caught": 0, "calls": 1, "waiting": 0, "stopped": "end"}}
    files_held = {**quiet("f"), "files": {"landed": 0, "held": 5, "caught": 0, "calls": 0, "waiting": 0, "stopped": "end"}}
    failed = {"corpus": "g", "error": "McpError: boom"}
    res = {"a": landed, "b": caught, "c": changed, "d": unchanged, "e": files, "f": files_held, "g": failed}
    assert M.moved(res) == ["a", "b", "c", "e"], "held is not new, and a failed corpus is left out"


def test_the_file_is_written_whole_and_not_at_all_without_a_path(tmp_path):
    path = tmp_path / "moved.json"
    M.write_moved(str(path), ["courts", "beehive"])
    assert json.loads(path.read_text()) == {"moved": ["courts", "beehive"]}
    assert not list(tmp_path.glob("*.tmp"))
    M.write_moved(None, ["x"])
    M.write_moved("", ["x"])
    assert [p.name for p in tmp_path.iterdir()] == ["moved.json"]
