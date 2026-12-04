Set register capitals in ordinary case by the run, not the word: "FRANKEL CONSULTANTS LIMITED" and "John SAX" are register capitals, "reform of the RMA" is an initialism, and a word-by-word rule turned RMA into "Rma" on the first live render.
area: board, panoptic, case, display, names

Why: Panoptic's case pass (products/board/panoptic/case.py, 5 December 2026) first recased every all-capitals word with a vowel. On the live Hansard page it printed "Minister responsible for Rma Reform" and "Eag members"; on courts "Yxz v WZZ" (anonymised initials, Y counted as a vowel). A word in capitals is register shouting when its neighbour is also in capitals, or when it follows a given name as a surname does; alone inside a sentence it is an initialism.

How to apply: decide by the run and the neighbour, keep a list of known initialisms for the runs (ANZ, IAG, NZ), never count Y as a vowel for this, and keep the register's own form wherever a value is read back (the inspector's lines, filters, search). Render the real pages and read them before shipping a text rule; the tests passed on the first version.
