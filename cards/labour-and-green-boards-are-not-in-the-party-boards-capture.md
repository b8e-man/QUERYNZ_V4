# Labour's and the Greens' boards are not in the party-boards capture
kind: finding
state: closed
closed: 2026-12-01
use-case: 1
session: party-boards-1
opened: 2026-10-21

The party-boards lane (ruling 72) reads the old `party-boards` capture, 2017
onward: 869 distinct pages of 13 parties. It holds no board page for Labour
(its 2017 New Zealand Council page lists no one; its other pages are the
caucus and a 2017 news item on a new president) or the Greens (`about`,
`our_people` and the governance policy: no officers listed), and none for
Vision New Zealand in the window. So `pub.party_board_roles` has 0 rows for
the three. The frozen site shows Labour's 27-seat New Zealand Council read
from `labour.org.nz/party-information` and ACT's officers from
`action.act.org.nz/contact`: both in the whole-site capture `party-sites`
(46,843 files), which this lane does not read.

Which side is right: the frozen one holds more, from pages this capture
lacks. Still needs: Arthur's word on reading the whole-site capture's
governance pages through this lane (the same profile, new shapes per page),
and for the Greens whether any captured page lists the party's officers.
Owner: party-boards.

30 November 2026, Arthur: "yes" (ruling 182): read the governance pages of the whole-site `party-sites` capture. No fetch. Building.

1 December 2026, ruling 182 done (e982be7, reader 2, profile 3): `pub.party_board_roles` 2,876 to 3,265. Labour 286 rows from 11 captures (26 council members
each; the frozen site's 27th is a head office staff line), ACT 274 to 365, Vision New Zealand 12; no earlier row changed. The Greens stay at 0: a keyword search
of the first and last capture of each of their 4,717 page addresses found no page naming a national officer (a label search, not a reading of every capture).
