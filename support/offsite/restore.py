"""The restore rehearsal (track B): the newest off-site copy brought back
into a scratch database server on /mnt/hdd2 and checked to equality, every
step timed.

Equality is exact, not "90% of the primary", and holds two ways. On the
way in, every object's text has the sha256 the copy recorded as it left the
source, so the loaded rows are the source's rows. On the way out, the table
read back with the same `COPY ... TO STDOUT` holds the same rows: the same
count and the same order-free sum of each row's hash (a multiset hash).
Order cannot be compared: a table loaded by COPY does not read back in load
order (PostgreSQL 18's bulk insert, measured 19 October). Every file of
every tree gives its recorded sha256; a spool-less tree's (the council
store's) are its names, checked on a sample of its objects (PACK_SAMPLE_BYTES)
unless `--whole`.

The order of a restore: the schema before data (pg_restore
--section=pre-data), every table's rows, the sequences (a value the copy
could read, else an owned sequence set from its column's maximum), then the
schema after data (indexes, constraints; pg_restore --section=post-data in
parallel), then the trees.

Each database is created as its source was: the encoding, locale provider,
collation and ctype the copy recorded from pg_database (a CHECK or an
index on text holds only under the collation it was validated with; under
"C" three links.links rows broke `row_a < row_b`, 22 October). A copy
made before the manifest carried them takes the live server's settings,
read at restore time, and the record says which was used. The scratch
server's initdb takes the first database's.

The scratch server is our own: initdb under the work folder, socket only
(no TCP), port 5434, run as a transient user unit so it outlives a caller
started by systemd-run. Its tuning is a bulk load's (no fsync, minimal WAL),
which a real restore would use too. It never touches the server on 5432.
The restored copy holds what the registers hold, home addresses included,
so it is removed after the rehearsal unless --keep.

Keys: the bucket through the old estate's read-only off-site key
(`offsite-read.env`: Get and List only), the passphrase from the push file
(`offsite.env`), each read at the moment of use and never printed.

    python -m support.offsite restore                       from the bucket
    python -m support.offsite restore --source local        from /mnt/hdd2/qv4-offsite
    python -m support.offsite restore --databases querynz_v4 --trees qv4-inbox
    python -m support.offsite restore --keep                leave the server running

Record: `<live>/checks/offsite-restore-last.json`."""
import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from concurrent.futures import ProcessPoolExecutor

from support import db
from support.offsite import read_env, ENV_FILE, LIVE
from support.offsite import copy as C
from support.offsite import pieces as P

ROOT = os.environ.get("QV4_RESTORE_ROOT") or "/mnt/hdd2/qv4-restore"
PORT = 5434
UNIT = "qv4-restore-scratch"
READ_ENV = os.path.join(db.CRED_DIR, "offsite-read.env")
RECORD = os.path.join(LIVE, "checks", "offsite-restore-last.json")
SERVER_SETTINGS = ("listen_addresses=", "fsync=off", "synchronous_commit=off", "full_page_writes=off",
                   "wal_level=minimal", "max_wal_senders=0", "shared_buffers=2GB", "maintenance_work_mem=1GB",
                   "max_parallel_maintenance_workers=2", "checkpoint_timeout=30min", "max_wal_size=16GB",
                   "autovacuum=off")
# initdb's settings when the rehearsal restores no database (trees only)
SERVER_LOCALE = {"encoding": "UTF8", "provider": "libc", "collate": "C.UTF-8", "ctype": "C.UTF-8",
                 "locale": None, "icu_rules": None, "from": "default"}
# Speed (25 November 2026): one Python process hashing every row in and out ran at 10 MB/s and took the rehearsal past
# its 12 hours; the scratch server sat at 2% of a core. The loads and the read-backs now run JOBS at once in worker
# processes, the read-back through psql in 1 MB blocks (psycopg gives a COPY back one row at a time), a big table's
# read-back in page ranges, and the downloads FETCH_STREAMS at once.
JOBS = 8
FETCH_STREAMS = 4
CHECK_PAGES = 131_072        # 1 GB of 8 kB pages per read-back range
# A spool-less tree (the council store, up to 2.2 TB) is rehearsed on a sample of its objects, about this many plain
# bytes (the oldest, the newest, and objects spread between): the whole would not fit on /mnt/hdd2 beside the spool,
# nor come down the link in the rehearsal's 12 hours. `--whole` restores every object.
PACK_SAMPLE_BYTES = 20_000_000_000


class Source:
    """Where the objects come from: `fetch(stamp, name)` gives a local path."""

    def __init__(self, kind: str, work: str, spool: str = None, client=None, bucket: str = None):
        self.kind, self.work, self.spool = kind, work, spool or C.SPOOL
        self.client, self.bucket = client, bucket
        self.fetched_bytes, self.fetch_s = 0, 0.0

    @classmethod
    def bucket_source(cls, work: str):
        import boto3
        env = read_env(READ_ENV)
        client = boto3.client("s3", region_name=env.get("OFFSITE_REGION", "ap-southeast-2"),
                              aws_access_key_id=env["OFFSITE_READ_ACCESS_KEY_ID"],
                              aws_secret_access_key=env["OFFSITE_READ_SECRET_ACCESS_KEY"])
        return cls("bucket", work, client=client, bucket=env.get("OFFSITE_BUCKET", "querynz-offsite"))

    def newest_stamp(self) -> str:
        if self.kind == "local":
            return C.load_json(os.path.join(self.spool, "manifest.json"))["stamp"]
        stamps, token = [], None
        while True:
            kw = {"Bucket": self.bucket, "Prefix": C.PREFIX + "/"}
            if token:
                kw["ContinuationToken"] = token
            page = self.client.list_objects_v2(**kw)
            stamps += [o["Key"].split("/")[1] for o in page.get("Contents", [])
                       if o["Key"].endswith("/manifest.json.gpg")]
            if not page.get("IsTruncated"):
                break
            token = page["NextContinuationToken"]
        if not stamps:
            raise RuntimeError("no complete copy in the bucket")
        return max(stamps)

    def prefetch(self, wanted: list, streams: int = FETCH_STREAMS) -> None:
        """Download `wanted` [(stamp, name)] in order on `streams` threads, so
        the link and the load overlap; `fetch` then waits for its object."""
        if self.kind == "local":
            return
        self._guard = getattr(self, "_guard", None) or threading.Lock()
        self._locks = getattr(self, "_locks", None) or {}
        todo = iter(list(wanted))

        def run():
            while True:
                with self._guard:
                    item = next(todo, None)
                if item is None:
                    return
                try:
                    self.fetch(*item)
                except Exception:  # noqa: BLE001 — fetch() retries in the caller and raises there
                    return
        for _ in range(streams):
            threading.Thread(target=run, daemon=True).start()

    def fetch(self, stamp: str, name: str) -> str:
        if self.kind == "local":
            return os.path.join(self.spool, "objects", stamp, name)
        path = os.path.join(self.work, "objects", stamp, name)
        guard = getattr(self, "_guard", None)
        if guard is None or os.path.exists(path):
            return self._download(stamp, name, path)
        with guard:
            lock = self._locks.setdefault(path, threading.Lock())
        with lock:          # one download per object; the loader waits for the one it needs
            return self._download(stamp, name, path)

    def _download(self, stamp: str, name: str, path: str) -> str:
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            t0 = time.monotonic()
            self.client.download_file(self.bucket, f"{C.PREFIX}/{stamp}/{name}", path + ".part")
            os.replace(path + ".part", path)
            self.fetch_s += time.monotonic() - t0
            self.fetched_bytes += os.path.getsize(path)
        return path


def objects_needed(man: dict, databases=None, trees=None, sample_bytes=None) -> list:
    """Every object a restore of `man` reads, in the order it reads them. A spool-less tree's objects are all of
    them, or the rehearsal's sample of them (`sample_bytes`, copy.pack_sample)."""
    out = []
    for database in (sorted(man["databases"]) if databases is None else databases):
        dbm = man["databases"][database]
        out.append((dbm["stamp"], dbm["schema"]))
        for piece, v in sorted(man["pieces"].items()):
            if piece.startswith(database + ":") and v["fate"] == "send":
                out += [(seg["stamp"], seg["object"]) for seg in segments(v)]
    for tree in (sorted(man["trees"]) if trees is None else trees):
        if "packs" in man["trees"][tree]:
            out += [(p["stamp"], p["object"]) for p in C.pack_sample(man["trees"][tree], sample_bytes)]
            continue
        name = C.object_name(f"tree:{tree}") + ".tar.zst.gpg"
        out += [(st, name) for st in sorted({f[3] for f in man["trees"][tree]["files"].values()})]
    return out


def read_manifest(src: Source, stamp: str, passphrase: str) -> dict:
    gpg, zstd = C.opened(src.fetch(stamp, "manifest.json.gpg"), passphrase)
    data = zstd.stdout.read()
    zstd.wait()
    gpg.wait()
    return json.loads(data)


# ── locales ─────────────────────────────────────────────────────────────

def live_locale(database: str) -> dict:
    """The live server's settings for `database`, read now, through the
    login the copy reads it with."""
    login = {**P.OLD_DATABASES, **P.DATABASES}.get(database, {}).get("login", db.OWNER_KEY)   # a copy from before 11 Nov
    with db.connect(login, database) as conn:
        return C.database_locale(conn.cursor())


def database_locales(man: dict, databases, live=live_locale) -> dict:
    """{database: its locale, with "from": "manifest" or "live server"}."""
    out = {}
    for database in databases:
        recorded = man["databases"][database].get("locale")
        out[database] = (dict(recorded, **{"from": "manifest"}) if recorded
                         else dict(live(database), **{"from": "live server"}))
    return out


def literal(s: str) -> str:
    return "'" + s.replace("'", "''") + "'"


def initdb_locale_args(loc: dict) -> list:
    args = ["-E", loc["encoding"], f"--locale-provider={loc['provider']}", f"--locale={loc['collate']}",
            f"--lc-collate={loc['collate']}", f"--lc-ctype={loc['ctype']}"]
    if loc["provider"] == "icu":
        args.append(f"--icu-locale={loc['locale']}")
        if loc.get("icu_rules"):
            args.append(f"--icu-rules={loc['icu_rules']}")
    elif loc["provider"] == "builtin":
        args.append(f"--builtin-locale={loc['locale']}")
    return args


def create_database_sql(database: str, loc: dict) -> str:
    if loc["provider"] not in C.PROVIDERS.values():
        raise ValueError(f"{database}: unknown locale provider")
    sql = (f"CREATE DATABASE {C.qident(database)} TEMPLATE template0 ENCODING {literal(loc['encoding'])} "
           f"LOCALE_PROVIDER {loc['provider']} LC_COLLATE {literal(loc['collate'])} LC_CTYPE {literal(loc['ctype'])}")
    if loc["provider"] == "icu":
        sql += f" ICU_LOCALE {literal(loc['locale'])}"
        if loc.get("icu_rules"):
            sql += f" ICU_RULES {literal(loc['icu_rules'])}"
    elif loc["provider"] == "builtin":
        sql += f" BUILTIN_LOCALE {literal(loc['locale'])}"
    return sql


def create_database(root: str, database: str, loc: dict, connect=None) -> None:
    import psycopg
    with (connect or psycopg.connect)(conninfo(root, "postgres"), autocommit=True) as c:
        c.execute(f"DROP DATABASE IF EXISTS {C.qident(database)}")
        c.execute(create_database_sql(database, loc))


# ── the scratch server ──────────────────────────────────────────────────

def socket_dir(root: str) -> str:
    return os.path.join(root, "sock")


def start_server(root: str, locale: dict, port: int = PORT, run=subprocess.run) -> None:
    pgdata, sock = os.path.join(root, "pgdata"), socket_dir(root)
    os.makedirs(sock, mode=0o700, exist_ok=True)
    if not os.path.exists(os.path.join(pgdata, "PG_VERSION")):
        r = run(["initdb", "-D", pgdata, "-A", "trust", *initdb_locale_args(locale), "-U", "restore"],
                capture_output=True)
        if r.returncode:
            raise RuntimeError(f"initdb: {r.stderr.decode(errors='replace')[-300:]}")
    if run(["pg_isready", "-q", "-h", sock, "-p", str(port)]).returncode == 0:
        return
    cmd = ["systemd-run", "--user", "--unit", UNIT, "--collect", "--quiet", "/usr/bin/postgres", "-D", pgdata,
           "-k", sock, "-p", str(port)]
    for s in SERVER_SETTINGS:
        cmd += ["-c", s]
    r = run(cmd, capture_output=True)
    if r.returncode:
        raise RuntimeError(f"scratch server did not start: {r.stderr.decode(errors='replace')[-300:]}")
    for _ in range(60):
        if run(["pg_isready", "-q", "-h", sock, "-p", str(port)]).returncode == 0:
            return
        time.sleep(1)
    raise RuntimeError("scratch server not ready after 60 s")


def stop_server(run=subprocess.run) -> None:
    run(["systemctl", "--user", "stop", UNIT], capture_output=True)


def clear_scratch(root: str, run=subprocess.run, kill=os.kill, log=print) -> None:
    """Begin from nothing (24 November 2026): a failed rehearsal keeps its server and its half-restored folder for a
    look, and one stopped by the worker never reaches its `finally`; the next rehearsal found the 19 November server
    still on the folder, reused the half-restored data, and the two servers shut each other down. Stops the unit,
    stops any server still named in the folder's postmaster.pid (only a postgres whose data folder is this one), and
    removes the folder, the socket and the trees; the downloads in `work` are kept, by name, for reuse."""
    import signal
    stop_server(run=run)
    pgdata = os.path.join(root, "pgdata")
    try:
        with open(os.path.join(pgdata, "postmaster.pid")) as f:
            pid = int(f.readline().strip())
        with open(f"/proc/{pid}/cmdline", "rb") as f:
            argv = f.read().split(b"\0")
        if argv and argv[0].endswith(b"postgres") and os.path.realpath(pgdata).encode() in argv:
            log(f"  stopping the scratch server left running (pid {pid})")
            kill(pid, signal.SIGINT)                     # fast shutdown
            for _ in range(60):
                if not os.path.exists(f"/proc/{pid}"):
                    break
                time.sleep(1)
            else:
                kill(pid, signal.SIGQUIT)
    except (OSError, ValueError):
        pass
    for sub in ("pgdata", "trees", "sock"):
        path = os.path.join(root, sub)
        if os.path.realpath(path).startswith(os.path.realpath(root) + os.sep):
            shutil.rmtree(path, ignore_errors=True)


def conninfo(root: str, database: str, port: int = PORT) -> str:
    return f"host={socket_dir(root)} port={port} user=restore dbname={database}"


def scratch_env(root: str, database: str, port: int = PORT) -> dict:
    env = dict(os.environ)
    env.update({"PGHOST": socket_dir(root), "PGPORT": str(port), "PGUSER": "restore", "PGDATABASE": database})
    env.pop("PGPASSWORD", None)
    env.pop("PGOPTIONS", None)
    return env


# ── one database ────────────────────────────────────────────────────────

def pg_restore_section(dump: str, section: str, root: str, database: str, jobs: int = 1, run=subprocess.run):
    r = run(["pg_restore", f"--section={section}", "--no-owner", "--no-privileges", "--exit-on-error",
             "-j", str(jobs), "-d", database, dump], env=scratch_env(root, database), capture_output=True)
    if r.returncode:
        raise RuntimeError(f"pg_restore {section} {database}: {r.stderr.decode(errors='replace')[-400:]}")


def restore_database(database: str, man: dict, src: Source, passphrase: str, root: str, jobs: int, locale: dict,
                     log=print) -> dict:
    import psycopg
    rec = {"tables": 0, "rows": 0, "plain_bytes": 0, "in_bad": [], "out_bad": [], "skipped": [], "seconds": {},
           "locale": locale}
    dbm = man["databases"][database]
    t = time.monotonic()
    work_plain = os.path.join(root, "work", f"{database}-schema.dump")
    os.makedirs(os.path.dirname(work_plain), exist_ok=True)
    gpg, zstd = C.opened(src.fetch(dbm["stamp"], dbm["schema"]), passphrase)
    with open(work_plain, "wb") as f:
        shutil.copyfileobj(zstd.stdout, f)
    if zstd.wait() or gpg.wait():
        raise RuntimeError(f"{database}: schema object does not open")
    create_database(root, database, locale)
    pg_restore_section(work_plain, "pre-data", root, database)
    rec["seconds"]["schema_before"] = round(time.monotonic() - t, 1)

    t = time.monotonic()
    mine = {p: v for p, v in man["pieces"].items() if p.startswith(database + ":")}
    ci = conninfo(root, database)
    wanted, loads = {}, []
    for piece, v in sorted(mine.items(), key=lambda kv: -kv[1].get("plain_bytes", 0)):    # the big ones first
        if v["fate"] == "out":
            continue
        if v["fate"] == "local" and src.kind != "local":
            rec["skipped"].append(f"{piece}: kept on the box only, not in the bucket")
            continue
        wanted[piece] = piece.split(":", 1)[1].split(".", 1)
        loads += [(piece, seg) for seg in segments(v)]          # a big table's ranges load side by side
    sums = {p: Multiset() for p in wanted}
    with ProcessPoolExecutor(max_workers=jobs, initializer=die_with_parent, initargs=(os.getpid(),)) as pool:
        running = []
        for piece, seg in loads:            # fetched in the prefetch's order; each goes to a worker once it is here
            path = src.fetch(seg["stamp"], seg["object"])
            running.append((piece, seg, pool.submit(load_object, ci, *wanted[piece], path, passphrase)))
        for piece, seg, fut in running:
            sha, rows, n, m = fut.result()
            if sha != seg["sha256"] or rows != seg["rows"]:
                rec["in_bad"].append(piece)
            sums[piece].add(m)
            rec["rows"] += rows
            rec["plain_bytes"] += n
    loaded = {p: (*wanted[p], sums[p].digest()) for p in wanted}
    rec["tables"] = len(loaded)
    rec["seconds"]["rows_in"] = round(time.monotonic() - t, 1)
    log(f"    rows in: {rec['tables']} tables, {rec['plain_bytes'] / 1e9:,.1f} GB in {rec['seconds']['rows_in']:,} s")

    t = time.monotonic()
    set_sequences(root, database, dbm.get("sequences") or {})
    rec["seconds"]["sequences"] = round(time.monotonic() - t, 1)
    t = time.monotonic()
    pg_restore_section(work_plain, "post-data", root, database, jobs=jobs)
    os.remove(work_plain)
    rec["seconds"]["schema_after"] = round(time.monotonic() - t, 1)

    t = time.monotonic()
    with psycopg.connect(ci) as conn:
        shape = {(s, r): (pages, gen) for s, r, pages, gen in conn.execute(SHAPE_SQL).fetchall()}
    ranges = []
    for piece, (schema, table, _) in loaded.items():
        pages, generated = shape.get((schema, table), (0, True))
        ranges += [(piece, lo, hi) for lo, hi in page_ranges(pages, generated)]
    backs = {p: Multiset() for p in loaded}
    with ProcessPoolExecutor(max_workers=jobs, initializer=die_with_parent, initargs=(os.getpid(),)) as pool:
        futs = [(piece, pool.submit(read_back, root, database, *loaded[piece][:2], lo, hi)) for piece, lo, hi in ranges]
        for piece, fut in futs:
            backs[piece].add(fut.result())
    for piece, (_, _, want) in loaded.items():
        if backs[piece].digest() != want or want[1] != mine[piece]["rows"]:
            rec["out_bad"].append(piece)
    rec["seconds"]["check"] = round(time.monotonic() - t, 1)
    rec["equal"] = rec["tables"] - len(set(rec["in_bad"]) | set(rec["out_bad"]))
    log(f"  {database}: {rec['tables']} tables, {rec['rows']:,} rows, {rec['equal']} equal; {rec['seconds']}")
    return rec


SHAPE_SQL = """
SELECT n.nspname, c.relname, pg_relation_size(c.oid) / current_setting('block_size')::int,
       EXISTS (SELECT 1 FROM pg_attribute a WHERE a.attrelid = c.oid AND a.attgenerated <> '')
  FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.relkind = 'r'"""


def page_ranges(pages: int, generated: bool, per: int = None) -> list:
    """A table's read-back ranges [(lo, hi)] of pages, the last open-ended; one whole read (None, None) for a small
    table or one with a generated column (`SELECT *` carries a generated column, `COPY table` does not)."""
    per = per or CHECK_PAGES
    if generated or pages <= per:
        return [(None, None)]
    n = -(-pages // per)
    return [(k * per, (k + 1) * per if k < n - 1 else None) for k in range(n)]


def range_sql(schema: str, table: str, lo, hi) -> str:
    name = f"{C.qident(schema)}.{C.qident(table)}"
    if lo is None:
        return f"COPY {name} TO STDOUT"
    upper = "" if hi is None else f" AND ctid < '({hi},0)'::tid"
    return f"COPY (SELECT * FROM {name} WHERE ctid >= '({lo},0)'::tid{upper}) TO STDOUT"


def die_with_parent(pid: int) -> None:
    """A pool worker ends when the rehearsal (`pid`) does (25 November 2026: a rehearsal stopped by a signal left its
    eight workers running). The worker's parent is the fork server, not the rehearsal, so it watches the pid."""
    def watch():
        while True:
            time.sleep(2)
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                os._exit(1)
    threading.Thread(target=watch, daemon=True).start()


def load_object(ci: str, schema: str, table: str, path: str, passphrase: str) -> tuple:
    """One object's rows into its table, in a worker: (sha256, rows, bytes, (multiset sum, rows))."""
    import psycopg
    m, h, rows, n = Multiset(), hashlib.sha256(), 0, 0
    with psycopg.connect(ci, autocommit=True) as conn:
        with conn.cursor().copy(f"COPY {C.qident(schema)}.{C.qident(table)} FROM STDIN") as cp:
            gpg, zstd = C.opened(path, passphrase)
            for chunk in iter(lambda: zstd.stdout.read(C.CHUNK), b""):
                h.update(chunk)
                rows += chunk.count(b"\n")
                n += len(chunk)
                m.feed(chunk)
                cp.write(chunk)
            if zstd.wait() or gpg.wait():
                raise RuntimeError(f"{schema}.{table}: {os.path.basename(path)} does not open")
    m.digest()                  # raises if the object ends mid-row
    return h.hexdigest(), rows, n, (m.acc, m.rows)


def read_back(root: str, database: str, schema: str, table: str, lo, hi, popen=subprocess.Popen) -> tuple:
    """One range of a table read back through psql in blocks, in a worker: (multiset sum, rows)."""
    m = Multiset()
    p = popen(["psql", "-X", "-q", "-v", "ON_ERROR_STOP=1"], env=scratch_env(root, database),
              stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p.stdin.write((C.SESSION_SQL + "; " + range_sql(schema, table, lo, hi) + ";\n").encode())
    p.stdin.close()
    for chunk in iter(lambda: p.stdout.read(C.CHUNK), b""):
        m.feed(chunk)
    err = p.stderr.read()
    if p.wait():
        raise RuntimeError(f"read back {schema}.{table}: {err.decode(errors='replace')[-300:]}")
    m.digest()
    return m.acc, m.rows


def segments(entry: dict) -> list:
    """The objects that hold one table: its page ranges, or itself."""
    return entry.get("chunks") or [entry]


class Multiset:
    """An order-free hash of a table's text: the number of rows and the sum,
    modulo 2**128, of each row's 128-bit BLAKE2b. Two tables with the same
    rows in any order give the same digest."""

    def __init__(self):
        self.acc, self.rows, self.tail = 0, 0, b""

    def feed(self, b: bytes) -> None:
        lines = (self.tail + b).split(b"\n")
        self.tail = lines.pop()
        self.rows += len(lines)
        h = hashlib.blake2b
        self.acc += sum(int.from_bytes(h(ln, digest_size=16).digest(), "little") for ln in lines)

    def add(self, part: tuple) -> None:
        """Another part of the same table, hashed elsewhere: (sum, rows)."""
        self.acc += part[0]
        self.rows += part[1]

    def digest(self) -> tuple:
        if self.tail:
            raise ValueError("a table's text ends mid-row")
        return f"{self.acc % (1 << 128):032x}", self.rows


OWNED_SEQUENCES_SQL = """
SELECT sn.nspname, s.relname, tn.nspname, t.relname, a.attname
  FROM pg_class s JOIN pg_namespace sn ON sn.oid = s.relnamespace
  JOIN pg_depend d ON d.objid = s.oid AND d.classid = 'pg_class'::regclass AND d.deptype IN ('a', 'i')
  JOIN pg_class t ON t.oid = d.refobjid JOIN pg_namespace tn ON tn.oid = t.relnamespace
  JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = d.refobjsubid
 WHERE s.relkind = 'S'"""


def set_sequences(root: str, database: str, recorded: dict) -> None:
    import psycopg
    q = C.qident
    with psycopg.connect(conninfo(root, database), autocommit=True) as conn:
        owned = {f"{sn}.{s}": (tn, t, a) for sn, s, tn, t, a in conn.execute(OWNED_SEQUENCES_SQL).fetchall()}
        for name, val in recorded.items():
            schema, seq = name.split(".", 1)
            if val is not None:
                conn.execute(f"SELECT setval('{q(schema)}.{q(seq)}', %s, %s)", val)
            elif name in owned:
                tn, t, a = owned[name]
                conn.execute(f"SELECT setval('{q(schema)}.{q(seq)}', coalesce(max({q(a)}), 1), max({q(a)}) IS NOT NULL) "
                             f"FROM {q(tn)}.{q(t)}")


# ── one tree ────────────────────────────────────────────────────────────

def pack_path(src: Source, tm: dict, pack: dict, passphrase: str) -> str:
    """A spool-less object, local: from the bucket as any object; from the local source, which keeps no copy of it,
    made again from the store into the work folder (the same bytes the copy sends again, checked by their sha256)."""
    if src.kind != "local":
        return src.fetch(pack["stamp"], pack["object"])
    path = os.path.join(src.work, "objects", pack["stamp"], pack["object"])
    if not os.path.exists(path):
        meta = C.seal_pack(path + ".part", tm["root"], pack["files"], passphrase)
        if (meta["sha256"], meta["plain_bytes"]) != (pack["sha256"], pack["plain_bytes"]):
            os.remove(path + ".part")
            raise RuntimeError(f"object {pack['stamp']}/{pack['object']} made again differs from the one sent")
        os.replace(path + ".part", path)
    return path


def restore_packs(tree: str, tm: dict, src: Source, passphrase: str, root: str, log=print,
                  sample_bytes=None) -> dict:
    """A spool-less tree: each object of the sample (or every object) opened, every file it holds written under
    `<root>/trees/<tree>/<aa>/<sha256>` and checked: its bytes hash to its name and have the recorded size; a file the
    manifest names in the object and the object lacks is bad."""
    t = time.monotonic()
    dest = os.path.join(root, "trees", tree)
    chosen = C.pack_sample(tm, sample_bytes)
    want, got, bad = {}, {}, []
    for pack in chosen:
        rels = {f"{sha[:2]}/{sha}": size for sha, size in pack["files"]}
        want.update(rels)
        gpg, zstd = C.opened(pack_path(src, tm, pack, passphrase), passphrase)
        with tarfile.open(fileobj=zstd.stdout, mode="r|") as tar:
            for m in tar:
                if m.name not in rels or not m.isfile():
                    continue
                out = os.path.join(dest, m.name)
                if not os.path.realpath(out).startswith(os.path.realpath(dest) + os.sep):
                    bad.append(m.name)
                    continue
                os.makedirs(os.path.dirname(out), exist_ok=True)
                h, n = hashlib.sha256(), 0
                with tar.extractfile(m) as f, open(out, "wb") as o:
                    for chunk in iter(lambda: f.read(C.CHUNK), b""):
                        h.update(chunk)
                        n += len(chunk)
                        o.write(chunk)
                got[m.name] = (h.hexdigest(), n)
        zstd.wait()
        gpg.wait()
    for rel, size in want.items():
        if got.get(rel) != (os.path.basename(rel), size):
            bad.append(rel)
    total = len(tm.get("packs") or {})
    rec = {"files": len(want), "equal": len(want) - len(set(bad) & set(want)), "bad": len(set(bad)),
           "objects": len(chosen), "objects_held": total, "sampled": len(chosen) < total,
           "bytes": sum(p["plain_bytes"] for p in chosen), "seconds": round(time.monotonic() - t, 1)}
    log(f"  tree {tree}: {rec['objects']:,} of {total:,} objects, {rec['files']:,} files, {rec['equal']:,} equal, "
        f"{rec['seconds']} s")
    return rec


def restore_tree(tree: str, tm: dict, src: Source, passphrase: str, root: str, log=print, sample_bytes=None) -> dict:
    if "packs" in tm:
        return restore_packs(tree, tm, src, passphrase, root, log, sample_bytes)
    t = time.monotonic()
    dest = os.path.join(root, "trees", tree)
    want = tm["files"]
    by_stamp = {}
    for rel, (_size, _mtime, _sha, stamp) in want.items():
        by_stamp.setdefault(stamp, set()).add(rel)
    got, bad = {}, []
    for stamp, rels in sorted(by_stamp.items()):
        name = C.object_name(f"tree:{tree}") + ".tar.zst.gpg"
        gpg, zstd = C.opened(src.fetch(stamp, name), passphrase)
        with tarfile.open(fileobj=zstd.stdout, mode="r|") as tar:
            for m in tar:
                if m.name not in rels or not m.isfile():
                    continue
                out = os.path.join(dest, m.name)
                if not os.path.realpath(out).startswith(os.path.realpath(dest) + os.sep):
                    bad.append(m.name)
                    continue
                os.makedirs(os.path.dirname(out), exist_ok=True)
                h = hashlib.sha256()
                with tar.extractfile(m) as f, open(out, "wb") as o:
                    for chunk in iter(lambda: f.read(C.CHUNK), b""):
                        h.update(chunk)
                        o.write(chunk)
                got[m.name] = h.hexdigest()
        zstd.wait()
        gpg.wait()
    for rel, (_size, _mtime, sha, _stamp) in want.items():
        if got.get(rel) != (sha or os.path.basename(rel)):
            bad.append(rel)
    rec = {"files": len(want), "equal": len(want) - len(set(bad)), "bad": len(set(bad)),
           "seconds": round(time.monotonic() - t, 1)}
    log(f"  tree {tree}: {rec['files']:,} files, {rec['equal']:,} equal, {rec['seconds']} s")
    return rec


# ── the rehearsal ───────────────────────────────────────────────────────

def rehearse(source: str = "bucket", databases=None, trees=None, keep: bool = False, root: str = None,
             jobs: int = JOBS, stamp: str = None, spool: str = None, log=print, live=live_locale,
             run=subprocess.run, whole: bool = False) -> dict:
    root = root or ROOT
    sample = None if whole else PACK_SAMPLE_BYTES
    started = time.monotonic()
    work = os.path.join(root, "work")
    os.makedirs(work, exist_ok=True)
    src = Source.bucket_source(work) if source == "bucket" else Source("local", work, spool=spool)
    passphrase = read_env(ENV_FILE)["OFFSITE_PASSPHRASE"]
    stamp = stamp or src.newest_stamp()
    man = read_manifest(src, stamp, passphrase)
    src.prefetch(objects_needed(man, databases, trees, sample))
    log(f"restore rehearsal from the {source}: copy {stamp} ({man['kind']})")
    rec = {"stamp": stamp, "kind": man["kind"], "source": source,
           "started": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "databases": {}, "trees": {}}
    wanted = list(man["databases"]) if databases is None else databases
    failed = False
    try:
        locales = database_locales(man, wanted, live)    # a live read that fails is recorded like any failure
        rec["server_locale"] = locales[wanted[0]] if wanted else SERVER_LOCALE
        t = time.monotonic()
        clear_scratch(root, run=run, log=log)
        start_server(root, rec["server_locale"], run=run)
        rec["server_s"] = round(time.monotonic() - t, 1)
        for database in wanted:
            loc = locales[database]
            log(f"  {database}: {loc['collate']} ({loc['provider']}), from the {loc['from']}")
            rec["databases"][database] = restore_database(database, man, src, passphrase, root, jobs, loc, log)
        for tree in (list(man["trees"]) if trees is None else trees):
            rec["trees"][tree] = restore_tree(tree, man["trees"][tree], src, passphrase, root, log, sample)
    except Exception as exc:
        failed = True
        rec["why"] = f"{type(exc).__name__}: {exc}"[:500]
        raise
    finally:
        rec["seconds"] = round(time.monotonic() - started, 1)
        rec["fetched_bytes"], rec["fetch_s"] = src.fetched_bytes, round(src.fetch_s, 1)
        dbs, trs = rec["databases"].values(), rec["trees"].values()
        rec["equal"] = not failed and (bool(dbs) or bool(trs)) and all(
            d["equal"] == d["tables"] for d in dbs) and all(t["bad"] == 0 for t in trs)
        rec["finished"] = dt.datetime.now().astimezone().isoformat(timespec="seconds")
        C.write_json(RECORD, rec)
        if not keep and not failed:     # a failed rehearsal keeps its server, log and downloads for the next look
            stop_server(run=run)
            for sub in ("pgdata", "trees", "work", "sock"):
                path = os.path.join(root, sub)
                if os.path.realpath(path).startswith(os.path.realpath(root) + os.sep):
                    shutil.rmtree(path, ignore_errors=True)
    log(f"restore {'EQUAL' if rec['equal'] else 'NOT EQUAL'} in {rec['seconds']:,} s")
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="support.offsite restore")
    ap.add_argument("--source", choices=("bucket", "local"), default="bucket")
    ap.add_argument("--databases", nargs="*")
    ap.add_argument("--trees", nargs="*")
    ap.add_argument("--stamp")
    ap.add_argument("--jobs", type=int, default=JOBS)
    ap.add_argument("--spool", help="the local copy to restore from (default the copy's own)")
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--whole", action="store_true", help="every object of a spool-less tree, not a sample")
    a = ap.parse_args(argv)
    rec = rehearse(a.source, a.databases, a.trees, a.keep, jobs=a.jobs, stamp=a.stamp, spool=a.spool, whole=a.whole)
    return 0 if rec["equal"] else 1


if __name__ == "__main__":
    sys.exit(main())
