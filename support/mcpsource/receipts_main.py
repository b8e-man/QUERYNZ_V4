"""python -m support.mcpsource.receipts_main: the job `qv4-mcp-receipts` (receipts.py).

    python -m support.mcpsource.receipts_main                 receipts, then the do-not-collect list, on the channel
    python -m support.mcpsource.receipts_main --dry-run       what would be sent, counted; nothing sent or written
    python -m support.mcpsource.receipts_main --check         red (exit 1) when a record backed up two days is unreceipted

Prints counts only, never a record (hard limit 11).
"""
import argparse
import datetime as dt
import sys

from support.mcpsource import receipts as R


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="support.mcpsource.receipts_main")
    ap.add_argument("--database", default="querynz_v4")
    ap.add_argument("--manifest", default=R.MANIFEST)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--max-parts", type=int, default=R.MAX_PARTS)
    ap.add_argument("--no-holdings", action="store_true", help="receipts only")
    a = ap.parse_args(argv)
    from support import db
    stamp, shas = R.backed_up(a.manifest)
    print(f"receipts: off-site copy {stamp}: {len(shas)} store files backed up", flush=True)
    if R.TWO_BOX:       # their own rule: verified on both boxes' disks, never the off-site copy (Arthur, 6 December 2026)
        print(f"receipts: {len(R.second_copies())} files of {', '.join(R.TWO_BOX)} verified on both boxes' disks",
              flush=True)
    with db.connect(db.OWNER_KEY, a.database, autocommit=True) as conn:
        conn.execute("SET statement_timeout = '30min'")
        conn.execute(R.TABLES)
        if a.check:
            n = R.overdue(conn, shas, stamp)
            print(f"receipts: {n} records backed up over {R.OVERDUE_DAYS} days and not receipted")
            return 1 if n else 0
        due = R.receipts_due(conn, shas)
        hold = [] if a.no_holdings else R.holdings_due(conn, shas | R.second_copies())   # either copy rule
        by: dict = {}
        for r in due:
            by[r["corpus"]] = by.get(r["corpus"], 0) + 1
        print(f"receipts: {len(due)} records due across {len(by)} corpora; {len(hold)} addresses for the do-not-collect list",
              flush=True)
        if a.dry_run:
            for c, n in sorted(by.items(), key=lambda kv: -kv[1])[:50]:
                print(f"  {c}: {n}")
            return 0
        from support.mcpsource.client import Client
        client = Client()
        now = dt.datetime.now().astimezone()
        sent, used = R.send(conn, client, "receipt", due, stamp, now, a.max_parts)
        held, _ = R.send(conn, client, "holdings", hold, stamp, now, a.max_parts - used) if hold else (0, 0)
        print(f"receipts: {sent} of {len(due)} records receipted, {held} of {len(hold)} addresses listed; "
              f"the rest the next night" if (sent < len(due) or held < len(hold)) else
              f"receipts: {sent} records receipted, {held} addresses listed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
