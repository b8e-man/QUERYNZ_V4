"""The lanes track S2 built (6 December 2026): each declaration names a view its lane's publish.sql makes, and Papers
Past is never a lane of the store (hard limit 17)."""
import os
import re

from support.search import registry

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
S2 = ("hansard", "parliament", "gazette", "courts", "council_minutes")


def test_the_s2_lanes_are_built_and_each_view_is_its_lane_s_own():
    src = registry.sources()
    assert registry.problems() == []
    for lane in S2:
        s = src[lane]
        assert s.state == "built", lane
        publish = open(os.path.join(REPO, "registers", lane, "publish.sql"), encoding="utf-8").read()
        assert re.search(rf"CREATE OR REPLACE VIEW {re.escape(s.view)} AS", publish), (lane, s.view)


def test_papers_past_is_never_a_lane_and_a_file_for_it_is_a_problem(tmp_path):
    assert "papers_past" in registry.NEVER and "papers_past" not in registry.sources()
    for f in os.listdir(registry.LANES_DIR):
        (tmp_path / f).write_bytes(open(os.path.join(registry.LANES_DIR, f), "rb").read())
    (tmp_path / "papers_past.toml").write_text('state = "planned"\nkinds = ["papers-past-article"]\n')
    assert any(p.startswith("papers_past: never indexed") for p in registry.problems(str(tmp_path)))
