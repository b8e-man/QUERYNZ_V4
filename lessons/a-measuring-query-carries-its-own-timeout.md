# A measuring query carries its own timeout

8 December 2026. A sampling script of mine (owner login, no application name) ran a `create temp table ... from
links.rows` for 3.6 hours after its client had gone. It held a share lock on links.news_entities; the news links
rebuild queued for its exclusive lock behind it; every reader of the news tables queued behind the rebuild, so the
Panoptic tones bar, In the news and the News feed all failed on the board's 20-second statement timeout. Cancelled on
Arthur's word (pg_cancel_backend); the rebuild finished at once and the tones read in 1.2 s.

- Every ad-hoc measuring connection sets `statement_timeout` (minutes, not hours) and an `application_name` naming the
  session, before its first query, so a stray one ends itself and can be found.
- A board read timing out on a simple catalogue call (pg_get_viewdef) is a lock queue, not a slow query: read
  `pg_blocking_pids` first.
