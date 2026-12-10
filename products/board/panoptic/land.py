"""Land in the shared report (Arthur, 10 December 2026: "build it all into the shared report. get rid of the farm
report"): the titles the party holds and the titles its people hold, with everyone each title names beside them, read
from the LINZ titles and their owners (pub.linz_titles, pub.linz_title_owners).

The party's titles are those an owner of which is filed under the party's exact name. Its people's are those an owner
of which is filed under the person's exact full name, a middle name present: a name is not a person, so each is said
to be a same name only. A title whose owners include a company with "trustee" in its name is said to be usually held
in a trust (a family trust's land is filed under its trustees' names; who benefits is in no public register). A street
address is never read here: a title shows its number, its district, its type and its legal description."""
from __future__ import annotations

from products.board.panes import esc

#: a person's name held by more titles than this is listed as a count only: too common a name to list
MOST_A_NAME = 15
#: the most titles listed for the party
MOST_TITLES = 60
TRUSTEE_WORDS = ("trustee", "trust company", "trust limited", "nominee")


def _people(report: dict) -> list:
    """The party's own people (its directors and shareholders who are persons), or the person the report starts from."""
    subj = report.get("subject") or {}
    sref = subj.get("ref") or ""
    if not sref.startswith("companies:"):
        return [subj.get("title") or ""] if subj.get("kind") == "person" else []
    out = []
    for sec in report.get("sections") or ():
        for it in sec.get("items") or ():
            if (it.get("view") in ("directors", "shareholders") and it.get("via") == sref and not it.get("through")
                    and it.get("kind") == "person" and not it.get("suppressed") and it.get("title")):
                out.append(it["title"])
    return list(dict.fromkeys(out))


def _full(name: str) -> bool:
    return len((name or "").split()) >= 3


def _titles(conn, names: list) -> dict:
    """{lower(name): [title_no]} for the names, live titles only."""
    if not names:
        return {}
    out = {}
    for n, t in conn.execute(
            "SELECT lower(o.name), o.title_no FROM pub.linz_title_owners o JOIN pub.linz_titles t ON t.title_no = o.title_no "
            "WHERE lower(o.name) = ANY(%s) AND t.status = 'LIVE' GROUP BY 1, 2", ([n.lower() for n in names],)).fetchall():
        out.setdefault(n, []).append(t)
    return out


def _detail(conn, title_nos: list) -> dict:
    """{title_no: {district, type, issued, description, owners: [(name, kind)]}}."""
    if not title_nos:
        return {}
    out = {r[0]: {"district": r[1], "type": r[2], "issued": r[3], "description": r[4], "owners": []}
           for r in conn.execute("SELECT title_no, land_district, type, issued_on, estate_description FROM pub.linz_titles "
                                 "WHERE title_no = ANY(%s)", (title_nos,)).fetchall()}
    for t, name, kind in conn.execute("SELECT title_no, name, kind FROM pub.linz_title_owners WHERE title_no = ANY(%s) "
                                      "ORDER BY title_no, name", (title_nos,)).fetchall():
        if t in out and (name, kind) not in out[t]["owners"]:
            out[t]["owners"].append((name, kind))
    return out


def in_trust(owners: list) -> bool:
    return any(k != "individual" and any(w in (n or "").lower() for w in TRUSTEE_WORDS) for n, k in owners)


def gather(conn, report: dict) -> dict:
    """{'party': [title], 'people': [{name, titles: [title], count}]}; each title {title_no, …, owners, trust}."""
    subj = report.get("subject") or {}
    company = (subj.get("ref") or "").startswith("companies:")
    party_name = subj.get("title") or ""
    people = [p for p in _people(report) if _full(p)]
    held = _titles(conn, ([party_name] if company else []) + people)
    party = sorted(held.get(party_name.lower(), []))[:MOST_TITLES] if company else []
    listed = {p: sorted(held.get(p.lower(), [])) for p in people}
    # a title two of the party's people are named on together: corroborated, listed however common each name is
    by_title = {}
    for p, ts in listed.items():
        for t in ts:
            by_title.setdefault(t, set()).add(p)
    together = {t for t, ps in by_title.items() if len(ps) > 1}
    shown = {p: [t for t in ts if len(ts) <= MOST_A_NAME or t in together] for p, ts in listed.items()}
    det = _detail(conn, sorted(set(party) | {t for ts in shown.values() for t in ts}))

    def one(t):
        d = det.get(t) or {"owners": []}
        return dict(d, title_no=t, trust=in_trust(d["owners"]),
                    with_people=sorted(by_title.get(t, set())) if t in together else [])
    return {"party": [one(t) for t in party], "party_name": party_name, "company": company,
            "party_total": len(held.get(party_name.lower(), [])) if company else 0,
            "people": [{"name": p, "count": len(listed[p]), "common": len(listed[p]) > MOST_A_NAME,
                        "titles": [one(t) for t in ts]} for p, ts in shown.items() if listed[p]]}


def _table(titles: list, skip: str) -> str:
    rows = []
    for t in titles:
        others = [n for n, _ in t["owners"] if (n or "").lower() != skip.lower()]
        desc = (t.get("description") or "")[:140]
        issued = f'{t["issued"]:%Y}' if t.get("issued") else ""
        rows.append(f'<tr><td>{esc(t["title_no"])}</td><td>{esc(t.get("district") or "")}</td>'
                    f'<td>{esc(t.get("type") or "")}{" · " + issued if issued else ""}</td><td class="ld-desc">{esc(desc)}</td>'
                    f'<td>{esc(", ".join(others)) or "no one else"}'
                    + ('<br><span class="ld-trust">a trustee company is an owner: usually land held in a trust</span>'
                       if t["trust"] else "")
                    + (f'<br><span class="ld-both">{len(t["with_people"])} of the party\'s people are named on this title '
                       'together: very likely theirs</span>' if t.get("with_people") else "") + "</td></tr>")
    return ('<table class="ld-t"><tr><th>Title</th><th>District</th><th>Type</th><th>Legal description</th>'
            '<th>Held with</th></tr>' + "".join(rows) + "</table>")


def html(land: dict) -> str:
    """The land section: nothing when no title was found."""
    if not land["party"] and not land["people"]:
        return ""
    out = ['<details class="ld" open><summary>Land</summary>']
    if land["party"]:
        more = land["party_total"] - len(land["party"])
        out.append(f'<p class="ld-h">Titles held in the party\'s own name: {land["party_total"]:,}'
                   + (f' (the first {len(land["party"])} listed)' if more > 0 else "") + "</p>")
        out.append(_table(land["party"], land["party_name"]))
    elif land["company"]:
        out.append('<p class="ld-h">No title is held in the party\'s own name.</p>')
    for p in land["people"]:
        head = (f'Titles held under the name {esc(p["name"])}: {p["count"]:,}. Same name only, unless another of the '
                f'party\'s people is named on the title too.')
        if p["common"]:
            head += (" Too many to list, a common name: only the titles another of its people shares are listed."
                     if p["titles"] else " Too many to list: a common name.")
        if not p["titles"]:
            out.append(f'<p class="ld-h">{head}</p>')
            continue
        out.append(f'<p class="ld-h">{head}</p>' + _table(p["titles"], p["name"]))
    out.append('<p class="ld-note">From the LINZ titles register. A family trust\'s land is held in its trustees\' '
               'names; who benefits from a trust is in no public register.</p></details>')
    return "".join(out)


def parties(land: dict) -> list:
    """The people and companies the party's own titles name beside it, for the connected-parties CSV."""
    out = []
    for t in land["party"]:
        for n, k in t["owners"]:
            if (n or "").lower() != land["party_name"].lower():
                out.append((n, "person" if k == "individual" else "organisation", "Co-owner of land",
                            f'title {t["title_no"]}', "holds a title with the party", "", "", "yes", "confirmed",
                            "LINZ titles"))
    return out


CSS = """
.paper.civic .ld{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:.6rem 1rem;margin:1rem 0}
.paper.civic .ld summary{font-weight:600;cursor:pointer}
.paper.civic .ld-h{margin:.7rem 0 .3rem;font-size:14px}
.paper.civic .ld-t{border-collapse:collapse;width:100%;font-size:13px}
.paper.civic .ld-t th,.paper.civic .ld-t td{border-bottom:1px solid var(--line);padding:.3rem .45rem;text-align:left;vertical-align:top}
.paper.civic .ld-t th{font-size:11.5px;text-transform:uppercase;color:var(--mute)}
.paper.civic .ld-desc{color:var(--mute);max-width:28rem}
.paper.civic .ld-trust{font-size:12px;color:#8a5a00}
.paper.civic .ld-both{font-size:12px;color:#1d5f2e}
.paper.civic .ld-note{font-size:12.5px;color:var(--mute);margin:.6rem 0 0}
"""
