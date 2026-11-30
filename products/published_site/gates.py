"""The gates a version passes before it is recorded as built. Each returns
(ok, one line); the build stops at the first red and records it. Every
gate reads the written folder, so what is checked is what would be
published.

  snapshot      the manifest and the folder agree both ways; every kind
                the manifest counts is on disk; every file is one of the
                ten kinds or the manifest or an extra; every file parses;
                no factory surface is inside
"""
from __future__ import annotations

import json
import os

from products.published_site import paths, version

FACTORY = ("review", "gold", "identity", "residue", "private", "sealed")


def files_of(root: str) -> list:
    out = []
    for dirpath, dirs, names in os.walk(root):
        dirs.sort()
        for n in sorted(names):
            out.append(os.path.relpath(os.path.join(dirpath, n), root).replace(os.sep, "/"))
    return out


def snapshot(version_dir: str) -> tuple:
    try:
        m = version.manifest_of(version_dir)
    except (OSError, ValueError) as exc:
        return False, f"no readable manifest: {exc}"
    files = [f for f in files_of(version_dir) if f != version.MANIFEST]
    problems = []
    counted = {}
    for rel in files:
        top = rel.split("/")
        if any(seg in FACTORY for seg in top):
            problems.append(f"factory surface inside the version: {rel}")
        kind = paths.kind_of(rel)
        if not kind and not (len(top) == 2 and top[0] == paths.ROOT and top[1][:-5] in paths.EXTRA):
            problems.append(f"not one of the ten kinds: {rel}")
            continue
        name = kind or top[1][:-5]
        counted[name] = counted.get(name, 0) + 1
        try:
            with open(os.path.join(version_dir, rel), encoding="utf-8") as f:
                json.load(f)
        except (OSError, ValueError) as exc:
            problems.append(f"{rel} does not parse: {exc}")
    for kind, n in (m.get("written") or {}).items():
        if counted.get(kind, 0) != n:
            problems.append(f"manifest counts {n} {kind} file(s), the folder holds {counted.get(kind, 0)}")
    for kind, n in counted.items():
        if kind not in (m.get("written") or {}):
            problems.append(f"{n} {kind} file(s) on disk the manifest does not count")
    if m.get("files") != len(files):
        problems.append(f"manifest says {m.get('files')} files, the folder holds {len(files)}")
    if problems:
        return False, f"{len(problems)} problem(s): " + "; ".join(problems[:6])
    return True, f"{len(files)} files in {len(counted)} kinds agree with the manifest"


GATES = [("snapshot", snapshot)]


def run_all(version_dir: str, gates=None) -> list:
    """[(name, ok, line)], stopping at the first red."""
    out = []
    for name, fn in (gates or GATES):
        ok, line = fn(version_dir)
        out.append((name, ok, line))
        if not ok:
            break
    return out


# ── the four gates beside the snapshot gate ───────────────────────────────────
import re  # noqa: E402

from products.published_site import redact as R  # noqa: E402

#: address-shaped text: a street number and a street word, a box number, a rural delivery. The gate names the file
#: and the field a hit sits in, never the text (hard limit 11).
STREET = re.compile(r"\b\d{1,5}[A-Za-z]?(?:/\d{1,4})?\s+(?:[A-Z][^\W\d_'’\-]*[\w'’\-]*\s+){1,4}"
                    r"(?:Street|St|Road|Rd|Avenue|Ave|Drive|Dr|Place|Pl|Crescent|Cres|Lane|Ln|Terrace|Tce|Way|Highway|Hwy|Parade|Pde|"
                    r"Grove|Gr|Court|Ct|Close|Cl|Rise|Esplanade|Quay|Heights|Hts|Boulevard|Blvd)\b\.?(?:,|\s|$)")
BOX = re.compile(r"\b(?:P\.?\s?O\.?\s?Box|Private\s+Bag|RD\s?\d{1,2}\b|Rural\s+Delivery)\s*\d*", re.I)


def strings_of(obj, path=""):
    if isinstance(obj, str):
        yield path, obj
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from strings_of(v, f"{path}[{i}]")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            yield from strings_of(v, f"{path}.{k}" if path else k)


def payloads(version_dir: str):
    for rel in files_of(version_dir):
        if rel.endswith(".json") and rel != version.MANIFEST:
            with open(os.path.join(version_dir, rel), encoding="utf-8") as f:
                yield rel, json.load(f)


def addresses(version_dir: str, ctx=None) -> tuple:
    """No payload carries address-shaped text (hard limit 15: never shown or extractable)."""
    hits, looked = [], 0
    for rel, obj in payloads(version_dir):
        for field, s in strings_of(obj):
            looked += 1
            if len(s) < 8 or s.startswith(("data/", "http", "/assets")):
                continue
            if STREET.search(s) or BOX.search(s):
                hits.append(f"{rel} at {field}")
    if hits:
        return False, f"{len(hits)} address-shaped string(s) in the payloads: " + "; ".join(hits[:5]) + " (the text itself is not printed)"
    return True, f"{looked:,} strings read, none address-shaped"


def suppressed(version_dir: str, ctx=None) -> tuple:
    """No suppressed form appears on any surface."""
    forms = (ctx or {}).get("suppressed_forms") or []
    if not forms:
        return True, "no suppressed names in force (the list's view is not published yet; carded)"
    found = []
    for rel, obj in payloads(version_dir):
        n = R.find(obj, forms)
        if n:
            found.append(f"{rel} ({n})")
    if found:
        return False, f"{len(found)} file(s) still carry a suppressed form: " + "; ".join(found[:5])
    return True, f"{len(forms)} suppressed form(s) checked against every payload: none shown"


def donor_fold(version_dir: str, ctx=None) -> tuple:
    """One donor, one name, on every surface: every donor row a party page shows is on exactly one donor page,
    and no two donor pages share a name key."""
    by_ref, by_key, problems = {}, {}, []
    for rel, obj in payloads(version_dir):
        if paths.kind_of(rel) != "donor":
            continue
        nk = obj.get("name_key")
        if nk in by_key:
            problems.append(f"{rel} and {by_key[nk]} share the name key")
        by_key[nk] = rel
        for row in obj.get("history", []):
            if row["ref"] in by_ref:
                problems.append(f"{row['ref']} is on two donor pages")
            by_ref[row["ref"]] = rel
    rows_seen = 0
    for rel, obj in payloads(version_dir):
        if paths.kind_of(rel) == "subject" and obj.get("kind") == "party":
            for row in obj.get("donations_received", []) + obj.get("disclosures", []):
                rows_seen += 1
                if row["ref"] not in by_ref:
                    problems.append(f"{rel}: {row['ref']} has no donor page")
        if paths.kind_of(rel) in ("home", "pickers"):
            for d in obj.get("donors", []):
                if d.get("name_key") not in by_key:
                    problems.append(f"{rel}: donor {d.get('name_key')!r} has no page")
    if problems:
        return False, f"{len(problems)} problem(s): " + "; ".join(problems[:5])
    return True, f"{rows_seen:,} donor rows on party pages, each on exactly one of {len(by_key):,} donor pages"


def commission(version_dir: str, ctx=None) -> tuple:
    """A figure from outside the estate: the Commission's own published table of large donations, summed again
    by SQL through the connection (never through the figures' code path), equals what the version shows per
    party-year and for the open year."""
    conn = (ctx or {}).get("conn")
    if conn is None:
        return False, "no connection to read the Commission's table with; the gate cannot pass by default"
    try:
        with open(os.path.join(version_dir, paths.path("home")), encoding="utf-8") as f:
            home = json.load(f)
    except (OSError, ValueError) as exc:
        return False, f"no home file to check: {exc}"
    years = (ctx or {}).get("years") or []
    if not years:
        return False, "the window's years are not known to the gate"
    # a filing that an amended one on the same listing entry (the key without its `/2`) replaces is not money twice
    cur = conn.execute("select party, extract(year from coalesce(given_on, received_on))::int as y, sum(amount)::float, count(*) "
                       "from pub.disclosures d where withdrawn_on is null and coalesce(amendment, '') <> 'amendment withdrawn' "
                       "and extract(year from coalesce(given_on, received_on)) >= %s "
                       "and (amendment = 'amended' or not exists (select 1 from pub.disclosures a where a.amendment = 'amended' "
                       "and a.withdrawn_on is null and regexp_replace(a.key, '/[0-9]+$', '') = regexp_replace(d.key, '/[0-9]+$', ''))) "
                       "group by 1, 2", (years[0],))
    table = {(r[0], r[1]): (r[2] or 0.0, r[3]) for r in cur}
    shown = {}
    for p in home.get("parties", []):
        for y, v in (p.get("disclosed_by_year") or {}).items():
            shown[(p["party"], int(y))] = float(v or 0)
    diffs, equal = [], 0
    for key, (total, n) in table.items():
        if key[0] is None:
            continue
        mine = shown.get(key)
        if mine is None:
            diffs.append(f"{key[0]} {key[1]}: the Commission's table holds ${total:,.2f} ({n}), the version shows nothing")
        elif abs(mine - total) > 0.005:
            diffs.append(f"{key[0]} {key[1]}: version ${mine:,.2f}, the Commission's table ${total:,.2f}")
        else:
            equal += 1
    for key, mine in shown.items():
        if key not in table and mine:
            diffs.append(f"{key[0]} {key[1]}: version shows ${mine:,.2f}, the Commission's table has no row")
    open_year = home.get("recent_disclosures", {}).get("year")
    open_total = sum(t for (p, y), (t, n) in table.items() if y == open_year and p is not None)
    if abs(open_total - float(home.get("recent_disclosures", {}).get("total") or 0)) > 0.005:
        diffs.append(f"open year {open_year}: version ${home['recent_disclosures']['total']:,.2f}, the Commission's table ${open_total:,.2f}")
    unresolved = [k for k in table if k[0] is None]
    if diffs:
        return False, f"{len(diffs)} party-year(s) differ from the Commission's table ({equal} equal): " + "; ".join(diffs[:4])
    return True, f"{equal} party-years and the open year equal the Commission's table to the cent" + (f"; {len(unresolved)} year(s) of unresolved-party rows not shown" if unresolved else "")


#: the comparison's residence vocabulary (checks/comparison.py RESIDENCE_WORDS; a test holds the two equal): words that
#: mark where a person lives inside a filed name. The gate names the file and the field, never the text (hard limit 11)
RESIDENCE_WORDS = ("retirement village", "rest home", "resthome", "lifecare", "care home", "retirement")
#: the fields that carry a name or a form of one; a residence word in any of them is a red. The interests register's own
#: headings and declaration text ("retirement schemes") are the register's words, not a name, and are not among them
NAME_FIELDS = {"name", "name_key", "spellings", "donor", "donor_filed", "donor_name", "n", "a", "name_forms", "display", "candidate", "subject"}
#: the field a name_key sits beside, first found
DISPLAY_FIELDS = ("name", "display", "candidate", "subject", "member_as_printed")


def _words(s: str) -> set:
    return set(paths.name_key(s).split())


def _key_faults(obj, rel: str, field: str, out: list) -> None:
    if isinstance(obj, dict):
        nk = obj.get("name_key")
        if isinstance(nk, str) and nk and not nk.startswith("filed:"):
            disp = next((obj[f] for f in DISPLAY_FIELDS if isinstance(obj.get(f), str) and obj.get(f)), None)
            if disp is None:
                out.append(f"{rel} at {field or '.'}: a name_key with no name beside it")
            elif _words(nk) - _words(disp):
                out.append(f"{rel} at {field or '.'}.name_key: {len(_words(nk) - _words(disp))} word(s) the name lacks")
        for k, v in obj.items():
            _key_faults(v, rel, f"{field}.{k}" if field else k, out)
    elif isinstance(obj, list):
        for v in obj:
            _key_faults(v, rel, f"{field}[]", out)


def _residence_faults(obj, rel: str, field: str, leaf: str, out: list) -> None:
    if isinstance(obj, str):
        if leaf in NAME_FIELDS and any(w in obj.lower() for w in RESIDENCE_WORDS):
            out.append(f"{rel} at {field}: a residence word in a name field")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _residence_faults(v, rel, f"{field}.{k}" if field else k, k, out)
    elif isinstance(obj, list):
        for v in obj:
            _residence_faults(v, rel, f"{field}[]", leaf, out)


def name_keys(version_dir: str, ctx=None) -> tuple:
    """Every published key is the name's own (hard limit 15; the card
    a-donor-name-key-on-the-rebuilt-site-carries-a-residence-fragment): a
    `name_key` carries no token the name beside it lacks, and no name field
    and no file path carries a residence word. The links' reading of a filed
    cell is never a field here, so what the cell carried cannot leak as a key."""
    faults, keys, strings = [], 0, 0
    for rel, obj in payloads(version_dir):
        if any(w in rel.lower().replace("-", " ") for w in RESIDENCE_WORDS):
            faults.append(f"{rel}: a residence word in the path")
        _key_faults(obj, rel, "", faults)
        _residence_faults(obj, rel, "", "", faults)
        for field, _s in strings_of(obj):
            strings += 1
            keys += field.endswith("name_key")
    if faults:
        return False, f"{len(faults)} key or name fault(s): " + "; ".join(faults[:5]) + " (the text itself is not printed)"
    return True, f"{keys:,} keys match the name beside them; {strings:,} strings, no residence word in a name field or a path"


def donor_rows_of(version_dir: str) -> tuple:
    """(donor pages, {cited row: (amount, the amount counted)}, [pages whose printed total is not their counted rows' sum])."""
    pages, rows, off = 0, {}, []
    for rel, obj in payloads(version_dir):
        if paths.kind_of(rel) != "donor":
            continue
        pages += 1
        counted = 0.0
        for r in obj.get("history") or []:
            amount = float(r.get("amount") or 0)
            # a disclosure the return came to cover is sighted, not lost: the return's own row carries the money
            kept = amount if r.get("counts") or r.get("source") == "disclosure" else 0.0
            was = rows.get(r["ref"], (0.0, 0.0))
            rows[r["ref"]] = (was[0] + amount, was[1] + kept)
            counted += amount if r.get("counts") else 0.0
        total = float((obj.get("totals") or {}).get("total") or 0)
        if abs(total - counted) > 0.005:
            off.append(f"{rel} prints ${total:,.2f}, its counted rows sum to ${counted:,.2f}")
    return pages, rows, off


def compare(version_dir: str, ctx=None) -> tuple:
    """The before-and-after arm (4.4): against the last accepted version, by cited row and never by page key, so a
    donor fold, a rename or a key change is not a fall and a vanished row is. A row that is gone, whose amount fell
    or that is no longer counted is a red unless the build was told to allow a drop; a page whose total is not its
    own rows' sum is a red always, as the rows then do not speak for the totals. The 2026-10-03 shape: $8,024,342
    across 110 donors, every gate green because every gate read one artefact."""
    prev = (ctx or {}).get("previous")
    if not prev:
        return True, "no earlier version to compare against"
    (pages_o, o, _), (pages_n, n, off) = donor_rows_of(prev), donor_rows_of(version_dir)
    if not o or not n:
        return False, f"comparison impossible: {len(o)} cited donor row(s) before, {len(n)} now; an empty side passes anything"
    if off:
        return False, f"{len(off)} donor page(s) total other than their rows: " + "; ".join(off[:3])
    gone = {k: v for k, v in o.items() if k not in n}
    fell = {k: (v, n[k]) for k, v in o.items() if k in n and (n[k][0] < v[0] - 0.005 or n[k][1] < v[1] - 0.005)}
    lost = sum(v[0] for v in gone.values()) + sum(max(a[0] - b[0], a[1] - b[1]) for a, b in fell.values())
    line = (f"{pages_o:,} → {pages_n:,} donor pages; {len(o):,} → {len(n):,} cited rows; {len(gone)} row(s) gone, {len(fell)} fell "
            f"(${lost:,.2f} in all), {len(set(n) - set(o))} new")
    if (gone or fell) and not (ctx or {}).get("allow_drop"):
        return False, line + " — a fall is refused unless the build is told --allow-drop for a recorded correction: " + ", ".join(sorted([*gone, *fell])[:3])
    return True, line + (" (--allow-drop)" if gone or fell else "")


def statements(version_dir: str, ctx=None) -> tuple:
    """The party-finance lane's statements, re-counted by SQL through the connection: every party page lists as
    many statements in the window as pub.party_financial_statements holds for its key, and the income figures it
    shows sum to what pub.party_statement_figures holds (current rows). A page that lists a statement the lane
    does not hold, or hides one it does, is a red."""
    conn = (ctx or {}).get("conn")
    years = (ctx or {}).get("years") or []
    if conn is None or not years:
        return False, "no connection or no window to re-count the statements with; the gate cannot pass by default"
    cur = conn.execute("select s.party, count(*), coalesce(sum(f.amount), 0)::float from pub.party_financial_statements s "
                       "left join pub.party_statement_figures f on f.roster_row = s.key and f.current and f.figure = 'income' "
                       "where s.filed_year >= %s group by 1", (years[0],))
    table = {r[0]: (int(r[1]), float(r[2] or 0)) for r in cur}
    shown = {}
    for rel, obj in payloads(version_dir):
        if paths.kind_of(rel) == "subject" and obj.get("kind") == "party":
            fin = obj.get("financials")
            if isinstance(fin, list):
                shown[obj.get("key")] = (len(fin), sum(float((st.get("figures") or {}).get("income", {}).get("amount") or 0) for st in fin))
    diffs, equal = [], 0
    for key, (n, income) in table.items():
        mine = shown.get(key)
        if mine is None:
            diffs.append(f"{key}: the lane holds {n} statement(s), no party page lists them")
        elif mine[0] != n or abs(mine[1] - income) > 0.005:
            diffs.append(f"{key}: page lists {mine[0]} statement(s) with income ${mine[1]:,.2f}, the lane holds {n} with ${income:,.2f}")
        else:
            equal += 1
    for key, (n, income) in shown.items():
        if key not in table and n:
            diffs.append(f"{key}: page lists {n} statement(s) the lane does not hold")
    if diffs:
        return False, f"{len(diffs)} party(ies) differ from pub.party_financial_statements ({equal} equal): " + "; ".join(diffs[:4])
    return True, f"{equal} parties' statements and income figures equal the lane's tables; {sum(1 for n, _ in shown.values() if not n)} page(s) list none"


def candidate_money(version_dir: str, ctx=None) -> tuple:
    """The second figure from outside the estate: the Commission's own candidate-returns table (commission_donations,
    carried by the candidate-returns lane beside its reading), re-summed by SQL per year and electorate over the
    current returns, equals what each electorate page shows for the race: the joined candidates' declared total
    plus the returns the page counts apart as not joined. A return dropped or double-joined is a red."""
    conn = (ctx or {}).get("conn")
    years = (ctx or {}).get("years") or []
    if conn is None or not years:
        return False, "no connection or no window to re-sum the Commission's candidate figures with; the gate cannot pass by default"
    cur = conn.execute("select year, electorate, sum(coalesce(commission_donations, donations))::float, count(*) from pub.candidate_return_totals "
                       "where replaced_by is null and coalesce(status, '') <> 'replaced' and year >= %s group by 1, 2", (years[0],))
    table = {}
    for r in cur:
        table[(int(r[0]), _fold(r[1]))] = (float(r[2] or 0), int(r[3]))
    shown = {}
    for rel, obj in payloads(version_dir):
        if paths.kind_of(rel) != "electorate":
            continue
        for race in obj.get("races") or []:
            if race.get("kind") != "general":
                continue
            nj = race.get("returns_not_joined") or {}
            key = (int(race["year"]), _fold(obj.get("electorate")))
            shown[key] = (float(race.get("declared_total") or 0) + float(nj.get("declared") or 0), int(race.get("returns_held") or 0) + int(nj.get("n") or 0))
        for u in (obj.get("returns_for_contests_not_held") or {}).get("rows") or []:
            key = (int(u["year"]), _fold(obj.get("electorate")))
            t, n = shown.get(key, (0.0, 0))
            shown[key] = (t + float(u.get("declared") or 0), n + 1)
    diffs, equal = [], 0
    for key, (total, n) in table.items():
        mine = shown.get(key)
        if mine is None:
            diffs.append(f"{key[1]} {key[0]}: the Commission's table holds {n} return(s), ${total:,.2f}; no electorate page shows the race")
        elif mine[1] != n or abs(mine[0] - total) > 0.005:
            diffs.append(f"{key[1]} {key[0]}: page shows {mine[1]} return(s), ${mine[0]:,.2f}; the table {n}, ${total:,.2f}")
        else:
            equal += 1
    for key, (total, n) in shown.items():
        if key not in table and n:
            diffs.append(f"{key[1]} {key[0]}: page shows {n} return(s) the table does not hold")
    if diffs:
        return False, f"{len(diffs)} race(s) differ from the Commission's candidate table ({equal} equal): " + "; ".join(diffs[:4])
    unjoined = (ctx or {}).get("candidate_returns_unjoined")
    return True, f"{equal} races equal the Commission's candidate-returns table to the cent" + (f"; {unjoined} return(s) shown apart as not joined" if unjoined else "")


def _fold(s) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", str(s or ""))
    return re.sub(r"[^a-z0-9]+", " ", "".join(ch for ch in t if not unicodedata.combining(ch)).lower()).strip()


GATES = [("snapshot", snapshot), ("addresses", addresses), ("suppressed", suppressed), ("name-keys", name_keys), ("donor-fold", donor_fold),
         ("commission", commission), ("statements", statements), ("candidate-money", candidate_money), ("compare", compare)]


def run_all(version_dir: str, gates=None, ctx=None) -> list:  # noqa: F811 — the full list replaces the first definition
    out = []
    for name, fn in (gates or GATES):
        try:
            ok, line = fn(version_dir, ctx) if fn.__code__.co_argcount > 1 else fn(version_dir)
        except Exception as exc:  # noqa: BLE001 — a crashed gate is a red gate
            ok, line = False, f"the gate crashed: {type(exc).__name__}: {exc}"
        out.append((name, ok, line))
        if not ok:
            break
    return out
