When a product moves from one copy of a register to another, check that the links it reads were made for the new copy's rows: two copies can share a key shape and not its meaning.
area: products/board/panoptic hansard.py, links member-on-the-day, pub.hansard_day_turns vs pub.hansard_speeches
paid-for-by: 2026-12-05, integrator, Arthur's "why are these names not linked"

Panoptic's Hansard moved from the old copy (pub.hansard_speeches) to the split (pub.hansard_day_turns). Both
key a turn "<day>/<section>/<turn>", and both sit in the hansard register, so the links lane's
member-on-the-day rows ("hansard:2026-09-22/12/2") still matched some split turns by accident: 3 of Nicola
Willis's 13 turns on 22 September, none of Chris Bishop's, and a match could name the wrong speaker. The
speakers now open the seat whose surname and first name agree and whose term holds the day (67 of 71).
