"""A locked, versioned bucket over a folder, for the off-site tests: uploads, downloads, each version's lock date,
lifecycle expiry and deletes, every call listed. No network."""
import datetime as dt
import os
import shutil


class ClientError(Exception):
    """Shaped like botocore's: the code under `response["Error"]["Code"]`."""

    def __init__(self, code: str):
        super().__init__(code)
        self.response = {"Error": {"Code": code}}


class LockedBucket:
    """`now` is the bucket's clock (the tests move it); an upload takes the bucket's default lock of `default_days`
    (None: no default lock). A COMPLIANCE lock can be lengthened, never shortened; a locked version cannot be
    deleted. `deny` names calls that answer AccessDenied."""

    def __init__(self, folder, now: dt.datetime, default_days=30, mode="COMPLIANCE"):
        self.folder, self.now, self.default_days, self.mode = str(folder), now, default_days, mode
        self.versions = {}          # key -> [{"vid", "until", "marker"}], oldest first
        self.calls, self.puts, self.deny = [], [], set()
        self._n = 0

    def _path(self, key, vid):
        return os.path.join(self.folder, "store", key + "@" + vid)

    def _call(self, name, **kw):
        self.calls.append((name, kw.get("Key"), kw.get("VersionId")))
        if name in self.deny:
            raise ClientError("AccessDenied")

    def current(self, key):
        v = (self.versions.get(key) or [None])[-1]
        return None if v is None or v["marker"] else v

    # ── the upload key ──────────────────────────────────────────────────
    def upload_file(self, path, bucket, key):
        self._call("upload_file", Key=key)
        self._n += 1
        vid = f"v{self._n}"
        dst = self._path(key, vid)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copyfile(path, dst)
        until = self.now.astimezone(dt.timezone.utc) + dt.timedelta(days=self.default_days) if self.default_days else None
        self.versions.setdefault(key, []).append({"vid": vid, "until": until, "marker": False})
        self.puts.append(key)

    def download_file(self, bucket, key, path):
        v = self.current(key)
        if v is None:
            raise ClientError("404")
        shutil.copyfile(self._path(key, v["vid"]), path)

    def has(self, key):
        return self.current(key) is not None

    def _version(self, key, vid):
        if vid is None:
            v = self.current(key)
            if v is None:
                raise ClientError("NoSuchKey" if key not in self.versions else "MethodNotAllowed")
            return v
        for v in self.versions.get(key, []):
            if v["vid"] == vid:
                return v
        raise ClientError("NoSuchVersion")

    def get_object_retention(self, Bucket, Key, VersionId=None):
        self._call("get_object_retention", Key=Key, VersionId=VersionId)
        v = self._version(Key, VersionId)
        if v["until"] is None:
            raise ClientError("NoSuchObjectLockConfiguration")
        return {"Retention": {"Mode": self.mode, "RetainUntilDate": v["until"]}}

    def put_object_retention(self, Bucket, Key, Retention, VersionId=None):
        self._call("put_object_retention", Key=Key, VersionId=VersionId)
        v = self._version(Key, VersionId)
        until = Retention["RetainUntilDate"].astimezone(dt.timezone.utc)
        if v["until"] is not None and until < v["until"] and self.mode == "COMPLIANCE":
            raise ClientError("AccessDenied")
        v["until"] = until

    def list_objects_v2(self, Bucket, Prefix="", ContinuationToken=None):
        self._call("list_objects_v2")
        return {"Contents": [{"Key": k} for k in sorted(self.versions) if k.startswith(Prefix) and self.current(k)],
                "IsTruncated": False}

    # ── the delete key ──────────────────────────────────────────────────
    def list_object_versions(self, Bucket, Prefix="", KeyMarker=None, VersionIdMarker=None):
        self._call("list_object_versions")
        vs, ms = [], []
        for k in sorted(self.versions):
            if not k.startswith(Prefix):
                continue
            for n, v in enumerate(self.versions[k]):
                row = {"Key": k, "VersionId": v["vid"], "IsLatest": n == len(self.versions[k]) - 1}
                if not v["marker"]:
                    row["Size"] = os.path.getsize(self._path(k, v["vid"]))
                (ms if v["marker"] else vs).append(row)
        return {"Versions": vs, "DeleteMarkers": ms, "IsTruncated": False}

    def delete_object(self, Bucket, Key, VersionId=None):
        self._call("delete_object", Key=Key, VersionId=VersionId)
        if VersionId is None:
            self._n += 1
            self.versions.setdefault(Key, []).append({"vid": f"m{self._n}", "until": None, "marker": True})
            return
        v = self._version(Key, VersionId)
        if v["until"] is not None and v["until"] > self.now.astimezone(dt.timezone.utc):
            raise ClientError("AccessDenied")
        self.versions[Key] = [x for x in self.versions[Key] if x["vid"] != VersionId]
        if not self.versions[Key]:
            del self.versions[Key]

    # ── the bucket's own rules ──────────────────────────────────────────
    def expire(self, key):
        """The lifecycle rule's removal of a current object: a delete marker on top (allowed under a lock)."""
        self._n += 1
        self.versions[key].append({"vid": f"m{self._n}", "until": None, "marker": True})

    def count(self, name, key_part=""):
        return sum(1 for c in self.calls if c[0] == name and key_part in (c[1] or ""))
