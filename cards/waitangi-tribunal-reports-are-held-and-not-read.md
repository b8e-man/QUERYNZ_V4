# The Waitangi Tribunal's reports are held and not read
kind: finding
state: open
use-case: 2
session: courts-1
opened: 2026-10-21

205 Tribunal documents are held (208 listed, 3 files gone) and recognised
by their profile, `waitangi-tribunal-report`, but not read: they are
reports on claims, not judgments between parties (no neutral citation, no
BETWEEN/AND; claims by Wai number and claimants; decimal paragraphs), and 80
have image pages in their first six pages (the page reader, after ruling 62).
A reading of claims (Wai number, claimants, inquiry district, date, the
document by hash and page) is its own design; until then the legal
counterparty template says "not held" for the Tribunal. The three gone files
are on forms.justice.govt.nz, outside this lane's position.

Measured 30 November 2026, and the title above is out of date: 204 of 205 are in `courts.documents`: 99 read, 53 wait on the page reader, 51
"no shape recognised", 1 over the page budget; 1 is absent. Claimants are in `courts.people` (role party). Still lacking: the inquiry district
(no column), and a Wai number on 88 of 105 report rows. That needs a profile change and a re-read: not small.

3 December 2026 (the courts plan): 6,816 Waitangi documents; 5,494 record documents and 104 published reports read by the text reader. 491 record files on the Ministry's search with no stamp at the head are now recognised by the stamp in their file name (about 81,000 pages for the text reader, queued after the courts' documents). Still unread: older reports without the download line, Rangahaua Whānui, Te Manutukutuku, hearing calendars (tranche 5); the claims reading, inquiry district and Wai number per report (tranche 7). Every report and every record of inquiry with its index asked of the provider in the draft estate-courts-standing@2026-12-03, section `waitangi-tribunal`.

3 December 2026, later (tranche 7): a report's Wai numbers are read from its first 20 pages (89 of 105, was 17) and its district inquiry from its title into `documents.inquiry` (43 of 105; kaupapa and urgent reports name none). Older reports without the download line and Tribunal papers now recognised (tranche 5). Left: Rangahaua Whānui and Te Manutukutuku, held and named, no profile. Closes at the next load if the counts hold.
