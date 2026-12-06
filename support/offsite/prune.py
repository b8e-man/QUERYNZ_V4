"""The off-site copy's cleanup (THE BACKUP REWORK, Arthur 6 December 2026): with the bucket's 45-day removal gone,
nothing leaves `qv4/` unless this removes it. It lists every version under `qv4/`, keeps every object a kept copy
names (copy.kept_stamps: the newest KEEP_COPIES complete copies and any younger than KEEP_DAYS) and everything of the
newest copy's stamp or later (a run in flight), and deletes a version of any other object only once its lock has
lapsed. A version of an object a kept copy names is never touched, current or not (the bucket's own rule expires
noncurrent versions). Nothing outside `qv4/<stamp>/` is ever deleted: the old estate's `push/` keeps its current
objects too since the current-version expiry was unticked (6 December 2026), and is not this command's.

    python -m support.offsite.prune            what would go, deleting nothing
    python -m support.offsite.prune --delete   delete it

It runs with its own key, never the upload key: the upload key cannot delete (the lock's guard against a stolen
upload key), and this key can delete only under `qv4/` (docs/research/backup-rework-console-steps.md, (c)). The key
is read from PRUNE_ENV at the moment of use and never printed (hard limit 1): OFFSITE_DELETE_KEY_ID,
OFFSITE_DELETE_SECRET, OFFSITE_BUCKET, OFFSITE_REGION. The delete key reads no object: the kept copies' manifests
come from the spool, the newest as `manifest.json`, an older one as its sealed `objects/<stamp>/manifest.json.gpg`
(opened with the copy's passphrase from the copy's own credential file). It refuses, deleting nothing, when the
newest copy's manifest or any kept copy's is missing or unreadable."""
import datetime as dt
import json
import os
import re
import sys

from support import db
from support.offsite import ENV_FILE, error_code, read_env
from support.offsite import copy as C

PRUNE_ENV = os.environ.get("QV4_OFFSITE_PRUNE_ENV") or os.path.join(db.CRED_DIR, "offsite-prune.env")
STAMP = re.compile(r"\d{8}T\d{6}")


class Refused(RuntimeError):
    """Prune will not run: what it would need to know what is kept is not there."""


def prune_client(env: dict):
    import boto3
    return boto3.client("s3", region_name=env.get("OFFSITE_REGION", "ap-southeast-2"),
                        aws_access_key_id=env["OFFSITE_DELETE_KEY_ID"],
                        aws_secret_access_key=env["OFFSITE_DELETE_SECRET"])


def list_versions(client, bucket: str) -> list:
    """Every version and delete marker under `qv4/`: [{Key, VersionId, IsLatest, Size, marker}]."""
    out, kw = [], {"Bucket": bucket, "Prefix": C.PREFIX + "/"}
    while True:
        page = client.list_object_versions(**kw)
        out += [dict(v, marker=False) for v in page.get("Versions", [])]
        out += [dict(v, marker=True, Size=0) for v in page.get("DeleteMarkers", [])]
        if not page.get("IsTruncated"):
            return out
        kw.update(KeyMarker=page["NextKeyMarker"], VersionIdMarker=page.get("NextVersionIdMarker"))


def spool_manifests(spool: str, passphrase=None):
    """A loader: stamp -> that copy's manifest from the spool, or None when the spool has no readable one."""
    cache = {}

    def load(stamp: str):
        newest = C.load_json(os.path.join(spool, "manifest.json"))
        if newest and newest.get("stamp") == stamp:
            return newest
        sealed = os.path.join(spool, "objects", stamp, "manifest.json.gpg")
        if not os.path.exists(sealed):
            return None
        if "pass" not in cache:
            cache["pass"] = passphrase if passphrase is not None else read_env(ENV_FILE)["OFFSITE_PASSPHRASE"]
        gpg, zstd = C.opened(sealed, cache["pass"])
        data = zstd.stdout.read()
        if zstd.wait() or gpg.wait():
            return None
        try:
            return json.loads(data)
        except ValueError:
            return None
    return load


def plan(client, bucket: str, load, now: dt.datetime) -> dict:
    """What prune would delete: {"kept_copies", "newest", "needed", "versions", "deletable": [(key, version, size)],
    "locked", "locked_bytes", "deletable_bytes", "other"}. Raises Refused when a kept copy's manifest is unreadable."""
    versions = list_versions(client, bucket)
    complete = sorted({v["Key"].split("/")[1] for v in versions
                       if v["IsLatest"] and not v["marker"] and v["Key"].endswith("/manifest.json.gpg")
                       and STAMP.fullmatch(v["Key"].split("/")[1])})
    if not complete:
        raise Refused("no complete copy in the bucket")
    newest = complete[-1]
    kept = C.kept_stamps(complete, now)
    from support.offsite.restore import objects_needed
    needed = set()
    for stamp in reversed(kept):
        man = load(stamp)
        if not isinstance(man, dict) or man.get("stamp") != stamp:
            raise Refused(f"the manifest of {'the newest' if stamp == newest else 'a kept'} copy {stamp} is missing "
                          "or unreadable in the spool")
        needed |= {f"{C.PREFIX}/{s}/{o}" for s, o in objects_needed(man)}
        needed.add(f"{C.PREFIX}/{stamp}/manifest.json.gpg")
        del man
    out = {"newest": newest, "kept_copies": kept, "needed": len(needed), "versions": len(versions), "deletable": [],
           "deletable_bytes": 0, "locked": 0, "locked_bytes": 0, "other": 0}
    nowu = now.astimezone(dt.timezone.utc)
    for v in versions:
        parts = v["Key"].split("/")
        if len(parts) != 3 or parts[0] != C.PREFIX or not STAMP.fullmatch(parts[1]):
            out["other"] += 1           # not a copy's object: never ours to delete
            continue
        if v["Key"] in needed or parts[1] >= newest:
            continue
        if not v["marker"]:
            try:
                r = client.get_object_retention(Bucket=bucket, Key=v["Key"], VersionId=v["VersionId"])
                until = C.utc((r.get("Retention") or {}).get("RetainUntilDate"))
            except Exception as exc:  # noqa: BLE001 — only "no lock" is an answer; anything else keeps the object
                if error_code(exc) != "NoSuchObjectLockConfiguration":
                    raise
                until = None
            if until is not None and until > nowu:
                out["locked"] += 1
                out["locked_bytes"] += v.get("Size", 0)
                continue
        out["deletable"].append((v["Key"], v["VersionId"], v.get("Size", 0)))
        out["deletable_bytes"] += v.get("Size", 0)
    return out


def prune(client, bucket: str, load, now: dt.datetime, delete: bool = False, log=print) -> dict:
    p = plan(client, bucket, load, now)
    p["deleted"], p["failed"] = 0, 0
    if delete:
        for key, vid, _size in p["deletable"]:
            try:
                client.delete_object(Bucket=bucket, Key=key, VersionId=vid)
                p["deleted"] += 1
            except Exception as exc:  # noqa: BLE001 — counted; the next run tries again
                p["failed"] += 1
                log(f"  {key} ({vid}): not deleted, {error_code(exc) or type(exc).__name__}")
    log(f"off-site prune: newest copy {p['newest']}, {len(p['kept_copies'])} copies kept naming {p['needed']:,} "
        f"objects; of {p['versions']:,} versions, {len(p['deletable']):,} no kept copy needs and unlocked "
        f"({p['deletable_bytes'] / 1e9:,.1f} GB), {p['locked']:,} not needed but still locked "
        f"({p['locked_bytes'] / 1e9:,.1f} GB), {p['other']} not a copy's" +
        (f"; {p['deleted']:,} deleted, {p['failed']} failed" if delete else "; dry run, nothing deleted"))
    return p


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if any(a not in ("--delete",) for a in argv):
        print("usage: python -m support.offsite.prune [--delete]")
        return 2
    env = read_env(PRUNE_ENV)
    try:
        p = prune(prune_client(env), env["OFFSITE_BUCKET"], spool_manifests(C.SPOOL), dt.datetime.now().astimezone(),
                  delete="--delete" in argv)
    except Refused as exc:
        print(f"off-site prune: refused, nothing deleted: {exc}")
        return 2
    return 1 if p["failed"] else 0


if __name__ == "__main__":
    sys.exit(main())
