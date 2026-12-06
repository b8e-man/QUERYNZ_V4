"""Receipts and the do-not-collect list (receipts.py): a record is receipted only when it is held here and in a
finished off-site copy, its file too; a ledger row is written only after the channel took its part."""
from __future__ import annotations

import base64
import contextlib
import datetime as dt
import gzip
import hashlib
import json

import pytest

from support.mcpsource import receipts as R

A, B, C, F, G = ("a" * 64), ("b" * 64), ("c" * 64), ("f" * 64), ("9" * 64)
T = dt.datetime(2026, 12, 1, 3, 0, tzinfo=dt.timezone.utc)


def manifest(tmp_path, shas, finished=True, sent=True):
    m = {"databases": {}, "finished": "2026-12-04T21:28:28+13:00" if finished else None, "kind": "nightly",
         "pieces": {}, "sent": sent, "stamp": "20261204T210006", "started": "2026-12-04T21:00:06+13:00",
         "trees": {"qv4-docs": {"bytes": 1, "files": {f"{s[:2]}/{s}": [1, 1, "", "20261204T210006"] for s in shas}}}}
    p = tmp_path / "manifest.json"
    p.write_text(json.dumps(m, sort_keys=True))
    return str(p)


def test_the_backed_up_set_is_the_finished_uploaded_manifests_store_files(tmp_path):
    stamp, shas = R.backed_up(manifest(tmp_path, [A, F]))
    assert stamp == "20261204T210006" and R.has(shas, A) and R.has(shas, F) and not R.has(shas, B) and not R.has(shas, None)
    with pytest.raises(RuntimeError):
        R.backed_up(manifest(tmp_path, [A], sent=False))
    with pytest.raises(RuntimeError):
        R.backed_up(manifest(tmp_path, [A], finished=False))


class Conn:
    def __init__(self, rows):
        self.rows, self.copied = rows, []

    def execute(self, sql, params=None):
        return iter(self.rows)

    @contextlib.contextmanager
    def transaction(self):
        yield

    def cursor(self):
        conn = self

        class Cur:
            @contextlib.contextmanager
            def copy(self, sql):
                class Cp:
                    def write_row(self, row):
                        conn.copied.append(row)
                yield Cp()
        return Cur()


def test_a_record_is_receipted_only_when_it_and_its_file_are_held_and_backed_up(tmp_path):
    _, shas = R.backed_up(manifest(tmp_path, [A, B, F]))
    rows = [("courts", "r1", 1, A, "https://x/1", T, F, "held"),        # the record and its file backed up
            ("courts", "r2", 2, B, "https://x/2", T, G, "landed"),      # its file not backed up yet
            ("courts", "r3", 3, A, "https://x/3", T, F, "caught"),      # its file caught
            ("beehive", "r4", 4, C, None, T, None, None),               # the record itself not backed up
            ("beehive", "r5", 5, B, None, T, None, None)]               # no file, backed up
    got = R.receipts_due(Conn(rows), shas)
    assert [(r["corpus"], r["id"]) for r in got] == [("courts", "r1"), ("beehive", "r5")]
    assert got[0]["capture_sha256"] == F and got[0]["held_since"] == "2026-12-01T03:00:00+00:00"


def test_council_meetings_are_receipted_on_both_boxes_and_every_other_corpus_on_the_off_site_copy(tmp_path):
    """Arthur, 6 December 2026 ("agreed"): council-meetings documents are receipted once both boxes' second disks hold
    them, verified by sha256 on each side, never on the off-site copy; every other corpus keeps the off-site rule."""
    _, offsite = R.backed_up(manifest(tmp_path, [A, F]))
    both = {bytes.fromhex(B), bytes.fromhex(G)}
    rows = [("council-meetings", "m1", 1, B, "https://c/1", T, G, "landed"),    # record and file verified on both
            ("council-meetings", "m2", 2, A, "https://c/2", T, F, "landed"),    # off-site only: not enough here
            ("council-meetings", "m3", 3, B, "https://c/3", T, F, "landed"),    # its file not on both
            ("courts", "r1", 1, A, "https://x/1", T, F, "held"),                # off-site: receipted as before
            ("courts", "r2", 2, B, "https://x/2", T, G, "held")]                # both boxes is not the courts' rule
    got = R.receipts_due(Conn(rows), offsite, two_box=both, two_box_corpora=("council-meetings",))
    assert [(r["corpus"], r["id"]) for r in got] == [("council-meetings", "m1"), ("courts", "r1")]
    assert R.TWO_BOX == ("council-meetings",)


def test_the_two_box_list_is_read_from_the_sync_s_verified_list_on_this_box_s_disk(tmp_path, monkeypatch):
    from support.docstore import landing
    monkeypatch.setattr(landing, "CORPUS_ROOTS", {"council-meetings": (str(tmp_path),)})
    assert R.second_copies() == set()
    (tmp_path / ".held-on-both").write_text(f"{B}\n{G}\nnot a hash\n")
    assert R.second_copies() == {bytes.fromhex(B), bytes.fromhex(G)}


def test_parts_are_gzip_json_lines_under_the_limit_and_carry_no_private_key():
    rows = [{"corpus": "c", "id": str(i), "seq": i, "_sha": A, "url": hashlib.sha256(str(i).encode()).hexdigest() * 3}
            for i in range(20000)]
    ps = R.parts(rows, limit=200_000)
    assert len(ps) > 1 and all(len(d) <= 200_000 for d, _ in ps)
    assert sum(len(c) for _, c in ps) == len(rows)
    lines = [json.loads(x) for d, _ in ps for x in gzip.decompress(d).decode().splitlines()]
    assert [x["id"] for x in lines] == [str(i) for i in range(20000)] and all("_sha" not in x for x in lines)


class Client:
    def __init__(self, fail=False):
        self.calls, self.fail = [], fail

    def call(self, tool, args):
        self.calls.append((tool, args))
        if self.fail:
            raise RuntimeError("tunnel down")
        att = args["attachments"][0]
        assert hashlib.sha256(base64.b64decode(att["bytes_base64"])).hexdigest() == att["sha256"]
        return {"request_id": args["request_id"], "attachments_stored": 1}


def test_a_part_is_written_to_the_ledger_only_after_the_channel_took_it():
    rows = [{"corpus": "courts", "id": "r1", "seq": 1, "updated_at": None, "capture_sha256": F, "url": "u",
             "held_since": "2026-12-01T03:00:00+00:00", "_sha": A}]
    conn, client = Conn([]), Client()
    now = dt.datetime(2026, 12, 5, 23, 30)
    assert R.send(conn, client, "receipt", rows, "20261204T210006", now, 10, log=lambda *_: None) == (1, 1)
    tool, args = client.calls[0]
    assert tool == "asks_put" and args["kind"] == "other" and args["body"]["type"] == "receipt"
    assert args["request_id"] == "estate-receipt@2026-12-05T2330-1" and args["body"]["by_corpus"] == {"courts": 1}
    assert conn.copied == [("courts", "r1", A, 1, F, "u", "2026-12-01T03:00:00+00:00", "20261204T210006",
                            "estate-receipt@2026-12-05T2330-1")]
    down = Conn([])
    with pytest.raises(RuntimeError):
        R.send(down, Client(fail=True), "receipt", rows, "20261204T210006", now, 10, log=lambda *_: None)
    assert down.copied == [], "a part the channel did not take is never in the ledger"
