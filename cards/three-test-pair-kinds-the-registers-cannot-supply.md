# Three test-pair kinds the registers cannot supply yet
kind: finding
state: accepted
use-case: 1
session: links
opened: 2026-10-20
closed: 2026-11-30

Plan 4.3 names five kinds of pair whose truth the registers state. Two are
supplied (`links/pairs.py`: two directors with one name on one company at
once; two candidates with one name in different electorates at one
election). Three are not, and the known-one-person side is thin because
of it:

- **The same role across monthly company files.** The companies lane keeps
  one row per role across the files (`first_file` to `last_file`), and the
  monthly file carries no role identifier (15 of 1.19 M old roster rows had
  one). There is no second row to pair. A later month's file gives nothing
  new on this.
- **The same charity officer across annual returns.** The charities
  register is captured (`charities-capture`) and not yet published; the
  feed's officer identifier will supply this kind in volume once a
  charities lane publishes. Re-run `links.pairs` then.
- **A candidate across an original and an amended return.** The
  candidate-returns lane is not built.

Two substitutes from the sources' own statements stand in: a seat and the
candidacy the official result says won it (the house lane's own join, 142
pairs), and the same donor by name and amount across a party return and
the amendment the Commission says replaces it. The error rate on the
one-person side is therefore measured on a few hundred pairs, mostly
politicians, which the rules never confirm by name. Accept until charities
publishes; then re-draw.

**On the "two directors" kind's truth (added after measurement 3).** 61
of 430 drawn pairs carry an identical full name and middle name on one
company in the latest file. The register lists a re-appointed director
beside the earlier row, so some of these are one person twice, not two
people; the kind's truth is clean only where the middle names differ or
are absent. The measurement counts them apart. A later month's file, or
the register's own appointment history, would settle them.

**After candidate-returns published (review session, track C, 20 October).**
`candidate-across-amended-return` is supplied: the filing candidate's own row
on an original return and on the amendment the listing links, 2 pairs (the
lane holds 5 replaced returns; for 3 the replacing document is not among the
372 totals rows). `donor-across-amended-candidate-return` (same donor and
amount on both) finds none. The charities kind still waits on a charities
lane publishing; the monthly-file kind stays unsupplied. The one-person side
is therefore 144 pairs, 142 of them politicians the lane's own identifier
joins; the review agent's pass mark is measured on those, and said so.

**After charities published (fix-links-1, ruling 114, 28 October).** The
links rows now read `pub.charity_officers` (586,095 people). The feed's
`OfficerId` is the view's own key: 589,366 identifiers on 589,366 rows,
none repeated. It keys one officer row, not a person: one person on two
charities, or across two returns, carries two identifiers. So the
charities kind supplies **no** one-person pair, not hundreds
(`links/measurements.md` section 10). The register's officer rows hold no
other per-person identifier. The one-person side stays 144 pairs, 142 of
them politicians, and the review agent's switch stays off. The card stays
open: no kind is supplied yet.

Accepted 30 November 2026 (integrator, the card-closing plan, Arthur: "yes"): the charities kind it waited for supplies no pair (links/measurements.md section 10), the review agent it served is gone (ruling 180), and the registers supply none of the rest.
