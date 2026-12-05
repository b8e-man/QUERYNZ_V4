"""The pull's then_needs (support/scheduler/jobs.toml) against the lanes' own corpus names. Here, not in
support/scheduler/tests: support may not import registers (tests/test_imports_one_way.py); the root tests may."""
from support.scheduler import registry as reg


def test_the_shipped_catalogue_declares_the_pulls_corpora_once_and_each_one_it_takes():
    jts = reg.load()
    assert reg.problems() == []
    p = jts["qv4-mcp-pull"]
    taken = {p.command[i + 1] for i, x in enumerate(p.command) if x == "--corpus"}
    held = dict(p.then_needs)
    assert set(held) <= set(p.then), "a follower held back is one the pull queues"
    for load, corpora in held.items():
        assert set(corpora) <= taken, (load, set(corpora) - taken)
    # the lanes' own names for the corpora they read (one place declares the map; these say it is the right one)
    from registers.beehive import capture as beehive
    from registers.council_minutes import capture as council_minutes
    from registers.councillor_interests import capture as councillor_interests
    from registers.courts import capture as courts
    from registers.hansard import capture as hansard
    from registers.parliament import capture as parliament
    from registers.council_minutes import provider as council_meetings     # the provider's corpus the load joins (5 December 2026)
    assert held == {"qv4-courts-load": (courts.CORPUS,),
                    "qv4-council-minutes-load": council_minutes.MCP_CORPORA + (council_meetings.CORPUS,),
                    "qv4-councillor-interests-load": councillor_interests.MCP_CORPORA,
                    "qv4-beehive-load": (beehive.CORPUS,), "qv4-hansard-load": hansard.CORPORA,
                    "qv4-parliament-load": parliament.CORPORA}
    # the courts reader reads what waits, and the news load also takes the old estate's copy: both follow every pull
    assert p.needs_of("qv4-courts-read") is None and p.needs_of("qv4-news-load") is None
