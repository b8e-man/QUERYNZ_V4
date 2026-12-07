"""Panoptic's Land (Arthur, 7 December 2026: "put linz in the panoptic navbar")."""
from products.board import panoptic
from products.board.panoptic import linz as L


def test_land_is_in_the_navbar_before_news():
    assert panoptic.ORDER.index("linz") == panoptic.ORDER.index("news") - 1
    assert L.DOMAIN.key == "linz" and L.DOMAIN.label == "Land" and L.DOMAIN.inspect is L.inspect


def test_a_title_is_sectioned_by_type_and_its_owners_cut_to_six():
    assert L.section_of("Freehold") == "Freehold" and L.section_of("Gazette Notice") == L.OTHER
    assert L.owner_line([f"O{i}" for i in range(9)], 9) == "O0, O1, O2, O3, O4, O5 and 3 more"
    assert L.owner_line([], 0) == "no owner listed"


def test_the_inspector_reads_the_flagged_address_view():
    import inspect as i
    assert "pub.linz_title_addresses" in i.getsource(L.inspect) and "linz_private" not in i.getsource(L)
