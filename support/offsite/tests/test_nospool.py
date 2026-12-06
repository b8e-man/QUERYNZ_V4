"""A tree with no spool copy (the council store, Arthur 6 December 2026): its objects are made from the store's own
files when first sent and again when sent again, paced by a night's budget, and a restore brings the files back.
Synthetic stores in tmp folders and a fake bucket; gpg and zstd run for real; no network, no database."""
import datetime as dt
import hashlib
import json
import os
import random
import shutil

import pytest

from support.offsite import copy as C
from support.offsite import pieces as P
from support.offsite import restore as R

PASS = "test-pass"
ENV = {"OFFSITE_PASSPHRASE": PASS, "OFFSITE_BUCKET": "b"}
MONDAY = dt.datetime(2026, 10, 26, 20, 0).astimezone()


class FakeBucket:
    """upload_file / download_file over a folder; every put is listed."""

    def __init__(self, folder):
        self.folder, self.puts = str(folder), []

    def upload_file(self, path, bucket, key):
        dst = os.path.join(self.folder, bucket, key)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(path, dst)
        self.puts.append(key)

    def download_file(self, bucket, key, path):
        shutil.copyfile(os.path.join(self.folder, bucket, key), path)

    def has(self, key):
        return os.path.exists(os.path.join(self.folder, "b", key))


def no_database(*a):
    raise AssertionError("a tree test touched a database")


def doc(root, data: bytes) -> str:
    sha = hashlib.sha256(data).hexdigest()
    os.makedirs(os.path.join(root, sha[:2]), exist_ok=True)
    with open(os.path.join(root, sha[:2], sha), "wb") as f:
        f.write(data)
    return sha


def store(tmp_path, n, size=1000, start=0):
    root = tmp_path / "councils"
    root.mkdir(exist_ok=True)
    # bytes that do not compress, as a council PDF barely does: a budget counts sealed bytes
    return str(root), [doc(str(root), random.Random(i).randbytes(size)) for i in range(start, start + n)]


def night(spool, bucket, root, now, night_bytes=10**12, pack_bytes=10**9, log=None):
    r = C.Run(now=now, spool=spool, env=ENV, client=bucket, connect=no_database, log=log or (lambda *a: None))
    man = r.run(databases={}, trees={"c": (root, P.SEND, "test", ())},
                tree_options={"c": {"spool": False, "night_bytes": night_bytes, "pack_bytes": pack_bytes}})
    return r, man


def bucket_source(tmp_path, bucket, name="work"):
    return R.Source("bucket", str(tmp_path / name), client=bucket, bucket="b")


def restored(tmp_path, man, src, name="back", sample=None):
    return R.restore_tree("c", man["trees"]["c"], src, PASS, str(tmp_path / name), log=lambda *a: None,
                          sample_bytes=sample)


def test_the_council_store_is_a_spool_less_tree_after_every_other():
    assert P.TREES["qv4-docs-councils"][:2] == ("/home/user/qv4-docs-councils", P.SEND)
    assert P.TREE_OPTIONS["qv4-docs-councils"]["spool"] is False
    assert P.TREE_OPTIONS["qv4-docs-councils"]["night_bytes"] <= 60_000_000_000
    assert all(len(v) == 4 for v in P.TREES.values()), "support.oldcopy.consumed unpacks four"


def test_objects_are_made_from_the_store_kept_nowhere_and_restored_from_the_bucket(tmp_path):
    root, shas = store(tmp_path, 5)
    (tmp_path / "councils" / shas[0][:2] / (shas[0] + ".tmp123")).write_bytes(b"half a landing")
    (tmp_path / "councils" / ".held-on-both").write_text("x")
    (tmp_path / "councils" / "ab").mkdir(exist_ok=True)
    (tmp_path / "councils" / "ab" / ".ab12.XXXX").write_bytes(b"rsync temp")
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    r, man = night(spool, bucket, root, MONDAY, pack_bytes=2500)
    t = man["trees"]["c"]
    assert t["spool"] is False and t["sent_files"] == 5 and t["left"] == 0 and len(t["packs"]) == 3
    assert sorted(f[0] for p in t["packs"].values() for f in p["files"]) == sorted(shas)
    for p in t["packs"].values():
        assert bucket.has(f"qv4/{p['stamp']}/{p['object']}")
        assert not os.path.exists(r.object_path(p["stamp"], p["object"])), "no spool copy"
        assert all(size == 1000 for _sha, size in p["files"])
    assert not os.listdir(os.path.join(spool, "nospool-tmp"))
    assert not [n for n in os.listdir(os.path.join(spool, "objects", man["stamp"])) if "tree--c" in n]
    rec = restored(tmp_path, man, bucket_source(tmp_path, bucket))
    assert (rec["files"], rec["equal"], rec["bad"], rec["sampled"]) == (5, 5, 0, False)
    back = tmp_path / "back" / "trees" / "c"
    assert sorted(p.name for p in back.glob("*/*")) == sorted(shas)
    s = C.summary(man)["nospool"]["c"]
    assert (s["files"], s["objects"], s["sent_files"], s["left"]) == (5, 3, 5, 0)


def test_a_night_sends_only_new_files_and_the_restore_takes_every_night(tmp_path):
    root, first = store(tmp_path, 3)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    _, man1 = night(spool, bucket, root, MONDAY)
    _, more = store(tmp_path, 2, start=10)
    _, man2 = night(spool, bucket, root, MONDAY + dt.timedelta(days=1))
    t = man2["trees"]["c"]
    assert t["sent_files"] == 2 and len(t["packs"]) == 2
    assert {p["stamp"] for p in t["packs"].values()} == {man1["stamp"], man2["stamp"]}
    _, man3 = night(spool, bucket, root, MONDAY + dt.timedelta(days=2))
    assert man3["trees"]["c"]["sent_files"] == 0 and man3["trees"]["c"]["objects"] == []
    rec = restored(tmp_path, man3, bucket_source(tmp_path, bucket))
    assert (rec["files"], rec["equal"], rec["bad"]) == (5, 5, 0)


def test_a_night_carries_at_most_its_budget_and_the_rest_waits(tmp_path):
    root, shas = store(tmp_path, 6, size=6000)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    _, man = night(spool, bucket, root, MONDAY, night_bytes=1, pack_bytes=12_000)
    t = man["trees"]["c"]
    assert t["sent_files"] == 2 and t["left"] == 4, "the first object of a night always goes; nothing after it"
    _, man = night(spool, bucket, root, MONDAY + dt.timedelta(days=1), night_bytes=3_000, pack_bytes=12_000)
    assert man["trees"]["c"]["sent_files"] == 2 and man["trees"]["c"]["left"] == 2
    _, man = night(spool, bucket, root, MONDAY + dt.timedelta(days=2), night_bytes=10**9, pack_bytes=12_000)
    assert man["trees"]["c"]["left"] == 0 and man["trees"]["c"]["files"] == 6
    assert restored(tmp_path, man, bucket_source(tmp_path, bucket))["equal"] == 6


def test_the_same_files_make_the_same_plain_bytes(tmp_path):
    root, shas = store(tmp_path, 3)
    files = [[s, os.path.getsize(C.store_path(root, s))] for s in shas]
    a = C.seal_pack(str(tmp_path / "a"), root, files, PASS)
    b = C.seal_pack(str(tmp_path / "b"), root, files, PASS)
    assert a["sha256"] == b["sha256"] and a["plain_bytes"] == b["plain_bytes"]
    assert open(tmp_path / "a", "rb").read() != open(tmp_path / "b", "rb").read(), "gpg salts each sealing"
    os.utime(C.store_path(root, shas[0]), ns=(1, 1))            # a time the store moved means nothing
    assert C.seal_pack(str(tmp_path / "c"), root, files, PASS)["sha256"] == a["sha256"]


def test_an_ageing_object_is_made_again_checked_and_sent_again_under_its_name(tmp_path):
    root, shas = store(tmp_path, 4)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    _, man = night(spool, bucket, root, MONDAY, pack_bytes=2000)
    keys = sorted(f"qv4/{p['stamp']}/{p['object']}" for p in man["trees"]["c"]["packs"].values())
    assert len(keys) == 2
    first_bytes = {k: open(os.path.join(bucket.folder, "b", k), "rb").read() for k in keys}
    bucket.puts.clear()
    r, man = night(spool, bucket, root, MONDAY + dt.timedelta(days=P.REFRESH_DAYS + 1))
    assert sorted(k for k in bucket.puts if "tree--c" in k) == keys
    assert r.refreshed["made_again"] == 2 and r.refreshed["oldest_days"] == 0
    for k in keys:      # sealed again (gpg salts it), the same plain bytes
        assert open(os.path.join(bucket.folder, "b", k), "rb").read() != first_bytes[k]
    again = json.load(open(os.path.join(spool, "sent_again.json")))
    assert {f"qv4/{k}" for k in again if "tree--c" in k} == set(keys)
    assert not os.listdir(os.path.join(spool, "nospool-tmp"))
    rec = restored(tmp_path, man, bucket_source(tmp_path, bucket, "w2"))
    assert (rec["files"], rec["equal"], rec["bad"]) == (4, 4, 0)
    bucket.puts.clear()
    night(spool, bucket, root, MONDAY + dt.timedelta(days=P.REFRESH_DAYS + 2))
    assert not [k for k in bucket.puts if "tree--c" in k], "once, until it ages again"


def test_sending_again_is_spread_by_the_night_budget(tmp_path):
    root, shas = store(tmp_path, 4, size=6000)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    _, man = night(spool, bucket, root, MONDAY, pack_bytes=6000)
    assert len(man["trees"]["c"]["packs"]) == 4
    one = max(p["bytes"] for p in man["trees"]["c"]["packs"].values())
    bucket.puts.clear()
    r, _ = night(spool, bucket, root, MONDAY + dt.timedelta(days=P.REFRESH_DAYS + 1), night_bytes=2 * one)
    assert r.refreshed["made_again"] == 2 and r.refreshed["held_back"] == 2 and r.refreshed["due"] == 2
    r, _ = night(spool, bucket, root, MONDAY + dt.timedelta(days=P.REFRESH_DAYS + 2), night_bytes=2 * one)
    assert r.refreshed["made_again"] == 2 and r.refreshed["due"] == 0


def test_an_object_near_the_bucket_s_limit_goes_before_new_files(tmp_path):
    root, shas = store(tmp_path, 2, size=6000)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    _, man = night(spool, bucket, root, MONDAY, pack_bytes=6000)
    one = max(p["bytes"] for p in man["trees"]["c"]["packs"].values())
    store(tmp_path, 3, size=6000, start=50)
    r, man = night(spool, bucket, root, MONDAY + dt.timedelta(days=C.URGENT_DAYS), night_bytes=3 * one + 100,
                   pack_bytes=6000)
    t = man["trees"]["c"]
    assert t["sent_files"] == 1 and t["left"] == 2, "two objects sent again first, one new file in what was left"
    assert r.refreshed["made_again"] == 0 and r.refreshed["oldest_days"] == 0


def test_a_changed_store_file_is_never_sent_as_the_old_object(tmp_path):
    root, shas = store(tmp_path, 2)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    night(spool, bucket, root, MONDAY, pack_bytes=10**9)
    with open(C.store_path(root, shas[1]), "r+b") as f:    # the same size, other bytes
        f.write(b"X")
    bucket.puts.clear()
    r, man = night(spool, bucket, root, MONDAY + dt.timedelta(days=P.REFRESH_DAYS + 1))
    assert not [k for k in bucket.puts if "tree--c" in k]
    assert r.refreshed["failed"] == 1 and r.refreshed["due"] == 1
    assert any("do not hash to its name" in w for w in man["warnings"] + r.warnings)


def test_a_bad_new_file_is_left_out_with_a_warning_and_the_rest_go(tmp_path):
    root, shas = store(tmp_path, 3)
    bad = "ab" + "0" * 62
    os.makedirs(os.path.join(root, "ab"), exist_ok=True)
    open(C.store_path(root, bad), "wb").write(b"not its hash")
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    _, man = night(spool, bucket, root, MONDAY)
    t = man["trees"]["c"]
    assert t["sent_files"] == 3 and t["left"] == 0
    assert bad not in {f[0] for p in t["packs"].values() for f in p["files"]}
    assert any(bad in w for w in man["warnings"])


def test_an_absent_root_keeps_the_earlier_objects(tmp_path):
    root, shas = store(tmp_path, 2)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    _, man1 = night(spool, bucket, root, MONDAY)
    os.rename(root, root + ".gone")
    _, man2 = night(spool, bucket, root, MONDAY + dt.timedelta(days=1))
    assert man2["trees"]["c"]["packs"] == man1["trees"]["c"]["packs"] and man2["trees"]["c"]["absent"]
    assert any("root is not on this box" in w for w in man2["warnings"])


def test_a_killed_run_resumes_without_sending_an_object_twice(tmp_path):
    root, shas = store(tmp_path, 3)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    real = bucket.upload_file
    calls = []

    def dies_on_second(path, b, key):
        calls.append(key)
        if len(calls) == 2:
            raise KeyboardInterrupt("killed")
        real(path, b, key)
    bucket.upload_file = dies_on_second
    with pytest.raises(KeyboardInterrupt):
        night(spool, bucket, root, MONDAY, pack_bytes=1000)
    bucket.upload_file = real
    bucket.puts.clear()
    _, man = night(spool, bucket, root, MONDAY + dt.timedelta(hours=2), pack_bytes=1000)
    t = man["trees"]["c"]
    assert len(t["packs"]) == 3 and t["sent_files"] == 3
    assert len([k for k in bucket.puts if "tree--c" in k]) == 2
    assert restored(tmp_path, man, bucket_source(tmp_path, bucket))["equal"] == 3


def test_a_local_rehearsal_makes_the_objects_again_from_the_store(tmp_path):
    root, shas = store(tmp_path, 3)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    _, man = night(spool, bucket, root, MONDAY, pack_bytes=1000)
    rec = restored(tmp_path, man, R.Source("local", str(tmp_path / "w"), spool=spool))
    assert (rec["files"], rec["equal"], rec["bad"]) == (3, 3, 0)
    pack = next(iter(man["trees"]["c"]["packs"].values()))
    pack["sha256"] = "0" * 64                       # a store that moved under the record is refused, not restored
    with pytest.raises(RuntimeError, match="differs"):
        restored(tmp_path, man, R.Source("local", str(tmp_path / "w2"), spool=spool), name="b2")


def test_the_restore_check_can_fail(tmp_path):
    root, shas = store(tmp_path, 2)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    _, man = night(spool, bucket, root, MONDAY)
    pack = next(iter(man["trees"]["c"]["packs"].values()))
    pack["files"].append(["cd" + "1" * 62, 5])     # named by the manifest, not in the object
    assert restored(tmp_path, man, bucket_source(tmp_path, bucket))["bad"] == 1


def test_the_rehearsal_restores_a_sample_the_fetch_and_restore_agree_on(tmp_path):
    root, shas = store(tmp_path, 8)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    _, man = night(spool, bucket, root, MONDAY, pack_bytes=1000)
    tm = man["trees"]["c"]
    assert len(tm["packs"]) == 8
    want = 2.5 * next(iter(tm["packs"].values()))["plain_bytes"]
    some = C.pack_sample(tm, want)
    assert len(some) == 3 and some == C.pack_sample(tm, want)
    names = sorted(tm["packs"])
    assert f"{some[0]['stamp']}/{some[0]['object']}" == names[0] and f"{some[-1]['stamp']}/{some[-1]['object']}" == names[-1]
    need = R.objects_needed({"databases": {}, "pieces": {}, "trees": {"c": tm}}, sample_bytes=want)
    assert need == [(p["stamp"], p["object"]) for p in some]
    assert len(R.objects_needed({"databases": {}, "pieces": {}, "trees": {"c": tm}})) == 8
    rec = restored(tmp_path, man, bucket_source(tmp_path, bucket), sample=want)
    assert (rec["objects"], rec["objects_held"], rec["sampled"], rec["bad"]) == (3, 8, True, 0)


def test_a_local_only_run_leaves_a_spool_less_tree_alone(tmp_path):
    root, shas = store(tmp_path, 2)
    r = C.Run(local_only=True, now=MONDAY, spool=str(tmp_path / "spool"), env=ENV, connect=no_database,
              log=lambda *a: None)
    man = r.run(databases={}, trees={"c": (root, P.SEND, "test", ())}, tree_options={"c": {"spool": False}})
    assert "c" not in man["trees"]


def test_the_receipts_do_not_read_council_files_from_the_manifest(tmp_path):
    """Nothing for the receipt rule changes: council receipts stay on the two-box rule, and the copy's manifest
    names a council file in a form the receipts' reader of backed-up hashes does not take."""
    from support.mcpsource import receipts
    root, shas = store(tmp_path, 2)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    night(spool, bucket, root, MONDAY)
    _stamp, held = receipts.backed_up(os.path.join(spool, "manifest.json"))
    assert not held & {bytes.fromhex(s) for s in shas}


def test_the_council_store_waits_for_the_next_night_when_the_run_is_late(tmp_path, monkeypatch):
    """The deadline survives the extra tree: no new object begun after NOSPOOL_STOP_S, none sent again after
    REFRESH_STOP_S; what is left is counted and waits."""
    root, shas = store(tmp_path, 3)
    spool, bucket = str(tmp_path / "spool"), FakeBucket(tmp_path / "bucket")
    assert C.NOSPOOL_STOP_S < C.REFRESH_STOP_S
    monkeypatch.setattr(C, "NOSPOOL_STOP_S", -1)
    _, man = night(spool, bucket, root, MONDAY)
    assert (man["trees"]["c"]["sent_files"], man["trees"]["c"]["left"]) == (0, 3)
    monkeypatch.setattr(C, "NOSPOOL_STOP_S", 9000)
    night(spool, bucket, root, MONDAY + dt.timedelta(days=1))
    monkeypatch.setattr(C, "REFRESH_STOP_S", -1)
    bucket.puts.clear()
    r, _ = night(spool, bucket, root, MONDAY + dt.timedelta(days=P.REFRESH_DAYS + 2))
    assert not [k for k in bucket.puts if "tree--c" in k] and r.refreshed["due"] == 1
