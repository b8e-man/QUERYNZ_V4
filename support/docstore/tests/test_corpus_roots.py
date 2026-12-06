"""A corpus with a root of its own (track M4, the council store on both boxes' second disks): written there, read by sha
from either root, refused when the root is not there; and the two disks kept whole by the sync, deleting nothing,
neither side the reference, each new file verified by sha256 on both sides. Synthetic files in tmp directories."""
import hashlib
import os
import time

import pytest

from support.docstore import landing, sync as S

COUNCIL = "council-meetings"


def put(root, data: bytes, mtime: float = None) -> str:
    sha = hashlib.sha256(data).hexdigest()
    p = landing.path_for(sha, str(root))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    if mtime:
        os.utime(p, (mtime, mtime))
    return sha


@pytest.fixture()
def roots(tmp_path, monkeypatch):
    main, council = tmp_path / "main", tmp_path / "councils"
    main.mkdir()
    council.mkdir()
    monkeypatch.setattr(landing, "ROOT", str(main))
    monkeypatch.setattr(landing, "CORPUS_ROOTS", {COUNCIL: (str(council),)})
    return main, council


def test_one_path_names_the_council_root_on_both_boxes_and_no_box():
    assert landing.CORPUS_ROOTS[COUNCIL] == ("/home/user/qv4-docs-councils",)
    assert landing.roots_from_text("council-meetings=/a,/b; x=/c") == {COUNCIL: ("/a", "/b"), "x": ("/c",)}


def test_a_corpus_writes_to_its_own_root_and_any_sha_is_read_from_either(roots):
    main, council = roots
    assert landing.root_for("beehive") is None and landing.root_for(COUNCIL) == str(council)
    a, b = put(main, b"main store"), put(council, b"council store")
    assert landing.read_bytes(a) == b"main store" and landing.read_bytes(b) == b"council store"
    assert landing.locate(b) == landing.path_for(b, str(council)) and landing.locate("0" * 64) is None
    with pytest.raises(FileNotFoundError):
        landing.read_bytes(b, root=str(main))                # a named root is that root alone
    with pytest.raises(FileNotFoundError):
        landing.read_bytes("0" * 64)


def test_an_absent_corpus_root_refuses_the_landing_and_is_never_made(roots, monkeypatch, tmp_path):
    gone = tmp_path / "unmounted" / "qv4-docs-councils"
    monkeypatch.setattr(landing, "CORPUS_ROOTS", {COUNCIL: (str(gone),)})
    with pytest.raises(landing.RootAbsent):
        landing.root_for(COUNCIL)
    with pytest.raises(landing.RootAbsent):
        landing.write_bytes(b"x", hashlib.sha256(b"x").hexdigest(), str(gone))
    assert not gone.exists() and not gone.parent.exists()


# ── the sync: two local folders standing for the two boxes' disks ─────────────

class Side(S.LocalSide):
    def __init__(self, root, name, free=1000.0):
        super().__init__(str(root))
        self.name, self.free = name, free

    def free_gb(self):
        return self.free


def copier(here, there):
    """rsync --ignore-existing between two local folders: copies what the receiver lacks, never deletes."""
    def copy(direction):
        src, dst = (here, there) if direction == "send" else (there, here)
        for sha in src.listing():
            p = landing.path_for(sha, dst.root)
            if not os.path.exists(p):
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with open(landing.path_for(sha, src.root), "rb") as f, open(p, "wb") as g:
                    g.write(f.read())
        return 0
    return copy


def test_the_sync_brings_both_disks_to_the_union_and_deletes_nothing(tmp_path):
    a, b = tmp_path / "node-a", tmp_path / "node-b"
    a.mkdir(), b.mkdir()
    only_a = [put(a, f"a{i}".encode()) for i in range(3)]
    only_b = [put(b, f"b{i}".encode()) for i in range(2)]
    shared = put(a, b"both")
    put(b, b"both")
    here, there = Side(a, "here"), Side(b, "there")
    res = S.sync(COUNCIL, here, there, copier(here, there), log=lambda s: None)
    assert res["ok"], res["problems"]
    assert set(here.listing()) == set(there.listing()) == set(only_a + only_b + [shared])
    assert res["only_here"] == res["only_there"] == 0 and res["held_on_both"] == 6
    # every file hashed on both sides once, the verified list on both disks
    assert res["verified"] == 6 and res["verified_now"] == 6
    assert S.held_on_both_hex(str(a)) == S.held_on_both_hex(str(b)) == set(only_a + only_b + [shared])
    # a second sync hashes nothing again
    again = S.sync(COUNCIL, here, there, copier(here, there), log=lambda s: None)
    assert again["ok"] and again["verified"] == 6 and again["verified_now"] == 0
    # the run ran from the other box: the same, neither is the reference
    back = S.sync(COUNCIL, Side(b, "here"), Side(a, "there"), copier(Side(b, "here"), Side(a, "there")),
                  log=lambda s: None)
    assert back["ok"] and back["verified"] == 6


def test_a_damaged_copy_on_one_side_is_never_verified_and_turns_the_sync_red(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    sha = put(a, b"the bytes")
    p = landing.path_for(sha, str(b))
    os.makedirs(os.path.dirname(p))
    with open(p, "wb") as f:
        f.write(b"the bytez")                                         # same size, other bytes
    res = S.sync(COUNCIL, Side(a, "here"), Side(b, "there"), None, compare_only=True, log=lambda s: None)
    assert not res["ok"] and res["verify_bad"] == 1 and res["verified"] == 0
    assert any("there" in x for x in res["problems"]) and sha not in S.held_on_both_hex(str(a))


def test_a_side_under_the_floor_receives_nothing_and_an_absent_side_stops_the_run(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    put(a, b"new", mtime=time.time() - 3 * 86400)
    here, there = Side(a, "here"), Side(b, "there", free=120.0)
    res = S.sync(COUNCIL, here, there, copier(here, there), floor_gb=300, log=lambda s: None)
    assert not res["ok"] and any("under the 300 GB floor: nothing sent" in x for x in res["problems"])
    assert there.listing() == {} and res["only_here_old"] == 1
    gone = S.sync(COUNCIL, here, Side(tmp_path / "absent", "there"), copier(here, there), log=lambda s: None)
    assert not gone["ok"] and "not there" in gone["problems"][0] and here.listing()


def test_a_file_in_flight_is_not_a_fault_but_an_old_one_missing_is():
    now = time.time()
    a = {"1" * 64: (5, now - 3600), "2" * 64: (5, now - 40 * 3600)}
    c = S.compare(a, {}, now)
    assert (c["only_here"], c["only_here_old"]) == (2, 1)


def test_the_rsync_never_deletes_and_never_copies_a_temporary_or_dot_file():
    cmd = S.rsync_command("/home/user/qv4-docs-councils/", "10.0.0.1:/home/user/qv4-docs-councils/", 40000, 180)
    assert "--ignore-existing" in cmd and not any("delete" in x for x in cmd)
    assert "--exclude=.*" in cmd and "--exclude=*.tmp*" in cmd and "--bwlimit=40000" in cmd and "--stop-after=180" in cmd
    assert S.twin("node1") == "10.0.0.2" and S.twin("node2") == "10.0.0.1"

