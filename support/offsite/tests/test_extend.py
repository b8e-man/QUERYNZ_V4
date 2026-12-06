"""THE BACKUP REWORK (Arthur, 6 December 2026): in extend mode an object is sent once and held by pushing its lock date
forward in place; the spool keeps only what is in flight. In resend mode (the default until the console changes are
confirmed) nothing of that runs. A locked, versioned fake bucket; gpg and zstd run for real; no network, no database."""
import datetime as dt
import os

from support.offsite import copy as C
from support.offsite import pieces as P
from support.offsite import restore as R
from support.offsite.tests.fake_bucket import LockedBucket
from support.offsite.tests.test_nospool import ENV, MONDAY, PASS, no_database, store


def setup(tmp_path, default_days=30):
    spooled = tmp_path / "tree"
    spooled.mkdir()
    (spooled / "one.txt").write_bytes(b"one")
    (spooled / "two.txt").write_bytes(b"two")
    root, shas = store(tmp_path, 3)
    trees = {"t": (str(spooled), P.SEND, "test", ()), "c": (root, P.SEND, "test", ())}
    bucket = LockedBucket(tmp_path / "bucket", MONDAY, default_days=default_days)
    return str(tmp_path / "spool"), bucket, trees, spooled, root


def night(spool, bucket, trees, now, mode):
    bucket.now = now
    r = C.Run(now=now, spool=spool, env=ENV, client=bucket, connect=no_database, log=lambda *a: None, mode=mode)
    man = r.run(databases={}, trees=trees, tree_options={"c": {"spool": False, "pack_bytes": 2000}})
    return r, man


def needed_keys(man):
    return {f"qv4/{s}/{o}" for s, o in R.objects_needed(man)} | {f"qv4/{man['stamp']}/manifest.json.gpg"}


def test_resend_is_the_default_until_the_console_changes_are_confirmed():
    assert C.MODE == "resend" and set(C.MODES) == {"resend", "extend"}
    assert C.Run(now=MONDAY, spool="/nonexistent", env=ENV, client=object(), connect=no_database,
                 log=lambda *a: None).mode == "resend"


def test_resend_mode_never_touches_a_lock_and_never_trims(tmp_path):
    spool, bucket, trees, _s, _r = setup(tmp_path)
    for d in (0, 1, P.REFRESH_DAYS + 1):
        r, man = night(spool, bucket, trees, MONDAY + dt.timedelta(days=d), "resend")
    assert bucket.count("get_object_retention") == 0 and bucket.count("put_object_retention") == 0
    assert r.refreshed.get("mode") != "extend" and r.refreshed["made_again"] >= 1     # resend as before
    first = sorted(os.listdir(os.path.join(spool, "objects")))[0]
    assert "tree--t.tar.zst.gpg" in os.listdir(os.path.join(spool, "objects", first)), "the spool keeps everything"
    assert not os.path.exists(os.path.join(spool, C.RETENTION_FILE))


def test_extend_mode_sends_each_object_once_and_extends_only_what_the_copy_needs(tmp_path):
    spool, bucket, trees, spooled, _r = setup(tmp_path)
    r0, man0 = night(spool, bucket, trees, MONDAY, "extend")
    sent_first = [k for k in bucket.puts if "manifest" not in k]
    assert len(sent_first) == 3          # the spooled tree's object and two council objects
    # the first pass reads every needed lock once; the bucket's default lock (30 days) is beyond the 14 ahead
    assert r0.refreshed["read"] == len(needed_keys(man0)) and r0.refreshed["extended"] == 0
    # a night later: a list compare, no call to the bucket at all
    calls = len(bucket.calls)
    r1, man1 = night(spool, bucket, trees, MONDAY + dt.timedelta(days=1), "extend")
    assert [c for c in bucket.calls[calls:] if c[0] != "upload_file"] == [("get_object_retention", f"qv4/{man1['stamp']}/manifest.json.gpg", None)]
    # the spooled tree's file changes: its first object is no longer needed, and is never extended
    (spooled / "one.txt").write_bytes(b"one, changed")
    (spooled / "two.txt").write_bytes(b"two, changed")
    r2, man2 = night(spool, bucket, trees, MONDAY + dt.timedelta(days=2), "extend")
    old_tree = f"qv4/{man0['stamp']}/tree--t.tar.zst.gpg"
    assert old_tree not in needed_keys(man2)
    # until the locks come within 14 days, then the needed ones, and only they, are extended
    bucket.puts.clear()
    calls = len(bucket.calls)
    for d in range(3, 60):
        r, man = night(spool, bucket, trees, MONDAY + dt.timedelta(days=d), "extend")
    put = {c[1] for c in bucket.calls[calls:] if c[0] == "put_object_retention"}
    assert put and put <= set().union(*(needed_keys(m) for m in (man2, man)))
    assert old_tree not in put
    assert f"qv4/{man0['stamp']}/tree--c.p0000.tar.zst.gpg" in put
    assert [k for k in bucket.puts if "manifest" not in k] == [], "nothing sent again in extend mode"
    assert bucket.count("get_object_retention") - calls < 60 + len(needed_keys(man)), "read once per object"
    # every object the newest copy needs is held past the ahead window, and the copy restores from the bucket
    for k in needed_keys(man):
        assert bucket.current(k)["until"] > bucket.now.astimezone(dt.timezone.utc) + dt.timedelta(days=C.EXTEND_AHEAD_DAYS - 1)
    assert r.refreshed["soonest_days"] >= C.EXTEND_AHEAD_DAYS - 1 and not r.refreshed["failed"]
    src = R.Source("bucket", str(tmp_path / "work"), client=bucket, bucket="b")
    assert R.restore_tree("c", man["trees"]["c"], src, PASS, str(tmp_path / "back"), log=lambda *a: None)["equal"] == 3
    assert R.restore_tree("t", man["trees"]["t"], src, PASS, str(tmp_path / "back2"), log=lambda *a: None)["bad"] == 0


def test_an_object_with_no_lock_is_given_one(tmp_path):
    spool, bucket, trees, _s, _r = setup(tmp_path, default_days=None)
    r, man = night(spool, bucket, trees, MONDAY, "extend")
    assert r.refreshed["extended"] == len(needed_keys(man)) and r.refreshed["unlocked"] == 0
    assert all(bucket.current(k)["until"] is not None for k in needed_keys(man))


def test_the_spool_keeps_only_what_is_in_flight_in_extend_mode(tmp_path):
    spool, bucket, trees, spooled, _r = setup(tmp_path)
    night(spool, bucket, trees, MONDAY, "resend")
    (spooled / "one.txt").write_bytes(b"changed")
    (spooled / "two.txt").write_bytes(b"changed too")
    _, man = night(spool, bucket, trees, MONDAY + dt.timedelta(days=1), "resend")
    objects = os.path.join(spool, "objects")
    before = {(s, n) for s in os.listdir(objects) for n in os.listdir(os.path.join(objects, s))}
    assert len([1 for s, n in before if n.startswith("tree--t")]) == 2
    unconfirmed = C.spool_trim(spool, man, {}, MONDAY + dt.timedelta(days=1), dry_run=True)
    assert (unconfirmed["objects"], unconfirmed["kept"]) == (1, 3), "a needed object the bucket has not answered for stays"
    report = C.spool_trim(spool, man, {}, MONDAY + dt.timedelta(days=1), dry_run=True, assume_held=True)
    assert report["objects"] == 2 and report["kept"] == 2, "the two trees' objects go; the two manifests stay"
    assert {(s, n) for s in os.listdir(objects) for n in os.listdir(os.path.join(objects, s))} == before, "dry run"
    r, man = night(spool, bucket, trees, MONDAY + dt.timedelta(days=2), "extend")
    left = {(s, n) for s in os.listdir(objects) for n in os.listdir(os.path.join(objects, s))}
    assert {n for _s, n in left} == {"manifest.json.gpg"}, "only the kept copies' sealed manifests stay"
    assert r.refreshed["trimmed"]["objects"] == 2


def test_a_refused_lock_call_stops_the_pass_and_trims_nothing(tmp_path):
    spool, bucket, trees, _s, _r = setup(tmp_path, default_days=None)
    bucket.deny.add("put_object_retention")
    r, man = night(spool, bucket, trees, MONDAY, "extend")
    assert r.refreshed["failed"] == 1 and r.refreshed["not_reached"] == len(needed_keys(man)) - 1
    assert any("PutObjectRetention" in w for w in r.warnings)
    assert r.refreshed["trimmed"]["objects"] == 0 and "tree--t.tar.zst.gpg" in os.listdir(os.path.join(spool, "objects", man["stamp"]))


def test_an_object_the_bucket_lost_is_sent_from_the_spool_or_counted_missing(tmp_path):
    spool, bucket, trees, _s, _r = setup(tmp_path)
    _, man = night(spool, bucket, trees, MONDAY, "resend")
    tree_key = f"qv4/{man['stamp']}/tree--t.tar.zst.gpg"
    pack_key = next(k for k in needed_keys(man) if "tree--c" in k)
    bucket.expire(tree_key)
    bucket.expire(pack_key)
    bucket.puts.clear()
    r, _ = night(spool, bucket, trees, MONDAY + dt.timedelta(days=1), "extend")
    assert tree_key in bucket.puts and bucket.has(tree_key)
    assert r.refreshed["sent_again"] == 1 and r.refreshed["missing"] == 1
    assert r.refreshed["trimmed"]["objects"] == 0, "a night that missed an object keeps the spool"


def test_a_frozen_table_is_not_read_again_in_extend_mode(tmp_path):
    old = (MONDAY - dt.timedelta(days=P.REFRESH_DAYS)).strftime("%Y%m%dT%H%M%S")
    r = C.Run.__new__(C.Run)
    r.now, r.spool, r.mode = MONDAY, str(tmp_path), "extend"
    r.prev = {"pieces": {"a:s.old": {"sig": "1:0:0:0", "stamp": old}}}
    r.man = {"stamp": MONDAY.strftime("%Y%m%dT%H%M%S"), "kind": "nightly"}
    assert r.wants("a:s.old", "1:0:0:0", P.SEND, True, False) == ""
    r.mode = "resend"
    assert r.wants("a:s.old", "1:0:0:0", P.SEND, True, False) == "refresh"


def test_kept_stamps_are_the_newest_copies_and_the_young_ones():
    now = MONDAY + dt.timedelta(days=100)
    stamps = [(MONDAY + dt.timedelta(days=d)).strftime("%Y%m%dT%H%M%S") for d in range(101)]
    kept = C.kept_stamps(stamps, now)
    assert kept[-1] == stamps[-1] and len(kept) == max(C.KEEP_COPIES, C.KEEP_DAYS + 1)
    sparse = stamps[:3]
    assert C.kept_stamps(sparse, now) == sparse, "old copies are kept while they are the newest few"


def test_extend_mode_without_lock_extension_sends_once_calls_no_lock_and_trims_what_was_sent(tmp_path):
    """EXTEND_LOCKS off (the upload key without s3:PutObjectRetention): nothing sent again, no lock call, and the
    spool still let go, because every object a sent manifest names was uploaded before it."""
    spool, bucket, trees, _s, _r = setup(tmp_path)
    for d in (0, 1, 40, 80):
        bucket.now = MONDAY + dt.timedelta(days=d)
        r = C.Run(now=bucket.now, spool=spool, env=ENV, client=bucket, connect=no_database, log=lambda *a: None,
                  mode="extend", extend_locks=False)
        r.run(databases={}, trees=trees, tree_options={"c": {"spool": False, "pack_bytes": 2000}})
    assert bucket.count("get_object_retention") == 0 and bucket.count("put_object_retention") == 0
    assert len([k for k in bucket.puts if "manifest" not in k]) == 3, "each object sent once, never again"
    left = {n for s in os.listdir(os.path.join(spool, "objects")) for n in os.listdir(os.path.join(spool, "objects", s))}
    assert left == {"manifest.json.gpg"} and r.refreshed["trimmed"]["objects"] == 0, "trimmed on the first night"


