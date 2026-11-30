# The two readings of the party expense returns disagree on which reconcile
kind: finding
state: closed
use-case: 1
session: comparison-2
opened: 2026-10-20
closed: 2026-11-30

The home page's party-spend section counts the expense returns whose own
total, as read, differs from the Commission's tabulated figure. The frozen
site found three: two in 2020 and one in 2023, $118,345.53 between them.
The party-finance lane finds the two of 2020 ($98,345.53) and reads the
2023 return ($20,000 apart on the frozen side) as reconciling. The spend
and broadcast figures themselves agree to the cent on both sides; only
the reconciliation count and its money differ. Four figures today.

Which side is right: neither is shown; the 2023 return decides. Owner:
party-finance, to open that return.

site-3 (2026-10-20): the shape counts the `pub.party_expense_returns` rows
whose read total differs from the Commission's figure, as the lane publishes
that check, and adds nothing of its own; 4 figures today, unchanged. The
2023 return is the lane's to open; the card stays with party-finance.

Closed 30 November 2026 (integrator, the card-closing plan, Arthur: "yes on both"): the rebuilt side is right. New Zealand Loyal 2023, page 1 opened by the measuring agent: A 300,476.58 + B 59,996.65 = 360,473.23, the
Commission's figure and the lane's (read live, parts-sum). A 200 dpi reading says 380,473.23, $20,000 more; that the frozen side took
it is inferred from the amount. checks/comparison.py says right="new".
