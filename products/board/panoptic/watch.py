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

Watchlists (Arthur, 5 December 2026: "allow the selection of a watchlist to add a watch subject/entity to ... the
watchlist page has a list of watchlists which can be clicked on and viewed"): a thing may sit on several lists; a list
is made by typing its name in the Watch control, and is renamed or retired on its own page.

The ledger is `<live>/board/watch.jsonl`, append-only, nothing erased (the feeds tab's ledger, products/board/feeds.py,
the same way); the newest line of a thing on a list counts, and the newest line of a list:
    a list    {"type": "list", "list": id, "name", "on", "at"}
    a member  the item's fields, "list": id, "on", "at", "since"; a line without "list" (before lists, 5 December
              2026) is on MAIN, the list named "Watchlist" until it is renamed

    POST /panoptic/watch     do=watch: kind, ref, label, role, org, org_ref, subject, lists (each list ticked), new
                             (a new list's name), back
                             do=rename: list, name, back      do=retire: list, back
                             do=also: id (a watched subject's), words (a comma between them), back

A watched subject's OTHER WORDS (track S4, 6 December 2026): words Arthur adds to a subject ("aquaculture, marine
farming" beside "mussel farming"), OR-ed with its name when the subject is matched by search (subject_match.py). Kept
as `also` on the item's lines: an edit is a new line of the item on every list it is on, and a later line of the item
(a list ticked) carries the newest `also` forward. They never change the item's id.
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
MAIN, MAIN_NAME = "main", "Watchlist"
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


def _lines(path: str = None) -> list:
    try:
        with open(path or LEDGER, encoding="utf-8") as f:
            return [json.loads(x) for x in f if x.strip()]
    except FileNotFoundError:
        return []


def lists(path: str = None) -> list:
    """The watchlists that stand, in the order they were made: [{"list", "name", "at"}]. MAIN stands while it holds a
    line and no line retires it."""
    rows = _lines(path)
    named, first = {}, {}
    for r in rows:
        if r.get("type") == "list":
            named[r["list"]] = r
            first.setdefault(r["list"], r.get("at") or "")
        elif (r.get("list") or MAIN) == MAIN:
            first.setdefault(MAIN, r.get("at") or "")
    out = []
    for lid, at in first.items():
        r = named.get(lid, {"list": lid, "name": MAIN_NAME, "on": True})
        if r.get("on", True):
            out.append({"list": lid, "name": r.get("name") or MAIN_NAME, "at": at})
    return sorted(out, key=lambda x: x["at"])


def members(path: str = None) -> dict:
    """{(list id, item id): its newest line} for every thing on a standing list."""
    standing = {x["list"] for x in lists(path)}
    newest = {}
    for r in _lines(path):
        if r.get("type") != "list" and "id" in r:
            newest[(r.get("list") or MAIN, r["id"])] = r
    return {k: r for k, r in newest.items() if r.get("on") and k[0] in standing}


def watched(path: str = None, list_id: str = "") -> list:
    """The things watched now, each once, oldest first; on one list when `list_id` is given."""
    seen = {}
    for (lid, iid), r in members(path).items():
        if not list_id or lid == list_id:
            if iid not in seen or (r.get("since") or "") < (seen[iid].get("since") or ""):
                seen[iid] = r
    return sorted(seen.values(), key=lambda r: r.get("since") or r.get("at") or "")


def state(path: str = None) -> dict:
    """What the buttons need: the standing lists and, for each thing, the lists it is on."""
    on = {}
    for lid, iid in members(path):
        on.setdefault(iid, set()).add(lid)
    return {"lists": lists(path), "on": on}


def ids(path: str = None) -> set:
    return set(state(path)["on"])


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def _append(rec: dict, path: str = None) -> dict:
    from support import appendline
    p = path or LEDGER
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with _LOCK:
        appendline.append_json(p, rec, ensure_ascii=False)
    return rec


def also_of(item_id: str, path: str = None) -> list:
    """A watched thing's other words: the newest `also` any line of it carries, on any list; [] when none."""
    got = None
    for r in _lines(path):
        if r.get("type") != "list" and r.get("id") == item_id and "also" in r:
            got = r["also"]
    return list(got or [])


def save(item: dict, on: bool, list_id: str = MAIN, path: str = None) -> dict:
    was = members(path).get((list_id, item["id"]))
    now = _now()
    rec = {**item, "list": list_id, "on": on, "at": now, "since": (was or {}).get("since") or now}
    if "also" not in rec and item.get("kind") == "subject":
        also = also_of(item["id"], path)
        if also:
            rec["also"] = also
    return _append(rec, path)


def set_also(item_id: str, words, path: str = None) -> list:
    """A watched subject's other words replaced by `words` (text as typed, or a list): a new line of it on every list
    it is on. The words kept."""
    from products.board.panoptic import subject_match
    also = subject_match.also_words(words)
    mine = [(lid, r) for (lid, iid), r in members(path).items() if iid == item_id]
    if not mine:
        raise ValueError("that subject is on no watchlist")
    if mine[0][1].get("kind") != "subject":
        raise ValueError("other words are a subject's")
    now = _now()
    for lid, r in sorted(mine, key=lambda x: x[0]):
        _append({**r, "list": lid, "on": True, "at": now, "also": also}, path)
    return also


def make_list(name: str, path: str = None) -> str:
    """A standing list of that name (the same name, folded, is the same list), made if there is none; its id."""
    name = " ".join((name or "").split())[:80]
    if not name:
        raise ValueError("a watchlist has a name")
    for x in lists(path):
        if fold(x["name"]) == fold(name):
            return x["list"]
    lid = hashlib.sha256(f"{name}|{_now()}|{os.getpid()}".encode()).hexdigest()[:10]
    _append({"type": "list", "list": lid, "name": name, "on": True, "at": _now()}, path)
    return lid


def _list_line(lid: str, path: str = None, **change) -> None:
    x = next((x for x in lists(path) if x["list"] == lid), None)
    if x is None:
        raise ValueError("no such watchlist")
    _append({"type": "list", "list": lid, "name": x["name"], "on": True, "at": _now(), **change}, path)


def take(form: dict, path: str = None) -> str:
    """A watch from the inspector's control, or a list renamed or retired; the address to go back to."""
    get = lambda k: (form.get(k) or [""])[0][:500]          # noqa: E731
    back = get("back")
    back = back if back.startswith("/panoptic") else "/panoptic/watchlist"
    do = get("do") or "watch"
    if do == "rename":
        name = " ".join(get("name").split())[:80]
        if not name:
            raise ValueError("a watchlist has a name")
        _list_line(get("list"), path, name=name)
        return back
    if do == "retire":
        _list_line(get("list"), path, on=False)
        return "/panoptic/watchlist"
    if do == "also":                            # a watched subject's other words (track S4)
        set_also(get("id"), (form.get("words") or [""])[0][:3000], path)
        return back
    if do == "create":                          # the Watchlists page's own button (Arthur, 5 December 2026)
        return "/panoptic/watchlist?l=" + urllib.parse.quote(make_list(get("name"), path))
    if do == "subjects":                        # the related-subjects panel: every ticked subject onto this list
        lid = get("list")
        if lid not in {x["list"] for x in lists(path)}:
            raise ValueError("no such watchlist")
        on = state(path)["on"]
        for subject in (form.get("subject") or [])[:200]:
            try:
                item = item_of("subject", subject=subject[:200])
            except ValueError:
                continue
            if lid not in on.get(item["id"], set()):
                save(item, True, lid, path)
                on.setdefault(item["id"], set()).add(lid)
        return "/panoptic/watchlist?l=" + urllib.parse.quote(lid)
    if do == "capture":                         # the graph's button: every person and organisation drawn, one new list
        return "/panoptic/watchlist?l=" + urllib.parse.quote(capture(get("name"), form.get("items") or [], path))
    if do == "add":                             # from a list's own search: onto this list, the thing's others kept
        lid = get("list")
        if lid not in {x["list"] for x in lists(path)}:
            raise ValueError("no such watchlist")
        item = item_of(get("kind"), get("ref"), get("label"), subject=get("subject"))
        if lid not in state(path)["on"].get(item["id"], set()):
            save(item, True, lid, path)
        return "/panoptic/watchlist?l=" + urllib.parse.quote(lid)
    item = item_of(get("kind"), get("ref"), get("label"), get("role"), get("org"), get("org_ref"), get("subject"))
    standing = {x["list"] for x in lists(path)}
    wanted = {v for v in (form.get("lists") or []) if v in standing}
    if get("new").strip():
        wanted.add(make_list(get("new"), path))
    if get("off") == "1":                       # the old one-button form: off every list
        wanted = set()
    now_on = state(path)["on"].get(item["id"], set())
    for lid in sorted(wanted - now_on):
        save(item, True, lid, path)
    for lid in sorted(now_on - wanted):
        save(item, False, lid, path)
    return back


CAPTURE_MOST = 250


def capture(name: str, items: list, path: str = None) -> str:
    """A watchlist of the given name (made, or the standing one of that name) holding every entity in `items`: JSON
    texts, each [[ref, label], ...], as the graph's "Capture watchlist" sends them (Arthur, 6 December 2026: "takes all
    the entities in the graph and puts them in a watch list"). A ref that is no register record (a joint parcel) is
    passed over; at most CAPTURE_MOST. The list's id."""
    pairs = []
    for text in items:
        try:
            got = json.loads(text)
        except ValueError:
            raise ValueError("the graph's entities could not be read")
        pairs += [p for p in got if isinstance(p, list) and len(p) == 2]
    things, seen = [], set()
    for ref, label in pairs:
        if not isinstance(ref, str) or ref.startswith(("parcel:", "event:")):
            continue
        try:
            item = item_of("entity", ref, str(label or "")[:200])
        except ValueError:
            continue
        if item["id"] not in seen:
            seen.add(item["id"])
            things.append(item)
    if not things:
        raise ValueError("the graph holds no person or organisation to watch")
    lid = make_list(name, path)
    on = state(path)["on"]
    for item in things[:CAPTURE_MOST]:
        if lid not in on.get(item["id"], set()):
            save(item, True, lid, path)
    return lid


def button(kind: str, back: str, st, **fields) -> str:
    """The inspector's Watch control for one thing: a fold with a tick per watchlist and a box for a new one; "" when
    the thing cannot be watched. `st` is state() (a set of watched ids is taken as no lists)."""
    try:
        item = item_of(kind, **fields)
    except ValueError:
        return ""
    st = st if isinstance(st, dict) else {"lists": [], "on": {i: {MAIN} for i in (st or ())}}
    on = st["on"].get(item["id"], set())
    hidden = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in
                     (("do", "watch"), ("kind", kind), *fields.items(), ("back", back)) if v)
    ticks = "".join(f'<label><input type="checkbox" name="lists" value="{esc(x["list"])}"'
                    f'{" checked" if x["list"] in on else ""}> {esc(x["name"])}</label>' for x in st["lists"])
    say = f"Watching · {len(on)}" if len(on) > 1 else ("Watching" if on else "Watch")
    new = "" if st["lists"] else MAIN_NAME
    return (f'<details class="watch"><summary class="{"on" if on else ""}" title="choose the watchlists">{say}</summary>'
            f'<form method="post" action="{PATH}">{hidden}{ticks}'
            f'<label class="new">new watchlist <input type="text" name="new" value="{esc(new)}" maxlength="80"></label>'
            f'<button type="submit">Save</button></form></details>')


CREATE = (f'<form class="wl-create" method="post" action="{PATH}"><input type="hidden" name="do" value="create">'
          '<input type="text" name="name" placeholder="a name for the new watchlist" maxlength="80" required>'
          '<button type="submit">Create watchlist</button></form>')


def finder(list_id: str, term: str = "", found=None) -> str:
    """A list's own search: a name or words; each record found with an Add button, and the words as a subject.
    `found` [(ref, label, what)] is the caller's search (the board's, over the person and organisation views)."""
    lid = esc(list_id)
    box = (f'<form class="wl-find" method="get" action="/panoptic/watchlist"><input type="hidden" name="l" value="{lid}">'
           f'<input type="search" name="s" value="{esc(term)}" placeholder="a person, an organisation or a subject" '
           f'maxlength="200"><button type="submit">Search</button></form>')
    if not term.strip():
        return box

    def add(fields, text):
        hidden = "".join(f'<input type="hidden" name="{esc(k)}" value="{esc(v)}">' for k, v in
                         (("do", "add"), ("list", list_id), *fields) if v)
        return f'<form method="post" action="{PATH}">{hidden}<button type="submit">{esc(text)}</button></form>'

    lines = [f'<li class="pp-line"><span class="hb"><span class="h">{esc(term.strip())}</span><span class="org">as a '
             f'subject: news by its subjects, Hansard and council minutes by its words</span></span>'
             f'{add((("kind", "subject"), ("subject", term.strip())), "Add as a subject")}</li>']
    for ref, label, what in (found or []):
        lines.append(f'<li class="pp-line"><span class="hb"><span class="h">{esc(label)}</span><span class="org">'
                     f'{esc(what)}</span></span>{add((("kind", "entity"), ("ref", ref), ("label", label)), "Add")}</li>')
    none = "" if found else '<p class="why">No person or organisation of that name in the registers.</p>'
    return box + none + f'<ul class="pp-lines watchlist found">{"".join(lines)}</ul>'


def page(back: str, list_id: str = "", path: str = None, term: str = "", found=None) -> str:
    """The Watchlist page: every watchlist, each opening its own page, and a button to create one; or one list's
    things, its rename and retire, and a search that adds a person, an organisation or a subject to it."""
    st = state(path)
    if not st["lists"]:
        return ('<p class="why">No watchlist yet. Create one here, or press Watch beside a person, an organisation, a '
                'role or a subject in an inspector and name one.</p>' + CREATE)
    mem = members(path)
    if not list_id:
        rows = []
        for x in st["lists"]:
            mine = [r for (lid, _), r in mem.items() if lid == x["list"]]
            count = ", ".join(f"{n} {h.lower()}" for k, h in KINDS if (n := sum(r["kind"] == k for r in mine))) or "empty"
            rows.append(f'<li class="pp-line"><time>{esc((x["at"] or "")[:10])}</time><span class="hb"><a class="h" '
                        f'href="/panoptic/watchlist?l={urllib.parse.quote(x["list"])}">{esc(x["name"])}</a>'
                        f'<span class="org">{esc(count)}</span></span>'
                        f'<a class="feedlink" href="/panoptic/feed?l={urllib.parse.quote(x["list"])}">its feed</a></li>')
        return (CREATE + f'<section class="pp-sec"><h2><span>Watchlists</span><span class="n">{len(rows)}</span></h2>'
                f'<ul class="pp-lines watchlist">{"".join(rows)}</ul></section>')
    x = next((x for x in st["lists"] if x["list"] == list_id), None)
    if x is None:
        return '<p class="why">No such watchlist. <a href="/panoptic/watchlist">Every watchlist</a></p>'
    q = urllib.parse.quote(list_id)
    tools = (f'<div class="wl-tools"><a href="/panoptic/watchlist">every watchlist</a>'
             f'<a href="/panoptic/feed?l={q}">its feed</a>'
             f'<a class="wl-relbtn" href="/panoptic/watchlist?l={q}&amp;rel=1">Related subjects</a>'
             f'<form method="post" action="{PATH}"><input type="hidden" name="do" value="rename">'
             f'<input type="hidden" name="list" value="{esc(list_id)}"><input type="hidden" name="back" value="{esc(back)}">'
             f'<input type="text" name="name" value="{esc(x["name"])}" maxlength="80"><button type="submit">Rename</button></form>'
             f'<form method="post" action="{PATH}"><input type="hidden" name="do" value="retire">'
             f'<input type="hidden" name="list" value="{esc(list_id)}"><button type="submit" title="the list leaves the '
             f'page; its lines stay in the ledger">Retire this list</button></form></div>')
    tools += finder(list_id, term, found)
    items = [r for (lid, _), r in mem.items() if lid == list_id]
    if not items:
        return tools + ('<p class="why">Nothing on this watchlist. Search above, or press Watch in an inspector.</p>')
    out = []
    for kind, heading in KINDS:
        mine = sorted((r for r in items if r["kind"] == kind), key=lambda r: r.get("since") or "", reverse=True)
        if not mine:
            continue
        lines = []
        for r in mine:
            fields = {k: r.get(k, "") for k in ("ref", "label", "role", "org", "org_ref", "subject") if r.get(k)}
            feed = f'/panoptic/feed?l={q}&w={urllib.parse.quote(r["id"])}'
            lines.append(f'<li class="pp-line"><time>{esc((r.get("since") or "")[:10])}</time><span class="hb">'
                         f'<a class="h" href="{esc(feed)}">{esc(r["label"])}</a><span class="org">{esc(_what(r))}</span>'
                         f'</span>{button(kind, back, st, **fields)}{also_control(r, back) if kind == "subject" else ""}</li>')
        out.append(f'<section class="pp-sec"><h2><span>{esc(heading)}</span><span class="n">{len(mine)}</span></h2>'
                   f'<ul class="pp-lines watchlist">{"".join(lines)}</ul></section>')
    return tools + "".join(out)


def also_control(r: dict, back: str) -> str:
    """A watched subject's other words: a fold showing them, with a box to change them (a comma between words)."""
    also = r.get("also") or []
    say = f"Other words · {len(also)}" if also else "Other words"
    return (f'<details class="watch also"><summary class="{"on" if also else ""}" title="words searched with this '
            f'subject, any one of them enough">{esc(say)}</summary>'
            f'<form method="post" action="{PATH}"><input type="hidden" name="do" value="also">'
            f'<input type="hidden" name="id" value="{esc(r["id"])}"><input type="hidden" name="back" value="{esc(back)}">'
            f'<label>other words, a comma between them <input type="text" name="words" value="{esc(", ".join(also))}" '
            f'maxlength="2000" placeholder="aquaculture, marine farming"></label>'
            f'<button type="submit">Save</button></form></details>')


def name_of(list_id: str, path: str = None) -> str:
    return next((x["name"] for x in lists(path) if x["list"] == list_id), "")


def _what(r: dict) -> str:
    register = (r.get("ref") or r.get("org_ref") or "").partition(":")[0].replace("_", " ")
    if r["kind"] == "entity":
        return f"its {register} record, and every record the links table joins to it (near matches marked)"
    if r["kind"] == "role":
        return f"the organisation by its {register} record" if r.get("org_ref") else "the organisation by its name"
    also = r.get("also") or []
    return ("news by its subjects, or by search with the switch on; Hansard and council minutes by its words"
            + (f"; also searched: {', '.join(also)}" if also else ""))
