# The mixed party views need a rule telling a person from a body before the links lane reads them
kind: finding
state: open
use-case: 1
session: integrator
opened: 2026-10-28

Ruling 114. Five published views name a notice's or a case's parties in one
`name` column with no first and last name split and no kind: court judgment
parties (590 rows), FMA parties (611), WorkSafe parties (668), Commerce
Commission parties (1,734) and Overseas Investment parties (2,870). The
links lane reads none of them. Its people rules key a first and last name,
its organisation rules key a body's name against a register, and a row of
these views could be either, so neither rule may take it as it stands.

Wanted: a rule that says, for one of these names, person or body, from the
name alone and the view's own columns (`named_in`, a role, a statute), with
an abstain where it cannot tell; measured on a sample of each view before
the lane reads them. A company-type word (Limited, Trust, Incorporated) is
a start and not the rule: a trading name has none, a person's name may
carry one as a surname. Until the rule is written these rows stay text on
the board, which is the honest state.

Not worked by the links fix ruling 114 launched (fix-links-3), which takes
the eight split people views and the three organisation registers.

Measured 30 November 2026, and the title above is out of date: `keys.names.name_kind` is applied and all five views are in links.rows.
Sampled `person` rows that are people: FMA 0 of 15 (trading names, websites), Commerce 6 of 15, overseas investment 8 of 15, WorkSafe 14 of 15,
courts 19 of 25. Near links that are wrong: joint names read as one person; bodies on the person rule. Goes with the name-reading tranche
(it re-keys links): the Crown as an office, FMA websites skipped, joint lines split. Trading names with no company word: not small.

30 November 2026: built: the Crown is an office, FMA websites are no row (55 of 322 read as people), joint lines keyed to nobody (1,323 in the five
views). Splitting a joint line into its people is ruling 73's rule, for donors; for these views it needs Arthur's 20 pairs. Proved by the 1 December build.

30 November 2026: Arthur, "yes" to the 20 joint lines: the review set joint-lines-1 (8 court, 6 overseas investment, 5 Commerce Commission, 1 WorkSafe).

Held 3 December 2026 (Arthur: "the follow the money work is taking too much time let's hold those cards"): not worked until he lifts the hold.

4 December 2026: joint-lines-1 answered whole (17 right, 3 wrong) and retired on Arthur's word ("it is done"). Misses: two people of one surname run together (cards 01, 13), and a business split as a person (15); two businesses split rightly but placed on a person's side (18, 19). Lesson: a-joint-line-of-one-surname-and-a-business-name-are-the-splitter-s-misses. Held work: nothing built.
