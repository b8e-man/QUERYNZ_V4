A standing server's cards are reserved to the planner, so when every card stands one a new profile's job waits for ever: read `scheduler.cards` before promising a bulk job tonight.
area: scheduler, planner, search, embedding, cards
paid-for-by: 6 December 2026, track S3 (the search embedding pass, Arthur: "do the embedding pass right now")

The embedding job `qv4-search-embed` was built to run that night on profile `embedding` (bge-m3, 0.7 GB). The live
card table showed all four cards standing qwen38-27b (node1 both, node2 both; node2 switches to Flash-Next at
22:00). `cards.held()` marks a standing server's card `reserved=True` to the planner (`policy.plan` never plans a
reserved card), and the night window (`[night_window]`, ruling 129/177) stops a standing unit only for the PAGE
profile. Rule 6 (a small job never waits for ever) works only over cards the planner may plan. So a queued row
would sit waiting for a card that never comes, while every check stayed green. The free memory beside
the 27B (2.8 to 4.5 GB a card) does not help: rule 25 is one profile of ours a card. Freeing a card is a standing or
night-window change, Arthur's to give, not a session's; the job was handed over with that named.

Also seen: a pieced job whose pieces can leave work owed (a document whose text moved) must not set `until_empty`,
or each new row lists the same left-over pieces and the chain never ends.
