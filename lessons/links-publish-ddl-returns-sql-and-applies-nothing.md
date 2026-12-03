`links.publish_ddl()` only returns the views' SQL; a new links view reaches `pub` when that SQL runs as the owner, so after a release read `pub.<view>` back through `bin/q`.
area: links, publish, views, release
paid-for-by: 2026-12-03, integrator-365efcb (pub.office_holder_conflicts, ruling 196)

The office-holder agent's report said "run `links.publish_ddl()` by hand for the new view". The integrator called it,
saw no error, and logged the view as published; the night's links build filled `links.holder_conflicts` (133 rows)
but `pub.office_holder_conflicts` did not exist the next morning. `publish_ddl` only returns `publish_sql()` with the
schema names substituted. Applied with `db.connect(db.OWNER_KEY, "querynz_v4").execute(links.publish_sql())`, then
read back through `bin/q` (the reader's login) to prove the grant.
