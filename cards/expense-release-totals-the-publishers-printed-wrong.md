# Expense release totals the publishers printed wrong
kind: finding
state: closed
closed: 2026-11-30
use-case: 1
session: interests-expenses
opened: 2026-10-20

The lane checks each release's printed grand total against the sum of its
lines (`python -m registers.expenses.check`). On the full set, 20 October
2026: all 31 members' grand totals equal their rows; two members'
releases print a category total that does not (October to December 2022:
the Inter-Parliamentary Office's grand total, $131,106, leaves out
Labour's $165,368; October to December 2025: $516.19 moved between the
two accommodation columns in the National and grand totals). Of 72
Executive release tables, 64 grand totals equal their rows and 8 do not;
and 23 ministers' lines do not add to their own sub total (Steven Joyce,
October to December 2012: categories $55,179, sub total printed $27,215),
which the lane sets aside, never publishes.

Every case looked at is the publisher's arithmetic: the cells match
LibreOffice's reading of the same files exactly. The check therefore
fails on these releases every time it runs. At the checkpoint: accept onto
the known-limits page (the release's figure and ours are both shown), or
keep a list of known differences the check passes over.
Blocks: nothing.

**For Arthur's review (25 November 2026).** The lane check is still red on these releases every night. As of today:
- parliamentary-service: 31 release tables; 2 have a column that differs from its rows.
- internal-affairs: 72 release tables; the grand total equals the rows in 64; a column differs in 13.

Examples, printed against our row sums: 2016-10-01..2016-12-31 Domestic Air Travel 255,918.71 against 254,415.55; 2020-10-01..2020-12-31 Sub Total Internal Costs 658,332.00 against 661,981.22. Arthur, 25 November: "card this for review". The choice is unchanged: the known-limits page (both figures shown), or a list of known differences the check passes over.

30 November 2026, Arthur: "lets dice deeper". Read from the lane's tables: the 23 set-aside ministers' lines ($521,461.85 of categories) are not on
pub.minister_expenses. In 10 (seven releases) every category column's printed total equals the rows, and the printed grand total equals those
columns, so the minister's own sub total is the misprint ($178,910.67). In 6 the categories tie but the grand total does not agree with the columns. In 7 a category column
differs, so which figure is wrong is not shown. The red has one more cause: the check sums the ministers' own sub totals, misprints included, against the grand total.
Arthur has not ruled.

30 November 2026, closed on Arthur's "yes" (the note above is superseded: it split the 23 lines 10, 6 and 7, and the card's "every case is the publisher's
arithmetic" was wrong). The workbooks were opened. One line was our reader's fault ("(26) (D)" read as 0, now minus 26). Seventeen are published as printed
with `line_issue` and `line_sum`; Collins in early 2015 has nothing to add; four stay withheld (`known.py` WITHHELD, named in the report's expense section).
The check passes over exactly the 17 totals of `known.py` TOTALS and goes red on anything new. Two of them, April to June 2023 ($2,049 and $920), have no cause found.
Full lane: 6,225 lines published, 4 set aside; `pub.minister_expenses` 13,467 rows to 13,578.
Also fixed: ministers' names had been read surname-first since 0962e57 (2,060 lines).
