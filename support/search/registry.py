"""The lanes the search store indexes: one declaration file each, support/search/lanes/<lane>.toml, so the S2 agents
never edit one shared file. The order is the backfill's (workplan S6: news first). A `planned` source is listed and
not indexed; it becomes `built` when its lane publishes the text view the file names and its tests pass."""
from __future__ import annotations

import glob
import os
import tomllib

from support.search.adapter import Source

LANES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lanes")
#: lanes never indexed, and why: a declaration file for one is a problem, whatever its state (track S2, 6 December 2026)
NEVER = {"papers_past": "hard limit 17: Papers Past is searched, not mined; it is searched inside the history product "
                        "alone (registers/papers_past, its own search) and its text never enters this store"}
_FIELDS = set(Source.__dataclass_fields__) - {"extra", "kinds"}


def load(path: str) -> Source:
    with open(path, "rb") as f:
        d = tomllib.load(f)
    lane = os.path.splitext(os.path.basename(path))[0]
    if d.get("lane", lane) != lane:
        raise ValueError(f"{path}: lane {d.get('lane')!r} is not the file's name")
    known = {k: v for k, v in d.items() if k in _FIELDS}
    known.update(lane=lane, kinds=tuple(d.get("kinds") or ()))
    known.setdefault("state", "planned")
    return Source(**known, extra={k: v for k, v in d.items() if k not in _FIELDS and k not in ("kinds", "order")})


def sources(directory: str = None) -> dict:
    """lane -> Source, in backfill order (each file's `order`, then name)."""
    paths = sorted(glob.glob(os.path.join(directory or LANES_DIR, "*.toml")))
    orders = {}
    for p in paths:
        with open(p, "rb") as f:
            orders[p] = tomllib.load(f).get("order", 999)
    return {s.lane: s for s in (load(p) for p in sorted(paths, key=lambda p: (orders[p], p)))}


def problems(directory: str = None) -> list:
    out = [f"{lane}: {p}" for lane, s in sources(directory).items() for p in s.problems()]
    return out + [f"{lane}: never indexed ({why})" for lane, why in NEVER.items() if lane in sources(directory)]
