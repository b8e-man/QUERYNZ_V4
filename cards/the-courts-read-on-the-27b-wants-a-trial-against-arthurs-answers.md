# The courts read on the 27B wants a trial against Arthur's answers
kind: finding
state: closed
use-case: -
session: integrator-365efcb
opened: 2026-11-30
closed: 2026-12-02

Arthur, 30 November 2026, asked whether qv4-courts-read should move from Flash-Next (text-reader profile,
by night on node2 only) to Qwen 3.8 27B (by day on all four cards), then: "okay. let's card that."

For the 27B: on news it read quotes 90% right ungated against Flash-Next's 52%, and roles 92% against 85%
(Arthur's answers, tranches 2-7, 467 articles; profiles.toml, news-reader). Roles (judge, counsel, party)
are most of a court reading. By day the courts read would not wait for the night shift.

Against: the 26 November spot check found the 27B leaving names out on Hansard, beehive and council minutes,
which is why those lanes stayed on Flash-Next (commit 21b3400). Courts were not in that check. 122,374
rows are in courts.documents; how many are read, and by which model, was not checked, so the size of a re-read
(or of a register read by two models) is to be measured first. By day the 27B's 16 slots are all on the news read. The wait is not measured (a line count of
`--pieces` gave 83, its error output included).

The trial: about 30 judgments, of the court document profiles in the holding, read by both models into a
throwaway support.reader.Store, never piece() (lesson
a-spot-check-of-a-new-model-uses-a-throwaway-store); names compared in both directions; a review set on
the board's review tab, one claim a card, asking only what is wrong (Arthur's rule for the offices sets).
Run on node1's 27B by day through its own port, outside the scheduler, as the o4 trial was.

Closes when Arthur has answered the set and ruled: the courts read stays on Flash-Next, or moves to the
27B with a jobs.toml [standing] change and a courts reader version bump.

2 December 2026, Arthur: "change to 27b"; no re-read of what Flash-Next read ("4a. no"); a new profile version to track it ("correct?"). Built on branch courts-27b (9fcf512), not merged: 18 profiles' new versions name courts-reader, no reading version moves, 600 of 600 live readings still found.

Trial the same morning (27 judgments in nine profiles, 3 of 30 skipped; throwaway store, names compared by token sets; scripts in scratch courts-trial): Flash-Next named 437, the 27B 361; 90 Flash-Next names the 27B lacked, 89 of them printed in the document; 19 the other way. Missed by role: 24 other, 23 party, 21 agency, 18 company, 4 judge, no counsel. Handing the register names before: 25 of the 90 back, 60 of the 27B's own names lost; asking after: 22 back, 64 of 135 unlisted register names added. Not judged by Arthur. Held for his word.

2 December 2026, Arthur (14): "keep flash next and add the after-question". The 27B switch is not taken (branch courts-27b left unmerged). The names check is built (registers.courts.model_read 4, read 4): after each new reading, the sighted register names it left out are asked in one question and stored as their own reading; the load adds the person and body answers. Documents read before today are not checked unless Arthur asks.

2 December 2026, Arthur (15): "yes": the names check is put to the 100,945 judgments already read, by night after new documents, once the first night's answers look right.
