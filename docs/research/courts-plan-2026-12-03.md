# Courts: what the provider collects, what the estate reads (3 December 2026)

Arthur, 3 December 2026: "Make a plan to capture these for the mcp and pass it to the mcp." "These" are four cards:
the High Court's outcomes not read, the Waitangi Tribunal's reports, the courts files no profile recognises, and the
District Court's judgments; and two open cards on the provider's collecting (80 judgments the old listing names, 60
court and ERA addresses).

Words used here. **The provider** is the document provider (the query-nz MCP server): it crawls and downloads; the
estate reads what it lands (memory: website crawls go to the MCP). **A profile** is a document shape the lane
recognises before it reads (memory: profiles before readers). **The text reader** is the model on the boxes that
reads every person a document names; it runs in the night window. **Neutral citation**: a court's own number for a
decision, "[2025] NZHC 1234".

## 1. Measured, 3 December 2026 (live `courts` schema, read-only)

- 122,461 documents in the lane; 105,767 read. 16,439 set aside because no profile recognises them, not four:
  13,635 are the Tenancy Tribunal's orders (another lane's), 811 Waitangi files on the Ministry's search, about
  560 Health Practitioners Disciplinary Tribunal pages, 286 Environment Court files, 117 coroners' files, 64 court
  announcements, 51 Employment Court files, and smaller groups.
- **Numbering** (citations held against the highest number held, closed years): Supreme Court 91%, Employment
  Relations Authority 70% (2026: 300 of 883; the provider holds nothing below 657), Human Rights Review Tribunal
  76%, Real Estate Agents Disciplinary Tribunal 85%, Employment Court 52%, Environment Court 17%. The High Court
  holds 54% of its numbers and the Court of Appeal 49%, but both number decisions they never publish: the provider's
  comparison index names 31,982 published High Court decisions and the lane holds 29,634 by citation. The District
  Court holds 1,746 (of 5,029 in the comparison index), the Family Court 1,122, the Youth Court 221, the Coroners Court 2.
- **Outcomes**: 67 of 32,653 High Court civil judgments and 0 of 5,694 criminal ones have an outcome; the Supreme
  Court 4,193 of 4,745 and the Court of Appeal 5,987 of 6,801 (their lettered orders).
- **Waitangi Tribunal**: 6,816 documents; 5,494 record-of-inquiry documents and 104 published reports read by the
  text reader (people and summary); 811 files on forms.justice.govt.nz and 154 on waitangitribunal.govt.nz have no
  profile (record files with no stamp at the head, older reports, the Rangahaua Whānui series, Te Manutukutuku,
  hearing calendars). No inquiry district is read; the claims reading (Wai number, claimants, district) is not built.
- **District Court**: the estate's own walk stopped on 8 November; the provider's `estate-courts-jdo` now holds
  25,287 documents (the card said 294). Asked: estate-three-gaps@2026-12-03, no reply yet.
- **The provider's replies** (read first, 3 December): 77 of the 79 missing judgments held at its own addresses; the
  2 left and the 9 court PDFs and 1 Environment Court decision collected by 5 December; the 50 ERA determinations
  collected 1 December.

## 2. Prior rulings

126 and 127 (the provider's corpus is the lane's one source); 140 (the estate's JDO walk, now the provider's copy);
141 (a refused host stops gathering); 142 (keep everything, privacy at export); 173 and 174 (documents always
whole); 179 (one model per task); limits 6 and 7 (never past a challenge; polite). The old estate's sanction of a
model outcome reader behind a review: an allegation recited is not a finding.

## 3. The fix

**Provider half** (the ask, drafted, not sent: `estate-courts-standing@2026-12-03`, file
`/tmp/claude-1000/-home-user-querynzv4/218687a7-a243-4f03-b1a8-23819afcde0d/scratchpad/courts/ask.json`). One
standing collection: every court and tribunal that publishes decisions, every year from its first, whole as
fetched with sha256 and metadata, polite, a challenge a failed read; each source's own listing pages landed too;
per series and year the source's count, the numbers held and the numbers missing. Waitangi: every report and every
record of inquiry by Wai number with its index. The District Court's years stay on the open three-gaps thread.

**Estate half**, in tranches:

| # | Tranche | State |
|---|---|---|
| 1 | Measure (this page) | done |
| 2 | Shapes: a Waitangi record file named by its stamp ("Wai 1750, 6.2.004(b).pdf") is a record document; a chambers minute is a judgment; the Tenancy Tribunal's orders and hearing lists named as no decision of this lane's | done, commit below |
| 3 | High Court outcomes without a model: the result section, else the last three numbered paragraphs, else a sentencing's imposed sentence, closed vocabulary (`registers/courts/outcome.py`) | done, commit below |
| 4 | The check: numbering per court and year, unread share per profile, named set-asides (`registers/courts/coverage.py`, printed by `check.py` every night) | done, commit below |
| 5 | Profiles for the rest with more than a handful each: older Waitangi reports (no download line), Health Practitioners Disciplinary Tribunal charge pages, coroners' findings, Environment Court decisions with a registry in the citation, Weathertight Homes Tribunal ("[2011] NZWHT AUCKLAND 67"), odd READT citations | done in part, commit below: of the 1,193 PDFs left, 189 tribunal decisions by their own words (Disputes Tribunal 134, earthquakes insurance 47), 116 by odd citations (Weathertight 88, LASDP 11, ARLA 7, SSAA 6, IACDT 3, READT 2), 42 early ERA determinations, 4 ERA with a registry, 6 old Employment Court judgments, 9 older Waitangi reports, 2 Tribunal papers, 4 media statements; 98 Waitangi newsletters, calendars and Rangahaua Whānui volumes named, held with no profile. Left: 536 HPDT charge pages (HTML, a profile of their own), about 720 files mostly no decision. A sample of 678 recognised files: 2 move, both from counsel submissions to the tribunal decisions they are |
| 6 | The model outcome arm for the High Court judgments tranche 3 leaves (about 60% of civil judgments: costs, case management, prose results): one extra question after the reading, its answer kept only if it quotes the court's own words | needs the night window; asks Arthur only if the review he sanctioned is still wanted |
| 7 | Waitangi claims reading: inquiry district and Wai number per report (a profile version and a re-read) | done, commit below: Wai numbers from the first 20 pages on 89 of 105 reports (was 17); `documents.inquiry`, the district inquiry the title names, on 43 (a closed list of 25 districts, each checked by eye); the kaupapa and urgent reports name none. Claimants stay the text reader's (`people`, role party) |

**Tranche 2's cost on the text reader.** 491 Waitangi record files gain a profile and wait on the text reader:
about 81,000 pages, roughly 7,800 pieces (the 5,494 already read took 17,172). They queue after every court's
documents (`model_read` order 7), inside the existing night window; no schedule is changed. If that is too much,
hold the merge of tranche 2 and the files stay set aside.

**Tranche 3 measured** on a fixed sample of 600 (433 High Court civil, 76 criminal, 91 Court of Appeal): High Court
civil 135 of 433 now read (31%; was 0 in the sample), criminal 63 of 76 (83%); on the Court of Appeal judgments whose
orders were already read, the new reader agrees on 66 of 82, overlaps on 6, differs on 3, finds none on 7. Spot
checks of 22 readings and 45 sentencings: the dispositive words were the court's own in each. Live effect at the next
load: about 15,000 more High Court outcomes (31% of 32,653 civil, 83% of 5,694 criminal).

## 4. Durability

`check.py` prints, every night after the load: per court the share of its numbers held and the closed years short
(a court that publishes every decision, under 90%); per profile the share not read (over 10% marked SHORT); the
unrecognised by host; the named set-asides. Never a failure: the corpus is not whole while the provider collects.
Tests: `registers/courts/tests/test_courts_coverage.py`, `test_courts_outcome.py`, `test_courts_named_shapes.py`.
`checks/source_gaps.toml`'s two courts lines are out of date (they predate the provider's copies); the integrator
replaces them with this page's numbers when it merges.

## 5. Arthur's questions

None to start. One later, at tranche 6: the old estate put the model outcome reader behind a review; keep the
review, or keep only readings that quote the court's own words?
