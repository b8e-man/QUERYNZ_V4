# White Pages and Yellow Pages, every dated copy (draft position, hard limit 9)

DRAFT for the lawyer's review. Written 6 December 2026, before any record of the source was seen, from the provider's
description and the statutes; every point marked "lawyer" is open. Nothing from this source is shown by a product, put
on the public site or exported until the lawyer has read this page and Arthur has ruled (hard limits 9, 13, 14, 15).

Class: New Zealand's telephone directories as published on the web: White Pages (`whitepages.co.nz`: residential and
business listings) and Yellow Pages (`yellow.co.nz`, earlier `yellowpages.co.nz`: business listings), now run by Thryv.
A listing prints a name, an address and a phone number. Residential listings were taken off the live site on 13 July
2026. The estate wants every dated copy: the newest live listings and sitemaps, and every archived copy, from the
Internet Archive's Wayback Machine (its CDX index and each capture) and from Common Crawl (its index and WARC records),
residential pages from at least 2012. Use (Arthur, 13 November 2026): for each person or business, the addresses
over time; for each address, its occupiers over time. Lane: `registers/directories`.

No `hosts:` line, on purpose. The estate fetches none of these hosts: the ingest provider collects them and serves them
as the corpora `estate-whitepages` and `estate-yellow` (request estate-directories@2026-11-13b). A `hosts:` line here
would open the fetch gate to them; it stays shut.

1. **Is the page open?** Partly, and the parts differ.
   - The live sitemaps are open (the provider reports them collected).
   - Residential detail pages sit behind a challenge (`/ycaptcha`), and `yellow.co.nz` behind a Cloudflare challenge
     (the provider, out-b0a417ce43d2b52b). A challenged read is a failed read (hard limit 6): the provider does not
     solve or get around one, and a challenge page that arrives anyway is set aside unread.
   - The Wayback Machine and Common Crawl are open public archives: their indexes and captures are served with no
     login. What they hold is what the directory sites served openly to their crawlers at the time, so an archived
     residential page was open when it was captured. Lawyer: whether a page later withdrawn by its publisher (13 July
     2026) may be taken from an archive copy rather than the site; Arthur's request accepts archive copies.
   - Any page reached only through a login is not ours (hard limit 6). The provider's records carry their capture
     provenance; a record that says it was challenged is a failed read.
2. **Is storing it lawful copying?** Unsettled; a main question for the lawyer.
   - A directory is likely a compilation, protected as a literary work (Copyright Act 1994, ss 2 and 14), on the skill
     and labour of selecting and arranging it. A single listing's facts (a name, an address, a number) are not
     protected; storing whole pages, or a substantial part of the compilation, is copying (ss 16 and 29) unless an
     exception covers it. New Zealand has no database right and, at this writing, no text-and-data-mining exception
     (lawyer to confirm).
   - The archive copies are the archives' copies of the publisher's work: the Internet Archive's and Common Crawl's
     terms grant no rights in the content they hold (lawyer to confirm both terms as they stood when used).
   - Old pages are the older owner's work (the directories changed hands; Yellow Pages Group, then Thryv): the copyright
     owner of a 2012 page may not be today's site owner (lawyer).
   - The build keeps the pages whole inside the estate, opened to no one (ruling 142; hard limit 13). The use is facts
     in two lists, not republication of pages; the lawyer says whether that use, and any product, needs a licence.
3. **What terms did we accept?** None by click: the estate fetched nothing. Open points for the lawyer:
   - The directory sites' terms of use (the provider is asked to capture them, current and archived) very likely bar
     copying, scraping and commercial reuse of listings; whether they bind the estate, which never used the sites, or
     the provider, who reads only open pages, is the question.
   - The Internet Archive's and Common Crawl's terms of use: whether they permit this use of their copies.
   - Whether the provider's own acceptance of any terms passes to the estate.
4. **What does privacy law, or the register's statute, limit?** The heaviest question here.
   - Every residential listing is personal information, and its address is a home address (hard limit 15). A list of
     a person's addresses over time, and of an address's occupiers over time, is a profile of where people have lived.
     Its misuse (finding a person who moved to get away from someone) is the harm to keep in view.
   - Privacy Act 2020: a directory is a publicly available publication. The information privacy principles on use and
     disclosure (IPPs 10 and 11) allow use of information from one, but under the 2020 Act not where, in the
     circumstances, it would be unfair or unreasonable (lawyer to confirm the wording and its reach). Listings the
     publisher withdrew in July 2026, people who later chose an unlisted number, and old addresses re-joined into a
     history are exactly the circumstances that test it. IPP 8 (accuracy): an old listing is not a present address;
     every span is shown with its dates and source. IPP 9 (keep no longer than needed) against ruling 142 (keep
     everything): lawyer.
   - The Telecommunications Information Privacy Code 2020 governs subscriber information and directories, including
     unlisted numbers and reverse search (finding a name from a number or an address). Lawyer: whether it binds a
     second-hand holder such as the estate; list 2 (an address's occupiers) is a reverse search in effect.
   - What the estate does meanwhile (ruling 142; hard limits 11, 15, 16): every listing kept whole in
     `directories_private` and the links lane's `pub_private` only; every residential address flagged a home, and a
     business at a listed home flagged too; on every published view a home's address, address key, phone and page
     address are blank; a listing the reader cannot prove a business is treated as residential. No session prints a
     listing. No product shows residential rows until the lawyer and Arthur have ruled; business addresses are shown as
     a company's registered address is.

Crawl delay: not ours to honour (the provider fetches). Floor: none here; the provider's own politeness applies (hard
limit 7) and a publisher's direct request to stop is honoured. Author: the directories build agent (Opus),
6 December 2026, from the provider's letters (`docs/letters/mcp-provider-2026-11-11.md`) and the statutes; no page of
the source read.
