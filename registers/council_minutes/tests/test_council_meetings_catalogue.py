"""The provider's council-meetings catalogued from its record metadata (catalogue.py; track M4): the prepared fields for
the attachments, read_state starting `stored` and never moved by a catalogue; the gathering job takes the corpus alone,
into its own root, and queues no load or reader. Made-up records (the corpus was not served when this was written)."""
import hashlib
import json
import os
import tomllib

import pytest

from registers.council_minutes import capture, catalogue as K, gather

BASE = "https://huttcity.infocouncil.biz"
S1, S2, P = (hashlib.sha256(x).hexdigest() for x in (b"agenda attachment", b"minutes file", b"the agenda"))


def ic_record(fname, sha, rid="ic-1"):
    return {"id": rid, "content_type": "application/pdf", "capture": {"sha256": sha, "bytes": 2048},
            "url": f"{BASE}/RedirectToDoc.aspx?URL=Open/2026/10/{fname}"}


def provider_record(rid="p-1"):
    return {"id": rid, "content_type": "application/pdf", "url": "https://council.example.nz/docs/att3.pdf",
            "document_kind": "Agenda attachment", "meeting_id": "hcc-2026-10-21-council", "parent_sha256": P,
            "attachment_no": 3, "attachment_title": "  Annual  plan submissions ", "pages": 41,
            "capture": {"sha256": S1, "bytes": 812345}}


def test_a_record_that_names_its_fields_fills_every_prepared_field():
    p = K.prepared_of(provider_record())
    assert p == {"sha256": S1, "url": "https://council.example.nz/docs/att3.pdf", "doc_kind": "attachment",
                 "provider_kind": "Agenda attachment", "meeting_key": "council-meetings/hcc-2026-10-21-council",
                 "parent_sha256": P, "attachment_no": "3", "attachment_title": "Annual plan submissions", "pages": 41,
                 "bytes": 812345}


def test_an_infocouncil_address_gives_the_kind_and_the_meeting_and_the_rest_stays_null():
    p = K.prepared_of(ic_record("CO_20261021_ATT_3600_EXCLUDED.PDF", S1))
    assert (p["doc_kind"], p["meeting_key"], p["bytes"]) == ("attachment", "huttcity.infocouncil.biz/CO/2026-10-21", 2048)
    assert p["provider_kind"] is p["parent_sha256"] is p["attachment_no"] is p["pages"] is None
    assert K.prepared_of(ic_record("CO_20261021_MIN_3600.PDF", S2))["doc_kind"] == "minutes"
    assert K.prepared_of(ic_record("CO_20261021_AGN_3600_AT.PDF", S2))["doc_kind"] == "agenda"


def test_the_provider_s_word_decides_the_kind_and_an_unknown_one_is_other():
    assert [K.kind_of(w) for w in ("Minutes", "Agenda", "Supplementary agenda attachment", "Appendix B", "Report",
                                   None)] == ["minutes", "agenda", "attachment", "attachment", "other", "other"]


def test_a_title_and_number_are_kept_only_for_an_attachment():
    r = dict(provider_record(), document_kind="Minutes", title="Council meeting minutes")
    p = K.prepared_of(r)
    assert p["doc_kind"] == "minutes" and p["attachment_title"] is None and p["attachment_no"] is None


def test_the_gathering_job_takes_the_corpus_alone_and_queues_no_reader():
    here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    jobs = tomllib.load(open(os.path.join(here, "support", "scheduler", "jobs.toml"), "rb"))["jobs"]
    pull, sync = jobs["qv4-council-meetings-pull"], jobs["qv4-council-store-sync"]
    assert pull["command"] == ["python", "-m", "registers.council_minutes.gather"]
    assert pull["then"] == ["qv4-council-store-sync"] and "then_needs" not in pull and "boxes" not in pull
    assert "boxes" not in sync and "--delete" not in " ".join(sync["command"])
    assert pull["enabled"] is True and sync["enabled"] is True            # enabled at release, 6 December 2026 (Arthur: gather now)
    main = jobs["qv4-mcp-pull"]
    assert K.CORPUS not in main["command"] and all(K.CORPUS not in v for v in main["then_needs"].values())
    args = gather.pull_args(type("A", (), {"database": "d", "pull_schema": "s", "floor_gb": 300.0, "pause_s": 2.0,
                                           "budget_s": 30600.0, "runs": None})())
    assert args[args.index("--corpus") + 1] == K.CORPUS and args.count("--corpus") == 1
    assert args[args.index("--floor-gb") + 1] == "300.0" and args[args.index("--lock") + 1] == K.CORPUS


# ── with the sample database ─────────────────────────────────────────────────

SCHEMA = "scratch_test_council_catalogue"


@pytest.fixture()
def conn():
    from support import db
    if os.environ.get("QV4_NO_DB") or not os.path.exists(os.path.join(db.CRED_DIR, "v4.env")):
        pytest.skip("no sample database environment here")
    with db.connect(db.OWNER_KEY, "querynz_v4_sample", autocommit=True) as c:
        c.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")
        capture.Tables(c, SCHEMA).create()
        yield c
        c.execute(f"DROP SCHEMA IF EXISTS {SCHEMA} CASCADE")


def _store(records):
    out = {}
    for r in records:
        b = json.dumps(r, sort_keys=True).encode()
        out[hashlib.sha256(b).hexdigest()] = b
    return out


def test_the_catalogue_writes_each_record_once_and_never_moves_read_state(conn):
    recs = [provider_record("p-1"), ic_record("CO_20261021_MIN_3600.PDF", S2, "ic-2")]
    store = _store(recs)
    rows = [(K.CORPUS, i, sha, None, None, None, None) for i, sha in enumerate(store)]
    out = K.catalogue(conn, SCHEMA, store.__getitem__, rows=rows)
    assert out["written"] == 2 and out["kinds"] == {"attachment": 1, "minutes": 1}
    assert out["empty"]["parent_sha256"] == 1 and out["empty"]["pages"] == 1
    T = capture.table(SCHEMA, "provider_documents")
    got = conn.execute(f"SELECT record_id, doc_kind, read_state, attachment_no, bytes FROM {T} ORDER BY record_id").fetchall()
    assert got == [("ic-2", "minutes", "stored", None, 2048), ("p-1", "attachment", "stored", "3", 812345)]
    assert K.catalogue(conn, SCHEMA, store.__getitem__, rows=rows)["already"] == 2
    # a reader marks one read; the provider changes the record; the catalogue updates it and keeps read_state
    conn.execute(f"UPDATE {T} SET read_state = 'read' WHERE record_id = 'p-1'")
    changed = dict(provider_record("p-1"), pages=42)
    store2 = _store([changed])
    rows2 = rows + [(K.CORPUS, 0, next(iter(store2)), None, None, None, None)]
    out = K.catalogue(conn, SCHEMA, {**store, **store2}.__getitem__, rows=rows2)
    assert out["written"] == 1
    assert conn.execute(f"SELECT pages, read_state FROM {T} WHERE record_id = 'p-1'").fetchone() == (42, "read")
