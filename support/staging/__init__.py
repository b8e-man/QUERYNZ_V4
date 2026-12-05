"""The full tier's loading step (plan 1b.7; core: "Two tiers of checks").

At a merge the gate loads only the modules the branch touches into a
staging schema of the real database and, on a pass, moves those tables
into place, so nothing is loaded twice. The convention a module follows
to take part: a `load.py` beside its code with

    def load(conn, schema: str) -> int        # build the module's tables under `schema`
    def publish(conn, staging: str) -> None   # move them into the module's own schema (one transaction)

`touched_modules(repo, branch)` is the set of module folders the branch
changed against main that carry a `load.py`. `run(repo, branch, connect)`
loads each into `staging_<branch slug>_<module>` and publishes on success;
a load expected to take more than ten minutes is a scheduler job (step 2)
and before 7 November stays inside the bulk-loading limit. With no module
carrying a `load.py` yet, the step is a no-op that says so.

    python -m support.staging <branch> [--database querynz_v4]
"""
import importlib.util
import os
import re
import subprocess
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
ROOTS = ("keys", "support", "registers", "links", "products", "checks")


def module_of(path: str):
    parts = path.split("/")
    if parts[0] not in ROOTS:
        return None
    if parts[0] in ("keys", "links"):
        return parts[0]
    return "/".join(parts[:2]) if len(parts) > 2 else None


def touched_modules(repo: str, branch: str, base: str = "main") -> list:
    p = subprocess.run(["git", "diff", "--name-only", f"{base}...{branch}"], cwd=repo, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(p.stderr.strip())
    mods = set()
    for line in p.stdout.splitlines():
        m = module_of(line.strip())
        if m and os.path.isfile(os.path.join(repo, m, "load.py")):
            mods.add(m)
    return sorted(mods)


def loader(repo: str, module: str):
    path = os.path.join(repo, module, "load.py")
    spec = importlib.util.spec_from_file_location(f"load_{module.replace('/', '_')}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for fn in ("load", "publish"):
        if not hasattr(mod, fn):
            raise AttributeError(f"{module}/load.py has no {fn}()")
    return mod


PRIVATE_SUFFIX = "_private"   # a lane's private schema is `<schema>_private` (support/db)
SCHEMA_MAX = 63 - len(PRIVATE_SUFFIX)   # Postgres cuts an identifier at 63 bytes silently


def staging_schema(branch: str, module: str) -> str:
    """`staging_<branch>_<module>`, cut so that `<schema>_private` still fits
    Postgres's 63-byte identifier: at 63 the private schema was cut back to
    the public one's name and a lane's two `entries` tables collided
    (integrate/diaries-parliament, 27 October 2026)."""
    slug = re.sub(r"[^a-z0-9]+", "_", (branch + "_" + module).lower()).strip("_")
    return ("staging_" + slug)[:SCHEMA_MAX].rstrip("_")


#: a schema whose name starts so is a lane's staging build: made again by its next load (Arthur, 25 November 2026:
#: the off-site copy leaves `staging_*` out as build output), so its tables are UNLOGGED (workplan R2, 6 December 2026)
STAGING_PREFIX = "staging_"


def is_staging(schema: str) -> bool:
    return bool(schema) and schema.startswith(STAGING_PREFIX)


def unlog(conn, schema: str) -> list:
    """Every logged table of a staging schema and of its `_private` twin made UNLOGGED; returns the names changed.

    A staging table is written once by its load and read once by its check and its publish, in the same run; logged,
    each load wrote its whole build to the change log (WAL) the standby replays, then the publish wrote it again into the
    lane's own tables (6 December 2026: about 207-242 GB of WAL a day against a budget of 64; staging_courts_load 4.7 GB,
    staging_parliament_load 4.2 GB rewritten whole at every load). Unlogged, the build writes no WAL; a crash or a
    takeover leaves it empty, and the next load makes it again.

    Called by a lane's `create_tables` right after its tables are made, so each table is altered while it is empty
    (the rewrite is of nothing). A schema not named `staging_*` is never touched: the lane's own schema, which the
    publish fills by INSERT ... SELECT from the staged tables, stays logged, so a takeover keeps the published
    reading. A publish that moves a staged table into place (ALTER ... SET SCHEMA, ALTER SCHEMA ... RENAME) must not
    call this: the moved table would be published unlogged (papers_past and linz, which do, are left out).

    A table another logged table references by a foreign key cannot go unlogged before the referencing one, so the
    referencing tables go first."""
    if not is_staging(schema):
        return []
    schemas = [schema, schema + PRIVATE_SUFFIX]
    rows = conn.execute(
        "SELECT c.oid, quote_ident(n.nspname) || '.' || quote_ident(c.relname) FROM pg_class c "
        "JOIN pg_namespace n ON n.oid = c.relnamespace "
        "WHERE n.nspname = ANY(%s) AND c.relkind = 'r' AND c.relpersistence = 'p' ORDER BY 2", (schemas,)).fetchall()
    pending = {oid: name for oid, name in rows}
    if not pending:
        return []
    # (referencing, referenced) among the logged tables, a table referring to itself left out
    refs = conn.execute(
        "SELECT k.conrelid, k.confrelid FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid "
        "WHERE k.contype = 'f' AND k.confrelid = ANY(%s) AND k.conrelid <> k.confrelid AND c.relpersistence = 'p'",
        (list(pending),)).fetchall()
    outside = sorted({pending[b] for a, b in refs if a not in pending})
    if outside:
        raise RuntimeError(f"staging tables referenced by a logged table outside {schema}: {', '.join(outside)}")
    done = []
    while pending:
        free = [oid for oid in pending if not any(b == oid and a in pending for a, b in refs)]
        if not free:
            raise RuntimeError(f"a cycle of foreign keys among {', '.join(sorted(pending.values()))}")
        for oid in sorted(free, key=lambda o: pending[o]):
            conn.execute(f"ALTER TABLE {pending[oid]} SET UNLOGGED")
            done.append(pending.pop(oid))
    return done


def run(repo: str, branch: str, connect, log=print) -> dict:
    """module → rows loaded; publishes each on success. A failure stops the
    run before anything is published."""
    mods = touched_modules(repo, branch)
    if not mods:
        log("staging: no touched module carries a load.py; nothing to load")
        return {}
    out = {}
    with connect() as conn:
        for m in mods:
            schema = staging_schema(branch, m)
            t0 = time.monotonic()
            conn.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
            conn.commit()
            mod = loader(repo, m)
            n = mod.load(conn, schema)
            conn.commit()
            out[m] = n
            log(f"staging: {m}: {n} row(s) into {schema} in {time.monotonic() - t0:.0f} s")
        for m in mods:
            mod = loader(repo, m)
            mod.publish(conn, staging_schema(branch, m))
            conn.commit()
            log(f"staging: {m}: published")
    return out


def main(argv=None) -> int:
    argv = argv if argv is not None else sys.argv[1:]
    if not argv:
        print("usage: python -m support.staging <branch> [--database querynz_v4]")
        return 2
    branch = argv[0]
    database = argv[argv.index("--database") + 1] if "--database" in argv else "querynz_v4"
    from support import db
    run(REPO, branch, lambda: db.connect(db.OWNER_KEY, database))
    return 0


if __name__ == "__main__":
    sys.exit(main())
