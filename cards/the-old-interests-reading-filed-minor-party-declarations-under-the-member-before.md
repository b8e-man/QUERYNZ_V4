# The old estate's interests reading filed minor-party members' declarations under the member before
kind: finding
state: open
use-case: 1
session: interests-expenses
opened: 2026-10-20

The old `mp_interests.parse` recognised a member's header only when the
party was one of eight words, and only with no bracket in the name. So
Māori Party, United Future, Progressive and Mana members, independents
printed "Name (Electorate)", and one member with a nickname in brackets
were not members to it: their declarations joined the return of the member
printed before them. Its own register (`mp_interests.registers` in
`nzbn_canonical`, read through the standby) counts 2 to 8 fewer members
than this lane in 19 of 21 editions (2006: 113 against 121); every
difference measured is one of those headers.

The frozen product reads that register. If it shows any MP's declared
interests, some carry another member's. For the comparison with the
frozen site (step 4.5): expect these differences, and they are the old
estate's. No change to the old estate (hard limit 19); Arthur's call
whether it is a published figure that is wrong.
Blocks: nothing.

1 December 2026, checked (the card asked): the frozen site does show them. Release 2026-11-30T0617, person pages' `interests_extra`, each row's text looked up in
`pub.mp_interests` for its last edition: 3,469 rows, 3,309 found, 3,242 under the page's member, 49 under another member only (text over 14 letters, one holder),
on 8 members' pages, editions 2006 to 2023: 45 in editions to 2018, 1 in 2019, 3 in 2023 (rows of the 2023 register under the member before). The 160 not found and
the 18 left over were not looked at. `interests_tree` was not compared. Arthur's: a published figure wrong (hard limit 19).

1 December 2026, Arthur: "fix" (ruling 185); the exact change goes to him first. Measured in the old table itself (`mp_interests.interests`, 25,147 rows, read only):
24,100 rows sit under the member this lane reads, 540 under another member whose text it is alone (2006 to 2026; 42 in 2021 to 2023 and 7 in 2026), 126 whose text several
members share, 381 not matched; two of the 540 (Russell 2019, Sosene 2025) are one row each and may be a shared wording. `is_member_header` in `ingestion/mp_interests/
parse.py` still lists eight party words. The graph claims made from the table were not looked at.

1 December, ruling 186 ("yes"), prepared and not run: `querynzv4-work/handoff/fix-mp-interests.sql` (537 rows; Russell 2019, Sosene 2025 and Parmar 2017 left out as
shared wording) and `undo-mp-interests.sql`, rehearsed in a rolled-back scratch copy of the whole table: 537 changed, a second run stopped, the undo put all back. Release
2026-11-30T0617 cites 160 of the 537 rows on 14 person pages; 9 of the members gaining rows have a page (by name). A session holds no write
login to that database: Arthur runs it. The next daily release (06:17) would show it.

1 December, Arthur ran it on node1: `UPDATE 537`, `COMMIT`. Read back: 537 of 537 as intended, 537 saved, 25,147 rows; only the three left out still sit under another member. Open: the 2 December release's pages, and the old graph's claims.

3 December 2026: release 2026-12-02T0619, the same test as 1 December: 3,465 rows on person pages, 3,305 found in `pub.mp_interests`, 3,293 under the page's member, 0 under another member only (49 before the fix). Left open: the old graph's claims made from the table, not looked at.

Held 3 December 2026 (Arthur: "the follow the money work is taking too much time let's hold those cards"): not worked until he lifts the hold.
