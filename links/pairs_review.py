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


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    builders = {"same-body": build_same_body, "joint-lines": build_joint, "candidate-forms": build_candidate_forms,
                "supplier-numbers": build_supplier_numbers}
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
