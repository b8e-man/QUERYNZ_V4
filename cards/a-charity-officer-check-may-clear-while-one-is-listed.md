# A charity officer check may clear while one is listed, and seven limits pages still say no link joins the Charities Register
kind: finding
state: open
use-case: 2, 3, 4, 7, 8, 11, 12
session: integrator-365efcb
opened: 2026-11-30

Found by the fixing agent of the card-closing plan (30 November 2026), from reading the code and the report's output; no flag was run:
1. Charity officers now often arrive as `name-only@1` links, which `_charity_roles` does not count, so in 02 `charity-officer-roles`
   can say no charity officer row carries the person's name while one is listed. Six templates read `rule == "same-name"`.
2. Templates 02, 03, 04, 07, 08, 11 and 12's limits pages say no link joins the Charities Register.
3. Template 08 has the stale bankruptcy guard and text the other four had (card four-templates-still-say, closed): rules.py 418 to 433,
   limits.md 10, template.toml 21 and 240.
