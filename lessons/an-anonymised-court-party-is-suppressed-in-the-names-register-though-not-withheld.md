A court party the court anonymised ("[A]") is `suppressed` in `pub.names` though its own row's `withheld` is false: a surface that names parties reads both flags, and makes neither kind a name.
area: courts, judgment parties, suppression, pub.names, Panoptic, hard limit 16
paid-for-by: 2026-12-04, Panoptic courts and Gazette domains

Measuring the courts domain: `pub.court_judgment_parties` flags 16,289
parties `withheld` (their name published NULL), and `pub.names` flags a
further 3,537 party rows `suppressed` whose `withheld` is false: every one
`anonymised`, the court's own placeholder. A surface that trusted
`withheld` alone would offer those placeholders as names to open. The
domain prints an anonymised party in the "A v B" line as the court printed
it and never makes it a `Name`. Two more things a reader of these views
needs: the links lane names a party `courts:<sha>/party/<n>` and a text
reader's name `courts:<sha>/person/<n>` (the `court_people` key), so a
connection count reads both; and about 6% of 2026's citations are held as
two documents (a reissued judgment), so a story per citation is a
`distinct on` the citation, keeping the copy that withholds names.
