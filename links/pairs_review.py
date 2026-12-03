"""Two review sets for the board's review tab (Arthur, 30 November 2026: "this needs to go into a new kind of review";
"yes" to twenty joint lines).

    python -m links.pairs_review same-body      same-body-1: charity rows that carry one NZBN, one body or two?
    python -m links.pairs_review joint-lines    joint-lines-1: twenty "A & B" party lines, does the split name each person?
    python -m links.pairs_review candidate-forms   candidate-forms-1: twenty candidates printed two ways, one person?
    python -m links.pairs_review supplier-numbers  supplier-numbers-1: twenty contract suppliers and the company their number names

SAME BODY. 956 NZBNs are each on two or more charity rows. The links fold them all into one body (commit 881de08), a rule
no ruling is recorded for. Most are a re-registration under one name; the cards are the doubtful ones: the names differ, or
two rows were registered at once. Not applied: what Arthur answers decides the rule, or marks the groups it is wrong for.

JOINT LINES. `keys.names.joint_parts` over the court, Commerce Commission, WorkSafe and overseas investment parties (FMA has
none). Ruling 73 joins a joint line to each person it names, for donors; this measures it for these views. Since 30 November
such a line is keyed to nobody.

No address is read. A withheld, anonymised or suppressed name is never a card."""
from __future__ import annotations

import difflib
import json
import random
import sys
from pathlib import Path

REVIEW = Path("/home/user/querynzv4-work/live/review")
BAD = {"key": "bad", "label": "Bad question"}
SAME_BODY = [{"key": "one", "label": "One body"}, {"key": "two", "label": "Two bodies"}, {"key": "unsure", "label": "Can't tell"}, BAD]
JOINT = [{"key": "yes", "label": "Yes, these people, each whole"}, {"key": "no", "label": "No"},
         {"key": "unsure", "label": "Can't tell"}, BAD]
PER_VIEW = {"court_judgment_parties": 8, "overseas_investment_parties": 6, "commerce_commission_parties": 5, "worksafe_parties": 1}


#: the pair the card two-charity-rows-carry-one-nzbn raised, always the first card
NAMED = "CC58580"


def alike(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, (a or "").lower(), (b or "").lower()).ratio()


def doubtful(rows: list) -> str:
    """Why a group of charity rows (dicts with name, registered_on, deregistered_on; oldest first) is a card, or ''."""
    why = []
    if any(alike(rows[i]["name"], rows[i + 1]["name"]) < 0.7 for i in range(len(rows) - 1)):
        why.append("the names differ")
    if any(a["deregistered_on"] is None or b["registered_on"] < a["deregistered_on"] for a, b in zip(rows, rows[1:])
           if b["registered_on"]):
        why.append("registered at the same time")
    return " and ".join(why)


def same_body_question(n: int, nzbn: str, rows: list, shared: int, why: str) -> dict:
    ctx = []
    for r in rows:
        ctx += [{"text": f"{r['number']}  "}, {"text": r["name"], "mark": "who"},
                {"text": f"\n  {r['status']}; registered {r['registered_on'] or '?'}"
                         f"{', deregistered ' + str(r['deregistered_on']) if r['deregistered_on'] else ''}"
                         f"; {r['legal_structure'] or 'no structure given'}; {r['main_sector'] or 'no sector given'}"
                         f"; {r['officers']} officers listed\n"}]
    ctx.append({"text": f"Officer names on more than one of these rows: {shared}"})
    return {"id": nzbn, "kind": "same-body", "label": "Same body?", "article": None,
            "ask": [{"text": f"{len(rows)} charity rows carry the NZBN {nzbn} ({why}).\nOne body, or two?"}],
            "context": ctx, "choices": SAME_BODY, "sides": {"rule": "one"}}


def joint_question(n: int, view: str, key: str, name: str, parts: tuple, lines: list) -> dict:
    ctx = [{"text": "As printed: "}, {"text": name, "mark": "who"}, {"text": "\n"}]
    ctx += [{"text": f"{a}: {b}\n"} for a, b in lines if b]
    return {"id": f"{n:02d}", "kind": "joint", "label": "Joint line", "article": None,
            "ask": [{"text": "Does this line name these people, each whole? "}, {"text": "  |  ".join(parts), "mark": "role"}],
            "context": ctx, "choices": JOINT, "sides": {"rule": "yes"}, "row": f"{view}:{key}"}


def write(name: str, title: str, about: str, qs: list) -> Path:
    out = REVIEW / f"{name}.json"
    out.write_text(json.dumps({"set": name, "title": title, "about": about, "made_by": "links.pairs_review", "articles": {},
                               "questions": qs}, ensure_ascii=False, indent=1))
    return out


def build_same_body(conn, log=print) -> Path:
    groups: dict = {}
    for nzbn, number, name, status, reg, dereg, legal, sector in conn.execute(
            "SELECT nzbn, number, name, status, registered_on, deregistered_on, legal_structure, main_sector FROM pub.charities "
            "WHERE nzbn IN (SELECT nzbn FROM pub.charities WHERE nzbn IS NOT NULL AND nzbn !~ '^0+$' GROUP BY 1 HAVING count(*) > 1) "
            "ORDER BY registered_on NULLS LAST, number").fetchall():
        groups.setdefault(nzbn, []).append({"number": number, "name": name, "status": status, "registered_on": reg,
                                            "deregistered_on": dereg, "legal_structure": legal, "main_sector": sector})
    cards = [(nzbn, rows, why) for nzbn, rows in groups.items()
             if (why := doubtful(rows) or ("the pair first raised" if any(r["number"] == NAMED for r in rows) else ""))]
    people: dict = {}
    for key, full in conn.execute("SELECT charity_key, lower(full_name) FROM pub.charity_officers WHERE NOT coalesce(suppressed, false) "
                                  "AND full_name IS NOT NULL").fetchall():
        people.setdefault(key.rsplit("/", 1)[-1], set()).add(full)
    qs = []
    cards.sort(key=lambda c: (not any(r["number"] == NAMED for r in c[1]), min(alike(a["name"], b["name"]) for a, b in zip(c[1], c[1][1:]))))
    for i, (nzbn, rows, why) in enumerate(cards):
        sets = [people.get(r["number"], set()) for r in rows]
        for r, s in zip(rows, sets):
            r["officers"] = len(s)
        shared = len({p for j, s in enumerate(sets) for p in s if any(p in t for k, t in enumerate(sets) if k != j)})
        qs.append(same_body_question(i, nzbn, rows, shared, why))
    out = write("same-body-1", "One body or two?",
                f"Charity rows that carry one NZBN. {len(groups)} NZBNs are on two or more rows and the links fold each into one body; "
                f"these {len(qs)} are the doubtful ones (names differ, or registered at the same time).", qs)
    log(f"{out}: {len(qs)} of {len(groups)} groups")
    return out


SOURCES = {
    "court_judgment_parties":
        "SELECT p.key, p.name, p.role, p.citation, j.court_name, p.judgment_date::text FROM pub.court_judgment_parties p "
        "JOIN pub.court_judgments j ON j.key = p.judgment WHERE NOT p.withheld AND NOT p.anonymised "
        "AND coalesce(j.names_withheld::text, '') IN ('', '0', 'false') AND coalesce(j.suppression::text, '') IN ('', 'false', 'none')",
    "commerce_commission_parties":
        "SELECT p.key, p.name, 'party', c.case_number, c.kind, p.action_on::text FROM pub.commerce_commission_parties p "
        "LEFT JOIN pub.commerce_commission_cases c ON c.key = p.case_key WHERE NOT coalesce(p.withheld, false)",
    "worksafe_parties":
        "SELECT p.key, p.name, 'party', p.named_in, NULL, p.action_on::text FROM pub.worksafe_parties p WHERE NOT coalesce(p.withheld, false)",
    "overseas_investment_parties":
        "SELECT p.key, p.name, p.role, d.case_number, d.outcome, p.decided_on::text FROM pub.overseas_investment_parties p "
        "LEFT JOIN pub.overseas_investment_decisions d ON d.key = p.decision_key WHERE NOT coalesce(p.withheld, false)"}


def build_joint(conn, log=print) -> Path:
    from keys import names as kn
    random.seed(30)
    qs = []
    for view, want in PER_VIEW.items():
        rows = [r for r in conn.execute(SOURCES[view]).fetchall()
                if r[1] and kn.name_kind(r[1]) == "person" and kn.is_joint_name(r[1]) is True and len(kn.joint_parts(r[1])) > 1]
        rows.sort()
        seen, pick = set(), []
        for r in random.sample(rows, len(rows)):
            if r[1].lower() not in seen and len(pick) < want:
                seen.add(r[1].lower())
                pick.append(r)
        log(f"{view}: {len(rows)} joint lines, {len(pick)} drawn")
        for key, name, role, ref, what, on in pick:
            qs.append(joint_question(len(qs) + 1, view, key, name, kn.joint_parts(name),
                                     [("Register", view), ("Role", role), ("Case", ref), ("Court or kind", what), ("Date", on)]))
    return write("joint-lines-1", "Joint lines: two people on one line",
                 "A party line of two people split into each (ruling 73's rule, for donors, tried on four more views). Twenty lines.", qs)


def _pick(items: list, n: int, seed: str) -> list:
    rnd = random.Random(seed)
    return items if len(items) <= n else rnd.sample(items, n)


CHOICES_ONE = [{"key": "yes", "label": "Yes, one"}, {"key": "no", "label": "No, two"}, {"key": "unsure", "label": "Can't tell"}, BAD]


def build_candidate_forms(conn, log=print) -> Path:
    """The links structure card's third question (Arthur, 2 December 2026: "test"): one candidate under two printings of
    their name, one person? The pairs of `candidate-name-form@1` whose printings differ."""
    rows = conn.execute("SELECT link_id, evidence FROM links.links WHERE rule = 'candidate-name-form@1' "
                        "AND NOT (evidence->>'same_printing')::boolean ORDER BY link_id").fetchall()
    qs = []
    for i, (lid, ev) in enumerate(_pick(rows, 20, "candidate-forms-1"), 1):
        a, b = ev["as_filed"]
        qs.append({"id": f"{i:02d}", "kind": "candidate-form", "label": "One candidate?", "article": None,
                   "ask": [{"text": "Are these two printings one person? "}, {"text": f"{a}  |  {b}", "mark": "who"}],
                   "context": [{"text": f"Party: {ev['party']}\n"},
                               {"text": f"{ev['elections'][0]}, {(ev['electorates'][0] or 'list only').split('/')[-1]}: {a}\n"},
                               {"text": f"{ev['elections'][1]}, {(ev['electorates'][1] or 'list only').split('/')[-1]}: {b}\n"}],
                   "choices": CHOICES_ONE, "sides": {"rule": "yes"}, "row": f"links.links:{lid}"})
    out = write("candidate-forms-1", "One candidate, two printings",
                f"The links structure card's third question: one candidate under two printings of their name. Twenty of the "
                f"{len(rows)} pairs the rule finds across elections for one party.", qs)
    log(f"{out}: {len(qs)} cards")
    return out


def build_supplier_numbers(conn, log=print) -> Path:
    """The GETS card: a contract supplier's published 'NZBN' that is a company number. Half where the names agree on the
    card's crude test (the first six letters), half where they do not."""
    rows = conn.execute("""
        SELECT DISTINCT ON (s.business_name, s.nzbn_as_published) s.key, s.business_name, s.nzbn_as_published, s.posting_agency,
               s.awarded_on, c.number, c.name, c.status, c.registered_on
        FROM pub.award_suppliers s JOIN pub.companies c ON c.number = btrim(s.nzbn_as_published) AND c.in_latest
        WHERE btrim(s.nzbn_as_published) ~ '^[0-9]{5,7}$'
        ORDER BY s.business_name, s.nzbn_as_published, s.awarded_on DESC NULLS LAST""").fetchall()
    head = lambda x: "".join(ch for ch in (x or "").lower() if ch.isalnum())[:6]
    agree = [r for r in rows if head(r[1]) == head(r[6])]
    differ = [r for r in rows if head(r[1]) != head(r[6])]
    picked = _pick(agree, 10, "supplier-numbers-1a") + _pick(differ, 10, "supplier-numbers-1b")
    qs = []
    for i, (key, supplier, num, agency, awarded, cnum, cname, status, reg) in enumerate(picked, 1):
        qs.append({"id": f"{i:02d}", "kind": "supplier-number", "label": "Supplier and company", "article": None,
                   "ask": [{"text": "Is this supplier this company? "}, {"text": f"{supplier}  |  {cname}", "mark": "who"}],
                   "context": [{"text": f"Supplier as published: {supplier}, number given as {num}\n"},
                               {"text": f"Awarded by: {agency or '-'} on {awarded or '-'}\n"},
                               {"text": f"Company number {cnum}: {cname} ({status}, registered {reg or '-'})\n"},
                               {"text": "First six letters " + ("agree" if head(supplier) == head(cname) else "differ") + "\n"}],
                   "choices": CHOICES_ONE, "sides": {"rule": "yes"}, "row": key})
    out = write("supplier-numbers-1", "Supplier numbers",
                f"Contract suppliers whose published 'NZBN' is a company number: is the supplier that company? Ten where the "
                f"names agree, ten where they differ, of {len(agree)} and {len(differ)}.", qs)
    log(f"{out}: {len(qs)} cards")
    return out


_SUFFIX = __import__("re").compile(r"\b(limited|ltd|incorporated|inc|trust|the|nz|new zealand)\b")


def _core(name: str) -> str:
    """A name for a match: before any 't/a', lower case, letters and digits, legal endings and 'the' dropped."""
    import re
    n = re.split(r"\bt/a\b|\btrading as\b", (name or "").lower())[0]
    return " ".join(_SUFFIX.sub(" ", re.sub(r"[^a-z0-9]+", " ", n)).split())


def _entity_names(doc: str) -> list:
    """Every company name the register's stored answer for a company mentions (holders, past holders, related
    entities): the values of its entityName and currentEntityName fields only, never an address or a person's field."""
    if not doc:
        return []
    try:
        from support.docstore.landing import read_bytes
        data = json.loads(read_bytes(doc).decode("utf-8", "replace"))
    except Exception:
        return []
    out = []

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("entityName", "currentEntityName") and isinstance(v, str) and v not in out:
                    out.append(v)
                else:
                    walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(data)
    return out


def build_supplier_numbers2(conn, log=print) -> Path:
    """supplier-numbers-2 (Arthur, 3 December 2026, of set 1: "I cant review these with the information offered"): the same
    question with the evidence to answer it. Each card opens an article holding the award notice and every supplier it
    names, the company of the number (name, type, status, dates, NZBN, registered office as filed, directors on the
    award day), the company names its register record mentions (holders and past holders), every other company whose
    name is the supplier's, and what is not held (former names: the register's answer we keep carries none)."""
    import re
    rows = conn.execute("""
        SELECT DISTINCT ON (s.business_name, s.nzbn_as_published) s.key, s.notice_key, s.business_name, s.nzbn_as_published,
               s.posting_agency, s.awarded_on, c.key, c.number, c.name, c.status, c.registered_on, c.removed_on, c.entity_type, c.nzbn
        FROM pub.award_suppliers s JOIN pub.companies c ON c.number = btrim(s.nzbn_as_published) AND c.in_latest
        WHERE btrim(s.nzbn_as_published) ~ '^[0-9]{5,7}$'
        ORDER BY s.business_name, s.nzbn_as_published, s.awarded_on DESC NULLS LAST""").fetchall()
    head = lambda x: "".join(ch for ch in (x or "").lower() if ch.isalnum())[:6]
    agree = [r for r in rows if head(r[2]) == head(r[8])]
    differ = [r for r in rows if head(r[2]) != head(r[8])]
    picked = _pick(agree, 10, "supplier-numbers-1a") + _pick(differ, 10, "supplier-numbers-1b")   # set 1's twenty, as Arthur saw them
    qs, arts = [], {}
    for i, (key, notice, supplier, num, agency, awarded, ckey, cnum, cname, status, reg, removed, etype, nzbn) in enumerate(picked, 1):
        aid = f"{i:02d}"
        n = conn.execute("SELECT title, department, rfx_type, value_nzd, awarded_amount_as_published, categories, regions "
                         "FROM pub.award_notices WHERE key = %s", (notice,)).fetchone()
        others = conn.execute("SELECT business_name, nzbn_as_published FROM pub.award_suppliers WHERE notice_key = %s "
                              "AND key <> %s ORDER BY 1", (notice, key)).fetchall()
        office = conn.execute("SELECT line_1, line_2, line_3, line_4, postcode, started_on FROM pub.company_addresses "
                              "WHERE entity_key = %s AND kind ILIKE 'registered%%' AND in_latest ORDER BY started_on DESC NULLS LAST "
                              "LIMIT 1", (ckey,)).fetchone()
        dirs = conn.execute("SELECT full_name, appointed_on, ended_on FROM pub.directors WHERE entity_key = %s "
                            "AND NOT coalesce(suppressed, false) ORDER BY appointed_on NULLS LAST LIMIT 12", (ckey,)).fetchall()
        on_day = lambda a, e: (a is None or not awarded or a <= awarded) and (e is None or not awarded or e >= awarded)
        doc = (conn.execute("SELECT document FROM pub.company_lookups WHERE entity_key = %s ORDER BY asked_at DESC NULLS LAST "
                            "LIMIT 1", (ckey,)).fetchone() or [None])[0]
        related = [x for x in _entity_names(doc) if _core(x) != _core(cname) and not x.startswith(f"{cnum} - ")][:12]
        core = _core(supplier)
        same = conn.execute("SELECT number, name, status, registered_on, removed_on FROM pub.companies WHERE in_latest "
                            "AND number <> %s AND lower(name) LIKE %s ORDER BY registered_on LIMIT 40",
                            (cnum, "%" + core.split()[0] + "%" if core else "%%")).fetchall() if core else []
        same = [x for x in same if _core(x[1]) == core][:8]
        word = (core.split() or [""])[0]
        hit = [x for x in related if word and re.search(r"\b" + re.escape(word) + r"\b", x, re.I)]
        lines = [f"THE AWARD (GETS notice {notice})",
                 f"Title: {n[0] if n else '-'}", f"Awarded by: {agency or '-'}{' (' + n[1] + ')' if n and n[1] else ''} on {awarded or '-'}",
                 f"Type: {n[2] if n else '-'}; value: {n[3] if n and n[3] is not None else (n[4] if n else '-') or '-'}",
                 f"Categories: {n[5] if n else '-'}; regions: {n[6] if n else '-'}",
                 f"Supplier as published: {supplier}; number given as {num}",
                 "Other suppliers on this notice: " + ("; ".join(f"{a} ({b or 'no number'})" for a, b in others) or "none"),
                 "", f"THE COMPANY OF NUMBER {cnum}",
                 f"Name now: {cname}; {etype or '-'}; {status}; registered {reg or '-'}" + (f"; removed {removed}" if removed else "")
                 + f"; NZBN {nzbn or '-'}",
                 "Registered office (as filed): " + (", ".join(x for x in office[:5] if x) + (f" (from {office[5]})" if office[5] else "") if office else "not held"),
                 "Directors held (* = in office on the award day): " + ("; ".join(f"{'*' if on_day(b, e) else ''}{a} ({b or '-'} to {e or 'now'})" for a, b, e in dirs) or "none held"),
                 "Former names: not held (the register's answer we keep carries none)",
                 "Company names its register record mentions: " + ("; ".join(related) or "none"),
                 ("  of which share the supplier's first word '" + word + "': " + "; ".join(hit)) if hit else "",
                 "", "OTHER COMPANIES WITH THE SUPPLIER'S NAME",
                 "; ".join(f"{a} {b} ({c}, registered {d or '-'}{', removed ' + str(e) if e else ''})" for a, b, c, d, e in same) or "none found"]
        arts[aid] = {"title": f"{supplier} | {cname}", "site": "", "date": str(awarded or ""), "body": "\n".join(x for x in lines if x is not None), "tags": []}
        qs.append({"id": aid, "kind": "supplier-number", "label": "Supplier and company", "article": aid,
                   "ask": [{"text": "The supplier on this contract award, "}, {"text": supplier, "mark": "who"},
                           {"text": f", gave the number {num}. Is it company {cnum}, "}, {"text": cname, "mark": "role"},
                           {"text": "? The article holds the award, the company's record and every other company of the supplier's name."}],
                   "context": [{"text": f"Company {cnum}: {cname}, {status}, registered {reg or '-'}\n"},
                               {"text": ("Its record mentions: " + "; ".join(hit) + "\n") if hit else ""},
                               {"text": ("Other companies of the supplier's name: " + "; ".join(f"{a} {b} ({c})" for a, b, c, d, e in same) + "\n") if same else "No other company has the supplier's name\n"}],
                   "choices": CHOICES_ONE, "sides": {"rule": "yes"}, "row": key})
    out = REVIEW / "supplier-numbers-2.json"
    out.write_text(json.dumps({"set": "supplier-numbers-2", "title": "Supplier numbers (with the evidence)",
                               "about": "Contract suppliers whose published 'NZBN' is a company number: is the supplier that company? "
                                        f"Each card opens the award and the company's record. Ten where the names agree, ten where they differ, of {len(agree)} and {len(differ)}. "
                                        "Set 1 was retired: its cards did not carry enough to answer (Arthur, 3 December 2026).",
                               "made_by": "links.pairs_review", "articles": arts, "questions": qs}, ensure_ascii=False, indent=1))
    log(f"{out}: {len(qs)} cards")
    return out


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    builders = {"same-body": build_same_body, "joint-lines": build_joint, "candidate-forms": build_candidate_forms,
                "supplier-numbers": build_supplier_numbers,
                "supplier-numbers-2": build_supplier_numbers2}
    if argv[:1] not in [[k] for k in builders]:
        print(__doc__)
        return 2
    from support import db
    with db.connect(db.READ_KEY, "querynz_v4") as conn:
        conn.execute("SET statement_timeout = '300s'")
        builders[argv[0]](conn)
    return 0


if __name__ == "__main__":
    sys.exit(main())
