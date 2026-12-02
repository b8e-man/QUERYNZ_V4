# The High Court's outcomes are not read
kind: finding
state: open
use-case: 2
session: courts-1
opened: 2026-10-21

The courts lane reads the outcome of 74 of the 83 Supreme Court and Court of
Appeal judgments held, from the lettered orders under JUDGMENT OF THE COURT,
as a closed vocabulary. The High Court puts its result in its last
paragraphs or in prose, and sentencing notes end in a sentence: 0 of 65 read.
A deterministic "Result" section reader would take some; the rest is the
model arm the old estate sanctioned behind a review (allegations recited are
not findings). The legal counterparty template shows the High Court's
judgments without an outcome until then.

3 December 2026 (the courts plan, tranche 3): measured live, 67 of 32,653 civil and 0 of 5,694 criminal High Court judgments had an outcome. `registers/courts/outcome.py` reads it without a model where the orders give none: the section under the last result heading, else the last three numbered paragraphs, else a sentencing's imposed sentence kind ("sentence: imprisonment"), closed vocabulary. On a fixed sample of 600: civil 31%, criminal 83%; on Court of Appeal judgments with orders already read it agrees on 66 of 82, differs on 3. The rest (costs, case management, prose) is tranche 6, the model arm in the night window. Closes when the next load publishes the deterministic outcomes and tranche 6 is decided.
