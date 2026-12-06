# The GETS supplier number is often a Companies Office company number
kind: finding
state: open
use-case: 10 tender and award intelligence; 9 government procurement integrity
session: scan-templates-1
opened: 2026-10-21

`pub.award_suppliers.nzbn_as_published` holds no valid NZBN, but its short
values are mostly company numbers. Measured 21 October 2026 against
`pub.companies.number` (in the latest file): 5 digits 29 rows, 29 hit; 6
digits 389, 388 hit; 7 digits 637, 615 hit; 8 to 11 digits, none. Of the
1,032 hits, 869 agree with the supplier's name on a crude test (the first
six letters). So about a thousand awards could be joined to their company
by an official number rather than by name alone.

The scan templates do not use it (the brief: business number only). A
number published unvalidated in a field the ministry calls the NZBN is a
hint, not a key, until a rule says so. Owner: links (a rule `company-number`
on the award suppliers, number and name together, graded by the agreement)
or the tenders lane (classify the shape as "company number" beside
`nzbn_form`). Then `tender-awards` takes it as `number = [...]` with no
other change.

3 December 2026: review set supplier-numbers-1 on the review tab (links.pairs_review supplier-numbers): 20 suppliers whose published number names a company in the latest file, 10 of the 332 whose names agree on the crude test and 10 of the 59 whose names differ. Arthur's answers decide the rule.

3 December 2026, Arthur of set 1: "I cant review these with the information offered". Set 1 retired unanswered; supplier-numbers-2 (`links.pairs_review supplier-numbers-2`) asks the same twenty with an article per card: the award notice and every supplier on it, the numbered company's dates, NZBN, registered office as filed and its directors with their dates, the company names its register record mentions (e.g. Opus's card: WSP's record names OPUS INTERNATIONAL (NZ) LIMITED), and every other company of the supplier's name. Not held: a company's former names (the register's answer we keep carries none).

7 December 2026, Arthur answered supplier-numbers-2: names agree 10 of 10 yes; names differ 4 yes (AECOM, B and C/B & C, Soar Printing/Soar Communications, NZ Translation Centre/The NZ Translation Centre) and 6 unsure (renames, acquisitions, unrelated trading names: Tyco/Wormald, Opus/WSP, FGI/Jabra, G Abernethy/Marsden Metals, ELF t/a Yoogo/Advaro, Te Tapuae o Rehua/Tokona te Raki). The rule: the published number links an award to the company when the names agree after a fold (& = and, a leading The, Ltd = Limited, the name before t/a, case and punctuation), first word kept; otherwise a hint, never a link. Set retired.
