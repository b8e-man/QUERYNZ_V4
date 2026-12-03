When a reader writes a new value into a column with a CHECK list, add the value to tables.sql in the same change, and stage the whole lane before committing.
area: Gazette notices, offices, tables, staging, check constraints
paid-for-by: 2026-12-03, gazette agent, tranche A2 (office changes)

The office-change reader wrote the action "seat vacant" for a seat in the
House left vacant. Its unit tests and the whole suite passed, because they
read notices into Python rows and never copy them into the lane's tables.
The first staging run stopped at the COPY: the appointments table's action
column allows only 'appointed', 'retired', 'resigned' and 'revoked'. The
nightly load would have gone red the same way and published nothing. The
lane's tables are made again from tables.sql on every build, so the fix is
one line there; the trap is that only a staged run of the whole lane shows it.
