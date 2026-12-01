# The site build drops every disclosure when the Commission's listing is a new document
kind: finding
state: closed
use-case: 1
session: integrator-365efcb
opened: 2026-11-30
closed: 2026-12-02

The build of 30 November was refused at its commission gate (the fixing agent): 305 of 448 disclosure rows cite a listing document
(0d00405d) the frozen release's listing does not hold, so `products/published_site/pin.py` left them out. The rows' document is the
Commission's whole page, so one new page moves every row at once. The cause `disclosure-donor-names-read-differently` in
checks/comparison.py then explains the vanished pages as page titling, so it can hide this. Last accepted build 2026-11-26T0800 (the
agent's reading). The public site is not affected.

30 November 2026 (evening): cause measured: the provider's copy of the table (fetched 29 November 22:45) outranked the old folder's, whose bytes
were unchanged and so keep an earlier fetch time; the two read the same (305 of 305 rows, same places). Fixed in `registers/disclosures/from_mcp.py`: a
table that reads the same is cited from the old folder. Closes when the 1 December load and site build pass. A provider copy that does differ still wins,
and its rows then drop from that day's build; `disclosure-donor-names-read-differently` explaining such drops away (checks/comparison.py) is not changed.

2 December 2026: closed. Version 2026-12-02T0800 built from the 2 December listing, every gate green with no flag; the commission gate passed on 1 and 2 December.
