"""node1's root script for soft mounts (failover tranche 6): it rewrites only node2's nfs lines, says soft on each,
drops `hard`, leaves every other line byte for byte, is the same on a second run, and refuses to act without root.
The rewrite is read back by the checks board's own reader (`checks.boxes.network_mounts`)."""
from __future__ import annotations

import os
import subprocess

from checks import boxes

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPT = os.path.join(REPO, "support", "installer", "root", "node1-soft-mounts.sh")

# node1's fstab of 3 December 2026, its disks' UUIDs shortened
FSTAB = """# /etc/fstab
UUID=5cc6 /mnt/hdd1 ext4 defaults,nofail,x-systemd.device-timeout=10s 0 2
UUID=3f76 /mnt/hdd2 ext4 defaults,nofail,x-systemd.device-timeout=10s 0 2
10.0.0.2:/mnt/hdd2/qv4-docs /mnt/hdd2/qv4-docs nfs4 _netdev,lookupcache=positive,nofail,x-systemd.automount,x-systemd.mount-timeout=10s 0 0
10.0.0.2:/home/user/querynzv4-work /home/user/querynzv4-work nfs4 _netdev,lookupcache=positive,nofail,x-systemd.automount,x-systemd.mount-timeout=10s 0 0
10.0.0.2:/home/user/Git\\040Repos/QueryNZ_V3 /mnt/qv4-old-live nfs4 ro,hard,_netdev,lookupcache=positive,nofail,x-systemd.automount,x-systemd.mount-timeout=10s 0 0
#10.0.0.2:/mnt/old /mnt/old nfs4 defaults 0 0
"""


def _new(tmp_path, text=FSTAB):
    f = tmp_path / "fstab"
    f.write_text(text)
    p = subprocess.run(["bash", SCRIPT, "--print-new", str(f)], capture_output=True, text=True, timeout=30)
    assert p.returncode == 0, p.stderr
    return p.stdout


def test_only_node2_s_nfs_lines_change_and_each_says_soft(tmp_path):
    new = _new(tmp_path)
    old_lines, new_lines = FSTAB.splitlines(), new.splitlines()
    assert len(old_lines) == len(new_lines)
    for a, b in zip(old_lines, new_lines):
        if a.startswith("10.0.0.2:"):
            opts = b.split()[3].split(",")
            assert opts[:3] == ["soft", "timeo=150", "retrans=2"] and "hard" not in opts, b
            assert b.split()[:3] == a.split()[:3] and b.split()[4:] == a.split()[4:]
        else:
            assert a == b, "every other line, the commented one included, stays byte for byte"
    assert "Git\\040Repos" in new, "the escaped space in a path is kept"


def test_a_second_run_changes_nothing(tmp_path):
    once = _new(tmp_path)
    assert _new(tmp_path, once) == once


def test_the_checks_board_reads_the_rewrite_as_soft(tmp_path):
    new = tmp_path / "new"
    new.write_text(_new(tmp_path))
    empty = tmp_path / "mounts"
    empty.write_text("")
    before = boxes.network_mounts(str(tmp_path / "fstab"), str(empty), own="10.0.0.1")
    after = boxes.network_mounts(str(new), str(empty), own="10.0.0.1")
    assert len(before) == len(after) == 3 and not any(m["soft"] for m in before) and all(m["soft"] for m in after)


def test_without_root_it_changes_nothing(tmp_path):
    if os.geteuid() == 0:
        return
    p = subprocess.run(["bash", SCRIPT], capture_output=True, text=True, timeout=30)
    assert p.returncode == 1 and "run with sudo" in p.stdout
    p = subprocess.run(["bash", SCRIPT, "--undo"], capture_output=True, text=True, timeout=30)
    assert p.returncode == 1 and "run with sudo" in p.stdout
