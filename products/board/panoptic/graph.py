"""Panoptic's graph for the dossier (Arthur, 5 December 2026: "let's also get an graph in the dossier too. And allow edge
categories to be turned on and off. And give it a beneficial ownership mode"; card 2026-12-05-panoptic-later.md, item 7).

Two modes, one picture (static/panoptic-graph.js draws it in plain SVG from `data`):

- Connections: the entity at the centre (`entity:<group>` or a `<view>:<key>` row and the group it is in) and one step
  out: each of its records the links lane gathered into it (pub.groups, made of pub.links' confirmed links); a record
  whose register asserts a connection (catalogue `Relation`: a directorship to its company, a donation to its return)
  is drawn as that far row, the edge carrying the record; an organisation row also draws the rows that point at it
  (its current directors and holders); the near links of the drawn records are dashed and off by default. Each edge has
  a category from the record's view and register (`category`), and the viewer ticks categories on and off. A click on
  a node asks the same question of that node and adds its step to the picture.
- Beneficial ownership (Arthur: "beneficial ownership is just shareholders. Make it expandable but go 10 deep by
  default"): from a company, its holders in the latest file, followed company to holder up the chain DEPTH levels; a
  holder that is a company is followed through its own holders, found by its name where one company carries it (the
  bulk file gives no business number for a holder: near, said so); a cycle is stopped and marked; joint holders are one
  parcel node with its holders; each edge is the parcel's shares over the company's issued shares in the latest file,
  computed here and labelled as computed; a node at the depth edge carries "+" for one more level. Trustees and
  nominees are drawn as filed and tagged by their name; who a trust is for is never inferred: "beneficiaries not on the
  register".

Never an address (no view of kind place is drawn), never a suppressed name ("[name suppressed]"), never fame.
`data` reads on the board's read-only connection; `section` is the HTML block the dossier drops in; `page` the test page.
"""
from __future__ import annotations

import json
import re
import time
from decimal import Decimal
from fractions import Fraction

from products.board import catalogue as cat
from products.board import db, links_view, panes
from products.board import people
from products.board.panes import esc

PATH = "/panoptic/graph"
JSON = "/panoptic/graph.json"
DOSSIER = "/panoptic/dossier"
MODES = ("connections", "ownership")
DEPTH = 10                  # Arthur, 5 December 2026: "go 10 deep by default"
MAX_DEPTH = 30
DOWN = 1                    # Arthur, 6 December 2026: the holdings of the open entity, one level; "+" below for more
PER_HOLDER = 60             # holdings drawn per holder downstream, the largest stakes first; the rest counted
MAX_NODES = 400             # past this the picture says "more not drawn"
PER_CATEGORY = 25           # records drawn per category in one step; the rest counted
PER_COMPANY = 60            # holdings drawn per company, the largest parcels first; the rest counted with their share
INCOMING_LIMIT = 40         # rows pointing at an organisation row drawn per relation (its current directors, its holders)
NEAR_LIMIT = 30
SUPPRESSED = "[name suppressed]"
NO_BENEFICIARIES = "beneficiaries not on the register"
COMPUTED = "computed: the parcel's shares over the company's issued shares in the latest file"

#: the categories in the tick boxes' order: (key, label, colour on Panoptic's paper, on by default)
CATEGORIES = (
    ("directorship", "Directorship", "#1565c0", True),
    ("shareholding", "Shareholding", "#0f6e6e", True),
    ("donation", "Donation", "#b4570b", True),
    ("appointment", "Appointment", "#7a5c00", True),
    ("court", "Court", "#6246a8", True),
    ("diary", "Diary meeting", "#b3261e", True),
    ("hansard", "Hansard", "#1d7a52", True),
    ("news", "News", "#8e3b86", True),
    ("charity", "Charity officer", "#c2185b", True),
    ("other", "Other", "#5b6876", True),
    ("near", "Near match", "#5b6876", False),
)
KEYS = tuple(k for k, *_ in CATEGORIES)

#: a view's category; a view not here takes its register's (REGISTER_CATEGORY), else "other"
VIEW_CATEGORY = {
    "directors": "directorship", "company_lookup_roles": "directorship", "limited_partnership_partners": "directorship",
    "shareholders": "shareholding", "company_lookup_holdings": "shareholding",
    "candidate_return_donors": "donation", "party_return_donors": "donation", "party_return_loans": "donation",
    "party_return_totals": "donation", "candidate_return_totals": "donation", "disclosures": "donation",
    "disclosure_items": "donation",
    "gazette_appointments": "appointment", "members": "appointment", "candidates": "appointment",
    "party_board_roles": "appointment", "court_judges": "appointment",
    "charity_officers": "charity", "society_officers": "charity",
    "gazette_bankruptcies": "court", "gazette_prohibitions": "court",
    "beehive_releases": "news", "beehive_release_ministers": "news",
}
REGISTER_CATEGORY = {
    "courts": "court", "insolvency": "court", "real_estate_authority": "court", "commerce_commission": "court",
    "fma": "court", "worksafe": "court",
    "ministers_diaries": "diary",
    "hansard": "hansard", "parliament": "hansard",
    "party_returns": "donation", "candidate_returns": "donation", "disclosures": "donation",
    "charities": "charity", "beehive": "news",
}
#: a link rule that says what the edge is, over the view's own category
RULE_CATEGORY = {"office-holder-on-the-date": "appointment", "seat-and-window": "appointment"}

#: a holder's name that says it holds for another (the card's decision, 5 December 2026)
TRUSTEE = re.compile(r"\b(trustees?|trusts?)\b", re.I)
NOMINEE = re.compile(r"\b(nominees?|custodians?|custodial)\b", re.I)


def category(view: str, register: str = "", rule: str = "", grade: str = "") -> str:
    """An edge's category: "near" for a near link; else the rule's where it names one, the view's, the register's,
    a news register's, else "other"."""
    if grade == "near":
        return "near"
    base = (rule or "").split("@")[0]
    if base in RULE_CATEGORY:
        return RULE_CATEGORY[base]
    if view in VIEW_CATEGORY:
        return VIEW_CATEGORY[view]
    register = register or (cat.BY_NAME[view].register if view in cat.BY_NAME else "")
    if register in REGISTER_CATEGORY:
        return REGISTER_CATEGORY[register]
    if register.startswith("news") or view.startswith("news"):
        return "news"
    return "other"


def tags_of(name: str) -> list:
    """["trustee"] or ["nominee"] where a holder's name says so; never from anything but the name as filed."""
    out = []
    if TRUSTEE.search(name or ""):
        out.append("trustee")
    if NOMINEE.search(name or ""):
        out.append("nominee")
    return out


def kinds_of(raw) -> set:
    """The categories asked for (`k=` a comma list); all when none is named."""
    got = {k for x in (raw or []) for k in str(x).split(",") if k in KEYS}
    return got or set(KEYS)


def depth_of(raw, least: int = 1) -> int:
    try:
        return max(least, min(MAX_DEPTH, int(raw)))
    except (TypeError, ValueError):
        return DEPTH


def dossier_href(ref: str) -> str:
    import urllib.parse
    return DOSSIER + "?" + urllib.parse.urlencode({"d": ref})


def short(text: str, n: int = 60) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def label_of(v: cat.View, r: dict) -> str:
    """A row's label: its title as the board shows it, "[name suppressed]" where the row's name is suppressed."""
    if panes.is_suppressed(v, r):
        return SUPPRESSED
    return short(panes.title_of(v, r), 90)


def drawable(view: str) -> bool:
    """Whether a view's rows may be drawn: never a place (an address, a title, a registered office: hard limit 15)."""
    v = cat.BY_NAME.get(view or "")
    return v is not None and v.kind != "place"


class Picture:
    """Nodes and edges, deduplicated, capped at MAX_NODES."""

    def __init__(self, cap: int = None):
        self.nodes, self.edges, self.notes, self.cap, self.dropped = {}, [], [], cap or MAX_NODES, 0
        self._edge_keys = set()

    def full(self) -> bool:
        return len(self.nodes) >= self.cap

    def node(self, nid: str, label: str, **kw) -> bool:
        """Adds a node; False (and counted) when the picture is full and it is new."""
        if nid in self.nodes:
            for k, x in kw.items():
                if k == "tags":
                    self.nodes[nid]["tags"] = sorted(set(self.nodes[nid].get("tags", [])) | set(x))
                elif x not in (None, "", [], False) and not self.nodes[nid].get(k):
                    self.nodes[nid][k] = x
            return True
        if self.full():
            self.dropped += 1
            return False
        self.nodes[nid] = {"id": nid, "label": label, **{k: x for k, x in kw.items() if x not in (None, "")}}
        return True

    def edge(self, a: str, b: str, cat_: str, label: str = "", **kw) -> None:
        key = (a, b, cat_, kw.get("via") or label)
        if key in self._edge_keys or a not in self.nodes or b not in self.nodes:
            return
        self._edge_keys.add(key)
        self.edges.append({"from": a, "to": b, "cat": cat_, "label": label, **{k: x for k, x in kw.items() if x not in (None, "")}})

    def fold(self, conn, views=("shareholders", "directors")) -> int:
        """One node per person or organisation: the rows of `views` that one uncontested group holds become that group's
        entity node, their edges carried over (Arthur, 8 December 2026: "we dont want to be displaying duplicate
        records"). A suppressed row is never folded. Returns the rows folded away."""
        rows = [n for n in self.nodes.values() if n.get("view") in views and n.get("href") and ":" in n["id"]]
        if not rows:
            return 0
        refs = {n["id"]: links_view.ref(cat.BY_NAME[n["view"]], n["id"].split(":", 1)[1]) for n in rows}
        got = groups_of(conn, list(refs.values()))
        by_group: dict = {}
        for n in rows:
            g = got.get(refs[n["id"]])
            if g and not g[1]:
                by_group.setdefault(g[0], []).append(n["id"])
        to, folded = {}, 0
        for gid, ids in by_group.items():
            new = people.ENTITY + gid
            if new in self.nodes:
                continue
            first = self.nodes[ids[0]]
            node = {**first, "id": new, "href": dossier_href(new)}
            for i in ids[1:]:
                other = self.nodes[i]
                node["tags"] = sorted(set(node.get("tags", [])) | set(other.get("tags", [])))
                for k, x in other.items():
                    if k not in node or node[k] in (None, "", [], False):
                        node[k] = x
                if not node["tags"]:
                    node.pop("tags")
            for i in ids:
                to[i] = new
            folded += len(ids) - 1
            self.nodes = {(new if k == ids[0] else k): (node if k == ids[0] else v) for k, v in self.nodes.items()
                          if k not in ids[1:]}
        if to:
            edges, keys = [], set()
            for e in self.edges:
                e = {**e, "from": to.get(e["from"], e["from"]), "to": to.get(e["to"], e["to"])}
                key = (e["from"], e["to"], e["cat"], e.get("via") or e.get("label"))
                if key not in keys:
                    keys.add(key)
                    edges.append(e)
            self.edges, self._edge_keys = edges, keys
        return folded

    def out(self) -> dict:
        notes = list(self.notes)
        if self.dropped:
            notes.append(f"more not drawn: {self.dropped:,} more node{'s' if self.dropped != 1 else ''} past the picture's "
                         f"{self.cap} (open a node's own dossier to see its records)")
        return {"nodes": list(self.nodes.values()), "edges": self.edges, "notes": notes}


# ── reading: small functions, each one query, so the tests can stand in for them ───────────────────────────────────

def read_row(conn, view: str, key: str):
    from products.board import search
    return search.row(conn, view, key)


def group_of(conn, ref: str) -> str:
    hit = people.groups_of(conn, [ref]).get(ref)
    return hit[0] if hit else ""


def members(conn, gid: str) -> list:
    """[{'ref','view','key','register','name','kind'}] of a group."""
    return people.members_of(conn, [gid])[gid]


def rows_of(conn, view: str, keys) -> dict:
    return people.rows_by_key(conn, view, keys)


def groups_of(conn, refs: list) -> dict:
    """{row ref: (group_id, contested)}."""
    return people.groups_of(conn, refs) if refs else {}


def hidden_of(conn, ms: list) -> set:
    return people.suppressed_refs(conn, ms)


def pointing_at(conn, source: cat.View, rel: cat.Relation, keys: list, limit: int) -> list:
    """Rows of `source` whose `rel.column` names one of `keys`, current ones first (`in_latest` where the view has it)."""
    cols = {c for c in ("in_latest",) if c in source_columns(conn, source.name)}
    order = "in_latest desc nulls last, " if cols else ""
    return db.rows(conn, f"select *, {source.key_col} as key from pub.{source.name} where {rel.column} = any(%s) "
                         f"order by {order}{source.key_col} limit %s", (list(keys), limit))


_COLUMNS: dict = {}


def source_columns(conn, view: str) -> set:
    if view not in _COLUMNS:
        _COLUMNS[view] = {r["column_name"] for r in db.rows(
            conn, "select column_name from information_schema.columns where table_schema = 'pub' and table_name = %s", (view,))}
    return _COLUMNS[view]


def near_links(conn, refs: list) -> list:
    return people.near_of(conn, refs)


def named(conn, refs: list) -> dict:
    """{ref: (view, key)} by pub.names."""
    if not refs:
        return {}
    return {r["ref"]: (r["view"], str(r["key"])) for r in db.rows(
        conn, "select ref, view, key from pub.names where ref = any(%s)", (sorted(set(refs)),)) if r["view"] in cat.BY_NAME}


def holdings(conn, company_keys: list) -> list:
    """The latest file's holdings of these companies (pub.shareholders, in_latest), by each company's key range (the
    view's only index is its key: `companies/<nzbn>/shareholder/...`)."""
    if not company_keys:
        return []
    return db.rows(conn, "select s.key, s.entity_key, s.shareholder_type, s.name, s.holder_nzbn, s.shares, s.parcel, "
                         "s.suppressed, s.extensive_shareholding from unnest(%s::text[]) as e(k) cross join lateral "
                         "(select * from pub.shareholders x where x.key >= e.k || '/shareholder/' "
                         "and x.key < e.k || '/shareholder/zzzz' offset 0) s "    # offset 0: the index range per company, never a scan
                         "where s.entity_key = e.k and s.in_latest", (list(company_keys),))


def held_by_names(conn, names: list) -> list:
    """The latest file's holdings whose holder is filed under one of these names (as filed and in capitals; the
    holder's own business number is never filed in the bulk file): the companies a company holds, by its name."""
    asked = sorted({n for n in names if n} | {n.upper() for n in names if n})
    if not asked:
        return []
    return db.rows(conn, "select key, entity_key, shareholder_type, name, shares, parcel, suppressed from pub.shareholders "
                         "where name = any(%s) and in_latest", (asked,))


def held_rows(conn, keys: list) -> list:
    """Holdings by their own keys (a person's shareholder rows, the members of their group), the latest file only."""
    if not keys:
        return []
    return db.rows(conn, "select key, entity_key, shareholder_type, name, shares, parcel, suppressed from pub.shareholders "
                         "where key = any(%s) and in_latest", (sorted(set(keys)),))


def companies_by_key(conn, keys: list) -> dict:
    if not keys:
        return {}
    return {r["key"]: r for r in db.rows(conn, "select key, name, nzbn, number, entity_type, status, in_latest "
                                               "from pub.companies where key = any(%s)", (sorted(set(keys)),))}


def companies_by_name(conn, names: list) -> dict:
    """{upper name: [company rows]} for the holders' names, case ignored (walk.resolve_holders' rule), in one read of
    pub.companies by plain equality on each name as filed and in capitals (about 45 ms a level; the view has no index on
    its name, and upper() over it costs 175 ms). The register files 1,932,768 of 1,935,695 names in capitals (5 December
    2026): a company filed in mixed case is found only where the holder is filed the same way."""
    if not names:
        return {}
    asked = sorted({n for n in names if n} | {n.upper() for n in names if n})
    out: dict = {}
    for r in db.rows(conn, "select key, name, nzbn, number, entity_type, status, in_latest from pub.companies "
                           "where name = any(%s) order by key", (asked,)):
        out.setdefault((r["name"] or "").upper(), []).append(r)
    return out


def companies_by_nzbn(conn, nzbns: list) -> dict:
    if not nzbns:
        return {}
    return {r["nzbn"]: r for r in db.rows(conn, "select key, name, nzbn, number, entity_type, status, in_latest "
                                                "from pub.companies where nzbn = any(%s)", (sorted(set(nzbns)),))}


# ── the centre ──────────────────────────────────────────────────────────────────────────────────────────────────

def parse(ref: str) -> str:
    """`entity:<group>` or `<view>:<key>` of a catalogued view; '' otherwise."""
    ref = (ref or "").strip()[:300]
    if ref.startswith(people.ENTITY):
        return ref if len(ref) > len(people.ENTITY) else ""
    view, _, key = ref.partition(":")
    return f"{view}:{key}" if view in cat.BY_NAME and key else ""


def centre_of(conn, ref: str) -> dict:
    """{'id','label','kind','view','key','row','group','members','why'} of the asked ref; 'why' says why nothing is drawn."""
    ref = parse(ref)
    if not ref:
        return {"why": "nothing to draw: the address names no entity or record"}
    if ref.startswith(people.ENTITY):
        gid = ref[len(people.ENTITY):]
        ms = members(conn, gid)
        if not ms:
            return {"why": "no group has that id: the links lane has rebuilt its groups since"}
        hidden = hidden_of(conn, ms)
        shown = [m for m in ms if m["ref"] not in hidden]
        names = {}
        for m in shown:
            if m.get("name"):
                names[m["name"]] = names.get(m["name"], 0) + 1
        label = max(sorted(names), key=lambda n: names[n]) if names else SUPPRESSED
        kind = next((m.get("kind") for m in shown if m.get("kind")), "")
        return {"id": ref, "label": short(label, 90), "kind": kind, "view": "", "key": "", "row": None, "group": gid,
                "members": shown, "hidden": len(hidden)}
    view, key = ref.split(":", 1)
    v = cat.BY_NAME[view]
    if not drawable(view):
        return {"why": "a place is never drawn (hard limit 15)"}
    r = read_row(conn, view, key)
    if r is None:
        return {"why": "row not found in the published view: its key has moved or it was withdrawn"}
    if panes.is_suppressed(v, r):
        return {"why": "this record's name is suppressed: no graph is drawn from it (hard limit 16)"}
    own = links_view.ref(v, key)
    gid = group_of(conn, own)
    ms = [m for m in members(conn, gid)] if gid else []
    hidden = hidden_of(conn, ms) if ms else set()
    ms = [m for m in ms if m["ref"] not in hidden and m["ref"] != own]
    return {"id": ref, "label": label_of(v, r), "kind": v.kind, "view": view, "key": key, "row": r, "group": gid,
            "members": ms, "own_ref": own, "hidden": len(hidden)}


# ── connections ─────────────────────────────────────────────────────────────────────────────────────────────────

def connections(conn, c: dict, kinds: set, pic: Picture) -> None:
    centre = c["id"]
    chosen, more = [], {}
    by_cat: dict = {}
    for m in c["members"]:
        view = m.get("view") or ""
        if not drawable(view):
            continue
        k = category(view, m.get("register") or "")
        if k not in kinds:
            continue
        by_cat.setdefault(k, []).append(m)
    for k, ms in by_cat.items():
        ms = sorted(ms, key=lambda m: m["ref"], reverse=True)       # newest keys first where a key carries its date
        chosen.extend((k, m) for m in ms[:PER_CATEGORY])
        if len(ms) > PER_CATEGORY:
            more[k] = len(ms) - PER_CATEGORY
    by_view: dict = {}
    for _, m in chosen:
        by_view.setdefault(m["view"], []).append(str(m["key"]))
    rows = {view: rows_of(conn, view, keys) for view, keys in by_view.items()}
    targets: dict = {}                                               # far view -> keys asked
    plan = []
    for k, m in chosen:
        v = cat.BY_NAME[m["view"]]
        r = rows.get(m["view"], {}).get(str(m["key"]))
        if r is None:
            continue
        rel = next((x for x in v.relations if x.to_column == "key" and drawable(x.view) and r.get(x.column)), None)
        if rel is not None:
            targets.setdefault(rel.view, set()).add(str(r[rel.column]))
        plan.append((k, m, v, r, rel))
    far = {view: rows_of(conn, view, keys) for view, keys in targets.items()}
    for k, m, v, r, rel in plan:
        current = r.get("in_latest")
        former = " (former)" if current is False else ""
        via = f"{v.name}:{m['key']}"
        if rel is not None and str(r[rel.column]) in far.get(rel.view, {}):
            fv, fr = cat.BY_NAME[rel.view], far[rel.view][str(r[rel.column])]
            nid = f"{rel.view}:{r[rel.column]}"
            if pic.node(nid, label_of(fv, fr), kind=fv.kind, view=fv.name, href=dossier_href(nid)):
                pic.edge(centre, nid, k, (rel.label or v.name.replace("_", " ")) + former, via=via, via_label=label_of(v, r),
                         grade="confirmed")
            continue
        nid = via
        if pic.node(nid, label_of(v, r), kind=v.kind, view=v.name, href=dossier_href(nid)):
            pic.edge(centre, nid, k, v.name.replace("_", " ") + former, grade="confirmed")
    if c.get("row") is not None:
        incoming(conn, centre, c["view"], c["key"], kinds, pic)
    else:                                   # an entity: the rows pointing at its organisation records, drawn on the centre
        from products.board import graph as board_graph
        for m in [m for m in c["members"] if m.get("view") in board_graph.INCOMING
                  and cat.BY_NAME[m["view"]].kind == "organisation"][:3]:
            incoming(conn, centre, m["view"], str(m["key"]), kinds, pic)
    if "near" in kinds:
        near(conn, c, [m["ref"] for _, m in chosen] + ([c["own_ref"]] if c.get("own_ref") else []), pic)
    for k, n in more.items():
        pic.notes.append(f"{n:,} more {dict((a, b) for a, b, *_ in CATEGORIES)[k].lower()} record{'s' if n != 1 else ''} "
                         f"of this entity not drawn (the first {PER_CATEGORY} are)")
    if c.get("hidden"):
        pic.notes.append(f"{c['hidden']:,} record{'s' if c['hidden'] != 1 else ''} with a suppressed name left out (hard limit 16)")


def incoming(conn, centre: str, view: str, key: str, kinds: set, pic: Picture) -> None:
    """The rows that point at an organisation row (`view`, `key`), drawn hanging from `centre`: a company's directors and
    holders, a charity's officers. Where the pointing view keeps `in_latest`, the current rows are drawn and the former
    ones counted."""
    from products.board import graph as board_graph
    for source, rel in board_graph.INCOMING.get(view, []):
        if rel.to_column != "key" or not drawable(source.name):
            continue
        k = category(source.name, source.register)
        if k not in kinds or pic.full():
            continue
        got = pointing_at(conn, source, rel, [key], INCOMING_LIMIT + 1)
        current = [r for r in got if r.get("in_latest") is not False]
        former = len(got) - len(current)
        for r in current[:INCOMING_LIMIT]:
            nid = f"{source.name}:{r['key']}"
            if pic.node(nid, label_of(source, r), kind=source.kind, view=source.name, href=dossier_href(nid),
                        tags=tags_of(r.get("name") or "") if source.name == "shareholders" and not panes.is_suppressed(source, r) else []):
                pic.edge(nid, centre, k, rel.label or "", grade="filed")
        what = source.name.replace("_", " ")
        if len(current) > INCOMING_LIMIT:
            pic.notes.append(f"more current {what} rows point at {pic.nodes.get(centre, {}).get('label', key)} than the "
                             f"{INCOMING_LIMIT} drawn")
        elif former:
            pic.notes.append(f"{former}{'+' if len(got) > INCOMING_LIMIT else ''} former {what} row{'s' if former != 1 else ''} "
                             f"of {pic.nodes.get(centre, {}).get('label', key)} not drawn (no longer in the latest file)")


def near(conn, c: dict, refs: list, pic: Picture) -> None:
    centre = c["id"]
    found = near_links(conn, sorted(set(refs)))[:NEAR_LIMIT]
    others = [(l["row_b"] if l["mine"] == l["row_a"] else l["row_a"], l) for l in found]
    where = named(conn, [o for o, _ in others])
    by_view: dict = {}
    for o, _ in others:
        if o in where:
            by_view.setdefault(where[o][0], set()).add(where[o][1])
    rows = {view: rows_of(conn, view, keys) for view, keys in by_view.items() if drawable(view)}
    for o, l in others:
        if o not in where or where[o][0] not in rows:
            continue
        view, key = where[o]
        v, r = cat.BY_NAME[view], rows[view].get(key)
        if r is None or panes.is_suppressed(v, r):
            continue
        nid = f"{view}:{key}"
        rule = str(l.get("rule") or "")
        if pic.node(nid, label_of(v, r), kind=v.kind, view=view, href=dossier_href(nid)):
            pic.edge(centre, nid, "near", "near match: " + (cat.RULE_WORDS.get(rule.split("@")[0], rule) or "near"),
                     grade="near", dashed=True, rule=rule, home=category(view, v.register, rule))


# ── beneficial ownership ────────────────────────────────────────────────────────────────────────────────────────

COMPANY_REF = re.compile(r"^companies:companies/[^/]+$")


def company_start(conn, c: dict):
    """The company row ownership starts from: the row itself, a holding's company, or the entity's first company."""
    if c.get("view") == "companies":
        return c["key"], c["row"]
    if c.get("view") in ("shareholders", "directors") and c.get("row"):
        k = c["row"].get("entity_key")
        got = companies_by_key(conn, [k]) if k else {}
        return (k, got[k]) if k in got else (None, None)
    for m in c.get("members") or []:
        # by its view, or by its ref where pub.names lacks the row (a company joined by its business number has no
        # view: JONES & COOPER (1995) LIMITED drew nothing, Arthur, 8 December 2026)
        if m.get("view") == "companies" or COMPANY_REF.match(str(m.get("ref") or "")):
            got = companies_by_key(conn, [str(m["key"])])
            if got:
                return str(m["key"]), got[str(m["key"])]
    return None, None


def percent(f: Fraction) -> str:
    x = float(f) * 100
    return f"{x:.0f}%" if abs(x - round(x)) < 0.05 else (f"{x:.1f}%" if x >= 1 else f"{x:.2g}%")


def company_holder(r: dict) -> bool:
    return (r.get("shareholder_type") or "").strip().lower() not in ("individual", "person")


def ownership(conn, c: dict, depth: int, pic: Picture) -> dict:
    """Holders up the chain from the centre's company, `depth` levels. Returns the stats (levels reached, companies,
    holdings, cycles, unresolved, cut, timing)."""
    stats = {"levels": 0, "companies": 1, "holdings": 0, "cycles": 0, "met_twice": 0, "unresolved": 0, "cut": 0, "by_name": 0}
    key, row = company_start(conn, c)
    if key is None:
        pic.notes.append("beneficial ownership starts from a company: this entity has no company record")
        return stats
    root = f"companies:{key}"
    pic.node(root, short(row.get("name") or key, 90), kind="organisation", view="companies", href=dossier_href(root), depth=0,
             status=row.get("status") or "")
    if c["id"] != root and c["id"] in pic.nodes:
        pic.edge(c["id"], root, "other", "its company record", grade="confirmed")
    seen = {key: 0}
    frontier = [key]
    for level in range(1, depth + 1):
        if not frontier or pic.full():
            break
        stats["levels"] = level
        got = holdings(conn, frontier)
        by_company: dict = {}
        for r in got:
            by_company.setdefault(r["entity_key"], []).append(r)
        # the company holders' own company rows, by number where filed, else by name, for the whole level at once
        names = sorted({(r.get("name") or "").strip() for r in got
                        if company_holder(r) and not r.get("suppressed") and not r.get("holder_nzbn") and (r.get("name") or "").strip()})
        by_name = companies_by_name(conn, names)
        by_nzbn = companies_by_nzbn(conn, sorted({r["holder_nzbn"] for r in got if company_holder(r) and r.get("holder_nzbn")}))
        nxt = []
        for ckey in frontier:
            rows = by_company.get(ckey, [])
            cid = f"companies:{ckey}"
            if not rows:
                if cid in pic.nodes:
                    pic.nodes[cid]["note"] = "no holders in the latest file"
                continue
            parcels: dict = {}
            for r in rows:
                parcels.setdefault(r.get("parcel") or f"row:{r['key']}", []).append(r)
            issued = sum((max(Decimal(x.get("shares") or 0) for x in rs) for rs in parcels.values()), Decimal(0))
            ordered = sorted(parcels.items(), key=lambda kv: (-max(Decimal(x.get("shares") or 0) for x in kv[1]), kv[0]))
            if cid in pic.nodes:
                pic.nodes[cid]["issued"] = str(issued)
            shown_parcels = ordered[:PER_COMPANY]
            if len(ordered) > PER_COMPANY:
                rest = sum((max(Decimal(x.get("shares") or 0) for x in rs) for _, rs in ordered[PER_COMPANY:]), Decimal(0))
                share = f" ({percent(Fraction(rest) / Fraction(issued))} of its shares, computed)" if issued else ""
                pic.notes.append(f"{len(ordered) - PER_COMPANY:,} more holdings of {pic.nodes.get(cid, {}).get('label', ckey)} "
                                 f"not drawn{share}; the {PER_COMPANY} largest are")
            for parcel, rs in shown_parcels:
                if pic.full():                      # counted, not drawn: the picture says how many
                    pic.dropped += 1
                    continue
                shares = max(Decimal(x.get("shares") or 0) for x in rs)
                frac = Fraction(shares) / Fraction(issued) if issued else None
                label = (f"{percent(frac)} ({shares:,} of {issued:,} shares)" if frac is not None else f"{shares:,} shares")
                share = {"share": float(frac) if frac is not None else None, "shares": str(shares), "issued": str(issued),
                         "computed": COMPUTED}
                stats["holdings"] += 1
                if len(rs) > 1:
                    pid = f"parcel:{ckey}:{parcel}"
                    if not pic.node(pid, f"held jointly by {len(rs)}", kind="parcel", depth=level,
                                    note="one parcel filed with several holders: they hold it together"):
                        continue
                    pic.edge(pid, cid, "shareholding", label, **share)
                    for r in rs:
                        hid = holder(conn, r, level, pic, by_name, by_nzbn, seen, nxt, stats, joint=True)
                        if hid:
                            if pic.nodes[hid].pop("_cycle", False) and reaches(pic, cid, hid):
                                pic.nodes[hid]["cycle"] = True
                                stats["cycles"] += 1
                            pic.edge(hid, pid, "shareholding", "joint holder", grade="filed")
                else:
                    hid = holder(conn, rs[0], level, pic, by_name, by_nzbn, seen, nxt, stats)
                    if hid:
                        met = pic.nodes[hid].pop("_cycle", False)
                        cyc = bool(met) and reaches(pic, cid, hid)
                        if cyc:
                            pic.nodes[hid]["cycle"] = True
                            stats["cycles"] += 1
                        pic.edge(hid, cid, "shareholding", label + (" · cycle: stopped" if cyc else ""), cycle=cyc or None, **share)
        frontier = nxt
    for k in frontier:                                       # the depth edge: one more level on a click
        nid = f"companies:{k}"
        if nid in pic.nodes:
            pic.nodes[nid]["more"] = True
            stats["cut"] += 1
    effective(pic, root)
    pic.notes.append("Each share is " + COMPUTED + "; an effective share multiplies the steps of every path where each "
                     "step states one (computed, never as filed). A company holder is followed by its name where one "
                     "company in the register carries it: the bulk file gives no business number for a holder.")
    return stats


def holder(conn, r: dict, level: int, pic: Picture, by_name: dict, by_nzbn: dict, seen: dict, nxt: list, stats: dict,
           joint: bool = False) -> str:
    """The node for one holding's holder; a company holder resolved to its company and queued for the next level."""
    suppressed = bool(r.get("suppressed"))
    name = SUPPRESSED if suppressed else short(r.get("name") or "(no name filed)", 90)
    tags = [] if suppressed else tags_of(r.get("name") or "")
    note = NO_BENEFICIARIES if "trustee" in tags or "nominee" in tags else ""
    if company_holder(r) and not suppressed:
        crow, how, n = None, "", 0
        if r.get("holder_nzbn") and r["holder_nzbn"] in by_nzbn:
            crow, how, n = by_nzbn[r["holder_nzbn"]], "number", 1
        else:
            found = by_name.get((r.get("name") or "").strip().upper(), [])
            live = [x for x in found if x.get("in_latest") and (x.get("status") or "").lower().startswith("registered")]
            n = len(found)
            if len(found) == 1:
                crow, how = found[0], "name"
            elif len(live) == 1:
                crow, how = live[0], "name, the one registered"
        if crow is not None:
            ck = crow["key"]
            nid = f"companies:{ck}"
            if ck in seen:
                stats["met_twice"] += 1
                if nid in pic.nodes:
                    pic.nodes[nid]["_cycle"] = True
                    pic.nodes[nid]["tags"] = sorted(set(pic.nodes[nid].get("tags", [])) | {"met twice"})
                return nid if nid in pic.nodes else ""
            if not pic.node(nid, short(crow.get("name") or ck, 90), kind="organisation", view="companies", href=dossier_href(nid),
                            depth=level, joint=joint or None, tags=tags, note=note, status=crow.get("status") or "",
                            matched=("by its business number" if how == "number" else
                                     f"by name only ({n} compan{'y' if n == 1 else 'ies'} carr{'ies' if n == 1 else 'y'} it): near")):
                return ""
            if how != "number":
                stats["by_name"] += 1
            seen[ck] = level
            stats["companies"] += 1
            nxt.append(ck)
            return nid
        stats["unresolved"] += 1
        note = "; ".join(x for x in (note, f"not followed: {n} companies carry this name" if n else
                                      "not followed: no company of this name in the register (overseas, a trust or another body)") if x)
    nid = f"shareholders:{r['key']}"
    kind = "person" if not company_holder(r) else "organisation"
    return nid if pic.node(nid, name, kind=kind, view="shareholders", href="" if suppressed else dossier_href(nid), depth=level,
                           joint=joint or None, tags=tags, note=note, suppressed=suppressed or None) else ""


def issued_of(rows: list) -> Decimal:
    """A company's issued shares as its latest holdings file them: the sum over its parcels of each parcel's shares
    (joint holders file one parcel several times)."""
    parcels: dict = {}
    for r in rows:
        k = r.get("parcel") or f"row:{r['key']}"
        parcels[k] = max(parcels.get(k, Decimal(0)), Decimal(r.get("shares") or 0))
    return sum(parcels.values(), Decimal(0))


def downstream(conn, c: dict, down: int, pic: Picture, root: str = None) -> dict:
    """The companies the centre holds shares in, `down` levels (Arthur, 6 December 2026: "make the beneficial ownership
    expandable downstream so we can see the holdings of the entity we have open"): a company's holdings found by its
    name as a holder (the bulk file gives no business number for a holder: near, said so), a person's by their own
    shareholder rows. Each held company is drawn one level below zero (depth -1, -2 ...), an edge from the holder to it
    with the share of the held company's issued shares (computed); the last level carries `down_more` for a click."""
    stats = {"down_levels": 0, "held": 0, "held_cut": 0}
    if down <= 0:
        return stats
    # a company's own record (opened, or in the entity's group) holds by its name; a holding or a directorship opened
    # is a person's (or a body's) record, never its company's, so it holds by its own rows
    key, row = company_start(conn, c) if c.get("view") not in ("shareholders", "directors") else (None, None)
    if key is not None:
        start = {f"companies:{key}": ("name", [row.get("name") or ""])}
    else:                                       # a person or a body with no company record: its own holdings
        own = [str(m["key"]) for m in c.get("members") or [] if m.get("view") == "shareholders"]
        if c.get("view") == "shareholders" and c.get("key"):
            own.append(str(c["key"]))
        if not own:
            pic.notes.append("holdings start from a company or a shareholder record: this entity has neither")
            return stats
        start = {c["id"]: ("rows", own)}
    frontier, seen = start, {k for k in start}
    for level in range(1, down + 1):
        if not frontier or pic.full():
            break
        stats["down_levels"] = level
        by_holder: dict = {}
        names = [n for how, xs in frontier.values() if how == "name" for n in xs]
        got_by_name = held_by_names(conn, names)
        for nid, (how, xs) in frontier.items():
            if how == "name":
                want = {x.strip().upper() for x in xs if x}
                by_holder[nid] = [r for r in got_by_name if (r.get("name") or "").strip().upper() in want]
            else:
                by_holder[nid] = held_rows(conn, xs)
        held_keys = sorted({r["entity_key"] for rs in by_holder.values() for r in rs})
        issued = {}
        for r in holdings(conn, held_keys):
            issued.setdefault(r["entity_key"], []).append(r)
        crows = companies_by_key(conn, held_keys)
        nxt = {}
        for nid, rs in by_holder.items():
            if not rs:
                if nid in pic.nodes:
                    pic.nodes[nid]["note_down"] = "holds no shares in the latest file (as far as its name finds)"
                continue
            per: dict = {}
            for r in rs:                            # one stake per held company: its parcels summed
                per.setdefault(r["entity_key"], []).append(r)
            stakes = []
            for ek, xs in per.items():
                mine = issued_of(xs)
                of = issued_of(issued.get(ek, []))
                stakes.append((Fraction(mine) / Fraction(of) if of else None, mine, of, ek, xs))
            stakes.sort(key=lambda t: (-(t[0] or 0), t[3]))
            if len(stakes) > PER_HOLDER:
                stats["held_cut"] += len(stakes) - PER_HOLDER
                pic.notes.append(f"{len(stakes) - PER_HOLDER:,} more holdings of {pic.nodes.get(nid, {}).get('label', nid)} "
                                 f"not drawn; the {PER_HOLDER} largest stakes are")
            for frac, mine, of, ek, xs in stakes[:PER_HOLDER]:
                if pic.full():
                    pic.dropped += 1
                    continue
                cr = crows.get(ek) or {}
                cid = f"companies:{ek}"
                if cid not in pic.nodes:
                    pic.node(cid, short(cr.get("name") or ek, 90), kind="organisation", view="companies",
                             href=dossier_href(cid), depth=-level, status=cr.get("status") or "", held=True,
                             joint=(len({x.get("parcel") for x in xs}) < len(xs)) or None,
                             matched=("by the holder's name as filed (near: the file gives no business number)"
                                      if how_of(frontier, nid) == "name" else None))
                    stats["held"] += 1
                    if cid not in seen:
                        seen.add(cid)
                        nxt[cid] = ("name", [cr.get("name") or ""])
                label = (f"{percent(frac)} ({mine:,} of {of:,} shares)" if frac is not None else f"{mine:,} shares")
                pic.edge(nid, cid, "shareholding", label, share=float(frac) if frac is not None else None,
                         shares=str(mine), issued=str(of), computed=COMPUTED, down=True)
        frontier = nxt
    for cid in frontier:                        # the depth edge downstream: one more level on a click
        if cid in pic.nodes:
            pic.nodes[cid]["down_more"] = True
    if stats["held"]:
        pic.notes.append("Holdings above: the companies it holds shares in, by the latest file. A company's own holdings "
                         "are found by its name as a holder (the bulk file gives no business number for a holder), so "
                         "another body of the same name would be counted with it.")
    return stats


def how_of(frontier: dict, nid: str) -> str:
    return (frontier.get(nid) or ("", []))[0]


def reaches(pic: Picture, a: str, b: str) -> bool:
    """Whether `b` is on a holder-to-company path from `a` down to the root: a holding of `a` by `b` closes a cycle."""
    down: dict = {}
    for e in pic.edges:
        down.setdefault(e["from"], []).append(e["to"])
    todo, seen = [a], set()
    while todo:
        n = todo.pop()
        if n == b:
            return True
        if n not in seen:
            seen.add(n)
            todo.extend(down.get(n, []))
    return False


def effective(pic: Picture, root: str) -> None:
    """Each node's effective share of the root: the sum over its paths to the root of the product of the steps' shares,
    where every step states one; a node on a cycle is left without one."""
    up: dict = {}
    for e in pic.edges:
        if e["cat"] == "shareholding":
            up.setdefault(e["from"], []).append(e)
    memo: dict = {}

    def walk(n: str, path: frozenset):
        if n == root:
            return Fraction(1)
        if n in memo:
            return memo[n]
        total, ok = Fraction(0), False
        for e in up.get(n, []):
            if e["to"] in path:
                return None
            if e["label"] == "joint holder":
                step = Fraction(1)
            elif e.get("share") is None:
                continue
            else:
                step = Fraction(e["share"]).limit_denominator(10 ** 12)
            below = walk(e["to"], path | {n})
            if below is None:
                return None
            total += step * below
            ok = True
        memo[n] = total if ok else None
        return memo[n]

    for nid, node in pic.nodes.items():
        if nid == root:
            continue
        got = walk(nid, frozenset())
        if got is not None and node.get("kind") != "parcel":
            node["effective"] = float(got)


# ── the answer ──────────────────────────────────────────────────────────────────────────────────────────────────

def data(conn, ref: str, mode: str = "connections", depth: int = DEPTH, kinds=None, down: int = DOWN) -> dict:
    """The graph of `ref` as JSON-ready data: {'ok','centre','mode','depth','nodes','edges','notes','categories',
    'stats','took_ms'}; 'why' and no nodes where nothing is drawn."""
    t0 = time.monotonic()
    mode = mode if mode in MODES else "connections"
    kinds = set(kinds) if kinds else set(KEYS)
    depth = depth_of(depth, least=0)
    down = max(0, min(MAX_DEPTH, int(down or 0)))
    base = {"mode": mode, "depth": depth, "down": down, "categories": [{"key": k, "label": l, "colour": c, "on": on} for k, l, c, on in CATEGORIES]}
    c = centre_of(conn, ref)
    if c.get("why"):
        return {**base, "ok": False, "centre": parse(ref), "why": c["why"], "nodes": [], "edges": [], "notes": [], "stats": {},
                "took_ms": round((time.monotonic() - t0) * 1000)}
    if mode != "connections" and not c.get("view"):
        # an entity with a company record is drawn as that record: one node for the company, never the entity and its
        # company record side by side (Arthur, 8 December 2026: "we dont want to be displaying duplicate records")
        key, _row = company_start(conn, c)
        if key is not None:
            own = centre_of(conn, f"companies:{key}")
            if not own.get("why"):
                c = own
    pic = Picture()
    pic.node(c["id"], c["label"], kind=c.get("kind") or "", view=c.get("view") or "", href=dossier_href(c["id"]), centre=True,
             depth=0)
    stats = {}
    if mode == "connections":
        connections(conn, c, kinds, pic)
    else:
        stats = ownership(conn, c, depth, pic) if depth else {}
        stats.update(downstream(conn, c, down, pic))
        stats["folded"] = pic.fold(conn)
    out = pic.out()
    for n in out["nodes"]:
        n.pop("_cycle", None)
    return {**base, "ok": True, "centre": c["id"], **out, "stats": stats, "took_ms": round((time.monotonic() - t0) * 1000)}


def to_json(x: dict) -> str:
    return json.dumps(x, ensure_ascii=False, default=str)


def answer(conn, qs: dict) -> dict:
    """GET /panoptic/graph.json?d=&mode=&depth=&k=."""
    one = lambda k: (qs.get(k) or [""])[0]
    raw = one("depth")
    return data(conn, one("d"), one("mode") or "connections", depth_of(raw if raw != "" else DEPTH, least=0),
                kinds_of(qs.get("k")), down=depth_of(one("down") if one("down") != "" else DOWN, least=0))


# ── the HTML ────────────────────────────────────────────────────────────────────────────────────────────────────

CSS = """
.pg-graph{border:1px solid var(--line,#d8dee5);background:var(--paper,#fff);border-radius:6px;padding:.6rem .8rem;margin:1rem 0;
  font-family:var(--body,system-ui,sans-serif);color:var(--ink,#15202b)}
.pg-graph h2{font:600 18px/1.2 var(--head,Georgia,serif);margin:0 0 .4rem}
.pg-bar{display:flex;flex-wrap:wrap;gap:.4rem 1rem;align-items:center;font-size:12px;color:var(--mute,#5b6876)}
.pg-mode{display:inline-flex;border:1px solid var(--line,#d8dee5);border-radius:6px;overflow:hidden}
.pg-mode button{font:inherit;font-size:13px;border:0;background:transparent;color:var(--ink,#15202b);padding:.3rem .7rem;cursor:pointer}
.pg-mode button[aria-pressed=true]{background:var(--chip,#e6ecf1);font-weight:600}
.pg-kinds{display:flex;flex-wrap:wrap;gap:.2rem .7rem;border:0;margin:0;padding:0}
.pg-kinds label{display:inline-flex;align-items:center;gap:.25rem;cursor:pointer}
.pg-kinds i{display:inline-block;width:14px;height:3px;border-radius:2px}
.pg-kinds i.dash{background:repeating-linear-gradient(90deg,#5b6876 0 4px,transparent 4px 7px)!important}
.pg-graph[data-mode=ownership] .pg-kinds{display:none}
.pg-canvas{overflow:auto;max-height:70vh;margin-top:.5rem;border-top:1px solid var(--line,#d8dee5);position:relative}
.pg-capture{display:flex;gap:.35rem;align-items:center;margin-left:auto}
.pg-capture input[type=text]{font:inherit;font-size:13px;padding:.25rem .45rem;border:1px solid var(--line,#d8dee5);
  border-radius:5px;width:14rem;background:var(--paper,#fff);color:var(--ink,#15202b)}
.pg-capture button{font:600 12.5px inherit;padding:.3rem .7rem;border-radius:5px;border:0;cursor:pointer;
  background:var(--accent,#1d5d6b);color:#fff}
.pg-capture button:focus-visible,.pg-capture input:focus-visible{outline:2px solid var(--accent,#1d5d6b);outline-offset:1px}
.pg-hover{position:absolute;display:none;z-index:2;min-width:13rem;max-width:20rem;background:var(--paper,#fff);
  border:1px solid var(--line,#d8dee5);border-radius:6px;box-shadow:0 2px 8px rgba(21,32,43,.16);padding:.45rem .55rem;
  font-size:12.5px;line-height:1.35}
.pg-hover-name{font-weight:600;margin-bottom:.25rem}
.pg-hover a,.pg-hover button{display:block;width:100%;text-align:left;font:inherit;color:var(--ink,#15202b);
  background:transparent;border:0;border-top:1px solid var(--line,#d8dee5);padding:.3rem 0;cursor:pointer;text-decoration:none}
.pg-hover a:hover,.pg-hover button:hover,.pg-hover a:focus-visible,.pg-hover button:focus-visible{text-decoration:underline}
.pg-hover-said{display:block;color:var(--mute,#5b6876);border-top:1px solid var(--line,#d8dee5);padding:.3rem 0}
.pg-side{position:fixed;top:0;right:0;bottom:0;z-index:60;display:none;width:min(44rem,94vw);overflow:auto;
  background:var(--paper,#fff);color:var(--ink,#15202b);border-left:1px solid var(--line,#d8dee5);
  box-shadow:-6px 0 18px rgba(21,32,43,.18);padding:1rem 1.3rem 2rem}
.pg-side-close{float:right;font-size:22px;line-height:1;background:none;border:0;cursor:pointer;color:inherit;padding:.1rem .3rem}
.pg-side-full{display:inline-block;font-size:12.5px;margin-bottom:.6rem;color:var(--accent,#0f6e6e)}
.pg-side-body .pp-dossier{margin:0}
.pg-canvas svg{display:block;font-family:var(--body,system-ui,sans-serif)}
.pg-canvas svg text{font:11px var(--body,system-ui,sans-serif);fill:#15202b;paint-order:stroke;stroke:#fff;stroke-width:3px;
  stroke-linejoin:round}
.pg-canvas .n text.sub{font-size:10px;fill:#5b6876}
.pg-canvas .n.c text{font-weight:700;font-size:12px}
.pg-canvas .n{cursor:pointer}
.pg-canvas .n circle,.pg-canvas .n rect{fill:#fff;stroke:#15202b;stroke-width:1.2}
.pg-canvas .n.c circle,.pg-canvas .n.c rect{fill:#e6ecf1;stroke-width:2}
.pg-canvas .n.sel circle,.pg-canvas .n.sel rect{stroke:#0f6e6e;stroke-width:3}
.pg-canvas .e text{font:10px var(--data,ui-monospace,monospace);fill:#5b6876}
.pg-tiers{position:sticky;top:0;height:0;z-index:2}
.pg-tiers span{position:absolute;top:2px;transform:translateX(-50%);white-space:nowrap;font:600 10.5px var(--body,system-ui,sans-serif);
  letter-spacing:.06em;text-transform:uppercase;color:#5b6876;background:rgba(255,255,255,.92);padding:1px 6px;border-radius:3px}
.pg-canvas .plus{fill:#0f6e6e;cursor:pointer}
.pg-canvas .plus text{fill:#fff;stroke:none;font-weight:700;font-size:13px}
.pg-info{font-size:13px;margin:.4rem 0 0;min-height:1.2em}
.pg-info a,.pg-info button{font:inherit;color:var(--accent,#0f6e6e);background:none;border:0;padding:0;cursor:pointer;text-decoration:underline}
.pg-tag{font:11px var(--data,ui-monospace,monospace);background:var(--chip,#e6ecf1);border-radius:3px;padding:0 .3rem;margin-left:.3rem}
.pg-notes{font-size:12px;color:var(--mute,#5b6876);margin:.4rem 0 0}
.pg-notes li{margin:.1rem 0}
"""


def section(ref: str, mode: str = "connections") -> str:
    """The graph's block for the dossier: a container, the edge-category tick boxes, the mode switch, the script tag.
    It reads nothing: the script asks /panoptic/graph.json for `ref` when the page loads."""
    from products.board import assets
    ref = parse(ref)
    mode = mode if mode in MODES else "connections"
    boxes = "".join(
        f'<label><input type="checkbox" value="{k}"{" checked" if on else ""}>'
        f'<i class="{"dash" if k == "near" else ""}" style="background:{c}"></i>{esc(l)}</label>'
        for k, l, c, on in CATEGORIES)
    pressed = lambda m: "true" if m == mode else "false"
    return (f'<style>{CSS}</style>'
            f'<section class="pg-graph" data-ref="{esc(ref)}" data-src="{JSON}" data-mode="{mode}" data-depth="{DEPTH}" '
            f'aria-label="graph">'
            f'<h2>Graph</h2>'
            f'<div class="pg-bar"><div class="pg-mode" role="group" aria-label="mode">'
            f'<button type="button" data-mode="connections" aria-pressed="{pressed("connections")}">Connections</button>'
            f'<button type="button" data-mode="ownership" aria-pressed="{pressed("ownership")}">Beneficial ownership</button></div>'
            f'<fieldset class="pg-kinds" aria-label="edge categories">{boxes}</fieldset>'
            f'<form class="pg-capture" method="post" action="/panoptic/watch"><input type="hidden" name="do" value="capture">'
            f'<input type="hidden" name="items" value="[]">'
            f'<input type="text" name="name" maxlength="80" required aria-label="name for the new watchlist" '
            f'placeholder="name for the new watchlist">'
            f'<button type="submit" title="every person and organisation drawn, as one new watchlist">Capture watchlist</button>'
            f'</form></div>'
            f'<div class="pg-canvas"><p class="pg-notes">drawing the graph…</p></div>'
            f'<p class="pg-info" aria-live="polite"></p><ul class="pg-notes"></ul>'
            f'<noscript><p class="pg-notes">The graph needs script; the records are listed on this page.</p></noscript>'
            f'</section><script src="{esc(assets.url("panoptic-graph.js"))}" defer></script>')


def page(qs: dict) -> str:
    """GET /panoptic/graph?d=<ref>: the section alone, for testing it before the dossier carries it."""
    ref = (qs.get("d") or [""])[0]
    mode = (qs.get("mode") or ["connections"])[0]
    if not parse(ref):
        return ('<p class="po-why">no entity or record named: add ?d=&lt;view&gt;:&lt;key&gt; or ?d=entity:&lt;group&gt;</p>')
    return section(ref, mode)
