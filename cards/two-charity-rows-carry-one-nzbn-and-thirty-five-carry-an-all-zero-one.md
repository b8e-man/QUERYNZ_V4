# Two charity rows carry one NZBN, and thirty-five carry an all-zero one
kind: finding
state: open
use-case: 1
session: integrator
opened: 2026-10-28

Found by fix-links-5's live check (ruling 114's bodies table, "no NZBN names
two bodies", red from the data):

1. Thirty-five charities carry the placeholder NZBN `0000000000000`. An
   all-zero number is no number: the lane's body reading and its check
   should treat it as absent. A reading fault; the next links fix takes it.
2. CC58580 and CC61425, two dance academies registered 2020 and 2023,
   carry one real NZBN. Whether two charity rows of one NZBN are one body
   (the register re-registered the same entity) or the number is misfiled
   is a rule question for Arthur: fold them as one body, or leave two and
   abstain where a name meets both.

The check stays red on its "no NZBN names two bodies" line until both are
settled.

30 November 2026: both halves were built on 30 October (881de08, which says the card closed): an all-zero NZBN is none, and every charity row of one NZBN
is one body. No ruling of Arthur's for the second was found. It is wider than one pair: 956 NZBNs are on two or more rows. Arthur: "this needs to go into
a new kind of review": the review set same-body-1 (`links/pairs_review.py`), 137 cards, this pair first. Closes on his answers.

3 December 2026, Arthur (ruling 197): separate bodies, each defined by its charity number. Being built in the links; closes on the links build that runs it.
