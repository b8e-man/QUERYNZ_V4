# Seven stray societies tables sit in the sample's scratch schema
kind: finding
state: closed
use-case: -
session: societies
opened: 2026-10-20
closed: 2026-11-30

A full build of the societies lane was run into `scratch_societies` in
`querynz_v4_sample` with unprefixed names (`set_aside`, `files`, …), which
broke another module's sample fill (party returns writes its own
`set_aside` there). The safety hook refuses a DROP typed into a session, so
the seven were renamed, not dropped: `scratch_societies.stray_societies_*`
(six) and `scratch_societies_private.stray_societies_officer_addresses`
(empty). Scratch, regenerable: the integrator, or the next fast-tier reset
of the schema, may drop them. Lesson
`a-lane-s-tables-in-the-shared-scratch-schema-carry-its-prefix`.

Closed 30 November 2026 (integrator; Arthur: "yes", to rechecking and closing): no table named stray_* is in querynz_v4_sample (read live).
