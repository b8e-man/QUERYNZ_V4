"""Either box takes over from the other (ruling 145; Arthur, 3 December 2026: "Each node is supposed to be able to take
over from the other ... ensure that in the future new services are configured in accordance with that goal").

Every unit the repository ships goes on both boxes and every standing service is enabled on both, unless the
installer's ONE_BOX names it with its box and a reason; no unit names a box address unless ADDRESS_OWED says what
clears it; the two boxes' installed sets are compared by `parity`, which `checks.boxes` turns into a red light."""
from __future__ import annotations

import os

from support import installer as inst
from support.installer.tests.test_installer import fake_repo


def test_the_shipped_units_keep_the_both_boxes_rule():
    assert inst.two_box_problems() == []


def test_every_one_box_unit_is_one_the_repository_ships():
    shipped = inst.unit_sources()
    assert set(inst.ONE_BOX) <= set(shipped), "a one-box line for a unit nobody ships is a stale excuse"
    assert set(inst.ADDRESS_OWED) <= set(shipped)


def test_a_new_unit_naming_a_box_address_breaks_the_rule(tmp_path):
    repo = fake_repo(tmp_path)
    (tmp_path / "repo" / "checks" / "jobs" / "qv4-a.service").write_text(
        "[Service]\nExecStart=/bin/true\nEnvironment=X=http://10.0.0.2:9000\n")
    got = inst.two_box_problems(repo)
    assert any("qv4-a.service: names the box address 10.0.0.2" in p for p in got), got


def test_a_one_box_unit_without_a_reason_breaks_the_rule(tmp_path, monkeypatch):
    repo = fake_repo(tmp_path)
    monkeypatch.setattr(inst, "ONE_BOX", {"qv4-a.service": ("node2", "only there")})
    monkeypatch.setattr(inst, "ADDRESS_OWED", {})
    assert any("says why in a sentence" in p for p in inst.two_box_problems(repo))
    monkeypatch.setattr(inst, "ONE_BOX", {"qv4-a.service": ("node3", "the disk it writes is that box's own disk")})
    assert any("is not one of" in p for p in inst.two_box_problems(repo))


def test_a_cleared_address_must_leave_the_owed_list(tmp_path, monkeypatch):
    repo = fake_repo(tmp_path)
    monkeypatch.setattr(inst, "ADDRESS_OWED", {"qv4-a.service": "was owed"})
    assert any("take it out of ADDRESS_OWED" in p for p in inst.two_box_problems(repo))


def test_a_standing_service_is_enabled_on_either_box_and_a_one_box_one_only_on_its_own(tmp_path, monkeypatch):
    repo = fake_repo(tmp_path)
    units_dir = tmp_path / "repo" / "support" / "scheduler" / "units"
    (units_dir / "qv4-board.service").write_text("[Service]\nExecStart=/bin/true\n\n[Install]\nWantedBy=default.target\n")
    (units_dir / "qv4-tunnel.service").write_text("[Service]\nExecStart=/bin/true\n\n[Install]\nWantedBy=default.target\n")
    monkeypatch.setattr(inst, "ONE_BOX", {"qv4-tunnel.service": ("node2", "the key the far end admits is node2's own")})
    for box in ("node1", "node2"):
        units = tmp_path / f"units-{box}"
        units.mkdir()
        calls = []
        done = inst.install_units(repo, str(units), box=box, sh=lambda c: calls.append(c) or (0, ""))
        enabled = [c[-1] for c in calls if c[2] == "enable"]
        assert "qv4-board.service" in enabled and (units / "qv4-board.service").exists(), box
        assert f"qv4-worker@{box}.service" in enabled, box
        if box == "node2":
            assert "qv4-tunnel.service" in enabled and (units / "qv4-tunnel.service").exists()
        else:
            assert "qv4-tunnel.service" not in enabled and not (units / "qv4-tunnel.service").exists()
            assert {"unit": "qv4-tunnel.service", "action": "other box"}.items() <= next(
                d for d in done if d["unit"] == "qv4-tunnel.service").items()


def _place(d, files: dict, wants: list):
    os.makedirs(d, exist_ok=True)
    for n, text in files.items():
        with open(os.path.join(d, n), "w") as f:
            f.write(text)
    w = os.path.join(d, "default.target.wants")
    os.makedirs(w, exist_ok=True)
    for n in wants:
        os.symlink(os.path.join(d, n.replace("node1", "").replace("node2", "")), os.path.join(w, n))


def test_parity_names_what_one_box_has_and_the_other_lacks(tmp_path):
    """The shape measured on 3 December 2026: node2 carries the board and its siblings, node1 none of them."""
    n1, n2 = str(tmp_path / "n1"), str(tmp_path / "n2")
    _place(n1, {"qv4-worker@.service": "w", "qv4-radiance.service": "r", "qv4-worker@node1.service": "w"},
           ["qv4-radiance.service", "qv4-worker@node1.service"])
    _place(n2, {"qv4-worker@.service": "w", "qv4-radiance.service": "r", "qv4-board.service": "b",
                "qv4-mcp-tunnel.service": "t"},
           ["qv4-radiance.service", "qv4-worker@node2.service", "qv4-board.service", "qv4-mcp-tunnel.service"])
    a, b = inst.installed(n1, "node1"), inst.installed(n2, "node2")
    assert "qv4-worker@<box>.service" in a["enabled"] and "qv4-worker@<box>.service" in b["enabled"]
    assert "qv4-worker@<box>.service" not in a["files"], "an instance link is how it is enabled, not a unit placed"
    got = inst.parity(a, b)
    assert got == ["on node2, not node1: qv4-board.service", "enabled on node2, not node1: qv4-board.service"], got
    assert inst.parity(a, a) == []


def test_parity_sees_two_texts_of_one_unit(tmp_path):
    n1, n2 = str(tmp_path / "n1"), str(tmp_path / "n2")
    _place(n1, {"qv4-board.service": "old"}, [])
    _place(n2, {"qv4-board.service": "new"}, [])
    assert inst.parity(inst.installed(n1, "node1"), inst.installed(n2, "node2")) == [
        "different text on the two boxes: qv4-board.service"]
