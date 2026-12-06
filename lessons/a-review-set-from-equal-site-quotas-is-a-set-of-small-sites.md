A review sample that takes an equal number of articles from every site, in hash order, is a sample of the small sites: take the sites in turn, a big one a little more often.
area: review, news gold, sampling, registers/news/gold/production.py
paid-for-by: 2026-12-07, news-gold-8 (the live reader's sample), Arthur: "give me new samples"

The first build of news-gold-8 pooled forty articles from each of about sixty
sites and let the one-question-an-article quota take them in hash order. The
110 questions came from party sites, trade magazines and press releases;
nzherald gave none, the Otago Daily Times one, RNZ two, though each had
thirty usable articles in the pool. The pool now orders each site's articles
by its own rank divided by the log of what the site published in the window
(production.spread_key), so the quota meets every site's first article
before any site's second, and a national outlet comes round about three times
as often as a site of thirty. Also: the read login sees the news read only
through pub.news_read, pub.news_read_items and pub.news_read_text, not
news_private; build a sample from those views and the reader store by key.
