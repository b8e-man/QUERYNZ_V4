# The courts and ERA pages the old news copy holds are missing from the courts collection
kind: finding
state: open
use-case: all
session: integrator-40ea495e
opened: 2026-11-20

The provider says it holds these sites in its courts collection, not estate-news (reply out-9ce171a4b300662e to
estate-news-old-only-sites@2026-11-18). On Arthur's ruling of 20 November ("count as new copy but check it is the
same as the copy it is replaceing") a site moves only when the new estate holds every address the old copy holds
for it (registers/news/load.py `ELSEWHERE`). On 20 November:

- courtsofnz.govt.nz: 152 of the old copy's 154 addresses held, 2 missing;
- determinations.era.govt.nz: 3 of 53 held, 50 missing;
- environmentcourt.govt.nz: 1 of 2 held, 1 missing.

`news.sites` names each as "held elsewhere, gap". The missing addresses: the old copy's rows for the host in
news_private.articles whose url_key is in none of load.ELSEWHERE_SOURCES.

Next: once the current news work is cleared (Arthur, 20 November: "we will ask once we have cleared the deck of the
current work"), send the provider the missing addresses and ask whether its courts collection holds them under
another address or does not hold them; if not, ask it to collect them.

30 November 2026: 60 missing (determinations.era 50, courtsofnz 9, environmentcourt 1). Not sent: Arthur's "once we
have cleared the deck" is not confirmed met.

30 November 2026, later (Arthur: "sure. lets move ahead"): the 60 addresses sent, section `court-and-era-addresses`
of estate-small-gaps@2026-11-30b.

3 December 2026: the provider answered (1 December): the 50 ERA determinations were collected into courts-era on 1 December, each at its upper-case address (the host is case-sensitive); the 9 court PDFs and the Environment Court citation are resolved to the court's current addresses and collected by 5 December. Its ERA 2026 coverage was 657 to 883; 448 to 502 land with this collection and 503 to 656 were not held. Closes when the pull holds all 60.
