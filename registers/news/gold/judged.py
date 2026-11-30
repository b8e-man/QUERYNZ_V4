"""The golden sample's judged items: every point Arthur judged the model right on, with no note, kept as a gold item
(Arthur, 30 November 2026: "The ones judged correct that dont have notes should find their way into the golden
sample").

    python -m products.board.review --export SET ...      (the board's answers, written out; a lane never reads the board)
    python -m registers.news.gold.judged                  rebuild registers/news/gold/judged.jsonl, print counts

The hand labels (labels/<article>.json) are whole articles: every entity, role and quote in it. A judged item is one
point: this role, this quote's speaker, this tone, this office, these subjects, judged right. The two are kept apart
so a scorer never reads a judged article as fully labelled.

Right means Arthur's answer is the model's own answer (the set's `sides.model`), "right" on an offices card, or "yes"
on a rule card (`sides.rule`). A note means the answer carries a qualification, so the item stays out; the board's
own "carried from ..." line is not a note of Arthur's. An office claim carried from set to set is one item, under its
newest set. Name-form cards are judgments of a filing, not of a reading, and are left out.

Each line: set, question id, article, kind, the model's answer, Arthur's choice, the card's ask and context exactly as
he saw them (the masked text `sample.show` gives: no street address). Regenerable from the review sets and the
exported answers; Arthur's answers themselves live in the board and its exports, never only here.
"""
from __future__ import annotations

import glob
import json
import os
import sys
from collections import Counter
from pathlib import Path

REVIEW = "/home/user/querynzv4-work/live/review"
ANSWERS = os.path.join(REVIEW, "answers")
OUT = Path(__file__).resolve().parent / "judged.jsonl"
#: the sets whose cards judge a news reading (name-forms-1 judges a filing)
SETS = ("news-gold-", "news-offices-", "news-subjects-", "office-rule-")


def is_note(note: str) -> bool:
    """Arthur's own note, not the board's carry-over line."""
    note = (note or "").strip()
    return bool(note) and not note.startswith("carried from ")


def is_right(q: dict, choice: str) -> bool:
    sides = q.get("sides") or {}
    if choice == "right":
        return True
    if "model" in sides:
        return choice == sides["model"]
    return sides.get("rule") == "yes" and choice == "yes"


def questions(root: str = REVIEW) -> dict:
    """{set: {question id: card}} from every review set file, live, done or retired; the first file a card is met in
    keeps it (the live folder before done/ and the retired folder)."""
    files = sorted(glob.glob(os.path.join(root, "*.json")))
    files += sorted(glob.glob(os.path.join(root, "done", "*.json")))
    files += sorted(glob.glob(os.path.join(os.path.dirname(root), "review-retired", "*.json")))
    out: dict = {}
    for f in files:
        try:
            d = json.load(open(f, encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(d, dict) or not str(d.get("set", "")).startswith(SETS):
            continue
        for q in d.get("questions") or []:
            out.setdefault(d["set"], {}).setdefault(q["id"], q)
    return out


def answers(root: str = ANSWERS) -> dict:
    out = {}
    for f in sorted(glob.glob(os.path.join(root, "*.json"))):
        name = os.path.basename(f)[:-5]
        if name.startswith(SETS):
            out[name] = json.load(open(f, encoding="utf-8"))
    return out


def _order(name: str):
    head, _, tail = name.rpartition("-")
    digits = "".join(ch for ch in tail if ch.isdigit())
    return (head, int(digits or 0), tail)


def build(qs: dict, ans: dict):
    """(items, counts): the judged-right items, one per point, and per set what was answered, right, noted, missing."""
    counts: dict = {}
    by_key: dict = {}
    for name in sorted(ans, key=_order):
        c = counts.setdefault(name, Counter())
        for qid, a in ans[name].items():
            c["answered"] += 1
            q = qs.get(name, {}).get(qid)
            if q is None:
                c["card not found"] += 1
                continue
            if not is_right(q, a.get("choice")):
                continue
            c["right"] += 1
            if is_note(a.get("note")):
                c["right with a note (left out)"] += 1
                continue
            item = {"set": name, "id": qid, "article": q.get("article"), "kind": q.get("kind"),
                    "model": (q.get("sides") or {}).get("model", (q.get("sides") or {}).get("rule")),
                    "choice": a.get("choice"), "ask": q.get("ask"), "context": q.get("context")}
            if q.get("claim") is not None:
                item["claim"] = q["claim"]
            # an office claim carried set to set is one point, kept under its newest set
            key = ("office", qid) if q.get("kind") == "office" and qid.startswith("c-") else (name, qid)
            if key in by_key:
                counts[by_key[key]["set"]]["moved to a newer set"] += 1
            by_key[key] = item
    items = sorted(by_key.values(), key=lambda i: (_order(i["set"]), i["id"]))
    for i in items:
        counts[i["set"]]["kept"] += 1
    return items, counts


def write(items: list, path: Path = OUT) -> None:
    tmp = path.with_suffix(".jsonl.part")
    with open(tmp, "w", encoding="utf-8") as f:
        for i in items:
            f.write(json.dumps(i, ensure_ascii=False, sort_keys=True) + "\n")
    os.replace(tmp, path)


def main(argv=None) -> int:
    items, counts = build(questions(), answers())
    write(items)
    for name in sorted(counts, key=_order):
        print(name, dict(counts[name]))
    kinds = Counter(i["kind"] for i in items)
    print(f"{len(items)} judged items in {OUT.name}:", dict(kinds))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
