# Quotes found by pattern, then judged by the model
kind: finding
state: open
use-case: -
session: integrator-365efcb
opened: 2026-11-30

Arthur, 30 November 2026, asked whether the news read should find quotes deterministically, pull them out and run
the model over them, then: "let's card this and apply a special rule that we dont have to remove any cards to add
this one". Exempt from close-two-before-opening-one by his word; the card before it
(the-courts-read-on-the-27b-wants-a-trial-against-arthurs-answers) was opened with one closure, not two.

The idea: quotation marks ("…", '…', the curly forms) found by pattern, so a quote in marks is never missed and its
text is exact (no quote a word late, no words the gate finds missing from the text). The model is then asked only
whether each candidate is a quote and who says it, given the paragraph around it and the read pass's entities, not
the whole article: cheaper on the cards that the news read keeps busy by day. Many of Arthur's notes are on
candidates in marks that are not quotes (scare quotes, names such as "liberation day", jargon such as "hip-drop", a
turn of phrase), which is the question the model would get one at a time.

Weak: reported speech with no marks ("Treasury warned that ...", "according to police ..."), which Arthur's answers
count as quotes: a saying-verb list picks candidates for the model, or the whole-article quote pass stays for these.
A speaker named paragraphs before "he said" needs a wide window. A reader's comment or an advertisement is told by
the page's structure, not by pattern.

First, a measure, no model: a pattern finder over the 32 hand-labelled articles (registers/news/gold/labels): the
share of labelled quotes it finds, split into marked and reported; the share of its candidates that are not quotes;
the same against the 115 judged quotes in registers/news/gold/judged.jsonl. Build only if marked quotes are nearly all
found and reported speech is the smaller part.

Closes when the measure is recorded and Arthur has ruled: build it (a news reader version bump), or not.
