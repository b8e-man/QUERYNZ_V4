# A candidate's expenses typed in the NIL box are read on the rebuilt site only (Selwyn 2023, $50)
kind: finding
state: open
use-case: 1
session: integrator-365efcb
opened: 2026-12-03

Found by the comparison of 2 December 2026 (frozen 2026-12-02T0619 against rebuilt 2026-12-02T0800): Abe Coulter, New
Conservatives, Selwyn 2023, expenses none on the frozen site and $50.00 on the rebuilt one (and Selwyn's 2023 spend
$35,392.29 against $35,442.29).

His return's declaration page (document 69bd012f…, page 1) prints Parts F and G and their total as $0.00 and "$50" typed
where the form says to write NIL; the Commission's summary gives no expenses figure for him. The candidate-returns
reader takes a figure typed in the step cell when every part and the total are zero (`declaration.py`, check
`step-cell`, the Commission's own reading of such a form), so the rebuilt site shows $50; the frozen site reads the
summary only. His shared-expenses page (page 10) also prints an item of about $200 with its totals $0.00: the return does
not agree with itself, and $50 is what it declares on its face.

The comparison files the two figures under this card (`step-cell-expenses`), right: new by the lane's rule. Arthur's word
if he reads the return otherwise.

Held 3 December 2026 (Arthur: "the follow the money work is taking too much time let's hold those cards"): not worked until he lifts the hold.
