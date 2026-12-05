"""Panoptic's watchlist (Arthur, 5 December 2026: "Lets add a watchlist section and a feed section in the nav bar.
entities, roles, and subjects can be added to watchlists in the inspector. The feed section let's us monitor a feed of
items which contain the watched entities, roles and subjects. I am thinking of entities as people and organisations";
"put them in the panoptic nav").

Three kinds of thing are watched:
  entity   a person or organisation, by its register record (`register:key`, the links lane's form). The feed takes
           the record and every record the links table joins to it, a confirmed link plain, a near one marked near
           (Arthur: "register record. yes. we want near matches too").
  role     a role at one organisation ("director" of Frankel Consultants Limited), never the role everywhere (Arthur:
           "role at the organisation, not role for all organisations"); the organisation by its record where the
           reading tied it, else by its name.
  subject  a subject as the readers name it ("3D printing"); matched in news by its subjects, in Hansard and council
           minutes by its words (Arthur: "we want to go past news. adding hansard and council minutes is a good
           start").

The watchlist is `<live>/board/watch.jsonl`, append-only: a watch or an unwatch is a line, the newest line of an item
counts, nothing is erased (the feeds tab's ledger, products/board/feeds.py, the same way).

    POST /panoptic/watch     kind, ref, label, role, org, org_ref, subject, back, off=1 to unwatch
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import threading
import urllib.parse

from products.board.panes import esc

PATH = "/panoptic/watch"
LIVE = os.environ.get("QV4_LIVE") or "/home/user/querynzv4-work/live"
LEDGER = os.path.join(LIVE, "board", "watch.jsonl")
KINDS = (("entity", "People and organisations"), ("role", "Roles at an organisation"), ("subject", "Subjects"))
_LOCK = threading.Lock()


def fold(s: str) -> str:
    return " ".join((s or "").lower().split())


def lane_ref(ref: str) -> str:
    """A board row (`view:key`) as the links lane's record (`register:key`); a lane ref as it is."""
    from products.board import catalogue as cat
    view, _, key = (ref or "").partition(":")
    v = cat.BY_NAME.get(view)
    return f"{v.register}:{key}" if v is not None and key else (ref or "")


def item_of(kind: str, ref: str = "", label: str = "", role: str = "", org: str = "", org_ref: str = "",
            subject: str = "") -> dict:
    """One watched thing, its id the hash of what it is (so a second watch of the same thing is the same item)."""
    if kind == "entity":
        ref = lane_ref(ref.strip())
        if not ref or ":" not in ref:
            raise ValueError("an entity is watched by its register record")
        what = {"kind": kind, "ref": ref, "label": label.strip() or ref}
        ident = ref
    elif kind == "role":
        role, org = " ".join(role.split()), " ".join(org.split())
        if not role or not (org or org_ref):
            raise ValueError("a role is watched at one organisation")
        org_ref = lane_ref(org_ref.strip())
        what = {"kind": kind, "role": role, "org": org or org_ref, "org_ref": org_ref,
                "label": f"{role} of {org or org_ref}"}
        ident = f"{fold(role)}|{org_ref or fold(org)}"
    elif kind == "subject":
        subject = " ".join(subject.split())
        if not subject:
            raise ValueError("a subject has words")
        what = {"kind": kind, "subject": subject, "label": subject}
        ident = fold(subject)
    else:
        raise ValueError(f"no such kind of watch: {kind}")
    what["id"] = hashlib.sha256(f"{kind}|{ident}".encode()).hexdigest()[:16]
    return what


def watched(path: str = None) -> list:
    """The items watched now, oldest first (an unwatched one left out)."""
    newest = {}
    try:
        with open(path or LEDGER, encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    r = json.loads(line)
                    newest[r["id"]] = r
    except FileNotFoundError:
        pass
    return sorted((r for r in newest.values() if r.get("on")), key=lambda r: r.get("since") or r.get("at") or "")


def save(item: dict, on: bool, path: str = None) -> dict:
    from support import appendline
    p = path or LEDGER
    os.makedirs(os.path.dirname(p), exist_ok=True)
    now = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    since = next((r.get("since") for r in watched(p) if r["id"] == item["id"]), None) if on else None
    rec = {**item, "on": on, "at": now, "since": since or now}
    with _LOCK:
        appendline.append_json(p, rec, ensure_ascii=False)
    return rec


def take(form: dict, path: str = None) -> str:
    """A watch or an unwatch from the inspector's button; the address to go back to."""
    get = lambda k: (form.get(k) or [""])[0][:500]          # noqa: E731
    item = item_of(get("kind"), get("ref"), get("label"), get("role"), get("org"), get("org_ref"), get("subject"))
    save(item, on=get("off") != "1", path=path)
    back = get("back")
    return back if back.startswith("/panoptic") else "/panoptic/watchlist"


def ids(path: str = None) -> set:
    return {r["id"] for r in watched(path)}


def button(kind: str, back: str, on_now: set, **fields) -> str:
    """The inspector's Watch (or Unwatch) button for one thing, a form posting to PATH; "" when it cannot be watched."""
    try:
        item = item_of(kind, **fields)
    except ValueError:
        return ""
    off = item["id"] in on_now
    hidden = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in
                     (("kind", kind), *fields.items(), ("back", back), ("off", "1" if off else "")) if v)
    return (f'<form class="watch" method="post" action="{PATH}">{hidden}<button type="submit" '
            f'class="{"on" if off else ""}" title="{"stop watching" if off else "add to the watchlist"}">'
            f'{"Watching" if off else "Watch"}</button></form>')


def page(back: str, path: str = None) -> str:
    """The Watchlist: each kind's items, each with its Unwatch, the newest first."""
    items = watched(path)
    if not items:
        return ('<p class="why">Nothing is watched yet. Open a story, and in the inspector press Watch beside a person, '
                'an organisation, a role or a subject.</p>')
    out = []
    on_now = {r["id"] for r in items}
    for kind, heading in KINDS:
        mine = [r for r in reversed(items) if r["kind"] == kind]
        if not mine:
            continue
        lines = []
        for r in mine:
            fields = {k: r.get(k, "") for k in ("ref", "label", "role", "org", "org_ref", "subject") if r.get(k)}
            since = (r.get("since") or "")[:10]
            feed = f'/panoptic/feed?w={urllib.parse.quote(r["id"])}'
            lines.append(f'<li class="pp-line"><time>{esc(since)}</time><span class="hb"><a class="h" href="{esc(feed)}">'
                         f'{esc(r["label"])}</a><span class="org">{esc(_what(r))}</span></span>'
                         f'{button(kind, back, on_now, **fields)}</li>')
        out.append(f'<section class="pp-sec"><h2><span>{esc(heading)}</span><span class="n">{len(mine)}</span></h2>'
                   f'<ul class="pp-lines watchlist">{"".join(lines)}</ul></section>')
    return "".join(out)


def _what(r: dict) -> str:
    register = (r.get("ref") or r.get("org_ref") or "").partition(":")[0].replace("_", " ")
    if r["kind"] == "entity":
        return f"its {register} record, and every record the links table joins to it (near matches marked)"
    if r["kind"] == "role":
        return f"the organisation by its {register} record" if r.get("org_ref") else "the organisation by its name"
    return "news by its subjects; Hansard and council minutes by its words"
