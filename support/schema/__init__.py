"""Each lane's standing tables and views, set up by the release (Arthur, 10 December 2026: "build it";
docs/research/release-applies-standing-schema-plan-2026-12-10.md).

Standing means never rebuilt: queues, ledgers, request tables, and the published functions and views over them. A lane
keeps them in one file, `<lane>/standing.sql`; its rebuilt tables stay with its load. The release applies the commit's
files before it moves the code, so the code never runs without its tables.

The guards, each for a risk Arthur weighed:

- a file holds only CREATE TABLE / INDEX / SCHEMA IF NOT EXISTS, ALTER TABLE … ADD COLUMN IF NOT EXISTS, CREATE OR
  REPLACE FUNCTION / VIEW, GRANT and REVOKE (`lint`): nothing that drops, deletes or changes a row
- every published view is granted to the read login and every published function to someone (`lint`)
- one object is made in one file only, and never in another .sql of the repository (`clashes`)
- a view in a file reads only the file's own tables or another published view (`lint`): a lane's load drops its rebuilt
  tables with CASCADE, which would take such a view with it
- applied only on the primary; the standby takes it by replication (`apply`)
- each file in one transaction, lock_timeout 5 s, statement_timeout 60 s; a lock not got is tried three times 30 s
  apart, then the release stops naming the session that holds it (`apply`)
- an unchanged file is not applied again: the ledger holds each file's sha256 (`apply`)
- after a file, each of its tables is held to the columns the file names: a table that exists without one fails
  (CREATE TABLE IF NOT EXISTS would otherwise pass in silence)
- until the ledger exists (Arthur's first `python -m support.schema apply`), a release sets nothing up and says so

    python -m support.schema check      every file in the working copy, linted and cross-checked
    python -m support.schema apply      the working copy's files, now (the first time is Arthur's)
"""
from __future__ import annotations

import hashlib
import os
import re
import subprocess
import time

FILE = "standing.sql"
LEDGER = "schema_release.applied"
LOCK_TIMEOUT = "5s"
STATEMENT_TIMEOUT = "60s"
TRIES, WAIT_S = 3, 30
READ_LOGIN, PRODUCT_LOGIN = "qv4_read", "qv4_product"
REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_IDENT = r'[a-z_][a-z0-9_]*\.[a-z_][a-z0-9_]*'
ALLOWED = (
    re.compile(r"^CREATE\s+SCHEMA\s+IF\s+NOT\s+EXISTS\s+[a-z_][a-z0-9_]*$", re.I),
    re.compile(rf"^CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+{_IDENT}\s*\(", re.I | re.S),
    re.compile(rf"^CREATE\s+(UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS\s+[a-z_][a-z0-9_]*\s+ON\s+{_IDENT}\b", re.I | re.S),
    re.compile(rf"^CREATE\s+OR\s+REPLACE\s+FUNCTION\s+{_IDENT}\s*\(", re.I | re.S),
    re.compile(rf"^CREATE\s+OR\s+REPLACE\s+VIEW\s+{_IDENT}\s+AS\s", re.I | re.S),
    re.compile(r"^(GRANT|REVOKE)\s", re.I),
)
_ADD_COLUMN = re.compile(rf"^ALTER\s+TABLE\s+{_IDENT}\s+(ADD\s+COLUMN\s+IF\s+NOT\s+EXISTS\s+[^,]+)(,\s*ADD\s+COLUMN\s+IF\s+NOT\s+EXISTS\s+[^,]+)*$",
                         re.I | re.S)
_MADE = re.compile(rf"^CREATE\s+(?:OR\s+REPLACE\s+)?(TABLE|VIEW|FUNCTION)\s+(?:IF\s+NOT\s+EXISTS\s+)?({_IDENT})", re.I)
_ANY_MADE = re.compile(rf"CREATE\s+(?:OR\s+REPLACE\s+)?(?:UNLOGGED\s+)?(?:TABLE|VIEW|FUNCTION)\s+(?:IF\s+NOT\s+EXISTS\s+)?({_IDENT})",
                       re.I)
_READS = re.compile(rf"\b(?:FROM|JOIN)\s+({_IDENT})", re.I)
_CONSTRAINT = ("primary", "check", "unique", "foreign", "constraint", "exclude")


class Refused(Exception):
    """A file not applied; the message says which statement and why."""


# ── reading a file ───────────────────────────────────────────────────────────

def statements(text: str) -> list:
    """The file's statements, comments off, split on `;` outside quotes and $$ bodies."""
    out, cur, i, n = [], [], 0, len(text)
    while i < n:
        c = text[i]
        if text.startswith("--", i):
            j = text.find("\n", i)
            i = n if j < 0 else j
            continue
        if text.startswith("$$", i):
            j = text.find("$$", i + 2)
            j = n if j < 0 else j + 2
            cur.append(text[i:j])
            i = j
            continue
        if c == "'":
            j = i + 1
            while j < n and not (text[j] == "'" and not text.startswith("''", j)):
                j += 2 if text.startswith("''", j) else 1
            cur.append(text[i:j + 1])
            i = j + 1
            continue
        if c == ";":
            s = "".join(cur).strip()
            if s:
                out.append(s)
            cur = []
        else:
            cur.append(c)
        i += 1
    s = "".join(cur).strip()
    if s:
        out.append(s)
    return out


def _outside_bodies(s: str) -> str:
    return re.sub(r"\$\$.*?\$\$", "$$ $$", s, flags=re.S)


def made(text: str) -> dict:
    """{name: kind} of the tables, views and functions the file makes."""
    out = {}
    for s in statements(text):
        m = _MADE.match(s)
        if m:
            out[m.group(2).lower()] = m.group(1).lower()
    return out


def columns(create_table: str) -> list:
    """The column names a CREATE TABLE names, constraints left out."""
    body = create_table[create_table.index("(") + 1:create_table.rindex(")")]
    depth, part, parts = 0, [], []
    for c in body:
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
        if c == "," and depth == 0:
            parts.append("".join(part))
            part = []
        else:
            part.append(c)
    parts.append("".join(part))
    out = []
    for p in parts:
        w = p.strip().split()
        if w and w[0].lower() not in _CONSTRAINT:
            out.append(w[0].strip('"').lower())
    return out


def expected_columns(text: str) -> dict:
    """{table: [column]} the file names: its CREATE TABLEs and the columns its ALTERs add."""
    out = {}
    for s in statements(text):
        m = _MADE.match(s)
        if m and m.group(1).lower() == "table":
            out[m.group(2).lower()] = columns(s)
        a = re.match(rf"^ALTER\s+TABLE\s+({_IDENT})\s", s, re.I)
        if a:
            out.setdefault(a.group(1).lower(), []).extend(
                c.lower() for c in re.findall(r"ADD\s+COLUMN\s+IF\s+NOT\s+EXISTS\s+([a-z_][a-z0-9_]*)", s, re.I))
    return out


def lint(path: str, text: str) -> list:
    """What is wrong with a file; [] when nothing."""
    out = []
    try:
        stmts = statements(text)
    except Exception as exc:                    # noqa: BLE001
        return [f"{path}: does not split into statements: {exc}"]
    things = made(text)
    tables = {k for k, v in things.items() if v == "table"}
    granted = " ".join(s for s in stmts if re.match(r"^GRANT\s", s, re.I)).lower()
    for s in stmts:
        head = " ".join(_outside_bodies(s).split())
        if not (any(p.match(head) for p in ALLOWED) or _ADD_COLUMN.match(head)):
            out.append(f"{path}: a statement a standing file may not hold: {head[:80]!r}")
            continue
        m = _MADE.match(head)
        if not m:
            continue
        kind, name = m.group(1).lower(), m.group(2).lower()
        if kind == "view":
            for r in _READS.findall(head):
                r = r.lower()
                if r not in tables and not r.startswith("pub."):
                    out.append(f"{path}: the view {name} reads {r}, which is not one of this file's tables: a lane's "
                               "load may drop it and take the view with it")
            if name.startswith("pub.") and not re.search(rf"grant\s+select\s+on\s+{re.escape(name)}\s+to\s+[^;]*{READ_LOGIN}",
                                                        granted):
                out.append(f"{path}: the published view {name} is not granted to {READ_LOGIN}")
        if kind == "function" and name.startswith("pub.") and not re.search(
                rf"grant\s+execute\s+on\s+function\s+{re.escape(name)}\s*\(", granted):
            out.append(f"{path}: the published function {name} is granted to no one")
    return out


# ── the files ────────────────────────────────────────────────────────────────

def files_here(repo: str = REPO) -> dict:
    """{path: text} of every standing file in a working copy."""
    out = {}
    for root, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("__pycache__", "node_modules")]
        if FILE in names:
            p = os.path.join(root, FILE)
            with open(p, encoding="utf-8") as f:
                out[os.path.relpath(p, repo)] = f.read()
    return dict(sorted(out.items()))


def files_at(copy: str, sha: str) -> dict:
    """{path: text} of every standing file in a commit, read from git without checking it out."""
    names = subprocess.run(["git", "-C", copy, "ls-tree", "-r", "--name-only", sha], capture_output=True, text=True,
                           check=True).stdout.splitlines()
    out = {}
    for n in names:
        if n == FILE or n.endswith("/" + FILE):
            out[n] = subprocess.run(["git", "-C", copy, "show", f"{sha}:{n}"], capture_output=True, text=True,
                                    check=True).stdout
    return dict(sorted(out.items()))


def other_sql(repo: str = REPO) -> dict:
    """{path: text} of every other .sql of a working copy."""
    out = {}
    for root, dirs, names in os.walk(repo):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("__pycache__", "node_modules")]
        for n in names:
            if n.endswith(".sql") and n != FILE:
                p = os.path.join(root, n)
                with open(p, encoding="utf-8", errors="replace") as f:
                    out[os.path.relpath(p, repo)] = f.read()
    return out


def clashes(files: dict, others: dict) -> list:
    """An object made in two standing files, or in a standing file and another .sql."""
    out, seen = [], {}
    for path, text in files.items():
        for name in made(text):
            if name in seen:
                out.append(f"{name} is made in {seen[name]} and in {path}")
            seen[name] = path
    for path, text in others.items():
        for name in {n.lower() for n in _ANY_MADE.findall(text)}:
            if name in seen:
                out.append(f"{name} is made in {seen[name]} and also in {path}")
    return out


def check(repo: str = REPO) -> list:
    files = files_here(repo)
    out = []
    for p, t in files.items():
        out += lint(p, t)
    return out + clashes(files, other_sql(repo))


# ── applying ─────────────────────────────────────────────────────────────────

def ledger_exists(conn) -> bool:
    return conn.execute(f"SELECT to_regclass('{LEDGER}') IS NOT NULL").fetchone()[0]


def make_ledger(conn) -> None:
    conn.execute(f"CREATE SCHEMA IF NOT EXISTS {LEDGER.split('.')[0]}")
    conn.execute(f"""CREATE TABLE IF NOT EXISTS {LEDGER} (
        path text NOT NULL, sha256 text NOT NULL, commit text, applied_at timestamptz NOT NULL DEFAULT now(),
        PRIMARY KEY (path, sha256))""")
    conn.commit()


def blockers(conn, tables: list) -> list:
    """The sessions holding a lock on any of the tables: (pid, application, how long, query)."""
    return conn.execute(
        "SELECT a.pid, coalesce(nullif(a.application_name, ''), a.usename), "
        "date_trunc('second', now() - coalesce(a.xact_start, a.query_start)), left(a.query, 120) "
        "FROM pg_locks l JOIN pg_stat_activity a ON a.pid = l.pid "
        "WHERE l.relation = ANY(SELECT to_regclass(t)::oid FROM unnest(%s::text[]) t WHERE to_regclass(t) IS NOT NULL) "
        "AND a.pid <> pg_backend_pid() GROUP BY 1, 2, 3, 4 ORDER BY 3 DESC", (tables,)).fetchall()


def missing_columns(conn, text: str) -> list:
    out = []
    for table, cols in expected_columns(text).items():
        have = {r[0] for r in conn.execute(
            "SELECT attname FROM pg_attribute WHERE attrelid = to_regclass(%s) AND attnum > 0 AND NOT attisdropped",
            (table,)).fetchall()}
        if not have:
            out.append(f"{table} is not there")
            continue
        gone = [c for c in cols if c not in have]
        if gone:
            out.append(f"{table} has no column {', '.join(gone)}: it was made before with other columns; a standing "
                       "file only adds, so add the column with ALTER TABLE … ADD COLUMN IF NOT EXISTS")
    return out


def apply(conn, files: dict, commit: str = "", *, first: bool = False, sleep=time.sleep, log=print) -> dict:
    """Apply each changed file in its own transaction. {'action': 'standby' | 'not set up' | 'applied', 'applied': [..],
    'unchanged': n}. Raises Refused, naming the statement or the lock holder, when a file cannot be applied."""
    import psycopg
    if conn.execute("SELECT pg_is_in_recovery()").fetchone()[0]:
        return {"action": "standby", "applied": [], "unchanged": 0}
    if not ledger_exists(conn):
        if not first:
            return {"action": "not set up", "applied": [], "unchanged": 0}
        make_ledger(conn)
    bad = [p for path, t in files.items() for p in lint(path, t)]
    if bad:
        raise Refused("; ".join(bad))
    done = {(r[0], r[1]) for r in conn.execute(f"SELECT path, sha256 FROM {LEDGER}").fetchall()}
    conn.commit()
    applied, unchanged = [], 0
    for path, text in files.items():
        sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
        if (path, sha) in done:
            unchanged += 1
            continue
        tables = list(expected_columns(text)) + [n for n, k in made(text).items() if k == "view"]
        for attempt in range(1, TRIES + 1):
            try:
                with conn.transaction():
                    conn.execute(f"SET LOCAL lock_timeout = '{LOCK_TIMEOUT}'")
                    conn.execute(f"SET LOCAL statement_timeout = '{STATEMENT_TIMEOUT}'")
                    for s in statements(text):
                        try:
                            conn.execute(s)
                        except psycopg.errors.LockNotAvailable:
                            raise
                        except psycopg.Error as exc:
                            raise Refused(f"{path}: {' '.join(s.split())[:100]!r} failed: "
                                          f"{str(exc).strip().splitlines()[0][:200]}") from None
                    gone = missing_columns(conn, text)
                    if gone:
                        raise Refused(f"{path}: " + "; ".join(gone))
                    conn.execute(f"INSERT INTO {LEDGER} (path, sha256, commit) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
                                 (path, sha, commit or None))
                break
            except psycopg.errors.LockNotAvailable:
                held = blockers(conn, tables)
                who = "; ".join(f"pid {p} ({a}) for {d}: {q!r}" for p, a, d, q in held[:3]) or "a session now gone"
                if attempt == TRIES:
                    raise Refused(f"{path}: a lock was not got in {TRIES} tries {WAIT_S} s apart; held by {who}. "
                                  "Try again after it ends") from None
                log(f"schema: {path}: a lock is held by {who}; trying again in {WAIT_S} s")
                sleep(WAIT_S)
        applied.append(path)
        log(f"schema: {path} applied")
    return {"action": "applied", "applied": applied, "unchanged": unchanged}


def apply_commit(copy: str, sha: str, log=print) -> dict:
    """The release's step: the commit's files checked (no database), then applied on the primary before the copy moves
    where the session may use the owner login. The live owner login is refused to a session without the worker's or the
    integrator's mark (support.db.LiveRefused): the setup is then left to the job qv4-schema-apply, which applies the
    release copy's files within 15 minutes, and code that reads a new table waits for it (to_regclass)."""
    from support import db
    files = files_at(copy, sha)
    if not files:
        return {"action": "none", "applied": [], "unchanged": 0}
    bad = [p for path, t in files.items() for p in lint(path, t)]
    if bad:
        raise Refused("; ".join(bad))
    try:
        conn = db.connect(db.OWNER_KEY, "querynz_v4")
    except db.LiveRefused:
        return {"action": "left to qv4-schema-apply", "applied": [], "unchanged": 0}
    with conn:
        return apply(conn, files, sha, log=log)


def job(log=print) -> int:
    """qv4-schema-apply: the release copy's files, applied where changed (nothing until Arthur's first apply)."""
    from support import db, jobrun
    started = jobrun.now()
    try:
        with db.connect(db.OWNER_KEY, "querynz_v4") as conn:
            out = apply(conn, files_here(), log=log)
    except Refused as exc:
        jobrun.record("qv4-schema-apply", False, f"not applied: {exc}"[:2000], started, {})
        log(f"schema: not applied: {exc}")
        return 1
    detail = f"{out['action']}; applied {', '.join(out['applied']) or 'nothing'}; {out['unchanged']} unchanged"
    jobrun.record("qv4-schema-apply", True, detail, started, {"applied": len(out["applied"])})
    log(f"schema: {detail}")
    return 0
