A lane's private tables go to the private twin in a scratch or staging schema too, never beside its published ones: the sample fill builds every lane into one schema, and another lane's test reads that schema whole.
area: registers/*/load.py (create_tables, sql), the sample fill, registers/party_returns' address-column test
paid-for-by: 2026-12-06, integrator, a red full suite after the directories scaffold merged

**What happened.** The directories scaffold put its private tables (with home-address columns) into the scratch schema
itself, prefixed `directories_private_`. The shared sample fill builds every lane into one scratch schema, and
party_returns' test that no published table carries an address column read that schema whole and went red. Renaming
alone did not clear it: the first fill's tables stayed under their old names.

**The rule.** In a schema that is not the lane's own, private names go to `<schema>_private` (`private_of`, as
party_returns does). When names move, `create_tables` drops the old names too, so the next fill clears them.
