# Appointment notices whose appointees run together are unread
kind: finding
state: closed
use-case: 1
session: gazette
opened: 2026-10-20
closed: 2026-12-03

Of 4,509 notices titled "Appointment…" in the government sections, 1,995
give no appointee and 463 appointees inside read notices are catch-log
lines. Two causes seen in masked shapes: lists whose names the capture ran
together with no separator ("Ann Example Bob Sample as members"), and
offices filled by role alone ("appoints the chief executive of …"). The
second is no appointee at all; the first needs a name cut (the house lane's
members, or an alphabetical order) and is a guess without one. The check
holds what is read: 125 of 134 "Honourable" appointees since 2021 are MPs.

Closed 3 December 2026 (gazette agent, Arthur's gazette plan,
docs/research/gazette-plan-2026-12-03.md). The cause was the old capture,
which stored a notice's lines with nothing between them ("appointAnn",
"ExampletownBob"). `appointments.unglue` puts each lost line back; a town
with no comma before it is kept privately; a provision reference ends a
name; a table's column heading is never read as the clause. Staged on the
whole lane, check green: 3,367 of 4,516 appointment notices read (was
2,520), 1,149 set aside (was 1,996); appointment rows 11,164 (was 9,596).
The rest (offices filled by role, other shapes) is the plan's tranche A2.
Commit 6387b77f.
