# The site build drops every disclosure when the Commission's listing is a new document
kind: finding
state: open
use-case: 1
session: integrator-365efcb
opened: 2026-11-30

The build of 30 November was refused at its commission gate (the fixing agent): 305 of 448 disclosure rows cite a listing document
(0d00405d) the frozen release's listing does not hold, so `products/published_site/pin.py` left them out. The rows' document is the
Commission's whole page, so one new page moves every row at once. The cause `disclosure-donor-names-read-differently` in
checks/comparison.py then explains the vanished pages as page titling, so it can hide this. Last accepted build 2026-11-26T0800 (the
agent's reading). The public site is not affected.
