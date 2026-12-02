# The organisation-name rule reaches past the exact filed name
kind: finding
state: closed
use-case: 9
session: scan-1
opened: 2026-10-21
closed: 2026-12-03

The proving scan `donors-named-as-companies` asks for donors whose exact
filed name is a company name, by the links' own rule
(`organisation-name@1`, near). On the real tables the rule's key folds the
legal ending and the country word: "Hero Limited" reaches "HERO
INCORPORATED" (the reason says several companies carry the name), and "THE
NZ LABOUR PARTY DUNEDIN SOUTH BRANCH INC" reaches "THE NEW ZEALAND LABOUR
PARTY DUNEDIN SOUTH BRANCH INCORPORATED". The lines are right as the rule
states them and each carries the rule's reason; but a scan cannot say
"exact" when the rule does not, so the template's limits say so and the
check compares names as the rule does.

What the shape needs from the links: the rule's reason to say which fold
matched (legal ending, "NZ", exact), or a second, stricter rule for the
exact filed name, so a template can choose. Owner: links; the decision
queue already holds "may a company name alone confirm a donor".

30 November 2026: built (branch commit 707001d), not merged: it changes the reason on every near link, so it goes with the name-reading tranche and one links build.

3 December 2026: closed. The change reached main as 412231c on 30 November (707001d is its branch copy); the links builds of 1 and 2 December carried it and ran their checks green (rows 9268, 9793). A near reason now names the fold that matched, so a template can take the exact filed name alone.
