"""The lane's standing request to the ingest MCP's provider (ruling 194, 3 December 2026: Arthur's yes to the provider
fetching the Gazette notices DigitalNZ lacks; ask estate-gazette-gaps@2026-12-03): every notice number below a year's
highest that neither the lane nor the provider's copy holds, and that the provider has not answered as never published.

The Gazette numbers its notices in one sequence a year across every section (`2019-au1234`), so a number below the
year's highest that nobody holds is a notice missed, or one the Gazette never published. A number whose neighbours were
published in the last GRACE_DAYS is left out: DigitalNZ, the nightly source, carries most notices within days. The
file names numbers only (compact runs, "1,5-9"), never a notice's content. checks.source_lights folds every file under
<work>/handover/asks/ into the provider's page and mcp-stale.json, so the request stands until the gap closes.

    runs(held, recent=())       {year: [(first, last)]} of the numbers below each year's highest not in `held`
    numbers(nids)               {(year, number)} of notice numbers
    compact(pairs)              "1,5-9"
    short(conn, schema)         the request, from the lane's notices
    write(conn, schema, path)   rewrite <work>/handover/asks/gazette.json; returns the summary"""
import datetime as dt
import json
import os
import re
from collections import defaultdict

WORK = os.environ.get("QV4_WORK") or "/home/user/querynzv4-work"
ASK_FILE = os.path.join(WORK, "handover", "asks", "gazette.json")
CORPUS = "estate-gazette"
GRACE_DAYS = 14
_NID = re.compile(r"^(\d{4})-[a-z]+(\d+)$")
ASKED = ("each missing number as the Gazette publishes it (its notice page, or the issue PDF that prints it), whole as "
         "fetched with its sha256, at a polite pace; a challenge or block is a failed read, never got past; a number the "
         "Gazette never published answered as such (ask estate-gazette-gaps@2026-12-03)")


def runs(held, recent=()) -> dict:
    """held: {(year, number)}; recent: {(year, number)} left out (inside the grace)."""
    by = defaultdict(set)
    for y, n in held:
        by[y].add(n)
    out = {}
    for y in sorted(by):
        gaps = [n for n in range(1, max(by[y])) if n not in by[y] and (y, n) not in recent]
        pairs = []
        for n in gaps:
            if pairs and pairs[-1][1] == n - 1:
                pairs[-1][1] = n
            else:
                pairs.append([n, n])
        if pairs:
            out[y] = [tuple(p) for p in pairs]
    return out


def numbers(nids) -> set:
    """{(year, number)} of notice numbers such as '2019-au1234'; anything else left out."""
    out = set()
    for nid in nids:
        m = _NID.match(str(nid).lower())
        if m:
            out.add((int(m.group(1)), int(m.group(2))))
    return out


def compact(pairs) -> str:
    return ",".join(str(a) if a == b else f"{a}-{b}" for a, b in pairs)


def short(conn, schema: str = "gazette", today: dt.date = None, answered=()) -> dict:
    """answered: {(year, number)} the provider's copy holds or has answered as never published."""
    rows = conn.execute(f"SELECT year, number, min(published_on) FROM {schema}.notices GROUP BY 1, 2").fetchall()
    held = {(y, n) for y, n, _ in rows} | set(answered)
    cutoff = (today or dt.date.today()) - dt.timedelta(days=GRACE_DAYS)
    recent = set()
    for y, n, d in rows:
        if d and d >= cutoff:                     # the numbers just below a recent notice may not have reached DigitalNZ
            k = n - 1
            while k > 0 and (y, k) not in held:
                recent.add((y, k))
                k -= 1
    r = runs(held, recent)
    missing = sum(b - a + 1 for v in r.values() for a, b in v)
    top = {}
    for y, n in held:
        top[y] = max(top.get(y, 0), n)
    listed = sum(top.values())
    return {"schema_version": 1, "corpus": CORPUS, "source": "the New Zealand Gazette (its own notice numbering)",
            "listed": int(listed), "missing": int(missing), "grace_days": GRACE_DAYS,
            "missing_by_year": {str(y): compact(v) for y, v in r.items()},
            "asked": ASKED, "request_id": f"{CORPUS}@missing-{missing}"}


def write(conn, schema: str = "gazette", path: str = None, now: dt.datetime = None, answered=()) -> dict:
    now = now or dt.datetime.now(dt.timezone.utc)
    s = short(conn, schema, today=now.date(), answered=answered)
    s["written_at"] = now.isoformat(timespec="seconds")
    path = path or ASK_FILE
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=1)
    os.replace(tmp, path)
    return {k: s[k] for k in ("missing", "request_id")}
