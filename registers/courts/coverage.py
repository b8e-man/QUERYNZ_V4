"""How whole the courts lane is, by the courts' own numbering and by what is read
(Arthur, 3 December 2026: the courts plan, docs/research/courts-plan-2026-12-03.md,
tranche 4; the lane's check prints it every night).

  numbering   per court code and year, the neutral citations held ("[2025] NZHC 1234")
              against the highest number held that year: a number below the highest that
              no document carries is a gap. A court that publishes every decision it
              numbers (PUBLISHES_ALL) is short when under WHOLE of its numbers are held in
              a closed year; a court that numbers every decision but publishes a selection
              (the District, Family and Youth Courts) is counted, never short: its gaps are
              mostly decisions never published, and the test there is the court's own
              listing (Judicial Decisions Online), asked of the provider.
  unread      per profile, documents read, waiting on a reader, set aside; and the
              documents no profile recognises, by host. A profile is short when over
              UNREAD of its documents are not read.

Pure: `numbering(citations, year_now)` and `unread(rows)` take rows and give dicts;
`account(conn, t)` reads them. No name is ever read: citations and counts only.
"""
import re

#: the neutral citation, whole: "[2025] NZHC 1234"
CITATION = re.compile(r"^\[(\d{4})\] (NZ[A-Za-z]+) (\d{1,5})$")
#: courts and tribunals that publish (nearly) every decision they number: a gap there is a decision not held
PUBLISHES_ALL = {"NZSC", "NZEmpC", "NZERA", "NZHRRT", "NZREADT", "NZLCDT", "NZIACDT", "NZSSAA", "NZLVT"}
#: courts that number every decision and publish a selection: counted, never short. The High Court and the Court of
#: Appeal number their minutes and suppressed decisions too (3 December 2026: the High Court's closed years hold 47 to
#: 62% of their numbers, against the provider's comparison index of 31,982 published, 29,634 held); their test is the
#: provider's comparison (its `gaps` tool) and the court's own listing, never the numbering alone
SELECTIVE = {"NZDC", "NZFC", "NZYC", "NZHC", "NZCA", "NZEnvC"}
WHOLE = 0.90
UNREAD = 0.10
#: a year whose numbering is still running is never short
OPEN_YEARS = 1


def numbering(citations, year_now: int) -> dict:
    """{(code, year): {"held", "top", "share", "short"}} from an iterable of citations (None and odd forms skipped)."""
    seen = {}
    for c in citations:
        m = CITATION.match(c or "")
        if not m:
            continue
        year, code, n = int(m.group(1)), m.group(2), int(m.group(3))
        if year > year_now or n == 0:
            continue                                     # a mistyped year ("[2103] NZHC") is the document's slip
        seen.setdefault((code, year), set()).add(n)
    out = {}
    for (code, year), nums in seen.items():
        top = max(nums)
        share = len(nums) / top
        closed = year <= year_now - OPEN_YEARS
        out[(code, year)] = {"held": len(nums), "top": top, "share": round(share, 3),
                             "short": bool(code in PUBLISHES_ALL and closed and share < WHOLE)}
    return dict(sorted(out.items()))


def by_court(cells: dict) -> dict:
    """{code: {"held", "top", "share", "short years"}} summed over the years."""
    out = {}
    for (code, year), c in cells.items():
        o = out.setdefault(code, {"held": 0, "top": 0, "short years": []})
        o["held"] += c["held"]
        o["top"] += c["top"]
        if c["short"]:
            o["short years"].append(year)
    for o in out.values():
        o["share"] = round(o["held"] / o["top"], 3) if o["top"] else None
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["top"]))


def unread(rows) -> dict:
    """rows: (profile or None, outcome, host, count). {profile: {"documents", "read", "waiting", "set aside", "share
    unread", "short"}}; the documents no profile recognises under "(none)", with their hosts."""
    out = {}
    for profile, outcome, host, n in rows:
        p = out.setdefault(profile or "(none)", {"documents": 0, "read": 0, "waiting": 0, "set aside": 0, "caught": 0})
        p["documents"] += n
        key = "read" if outcome == "read" else "waiting" if (outcome or "").startswith("waiting") else \
              "caught" if outcome == "caught" else "set aside"
        p[key] += n
        if profile is None and outcome != "caught":
            p.setdefault("hosts", {})
            p["hosts"][host or "?"] = p["hosts"].get(host or "?", 0) + n
    for name, p in out.items():
        p["share unread"] = round(1 - p["read"] / p["documents"], 3) if p["documents"] else 0.0
        p["short"] = name != "(none)" and p["share unread"] > UNREAD
        if "hosts" in p:
            p["hosts"] = dict(sorted(p["hosts"].items(), key=lambda kv: -kv[1]))
    return dict(sorted(out.items(), key=lambda kv: -kv[1]["documents"]))


def account(conn, t, year_now: int) -> dict:
    cites = (r[0] for r in conn.execute(f"SELECT citation FROM {t('judgments')} WHERE citation IS NOT NULL"))
    cells = numbering(cites, year_now)
    rows = conn.execute(f"SELECT profile, outcome, split_part(split_part(url, '://', 2), '/', 1), count(*) "
                        f"FROM {t('documents')} GROUP BY 1, 2, 3").fetchall()
    from registers.courts import read as R
    named = dict(conn.execute(f"SELECT reason, count(*) FROM {t('set_aside')} WHERE stage = 'recognise' AND reason IN (%s, %s, %s) "
                              "GROUP BY 1", (R.NOT_OURS_TENANCY, R.NOT_OURS_LIST, R.NOT_YET_WAI_SERIES)).fetchall())
    return {"numbering": by_court(cells), "cells": cells, "unread": unread(rows), "named": named}


def lines(acc: dict, top_courts: int = 12, top_hosts: int = 6) -> list:
    """The check's printed lines: plain words, counts only."""
    out = []
    for code, c in list(acc["numbering"].items())[:top_courts]:
        kind = "selective" if code in SELECTIVE else "publishes all" if code in PUBLISHES_ALL else "unknown"
        short = f"; short in {', '.join(map(str, sorted(c['short years'])))}" if c["short years"] else ""
        out.append(f"numbering {code} ({kind}): {c['held']} of {c['top']} numbers held ({c['share']:.0%}){short}")
    for name, p in acc["unread"].items():
        hosts = ""
        if p.get("hosts"):
            hosts = " (" + ", ".join(f"{h} {n}" for h, n in list(p["hosts"].items())[:top_hosts]) + ")"
        flag = " SHORT" if p["short"] else ""
        out.append(f"unread {name}: {p['documents'] - p['read']} of {p['documents']} not read "
                   f"({p['share unread']:.0%}; waiting {p['waiting']}, set aside {p['set aside']}, caught {p['caught']}){flag}{hosts}")
    for reason, n in sorted((acc.get("named") or {}).items()):
        out.append(f"unread (none), named: {n} {reason}")
    return out
