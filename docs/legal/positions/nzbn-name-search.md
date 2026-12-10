# The NZBN register's search by name

hosts: api.business.govt.nz

Class: the NZBN register's search of entities by name, asked so a report finds the sole traders, partnerships and trusts
behind a business that is not a company (Arthur, 10 December 2026: "Most farm businesses aren't companies ... build it all
into the shared report"). Not the entity detail (`nzbn-register-entities.md`) and not the change search
(`nzbn-change-search.md`). Written by the integrator's session on 10 December 2026 after one search (`search-term=HAPPER`,
HTTP 200): each entry is the entity's number, name, type, status, registration date, previous names, trading names and
industry classification; no address and no contact.

`GET {base}/entities?search-term=<name>&page-size=<n>`, with our own subscription key.

1. **Is the page open?** Through our own free subscription key, as the entity detail is; the one search answered 200. A
   refusal (401, 403), a 429, a 5xx or a challenge is a failed read: the run stops (hard limit 6).
2. **Is storing it lawful copying?** As for the entity detail: the NZBN register is public by statute (NZBN Act 2016,
   s 23 and the primary business data it makes public), the portal names no licence, and copying register contents is the
   lawyer's open question (card `the-nzbn-api-terms-and-the-copying-of-register-contents`). Each answer is landed whole by
   hash as evidence of what the register said on a day.
3. **What terms did we accept?** The portal's, when the key was issued; their text is not held (as for the change search).
   The interface states no rate limit and asks that batch jobs keep off Wednesday 21:00 to 23:00.
4. **What does privacy law or the statute limit?** A sole trader is a person, and the register makes their name, number,
   trading names and industry public; an entry carries no address. Kept: the entries that are not companies of the monthly
   files (sole traders, partnerships, trusts and the other unincorporated kinds), the search's term and when it was asked.
   A product shows an entry as a same name unless the register's own data ties it to the party; it never shows an address
   (hard limit 15), and a suppressed name is suppressed (hard limit 16).

**Politeness.** Asked only for a report's own names (the party's name and each of its people's full names), a few a report,
inside the monitor's day's limit for requests, one at a time at the host's floor (one second), off the maintenance window;
a term asked once a day at most. A lawyer reviews this page before anything is sold (hard limit 9).
