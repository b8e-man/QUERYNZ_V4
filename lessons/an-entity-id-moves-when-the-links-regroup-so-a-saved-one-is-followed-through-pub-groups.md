An entity id is a group id or a lone row's ref and changes when the links regroup; anything that saves one follows it through `pub.groups.row_key` to the group that now holds the row.
area: links, board, feeds, entities
paid-for-by: 2026-12-04, integrator-365efcb (the saved Fonterra feed and test_feeds)

The 4 December links build put the company row `companies:companies/9429037784669` (FONTERRA LIMITED) into a group
whose id is one of its shareholding rows. `pub.entities` no longer had the old id, so the saved feed built on it and
the live test that makes a feed from it both found "no such entity". A group's id is one of its own rows' refs, so
`SELECT group_id FROM pub.groups WHERE row_key = <the old id>` finds the entity now holding it, whether the old id was
a lone row or a group. `products/board/feeds.current` does this on every read and create.
