"""The two-way services drill's instrument (failover plan tranche 9; ruling 192, 4 December 2026; runbook
docs/research/failover-drill-2026-12-04.md).

Run on the box that stays up while the other is taken out. Every probe asks only this box and the database, so it
says what a person on this box would get:

    board / report / scan / site   this box's own servers answer /health within 3 s
    model                          this box's model server (127.0.0.1:8060/health)
    tunnel                         the MCP tunnel's local end (127.0.0.1:8646) takes a connection
    database                       db-primary answers, and says which side of the pair it is (primary or not)
    worker                         this box's scheduler worker was heard from within 60 s
    other                          the other box's worker: when last heard, and whether this box has marked it silent
    clock                          the newest run of qv4-boxes-check (every 15 minutes) and the box that ran it

    python -m checks.drill probe                         one reading, as JSON
    python -m checks.drill watch [--minutes 40] [--every 10] [--out FILE]
                                                         a reading every N seconds, a line each to FILE (default
                                                         ~/.local/state/qv4/drill/<box>-<time>.jsonl, this box's own
                                                         disk, so it survives the other box), one summary line each
    python -m checks.drill summary FILE                  per item: readings, red readings, the longest dark stretch,
                                                         first and last red

Read only: no request leaves the boxes, nothing is written but the drill's own file."""
from __future__ import annotations

import datetime as dt
import json
import os
import socket
import sys
import time
import urllib.request

SERVERS = {"board": 8420, "report": 8440, "scan": 8450, "site": 8430, "model": 8060}
TUNNEL_PORT = 8646
WORKER_FRESH_S = 60
OWN_DIR = os.path.expanduser("~/.local/state/qv4/drill")


def _http_ok(port: int, timeout: float = 3.0) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=timeout) as r:
            return 200 <= r.status < 300
    except Exception:  # noqa: BLE001 — any failure is "does not answer"
        return False


def _port_open(port: int, timeout: float = 3.0) -> bool:
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=timeout):
            return True
    except OSError:
        return False


def _database(me: str) -> dict:
    try:
        from support import db
        from support.scheduler import SCHEMA, queue
        with db.connect(db.READ_KEY, db.LIVE, connect_timeout=5, options="-c statement_timeout=5000") as c:
            primary = not c.execute("SELECT pg_is_in_recovery()").fetchone()[0]
            heard = queue.heard_from(c, SCHEMA)
        return {"ok": True, "primary": primary, **heard}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": type(exc).__name__}


def probe(me: str = None, http=_http_ok, port=_port_open, database=_database) -> dict:
    """One reading on this box."""
    me = me or socket.gethostname().split(".")[0]
    other = "node2" if me == "node1" else "node1"
    out = {"at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "box": me}
    out.update({k: http(p) for k, p in SERVERS.items()})
    out["tunnel"] = port(TUNNEL_PORT)
    d = database(me)
    out["database"] = bool(d.get("ok"))
    out["database_primary"] = d.get("primary")
    w = (d.get("workers") or {})
    mine, theirs = w.get(me) or {}, w.get(other) or {}
    out["worker"] = bool(mine) and mine.get("age_s", 1e9) <= WORKER_FRESH_S
    out["other_worker_age_s"] = theirs.get("age_s")
    out["other_worker_state"] = theirs.get("state")
    out["clock"] = d.get("clock")
    out["stuck"] = stuck()
    return out


def stuck(proc: str = "/proc") -> int:
    """This user's processes waiting on a disk (state D): a reader hung on a dead box's network mount stays here."""
    me, n = os.getuid(), 0
    for pid in os.listdir(proc) if os.path.isdir(proc) else ():
        if not pid.isdigit():
            continue
        try:
            if os.stat(os.path.join(proc, pid)).st_uid != me:
                continue
            with open(os.path.join(proc, pid, "stat"), encoding="utf-8", errors="replace") as f:
                if f.read().rsplit(")", 1)[1].split()[0] == "D":
                    n += 1
        except (OSError, IndexError):
            continue
    return n


ITEMS = ("board", "report", "scan", "site", "model", "tunnel", "database", "worker")


def summarise(readings: list) -> dict:
    """{item: {readings, red, longest_dark_s, first_red, last_red}} over the readings in order; and the clock's
    boxes (which box ran the 15-minute check) and the other worker's states, as seen."""
    out = {}
    for item in ITEMS:
        red, longest, start, first, last = 0, 0.0, None, None, None
        for r in readings:
            t = dt.datetime.fromisoformat(r["at"]).timestamp()
            if not r.get(item):
                red += 1
                first = first or r["at"]
                last = r["at"]
                start = t if start is None else start
                longest = max(longest, t - start)
            else:
                start = None
        out[item] = {"readings": len(readings), "red": red, "longest_dark_s": round(longest), "first_red": first,
                     "last_red": last}
    out["clock_boxes"] = sorted({(r.get("clock") or {}).get("box") for r in readings} - {None})
    out["other_worker_states"] = sorted({r.get("other_worker_state") for r in readings} - {None})
    return out


def line(r: dict) -> str:
    red = [k for k in ITEMS if not r.get(k)]
    return (f"{r['at'][11:19]} {r['box']}: " + ("all answer" if not red else "RED " + ", ".join(red))
            + f"; db {'primary' if r.get('database_primary') else 'standby' if r.get('database') else '-'}"
            + f"; other worker {r.get('other_worker_state') or '?'} {r.get('other_worker_age_s')} s"
            + (f"; clock ran on {r['clock']['box']} {r['clock']['age_s']} s ago" if r.get("clock") else "")
            + (f"; {r['stuck']} stuck on a disk" if r.get("stuck") else ""))


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cmd = argv[0] if argv else "probe"
    if cmd == "probe":
        print(json.dumps(probe()))
        return 0
    if cmd == "summary":
        with open(argv[1], encoding="utf-8") as f:
            print(json.dumps(summarise([json.loads(l) for l in f if l.strip()]), indent=1))
        return 0
    if cmd == "watch":
        opt = {argv[i]: argv[i + 1] for i in range(1, len(argv) - 1, 2)}
        minutes, every = float(opt.get("--minutes", 40)), float(opt.get("--every", 10))
        me = socket.gethostname().split(".")[0]
        out = opt.get("--out") or os.path.join(OWN_DIR, f"{me}-{dt.datetime.now():%Y%m%d-%H%M}.jsonl")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        print(f"drill: watching from {me}, a reading every {every:g} s for {minutes:g} min, into {out}", flush=True)
        end = time.monotonic() + minutes * 60
        while time.monotonic() < end:
            r = probe(me)
            with open(out, "a", encoding="utf-8") as f:
                f.write(json.dumps(r) + "\n")
            print(line(r), flush=True)
            time.sleep(every)
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main())
