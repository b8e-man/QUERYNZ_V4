"""A search may set aside removed companies and the roles on them (Deep Search, Arthur, 9 December 2026)."""
from products.report import search


def _v(name):
    return next(s for s in search.searched_views() if s.name == name)


def test_hide_removed_sets_aside_a_removed_company_and_the_roles_on_one():
    sql, _ = search.view_sql(_v("companies"), ["warehouse"], hide_removed=True)
    assert "not (lower(status) = 'removed')" in sql
    for name in ("directors", "shareholders"):
        sql, _ = search.view_sql(_v(name), ["smith"], hide_removed=True)
        assert f"rc.key = pub.{name}.entity_key" in sql


def test_by_default_nothing_is_set_aside():
    for name in ("companies", "directors"):
        assert "removed" not in search.view_sql(_v(name), ["smith"])[0]
