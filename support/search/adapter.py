"""How a lane hands its text to the search store (contract: docs/contracts/search.md, "Adapters").

An adapter answers two questions, both by key and in small batches, never by scanning the readings store:

    items(conn, since, after, limit) -> [Item]    what changed after the cursor, in (changed_at, item_key) order
    texts(conn, items) -> {item_key: Text}        the text of those items, read now from where it lives

The text an adapter returns is the lane's PUBLISHABLE text: a name a suppression covers is already withheld by the
lane (hard limit 16), so it never reaches the word index or a vector. A home address may be in it (ruling 102: the
board shows text whole); the snippet withholds address shapes and the query refuses an address-shaped question.

Most lanes need no code: a declaration file under support/search/lanes/ names a published text view and its columns,
and `ViewAdapter` reads it (support may read `pub`; it may not read a lane's own schema, tests/test_imports_one_way).
A lane whose text cannot be a view subclasses `Adapter` in registers/<lane>/search.py and runs its own job."""
from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

STATES = ("current", "withdrawn", "held")
TEXT_FROM = ("column", "readings", "docstore")
_NAME = re.compile(r"^[a-z][a-z0-9_]{0,62}$")
_SHA = re.compile(r"^[0-9a-f]{64}$")


@dataclass(frozen=True)
class Item:
    lane: str
    item_key: str                     # the lane's stable key for the item (url_key, section key, sha256 …)
    sha256: str                       # the document's bytes; for a row with no document, the text as the lane holds it
    kind: str                         # the document profile's slug
    reading_key: str | None = None    # the reading the text comes from (page 1's, when it has pages), or None
    doc_date: dt.date | None = None   # the record's own date (Arthur, 4 December 2026: stories by calendar date)
    changed_at: dt.datetime | None = None
    state: str = "current"            # current | withdrawn | held
    state_why: str | None = None      # why withdrawn or held, in the lane's words
    reading_keys: tuple = ()          # text_from = readings: each page's reading key, in page order

    def __post_init__(self):
        if self.state not in STATES:
            raise ValueError(f"state must be one of {STATES}")
        if not _SHA.match(self.sha256 or ""):
            raise ValueError(f"{self.lane}:{self.item_key}: sha256 must be 64 lower-case hex")
        if not self.item_key:
            raise ValueError("an item has a key")


@dataclass(frozen=True)
class Text:
    text: str
    pages: tuple = ()                 # ((page, offset), ...): where each page starts in `text`


class Adapter:
    """The base a lane's adapter fills in."""
    lane: str = ""
    kinds: tuple = ()
    reader: str = ""                  # the adapter and its version, e.g. "registers.news.search 1"; a change re-indexes

    def items(self, conn, since: dt.datetime | None = None, after: str | None = None, limit: int = 500) -> list:
        raise NotImplementedError

    def texts(self, conn, items) -> dict:
        raise NotImplementedError


@dataclass(frozen=True)
class Source:
    """One lane's declaration file (support/search/lanes/<lane>.toml)."""
    lane: str
    state: str                        # planned | built: only a built source is indexed
    kinds: tuple
    view: str = ""                    # pub.<name>: the lane's published text view
    key: str = ""                     # its columns ...
    sha256: str = ""
    kind: str = ""                    # a column, or a literal slug written "=slug"
    date: str = ""
    changed: str = ""
    item_state: str = ""              # optional: a column holding current | withdrawn | held
    state_why: str = ""               # optional
    text_from: str = "column"
    text: str = ""                    # text_from = column: the text column
    reading_keys: str = ""            # text_from = readings: a text[] column of page reading keys in page order
    version: int = 1
    notes: str = ""
    extra: dict = field(default_factory=dict)

    @property
    def reader(self) -> str:
        return f"support.search.adapter {self.lane} {self.version}"

    def problems(self) -> list:
        out = []
        if not _NAME.match(self.lane):
            out.append("lane is not a name")
        if self.state not in ("planned", "built"):
            out.append("state is planned or built")
        if not self.kinds:
            out.append("kinds names the document profiles indexed")
        if self.text_from not in TEXT_FROM:
            out.append(f"text_from is one of {TEXT_FROM}")
        if self.state == "built":
            schema, _, name = self.view.partition(".")
            if schema != "pub" or not _NAME.match(name):
                out.append("view is pub.<name>")
            cols = [self.key, self.sha256, self.date, self.changed, self.item_state, self.state_why]
            cols += [self.kind] if not self.kind.startswith("=") else []
            cols += [self.text] if self.text_from == "column" else []
            cols += [self.reading_keys] if self.text_from == "readings" else []
            for need, what in ((self.key, "key"), (self.sha256, "sha256"), (self.kind, "kind"), (self.changed, "changed")):
                if not need:
                    out.append(f"{what} is named")
            if self.text_from == "column" and not self.text:
                out.append("text names the text column")
            if self.text_from == "readings" and not self.reading_keys:
                out.append("reading_keys names the page keys column")
            out += [f"{c!r} is not a column name" for c in cols if c and not _NAME.match(c)]
        return out


class ViewAdapter(Adapter):
    """Reads a lane's published text view as its Source declares. The text is read from the view's column, from the
    readings store page by page, or from the document store's text layer."""

    def __init__(self, source: Source, store=None, docstore_text=None):
        bad = source.problems()
        if bad or source.state != "built":
            raise ValueError(f"{source.lane}: not a built source: {'; '.join(bad) or source.state}")
        self.source, self.lane, self.kinds, self.reader = source, source.lane, source.kinds, source.reader
        self._store, self._docstore_text = store, docstore_text

    def _select(self) -> str:
        s = self.source
        kind = f"'{s.kind[1:]}'::text" if s.kind.startswith("=") else s.kind
        cols = [s.key, s.sha256, kind, s.date or "NULL::date", s.changed, s.item_state or "'current'::text",
                s.state_why or "NULL::text", s.reading_keys or "NULL::text[]"]
        return "SELECT " + ", ".join(cols) + f" FROM {s.view}"

    def items_sql(self) -> str:
        s = self.source
        return (self._select() + f" WHERE (%(since)s::timestamptz IS NULL OR ({s.changed}, {s.key}::text) > "
                f"(%(since)s::timestamptz, coalesce(%(after)s, '')))"
                f" ORDER BY {s.changed}, {s.key}::text LIMIT %(limit)s")

    def items(self, conn, since=None, after=None, limit=500) -> list:
        out = []
        for key, sha, kind, date, changed, state, why, rks in conn.execute(
                self.items_sql(), {"since": since, "after": after, "limit": limit}).fetchall():
            rks = tuple(rks or ())
            out.append(Item(self.lane, str(key), sha, kind, rks[0] if rks else None, date, changed, state, why, rks))
        return out

    def texts(self, conn, items) -> dict:
        s, keys = self.source, [i.item_key for i in items if i.state == "current"]
        if not keys:
            return {}
        if s.text_from == "column":
            rows = conn.execute(f"SELECT {s.key}::text, {s.text} FROM {s.view} WHERE {s.key}::text = ANY(%s)",
                                (keys,)).fetchall()
            return {k: Text(t or "") for k, t in rows}
        out = {}
        for it in items:
            if it.state != "current":
                continue
            if s.text_from == "readings":
                out[it.item_key] = pages_text([self._reading_text(k) for k in it.reading_keys])
            else:
                out[it.item_key] = self._docstore(it.sha256)
        return out

    def _reading_text(self, key: str) -> str:
        if self._store is None:
            from support.reader import Store
            self._store = Store()
        return self._store.get(key).text or ""

    def _docstore(self, sha256: str) -> Text:
        if self._docstore_text is None:
            from support.docread import pages
            from support.docstore import landing
            self._docstore_text = lambda sha: pages.text_pages(landing.read_bytes(sha))
        by_page = self._docstore_text(sha256)
        return pages_text([by_page[p] for p in sorted(by_page)], first=min(by_page) if by_page else 1)


def pages_text(texts, first: int = 1, sep: str = "\n\n") -> Text:
    """Pages joined into one text, with where each page starts."""
    parts, pages, at = [], [], 0
    for i, t in enumerate(texts):
        pages.append((first + i, at))
        parts.append(t or "")
        at += len(t or "") + len(sep)
    return Text(sep.join(parts), tuple(pages))
