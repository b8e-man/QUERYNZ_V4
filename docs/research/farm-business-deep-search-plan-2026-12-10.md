# Farm Business Deep Search: the plan (10 December 2026)

Arthur, 10 December 2026: "Farm businesses that aren't companies - do all 3 but
dont pollute the current interface. I think we need to carve this out as a
second product."

Product 4 in Panoptic's products menu, template `agriculture`. Organisation Deep
Search (use cases 2 and 3) is not changed by any tranche below.

| Tranche | What | State |
| --- | --- | --- |
| 1 | The product on its own: menu entry, who it is for, what is not held; starts from a name as today | DONE (this commit) |
| 2 | Start from a land title (title number, or the farm's name or owner's name finds its titles): owners and trustees from `pub.linz_title_owners`, each owner followed as a person or company start | next |
| 3 | The business-number register's unincorporated entities (trusts, partnerships, sole traders that hold a number): a name search through the fetch gate (position `nzbn-register-entities`), the answer landed, the entity's people followed. Measure first: of 20 known farms, how many hold a number | |
| 4 | Start from the farmer: a person start that reads their titles (as owner or trustee) beside their companies; the page says "start from the farmer" when the party is a trust or partnership | |
| 5 | The farm report's own sections: land (titles, owners, trustees), the business, its people; the trust's settlor and beneficiaries named as not seen | |

Each tranche is verified on real farms before the next. A person's home
address: Panoptic is the board (ruling 102, Arthur 7 December 2026), so a title's
address is shown whole and flagged; before this product is sold it applies hard
limit 15 at its own surface (a farm's title address is often the farmer's home).
