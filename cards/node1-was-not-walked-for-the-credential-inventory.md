# node1 was not walked for the credential inventory
kind: finding
state: closed
use-case: track H
session: security
opened: 2026-10-22
closed: 2026-12-02

H.1 asks that the inventory be walked against the file and variable names
on both boxes. Node2 was (`docs/security/inventory.md`, verdicts only).
Node1 answers on 10.0.0.10 but a login there is not on this session's
allowed list, and node1 waits on its setup card (ruling 57). Its column
in the inventory repeats what the old inventory recorded.

Owner: the session that does node1's setup, or security-2 once a login is
allowed. The walk is the same presence checks, one named variable at a
time, and the leak search's shell-history and journal sources run there
(`python -m support.security.leaks --path ~/.bash_history --journal
--journal-user`, from the checkout on node1).

30 November 2026: the leak search's two sources were run on node1 (places only, no value read): `~/.bash_history` lines 81, 84 and 90 (assignment
of a password), and ten journal lines of kind token-40 under `python` (8, 15 and 30 November; not compared, not opened, so a 40-character hash
is not ruled out). The presence checks were not run: the safety hook refuses any command that reads the credential folder, over ssh too. They
need Arthur's hands or a hook rule of his.

2 December 2026: walked. Arthur listed node1's credential files and variable names (names only). New to the inventory: `ppsr.env` (`PPSR_API_KEY`), `proxy.env` (`SCRAPER_PROXIES`), `businessdesk.env` (a second copy of the BusinessDesk login). Held on node1 though the inventory said node2 only: `cloudflare.env` (the deploy token), `offsite.env`, `offsite-read.env`, `insolvency.env`. Absent on node1: `v3.env`, `x.env`, `statsnz.env`. node2's own listing the same day is identical, file for file and name for name: the three new files are on both boxes.
