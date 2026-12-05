"""Trusts: a derived register gathered from registers already held, no new source and no model (Arthur, 5 December
2026: "yes add it to the card and put it in the panoptic interface as a nav bar item"; card 2026-12-05-panoptic-later
item 8).

A trust files nothing on any New Zealand register. What the registers do file is its trustees holding shares: the
companies register lists a parcel of shares (an allocation) with every holder of it, and a parcel held jointly is,
nearly always, a trust's trustees holding for the trust; a holder whose name says "Trustee", "Nominee" or "Custodian"
holds for someone the register does not name. So a trust, tonight, is one current parcel (pub.shareholders, in the
latest file) that is

    joint      held by two or more holders, or
    trustee    held by a holder whose name says trustee(s), nominee(s) or custodian(s),

with its holders as filed, the company and its shares. A holder that is a company is joined to its own register row
where the NZBN lookup names its NZBN (`pub.company_lookup_holdings.holder_nzbn`, the register's own word), else where
exactly one registered company bears that exact name (company names are unique among registered companies), and its
current directors are listed as the people behind it. A person's address is never read: no address column is selected
from any view.

The same co-holders in two companies are likely one trust, but saying so is an identity claim, which the links method
rules on (measure, 20 pairs, Arthur rules). So the parcels are published one by one, and the parcels whose exact set of
folded holder names recurs across two or more companies are published apart as CANDIDATE groups, marked unruled.

Tranche 2 joins the trusts members declared: MPs' register of pecuniary interests (pub.mp_interests, category
`trusts`) and councillors' registers (pub.councillor_interests, kind `trust`), the only public source naming who a
trust is for. A declared trust is joined to the parcels only where its declared name is exactly (case and punctuation
aside) the name of a company that holds one; every other declared trust is its own row.

Rebuilt whole, or measured:

    python -m registers.trusts.build --dry-run      the counts, nothing written
    python -m registers.trusts.build --publish      build schema trusts and publish the pub.trust_* views
    python -m registers.trusts.build --pairs <file> write 20 sample candidate pairs for Arthur (names only)
"""
from __future__ import annotations

import argparse
import hashlib
import os
import re
import sys
import time
import unicodedata

WORD = re.compile(r"\b(trustees?|nominees?|custodians?)\b", re.I)
WORD_SQL = r"\m(trustees?|nominees?|custodians?)\M"
SUPPRESSED = "[name suppressed]"
LINE = re.compile(r"line (\d+)")
RULING = "unruled"
NIL = re.compile(r"^(nil|none|n/?a|not applicable|no|-+|—)\.?$", re.I)
CAPACITY = re.compile(r"\s*[\(\[]([^()\[\]]*)[\)\]]\s*\.?\s*$")
CAPACITY_WORDS = re.compile(r"trustee|beneficiar|settlor|protector|appointor|discretionary", re.I)


def fold(s: str) -> str:
    """Upper case, no accents or macrons, punctuation as space, one space: the holder sets and the exact name joins."""
    s = unicodedata.normalize("NFKD", s or "")
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    s = re.sub(r"[’'ʼ‘`]", "", s)
    s = re.sub(r"&", " AND ", s)
    return " ".join(re.sub(r"[^0-9A-Za-z]+", " ", s).upper().split())


def word_of(name: str) -> str | None:
    m = WORD.search(name or "")
    if not m:
        return None
    w = m.group(1).lower()
    return "trustee" if w.startswith("trustee") else "nominee" if w.startswith("nominee") else "custodian"


def listed(names: list) -> str:
    """"A", "A and B", "A, B and C", "A, B, C and 2 others"."""
    names = [n for n in names if n]
    if len(names) > 3:
        return ", ".join(names[:3]) + f" and {len(names) - 3} other{'s' if len(names) > 4 else ''}"
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def short(s: str, n: int = 16) -> str:
    return hashlib.sha256(s.encode()).hexdigest()[:n]


def holder_set(holdings: list) -> str | None:
    """The parcel's set of folded holder names as a key; None for one holder or a suppressed one."""
    if len(holdings) < 2 or any(h["suppressed"] or not h["folded"] for h in holdings):
        return None
    return short("|".join(sorted({h["folded"] for h in holdings})))


def parcel_name(holdings: list) -> str:
    """The trustee company's name where one holds, else "a parcel held by A, B and C"."""
    for h in holdings:
        if h["word"] and h["holder_type"] == "company" and not h["suppressed"]:
            return h["name"]
    return "a parcel held by " + listed([h["name"] for h in holdings])


def line_of(place: str) -> int:
    m = LINE.search(place or "")
    return int(m.group(1)) if m else 0


# ── the parcels ──────────────────────────────────────────────────────────────────────────────────────────────────

HOLDINGS = ("WITH p AS (SELECT entity_key, parcel FROM pub.shareholders WHERE in_latest AND parcel IS NOT NULL "
            "GROUP BY 1, 2 HAVING count(*) > 1 OR bool_or(name ~* %s)) "
            "SELECT s.key, s.entity_key, s.parcel, s.name, coalesce(s.suppressed, false) AS suppressed, "
            "s.shareholder_type AS holder_type, s.shares, s.started_on, s.document, s.place, s.company_number, s.nzbn "
            "FROM pub.shareholders s JOIN p USING (entity_key, parcel) WHERE s.in_latest")
COMPANIES = "SELECT key, name, number, nzbn FROM pub.companies WHERE key = ANY(%s)"
ISSUED = "SELECT entity_key, issued_shares FROM pub.company_share_allocations WHERE entity_key = ANY(%s)"
LOOKUP = ("SELECT entity_key, name, holder_nzbn FROM pub.company_lookup_holdings "
          "WHERE current AND holder_nzbn IS NOT NULL AND NOT coalesce(suppressed, false)")
BY_NZBN = "SELECT key, nzbn FROM pub.companies WHERE register = 'companies' AND nzbn = ANY(%s)"
REGISTERED = "SELECT key, name FROM pub.companies WHERE register = 'companies' AND lower(status) = 'registered'"
DIRECTORS = ("SELECT key, entity_key, full_name, coalesce(suppressed, false) AS suppressed, appointed_on "
             "FROM pub.directors WHERE in_latest AND ended_on IS NULL AND entity_key = ANY(%s)")
MP_TRUSTS = ("SELECT key, as_at, member, text FROM pub.mp_interests WHERE category = 'trusts' "
             "AND NOT coalesce(withheld, false) AND coalesce(text, '') <> ''")
COUNCIL_TRUSTS = ("SELECT key, council, member, as_at, of_partner, entries FROM pub.councillor_interests "
                  "WHERE kind = 'trust'")


def rows(conn, sql: str, params=()) -> list:
    cur = conn.execute(sql, params)
    names = [d[0] for d in cur.description]
    return [dict(zip(names, r)) for r in cur]


def parcels_of(holdings: list) -> dict:
    """{parcel key: [holding, ...] in file order}, each holding with its display name, fold and word."""
    by: dict = {}
    for h in holdings:
        h = dict(h)
        if h["suppressed"]:
            h["name"], h["folded"], h["word"] = SUPPRESSED, None, None
        else:
            h["name"] = (h["name"] or "").strip()
            h["folded"] = fold(h["name"]) or None
            h["word"] = word_of(h["name"])
        by.setdefault(f"{h['entity_key']}/{h['parcel']}", []).append(h)
    for v in by.values():
        v.sort(key=lambda h: (line_of(h.get("place")), h["key"]))
    return by


def parcel_rows(by: dict, companies: dict, issued: dict) -> list:
    out = []
    for key, hs in by.items():
        first = hs[0]
        co = companies.get(first["entity_key"]) or {}
        shares = max((h["shares"] for h in hs if h["shares"] is not None), default=None)
        starts = [h["started_on"] for h in hs if h["started_on"]]
        out.append({"key": key, "entity_key": first["entity_key"], "company": co.get("name"),
                    "company_number": co.get("number") or first.get("company_number"),
                    "nzbn": co.get("nzbn") or first.get("nzbn"), "parcel": first["parcel"], "shares": shares,
                    "issued": issued.get(first["entity_key"]), "holders": len(hs), "joint": len(hs) > 1,
                    "trustee": any(h["word"] for h in hs), "name": parcel_name(hs),
                    "started_on": min(starts) if starts else None, "holder_set": holder_set(hs), "candidate": None,
                    "document": first.get("document"), "place": first.get("place")})
    return out


def candidates(parcels: list, by: dict) -> list:
    """The holder sets that recur across two or more companies, as candidate groups; marks each parcel's `candidate`."""
    sets: dict = {}
    for p in parcels:
        if p["holder_set"]:
            sets.setdefault(p["holder_set"], []).append(p)
    out = []
    for k, ps in sets.items():
        cos = {p["entity_key"] for p in ps}
        if len(cos) < 2:
            continue
        names = {}
        for h in by[ps[0]["key"]]:
            names.setdefault(h["folded"], h["name"])
        out.append({"key": k, "holder_names": sorted(names.values()), "parcels": len(ps), "companies": len(cos),
                    "ruling": RULING})
        for p in ps:
            p["candidate"] = k
    return out


def holder_companies(by: dict, lookup: list, by_nzbn: dict, registered: list) -> dict:
    """{holding key: (company key, basis)} for company holders: the lookup's NZBN first, else the one registered
    company of the exact (folded) name."""
    named: dict = {}
    for r in registered:
        named.setdefault(fold(r["name"]), []).append(r["key"])
    nz = {(r["entity_key"], fold(r["name"])): r["holder_nzbn"] for r in lookup}
    out = {}
    for hs in by.values():
        for h in hs:
            if h["holder_type"] != "company" or h["suppressed"] or not h["folded"]:
                continue
            got = by_nzbn.get(nz.get((h["entity_key"], h["folded"])) or "")
            if got:
                out[h["key"]] = (got, "register nzbn")
                continue
            keys = named.get(h["folded"]) or []
            if len(keys) == 1:
                out[h["key"]] = (keys[0], "one registered company of this exact name")
    return out


# ── the declared trusts ──────────────────────────────────────────────────────────────────────────────────────────

def split_capacity(text: str) -> tuple[str, str]:
    """("Valerie and Trevor Bennett Family Trust", "trustee and beneficiary") from the line as printed."""
    s = " ".join((text or "").split()).strip().rstrip(".;,").strip()
    cap = ""
    m = CAPACITY.search(s)
    if m and CAPACITY_WORDS.search(m.group(1)):
        cap = " ".join(m.group(1).replace("&", "and").lower().split())
        s = s[:m.start()].strip().rstrip(".;,-–").strip()
    return s, cap


def declared_rows(mp: list, council: list) -> list:
    by: dict = {}

    def put(source, body, member, text, as_at, key, partner=False):
        name, cap = split_capacity(text)
        f = fold(name)
        if not f or NIL.match(name) or len(f) < 3:
            return
        if partner:
            cap = ("partner's " + cap).strip() if cap else "partner's"
        k = short(f"{source}|{member}|{f}")
        d = by.setdefault(k, {"key": k, "source": source, "body": body, "member": member, "declared": name,
                              "capacity": cap or None, "folded": f, "seen": set(), "rows": []})
        if cap and not d["capacity"]:
            d["capacity"] = cap
        if as_at:
            d["seen"].add(as_at.isoformat() if hasattr(as_at, "isoformat") else str(as_at))
        d["rows"].append(key)
    for r in mp:
        put("mp", "Parliament", r["member"], r["text"], r["as_at"], r["key"])
    for r in council:
        for e in r.get("entries") or ():
            put("councillor", r["council"], r["member"], e, r["as_at"], r["key"], bool(r.get("of_partner")))
    out = []
    for d in by.values():
        seen = sorted(d.pop("seen"))
        d.update(first_as_at=seen[0] if seen else None, last_as_at=seen[-1] if seen else None, years=len(seen),
                 holder_key=None, holdings=0)
        out.append(d)
    return out


def join_declared(declared: list, by: dict, holders: dict) -> int:
    """A declared trust whose name is exactly a company holder's name (case and punctuation aside): that company, and
    how many holdings it has here. Returns how many declared trusts joined."""
    company: dict = {}
    for hs in by.values():
        for h in hs:
            if h["holder_type"] == "company" and h["folded"]:
                c = company.setdefault(h["folded"], {"keys": set(), "n": 0})
                c["n"] += 1
                if h["key"] in holders:
                    c["keys"].add(holders[h["key"]][0])
    n = 0
    for d in declared:
        c = company.get(d["folded"])
        if c and len(c["keys"]) == 1:
            d["holder_key"], d["holdings"] = next(iter(c["keys"])), c["n"]
            n += 1
    return n


# ── the build ────────────────────────────────────────────────────────────────────────────────────────────────────

def gather(conn, log=print) -> dict:
    t = time.time()
    hold = rows(conn, HOLDINGS, (WORD_SQL,))
    log(f"trusts: {len(hold):,} holdings read in {time.time() - t:.1f}s")
    by = parcels_of(hold)
    keys = sorted({h["entity_key"] for h in hold})
    companies = {r["key"]: r for r in rows(conn, COMPANIES, (keys,))}
    issued = {r["entity_key"]: r["issued_shares"] for r in rows(conn, ISSUED, (keys,))}
    parcels = parcel_rows(by, companies, issued)
    groups = candidates(parcels, by)
    lookup = rows(conn, LOOKUP)
    by_nzbn = {r["nzbn"]: r["key"] for r in rows(conn, BY_NZBN, (sorted({r["holder_nzbn"] for r in lookup}),))}
    registered = rows(conn, REGISTERED)
    holders = holder_companies(by, lookup, by_nzbn, registered)
    hkeys = sorted({k for k, _ in holders.values()})
    behind = rows(conn, DIRECTORS, (hkeys,))
    declared = declared_rows(rows(conn, MP_TRUSTS), rows(conn, COUNCIL_TRUSTS))
    joined = join_declared(declared, by, holders)
    log(f"trusts: gathered in {time.time() - t:.1f}s")
    return {"by": by, "parcels": parcels, "groups": groups, "holders": holders, "behind": behind,
            "declared": declared, "joined": joined}


def counts(g: dict) -> dict:
    ps = g["parcels"]
    hs = [h for v in g["by"].values() for h in v]
    return {"parcels": len(ps), "joint": sum(p["joint"] for p in ps), "trustee": sum(p["trustee"] for p in ps),
            "both": sum(p["joint"] and p["trustee"] for p in ps), "holdings": len(hs),
            "trustee holdings": sum(1 for h in hs if h["word"]),
            "company holdings": sum(1 for h in hs if h["holder_type"] == "company"),
            "company holdings joined": len(g["holders"]),
            "joined by nzbn": sum(1 for _, b in g["holders"].values() if b == "register nzbn"),
            "holder companies": len({k for k, _ in g["holders"].values()}),
            "people behind": len(g["behind"]),
            "candidate groups": len(g["groups"]), "parcels in candidate groups": sum(1 for p in ps if p["candidate"]),
            "companies in candidate groups": len({p["entity_key"] for p in ps if p["candidate"]}),
            "declared": len(g["declared"]),
            "declared mp": sum(1 for d in g["declared"] if d["source"] == "mp"),
            "declared councillor": sum(1 for d in g["declared"] if d["source"] == "councillor"),
            "declared joined to a holder company": g["joined"]}


PARCEL_COLS = ("key", "entity_key", "company", "company_number", "nzbn", "parcel", "shares", "issued", "holders", "joint",
               "trustee", "name", "started_on", "holder_set", "candidate", "document", "place")
HOLDING_COLS = ("key", "parcel_key", "position", "name", "folded", "suppressed", "holder_type", "word", "holder_key",
                "basis", "shares")
DECLARED_COLS = ("key", "source", "body", "member", "declared", "capacity", "folded", "first_as_at", "last_as_at",
                 "years", "rows", "holder_key", "holdings")


def write(conn, g: dict) -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    conn.execute(open(os.path.join(here, "trusts.sql"), encoding="utf-8").read())
    conn.execute("TRUNCATE trusts.parcels, trusts.holdings, trusts.behind, trusts.candidate_groups, trusts.declared")
    with conn.cursor() as cur:
        with cur.copy(f"COPY trusts.parcels ({', '.join(PARCEL_COLS)}) FROM STDIN") as cp:
            for p in g["parcels"]:
                cp.write_row(tuple(p[c] for c in PARCEL_COLS))
        with cur.copy(f"COPY trusts.holdings ({', '.join(HOLDING_COLS)}) FROM STDIN") as cp:
            for pk, hs in g["by"].items():
                for i, h in enumerate(hs, 1):
                    hk, basis = g["holders"].get(h["key"], (None, None))
                    cp.write_row((h["key"], pk, i, h["name"], h["folded"], h["suppressed"], h["holder_type"], h["word"],
                                  hk, basis, h["shares"]))
        with cur.copy("COPY trusts.behind (holder_key, director_key, name, suppressed, appointed_on) FROM STDIN") as cp:
            seen = set()
            for r in g["behind"]:
                if (r["entity_key"], r["key"]) in seen:
                    continue
                seen.add((r["entity_key"], r["key"]))
                cp.write_row((r["entity_key"], r["key"], SUPPRESSED if r["suppressed"] else (r["full_name"] or "").strip(),
                              r["suppressed"], r["appointed_on"]))
        with cur.copy("COPY trusts.candidate_groups (key, holder_names, parcels, companies, ruling) FROM STDIN") as cp:
            for x in g["groups"]:
                cp.write_row((x["key"], x["holder_names"], x["parcels"], x["companies"], x["ruling"]))
        with cur.copy(f"COPY trusts.declared ({', '.join(DECLARED_COLS)}) FROM STDIN") as cp:
            for d in g["declared"]:
                cp.write_row(tuple(d[c] for c in DECLARED_COLS))


def publish(conn) -> None:
    here = os.path.dirname(os.path.abspath(__file__))
    conn.execute(open(os.path.join(here, "publish.sql"), encoding="utf-8").read())


# ── the 20 pairs for Arthur ──────────────────────────────────────────────────────────────────────────────────────

def pairs(g: dict, n: int = 20) -> list:
    """Twenty candidate groups, chosen by their key (a hash: no order of size or fame), each as two parcels in two
    different companies: (company, shares, holders) twice. Names only; a suppressed holder never enters a group."""
    by_group: dict = {}
    for p in g["parcels"]:
        if p["candidate"]:
            by_group.setdefault(p["candidate"], []).append(p)
    out = []
    for k in sorted(by_group)[:n]:
        ps = sorted(by_group[k], key=lambda p: p["key"])
        a = ps[0]
        b = next(p for p in ps if p["entity_key"] != a["entity_key"])
        side = lambda p: (p["company"] or "a company the register names", p["shares"],  # noqa: E731
                          [h["name"] for h in g["by"][p["key"]]])
        grp = next(x for x in g["groups"] if x["key"] == k)
        out.append({"group": k, "parcels": grp["parcels"], "companies": grp["companies"], "a": side(a), "b": side(b)})
    return out


def pairs_text(ps: list, c: dict) -> str:
    out = ["# Trusts: 20 candidate pairs for Arthur (6 December 2026)", "",
           "Rule proposed (unruled): two current share parcels in two different companies whose holders are the same "
           "set of names (case and punctuation aside) are one trust's trustees, so one trust.", "",
           f"Measured on live: {c['parcels in candidate groups']:,} parcels in {c['companies in candidate groups']:,} "
           f"companies fall into {c['candidate groups']:,} candidate groups (of {c['joint']:,} jointly held parcels). "
           "Each pair below is two parcels of one group, in two companies. The question for each: is it one trust? "
           "Holder names are as filed; no group holds a suppressed name.", ""]
    for i, p in enumerate(ps, 1):
        out.append(f"## {i}. group {p['group']} ({p['parcels']} parcels, {p['companies']} companies)")
        for tag in ("a", "b"):
            co, shares, names = p[tag]
            out.append(f"- {co}: {shares if shares is not None else '?'} shares, held by {listed(names)}")
        out.append("- one trust? ")
        out.append("")
    return "\n".join(out)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--publish", action="store_true")
    ap.add_argument("--pairs", default="")
    a = ap.parse_args(argv)
    if not (a.dry_run or a.publish):
        ap.error("--dry-run or --publish")
    from support import db
    t = time.time()
    with db.connect() as conn:
        g = gather(conn)
        c = counts(g)
        for k, v in c.items():
            print(f"  {k}: {v:,}")
        if a.publish:
            with conn.transaction():
                write(conn, g)
                publish(conn)
            for t in ("parcels", "holdings", "behind", "candidate_groups", "declared"):
                conn.execute(f"ANALYZE trusts.{t}")
            conn.commit()
            print(f"trusts: written and published in {time.time() - t:.1f}s")
        else:
            conn.rollback()
    if a.pairs:
        with open(a.pairs, "w", encoding="utf-8") as f:
            f.write(pairs_text(pairs(g), c) + "\n")
        print(f"trusts: 20 pairs written to {a.pairs}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
