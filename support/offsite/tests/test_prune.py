"""Prune (THE BACKUP REWORK): it deletes only a version no kept copy names, whose lock has lapsed, under `qv4/<stamp>/`,
and refuses when a kept copy's manifest cannot be read. A locked, versioned fake bucket; no network."""
import datetime as dt
import os

import pytest

from support.offsite import copy as C
from support.offsite import prune as PR
from support.offsite.tests.fake_bucket import LockedBucket
from support.offsite.tests.test_extend import needed_keys, night, setup
from support.offsite.tests.test_nospool import MONDAY, PASS


def history(tmp_path, days=60):
    """Nights in extend mode; the spooled tree changes every night, so each night supersedes the last's object."""
    spool, bucket, trees, spooled, _root = setup(tmp_path)
    mans = []
    for d in range(days):
        (spooled / "one.txt").write_bytes(f"night {d}".encode())
        (spooled / "two.txt").write_bytes(f"night {d} too".encode())
        _, man = night(spool, bucket, trees, MONDAY + dt.timedelta(days=d), "extend")
        mans.append(man)
    return spool, bucket, mans


def loader(spool):
    return PR.spool_manifests(spool, passphrase=PASS)


def test_prune_deletes_only_unneeded_lapsed_versions_and_never_a_kept_copy_s(tmp_path):
    spool, bucket, mans = history(tmp_path)
    now = bucket.now
    kept = C.kept_stamps([m["stamp"] for m in mans], now)
    needed = set().union(*(needed_keys(m) for m in mans if m["stamp"] in kept))
    bucket.upload_file(__file__, "b", "qv4/notes.txt")                  # not a copy's object
    before = {k: list(v) for k, v in bucket.versions.items()}
    dry = PR.prune(bucket, "b", loader(spool), now, log=lambda *a: None)
    assert dry["deleted"] == 0 and bucket.versions == before and bucket.count("delete_object") == 0, "dry run"
    assert dry["deletable"] and dry["other"] == 1 and dry["deletable_bytes"] > 0
    held_key, held_vid, _ = dry["deletable"][0]                         # one not needed, its lock not yet lapsed
    next(v for v in bucket.versions[held_key] if v["vid"] == held_vid)["until"] = (
        now.astimezone(dt.timezone.utc) + dt.timedelta(days=5))
    p = PR.prune(bucket, "b", loader(spool), now, delete=True, log=lambda *a: None)
    assert p["locked"] == 1 and p["deleted"] == len(dry["deletable"]) - 1 and p["failed"] == 0
    assert bucket.has(held_key), "an unlapsed lock is never deleted"
    for k in needed:
        assert bucket.has(k), f"{k}: a kept copy names it"
    deleted = {c[1] for c in bucket.calls if c[0] == "delete_object"}
    assert not deleted & needed and held_key not in deleted and "qv4/notes.txt" not in deleted
    assert {k for k, _v, _s in dry["deletable"]} - {held_key} == deleted
    assert not any(k in bucket.versions for k in deleted)
    # the next dry run finds only the held one, still locked
    again = PR.prune(bucket, "b", loader(spool), now, log=lambda *a: None)
    assert (len(again["deletable"]), again["locked"]) == (0, 1)


def test_prune_refuses_without_the_newest_manifest(tmp_path):
    spool, bucket, mans = history(tmp_path, days=3)
    os.rename(os.path.join(spool, "manifest.json"), os.path.join(spool, "manifest.gone"))
    os.remove(os.path.join(spool, "objects", mans[-1]["stamp"], "manifest.json.gpg"))
    with pytest.raises(PR.Refused, match="newest"):
        PR.prune(bucket, "b", loader(spool), bucket.now, delete=True, log=lambda *a: None)
    assert bucket.count("delete_object") == 0


def test_prune_refuses_on_an_unreadable_kept_manifest(tmp_path):
    spool, bucket, mans = history(tmp_path, days=3)
    with open(os.path.join(spool, "objects", mans[0]["stamp"], "manifest.json.gpg"), "wb") as f:
        f.write(b"not a sealed manifest")
    with pytest.raises(PR.Refused, match=mans[0]["stamp"]):
        PR.prune(bucket, "b", loader(spool), bucket.now, delete=True, log=lambda *a: None)
    with pytest.raises(PR.Refused):
        PR.prune(LockedBucket(tmp_path / "empty", MONDAY), "b", loader(spool), MONDAY, log=lambda *a: None)


def test_prune_never_touches_a_version_of_a_needed_object_nor_a_run_in_flight(tmp_path):
    spool, bucket, mans = history(tmp_path, days=2)
    newest = mans[-1]
    key = next(k for k in needed_keys(newest) if "tree--c" in k)
    bucket.upload_file(__file__, "b", key)                       # an old resend's second version of a needed object
    bucket.versions[key][0]["until"] = None                      # and its first version unlocked
    bucket.upload_file(__file__, "b", f"qv4/{'29991231T000000'}/half-sent.gpg")
    bucket.versions[f"qv4/29991231T000000/half-sent.gpg"][0]["until"] = None
    bucket.now = MONDAY + dt.timedelta(days=200)
    p = PR.prune(bucket, "b", loader(spool), bucket.now, delete=True, log=lambda *a: None)
    deleted = {c[1] for c in bucket.calls if c[0] == "delete_object"}
    assert key not in deleted and len(bucket.versions[key]) == 2
    assert "qv4/29991231T000000/half-sent.gpg" not in deleted
    assert p["failed"] == 0


def test_prune_never_touches_anything_outside_qv4(tmp_path):
    """The old estate's `push/` keeps its current objects too (the current-version expiry unticked, 6 December 2026):
    prune lists only `qv4/`, and a key outside it is never deleted even if a listing were to return one."""
    spool, bucket, mans = history(tmp_path, days=40)
    for key in ("push/20261001/dump.gpg", "qv4x/20261001T000000/a.gpg", "qv4"):
        bucket.upload_file(__file__, "b", key)
        bucket.versions[key][0]["until"] = None
    real = bucket.list_object_versions
    bucket.list_object_versions = lambda Bucket, Prefix="", **kw: real(Bucket, Prefix="", **kw)   # ignores the prefix
    p = PR.prune(bucket, "b", loader(spool), bucket.now, delete=True, log=lambda *a: None)
    deleted = {c[1] for c in bucket.calls if c[0] == "delete_object"}
    assert deleted and all(k.startswith("qv4/") for k in deleted)
    assert all(bucket.has(k) for k in ("push/20261001/dump.gpg", "qv4x/20261001T000000/a.gpg", "qv4"))
    assert p["other"] == 3 and p["failed"] == 0


def test_the_prune_key_is_its_own_and_is_never_the_upload_key():
    assert PR.PRUNE_ENV != C.ENV_FILE and PR.PRUNE_ENV.endswith("offsite-prune.env")
    src = open(PR.__file__).read()
    assert "OFFSITE_DELETE_KEY_ID" in src and '"OFFSITE_KEY_ID"' not in src
