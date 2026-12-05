"""Which jobs write the WAL (workplan phase R, R0, 6 December 2026): the WAL ledger by run (support.db, each job
connection's own backend WAL as it closes) summed by job over a window, beside the server's own total for the same
window (checks/standby's 15-minute readings), so what no job connection wrote (autovacuum, the old estate's jobs, a
connection not opened through support.db) shows as the remainder.

    python -m support.scheduler.walreport [--hours 24] [--job qv4-linz-load]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os

from support import db


def lines(path: str = None) -> list:
    try:
        with open(path or db.wal_ledger(), encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return []


def server_total(since: dt.datetime, path: str = None) -> float | None:
    live = os.environ.get("QV4_LIVE") or "/home/user/querynzv4-work/live"
    try:
        with open(path or os.path.join(live, "checks", "wal-readings.jsonl"), encoding="utf-8") as f:
            rs = [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return None
    rs = [r for r in rs if dt.datetime.fromisoformat(r["at"]) >= since]
    return (rs[-1]["bytes"] - rs[0]["bytes"]) if len(rs) >= 2 else None


def report(hours: float = 24, job: str = "", now: dt.datetime = None, ledger: str = None, readings: str = None) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    since = now - dt.timedelta(hours=hours)
    by_job, by_run = {}, {}
    for r in lines(ledger):
        if dt.datetime.fromisoformat(r["at"]) < since or (job and r.get("job") != job):
            continue
        by_job[r.get("job") or "?"] = by_job.get(r.get("job") or "?", 0) + int(r.get("wal_bytes") or 0)
        k = (r.get("job") or "?", r.get("run_id") or "?")
        by_run[k] = by_run.get(k, 0) + int(r.get("wal_bytes") or 0)
    total = server_total(since, readings)
    return {"hours": hours, "by_job": dict(sorted(by_job.items(), key=lambda kv: -kv[1])),
            "runs": {f"{j} {r}": b for (j, r), b in sorted(by_run.items(), key=lambda kv: -kv[1])},
            "jobs_total": sum(by_job.values()), "server_total": total}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--hours", type=float, default=24)
    ap.add_argument("--job", default="")
    a = ap.parse_args(argv)
    r = report(a.hours, a.job)
    gb = lambda b: f"{b / 1e9:8.2f} GB"            # noqa: E731
    print(f"WAL over the last {a.hours:g} h: jobs {gb(r['jobs_total'])}; server "
          + (gb(r["server_total"]) if r["server_total"] is not None else "unknown"))
    for j, b in r["by_job"].items():
        print(f"  {gb(b)}  {j}")
    if a.job:
        for k, b in list(r["runs"].items())[:20]:
            print(f"  {gb(b)}  {k}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
