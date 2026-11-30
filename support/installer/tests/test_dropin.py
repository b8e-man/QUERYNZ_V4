"""The twin cable's drop-in, in a folder of the test's own: placed where it is missing, never beside one that already says it,
and nothing of another's is touched. No test reads or writes the box's own network folder."""
from __future__ import annotations

import os

import pytest

from support.installer import __main__ as cli
from support.installer import dropin

OLD = "# the old estate's\n[device-querynz-10g]\nmatch-device=interface-name:enp13s0\nignore-carrier=yes\n"


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / "conf.d"
    d.mkdir()
    (d / "default-wifi-powersave-on.conf").write_text("[connection]\nwifi.powersave = 3\n")
    (tmp_path / "hostname").write_text("node2\n")
    return d, str(tmp_path / "hostname")


def test_a_box_without_the_drop_in_gets_ours_and_the_reload_is_owed_not_run(folder):
    d, host = folder
    assert dropin.plan(str(d), host) == {"device": "enp13s0", "state": "missing", "by": None, "static_hostname": "node2"}
    got = dropin.place(str(d), host)
    assert (got["action"], got["state"], got["by"], got["reload_owed"]) == ("placed", "present", "qv4-10g.conf", dropin.RELOAD)
    assert dropin.says_it((d / "qv4-10g.conf").read_text())
    assert sorted(os.listdir(d)) == ["default-wifi-powersave-on.conf", "qv4-10g.conf"]
    assert dropin.place(str(d), host)["action"] == "none"


def test_the_old_estates_drop_in_counts_and_is_left_as_it_is(folder):
    d, host = folder
    (d / "querynz-10g.conf").write_text(OLD)
    got = dropin.place(str(d), host)
    assert got["action"] == "none" and got["by"] == "querynz-10g.conf" and "reload_owed" not in got
    assert (d / "querynz-10g.conf").read_text() == OLD and not (d / "qv4-10g.conf").exists()


@pytest.mark.parametrize("text", [
    OLD.replace("enp13s0", "enp14s0"), OLD.replace("enp13s0", "enp13s01"), OLD.replace("=yes", "=no"), OLD.replace("ignore-carrier", "#ignore-carrier"),
    OLD.replace("[device-querynz-10g]", "[connection-x]"), "ignore-carrier=yes"])
def test_a_file_that_does_not_say_it_does_not_count(text, folder):
    d, host = folder
    (d / "other.conf").write_text(text)
    assert dropin.plan(str(d), host)["state"] == "missing"


def test_a_box_with_no_static_hostname_is_reported(folder, tmp_path):
    d, _ = folder
    assert dropin.plan(str(d), str(tmp_path / "none"))["static_hostname"] is None


def test_the_command_places_only_when_told_and_the_parity_report_carries_it(folder, monkeypatch, capsys):
    d, host = folder
    monkeypatch.setattr(dropin, "CONF_DIR", str(d))
    monkeypatch.setattr(dropin, "HOSTNAME", host)
    assert cli.main(["network"]) == 1 and not (d / "qv4-10g.conf").exists()
    assert cli.main(["network", "--place"]) == 0 and (d / "qv4-10g.conf").exists()
    assert cli.main(["network"]) == 0
    assert '"state": "present"' in capsys.readouterr().out
