"""The council store's board check (checks/council_store.py): both boxes' disks compared alike, neither the reference.
Two tmp folders stand for the two disks."""
import hashlib
import os
import time

from checks import council_store
from support.docstore import landing, sync as S


def put(root, data: bytes, mtime: float = None) -> str:
    sha = hashlib.sha256(data).hexdigest()
    p = landing.path_for(sha, str(root))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)
    if mtime:
        os.utime(p, (mtime, mtime))
    return sha


class Side(S.LocalSide):
    def __init__(self, root, name):
        super().__init__(str(root))
        self.name = name


def test_the_board_check_compares_both_sides_alike(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir(), b.mkdir()
    for x in (b"one", b"two"):
        put(a, x)
        put(b, x)
    here, there = Side(a, "here"), Side(b, "there")
    S.sync("council-meetings", here, there, None, compare_only=True, log=lambda s: None)
    r = council_store.check(here=here, there=there)
    assert r["ok"], r["items"]
    put(b, b"three", mtime=time.time() - 3 * 86400)                   # on the other side only, old
    r = council_store.check(here=here, there=there)
    files = next(i for i in r["items"] if i["name"] == "files")
    assert not r["ok"] and not files["ok"] and "1 only on the twin (1 older)" in files["detail"]
    r = council_store.check(here=there, there=here)                  # the same from the other box
    assert "1 only here (1 older" in next(i for i in r["items"] if i["name"] == "files")["detail"]


def test_a_store_on_neither_box_is_not_set_up_yet_and_on_one_only_is_red(tmp_path):
    none = council_store.check(here=Side(tmp_path / "x", "here"), there=Side(tmp_path / "y", "there"))
    assert none["ok"] and "not set up yet" in none["items"][0]["detail"]
    (tmp_path / "x").mkdir()
    one = council_store.check(here=Side(tmp_path / "x", "here"), there=Side(tmp_path / "y", "there"))
    assert not one["ok"] and "ABSENT" in one["items"][0]["detail"]
