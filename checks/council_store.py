"""The council store on both boxes' second disks, on the checks board (track M4; Arthur, 6 December 2026: "The nodes
must be fungible; it is both nodes' second disk").

The same root path on each box (`/home/user/qv4-docs-councils`, a link to that box's own disk) should hold the same
files. Neither side is the reference: the check counts each side's files, the files each holds that the other lacks
(a file younger than the grace is in flight: a pull ahead of the sync), the names held at two sizes, and hashes a
sample of the files both hold on both sides (a file's name is its sha256). It also reads the last sync's reading, which
the sync leaves on both disks (support/docstore/sync.py `.last-sync.json`), and is red when the sync has not run green in SYNC_DAYS. Writes nothing.

    items: roots (both there), files (counts both ways), sample (hashes on both sides), sync (the last run)
    python -m checks.council_store         print the items
"""
import datetime as dt
import json
import os
import sys

from support.docstore import landing, sync as S

NAME = "council-store"
CORPUS = "council-meetings"
SYNC_DAYS = 2


def check(now: dt.datetime = None, here=None, there=None, reading_path: str = None) -> dict:
    now = now or dt.datetime.now().astimezone()
    root = landing.CORPUS_ROOTS[CORPUS][0]
    here = here or S.LocalSide(root)
    if there is None:
        try:
            there = S.SshSide(S.twin(), root)
        except KeyError as e:
            return {"check": NAME, "ok": False, "alarms": [],
                    "items": [{"name": "roots", "ok": False, "detail": f"this box has no twin named: {e}"}]}
    h, t = here.exists(), there.exists()
    if not h and not t:
        return {"check": NAME, "ok": True, "alarms": [], "items": [
            {"name": "roots", "ok": True, "detail": f"not set up yet: {root} is on neither box (made at release)"}]}
    items = [{"name": "roots", "ok": h and t,
              "detail": f"{root} here {'there' if h else 'ABSENT'}, on the twin {'there' if t else 'ABSENT'}"}]
    if h and t:
        a, b = here.listing(), there.listing()
        c = S.compare(a, b, now.timestamp())
        both = c.pop("both")
        items.append({"name": "files", "ok": not (c["only_here_old"] or c["only_there_old"] or c["differ"]),
                      "detail": f"{c['here']:,} here, {c['there']:,} on the twin; {c['only_here']:,} only here "
                                f"({c['only_here_old']:,} older than {S.GRACE_H} h), {c['only_there']:,} only on the twin "
                                f"({c['only_there_old']:,} older), {c['differ']:,} at two sizes"})
        s = S.sample_check(here, there, both)
        items.append({"name": "sample", "ok": not s["bad"],
                      "detail": f"{s['sampled']} files hashed on both sides" + (
                          f"; not their names: {', '.join(s['bad'])}" if s["bad"] else ", every one its name")})
    try:
        with open(reading_path or os.path.join(here.root, S.LAST), encoding="utf-8") as f:
            r = json.load(f)
        at = dt.datetime.fromisoformat(r["at"])
        fresh = (now - at).total_seconds() < SYNC_DAYS * 86400
        items.append({"name": "sync", "ok": bool(r.get("ok")) and fresh,
                      "detail": f"last sync {r['at']} on {r.get('box', '?')}: "
                                + ("; ".join(r.get("problems") or []) or "whole on both")
                                + ("" if fresh else f" (older than {SYNC_DAYS} days)")})
    except (OSError, ValueError, KeyError):
        items.append({"name": "sync", "ok": False, "detail": "no sync reading on this box yet"})
    return {"check": NAME, "ok": all(i["ok"] for i in items), "items": items, "alarms": []}


def main(argv=None) -> int:
    r = check()
    for i in r["items"]:
        print(f"{'ok ' if i['ok'] else 'RED'} {i['name']}: {i['detail']}")
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
