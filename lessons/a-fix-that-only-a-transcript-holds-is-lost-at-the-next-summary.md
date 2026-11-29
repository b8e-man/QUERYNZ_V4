A fix that only a transcript holds is lost at the next context summary: the WAL work of 24 and 26 November reached no status file, card or lesson, and on 29 November it was diagnosed again from scratch.
area: checks/standby.py, node1 WAL, docs/status.md, day logs
paid-for-by: 2026-11-30, integrator and Arthur, a re-diagnosis, an unneeded rebuild run by Arthur, and his "you appear unaware of those efforts"

**What happened.** On 24 November node1's WAL settings were restored (Arthur ran the script) and links.rows began
writing only changed rows; on 26 November 17 links tables went unlogged, on Arthur's word. The commits say "measured
at tomorrow's build"; nobody measured. The light went green on 27 November for another reason: the pull was failing,
so no lane loads ran. When the pull was fixed on 29 November, the WAL came back, and the integrator, working after
several context summaries, read the red standby check as "the standby is broken" and proposed work already done.

**The rule.** A fix with a follow-up ("measure tomorrow") goes into the day log and onto the board as a card with
the measurement owed, the same day. A light is read by its items, not its colour. A light that goes green while
something feeding its cause is down (here the pull, and so the loads) has not been fixed.
