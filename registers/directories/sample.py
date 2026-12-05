"""The sample filler (plan 1b.6): `fill(conn, schema, items)` reads the records sample.list names (`key: record <kind>
<record sha256> [<file sha256>]` lines) from the document store, through this branch's own reading, into `schema` of the
sample database. No address enters git: a record is named by its hash. A document not in the store fails the fill,
naming its hash. No model is called and nothing is fetched. On 6 December 2026 the list is empty (no sample served), so
the fill makes the lane's tables empty."""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(os.path.dirname(HERE)))

from support.docstore.landing import path_for, read_bytes  # noqa: E402
from registers.directories import capture, load  # noqa: E402


def items_of(lines: list) -> list:
    out = []
    for line in lines:
        if not line.startswith("key: record "):
            continue
        parts = line.split()
        rsha, fsha = parts[3], (parts[4] if len(parts) > 4 else None)
        for sha in (rsha, fsha):
            if sha and not os.path.exists(path_for(sha)):
                raise LookupError(f"directories/sample.list names {sha}, which is not in the document store")
        rec = json.loads(read_bytes(rsha))
        corpus = "estate-yellow" if "yellow" in json.dumps(rec.get("urls") or rec.get("url") or "") else "estate-whitepages"
        out.append(capture.Item(corpus=corpus, seq=0, record_sha256=rsha, record=rec, file_sha256=fsha,
                                body=read_bytes(fsha) if fsha else None))
    return out


def fill(conn, schema: str, items: list) -> int:
    return load.build(conn, schema, items_of(items))["records"]
