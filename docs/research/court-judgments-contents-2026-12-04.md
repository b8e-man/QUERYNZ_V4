# What court judgments hold beyond the people named (4 December 2026)

Arthur, 4 December 2026, on the court inspector: "first lets take a look and see whats there to find".

**Method.** 335 judgments dated 2026 with no names withheld, sampled across 23 courts and tribunals (40 each from the High
Court, Court of Appeal, Employment Court and ERA; 15 or fewer from the rest; seed 4). That is 3,573 pages and 7.6 million
characters. Text was taken from the text layer, and patterns were counted on the box. No page text passed through the
session; the examples below are citations, statute names and amounts only. Script:
`scratchpad/survey.py`, kept with this note's commit message.

| What | Judgments holding it | Per judgment holding it |
| --- | --- | --- |
| Other judgments cited (neutral citation) | 96% | 6.3 |
| Law reports cited (NZLR, ERNZ, NZAR …) | 51% | 3.2 |
| Statutes named | 86% | 3.3 |
| Section references | 83% | 11.1 |
| Dates in the text | 100% | 14.4 |
| Money amounts | 52% | 13.0 |
| Damages, compensation, reparation, penalties | 47% | 8.8 |
| Costs orders (scale, category, indemnity, sums) | 11% | 4.3 |
| Places (main towns) | 70% | 4.7 |
| Quotations of 8+ words in quote marks | 59% | 4.8 |
| Witness evidence (affidavit, gave evidence, cross-examined) | 32% | 4.9 |
| Charges (charged with, pleaded guilty, convicted of) | 18% | 2.9 |
| Sentences (imprisonment, home detention …) | 14% | 9.2 |
| Land (record of title, Lot, DP, Māori land block) | 10% | 10.1 |
| Suppression orders stated in the text | 4% | 3.7 |
| A company number or NZBN printed | under 1% | |

Quotations (960 in all): 180 are a person's words (first person, or "said", "told" or "wrote" just before), 150 are the
law (a statute, rule or another judgment), and 630 are other (a document's wording, a contract term, a policy). A block
quotation set off by indentation and not quote marks is not counted, so quotations of the law are undercounted.

Headings: Introduction 98, Background 80, Decision 69, Result 68, Costs 67, Analysis 40, Summary 17, Issues 16. No
catchwords or headnote are printed, so subjects would be a reading, not a copy.

The most cited statutes in the sample: Employment Relations Act 2000, Accident Compensation Act 2001, Resource Management
Act 1991, Residential Tenancies Act 1986, Holidays Act 2003, Immigration Act 2009, Human Rights Act 1993, Privacy Act 2020,
Criminal Procedure Act 2011, Senior Courts Act 2016.

The counts are pattern counts, a first look, not a measured reading: "category 2" can be a costs category or anything else
numbered, and "will" counts the verb.
