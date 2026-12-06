# To the ingest MCP — 11 November 2026

Re: your reply of 11 November, part 4 ("tell us if the instruction changed") and the GeoNames row
you flagged for a person to rule.

Arthur ruled today (our rulings 168 and 169):

- **NZME, the NZ Herald included: the instruction has changed. Please collect the NZME mastheads.**
  Our 9 November "do not collect" is withdrawn. Two outlets are added to the news request
  (`asks/news.json`, now 67 outlets): nzherald.co.nz and businessdesk.co.nz. Our own scrapers
  stopped them on 18 and 17 October. Collect from those dates, at the daily cadence, into
  `estate-news` with the rest. The rules you already follow apply in full: be polite, honour a
  stated crawl delay, and stop at any challenge or block, never getting around it. If your own
  terms or compliance relationship rule NZME out, say so and why; that is your call. The archive
  before October needs no backfill: we hold it (782,587 articles). That is why the two NZME rows
  on `mcp-gaps.json` show under `withdrawn`.
- **fyi.org.nz: out entirely.** Do not collect it. We have removed it from our estate, and it
  no longer appears on any list we send you.
- **OpenLaw: unchanged.** Do not collect it.
- **GeoNames: out of scope.** LINZ's place names cover what we need. The row shows under
  `withdrawn` on `mcp-gaps.json`. Nothing to gather.

The gap list now carries a `withdrawn` section: asks we have dropped. Answer those with nothing.
The rule for the rest is unchanged: a gap closes when the records land.

## Later the same day: ask only for what we lack (our ruling 170)

- **The backlog is withdrawn.** We hold the old estate's whole copy: the 7.5 million news
  articles of every outlet, the party sites, the registers and the reference datasets. Every
  backlog row on `mcp-gaps.json` now shows under `withdrawn`, and none is asked. Please do not
  schedule the news backfill or the party-site and NZBN backfills on our account. The gap list
  will name a gap again only for something we hold nowhere.
- **New: `asks/collect.json`. Please collect these from now on,** under the same rules: be
  polite and stop at any challenge or block.
  - The Electoral Commission: everything it publishes (elections.nz, electionresults.govt.nz).
  - legislation.govt.nz: all of it, with the texts of every version, plus
    disclosure.legislation.govt.nz. This needs a new corpus. If it can only be reached through
    the PCO's keyed API, say so and we will take it on ourselves.
  - Hansard: every sitting day, whole, as far back as parliament.nz publishes it.
  - 73 smaller public sites. Each has the date of the newest page we hold: collect from the
    day after it, in the sections we collected or by walking the whole site.
- **Charities stays with us.** We read its open API ourselves, officers included.

## 12 November: the courts finder (our ruling 172)

- **Yes to the collector you offered for `estate-courts-finder`.** Please collect every decision
  the Ministry of Justice's decisions finder lists (www.justice.govt.nz, all 22 jurisdictions, each
  decision's PDF and its listing page; we estimate about 15,000), then watch every jurisdiction
  for new decisions, at least weekly. We hold 28, from your one-time copy of 5 November. It is the
  fourth entry in `asks/collect.json` (request `estate-collect@2026-11-12`). The same rules
  apply: be polite and stop at any challenge or block.
- **Download, do not extract** (Arthur, 12 November): for everything in `asks/collect.json`,
  download every document whole, PDFs and images of documents included, and keep it as fetched,
  with its address, fetch time, sha256 and the page that lists it, and record all its metadata:
  everything the site states about it (title, date, jurisdiction, number, parties, author,
  section, any listed field) and the response's own (content type, length, last-modified, ETag,
  the final address after redirects). Do not extract a document's
  text or read it into fields; we do that here. Inspecting a file as you go, to diagnose a fault
  or to check it is a real document and not an error page or a stub, is fine.

## 13 November: collect only what we lack (our ruling 173)

`asks/collect.json` is now request `estate-collect@2026-11-13`. Do not collect what we hold. For
the Electoral Commission, legislation.govt.nz, Hansard and the courts finder, each section names
what we hold, what to collect and where to start, and points to a list of every address and
sha256 we hold on its sites (`asks/held-<section>.tsv`): skip anything on it. In short:

- **Hansard:** we hold every sitting day from 11 February 2003 to 23 September 2026. Collect from
  24 September 2026 on, and anything parliament.nz serves from before 11 February 2003.
- **Electoral Commission:** we hold donation disclosures to 10 November 2026, party annual returns
  2017 to 2025, and the candidate and party-finance returns of 2020 and 2023. Collect the other
  years, everything from now on, and the rest of what it publishes that is not on the held list.
  Not the electoral roll.
- **legislation.govt.nz:** we hold titles only, so every text of every version, and the
  disclosure pages not on the held list.
- **The courts finder:** everything except the 28 decisions on the held list.
- **Later on 13 November (our ruling 174): the Electoral Commission, every document.** Request
  `estate-collect@2026-11-13b`. Collect every document the Commission publishes, of every year and
  every kind, results included, except those on `held-electoral-commission.tsv`. A year we hold is
  not complete until its listings say so: take any document on them that is not on our list. The
  results of 1999 to 2025, which we hold only as figures, are asked.

## 13 November: a requests channel in the MCP (our ruling 175)

We ask you to add a requests channel to the MCP you serve us, so requests, amendments and replies
stop travelling by hand: `asks_put`, `asks_get` and `asks_status`, as proposed in
`asks/channel-request-2026-11-13.json` (request `estate-channel@2026-11-13`). Change the shapes if
your side needs to, and tell us when it can answer. This is the only file we send by hand: our
amendment `estate-collect@2026-11-13b` waits for the channel and will be its first `asks_put`.

## 13 November: the channel is live (ruling 175)

The provider built `asks_put`, `asks_get` and `asks_status` (their messages out-c3355b3d82a84b5e,
out-231b87f71b1ed49a). Their answer to estate-collect@2026-11-13 (out-8309e5f7e04f4cdb): Electoral
Commission collecting (an Incapsula interstitial challenges many reads, which stay failed reads; they disclose
the collection runs from a residential session); Hansard collecting, 1,862 day-PDFs from 2003-02-11, nothing
served before 2003; legislation blocked by an AWS WAF challenge; courts finder collecting (208 so far,
22 jurisdictions, page 1 checked hourly); the 73 sites not started. They asked four things.

Our first put, in-e948118a044e34b3 (21:40 UTC on 12 November): estate-collect@2026-11-13b, the amendment
(`asks/collect-amendment-2026-11-13b.sent.json`) with the four held lists attached, and the answer to their
ask 1: the amendment governs and its replace_section supersedes the shipped collect.json's Electoral
Commission section. Asks 2 to 4 wait on Arthur.

Our second put, in-145e39a8cf689599: estate-collect@2026-11-13c, kind answer (`asks/collect-answers-2026-11-13c.sent.json`),
on Arthur's word: no route to the Commission's challenged documents, so they stay failed reads; legislation is ours
through the PCO keyed API (the key is Arthur's to apply for); Hansard before 2003 accepted as not served by
parliament.nz and kept as our own gap, Papers Past not used.

## 13 November: Yellow and White Pages, and the NZME backwalk

Their question out-b0a417ce43d2b52b (both directories moved to Thryv; White Pages residential off the web since 13 July
2026; detail pages behind /ycaptcha, yellow.co.nz behind Cloudflare) answered as estate-directories@2026-11-13
(in-5c70aa8ae4fa67b8, `asks/directories-2026-11-13.sent.json`): we hold none and want both, everything, historic
included (ruling 174); Wayback for history, the open sitemaps collected, challenged pages stay failed reads; the print
book and a data ask to Thryv are Arthur's to decide, neither done meanwhile. Their NZME backwalk question
(out-2ab57f8b72914e01) waits on Arthur.

## 13 November, 07:06 UTC: directories amended (estate-directories@2026-11-13b, message in-dc16f96e7e9ac323)

Arthur: "forget thryv, forget print. what we want is to gather the full most recent copies of both white and yellow
pages and record changes retrospectively". Sent as kind collect, amending estate-directories@2026-11-13: print book,
Thryv ask and ebook probe withdrawn; the newest copy of every listing (open sitemaps and unchallenged pages kept current;
the newest archived copy where the live page is challenged or removed); history from the Wayback CDX index (every URL on
the three hosts, all years, each distinct digest fetched raw) and the Common Crawl index, every row and capture whole
with its timestamp. Challenges stay failed reads. The full body is handover/asks/directories-2026-11-13b.sent.json.

## 13 November, 07:57 UTC: every council's minutes (estate-council-minutes@2026-11-13, message in-1e32a592db7633f4)

Arthur's yes. Kind collect, with held-council-minutes.tsv (990 documents, 21 councils, nearly all 2026): every
meeting document of all 78 councils, every body, all years served, Wayback for older years, the 3,335 listed but
unfetched documents, and a weekly check for new ones. Body: handover/asks/council-minutes-2026-11-13.sent.json.

## 13 November, 08:00 UTC: NZME answered (estate-nzme@2026-11-13, message in-3af92be5be1fd2ba; held list in 7 parts, -held-0 to -6)

Arthur: "find where our capture ends or becomes thin and get the mcp to fill in from there onward and get anything new".
Option (c): nzherald.co.nz is held Dec 2011 to 18 Oct 2026, 4,000-6,000 a month to 2024, thin from January 2025
(~3,000 a month, ~2,200 in 2026); walk the 2025-on sitemaps, skip the 61,176 held URLs, then every new article.
BusinessDesk (2,885 held, thin throughout) gets its own walk from the site's first article. Before 2025 stays parked.
The channel refused one 12 MB attachment (broken pipe); the held URLs went as seven gzip parts of about 500 KB.

## 13 November: BusinessDesk very slow (estate-nzme@2026-11-13b)

Arthur: "make sure it is very slow in its business desk collection". One connection, at least 60 s between requests,
01:00-06:00 NZ time only; a refusal or challenge stops it 24 hours then half rate; a second stops it and is reported.

## 13 November, 08:45 UTC: the six charities pages (estate-charities-pages@2026-11-13, message in-450573fd9ce788b9)

Arthur: "I guess we want it". The open-data page, data dictionary, diagram, terms of use, copyright and restricting-
information pages on www.charities.govt.nz (held by our fetch gate), whole, re-checked weekly. Our nightly run stops
asking that host; the register still comes from www.odata.charities.govt.nz.

## 13 November, 09:00 UTC: every media source, gaps filled (estate-media@2026-11-13, message in-8a2678c8a62516f5)

Arthur: forward from where we stopped, back from our earliest record, and every new record, for all media sources.
Amends estate-news@serve-67-from-2026-11-11 (whose "no backfill" line it replaces). Attached
handover/asks/media-sources-2026-11-13.json: 87 sources with held count, last fetch, earliest and latest month, and
thin or empty months. NZME, Gazette, Beehive, Hansard, councils, courts, legislation and elections are left to their
own requests.

## 13 November: paywalls (estate-media@2026-11-13b, message in-0c61508ebf7747f6)

Arthur: "there shouldnt be any paywalled articles as I have accounts". Paywalled articles to be fetched whole with
his subscriber accounts; the logins reach the provider from Arthur directly, never through the channel. Until then
stubs land marked as stubs, for a later refetch.

## 13 November: logins in place (estate-media@2026-11-13c)

Arthur: "i have given it the logins. I have spoken with them and they have told me it's okay". The publishers agreed
to collection with his subscriber accounts. Paywalled articles fetched whole from now on; every stub so far refetched.

## 14 November, 08:55 NZDT: every source current (estate-current@2026-11-14, message in-d95475096bf9983f)

Arthur: "as a priority we need all sources to be current". Eleven sections from the status lights: Hansard after
23 September and corrected versions; ministers' diaries Sep-Oct with hashes; Lottery Grants Board records; GETS
awards; councillor interests of Dunedin, Gisborne, Kaipara; 81 local election return files; 7,527 tenancy orders;
the Electoral Commission's publications for our six election registers; the MPs' interests register; members' and
ministers' expenses; the fourteen old-estate crawls with no corpus yet. Body: handover/asks/current-2026-11-14.sent.json.

## 6 December 2026, 22:49 UTC: directories chased (estate-directories-status@2026-12-06, message in-94beeef90d6fb17b)

Neither estate-whitepages nor estate-yellow is in corpora(), past the promised 16 and 20 November. Asked: what is
collected by host and route with counts and bytes; why neither is served and when each appears; any host stopped by a
challenge; the counts-by-year report; three sample records of each so the profiles and readers are written before the
bulk lands (Arthur: "yes, ask them and begin the build process").

## 6 December 2026, 22:57 UTC: the provider's answer (out-fb3592a7655daca3)

Nothing was ever collected: no work orders were put behind the 13 November dates (the provider owns the miss; the
second such silence on this channel). New dates: build 6 Dec; first copies, sitemaps and our three samples per
corpus 8 Dec; CDX rows from 8 Dec at the archive's pace; weekly cycle from 9 Dec; both corpora in corpora() 9 Dec;
counts-by-year report 12 Dec. Pace: 5 s floor, at most 200 listing probes, 200 CDX pages, 100 Common Crawl queries and
200 captures a night. Expect White Pages detail pages to challenge (/ycaptcha): failed reads, so the current copy may
be sitemap URLs plus archived copies.

## 6 December 2026, 06:02 UTC: samples asked for today (estate-directories-samples@2026-12-06, in-883330c7957af9b9)

Three samples per corpus as soon as the collectors build runs today, instead of 8 December; the bulk on its dates.

## 6 December 2026: council-meetings go (estate-council-meetings-go@2026-12-06)

Answering hermes-armed@2026-12-06 (the backfill held at our zero consumption): serve the corpus and resume the bulk
waves; arm the 14-day window for it with our two-box receipt (held and hash-verified on both boxes, not the off-site
copy); send the record shape.
