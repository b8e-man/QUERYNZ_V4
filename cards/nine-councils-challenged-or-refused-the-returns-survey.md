# Nine councils challenged or refused the returns survey
kind: finding
state: open
use-case: Follow the Money, local tier (step 6.3)
session: local-elections-1
opened: 2026-10-22

Failed reads on 22 October 2026, logged and not retried (hard limit 6):
Waikato Regional, Environment Canterbury, Chatham Islands, Matamata-Piako
(Incapsula), Southland District (a CAPTCHA), Wellington City, Carterton,
Mackenzie (HTTP 403), Queenstown-Lakes (a redirect to Radware's bot
manager). Nothing is solved or got around. The same s 112F(2)(c) request as
the four held councils (queue item) would get their returns as files; until
then each is a known-limits line. A council that drops its challenge is
picked up by re-running the survey for it.

30 November 2026: asked the provider only whether it holds seven of the nine (our pull shows records at addresses
matching Carterton's and Mackenzie's hosts; not opened), section `council-returns-pages` of
estate-small-gaps@2026-11-30. No read past a challenge was asked for.

3 December 2026: the provider answered (out-7512f23060a2a22d, 1 December): none of the seven is held under any corpus or host, and nothing was read at any council host. The two near-hits it names (Southland electorate returns at elections.nz; Environment Canterbury news pages) are not council returns. The records at addresses matching Carterton's and Mackenzie's hosts are therefore not returns. Nothing more to ask; the card stays a block on those councils' returns.
