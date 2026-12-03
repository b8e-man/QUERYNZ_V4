# Two charity rows carry one NZBN, and thirty-five carry an all-zero one
kind: finding
state: closed
closed: 2026-12-03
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

3 December 2026, ruling 197 (Arthur on same-body-1: "treated as seperate as defined by their charity number"): a charity is a body by its charity
number. The fold of 881de08 is undone; the all-zero half stays. Charities rows of one NZBN are separate bodies; a Companies Office or societies body
keeps one charity number at most (its incorporation number, else its own name, else the one registered now; none where no test singles one out:
188 of 974). An NZBN of charities alone confirms a row to none, and the row's name chooses only among them. Check item 9's second line now allows
that shape and nothing else. Measured in links/measurements.md §13a.

3 December 2026, ruling 199 refines 197: the charities of one NZBN are one body where they share an officer's name or their names agree, in turn;
else separate. Built: 919 of the 956 NZBNs end in one body, 37 split; 2 trust boards or societies keep no charity group (was 188); 9 touched rows
lose their confirmed link (was 181). links/measurements.md §13b.
