"""The lane's text for the search store (track S2, 6 December 2026; contract docs/contracts/search.md, "Adapters").

The items are pub.court_search_text's rows, one a file (support/search/lanes/courts.toml), read as any declared view.
The text cannot be a view column: it is the court's file, read now by key, page by page, as the lane reads it
(read._texts_of): the text layer, and for a page with none the page reader's stored reading by its key (never a scan
of the readings store); a case page (HTML) as the text reader is sent it (read._page_text_for_model). A file any
suppression reaches is `held` by the view and its text is never read here.

    python -m registers.courts.search --database querynz_v4_sample --schema <scratch> [--max-batches N]

indexes the lane into a scratch schema of the sample database. Into the live store only the integrator's job runs
it (S6); a session never does.
"""
from __future__ import annotations

import argparse
import dataclasses
import sys

from support.search.adapter import Text, ViewAdapter, pages_text

LANE = "courts"


class CourtsAdapter(ViewAdapter):
    """ViewAdapter's items; the text read by the lane's own page rule."""
    reader_version = 1

    def __init__(self, source=None, store=None, data_of=None):
        from support.search import registry
        source = source or registry.sources()[LANE]
        super().__init__(source, store=store)
        self.reader = f"registers.courts.search {self.reader_version}"
        self._data_of = data_of

    def texts(self, conn, items) -> dict:
        out = {}
        for it in items:
            if it.state != "current":
                continue
            t = self.text_of(it.sha256)
            if t is not None:
                out[it.item_key] = t
        return out

    def text_of(self, sha256: str):
        """The file's text, its pages in order; None when the file is not in the store."""
        from registers.courts import read as R
        data = self._data(sha256)
        if data is None:
            return None
        if not data.startswith(b"%PDF"):
            page = R.case_page(data, "")
            return pages_text([R._page_text_for_model(page)[1]]) if page else Text("")
        if self._store is None:
            from support import reader as rd
            self._store = rd.Store()
        texts, _how, _unread = R._texts_of(data, sha256, self._store, R.profile_version(R.SCANNED))
        if not texts:
            return Text("")
        first, last = min(texts), max(texts)
        return pages_text([texts.get(p, "") for p in range(first, last + 1)], first=first)

    def _data(self, sha256: str):
        if self._data_of is not None:
            return self._data_of(sha256)
        import os
        from support.docstore.landing import path_for, read_bytes
        return read_bytes(sha256) if os.path.exists(path_for(sha256)) else None


def adapter_for(view: str = None, **kw) -> CourtsAdapter:
    """The lane's adapter; `view` stands for pub.court_search_text where a proof builds it in a scratch schema."""
    a = CourtsAdapter(**kw)
    if view:
        a.source = dataclasses.replace(a.source, view=view)
    return a


def main(argv=None) -> int:
    from support import db
    from support.search import index as I
    ap = argparse.ArgumentParser(prog="registers.courts.search")
    ap.add_argument("--database", default="querynz_v4_sample")
    ap.add_argument("--schema", required=True, help="the search store's schema (a scratch one in a proof)")
    ap.add_argument("--view", help="the items view, where a proof built it in a scratch schema")
    ap.add_argument("--batch", type=int, default=50)
    ap.add_argument("--max-batches", type=int)
    a = ap.parse_args(argv)
    if a.database == "querynz_v4" and a.schema == "search" and not db.marked():
        raise SystemExit("the live store is indexed by the integrator's job only")
    with db.connect(db.OWNER_KEY, a.database) as conn:
        print(I.run(conn, adapter_for(a.view), a.schema, batch=a.batch, max_batches=a.max_batches))
    return 0


if __name__ == "__main__":
    sys.exit(main())
