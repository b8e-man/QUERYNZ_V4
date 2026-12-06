"""qv4-council-meetings-pull: the provider's council-meetings taken whole onto the second disks (track M4; Arthur,
6 December 2026: "let's start gathering the council data to the new drives in parallel to all this; we dont need to
start reading the council records yet").

Every record and every file it points at (minutes, agendas, every attachment) lands through the ordinary pull
(support.mcpsource, by after_seq, resumable), into the corpus's own document root (support.docstore.landing
CORPUS_ROOTS: `/home/user/qv4-docs-councils`, the link each box holds to its own second disk), so the box the job runs
on writes to its own disk and never across NFS. It takes its own lock, so it runs beside qv4-mcp-pull, which passes
the corpus by (mcpsource.OWN_JOB). Paced (PAUSE_S between requests), inside a budget, stopping cleanly and red when
the root has less than FLOOR_GB free or is not there. Then the catalogue (catalogue.py): the prepared fields of every
new record, from its metadata alone. Nothing is read and no reader or load is queued; qv4-council-store-sync follows.

    python -m registers.council_minutes.gather                  the job (live)
    python -m registers.council_minutes.gather --create-only    the lane's capture tables made (provider_documents)
    python -m registers.council_minutes.gather --database querynz_v4_sample --schema scratch_x --runs PATH
"""
import argparse
import sys

from registers.council_minutes import capture, catalogue

JOB = "qv4-council-meetings-pull"
CORPUS = catalogue.CORPUS
FLOOR_GB = 300            # Arthur's floor for the second disks (6 December 2026)
PAUSE_S = 2.0             # between requests: one at a time, twice the main pull's pause
BUDGET_S = 30600          # 8.5 hours a night (22:00 to 06:30 NZDT, off-peak); the backfill takes many nights


def pull_args(a) -> list:
    out = ["--database", a.database, "--schema", a.pull_schema, "--corpus", CORPUS, "--lock", CORPUS, "--job", JOB,
           "--floor-gb", str(a.floor_gb), "--pause-s", str(a.pause_s), "--budget-s", str(a.budget_s), "--no-freshness"]
    return out + (["--runs", a.runs] if a.runs else [])


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m registers.council_minutes.gather")
    ap.add_argument("--database", default="querynz_v4")
    ap.add_argument("--schema", default=capture.SCHEMA, help="the lane's schema for the catalogue")
    ap.add_argument("--pull-schema", default="mcpsource")
    ap.add_argument("--floor-gb", type=float, default=FLOOR_GB)
    ap.add_argument("--pause-s", type=float, default=PAUSE_S)
    ap.add_argument("--budget-s", type=float, default=BUDGET_S)
    ap.add_argument("--runs")
    ap.add_argument("--create-only", action="store_true", help="make the lane's capture tables and stop")
    ap.add_argument("--no-pull", action="store_true", help="the catalogue only")
    a = ap.parse_args(argv)
    from support import db
    if a.create_only:
        with db.connect(db.OWNER_KEY, a.database, autocommit=True) as conn:
            capture.Tables(conn, a.schema).create()
        print(f"council_minutes: capture tables made in {a.database}.{a.schema} (provider_documents among them)")
        return 0
    rc = 0
    if not a.no_pull:
        from support.mcpsource.__main__ import main as pull
        rc = pull(pull_args(a))
    with db.connect(db.OWNER_KEY, a.database, autocommit=True) as conn:
        conn.execute("SET statement_timeout = '600s'")
        conn.execute("SET synchronous_commit = off")
        capture.Tables(conn, a.schema).create()
        catalogue.catalogue(conn, a.schema, log=lambda s: print(s, flush=True), pull_schema=a.pull_schema)
    return rc


if __name__ == "__main__":
    sys.exit(main())
