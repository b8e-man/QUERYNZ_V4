# 251 scanned large-donation declarations have no page reading yet
kind: finding
state: closed
use-case: 1
session: disclosures
opened: 2026-10-19
closed: 2026-12-03

The disclosures lane checks each declaration's amount in the Commission's
table against the total printed on the scanned form (`form_check`). Of the
276 scans the table links (2023 on), 29 have a stored GLM-OCR reading (step
3's trial): 25 equal the table, none differ, 4 have no legible total. 247
rows show `no reading held`.

Two pieces, neither inside the lane's fence:

1. **The job.** `qv4-disclosures-read`, one piece per scan,
   `python -m registers.disclosures.read --scan <sha256>`, on a worker
   holding the GLM-OCR profile (prompt "OCR", 200 dpi, profile
   `ec-donation-disclosure-20k`, every page as an image: the form's text
   layer carries labels, never the typed values). About 250 scans, one to
   three pages each. Catalogue entry in `support/scheduler/jobs.toml`,
   installed by the integrator after the merge; queued once, then on the
   lane's rebuild for a scan with no reading.
2. **Two stamps for one reader.** The trial stored its readings under
   `support.trials`' settings (dpi, prompt, weights, level, temperature …);
   `support.docread.read_document` keys a page reading on `{dpi, prompt}`
   alone. So `read_document` cannot replay the trial's 46 pages, and the job
   above would read those 29 scans a second time under another key. The
   lane replays by globbing the store (`form.stored`), so nothing breaks;
   the fix belongs in `support/docread` (one settings shape for the page
   reader, or a lookup that accepts a reading made under a superset).

30 November 2026: the scan reader now lists its own pieces and the load queues it; row 9005 queued by hand for the 18 (the load ran before node1's worker took the new list). Reading twice under two stamps is accepted: at most 46 pages.

30 November 2026, 23:30: row 9005 read all 18. Staged: no scan needs a reading; 34 (27 before) print no total under the form's label, 11 of the 18 have one.
Publishes at the 07:40 load; closes when that has run.

3 December 2026: closed on its condition. The 2 December 07:40 load ran green (qv4-disclosures-load ok) and published what row 9005 read.
