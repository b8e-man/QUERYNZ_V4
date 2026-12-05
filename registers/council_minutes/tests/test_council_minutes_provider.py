"""The provider's council-meetings corpus joined into the lane's meetings and documents (5 December 2026): listing
level only, one meeting where the council's own listing and the provider's copy name the same one, each row saying its
source, and the provider's minutes held, never read. Every council, body, address and record here is invented."""
import datetime as dt

import pytest

from registers.council_minutes import check, load, provider as P
from registers.council_minutes.tests.test_council_minutes import BASE, PAGE, _db_or_skip

HOST = BASE.split("//", 1)[1]
SHA = {k: (k * 64)[:64] for k in "abcdef0123456789"}


def _ic(fname, seq, sha=None):
    """A record shaped like the provider's estate-* records: an address, a capture block, no meeting fields."""
    return {"seq": seq, "id": sha or SHA["a"], "kind": "pdf", "content_type": "application/pdf",
            "urls": [{"url": f"{BASE}/RedirectToDoc.aspx?URL=Open/2026/10/{fname}", "via": ["x"]}],
            "capture": {"sha256": sha or SHA["a"], "fetched_at": "2026-12-05 01:00:00+00:00"}}


def _named(council, body, date, kind, seq, url="https://www.pretendcouncil.govt.nz/papers/x.pdf", sha=None):
    return {"seq": seq, "id": f"id-{seq}", "content_type": "application/pdf", "url": url, "council": council,
            "body": body, "meeting_date": date, "document_kind": kind,
            "capture": {"sha256": sha or SHA["b"], "fetched_at": "2026-12-05 01:00:00+00:00"}}


def test_an_infocouncil_address_names_its_council_committee_date_and_kind():
    e = P.entry_of(_ic("CO_20261021_MIN_3600.PDF", 1))
    assert (e["council"], e["code"], e["meeting_date"], e["kind"], e["format"]) == (
        HOST, "CO", dt.date(2026, 10, 21), "minutes", "pdf"), "an unlisted host is named by its host"
    assert P.entry_of(_ic("CW_10112026_MIN_4170.PDF", 2))["meeting_date"] == dt.date(2026, 11, 10), "day first too"
    assert P.entry_of(_ic("CO_20261021_AGN_3600_AT.PDF", 3))["kind"] == "agenda", "_AT is the agenda with attachments"
    assert P.entry_of(_ic("XC-C_20261022_MAT_3601.PDF", 4))["kind"] == "minutes attachments"
    assert P.entry_of(_ic("CO_20261021_ATT_3600.PDF", 5))["kind"] == "agenda attachments"


def test_a_record_naming_no_meeting_is_set_aside_and_counted_never_guessed():
    bare = {"seq": 9, "id": "x", "url": "https://www.pretendcouncil.govt.nz/meetings/", "capture": {}}
    entries, aside = P.entries_of([(SHA["c"], bare), (SHA["d"], dict(_ic("CO_20261021_MIN_3600.PDF", 10), withdrawn=True))])
    assert entries == [] and aside == {"names no council, body and meeting date": 1, "withdrawn by the provider": 1}


def _listed():
    meetings = {f"{HOST}/CO_20261021_AGN_3600_AT": {
        "key": f"{HOST}/CO_20261021_AGN_3600_AT", "council": "Invented District Council", "host": HOST,
        "body": "Council", "meeting_date": dt.date(2026, 10, 21), "code": "CO", "minutes_url": None,
        "minutes_held": "no minutes listed", "documents": 1}}
    documents = {f"{HOST}/CO_20261021_AGN_3600_AT.PDF": {
        "key": f"{HOST}/CO_20261021_AGN_3600_AT.PDF", "meeting_key": f"{HOST}/CO_20261021_AGN_3600_AT",
        "kind": "agenda", "url": f"{BASE}/RedirectToDoc.aspx?URL=Open/2026/10/CO_20261021_AGN_3600_AT.PDF",
        "sha256": None, "held": "listed"}}
    return meetings, documents


def test_the_listing_and_the_provider_name_one_meeting_once():
    meetings, documents = _listed()
    recs = [(SHA["1"], _ic("CO_20261021_AGN_3600_AT.PDF", 1, SHA["e"])),     # the very document the listing links
            (SHA["2"], _ic("CO_20261021_MIN_3600.PDF", 2, SHA["f"])),        # same committee code, same date
            (SHA["3"], _named("Invented District Council", "Council Meeting", "2026-10-21", "agenda attachments", 3)),
            (SHA["4"], _named("Invented District Council", "Hearings Panel", "2026-10-21", "agenda", 4,
                              url="https://www.pretendcouncil.govt.nz/papers/hp.pdf", sha=SHA["5"]))]
    entries, aside = P.entries_of(recs)
    files = {e["url"]: ("landed", e["sha256"]) for e in entries if e["kind"] == "minutes"}
    n = P.merge(meetings, documents, entries, files)
    assert len(meetings) == 2 and n["meetings joined"] == 1 and n["meetings from the provider only"] == 1
    m = meetings[f"{HOST}/CO_20261021_AGN_3600_AT"]
    assert m["source"] == "both" and m["documents"] == 3, "the minutes and the folded body's attachments join it"
    assert (m["minutes_held"], m["minutes_sha256"]) == ("landed", SHA["f"]), "the provider's minutes, held"
    assert documents[f"{HOST}/CO_20261021_AGN_3600_AT.PDF"]["source"] == "both"
    only = [x for x in meetings.values() if x["source"] == "provider"][0]
    assert only["key"] == "provider/invented-district-council/2026-10-21/hearings-panel" and only["kind"] == "hearing"
    assert only["listing_url"] is None and only["place"] == "council-meetings seq 4"
    ledger = P.unread_ledger(meetings, set())
    assert [(r["document"], r["state"]) for r in ledger] == [(SHA["f"], P.WAIT_UNREAD)], "held, never read"
    assert P.unread_ledger(meetings, {SHA["f"]}) == [], "a minutes file the listing's reading read keeps its line"


def test_a_macron_and_case_do_not_split_a_meeting():
    assert P.fold("Kāpiti Coast District Council") == P.fold("KAPITI COAST DISTRICT COUNCIL")
    assert P.fold("Council Meeting") == P.fold("council") and P.fold("Hawke's Bay") == P.fold("Hawkes Bay")


def test_the_corpus_is_held_out_of_the_pull_until_arthur_rules_on_storage():
    """Held by the integrator 6 December 2026: the backfill (1.3-2.2 TB) is about all of /mnt/hdd2's free space.
    When Arthur rules, the corpus goes back into the command and then_needs and this test flips."""
    import tomllib, os
    jobs = tomllib.load(open(os.path.join(os.path.dirname(load.HERE), "..", "support", "scheduler", "jobs.toml"), "rb"))
    pull = jobs["jobs"]["qv4-mcp-pull"]
    assert P.CORPUS not in [pull["command"][i + 1] for i, x in enumerate(pull["command"]) if x == "--corpus"]
    assert P.CORPUS not in pull["then_needs"]["qv4-council-minutes-load"]


def test_the_load_joins_the_provider_s_copy_and_the_reading_reconciles():
    _db_or_skip()
    from support import db
    schema = "scratch_council_minutes_provider_test"
    recs = [(SHA["1"], _ic("CO_20261021_MIN_3600.PDF", 1, SHA["f"])),
            (SHA["2"], _named("Invented District Council", "Hearings Panel", "2026-10-23", "minutes", 2, sha=SHA["5"]))]
    entries, aside = P.entries_of(recs + [(SHA["3"], {"seq": 3, "id": "y", "url": "https://x.invalid/", "capture": {}})])
    files = {e["url"]: ("landed", e["sha256"]) for e in entries}
    with db.connect(db.OWNER_KEY, "querynz_v4_sample") as conn:
        try:
            counts = load.build(conn, schema, [(HOST, SHA["9"], dt.datetime(2026, 12, 5, tzinfo=dt.timezone.utc))], {},
                                read_bytes=lambda s: PAGE, minutes=False, provider=(entries, aside, files))
            T = lambda t: load.table(schema, t)
            src = dict(conn.execute(f"SELECT source, count(*) FROM {T('meetings')} GROUP BY 1").fetchall())
            assert counts["provider: records set aside"] == 1 and src["provider"] == 1 and src["both"] == 1
            assert conn.execute(f"SELECT count(*) FROM {T('read_set_aside')} WHERE stage = 'provider'").fetchone()[0] == 1
            assert check.reading(conn, schema) == []
        finally:
            conn.rollback()
