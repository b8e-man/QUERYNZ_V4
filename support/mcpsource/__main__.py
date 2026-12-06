"""python -m support.mcpsource: the pull, as the job `qv4-mcp-pull` runs it (ruling 96).

    python -m support.mcpsource                         every corpus, live (the job)
    python -m support.mcpsource --database querynz_v4_sample --schema scratch_mcp_1_pull --runs PATH
                                                        a session's proof: the sample database, its own run file
    python -m support.mcpsource --corpus beehive        one corpus
    python -m support.mcpsource --retry-caught          each catch line asked for again
    python -m support.mcpsource --rewalk                every corpus walked again to its cursor (changes in place)
    python -m support.mcpsource --no-files              the records and change feeds only; no file fetched
    python -m support.mcpsource --adopt SCHEMA          the integrator, once: a session's pull carried live
                                                        (resumable: a rerun after a kill finishes the rest)

With QV4_MOVED set (the worker sets it for a job with `then_needs`), the
corpora the pull moved are written there as {"moved": [...]}: a lane's load
is queued only when one it reads moved (support/scheduler/jobs.toml).

Each reading of `corpora` is kept, a row per corpus, with the `pipeline`
lane that fills it (mcpsource.freshness, ruling 159: freshness.py).

The files a record points at (ruling 126) are fetched after the records of
every corpus, in what is left of --budget-s. Prints counts only, never a
record (hard limit 11). Exit 1 when the run is red: a corpus failed, a
record or a file was caught, or a field is new to us; for --adopt, a count
of the source and the live record that differs.
"""
import argparse
import os
import sys
import time

from support import mcpsource as M
from support.mcpsource import freshness as F
from support.mcpsource.client import TIMEOUT_S


def log(line: str) -> None:
    print(line, flush=True)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="support.mcpsource")
    ap.add_argument("--database", default="querynz_v4")
    ap.add_argument("--schema", default=M.SCHEMA)
    ap.add_argument("--corpus", action="append", help="only this corpus (repeatable)")
    ap.add_argument("--budget-s", type=float, default=None, help="stop taking pages after this long")
    ap.add_argument("--pause-s", type=float, default=M.PAUSE_S)
    ap.add_argument("--timeout-s", type=float, default=TIMEOUT_S)
    ap.add_argument("--runs", help="the run-record file (default: the live record, for the live database only)")
    ap.add_argument("--retry-caught", action="store_true")
    ap.add_argument("--rewalk", action="store_true", help="walk each corpus again from 0 to its cursor (weekly): "
                    "lands records the MCP changed in place; the cursor does not move")
    ap.add_argument("--adopt", metavar="SAMPLE_SCHEMA")
    ap.add_argument("--store", default="docs", help="the adopt's store schema on --database (a scratch one for a proof)")
    ap.add_argument("--batch", type=int, default=M.ADOPT_BATCH, help="the adopt's documents per batch")
    ap.add_argument("--no-changes", action="store_true", help="the cursor only; skip the change feed")
    ap.add_argument("--no-files", action="store_true", help="skip the download step (the files records point at)")
    ap.add_argument("--job", default=M.JOB, help="the job name the run is recorded under (a corpus with a job of its own)")
    ap.add_argument("--lock", default=None, help="take this lock name beside the schema's, not the main pull's: a "
                    "corpus with a job of its own (OWN_JOB) runs beside the main pull")
    ap.add_argument("--floor-gb", type=float, default=None, help="stop cleanly, red, when a named corpus's own document "
                    "root has less free than this (or is not on this box)")
    ap.add_argument("--no-freshness", action="store_true", help="do not record the MCP's freshness (the main pull does)")
    a = ap.parse_args(argv)
    from support import db, jobrun
    if a.adopt:
        with db.connect(db.OWNER_KEY, "querynz_v4_sample", autocommit=True) as src, \
                db.connect(db.OWNER_KEY, a.database, autocommit=True) as dst:
            dst.execute("SET synchronous_commit = off")     # a batch lost to a crash is copied again by the rerun
            res = M.adopt(src, dst, a.adopt, a.schema, log=log, batch=a.batch, dst_store=a.store)
        print(f"{M.SOURCE}: adopt {'ok' if res['ok'] else 'RED'}: {res['documents']['asked']} documents "
              f"({res['documents']['copied']} copied, {res['documents']['held']} already held) and "
              + ", ".join(f"{x} {v['source']}" for x, v in res["tables"].items())
              + f" into {a.database}.{a.schema} in {res['seconds']} s")
        return 0 if res["ok"] else 1
    started = jobrun.now()
    guard = {}
    if a.floor_gb is not None:
        stop = M.floor_guard(a.corpus, a.floor_gb)
        why = stop()
        if why:          # before a single request: the disk is short, or not there
            print(f"{M.SOURCE}: RED: {why}")
            M.write_moved(os.environ.get("QV4_MOVED"), [])
            if a.runs or a.database == "querynz_v4":
                jobrun.record(a.job, False, why[:2000], started, {}, path=a.runs)
            return 1
        guard["stop"] = stop
    client = M.Client(timeout=a.timeout_s)
    with db.connect(db.OWNER_KEY, a.database, autocommit=True) as conn:
        conn.execute("SET statement_timeout = '60s'")
        # every landing is its own commit; a crash can lose only the last moment's, in order, so the cursor
        # never runs past a page whose rows were lost, and the bytes are already on disk
        conn.execute("SET synchronous_commit = off")
        t = M.Tables(conn, a.schema, lock=a.lock)
        t.create()
        if not t.try_lock():
            if not a.rewalk:
                print(f"{M.SOURCE}: another pull holds {a.schema}; this one asks for nothing")
                M.write_moved(os.environ.get("QV4_MOVED"), [])      # it moved nothing: that pull queues its own
                return 0
            # the weekly rewalk waits its turn (25 November 2026: it started in the same minute as a pull every week,
            # found the lock held, and exited 0, so it landed nothing on 5, 12 and 19 November while reporting ok;
            # the diaries' 208,464 records changed in place went unseen)
            wait_s = (a.budget_s or 7200) / 2
            until = time.monotonic() + wait_s
            while not t.try_lock():
                if time.monotonic() > until:
                    print(f"{M.SOURCE}: rewalk: another pull held {a.schema} for {wait_s:,.0f} s; "
                          "nothing walked (red, so it runs again)")
                    return 2
                time.sleep(60)
            print(f"{M.SOURCE}: rewalk: the lock is free; walking")
        try:
            if a.retry_caught:
                n = M.retry_caught(conn, client, a.schema, log=log)
                print(f"{M.SOURCE}: {n['asked']} caught records asked again, {n['landed']} landed")
                return 0
            def fresh(corpora):     # the MCP's freshness, every corpus, each reading kept (ruling 159)
                try:
                    n = F.record(conn, a.schema, corpora, F.poll_pipeline(client, log=log))
                    log(f"mcpsource: freshness of {n} corpora recorded")
                except Exception as e:      # the pull itself goes on; the lights say the measure is old
                    log(f"mcpsource: freshness not recorded: {type(e).__name__}: {e}"[:300])

            try:
                res = M.pull_all(conn, client, a.schema, only=a.corpus, log=log, budget_s=a.budget_s,
                                 pause_s=a.pause_s, rewalk=a.rewalk, follow=not a.no_changes, files=not a.no_files,
                                 on_listing=None if a.no_freshness else fresh, **guard)
            except (M.McpError, M.ShapeError) as e:     # `corpora` itself did not answer: a red run, recorded
                detail = f"`corpora` failed: {type(e).__name__}: {e}"[:2000]
                print(f"{M.SOURCE}: RED: {detail}")
                if a.runs or a.database == "querynz_v4":
                    jobrun.record(a.job, False, detail, started, {}, path=a.runs)
                return 1
        finally:
            t.unlock()
    for c in a.corpus or ():
        if c not in res:        # an announced corpus the MCP does not serve yet: nothing asked, nothing red
            log(f"{M.SOURCE}: {c}: not served by `corpora` yet; nothing taken")
    ok = M.outcome(res)
    # what moved, for the worker: a lane's load follows only a pull that moved a corpus it reads (jobs.toml then_needs)
    M.write_moved(os.environ.get("QV4_MOVED"), M.moved(res))
    detail = M.summary(res) + f"; {client.calls} calls, into {a.database}.{a.schema}"
    print(f"{M.SOURCE}: {'ok' if ok else 'RED'}: {detail}")
    figures = {f"{k}_{f}": v.get(f) for k, v in res.items() for f in ("landed", "held", "caught", "drift", "to")
               if f in v}
    figures.update({f"{k}_files_{f}": v["files"].get(f) for k, v in res.items() if v.get("files")
                    for f in ("landed", "held", "caught", "waiting", "calls")})
    if a.runs or a.database == "querynz_v4":
        jobrun.record(a.job, ok, detail[:2000], started, figures, path=a.runs)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
