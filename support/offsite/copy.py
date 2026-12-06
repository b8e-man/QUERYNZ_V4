"""The off-site copy (track B): changes nightly, a full checkpoint weekly
(ruling 21), one piece per table and per file tree, sorted by the delete
rule in `pieces.py`.

A table travels as its own `COPY ... TO STDOUT` text, read inside one
repeatable-read transaction per database, so every table of a database
copied the same night is from one moment. On the way out the stream is
hashed (sha256) and its rows counted, then compressed (zstd) and sealed
(gpg, AES256, the passphrase on a pipe). The restore checks each object
against that hash on the way in, and the restored table read back against
the same rows in any order (`restore.Multiset`).

Nightly, a table is copied only if its write counters or its file node
moved since the copy the newest manifest names; a tree sends only files
whose size or time changed. A table over 1 GB is kept as ranges of heap
pages (`copy_chunked`), and a night sends only the ranges whose text hash
changed. Each run writes a complete manifest: for every
piece, the stamp whose object holds its current copy. A restore needs the
newest manifest and nothing else; there is no chain to replay.

The bucket and its keys come from the old estate's off-site credential file
at the moment of use and are never printed (hard limit 1). Every object is
also kept on /mnt/hdd2, so the newest manifest restores from either.

    python -m support.offsite copy            nightly, or full on Sunday
    python -m support.offsite copy --full     the weekly checkpoint now
    python -m support.offsite copy --local    seal and keep, send nothing
    python -m support.offsite plan            what tonight would copy, and sizes

A tree with no spool copy (pieces.TREE_OPTIONS, `spool: False`; the council
store, Arthur 6 December 2026) is the exception to "every object is also
kept": its files are named by their sha256 and never change, so each object
is a deterministic tar of named files made from the store when first sent
and made again when sent again, sent only if its plain bytes hash as first
recorded (copy_nospool_tree, resend_packs). It comes after every other
piece and is paced by its night's budget.

In MODE "extend" (THE BACKUP REWORK, below the constants) nothing is sent
again: each needed object's lock is extended in place (extend) and the
spool keeps only what is in flight (trim, spool_trim).

    python -m support.offsite trim            what extend mode's trim would free, removing nothing

A run killed part-way resumes: a run younger than RESUME_HOURS that wrote
no manifest is carried on, and its sent pieces are not sent again."""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import time

from support import db, jobrun
from support.offsite import pieces as P
from support.offsite import read_env, s3_client, upload, ENV_FILE, LIVE

SPOOL = os.environ.get("QV4_OFFSITE_SPOOL") or "/mnt/hdd2/qv4-offsite"
PREFIX = "qv4"
RECORD = os.path.join(LIVE, "checks", "offsite-copy-last.json")
JOB = "qv4-offsite-copy"
RESUME_HOURS = 20
STATEMENT_S = 7200
TREE_BUDGET_S = 7200      # a night's reading of one tree's changed files; the files left over are the next night's
REFRESH_STOP_S = 13500    # no object's re-sending begins after this long in the run, 45 minutes before the job's deadline
# A tree with no spool copy (pieces.TREE_OPTIONS, spool False: the council store). Its new objects come after every
# other piece and are not begun after NOSPOOL_STOP_S in the run, so the manifest and the spooled objects' re-sending
# keep their time; an object of it last sent URGENT_DAYS ago is sent again first, before that night's new files, so new
# files never starve the copy the bucket already holds (the bucket removes an object 45 days after its last sending).
NOSPOOL_STOP_S = REFRESH_STOP_S - 4500     # 2.5 h with the deadline of 4.5 h; moves with REFRESH_STOP_S
URGENT_DAYS = 35
WARN_DAYS = 40            # an object the newest copy needs, last sent longer ago than this: the record is not ok
# THE BACKUP REWORK (Arthur, 6 December 2026: "resending everything all the time is a massive overhead"). The bucket as
# Arthur's console shows it (6 December): versioned, Object Lock COMPLIANCE with a 30-day default, objects STANDARD, and
# two lifecycle rules: `archive-old-versions` moves noncurrent versions to Glacier Deep Archive at day 7; the second
# expires CURRENT versions 45 days after upload and permanently deletes noncurrent versions 45 days after they become
# noncurrent. So every re-send below kept the object alive and left its earlier upload as a noncurrent version in Deep
# Archive (a 180-day minimum charge). How an object the newest copy needs is kept:
#   "resend"  sent again every REFRESH_DAYS before the 45-day expiry (refresh, resend_packs). The default, and the only
#             safe mode while the bucket still expires current versions
#   ...       the integrator flips MODE once Arthur confirms "Expire current versions of objects" is unticked
#             (docs/research/backup-rework-console-steps.md, (a))
#   "extend"  sent once, never again; the spool keeps only what is in flight (trim). With EXTEND_LOCKS, each night a
#             needed object's lock date is pushed forward in place (s3:PutObjectRetention, no bytes) when it falls within
#             EXTEND_AHEAD_DAYS, to LOCK_DAYS from now: past an object's first 30 days, its only guard against deletion
# The integrator flips MODE here, or for one run through QV4_OFFSITE_MODE (and EXTEND_LOCKS through QV4_OFFSITE_EXTEND_LOCKS=0).
MODES = ("resend", "extend")
MODE = os.environ.get("QV4_OFFSITE_MODE") or "resend"
EXTEND_LOCKS = os.environ.get("QV4_OFFSITE_EXTEND_LOCKS", "1") != "0"   # needs s3:PutObjectRetention on the upload key
LOCK_MODE = os.environ.get("QV4_OFFSITE_LOCK_MODE") or "COMPLIANCE"     # or GOVERNANCE: the bucket's own mode
LOCK_DAYS = 30            # a lock extended tonight holds until now + this
EXTEND_AHEAD_DAYS = 7     # a needed object's lock is extended once it would lapse within this
HOLD_WARN_DAYS = 3        # a needed object whose lock lapses within this after the night's pass: the record is not ok
RETENTION_FILE = "retention.json"   # in the spool: "<stamp>/<name>" -> retain-until (UTC, iso) as last read or set
CHUNK = 1 << 20
SCHEMA_RETRY_S = 60.0     # a failed schema dump is tried once more after this pause
REPEATABLE_READ = 3   # psycopg.IsolationLevel.REPEATABLE_READ, without importing the driver here
# A table bigger than this on disk is cut into ranges of heap pages, each
# about CHUNK_TARGET of text, and a night sends only the ranges whose text
# changed: the news backlog's 20 GB of articles gains a few thousand rows a
# day, and as one piece it went out whole every night (7 GB sealed).
CHUNK_MIN_BYTES = 1_000_000_000
CHUNK_TARGET = 256_000_000
CHUNK_MIN_PAGES = 1024

# Both ends of a table's text must render values the same way.
SESSION_SQL = ("SET TimeZone = 'UTC'; SET DateStyle = 'ISO, YMD'; SET IntervalStyle = 'postgres'; "
               "SET extra_float_digits = 1; SET bytea_output = 'hex'; SET synchronize_seqscans = off; "
               "SET client_encoding = 'UTF8'")

TABLES_SQL = """
SELECT n.nspname, c.relname, c.relfilenode::text,
       coalesce(s.n_tup_ins, -1), coalesce(s.n_tup_upd, -1), coalesce(s.n_tup_del, -1),
       pg_table_size(c.oid), pg_relation_size(c.oid) / 8192,
       EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attgenerated <> '')
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
  LEFT JOIN pg_stat_all_tables s ON s.relid = c.oid
 WHERE c.relkind = 'r' AND n.nspname NOT IN ('pg_catalog', 'information_schema')
   AND n.nspname NOT LIKE 'pg\\_toast%' AND n.nspname NOT LIKE 'pg\\_temp%'
 ORDER BY 1, 2"""

# A crash throws away the write counters; a changed epoch copies the whole
# database again rather than trust a counter that restarted.
EPOCH_SQL = """SELECT coalesce(stats_reset::text, '') || '|' || pg_postmaster_start_time()::text
                 FROM pg_stat_database WHERE datname = current_database()"""

# What a restored database must be created with: a CHECK or an index on
# text holds only under the collation the source validated it with (three
# links.links rows broke `row_a < row_b` under "C", 22 October).
LOCALE_SQL = """SELECT pg_encoding_to_char(encoding), datlocprovider::text, datcollate, datctype,
                       datlocale, daticurules
                  FROM pg_database WHERE datname = current_database()"""
PROVIDERS = {"c": "libc", "i": "icu", "b": "builtin"}


def database_locale(cur) -> dict:
    """The current database's encoding, locale provider, collation and
    ctype, as the manifest records them and the restore creates them."""
    cur.execute(LOCALE_SQL)
    enc, prov, collate, ctype, locale, rules = tuple(cur.fetchone())
    return {"encoding": enc, "provider": PROVIDERS[prov], "collate": collate, "ctype": ctype,
            "locale": locale, "icu_rules": rules}


SEQUENCES_SQL = """
SELECT n.nspname, c.relname, has_sequence_privilege(c.oid, 'select')
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace
 WHERE c.relkind = 'S' ORDER BY 1, 2"""


def qident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def object_name(piece: str) -> str:
    """A file and key name for a piece: `extractions:v3.claims` ->
    `extractions--v3.claims`."""
    return re.sub(r"[^A-Za-z0-9._-]", "_", piece.replace(":", "--", 1))


def pg_env(url: str) -> dict:
    """The connection for a pg_dump child, through its environment, which
    only this user can read, never its argv."""
    from urllib.parse import unquote, urlparse
    u = urlparse(url)
    env = dict(os.environ)
    env.update({"PGHOST": u.hostname or "", "PGPORT": str(u.port or 5432), "PGUSER": unquote(u.username or ""),
                "PGPASSWORD": unquote(u.password or ""), "PGDATABASE": u.path.lstrip("/")})
    return env


class Sealed:
    """A write-only stream: bytes are hashed and counted, then zstd, then
    gpg into `dst`. close() returns {sha256, rows, plain_bytes, bytes}."""

    def __init__(self, dst: str, passphrase: str, popen=subprocess.Popen):
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        self.dst, self.sha, self.rows, self.plain = dst, hashlib.sha256(), 0, 0
        r_fd, w_fd = os.pipe()
        os.write(w_fd, passphrase.encode("utf-8"))
        os.close(w_fd)
        self.zstd = popen(["zstd", "-q", "-3", "-T4", "-c"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.gpg = popen(["gpg", "--batch", "--yes", "--quiet", "--symmetric", "--cipher-algo", "AES256",
                          "--compress-algo", "none", "--passphrase-fd", str(r_fd), "--output", dst],
                         stdin=self.zstd.stdout, pass_fds=(r_fd,), stderr=subprocess.PIPE)
        os.close(r_fd)
        self.zstd.stdout.close()

    def write(self, b) -> int:
        b = bytes(b)
        self.sha.update(b)
        self.rows += b.count(b"\n")
        self.plain += len(b)
        self.zstd.stdin.write(b)
        return len(b)

    def close(self) -> dict:
        self.zstd.stdin.close()
        zrc, grc = self.zstd.wait(), self.gpg.wait()
        if zrc or grc:
            raise RuntimeError(f"seal failed: zstd rc={zrc} gpg rc={grc}")
        return {"sha256": self.sha.hexdigest(), "rows": self.rows, "plain_bytes": self.plain,
                "bytes": os.path.getsize(self.dst)}


def opened(src: str, passphrase: str, popen=subprocess.Popen):
    """The reverse of Sealed: a readable stream of the plain bytes in `src`."""
    r_fd, w_fd = os.pipe()
    os.write(w_fd, passphrase.encode("utf-8"))
    os.close(w_fd)
    gpg = popen(["gpg", "--batch", "--quiet", "--decrypt", "--passphrase-fd", str(r_fd), src],
                stdout=subprocess.PIPE, pass_fds=(r_fd,), stderr=subprocess.PIPE)
    os.close(r_fd)
    zstd = popen(["zstd", "-q", "-d", "-c"], stdin=gpg.stdout, stdout=subprocess.PIPE)
    gpg.stdout.close()
    return gpg, zstd


class Run:
    """One run of the copy. `prev` is the newest complete manifest (or
    None); `man` is the one this run is writing."""

    def __init__(self, *, full: bool = None, local_only: bool = False, now: dt.datetime = None,
                 spool: str = None, env: dict = None, client=None, connect=None, log=print, mode: str = None,
                 extend_locks: bool = None):
        self.mode = mode or MODE
        self.extend_locks = EXTEND_LOCKS if extend_locks is None else extend_locks
        if self.mode not in MODES:
            raise ValueError(f"off-site mode {self.mode!r} is not one of {MODES}")
        # a local-only run keeps its own state, so its unsent stamps are
        # never named by a manifest the bucket is meant to hold
        self.spool = os.path.join(spool or SPOOL, "local-only") if local_only else (spool or SPOOL)
        self.now = now or dt.datetime.now().astimezone()
        self.local_only, self.log = local_only, log
        self.env = env if env is not None else read_env(ENV_FILE)
        self.client = client
        self.connect = connect or (lambda database, login: db.connect(login, database, autocommit=False))
        self.prev = load_json(os.path.join(self.spool, "manifest.json"))
        self.man = self._resume() or self._fresh(full)
        self.warnings = self.man.setdefault("warnings", [])
        self.refreshed = {}
        self.tree_options = P.TREE_OPTIONS
        self.night_used = {}      # a spool-less tree -> sealed bytes it carried tonight, new and sent again

    # ── the manifest ────────────────────────────────────────────────────
    def _fresh(self, full):
        if full is None:
            full = self.prev is None or self.now.weekday() == P.FULL_WEEKDAY
        stamp = self.now.strftime("%Y%m%dT%H%M%S")
        return {"stamp": stamp, "kind": "full" if full else "nightly", "started": self.now.isoformat(timespec="seconds"),
                "databases": {}, "pieces": {}, "trees": {}}

    def _resume(self):
        cur = load_json(os.path.join(self.spool, "current.json"))
        if not cur:
            return None
        age = self.now - dt.datetime.fromisoformat(cur["started"])
        if age > dt.timedelta(hours=RESUME_HOURS):
            return None
        self.log(f"resuming {cur['stamp']} ({cur['kind']}), {len(cur['pieces'])} pieces already done")
        return cur

    def save_progress(self):
        write_json(os.path.join(self.spool, "current.json"), self.man)

    @property
    def stamp(self):
        return self.man["stamp"]

    @property
    def full(self):
        return self.man["kind"] == "full"

    def object_path(self, stamp: str, name: str) -> str:
        return os.path.join(self.spool, "objects", stamp, name)

    def send(self, name: str) -> None:
        """Upload this run's object `name` once, unless running local-only."""
        uploaded = self.man.setdefault("uploaded", [])
        if self.local_only or name in uploaded:
            return
        if self.client is None:
            self.client = s3_client(self.env)
        upload(self.client, self.env["OFFSITE_BUCKET"], f"{PREFIX}/{self.stamp}/{name}",
               self.object_path(self.stamp, name))
        uploaded.append(name)
        self.save_progress()

    # ── databases ───────────────────────────────────────────────────────
    def wants(self, piece: str, sig: str, fate: str, frozen: bool, epoch_moved: bool) -> str:
        """Why this table is copied tonight, or '' to carry the previous copy."""
        old = (self.prev or {}).get("pieces", {}).get(piece)
        if not old or "stamp" not in old:
            return "first copy"
        if old.get("sig") != sig:
            return "changed"
        if epoch_moved:
            return "write counters restarted"
        if fate == P.LOCAL:
            return ""
        if frozen:
            if getattr(self, "mode", "resend") == "extend":
                return ""       # its objects' locks are extended in place; nothing is read or sent again
            age = self.now - stamp_time(old["stamp"])
            return "refresh" if age >= dt.timedelta(days=P.REFRESH_DAYS) else ""
        return "weekly full" if self.full else ""

    def copy_database(self, database: str, conf: dict) -> None:
        done = self.man["pieces"]
        if self.man["databases"].get(database, {}).get("done"):
            return
        login = conf["login"]
        conn = self.connect(database, login)
        try:
            cur = conn.cursor()
            cur.execute(EPOCH_SQL)
            epoch = cur.fetchone()[0]
            locale = database_locale(cur)
            cur.execute(TABLES_SQL)
            tables = cur.fetchall()     # counters read BEFORE the snapshot: a copy holds at least what they count
            conn.commit()
            prev_epoch = (self.prev or {}).get("databases", {}).get(database, {}).get("epoch")
            epoch_moved = prev_epoch is not None and prev_epoch != epoch
            # set on the connection, not by a BEGIN: the driver opens the
            # transaction itself, and a second BEGIN's level is ignored
            conn.isolation_level, conn.read_only = REPEATABLE_READ, True
            for stmt in SESSION_SQL.split("; "):
                cur.execute(stmt)
            if "statement_timeout" not in os.environ.get("PGOPTIONS", ""):
                cur.execute(f"SET statement_timeout = '{STATEMENT_S}s'")
            for schema, table, node, ins, upd, dele, size, pages, generated in tables:
                piece = P.table_piece(database, schema, table)
                if piece in done and done[piece].get("stamp") == self.stamp:
                    continue
                fate, why = P.fate(database, schema, table)
                sig = f"{node}:{ins}:{upd}:{dele}"
                if fate == P.OUT:
                    done[piece] = {"fate": fate, "why": why, "sig": sig}
                    continue
                reason = self.wants(piece, sig, fate, conf["frozen"], epoch_moved)
                if not reason:
                    done[piece] = dict(self.prev["pieces"][piece], sig=sig)
                    continue
                t0 = time.monotonic()
                if size >= CHUNK_MIN_BYTES and not conf["frozen"] and not generated:
                    entry = self.copy_chunked(cur, piece, schema, table, pages, size, reason)
                else:
                    name = object_name(piece) + ".copy.zst.gpg"
                    out = Sealed(self.object_path(self.stamp, name), self.env["OFFSITE_PASSPHRASE"])
                    try:
                        with cur.copy(f"COPY {qident(schema)}.{qident(table)} TO STDOUT") as cp:
                            for chunk in cp:
                                out.write(chunk)
                    finally:
                        meta = out.close()
                    entry = {"object": name, **meta}
                done[piece] = {"fate": fate, "sig": sig, "stamp": self.stamp, "why": reason,
                               "seconds": round(time.monotonic() - t0, 1), **entry}
                e = done[piece]
                self.log(f"  {piece}: {e['rows']:,} rows, {e['plain_bytes'] / 1e6:,.1f} MB -> "
                         f"{e['bytes'] / 1e6:,.1f} MB ({reason}" +
                         (f", {e['sent_chunks']} of {len(e['chunks'])} ranges)" if "chunks" in e else ")"))
                self.save_progress()
            seqs = self.sequences(cur)
            conn.commit()
        finally:
            conn.close()
        schema_name = object_name(f"{database}:@schema") + ".dump.gpg"
        self.dump_schema(database, login, schema_name)
        for piece, v in sorted(done.items()):
            if piece.startswith(database + ":") and v.get("stamp") == self.stamp and v["fate"] == P.SEND:
                for obj in objects_of(v, self.stamp):
                    self.send(obj)
        self.send(schema_name)
        self.man["databases"][database] = {"epoch": epoch, "frozen": conf["frozen"], "schema": schema_name,
                                           "sequences": seqs, "locale": locale, "done": True,
                                           "stamp": self.stamp}
        self.save_progress()

    def copy_chunked(self, cur, piece: str, schema: str, table: str, pages: int, size: int, reason: str) -> dict:
        """A big table as ranges of heap pages. Each range's text is hashed
        first; only a range whose hash or bounds differ from the previous
        copy's (or every range, at a full, first or restarted copy) is read
        again and sealed. The ranges in order are the whole table's text, so
        the whole-table hash is the hash of their concatenation, and a
        restore that loads them in order reads back the same bytes."""
        old = (self.prev or {}).get("pieces", {}).get(piece, {})
        old_chunks = old.get("chunks") or []
        ppc = old.get("pages_per_chunk") or 0
        if not ppc:
            per_page = max(1, old.get("plain_bytes") or size) / max(1, pages)
            ppc = max(CHUNK_MIN_PAGES, int(CHUNK_TARGET / per_page))
        n = max(1, -(-pages // ppc))
        resend_all = reason != "changed" or not old_chunks
        whole, rows, plain, sealed_bytes, sent, chunks = hashlib.sha256(), 0, 0, 0, 0, []
        base = f"COPY (SELECT * FROM {qident(schema)}.{qident(table)} WHERE ctid >= '({{lo}},0)'::tid{{hi}}) TO STDOUT"
        for k in range(n):
            lo, hi = k * ppc, ((k + 1) * ppc if k < n - 1 else None)
            sql = base.format(lo=lo, hi="" if hi is None else f" AND ctid < '({hi},0)'::tid")
            prev = old_chunks[k] if k < len(old_chunks) else None
            if not resend_all and prev and prev["lo"] == lo and prev["hi"] == hi:
                h, r, b = hashlib.sha256(), 0, 0
                with cur.copy(sql) as cp:
                    for part in cp:
                        part = bytes(part)
                        h.update(part)
                        r += part.count(b"\n")
                        b += len(part)
                if h.hexdigest() == prev["sha256"]:
                    chunks.append(prev)
                    whole.update(h.digest())
                    rows, plain = rows + r, plain + b
                    continue
            name = object_name(piece) + f".r{k:04d}.copy.zst.gpg"
            out = Sealed(self.object_path(self.stamp, name), self.env["OFFSITE_PASSPHRASE"])
            try:
                with cur.copy(sql) as cp:
                    for part in cp:
                        out.write(part)
            finally:
                meta = out.close()
            chunks.append({"lo": lo, "hi": hi, "stamp": self.stamp, "object": name, **meta})
            whole.update(bytes.fromhex(meta["sha256"]))
            rows, plain, sealed_bytes, sent = rows + meta["rows"], plain + meta["plain_bytes"], sealed_bytes + meta["bytes"], sent + 1
        # the table's identity: the hash of its ranges' hashes in order
        return {"chunks": chunks, "pages_per_chunk": ppc, "sha256": whole.hexdigest(), "rows": rows,
                "plain_bytes": plain, "bytes": sealed_bytes, "sent_chunks": sent}

    def sequences(self, cur) -> dict:
        """Each sequence's value where the login may read it, else None (a
        restore then sets an owned sequence from its column's maximum)."""
        cur.execute(SEQUENCES_SQL)
        out = {}
        for schema, name, ok in cur.fetchall():
            val = None
            if ok:
                cur.execute(f"SELECT last_value, is_called FROM {qident(schema)}.{qident(name)}")
                val = list(cur.fetchone())
            out[f"{schema}.{name}"] = val
        return out

    def dump_schema(self, database: str, login: str, name: str, run=subprocess.run, sleep=time.sleep) -> None:
        """pg_dump --schema-only, custom format, sealed: the restore's
        before-data and after-data sections."""
        plain = self.object_path(self.stamp, name[:-4])
        os.makedirs(os.path.dirname(plain), exist_ok=True)
        # a lane's staging and a session's scratch schemas are out of the data (Arthur, 25 November 2026, "cut them") and of
        # this too: on 1 December the dump waited 74 minutes on a load's open staging build and failed when it ended
        # 2 December 2026 21:00: the dump failed once, its error cut to the query's tail; a load that drops a table while the
        # catalogue is read is a race, so one more try after a pause, and the error is kept from its first line
        for attempt in (1, 2):
            r = run(["pg_dump", "-Fc", "--schema-only", "--no-owner", "--no-privileges",
                     "--exclude-schema=staging_*", "--exclude-schema=scratch_*", "-f", plain],
                    env=pg_env(db.url(login, database)), capture_output=True)
            if not r.returncode:
                break
            err = r.stderr.decode(errors="replace")
            self.log(f"pg_dump --schema-only {database}: rc={r.returncode} (try {attempt}) {err[:400]}")
            if attempt == 1:
                sleep(SCHEMA_RETRY_S)
        if r.returncode:
            raise RuntimeError(f"pg_dump --schema-only {database}: rc={r.returncode} {err[:300]} ... {err[-100:]}")
        out = Sealed(self.object_path(self.stamp, name), self.env["OFFSITE_PASSPHRASE"])
        with open(plain, "rb") as f:
            for chunk in iter(lambda: f.read(CHUNK), b""):
                out.write(chunk)
        out.close()
        os.remove(plain)

    # ── file trees ──────────────────────────────────────────────────────
    def copy_tree(self, tree: str, root: str, exclude=()) -> None:
        """The tree's new and changed files as one sealed object, read in the disk's order (inode: four times as fast
        as by name, 1 December 2026), for at most TREE_BUDGET_S; the files it did not reach keep
        their earlier copy, or wait for the next night (`left`). A tree is never read whole again: an object that nears
        the bucket's age limit is sent again as it is (`refresh`)."""
        if self.man["trees"].get(tree, {}).get("stamp") == self.stamp:
            return
        old = (self.prev or {}).get("trees", {}).get(tree, {}).get("files", {})
        now = scan_tree(root, exclude)
        files, changed = {}, []
        for rel, (size, mtime, ino) in now.items():
            o = old.get(rel)
            if o and o[0] == size and o[1] == mtime:
                files[rel] = [o[0], o[1], known_sha(rel, o[2]), o[3]]
            else:
                changed.append((ino, rel))
        changed.sort()
        name = object_name(f"tree:{tree}") + ".tar.zst.gpg"
        meta, sent, left = {}, 0, 0
        if changed:
            t0 = time.monotonic()
            out = Sealed(self.object_path(self.stamp, name), self.env["OFFSITE_PASSPHRASE"])
            try:
                with tarfile.open(fileobj=out, mode="w|", format=tarfile.PAX_FORMAT) as tar:
                    for n, (_ino, rel) in enumerate(changed):
                        if time.monotonic() - t0 > TREE_BUDGET_S:
                            left = len(changed) - n
                            for _i, later in changed[n:]:
                                if later in old:
                                    files[later] = old[later]
                            break
                        got = add_file(tar, root, rel)
                        if got is None:
                            self.warnings.append(f"{tree}/{rel}: changed or unreadable while copying; next run")
                            continue
                        files[rel] = [got[0], got[1], known_sha(rel, got[2]), self.stamp]
                        sent += 1
            finally:
                meta = out.close()
            self.send(name)
        self.man["trees"][tree] = {"root": root, "stamp": self.stamp, "files": files, "left": left,
                                   "sent_files": sent, "object": name if changed else None, **meta}
        self.log(f"  tree {tree}: {len(files):,} files, {sent:,} copied tonight, {left:,} left for the next night")
        self.save_progress()

    # ── a tree with no spool copy (the council store) ───────────────────
    def nospool_tmp(self, stamp: str, name: str) -> str:
        """Where one object of a spool-less tree is sealed on its way out; removed once sent."""
        return os.path.join(self.spool, "nospool-tmp", f"{stamp}--{name}")

    def copy_nospool_tree(self, tree: str, root: str, opts: dict, started: float) -> None:
        """A tree of files named by their sha256 and never changed, with no spool copy. First the objects the bucket
        is closest to letting go (last sent URGENT_DAYS ago), then the files no object holds yet, in the disk's order,
        sealed into objects of about `pack_bytes` and sent, each object's files named in the manifest by sha and size.
        Paced: at most `night_bytes` sealed bytes a night (with what refresh() sends again after the manifest), and no
        new object begun after NOSPOOL_STOP_S; the files left over are the next night's."""
        entry = self.man["trees"].get(tree) or {}
        if entry.get("stamp") == self.stamp and entry.get("done"):
            self.night_used[tree] = entry.get("night_bytes", 0)
            return
        prev = (self.prev or {}).get("trees", {}).get(tree) or {}
        if self.local_only:
            self.log(f"  tree {tree}: no spool copy, so nothing for a local-only run")
            return
        resumed = entry.get("stamp") == self.stamp
        packs = dict((entry if resumed else prev).get("packs") or {})
        self.night_used[tree] = entry.get("night_bytes", 0) if resumed else 0
        shutil.rmtree(os.path.join(self.spool, "nospool-tmp"), ignore_errors=True)
        rec = {"root": root, "spool": False, "stamp": self.stamp, "packs": packs, "left": 0, "left_bytes": 0,
               "sent_files": entry.get("sent_files", 0) if resumed else 0,
               "objects": list(entry.get("objects", [])) if resumed else [],
               "bytes": entry.get("bytes", 0) if resumed else 0, "done": False}
        self.man["trees"][tree] = rec
        if not os.path.isdir(root):
            self.warnings.append(f"{tree}: its root is not on this box (the link or the disk); its earlier objects kept")
            rec.update(done=True, absent=True, night_bytes=self.night_used[tree])
            self.save_progress()
            return
        budget = opts.get("night_bytes") or float("inf")
        if self.mode == "resend":     # in extend mode an object is sent once; its lock is extended after the manifest
            self.resend_packs({k: (tree, root, p) for k, p in packs.items()}, started, NOSPOOL_STOP_S,
                              min_days=URGENT_DAYS)
        held = {f[0] for p in packs.values() for f in p["files"]}
        new = []
        for ino, sha in scan_store(root, held):
            try:
                new.append((sha, os.stat(store_path(root, sha)).st_size))
            except OSError:
                continue
        bad, k = set(), sum(1 for p in packs.values() if p["stamp"] == self.stamp)
        pack_bytes = opts.get("pack_bytes") or 4_000_000_000
        i = 0
        while i < len(new):
            room = budget - self.night_used[tree]
            if time.monotonic() - started > NOSPOOL_STOP_S or (self.night_used[tree] and new[i][1] > room):
                break
            cap = min(pack_bytes, room) if self.night_used[tree] else pack_bytes
            group, size = [], 0
            while i < len(new) and (not group or size + new[i][1] <= cap):
                if new[i][0] not in bad:
                    group.append(list(new[i]))
                    size += new[i][1]
                i += 1
            if not group:
                continue
            name = object_name(f"tree:{tree}") + f".p{k:04d}.tar.zst.gpg"
            tmp = self.nospool_tmp(self.stamp, name)
            while group:
                try:
                    meta = seal_pack(tmp, root, group, self.env["OFFSITE_PASSPHRASE"])
                    break
                except BadMember as exc:
                    bad.add(exc.sha)
                    self.warnings.append(f"{tree}/{exc.sha}: {exc.why}; not copied")
                    group = [f for f in group if f[0] != exc.sha]
            if not group:
                continue
            try:
                self.put(self.stamp, name, tmp)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
            packs[f"{self.stamp}/{name}"] = {"stamp": self.stamp, "object": name, "files": group, **meta}
            k += 1
            self.night_used[tree] += meta["bytes"]
            rec["sent_files"] += len(group)
            rec["objects"].append(name)
            rec["bytes"] += meta["bytes"]
            rec["night_bytes"] = self.night_used[tree]
            self.save_progress()
        rest = [f for f in new[i:] if f[0] not in bad]
        rec.update(left=len(rest), left_bytes=sum(f[1] for f in rest), done=True, night_bytes=self.night_used[tree],
                   files=sum(len(p["files"]) for p in packs.values()),
                   held_bytes=sum(p["bytes"] for p in packs.values()))
        self.log(f"  tree {tree}: {rec['files']:,} files in {len(packs):,} objects, {rec['sent_files']:,} copied "
                 f"tonight ({rec['bytes'] / 1e9:,.2f} GB), {rec['left']:,} ({rec['left_bytes'] / 1e9:,.1f} GB) left "
                 "for the next night")
        self.save_progress()

    def nospool_packs(self) -> dict:
        """(stamp, object) -> (tree, root, pack) for every object of a spool-less tree the copy names."""
        out = {}
        for tree, tm in self.man["trees"].items():
            for p in (tm.get("packs") or {}).values():
                out[(p["stamp"], p["object"])] = (tree, tm["root"], p)
        return out

    def resend_packs(self, packs: dict, started: float, stop_s: float, min_days: float) -> dict:
        """Make again from the store, and send again under its own name, each object of `packs` ({key: (tree, root,
        pack)}) last sent `min_days` ago or more, the oldest first, while its tree's night has room and the run is
        younger than `stop_s`. An object is sent only if the bytes made again are the bytes first sent (their sha256
        and length): a file missing or changed in the store is a warning, and that object is left as it is."""
        path = os.path.join(self.spool, "sent_again.json")
        again = load_json(path) or {}
        rows = []
        for tree, root, p in packs.values():
            key = f"{p['stamp']}/{p['object']}"
            last = dt.datetime.fromisoformat(again[key]) if key in again else stamp_time(p["stamp"])
            rows.append((last, key, tree, root, p))
        rows.sort(key=lambda r: (r[0], r[1]))
        out = {"objects": 0, "bytes": 0, "held_back": 0, "failed": 0}
        full = set()
        for last, key, tree, root, p in rows:
            if self.now - last < dt.timedelta(days=min_days) or time.monotonic() - started > stop_s:
                break
            budget = (self.tree_options.get(tree) or {}).get("night_bytes") or float("inf")
            used = self.night_used.get(tree, 0)
            if tree in full or (used and used + p["bytes"] > budget):
                full.add(tree)
                out["held_back"] += 1
                continue
            tmp = self.nospool_tmp(p["stamp"], p["object"])
            try:
                try:
                    meta = seal_pack(tmp, root, p["files"], self.env["OFFSITE_PASSPHRASE"])
                except BadMember as exc:
                    meta = None
                    self.warnings.append(f"{tree}/{exc.sha}: {exc.why}; object {key} not sent again")
                if meta is not None and (meta["sha256"], meta["plain_bytes"]) != (p["sha256"], p["plain_bytes"]):
                    self.warnings.append(f"{tree}: object {key} made again differs from the one sent; not sent again")
                    meta = None
                if meta is None:
                    out["failed"] += 1
                    continue
                self.put(p["stamp"], p["object"], tmp)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
            again[key] = self.now.isoformat(timespec="seconds")
            write_json(path, again)
            self.night_used[tree] = used + meta["bytes"]
            out["objects"] += 1
            out["bytes"] += meta["bytes"]
        if out["objects"] or out["failed"]:
            self.log(f"  made again and sent again: {out['objects']} objects, {out['bytes'] / 1e9:.2f} GB, "
                     f"{out['failed']} failed, {out['held_back']} held back for the night's budget")
        return out

    # ── what the bucket would let go ────────────────────────────────────
    def refresh(self, started: float, databases=None, trees=None) -> dict:
        """Send again, under its own name, each object the newest copy needs whose last sending is P.REFRESH_DAYS old,
        the oldest first: the bucket counts its 45 days from a sending. For a spooled object the bytes are the sealed
        object kept in the spool, so nothing is read or sealed again and a restore finds it where the manifest says.
        Then a spool-less tree's objects, made again from the store (resend_packs) within its night's budget. After
        the manifest, so a copy is complete whatever this reaches. `sent_again.json` in the spool holds when each was
        last sent."""
        from support.offsite.restore import objects_needed
        path = os.path.join(self.spool, "sent_again.json")
        again = load_json(path) or {}
        packs = self.nospool_packs()
        rows, missing = [], 0
        for stamp, name in set(objects_needed(self.man)):
            if (stamp, name) in packs:
                continue
            last = dt.datetime.fromisoformat(again[f"{stamp}/{name}"]) if f"{stamp}/{name}" in again else stamp_time(stamp)
            rows.append((last, stamp, name))
        rows.sort()
        out = {"objects": 0, "bytes": 0}
        for n, (last, stamp, name) in enumerate(rows):
            if self.now - last < dt.timedelta(days=P.REFRESH_DAYS) or time.monotonic() - started > REFRESH_STOP_S:
                break
            local = self.object_path(stamp, name)
            if not os.path.exists(local):
                missing += 1
                continue
            self.put(stamp, name, local)
            again[f"{stamp}/{name}"] = self.now.isoformat(timespec="seconds")
            rows[n] = (self.now, stamp, name)
            write_json(path, again)
            out["objects"] += 1
            out["bytes"] += os.path.getsize(local)
        made = self.resend_packs({k: v for k, v in packs.items()}, started, REFRESH_STOP_S, min_days=P.REFRESH_DAYS)
        out["objects"] += made["objects"]
        out["bytes"] += made["bytes"]
        out.update(made_again=made["objects"], made_again_bytes=made["bytes"], held_back=made["held_back"],
                   failed=made["failed"])
        again = load_json(path) or {}
        for (stamp, name) in packs:
            key = f"{stamp}/{name}"
            rows.append((dt.datetime.fromisoformat(again[key]) if key in again else stamp_time(stamp), stamp, name))
        needed = {f"{s}/{o}" for _, s, o in rows}
        write_json(path, {k: v for k, v in again.items() if k in needed})
        out.update(missing=missing, due=sum(self.now - r[0] >= dt.timedelta(days=P.REFRESH_DAYS) for r in rows),
                   oldest_days=max(((self.now - r[0]).days for r in rows), default=0))
        self.log(f"  sent again: {out['objects']} objects, {out['bytes'] / 1e9:.2f} GB ({made['objects']} made again "
                 f"from the store); {out['due']} still due, {missing} not in the spool; the oldest the copy needs was "
                 f"sent {out['oldest_days']} days ago")
        return out

    # ── extend mode: hold what the copy needs by its lock, not by sending it again ──
    def read_retention(self, stamp: str, name: str):
        """The object's retain-until (UTC) as the bucket holds it on its current version: a datetime, None when it
        has no lock, or "missing" when the bucket has no current version of it."""
        from support.offsite import error_code
        try:
            r = self.client.get_object_retention(Bucket=self.env["OFFSITE_BUCKET"], Key=f"{PREFIX}/{stamp}/{name}")
        except Exception as exc:  # noqa: BLE001 — sorted by the bucket's code
            code = error_code(exc)
            if code == "NoSuchObjectLockConfiguration":
                return None
            if code in ("NoSuchKey", "404", "NotFound", "MethodNotAllowed"):   # gone, or a delete marker on top
                return "missing"
            raise
        return utc((r.get("Retention") or {}).get("RetainUntilDate"))

    def extend(self, started: float) -> dict:
        """After the manifest: every object the newest copy needs (and its own manifest) whose lock would lapse
        within EXTEND_AHEAD_DAYS gets its lock date set to LOCK_DAYS from now on its current version
        (s3:PutObjectRetention: a metadata call, no bytes). The lock dates are kept in the spool's RETENTION_FILE, so
        a night is a list compare: the bucket is asked only of an object never seen (once) and told only of one due.
        An object the bucket has lost is sent again from the spool if it is there, else counted `missing`. A refusal
        of the call itself (the upload key lacks the permission) stops the pass with one warning."""
        from support.offsite import error_code
        from support.offsite.restore import objects_needed
        if self.client is None:
            self.client = s3_client(self.env)
        path = os.path.join(self.spool, RETENTION_FILE)
        held = load_json(path) or {}
        now = self.now.astimezone(dt.timezone.utc)
        ahead, target = now + dt.timedelta(days=EXTEND_AHEAD_DAYS), now + dt.timedelta(days=LOCK_DAYS)
        packs = self.nospool_packs()
        needed = sorted(set(objects_needed(self.man)) | {(self.stamp, "manifest.json.gpg")})
        out = {"mode": "extend", "needed": len(needed), "read": 0, "extended": 0, "failed": 0, "missing": 0,
               "sent_again": 0, "not_reached": 0}
        refused = False
        for stamp, name in needed:
            key = f"{stamp}/{name}"
            if refused or time.monotonic() - started > REFRESH_STOP_S:
                out["not_reached"] += 1
                continue
            until = utc(held[key]) if held.get(key) else None
            if key not in held:
                try:
                    until = self.read_retention(stamp, name)
                except Exception as exc:  # noqa: BLE001 — counted; a refusal stops the pass
                    out["failed"] += 1
                    if error_code(exc) == "AccessDenied":
                        refused = True
                        self.warnings.append("the upload key may not read an object's lock (s3:GetObjectRetention); "
                                             "the console steps, (b)")
                    continue
                out["read"] += 1
                if until == "missing":
                    local = self.object_path(stamp, name)
                    if (stamp, name) not in packs and os.path.exists(local):
                        self.put(stamp, name, local)
                        out["sent_again"] += 1
                        self.warnings.append(f"{key}: not in the bucket; sent again from the spool")
                        until = self.read_retention(stamp, name)
                        until = None if until == "missing" else until
                    else:
                        out["missing"] += 1
                        self.warnings.append(f"{key}: the newest copy needs it and the bucket has no current version")
                        continue
                held[key] = until.isoformat() if until else ""
            if until is not None and until > ahead:
                continue
            try:
                self.client.put_object_retention(Bucket=self.env["OFFSITE_BUCKET"], Key=f"{PREFIX}/{key}",
                                                 Retention={"Mode": LOCK_MODE, "RetainUntilDate": target})
            except Exception as exc:  # noqa: BLE001 — counted; a refusal stops the pass
                out["failed"] += 1
                if error_code(exc) == "AccessDenied":
                    refused = True
                    self.warnings.append("the upload key may not extend an object's lock (s3:PutObjectRetention); "
                                         "the console steps, (b)")
                continue
            held[key] = target.isoformat()
            out["extended"] += 1
            if out["extended"] % 500 == 0:
                write_json(path, held)
        # kept: what the copy needs, and what the spool still holds (a confirmed entry is what lets trim remove it)
        keep = {f"{s}/{o}" for s, o in needed}
        write_json(path, {k: v for k, v in held.items()
                          if k in keep or os.path.exists(os.path.join(self.spool, "objects", k))})
        lapse = [utc(held[k]) for k in keep if held.get(k)]
        out["soonest_days"] = round(min(((u - now).total_seconds() / 86400 for u in lapse), default=LOCK_DAYS), 1)
        out["unlocked"] = sum(1 for k in keep if k in held and not held[k])
        self.log(f"  locks: {out['needed']} objects the copy needs, {out['extended']} extended to "
                 f"{target.date()}, {out['read']} read, {out['failed']} failed, {out['missing']} missing, "
                 f"{out['not_reached']} not reached; the soonest lapses in {out['soonest_days']} days")
        return out

    def trim(self) -> dict:
        """Extend mode only, after a whole lock pass: the spool keeps only what is in flight (spool_trim). A night
        whose pass failed, missed an object or ran out of time trims nothing: the spool is then the fallback."""
        r = self.refreshed if isinstance(self.refreshed, dict) else {}
        if self.mode != "extend" or self.local_only:
            return {"objects": 0, "bytes": 0, "skipped": "not extend mode"}
        if r.get("failed") or r.get("missing") or r.get("not_reached"):
            self.log("  spool trim: skipped, the lock pass was not whole")
            return {"objects": 0, "bytes": 0, "skipped": "the lock pass was not whole"}
        # Without the lock pass, an object is known held by its sending: every object a sent manifest names was uploaded
        # by a run that then wrote that manifest (send before manifest), and in extend mode (only once the current-version
        # expiry is unticked) the bucket removes no current object.
        out = spool_trim(self.spool, self.man, load_json(os.path.join(self.spool, RETENTION_FILE)) or {}, self.now,
                         assume_held=not self.extend_locks and bool(self.man.get("sent")))
        self.log(f"  spool trim: {out['objects']:,} objects removed ({out['bytes'] / 1e9:,.1f} GB); "
                 f"{out['kept']:,} kept ({out['kept_bytes'] / 1e9:,.1f} GB)")
        return out

    def put(self, stamp: str, name: str, local: str) -> None:
        if self.client is None:
            self.client = s3_client(self.env)
        upload(self.client, self.env["OFFSITE_BUCKET"], f"{PREFIX}/{stamp}/{name}", local)

    # ── the whole run ───────────────────────────────────────────────────
    def run(self, databases=None, trees=None, tree_options=None) -> dict:
        """One run at a time per spool: the scheduler's run and a hand run
        would otherwise both write `current.json` and the manifest."""
        if tree_options is not None:
            self.tree_options = tree_options
        import fcntl
        os.makedirs(self.spool, exist_ok=True)
        with open(os.path.join(self.spool, "lock"), "w") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise RuntimeError(f"another copy is running on {self.spool}") from None
            return self._run(databases, trees)

    def _run(self, databases=None, trees=None) -> dict:
        started = time.monotonic()
        self.log(f"offsite copy {self.stamp}: {self.man['kind']}{' (local only)' if self.local_only else ''}")
        for database, conf in (P.DATABASES if databases is None else databases).items():
            self.copy_database(database, conf)
        trees = P.TREES if trees is None else trees
        nospool = [t for t, (_r, fate, _w, _e) in trees.items()
                   if fate == P.SEND and (self.tree_options.get(t) or {}).get("spool", True) is False]
        for tree, (root, fate, _why, exclude) in trees.items():
            if fate == P.SEND and tree not in nospool:
                self.copy_tree(tree, root, exclude)
        for tree in nospool:            # after every other piece: the council store is paced, and waits its turn
            self.copy_nospool_tree(tree, trees[tree][0], self.tree_options[tree], started)
        self.man["finished"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        self.man["sent"] = not self.local_only
        name = "manifest.json.gpg"
        out = Sealed(self.object_path(self.stamp, name), self.env["OFFSITE_PASSPHRASE"])
        out.write(json.dumps(self.man, sort_keys=True).encode())
        out.close()
        self.send(name)         # last: a stamp with a manifest is a complete copy
        write_json(os.path.join(self.spool, "manifest.json"), self.man)
        if os.path.exists(os.path.join(self.spool, "current.json")):     # a run with nothing to copy saved none
            os.remove(os.path.join(self.spool, "current.json"))
        if not self.local_only:
            if self.mode == "extend":
                self.refreshed = (self.extend(started) if self.extend_locks
                                  else {"mode": "extend", "locks": "not extended (EXTEND_LOCKS off)"})
                self.refreshed["trimmed"] = self.trim()     # reads the pass's counts from self.refreshed
            else:
                self.refreshed = self.refresh(started)
        return self.man


# ── helpers ─────────────────────────────────────────────────────────────

def objects_of(entry: dict, stamp: str) -> list:
    """The objects of one table piece written by run `stamp`."""
    if "chunks" in entry:
        return [c["object"] for c in entry["chunks"] if c["stamp"] == stamp]
    return [entry["object"]] if entry.get("stamp") == stamp and entry.get("object") else []


def stamp_time(stamp: str) -> dt.datetime:
    return dt.datetime.strptime(stamp, "%Y%m%dT%H%M%S").astimezone()


KEEP_COPIES = 7     # prune keeps every object the newest KEEP_COPIES complete copies name ...
KEEP_DAYS = 30      # ... and every object a complete copy younger than KEEP_DAYS names


def kept_stamps(stamps, now: dt.datetime) -> list:
    """Of the complete copies' stamps, the ones kept: the newest KEEP_COPIES and any younger than KEEP_DAYS."""
    stamps = sorted(set(stamps))
    young = {s for s in stamps if now - stamp_time(s) <= dt.timedelta(days=KEEP_DAYS)}
    return sorted(set(stamps[-KEEP_COPIES:]) | young)


def spool_trim(spool: str, man: dict, held: dict, now: dt.datetime, dry_run: bool = False,
               assume_held: bool = False) -> dict:
    """Extend mode's spool: only objects in flight stay. Removed: an object whose lock the bucket has answered for
    (`held`, the retention file: its current version is there), and an object of an earlier stamp the newest copy
    `man` does not name (superseded; the bucket's copy is prune's). Kept: an object the newest copy needs that the
    bucket has not answered for, and the sealed manifest of a kept copy (prune reads it). `assume_held` counts every
    object the newest copy needs as answered for: what the first whole lock pass will let go. Returns counts."""
    from support.offsite.restore import objects_needed
    needed = {f"{s}/{o}" for s, o in objects_needed(man)}
    root = os.path.join(spool, "objects")
    stamps = sorted(os.listdir(root)) if os.path.isdir(root) else []
    complete = [s for s in stamps if os.path.exists(os.path.join(root, s, "manifest.json.gpg"))]
    keep_manifests = set(kept_stamps(complete + [man["stamp"]], now))
    out = {"objects": 0, "bytes": 0, "kept": 0, "kept_bytes": 0, "superseded_bytes": 0, "held_bytes": 0}
    for stamp in stamps:
        d = os.path.join(root, stamp)
        for name in sorted(os.listdir(d)):
            key, path = f"{stamp}/{name}", os.path.join(d, name)
            size = os.path.getsize(path)
            if name == "manifest.json.gpg":
                gone = stamp not in keep_manifests and stamp < man["stamp"]
                why = "superseded_bytes"
            elif key in needed:
                gone = key in held or assume_held
                why = "held_bytes"
            else:
                gone = stamp < man["stamp"] or key in held
                why = "superseded_bytes"
            if not gone:
                out["kept"] += 1
                out["kept_bytes"] += size
                continue
            out["objects"] += 1
            out["bytes"] += size
            out[why] += size
            if not dry_run:
                os.remove(path)
        if not dry_run and not os.listdir(d):
            os.rmdir(d)
    return out


def trim_report(log=print) -> int:
    """What extend mode's spool trim would free today, removing nothing: with the lock dates known now, and once the
    first whole lock pass has answered for every object the newest copy needs."""
    man = load_json(os.path.join(SPOOL, "manifest.json"))
    if not man:
        log("no manifest in the spool")
        return 1
    held = load_json(os.path.join(SPOOL, RETENTION_FILE)) or {}
    now = dt.datetime.now().astimezone()
    for label, assume in (("with the lock dates known now", False), ("after the first whole lock pass", True)):
        r = spool_trim(SPOOL, man, held, now, dry_run=True, assume_held=assume)
        log(f"{label}: {r['objects']:,} objects, {r['bytes'] / 1e9:,.1f} GB freed ({r['superseded_bytes'] / 1e9:,.1f} GB "
            f"superseded, {r['held_bytes'] / 1e9:,.1f} GB held by the bucket); {r['kept']:,} objects, "
            f"{r['kept_bytes'] / 1e9:,.1f} GB kept")
    return 0


def utc(when):
    """A lock date as an aware UTC datetime: from the bucket's datetime or the retention file's iso text."""
    if when is None or when == "":
        return None
    if isinstance(when, str):
        when = dt.datetime.fromisoformat(when)
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.timezone.utc)
    return when.astimezone(dt.timezone.utc)


def load_json(path: str):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return None


def write_json(path: str, obj) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, sort_keys=True)
    os.replace(tmp, path)


def known_sha(rel: str, sha):
    """The sha256 a manifest keeps for a file: "" where the file's own name is it (the document store)."""
    return "" if sha == os.path.basename(rel) else sha


def scan_tree(root: str, exclude=()) -> dict:
    """relative path -> (size, mtime_ns, inode) for regular files; links and other
    kinds are left out (a tree here holds documents, not links)."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        dirnames[:] = sorted(d for d in dirnames
                             if not excluded(os.path.normpath(os.path.join(rel_dir, d)), exclude))
        for fn in sorted(filenames):
            rel = os.path.normpath(os.path.join(rel_dir, fn))
            if excluded(rel, exclude):
                continue
            try:
                st = os.lstat(os.path.join(dirpath, fn))
            except OSError:
                continue
            if (st.st_mode & 0o170000) == 0o100000:
                out[rel] = (st.st_size, st.st_mtime_ns, st.st_ino)
    return out


def excluded(rel: str, exclude) -> bool:
    return any(rel == e or rel.startswith(e.rstrip("/") + "/") for e in exclude)


class _Hashing:
    def __init__(self, f):
        self.f, self.h = f, hashlib.sha256()

    def read(self, n=-1):
        b = self.f.read(n)
        self.h.update(b)
        return b


def add_file(tar, root: str, rel: str):
    """Add one file; (size, mtime_ns, sha256) as copied, or None when it
    could not be read whole."""
    path = os.path.join(root, rel)
    try:
        with open(path, "rb") as f:
            st = os.fstat(f.fileno())
            info = tarfile.TarInfo(rel)
            info.size, info.mtime, info.mode = st.st_size, st.st_mtime, st.st_mode & 0o7777
            hf = _Hashing(f)
            tar.addfile(info, hf)
            if os.fstat(f.fileno()).st_mtime_ns != st.st_mtime_ns:
                return None
            return st.st_size, st.st_mtime_ns, hf.h.hexdigest()
    except OSError:
        return None


SHA_NAME = re.compile(r"[0-9a-f]{64}")


def store_path(root: str, sha: str) -> str:
    """A document's place under a store root: `<root>/<aa>/<sha256>` (docstore.landing.path_for)."""
    return os.path.join(root, sha[:2], sha)


def scan_store(root: str, held=()) -> list:
    """[(inode, sha256)] of the documents under a store root that `held` does not name, in the disk's order. Names
    only (a directory read, no stat): a file is its sha and never changes, so one already held needs no look. Only
    `<aa>/<sha256>` counts: a landing's `*.tmp<pid>`, rsync's `.name.XXXX` and the sync's dot files are left out."""
    out = []
    with os.scandir(root) as top:
        for d in top:
            if len(d.name) != 2 or not d.is_dir(follow_symlinks=False):
                continue
            with os.scandir(d.path) as inner:
                for e in inner:
                    n = e.name
                    if n.startswith(d.name) and n not in held and SHA_NAME.fullmatch(n) and e.is_file(follow_symlinks=False):
                        out.append((e.inode(), n))
    out.sort()
    return out


class BadMember(Exception):
    """A store file that cannot go into an object: missing, unreadable, or not the bytes its name says."""

    def __init__(self, sha: str, why: str):
        super().__init__(f"{sha}: {why}")
        self.sha, self.why = sha, why


def write_pack(fileobj, root: str, files) -> None:
    """The plain bytes of one spool-less object: a tar of `files` ([sha256, size], in that order) read from the store,
    every header fixed (GNU format, mtime 0, mode 0644, no owner), so the same files always make the same bytes. Each
    file is checked against its name and its recorded size as it is read; a mismatch raises BadMember."""
    with tarfile.open(fileobj=fileobj, mode="w|", format=tarfile.GNU_FORMAT) as tar:
        for sha, size in files:
            try:
                f = open(store_path(root, sha), "rb")
            except OSError as exc:
                raise BadMember(sha, f"not readable in the store ({type(exc).__name__})") from None
            with f:
                if os.fstat(f.fileno()).st_size != size:
                    raise BadMember(sha, f"its size is not the {size} bytes recorded")
                info = tarfile.TarInfo(f"{sha[:2]}/{sha}")
                info.size, info.mtime, info.mode = size, 0, 0o644
                hf = _Hashing(f)
                try:
                    tar.addfile(info, hf)
                except OSError as exc:
                    raise BadMember(sha, f"read failed ({type(exc).__name__})") from None
                if hf.h.hexdigest() != sha:
                    raise BadMember(sha, "its bytes do not hash to its name")


def seal_pack(dst: str, root: str, files, passphrase: str) -> dict:
    """One spool-less object sealed to `dst`: {sha256 (of the plain tar), plain_bytes, bytes}. On BadMember the
    partial object is removed and the error raised."""
    out = Sealed(dst, passphrase)
    try:
        write_pack(out, root, files)
    except BaseException:
        try:
            out.close()
        except Exception:  # noqa: BLE001 — the first error is the one that matters
            pass
        if os.path.exists(dst):
            os.remove(dst)
        raise
    meta = out.close()
    return {"sha256": meta["sha256"], "plain_bytes": meta["plain_bytes"], "bytes": meta["bytes"]}


def pack_sample(tm: dict, sample_bytes=None) -> list:
    """A spool-less tree's objects a rehearsal restores, in name order: every one when `sample_bytes` is None; else the
    oldest and the newest, then objects spread evenly between, until about `sample_bytes` plain bytes. Chosen the
    same way every time, so the fetch and the restore agree."""
    packs = [tm["packs"][k] for k in sorted(tm.get("packs") or {})]
    if sample_bytes is None or not packs:
        return packs
    chosen, total = [], 0
    order = [0, len(packs) - 1]
    step = len(packs)
    while step > 1:
        step = max(1, step // 2)
        order += list(range(step, len(packs), step))
    for n in order:
        if total >= sample_bytes:
            break
        if n not in chosen:
            chosen.append(n)
            total += packs[n]["plain_bytes"]
    return [packs[n] for n in sorted(chosen)]


def plan(prev_path: str = None, log=print) -> int:
    """What tonight would copy: per database the tables that moved since the
    newest manifest, with on-disk sizes. Reads counters only."""
    prev = load_json(prev_path or os.path.join(SPOOL, "manifest.json")) or {}
    total = 0
    for database, conf in P.DATABASES.items():
        with db.connect(conf["login"], database) as conn:
            rows = conn.execute(TABLES_SQL).fetchall()
        fates = {}
        for schema, table, node, ins, upd, dele, size, _pages, _gen in rows:
            piece = P.table_piece(database, schema, table)
            fate, _ = P.fate(database, schema, table)
            old = prev.get("pieces", {}).get(piece, {})
            moved = old.get("sig") != f"{node}:{ins}:{upd}:{dele}"
            f = fates.setdefault(fate, [0, 0, 0])
            f[0] += 1
            f[1] += size
            if moved and fate != P.OUT:
                f[2] += size
                total += size
        log(f"{database}{' (frozen)' if conf['frozen'] else ''}: " + "; ".join(
            f"{k} {v[0]} tables {v[1] / 1e9:.1f} GB, moved {v[2] / 1e9:.1f} GB" for k, v in sorted(fates.items())))
    for tree, (root, fate, _w, exclude) in P.TREES.items():
        files = scan_tree(root, exclude)
        log(f"tree {tree}: {fate}, {len(files):,} files, {sum(f[0] for f in files.values()) / 1e9:.2f} GB")
    log(f"tables moved since the newest manifest: {total / 1e9:.1f} GB on disk, heap and TOAST")
    return 0


def run_job(argv) -> int:
    started = jobrun.now()
    full = True if "--full" in argv else None
    ok, why, man = True, "", None
    try:
        r = Run(full=full, local_only="--local" in argv)
        man = r.run()
    except Exception as exc:  # noqa: BLE001 — the record and the alarm carry it
        ok, why = False, f"{type(exc).__name__}: {exc}"[:500]
    rec = summary(man) if man else {}
    again = r.refreshed if man else {}
    rec["sent_again"] = again
    rec["files_left"] = sum(t.get("left", 0) for t in man["trees"].values()) if man else 0
    if again.get("mode") == "extend":
        if again.get("missing") or again.get("failed") or again.get("unlocked"):
            ok, why = False, (f"locks: {again.get('missing', 0)} objects the copy needs missing from the bucket, "
                              f"{again.get('failed', 0)} calls failed, {again.get('unlocked', 0)} unlocked")
        elif again.get("soonest_days", LOCK_DAYS) < HOLD_WARN_DAYS:
            ok, why = False, f"an object the copy needs has its lock lapse in {again['soonest_days']} days"
    elif again.get("oldest_days", 0) > WARN_DAYS:
        ok, why = False, f"an object the copy needs was last sent {again['oldest_days']} days ago (the bucket keeps 45)"
    rec.update({"ok": ok, "why": why, "at": dt.datetime.now().astimezone().isoformat(timespec="seconds")})
    write_json(RECORD, rec)
    held = (f"{again.get('extended', 0)} locks extended, {(again.get('trimmed') or {}).get('bytes', 0) / 1e9:.1f} GB "
            "trimmed from the spool") if again.get("mode") == "extend" else f"{again.get('objects', 0)} objects sent again"
    detail = why or (f"{rec['kind']} {rec['stamp']}: {rec['copied']} pieces, {rec['sealed_bytes'] / 1e9:.2f} GB sealed; "
                     f"{held}, {rec['files_left']} files left")
    jobrun.record(JOB, ok, detail, started, {k: rec.get(k) for k in ("stamp", "kind", "copied", "sealed_bytes")})
    print(f"offsite copy: {'ok' if ok else 'FAILED'} {detail}")
    if not ok or rec.get("warnings"):
        from support import alarm
        alarm.send(f"qv4 {os.uname().nodename}: off-site copy {'failed' if not ok else 'warnings'}",
                   why or "; ".join(rec["warnings"][:5]))
    return 0 if ok else 1


def summary(man: dict) -> dict:
    """The record a board check reads: no paths of files, no values."""
    tonight = [p for p in man["pieces"].values() if p.get("stamp") == man["stamp"]]
    trees = [t for t in man["trees"].values() if t.get("object") or t.get("objects")]
    sealed = sum(p.get("bytes", 0) for p in tonight) + sum(t.get("bytes", 0) for t in trees)
    nospool = {name: {"files": t.get("files", 0), "objects": len(t.get("packs") or {}),
                      "held_bytes": t.get("held_bytes", 0), "sent_files": t.get("sent_files", 0),
                      "sent_bytes": t.get("bytes", 0), "left": t.get("left", 0), "left_bytes": t.get("left_bytes", 0),
                      "absent": bool(t.get("absent"))}
               for name, t in man["trees"].items() if t.get("spool") is False}
    frozen = {d: v["stamp"] for d, v in man["databases"].items() if v.get("frozen")}
    frozen_moved = sorted(p for p, v in man["pieces"].items()
                          if v.get("stamp") == man["stamp"] and v.get("why") == "changed"
                          and man["databases"].get(p.split(":")[0], {}).get("frozen"))
    return {"stamp": man["stamp"], "kind": man["kind"], "sent": man.get("sent"), "copied": len(tonight) + len(trees),
            "sealed_bytes": sealed, "pieces": len(man["pieces"]), "frozen_moved": frozen_moved,
            "frozen_checked": frozen, "warnings": man.get("warnings", []), "nospool": nospool}


if __name__ == "__main__":
    sys.exit(run_job(sys.argv[1:]))
