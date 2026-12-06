"""What the off-site copy holds, sorted by the delete rule (track B).

Every table of every database named here is copied unless this file says
why it is not. That is the safety property, carried from the old estate's
`ops/backup_classes.py`: a table added next month is copied until somebody
writes down that it can be rebuilt and how. Nothing is left out because it
is big.

Three fates:

  SEND    copied off site; the default for anything not named below.
  LOCAL   can be regenerated but rebuilding costs more than a second disk:
          copied to /mnt/hdd2 only, never sent (the vectors, track B).
  OUT     can be regenerated cheaply by a command that exists; not copied.

A piece is one table (`db:schema.table`) or one file tree (`tree:<name>`).
Each database also carries two small pieces every night, `db:@schema` (the
whole schema, pg_dump --schema-only) and `db:@sequences` (every sequence's
value), so a restore is: schema before data, every table, sequences, schema
after data.

Cadence. A table is copied whole at the weekly full checkpoint (ruling 21)
and on any night its write counters moved; a file on any night it is new or
changed, and never again (Arthur, 1 December 2026: "get it stable. make it
efficient"; a whole re-reading of the document store had not ended since 25
October). An object nearing the bucket's age limit is sent again as it is
(`copy.Run.refresh`). A FROZEN database
is the exception: nothing writes it, so it is copied whole only when it
changed or when its newest full copy is REFRESH_DAYS old, inside the bucket's
45-day retention. The press graph (`extractions`) is frozen: its last
writers stopped on 18 October (step 1.4) and session 1 measured its counters
equal from 21:24 to 06:59. If its counters ever move again it is copied that
night and the record says so."""
import fnmatch
import os

from support import db
from support.docstore.landing import COUNCIL_ROOT

SEND, LOCAL, OUT = "send", "local", "out"
FULL_WEEKDAY = 6          # Sunday (Monday is 0): the checkpoint lands before the working week
REFRESH_DAYS = 28         # a frozen piece is sent again before the 45-day bucket rule removes it
V4_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OLD_REPO = os.environ.get("QV4_OLD_LIVE") or "/home/user/Git Repos/QueryNZ_V3"   # read only; never written; node1 reads node2's over NFS

# database -> the login that reads it, and whether it is frozen. The old
# databases are read through the read-only old login (never the owner).
# Arthur, 11 November 2026: "stop the old estate's backups", once support.oldcopy.consumed read READY (157 tables
# copied, 53 held, 55 let go, nothing waiting or unaccounted for). The off-site copy sends the new estate only; the old
# databases and trees are kept below, not sent, for the consumed check and for restoring a copy made before that day.
DATABASES = {
    "querynz_v4": {"login": db.OWNER_KEY, "frozen": False},
}
OLD_DATABASES = {
    "nzbn_canonical": {"login": db.OLD_READ_KEY, "frozen": False},
    "incoming_news": {"login": db.OLD_READ_KEY, "frozen": False},
    "extractions": {"login": db.OLD_READ_KEY, "frozen": True},
}

# `db.schema.table` patterns (fnmatch) -> (fate, why, the rebuild's path).
# `missing_rebuilds()` checks every named rebuild is on disk.
RULES = {
    # Arthur, 24 November 2026 ("leave them out"): the links and LINZ tables are rebuilt, not copied; a third of the
    # copy and most of the rehearsal's 12 hours. Kept: what cannot be rebuilt, named first because the first match wins
    # (the links' decisions, measurements and test pairs; the model checks and the
    # sightings, read from documents at a cost; the LINZ capture's own ledger of pulls, pages and surveys).
    **{f"querynz_v4.links.{t}": (SEND, "a decision, a reading or a costly read: not rebuilt", f"{V4_REPO}/links/tables.sql")
       for t in ("decisions", "old_decisions", "measurements", "test_pairs", "model_name_checks",
                 "sightings", "sightings_done")},
    **{f"querynz_v4.linz.{t}": (SEND, "the capture's own ledger", f"{V4_REPO}/registers/linz/capture.py")
       for t in ("pulls", "pages", "surveys", "loaded_pulls")},
    "querynz_v4.links.*": (OUT, "the links, rebuilt by the links build (about 2.3 h)", f"{V4_REPO}/links/build_all.py"),
    "querynz_v4.linz.*": (OUT, "the LINZ tables, reloaded from the captured pulls", f"{V4_REPO}/registers/linz/load.py"),
    "querynz_v4.linz_private.*": (OUT, "the LINZ private tables, reloaded from the captured pulls",
                                  f"{V4_REPO}/registers/linz/load.py"),
    # Arthur, 25 November 2026 ("cut them"): a lane's staging and a session's scratch schemas are build output, made
    # again by the next load from what the lane captured; 23.3 GB of the 99 GB copy of 24 November
    "querynz_v4.staging_*": (OUT, "a lane's staging build, made again by its next load", f"{V4_REPO}/support/staging/__init__.py"),
    "querynz_v4.scratch_*": (OUT, "a session's scratch schema, build output", f"{V4_REPO}/support/staging/__init__.py"),
    # Arthur, 6 December 2026 (workplan phase S): the search store is logged (it replicates) and regenerable: a word
    # index and vectors made again from the lanes' text by support.search; never a copy of text (contract: search.md)
    "querynz_v4.search.*": (OUT, "the search store, rebuilt from the lanes' text by its adapters",
                            f"{V4_REPO}/support/search/index.py"),
    "extractions.candidates.*": (OUT, "the candidate register, 120 GB",
        f"{OLD_REPO}/data-layer/candidate_register/candidate_register/cli.py"),
    "extractions.v3.extract_queue": (OUT, "a work queue (extract-queue refills it)", f"{OLD_REPO}/v3/cli.py"),
    "nzbn_canonical.bulk.wikidata_labels": (OUT, "public reference data, fetched again",
        f"{OLD_REPO}/ingestion/wikidata/sync.py"),
    "nzbn_canonical.bulk.wikidata_attrs": (OUT, "public reference data, fetched again",
        f"{OLD_REPO}/ingestion/wikidata/sync.py"),
    "nzbn_canonical.bulk.geonames": (OUT, "public reference data, fetched again",
        f"{OLD_REPO}/ingestion/geonames/sync.py"),
    "nzbn_canonical.bulk.geonames_alternate": (OUT, "public reference data, fetched again",
        f"{OLD_REPO}/ingestion/geonames/sync.py"),
    "incoming_news.public.article_embeddings": (OUT,
        "the vectors, 38 GB: let go (Arthur, 10 November, ruling 164)",
        f"{OLD_REPO}/ops/embed_articles.py"),
    # ruling 164: the old press graph is let go whole; stream I's inventory classes these DERIVED. The decision and
    # verdict tables beside them in v3 (NEW in the inventory) are not named here and go on being sent.
    "extractions.tg_96cf7cd31c89.*": (OUT, "the old press graph's build schema: let go (ruling 164)", f"{OLD_REPO}/v3/cli.py"),
    **{f"extractions.v3.{t}": (OUT, "the old press graph: let go (ruling 164)", f"{OLD_REPO}/v3/cli.py") for t in (
        "alias", "alias_link", "alias_sighting", "claim_entities", "claims", "detector_signals", "entities",
        "entity_key_proposal_articles", "entity_key_proposals", "entity_keys", "entity_merges", "entity_prominence",
        "entity_renames", "entity_type_changes", "er_split_candidates", "extraction_log", "gazette_feed_state",
        "guard_drops", "mentions", "mint_lane_state", "model_claims")},
}

# File trees no database dump covers: name -> (root, fate, why, exclude).
# Paths in `exclude` are relative to the root.
TREES = {
    "qv4-docs": ("/mnt/hdd2/qv4-docs", SEND, "the new document store: captured documents by hash", ()),
    "qv4-live": ("/home/user/querynzv4-work/live", SEND,
                 "stored model readings, run records, check records, the freeze patches",
                 ("llama", "site")),
    "qv4-inbox": ("/home/user/querynzv4-work/inbox", SEND, "merge requests and notes a session or Arthur typed", ()),
    # Arthur, 6 December 2026: "I still want the council documents backed up". The council-meetings store (1.3 to
    # 2.2 TB once the backfill lands), whole on both boxes' second disks behind one link (landing.COUNCIL_ROOT)
    "qv4-docs-councils": (COUNCIL_ROOT, SEND, "the council-meetings store: captured documents by hash", ()),
}
# What a tree may set beyond its fate; a tree not named here is spooled and unpaced.
#   spool        False: no copy of its objects is kept in the spool. For a tree of files named by their sha256 and
#                never changed (`<root>/<aa>/<sha256>`): its objects are made from the store's own files when first
#                sent and again each time they are sent again (copy.seal_pack); the manifest names each object's files
#                by sha and size, and an object made again is sent only if its plain bytes have the sha256 recorded.
#                A spool copy of 2 TB would not fit beside the spool's 935 GB.
#   night_bytes  the most sealed bytes of the tree one night carries, new objects and objects sent again together;
#                what does not fit waits for the next night.
#   pack_bytes   the plain bytes of one object (a file bigger than this is an object of its own).
TREE_OPTIONS = {
    "qv4-docs-councils": {"spool": False, "night_bytes": 60_000_000_000, "pack_bytes": 4_000_000_000},
}
# The old estate's trees, read only, no longer sent (11 November 2026, above); support.oldcopy copies them in and
# support.oldcopy.consumed judges them.
OLD_TREES = {
    # The old estate's trees, read only. ec-donations (archive, residue)
    # rejoins: captured documents the old push left out under ruling 198
    # (queue: whether-the-ec-archive-and-residue-join-the-weekly-full-copy,
    # default yes).
    "v3-staging": (f"{OLD_REPO}/var/staging", SEND, "captured documents: the EC forms, party sites, LINZ", ()),
    "v3-audits": (f"{OLD_REPO}/var/audits", SEND, "what every gate and robots read said, when", ()),
    "v3-eras": (f"{OLD_REPO}/var/eras", SEND, "era fire records", ()),
    "v3-review": (f"{OLD_REPO}/var/review", SEND, "what a person wrote: findings and the review ledger",
                  ("docreview/catalogue.jsonl",)),
    "v3-systemd": (f"{OLD_REPO}/ops/systemd", SEND, "the old units, needed before git is cloned", ()),
}


def fate(database: str, schema: str, table: str) -> tuple:
    """(fate, why) for one table; SEND unless a rule names it."""
    key = f"{database}.{schema}.{table}"
    for pat, (f, why, rebuild) in RULES.items():
        if fnmatch.fnmatchcase(key, pat):
            return f, f"{why}; rebuilt by {rebuild}"
    return SEND, "not named as rebuildable, so copied"


def table_piece(database: str, schema: str, table: str) -> str:
    return f"{database}:{schema}.{table}"


def missing_rebuilds(exists=os.path.exists) -> list:
    """OUT and LOCAL rules whose named rebuild is not on disk. A rebuild
    nobody has looked for is no rebuild (the old file caught its own author
    with two invented paths)."""
    return [f"{pat}: no such rebuild {rebuild}" for pat, (_, _, rebuild) in RULES.items()
            if not rebuild or not exists(rebuild)]
