"""Panoptic's GETS (Arthur, 8 December 2026: "let's have a gets tab too in panoptic")."""
import datetime as dt

from products.board import panoptic
from products.board.panoptic import gets as G


def test_gets_is_in_the_navbar_before_news_and_opens_its_own_inspector():
    assert panoptic.ORDER.index("gets") == panoptic.ORDER.index("news") - 1
    assert "gets" in panoptic.OWN_REFS and G.DOMAIN.inspect is G.inspect and G.DOMAIN.label == "GETS"
    assert panoptic.opened({"open": ["gets:abc"]}) == "gets:abc"


def test_a_value_reads_in_millions_and_a_title_is_unescaped():
    assert G.money(55_000_000) == "$55.0m" and G.money(400_000) == "$400,000" and G.money(None) == ""
    assert G.text("Walls &amp; Roads ") == "Walls & Roads"

