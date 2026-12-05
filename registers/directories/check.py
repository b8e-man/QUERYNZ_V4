"""The lane's one figure against the outside world (contract: the lane).

The source's own count is the provider's: the records of estate-whitepages and estate-yellow its `corpora()` reports
and the pull took (support.mcpsource cursors). Exit 1 on any of:

  1. a corpus the pull holds with no ledger line for a record of it, or more ledger lines than records taken
  2. the reading does not reconcile: an observation whose document has no ledger line `read`, a span whose first sighting
     is after its last, an observation or span whose address is a home but not flagged
  3. a published view shows an address, an address key, a phone or a page address on a row flagged `address_is_home`
     (hard limit 15), reported by count, never by value

Exit 0 with a line saying so while neither corpus is served (6 December 2026: not yet). Every line printed is a count.

    python -m registers.directories.check [--database querynz_v4] [--schema directories]
"""
from __future__ import annotations

import argparse
import sys

from registers.directories import capture
from registers.directories.load import SCHEMA, table

PUB_VIEWS = ("directory_listings", "directory_party_addresses", "directory_address_occupiers")
HOME_HIDDEN = ("address", "address_key", "phone", "url")


def reading(conn, schema: str = SCHEMA, pub: str = "pub") -> list:
    """The problems of a built reading (items 2 and 3), as plain lines with counts only. The published views are
    looked for in `pub` for the lane's own schema, else in `schema` as `pub_<view>` (load.sql's scratch names)."""
    T = lambda t, p=False: table(schema, t, p)  # noqa: E731
    out = []
    n = conn.execute(f"SELECT count(*) FROM {T('observations', True)} o WHERE NOT EXISTS (SELECT 1 FROM "
                     f"{T('read_documents')} d WHERE d.document = o.document AND d.state = 'read')").fetchone()[0]
    if n:
        out.append(f"{n} observations whose document has no ledger line read")
    n = conn.execute(f"SELECT count(*) FROM {T('occupancy', True)} WHERE first_seen > last_seen").fetchone()[0]
    if n:
        out.append(f"{n} spans whose first sighting is after the last")
    n = conn.execute(f"SELECT count(*) FROM {T('observations', True)} WHERE listing_kind = 'residential' "
                     "AND NOT address_is_home").fetchone()[0]
    if n:
        out.append(f"{n} residential observations not flagged as a home address")
    for v in PUB_VIEWS:
        sch, name = (pub, v) if pub == "pub" else (schema, f"pub_{v}")
        cols = [r[0] for r in conn.execute("SELECT column_name FROM information_schema.columns WHERE table_schema = %s "
                                           "AND table_name = %s", (sch, name)).fetchall()]
        shown = [c for c in HOME_HIDDEN if c in cols]
        if shown and "address_is_home" in cols:
            cond = " OR ".join(f"{c} IS NOT NULL" for c in shown)
            n = conn.execute(f"SELECT count(*) FROM {sch}.{name} WHERE address_is_home AND ({cond})").fetchone()[0]
            if n:
                out.append(f"{v}: {n} rows show a home address, its key, a phone or a page address")
    return out


def outside(conn, schema: str = SCHEMA) -> list:
    """Item 1: the pull's count of records taken per corpus against the ledger's lines."""
    from support.mcpsource import Tables
    taken = {c: n for c, n in Tables(conn).cursors().items() if c in capture.CORPORA}
    lines = dict(conn.execute(f"SELECT corpus, count(*) FROM {table(schema, 'read_documents')} GROUP BY 1").fetchall())
    out = []
    for c, n in sorted(taken.items()):
        if n and not lines.get(c):
            out.append(f"{c}: the pull took {n} records, the ledger has none")
        elif lines.get(c, 0) > n:
            out.append(f"{c}: {lines[c]} ledger lines against {n} records taken")
    return out


def main(argv=None) -> int:
    from support import db
    ap = argparse.ArgumentParser(prog="python -m registers.directories.check")
    ap.add_argument("--database", default="querynz_v4")
    ap.add_argument("--schema", default=SCHEMA)
    a = ap.parse_args(argv)
    # the reading's checks read the private schema: the owner's login (the scheduler's; support.db refuses it to a
    # session on the live database), never printed
    with db.connect(db.OWNER_KEY, a.database) as conn:
        if conn.execute("SELECT to_regclass(%s)", (table(a.schema, "read_documents"),)).fetchone()[0] is None:
            print(f"{SCHEMA}: not loaded: neither corpus is served yet ({', '.join(capture.CORPORA)})")
            return 0
        for s, n in conn.execute(f"SELECT state, count(*) FROM {table(a.schema, 'read_documents')} GROUP BY 1"):
            print(f"{SCHEMA}: records {s}: {n}")
        problems = outside(conn, a.schema) + reading(conn, a.schema)
    for p in problems:
        print(f"{SCHEMA}: RED: {p}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
