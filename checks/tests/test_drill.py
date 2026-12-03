"""The drill's instrument (checks/drill.py), on readings made by hand: a probe that sees what this box would give,
and a summary that says how long each service was dark."""
from checks import drill


def _db(workers, primary=True, clock=("node1", 120, "ok")):
    return lambda me: {"ok": True, "primary": primary, "workers": workers,
                       "clock": {"box": clock[0], "age_s": clock[1], "outcome": clock[2]}}


def test_a_box_with_everything_up_is_all_green():
    r = drill.probe("node1", http=lambda p: True, port=lambda p: True,
                    database=_db({"node1": {"box": "node1", "state": "up", "age_s": 4},
                                  "node2": {"box": "node2", "state": "up", "age_s": 6}}))
    assert all(r[k] for k in drill.ITEMS) and r["other_worker_state"] == "up"
    assert "all answer" in drill.line(r)


def test_the_survivor_names_what_it_lacks_and_sees_the_other_go_silent():
    r = drill.probe("node1", http=lambda p: p != 8420, port=lambda p: False,
                    database=_db({"node1": {"box": "node1", "state": "up", "age_s": 4},
                                  "node2": {"box": "node2", "state": "silent", "age_s": 400}}))
    assert not r["board"] and not r["tunnel"] and r["report"] and r["worker"]
    assert r["other_worker_state"] == "silent" and r["other_worker_age_s"] == 400
    assert "RED board, tunnel" in drill.line(r)


def test_a_database_that_does_not_answer_is_red_and_its_worker_unknown():
    r = drill.probe("node2", http=lambda p: True, port=lambda p: True, database=lambda me: {"ok": False, "error": "x"})
    assert not r["database"] and not r["worker"] and r["clock"] is None


def test_stuck_counts_this_user_s_processes_waiting_on_a_disk(tmp_path):
    for pid, state in (("101", "S"), ("102", "D"), ("103", "D")):
        (tmp_path / pid).mkdir()
        (tmp_path / pid / "stat").write_text(f"{pid} (python (x)) {state} 1 2 3\n")
    (tmp_path / "self").mkdir()
    assert drill.stuck(str(tmp_path)) == 2


def test_the_summary_measures_the_longest_dark_stretch():
    def reading(sec, board):
        return {"at": f"2026-12-04T10:30:{sec:02d}+13:00", "box": "node1", "board": board, "report": True,
                "scan": True, "site": True, "model": True, "tunnel": True, "database": True, "worker": True,
                "clock": {"box": "node1", "age_s": 10}, "other_worker_state": "silent"}
    s = drill.summarise([reading(0, True), reading(10, False), reading(20, False), reading(30, False),
                         reading(40, True), reading(50, False)])
    assert s["board"] == {"readings": 6, "red": 4, "longest_dark_s": 20, "first_red": "2026-12-04T10:30:10+13:00",
                          "last_red": "2026-12-04T10:30:50+13:00"}
    assert s["report"]["red"] == 0 and s["clock_boxes"] == ["node1"] and s["other_worker_states"] == ["silent"]
