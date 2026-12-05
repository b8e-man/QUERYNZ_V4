Publishing a lane's new pub view on live before the board's catalogue lists it turns the live board's outside check red until the merge and release.
area: products/board/catalogue.py, products/report/catalogue.py, registers/* publish.sql, check.problems
paid-for-by: 2026-12-06, night build track trusts

The trusts build published five pub.trust_* views on live from a worktree; the live board (old code) has no
catalogue entry for them, so its outside check is red until the batch is released. Catalogue the view in the
same branch, and say at the merge that live is red until release.
