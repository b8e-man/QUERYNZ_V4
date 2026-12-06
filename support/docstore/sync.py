"""A corpus root held whole on both boxes' own disks (track M4; Arthur, 6 December 2026: "The nodes must be fungible;
it is both nodes' second disk").

A corpus with a root of its own (landing.CORPUS_ROOTS; council-meetings at `/home/user/qv4-docs-councils`, the link
each box holds to the folder on its own second disk) is written by whichever box pulls it, to that box's own disk.
This job, run on either box, brings both disks up to the union of the two: what this box has and the other lacks is
sent, then what the other has and this box lacks is fetched, each by `rsync --ignore-existing` over ssh. Nothing is
deleted on either side (no `--delete`, ever): a file is its sha256, so one present is the same bytes. No side is the
reference: the comparison after counts each side's files missing on the other and hashes a sample from each side on
both. Then each file both sides hold that no earlier sync verified is hashed on EACH side (both at once, in batches,
for at most VERIFY_S a run; a file is never rewritten, so once verified it is not hashed again), and each side gets
`.held-on-both`: the verified list, every hash both disks hold whose bytes hash to it on each side. The receipts read
it on whichever box they run (Arthur, 6 December 2026, "agreed": council-meetings documents are receipted once both
boxes' second disks hold them, verified by sha256 on each side; support/mcpsource/receipts.py TWO_BOX). The reading
goes to `<live>/checks/store-sync-<corpus>.json` and to `.last-sync.json` on both disks (the board's check reads it).

Paced: `--bwlimit` per direction, one direction at a time, nice'd by the scheduler. A side with less than the floor
free receives nothing (red, with the line saying which). A side whose root is not there (the link not made, the disk
not mounted) stops the run before any copy. Temporary names (`*.tmp<pid>` of a landing, rsync's `.name.XXXX`) and the
dot files are never copied.

    python -m support.docstore.sync [--corpus council-meetings] [--bwlimit-kb 40000] [--floor-gb 300] [--compare-only]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import random
import re
import socket
import subprocess
import sys
import time

from support.docstore import landing, sha256_file

JOB = "qv4-council-store-sync"
LIVE = os.environ.get("QV4_LIVE") or "/home/user/querynzv4-work/live"
#: each box's twin, by the twin cable's addresses (checks/boxes.py OWN_ADDRESS): the other box, whichever this is
TWIN = {"node1": "10.0.0.2", "node2": "10.0.0.1"}
SSH = ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=10"]
BOTH = ".held-on-both"
LAST = ".last-sync.json"
STOPPED = 30                # rsync's exit on --stop-after (its timeout code): not a fault, the rest is the next run's
FLOOR_GB = 300
BWLIMIT_KB = 40000          # about 40 MB/s each way: the HDDs and the twin cable keep room for everything else
SAMPLE = 5                  # files of each side hashed on both
VERIFY_S = 10800            # a run's hashing of new files on both sides (3 h); the rest the next run
GRACE_H = 36                # a file younger than this missing on the other side is in flight, not a fault
_NAME = re.compile(r"^[0-9a-f]{2}/([0-9a-f]{64})$")


def twin(host: str = None) -> str:
    return os.environ.get("QV4_TWIN") or TWIN[(host or socket.gethostname()).split(".")[0]]


def _q(s: str) -> str:
    return "'" + s.replace("'", "'\\''") + "'"


class LocalSide:
    def __init__(self, root: str):
        self.root, self.name = root, "here"

    def exists(self) -> bool:
        return os.path.isdir(self.root)

    def free_gb(self) -> float:
        return landing.free_gb(self.root)

    def listing(self) -> dict:
        """{sha256: (size, mtime)} of every document file (`aa/<sha256>`), nothing else."""
        out = {}
        for d in os.scandir(self.root):
            if not (d.is_dir() and len(d.name) == 2):
                continue
            for f in os.scandir(d.path):
                m = _NAME.match(f"{d.name}/{f.name}")
                if m and f.is_file():
                    st = f.stat()
                    out[m.group(1)] = (st.st_size, st.st_mtime)
        return out

    def hashes(self, shas) -> dict:
        out = {}
        for s in shas:
            try:
                out[s] = sha256_file(landing.path_for(s, self.root))
            except OSError:
                out[s] = None
        return out

    def write(self, name: str, data: bytes) -> None:
        p = os.path.join(self.root, name)
        with open(p + ".tmp", "wb") as f:
            f.write(data)
        os.replace(p + ".tmp", p)


class SshSide:
    """The other box's root, the same path, through ssh (`cd` follows the link to its own disk)."""

    def __init__(self, host: str, root: str, run=subprocess.run):
        self.host, self.root, self.run, self.name = host, root, run, "there"

    def sh(self, cmd: str, data: bytes = None, timeout: int = 3600) -> str:
        p = self.run(SSH + [self.host, cmd], input=data, capture_output=True, timeout=timeout)
        if p.returncode != 0:
            raise OSError(f"{self.host}: {cmd.split()[0]} exited {p.returncode}: {p.stderr[:200]!r}")
        return p.stdout.decode() if isinstance(p.stdout, bytes) else p.stdout

    def exists(self) -> bool:
        try:
            self.sh(f"test -d {_q(self.root + '/')}", timeout=30)
            return True
        except (OSError, subprocess.SubprocessError):
            return False

    def free_gb(self) -> float:
        return int(self.sh(f"df -B1 --output=avail {_q(self.root + '/')} | tail -1", timeout=30).strip()) / 1e9

    def listing(self) -> dict:
        out = {}
        text = self.sh(f"cd {_q(self.root + '/')} && find . -mindepth 2 -maxdepth 2 -type f -printf '%P %s %T@\\n'")
        for line in text.splitlines():
            parts = line.split(" ")
            if len(parts) == 3 and (m := _NAME.match(parts[0])):
                out[m.group(1)] = (int(parts[1]), float(parts[2]))
        return out

    def hashes(self, shas) -> dict:
        shas = list(shas)
        out = {s: None for s in shas}
        if not shas:
            return out
        names = "\0".join(f"{s[:2]}/{s}" for s in shas).encode()      # on stdin: no limit on a command's length
        try:
            text = self.sh(f"cd {_q(self.root + '/')} && (xargs -0 sha256sum 2>/dev/null || true)", data=names,
                           timeout=7200)
        except (OSError, subprocess.SubprocessError):
            return out
        for line in text.splitlines():
            h, _, name = line.partition("  ")
            m = _NAME.match(name.strip())
            if m:
                out[m.group(1)] = h.strip()
        return out

    def write(self, name: str, data: bytes) -> None:
        p = f"{self.root}/{name}"
        self.sh(f"cat > {_q(p + '.tmp')} && mv {_q(p + '.tmp')} {_q(p)}", data=data, timeout=600)


def rsync_command(src: str, dst: str, bwlimit_kb: int, stop_after_min: int = None) -> list:
    """One direction: never --delete; existing files (the same bytes, by their names) are never touched again."""
    cmd = ["rsync", "-rt", "--ignore-existing", "--exclude=.*", "--exclude=*.tmp*", f"--bwlimit={bwlimit_kb}",
           "--timeout=600", "-e", " ".join(SSH)]
    if stop_after_min:
        cmd.append(f"--stop-after={stop_after_min}")
    return cmd + [src, dst]


def rsync_copier(host: str, root: str, bwlimit_kb: int, stop_after_min: int = None, run=subprocess.run):
    """copy(direction) for the two boxes: 'send' this box's root to the twin's, 'fetch' the twin's into this one."""
    def copy(direction: str) -> int:
        here, there = root + "/", f"{host}:{root}/"
        src, dst = (here, there) if direction == "send" else (there, here)
        return run(rsync_command(src, dst, bwlimit_kb, stop_after_min)).returncode
    return copy


def compare(a: dict, b: dict, now: float = None, grace_h: float = GRACE_H) -> dict:
    """Each side's files the other lacks (or holds at another size), the ones older than the grace counted apart."""
    now = now or time.time()
    old = lambda m: now - m > grace_h * 3600       # noqa: E731
    only_a = [s for s in a if s not in b]
    only_b = [s for s in b if s not in a]
    differ = [s for s in a if s in b and a[s][0] != b[s][0]]
    return {"here": len(a), "there": len(b), "only_here": len(only_a), "only_there": len(only_b),
            "only_here_old": sum(1 for s in only_a if old(a[s][1])),
            "only_there_old": sum(1 for s in only_b if old(b[s][1])), "differ": len(differ),
            "both": sorted(s for s in a if s in b and a[s][0] == b[s][0])}


def sample_check(here, there, both: list, k: int = SAMPLE, rnd=random) -> dict:
    """2k files drawn from those both sides hold, each hashed on both sides, neither the reference: a file's name is
    its sha256, so a hash that is not its name is a damaged copy on that side."""
    pick = sorted(rnd.sample(both, min(2 * k, len(both))))
    ha, hb = here.hashes(pick), there.hashes(pick)
    bad = [f"{s[:12]}… {'here' if ha.get(s) != s else ''}{' there' if hb.get(s) != s else ''}".strip()
           for s in pick if ha.get(s) != s or hb.get(s) != s]
    return {"sampled": len(pick), "bad": bad}


def verify(here, there, both: list, prior: set, budget_s: float = None, batch: int = 1000, clock=time.monotonic) -> dict:
    """The verified list: every file both sides hold whose sha256, hashed on EACH side, is its name. A file verified by
    an earlier sync (`prior`) is not hashed again (a file is never rewritten: its name is its bytes); the rest are
    hashed in batches, both sides at once, until the budget is spent, and the remainder waits for the next sync."""
    from concurrent.futures import ThreadPoolExecutor
    have = set(both)
    verified = {x for x in prior if x in have}
    todo = [x for x in both if x not in verified]
    bad, hashed, t0 = [], 0, clock()
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(0, len(todo), batch):
            if budget_s is not None and clock() - t0 > budget_s:
                break
            chunk = todo[i:i + batch]
            fa, fb = pool.submit(here.hashes, chunk), pool.submit(there.hashes, chunk)
            ha, hb = fa.result(), fb.result()
            for x in chunk:
                hashed += 1
                if ha.get(x) == x and hb.get(x) == x:
                    verified.add(x)
                elif ha.get(x) is not None and hb.get(x) is not None:     # read on both, and one is not its name
                    bad.append(f"{x[:12]}… {'here' if ha[x] != x else ''}{' there' if hb[x] != x else ''}".strip())
    return {"verified": verified, "hashed": hashed, "left": len(todo) - hashed, "bad": bad}


def sync(corpus: str, here, there, copy=None, floor_gb: float = FLOOR_GB, compare_only: bool = False,
         log=print, now: float = None, verify_s: float = None) -> dict:
    """Both sides up to the union, then compared; the reading (ok: nothing old missing either way, no size or sample
    fault, both directions copied)."""
    out = {"corpus": corpus, "at": dt.datetime.now().astimezone().isoformat(timespec="seconds"), "problems": []}
    for side in (here, there):
        if not side.exists():
            out["problems"].append(f"{side.name}: the root {side.root} is not there (link not made, or disk not "
                                   "mounted): nothing copied")
    if out["problems"]:
        out["ok"] = False
        return out
    if not compare_only and copy is not None:
        for direction, dst in (("send", there), ("fetch", here)):
            gb = dst.free_gb()
            if gb < floor_gb:
                out["problems"].append(f"{dst.name}: {gb:,.0f} GB free, under the {floor_gb:,.0f} GB floor: "
                                       f"nothing {'sent' if direction == 'send' else 'fetched'}")
                continue
            t0 = time.monotonic()
            rc = copy(direction)
            out[f"{direction}_s"] = round(time.monotonic() - t0, 1)
            if rc == STOPPED:
                out[f"{direction}_stopped"] = "on its time limit: the rest the next run"
            elif rc != 0:
                out["problems"].append(f"{direction}: rsync exited {rc}")
            log(f"store sync: {corpus}: {direction} done in {out[f'{direction}_s']} s (exit {rc})")
    a, b = here.listing(), there.listing()
    c = compare(a, b, now)
    both = c.pop("both")
    out.update(c)
    s = sample_check(here, there, both)
    out["sampled"], out["sample_bad"] = s["sampled"], s["bad"]
    if c["only_here_old"] or c["only_there_old"]:
        out["problems"].append(f"{c['only_here_old']} files only here and {c['only_there_old']} only there, older "
                               f"than {GRACE_H} h")
    if c["differ"]:
        out["problems"].append(f"{c['differ']} files of one name at two sizes")
    if s["bad"]:
        out["problems"].append(f"sampled hashes not their names: {', '.join(s['bad'])}")
    v = verify(here, there, both, held_on_both_hex(here.root), budget_s=verify_s)
    out.update(verified=len(v["verified"]), verified_now=v["hashed"], verify_left=v["left"], verify_bad=len(v["bad"]))
    if v["bad"]:
        out["problems"].append(f"{len(v['bad'])} files whose sha256 is not their name on one side: "
                               + ", ".join(v["bad"][:5]))
    data = ("\n".join(sorted(v["verified"])) + ("\n" if v["verified"] else "")).encode()
    for side in (here, there):          # each side's own copy of the verified list: receipts read it on either box
        try:
            side.write(BOTH, data)
        except OSError as e:
            out["problems"].append(f"{side.name}: {BOTH} not written: {e}")
    out["held_on_both"] = len(both)
    out["ok"] = not out["problems"]
    rec = json.dumps(dict(out, box=socket.gethostname()), indent=1).encode()
    for side in (here, there):          # the reading on both disks too: the board reads it on whichever box it runs
        try:
            side.write(LAST, rec)
        except OSError:
            pass
    return out


def held_on_both_hex(root: str) -> set:
    """The verified list as the last sync left it on this box: hex hashes; empty when none is written."""
    try:
        with open(os.path.join(root, BOTH), encoding="ascii") as f:
            return {x.strip() for x in f if re.fullmatch(r"[0-9a-f]{64}", x.strip())}
    except OSError:
        return set()


def held_on_both(root: str) -> set:
    """The hashes the last sync found on both boxes and verified by sha256 on each side, as bytes (receipts' form)."""
    return {bytes.fromhex(x) for x in held_on_both_hex(root)}


def reading_path(corpus: str) -> str:
    return os.path.join(LIVE, "checks", f"store-sync-{corpus}.json")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m support.docstore.sync")
    ap.add_argument("--corpus", default="council-meetings")
    ap.add_argument("--bwlimit-kb", type=int, default=BWLIMIT_KB)
    ap.add_argument("--floor-gb", type=float, default=FLOOR_GB)
    ap.add_argument("--stop-after-min", type=int, default=None, help="each direction's rsync stops after this long")
    ap.add_argument("--compare-only", action="store_true")
    ap.add_argument("--verify-s", type=float, default=VERIFY_S, help="hashing new files on both sides, at most this long")
    ap.add_argument("--runs")
    a = ap.parse_args(argv)
    from support import jobrun
    started = jobrun.now()
    paths = landing.CORPUS_ROOTS.get(a.corpus)
    if not paths:
        print(f"store sync: {a.corpus} has no root of its own; nothing to do")
        return 2
    root = paths[0]
    host = twin()
    here, there = LocalSide(root), SshSide(host, root)
    copy = None if a.compare_only else rsync_copier(host, root, a.bwlimit_kb, a.stop_after_min)
    res = sync(a.corpus, here, there, copy, a.floor_gb, a.compare_only, log=lambda s: print(s, flush=True),
               verify_s=a.verify_s)
    path = reading_path(a.corpus)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(dict(res, box=socket.gethostname(), twin=host), f, indent=1)
    os.replace(path + ".tmp", path)
    detail = (f"{a.corpus}: {res.get('here', '?')} files here, {res.get('there', '?')} on {host}, "
              f"{res.get('held_on_both', 0)} on both; " + ("; ".join(res["problems"]) or "whole on both"))
    print(f"store sync: {'ok' if res['ok'] else 'RED'}: {detail}")
    jobrun.record(JOB, res["ok"], detail[:2000], started,
                  {k: res.get(k) for k in ("here", "there", "only_here", "only_there", "held_on_both")}, path=a.runs)
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
