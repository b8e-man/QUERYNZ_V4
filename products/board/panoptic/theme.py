"""Panoptic's look: the Civic palette and Source Serif 4 (Arthur, 5 December 2026: "lets go civic and source serif",
from docs/research/panoptic-design-2026-12-05.html).

One stylesheet laid over the front page's shared one (page.CSS, which the paper tab also draws with), scoped to
`.paper.civic`, so the paper tab keeps its own look. Colours are tokens; each domain has its own colour (`--dom`), set by
the page's `data-domain` and by each tile's `data-d`, used only for a dot, a section rule and the lead's top edge.
Headlines are Source Serif 4, text Inter, dates and citations IBM Plex Mono, all three served by the board itself
(assets.FILES; static/README.md), so the page asks nothing of any other address.
"""
from __future__ import annotations

#: each domain's colour (Civic): a dot, a rule, the lead's edge; never a whole surface
DOMAIN_COLOURS = {"courts": "#6246a8", "hansard": "#1d7a52", "councils": "#b4570b", "diaries": "#b3261e",
                  "gazette": "#4a5868", "companies": "#1565c0", "linz": "#6b7a1f", "gets": "#0b7285", "news": "#8e3b86"}

FONTS = (("Source Serif 4", "source-serif-4-latin-wght-normal.woff2", "source-serif-4-latin-ext-wght-normal.woff2", "200 900"),
         ("Inter", "inter-latin-wght-normal.woff2", "inter-latin-ext-wght-normal.woff2", "100 900"),
         ("IBM Plex Mono", "ibm-plex-mono-latin-400-normal.woff2", "ibm-plex-mono-latin-ext-400-normal.woff2", "400"))
LATIN = ("U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,"
         "U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD")
LATIN_EXT = ("U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,U+1E00-1E9F,"
             "U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF")


def font_faces() -> str:
    from products.board import assets
    out = []
    for family, latin, ext, weight in FONTS:
        for name, rng in ((latin, LATIN), (ext, LATIN_EXT)):
            out.append(f"@font-face{{font-family:'{family}';font-style:normal;font-display:swap;font-weight:{weight};"
                       f"src:url({assets.url(name)}) format('woff2');unicode-range:{rng}}}")
    return "\n".join(out)


def domain_rules() -> str:
    return "\n".join(f'.paper.civic[data-domain="{k}"],.paper.civic [data-d="{k}"]{{--dom:{c}}}'
                     for k, c in DOMAIN_COLOURS.items())


CSS = """
body:has(.paper.civic) main{background:#eef1f4;color-scheme:light}
.paper.civic{--bg:#eef1f4;--paper:#fff;--ink:#15202b;--mute:#5b6876;--line:#d8dee5;--accent:#0f6e6e;--chip:#e6ecf1;
  --dom:#0f6e6e;--head:'Source Serif 4',Georgia,serif;--body:Inter,system-ui,sans-serif;--data:'IBM Plex Mono',ui-monospace,monospace;
  color:var(--ink);font-family:var(--body);background:var(--bg);color-scheme:light;max-width:80rem;padding:0 1.25rem 4rem}
.paper.civic a{color:var(--accent)}
/* masthead: a left-set title on a thin rule, the line in the data face */
.paper.civic .pp-mast{text-align:left;border-bottom:1px solid var(--line);padding:1.1rem 0 .6rem;margin-bottom:.8rem}
.paper.civic .pp-mast h1{font:700 34px/1.1 var(--head);letter-spacing:-.015em;color:var(--ink)}
.paper.civic .pp-mast .line{border-top:0;margin-top:.35rem;padding-top:0;font:12px var(--data);text-transform:none;
  letter-spacing:0;color:var(--mute);justify-content:flex-start;gap:1.5rem}
/* the domain row: a slim bar of named dots on a page, cards on the index */
.paper.civic .po-row{display:flex;flex-wrap:wrap;gap:.25rem;margin:.9rem 0 .4rem;font-family:var(--body)}
.paper.civic .po-row a{display:flex;align-items:center;gap:.45rem;border:0;border-radius:6px;padding:.35rem .7rem;
  background:transparent;color:var(--mute);font-size:13px}
.paper.civic .po-row a::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--dom);flex:none}
.paper.civic .po-row a:hover{background:var(--chip);color:var(--ink)}
.paper.civic .po-row a.on{background:var(--chip);color:var(--ink);font-weight:600}
.paper.civic .po-row .t{font-size:13px;font-weight:inherit;letter-spacing:0}
.paper.civic .po-row .n{font:11px var(--data);color:var(--mute);margin:0}
/* the nav row across the page in the slim style it always had: the Feeds drop-down and Watchlist, Feed and Dossier
   each take a quarter (Arthur, 8 December 2026: "it has shrunk horizontally. make it full width again") */
.paper.civic .po-row:not(.big){flex-wrap:nowrap;width:100%}
.paper.civic .po-row:not(.big)>a,.paper.civic .po-row:not(.big)>.po-feeds{flex:1 1 0;min-width:0}
.paper.civic .po-row:not(.big)>a,.paper.civic .po-feeds summary{justify-content:center}
.paper.civic .po-feeds .po-menu{width:100%;box-sizing:border-box}
.paper.civic .pp-notfeed{font:600 13px var(--body);color:var(--ink);background:var(--chip);border-left:3px solid var(--dom);
  border-radius:4px;padding:.45rem .7rem;margin:.6rem 0 .8rem}
.paper.civic .po-feeds summary{display:flex;align-items:center;gap:.45rem;border:0;border-radius:6px;padding:.35rem .7rem;
  background:transparent;color:var(--mute);font-size:13px}
.paper.civic .po-feeds summary:hover,.paper.civic .po-feeds[open] summary{background:var(--chip);color:var(--ink)}
.paper.civic .po-feeds.on summary{background:var(--chip);color:var(--ink);font-weight:600}
.paper.civic .po-feeds .po-menu{background:var(--paper);border:1px solid var(--line);border-radius:8px;
  box-shadow:0 6px 18px rgba(21,32,43,.16);padding:.35rem}
.paper.civic .po-feeds .po-menu a{justify-content:flex-start}
.paper.civic .po-feeds summary .t{white-space:nowrap}
.paper.civic .po-feeds .po-menu{min-width:max-content}
.paper.civic .po-row.big{display:grid;grid-template-columns:repeat(auto-fill,minmax(15rem,1fr));gap:1rem;margin-top:1.2rem}
.paper.civic .po-row.big a{display:block;background:var(--paper);border:1px solid var(--line);border-top:3px solid var(--dom);
  border-radius:10px;padding:1rem 1.1rem;color:var(--ink)}
.paper.civic .po-row.big a::before{display:none}
.paper.civic .po-row.big a:hover{border-color:var(--dom)}
.paper.civic .po-row.big .t{font:600 22px/1.2 var(--head);letter-spacing:-.01em}
.paper.civic .po-row.big .n{font-size:12px;margin-top:.35rem}
/* tabs and the filter bar */
.paper.civic .pp-tabs{border-bottom:1px solid var(--line);font-family:var(--body);gap:.1rem;margin:.2rem 0 .8rem}
.paper.civic .pp-tabs a{color:var(--mute);padding:.45rem .85rem;border:0;border-bottom:2px solid transparent;margin-bottom:-1px}
.paper.civic .pp-tabs a:hover{color:var(--ink)}
.paper.civic .pp-tabs a.on{color:var(--ink);background:transparent;border-bottom-color:var(--dom);font-weight:600}
.paper.civic .po-bar{font-family:var(--body);color:var(--mute);border-bottom:1px solid var(--line);gap:.5rem .8rem;padding:.5rem 0 .9rem}
.paper.civic .po-bar input,.paper.civic .po-bar select{font:13px var(--body);background:var(--paper);color:var(--ink);
  border:1px solid var(--line);border-radius:6px;padding:.32rem .5rem}
.paper.civic .po-bar input:focus,.paper.civic .po-bar select:focus{outline:2px solid color-mix(in srgb,var(--dom) 45%,transparent);border-color:var(--dom)}
.paper.civic .po-bar button{font:500 13px var(--body);background:var(--ink);color:#fff;border:0;border-radius:6px;padding:.4rem .9rem;cursor:pointer}
.paper.civic .po-bar a{color:var(--accent)}
.paper.civic .pp-filter{font-family:var(--body);color:var(--mute)}
.paper.civic .po-why{font-family:var(--body);color:#b3261e}
.paper.civic .po-limits{font-family:var(--body);color:var(--mute);border-top:1px solid var(--line)}
/* sections and stories */
.paper.civic .pp-sec{border-top:0;margin:2rem 0 .6rem;padding-top:0}
.paper.civic .pp-sec h2{font:600 21px/1.2 var(--head);letter-spacing:-.01em;text-transform:none;color:var(--ink);
  display:flex;align-items:baseline;gap:.6rem;border-bottom:1px solid var(--line);padding-bottom:.5rem;margin:0 0 1rem}
.paper.civic .pp-sec h2::before{content:"";width:9px;height:9px;border-radius:50%;background:var(--dom);align-self:center}
.paper.civic .pp-sec h2 .n,.paper.civic .pp-dom h2 .n{font:400 13px var(--body);color:var(--mute);letter-spacing:0}
/* the lead and, beside it, the page's sections */
.paper.civic .pp-top{display:grid;grid-template-columns:minmax(0,2fr) minmax(14rem,1fr);gap:1.5rem;margin:1.4rem 0 .4rem;align-items:start}
.paper.civic .pp-top .pp-grid{display:block}
.paper.civic .pp-contents h2{font:600 15px var(--head);margin:.2rem 0 .5rem;color:var(--ink)}
.paper.civic .pp-contents ul{list-style:none;margin:0;padding:0;border-top:1px solid var(--line)}
.paper.civic .pp-contents li{display:flex;justify-content:space-between;gap:1rem;padding:.45rem 0;border-bottom:1px solid var(--line);font-size:14px}
.paper.civic .pp-contents a{color:var(--ink);text-decoration:none}
.paper.civic .pp-contents a:hover{color:var(--accent)}
.paper.civic .pp-contents .n{color:var(--mute);font-variant-numeric:tabular-nums}
/* featured stories, then one line each */
.paper.civic .pp-grid.feat .pp-story{grid-column:span 4}
.paper.civic .pp-lines{list-style:none;margin:1rem 0 0;padding:0;border-top:1px solid var(--line)}
.paper.civic .pp-line{display:grid;grid-template-columns:4.2rem minmax(0,1fr);gap:.9rem;align-items:baseline;
  padding:.5rem .2rem;border-bottom:1px solid var(--line);font-size:14.5px}
.paper.civic .pp-line time{font:12px var(--data);color:var(--mute);font-variant-numeric:tabular-nums}
.paper.civic .pp-line .h{color:var(--ink);text-decoration:none;font-weight:500;line-height:1.35}
.paper.civic .pp-line a.h:hover{color:var(--accent)}
.paper.civic .pp-line .src{font-size:12px;color:var(--mute);text-decoration:none;white-space:nowrap;max-width:16rem;overflow:hidden;text-overflow:ellipsis}
.paper.civic .pp-line .src:hover{color:var(--accent)}
.paper.civic .pp-line .hb{display:flex;flex-direction:column;gap:.15rem;min-width:0}
.paper.civic .pp-line .org{font-size:12px;color:var(--mute);text-decoration:none}
.paper.civic .pp-line a.org:hover{color:var(--accent);text-decoration:underline}
.paper.civic .pp-line.grp{display:block;padding:0}
.paper.civic .pp-line.grp summary{display:grid;grid-template-columns:4.2rem minmax(0,1fr) auto;gap:.9rem;align-items:baseline;
  padding:.5rem .2rem;cursor:pointer;list-style:none}
.paper.civic .pp-line.grp summary::-webkit-details-marker{display:none}
.paper.civic .pp-line.grp summary .h{font-weight:600}
.paper.civic .pp-line.grp summary .n{font-size:12px;color:var(--dom);font-weight:600;white-space:nowrap}
.paper.civic .pp-line.grp summary .n::after{content:" ▸";color:var(--mute)}
.paper.civic .pp-line.grp details[open] summary .n::after{content:" ▾"}
.paper.civic .pp-line.grp .pp-lines{margin:0 0 .4rem 5.1rem;border-top:0}
.paper.civic .pp-line.grp .pp-line{border-bottom:0;padding:.25rem 0;font-size:13.5px}
/* the index: every domain's lead and its next stories */
.paper.civic .pp-index{columns:26rem;column-gap:2.4rem;margin-top:1.4rem}
.paper.civic .pp-index .pp-dom{break-inside:avoid;margin:0 0 2.2rem}
.paper.civic .pp-dom{border-left:3px solid var(--dom);padding:0 0 0 1.1rem}
.paper.civic .pp-dom h2{display:flex;align-items:baseline;gap:.6rem;margin:0 0 .6rem;font:600 15px var(--body)}
.paper.civic .pp-dom h2 a{color:var(--dom);text-decoration:none}
.paper.civic .pp-dom .thin{font-size:13px;color:var(--mute);margin:-.2rem 0 .6rem}
.paper.civic .pp-dom a.lead{display:block;text-decoration:none;color:var(--ink)}
.paper.civic .pp-dom a.lead h3{font:600 24px/1.2 var(--head);letter-spacing:-.012em;margin:0 0 .35rem}
.paper.civic .pp-dom a.lead h3,.paper.civic .pp-dom a.lead p{display:-webkit-box;-webkit-box-orient:vertical;overflow:hidden}
.paper.civic .pp-dom a.lead h3{-webkit-line-clamp:3}
.paper.civic .pp-dom a.lead p{-webkit-line-clamp:2}
.paper.civic .pp-dom .pp-line .h{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:2;overflow:hidden}
.paper.civic .pp-dom a.lead:hover h3{color:var(--accent)}
.paper.civic .pp-dom a.lead p{margin:0 0 .3rem;color:var(--mute);font-size:14.5px;line-height:1.5}
.paper.civic .pp-dom .by{font:11.5px var(--data);color:var(--mute);display:flex;gap:.8rem}
.paper.civic .pp-dom .pp-lines{margin-top:.8rem}
.paper.civic .pp-dom .pp-line{grid-template-columns:3.6rem minmax(0,1fr)}
.paper.civic .pp-dom .pp-line .src{display:none}
.paper.civic .pp-dom a.all{display:inline-block;margin-top:.7rem;font-size:13px;font-weight:600;color:var(--dom);text-decoration:none}
.paper.civic .pp-dom a.all:hover{text-decoration:underline}
/* Ask on demand: the chat pane hidden until asked for */
body:has(.paper.civic):not(.ask-open){padding-right:0}
body:has(.paper.civic):not(.ask-open) aside.chat{display:none}
.paper.civic .pp-ask{position:fixed;right:1.2rem;bottom:1.2rem;z-index:5;font:600 13.5px var(--body);color:#fff;background:var(--ink);
  border:0;border-radius:999px;padding:.65rem 1.1rem;cursor:pointer;box-shadow:0 2px 8px rgba(21,32,43,.25)}
body.ask-open .paper.civic .pp-ask{right:27.2rem}
.paper.civic :focus-visible{outline:2px solid var(--accent);outline-offset:2px}
/* the inspector: a panel over the page's right edge, so the stories keep their place */
.paper.civic .pp-split.open{display:block}
.paper.civic .pp-insp{position:fixed;top:2.4rem;right:0;bottom:0;width:min(38rem,94vw);max-height:none;z-index:6;
  border-radius:12px 0 0 0;border-right:0;border-bottom:0;box-shadow:-10px 0 30px rgba(21,32,43,.16);padding:1.2rem 1.5rem 2rem;
  animation:pp-in .18s ease-out}
@keyframes pp-in{from{transform:translateX(24px);opacity:.4}to{transform:none;opacity:1}}
@media (prefers-reduced-motion:reduce){.paper.civic .pp-insp{animation:none}}
.paper.civic .pp-insp .close{font-size:26px;line-height:1;text-decoration:none}
.paper.civic .pp-insp button.cite{font:500 12.5px var(--body);color:var(--ink);background:var(--chip);border:1px solid var(--line);
  border-radius:6px;padding:.3rem .7rem;cursor:pointer;margin:0 0 .4rem}
.paper.civic .pp-insp button.cite:hover{border-color:var(--accent)}
/* a watchlist's related subjects: the inspector's pane, a tick per subject, Select all over them */
.paper.civic .wl-relbtn{font-weight:600}
.paper.civic .wl-rel .wl-all{display:block;font:600 13px var(--body);margin:.8rem 0 .3rem;padding-bottom:.35rem;
  border-bottom:1px solid var(--line)}
.paper.civic .wl-rel .wl-ticks{list-style:none;padding:0;margin:0 0 1rem}
.paper.civic .wl-rel .wl-ticks li{padding:.22rem 0;font-size:14px}
.paper.civic .wl-rel .wl-ticks li{display:flex;align-items:baseline;gap:.4rem}
.paper.civic .wl-rel .wl-ticks .n{color:var(--accent);font:11.5px var(--data);margin-left:.1rem;white-space:nowrap}
.paper.civic .wl-rel .wl-ticks a.n:hover{text-decoration:underline}
.paper.civic .pp-line.on .h{font-weight:700}
.paper.civic .wl-rel input[type=checkbox]{accent-color:var(--accent);margin-right:.35rem}
.paper.civic .wl-rel button[type=submit]{font:600 13px var(--body);color:var(--paper);background:var(--accent);border:0;
  border-radius:6px;padding:.45rem .9rem;cursor:pointer;position:sticky;bottom:0}
/* the watchlist: a small Watch control after a line, opening to a tick per watchlist; Watching is filled */
.paper.civic details.watch{display:inline-block;position:relative;margin:0 0 0 .45rem;vertical-align:1px}
.paper.civic details.watch summary{list-style:none;font:600 11px var(--body);color:var(--accent);border:1px solid var(--line);
  border-radius:999px;padding:.05rem .5rem;cursor:pointer;white-space:nowrap}
.paper.civic details.watch summary::-webkit-details-marker{display:none}
.paper.civic details.watch summary:hover,.paper.civic details.watch[open] summary{border-color:var(--accent)}
.paper.civic details.watch summary.on{background:var(--accent);border-color:var(--accent);color:var(--paper)}
.paper.civic details.watch form{position:absolute;z-index:5;left:0;top:calc(100% + 4px);min-width:15rem;display:grid;gap:.35rem;
  background:var(--paper);border:1px solid var(--line);border-radius:8px;padding:.6rem .7rem;box-shadow:0 6px 20px rgba(0,0,0,.12);
  font:13px var(--body);color:var(--ink)}
.paper.civic details.watch label{display:flex;gap:.4rem;align-items:center}
.paper.civic details.watch label.new{display:grid;gap:.2rem;font-size:12px;color:var(--mute)}
.paper.civic details.watch input[type=text]{font:13px var(--body);background:var(--paper);color:var(--ink);padding:.25rem .4rem;border:1px solid var(--line);border-radius:5px}
.paper.civic details.watch button{justify-self:start;font:600 12px var(--body);color:var(--paper);background:var(--accent);
  border:0;border-radius:5px;padding:.3rem .8rem;cursor:pointer}
.paper.civic .wl-tools{display:flex;flex-wrap:wrap;gap:.6rem 1.2rem;align-items:center;margin:0 0 1rem;font:13px var(--body)}
.paper.civic .wl-tools form,.paper.civic form.wl-create,.paper.civic form.wl-find,.paper.civic .found form{display:flex;gap:.4rem}
.paper.civic .wl-tools input,.paper.civic form.wl-create input,.paper.civic form.wl-find input{font:13px var(--body);background:var(--paper);color:var(--ink);padding:.25rem .4rem;border:1px solid var(--line);border-radius:5px}
.paper.civic .wl-tools button,.paper.civic form.wl-create button,.paper.civic form.wl-find button,.paper.civic .found button{font:500 12.5px var(--body);color:var(--ink);background:var(--chip);border:1px solid var(--line);border-radius:6px;
.paper.civic form.wl-create,.paper.civic form.wl-find{margin:0 0 1rem}.paper.civic form.wl-find input{min-width:22rem}
  padding:.25rem .7rem;cursor:pointer}
.paper.civic .watchlist details.watch form{left:auto;right:0}
.paper.civic .watchlist .feedlink{font:13px var(--body);align-self:center}
.paper.civic .feed-bar{flex-wrap:wrap}
.paper.civic .feed-bar fieldset.types{border:0;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:.3rem .8rem;align-items:center;
  flex-basis:100%}
.paper.civic .feed-bar fieldset.types legend{float:left;margin-right:.4rem;font-size:12px;color:var(--mute)}
.paper.civic .feed-bar label.tick{display:inline-flex;gap:.3rem;align-items:center;flex-direction:row;font-size:13px}
.paper.civic .watchlist .pp-line{grid-template-columns:5.6rem minmax(0,1fr) auto}
.paper.civic .po-row a.own::before{background:var(--accent);border-radius:2px}
.paper.civic .po-row a.own[data-d="watchlist"]{margin-left:auto}
/* where the keys are */
.paper.civic a.kb{outline:2px solid var(--dom);outline-offset:4px;border-radius:3px}
.paper.civic .pp-line:has(a.kb),.paper.civic .pp-story:has(a.kb){background:color-mix(in srgb,var(--dom) 6%,transparent)}
/* new since this browser last looked */
.paper.civic .is-new > time::after,.paper.civic .pp-story.is-new .by::before{content:"new";font:600 10.5px var(--body);
  color:#fff;background:var(--dom);border-radius:4px;padding:.05rem .3rem;margin-left:.35rem;vertical-align:1px}
.paper.civic .pp-story.is-new .by::before{margin:0 .45rem 0 0}
/* the tools line, and the compact view the page always is (the class "dense") */
.paper.civic .pp-tools{display:flex;flex-wrap:wrap;align-items:center;gap:.6rem 1.2rem;margin:.6rem 0 0;font-size:12.5px;color:var(--mute)}
.paper.civic kbd{font:11px var(--data);background:var(--paper);border:1px solid var(--line);border-bottom-width:2px;border-radius:4px;padding:0 .3rem}
.paper.civic.dense .pp-story p,.paper.civic.dense .pp-names,.paper.civic.dense .pp-tags,.paper.civic.dense .pp-story .pic{display:none}
.paper.civic.dense .pp-story h3{font-size:16px;margin-bottom:.15rem}
.paper.civic.dense .pp-story.lead{padding:.8rem 1rem}
.paper.civic.dense .pp-story.lead h3{font-size:22px}
.paper.civic.dense .pp-sec{margin-top:1.3rem}
.paper.civic.dense .pp-line,.paper.civic.dense .pp-line.grp summary{padding:.3rem .2rem;font-size:13.5px}
@media (hover:none){.paper.civic .pp-tools .keys{display:none}}
@media (max-width:900px){.paper.civic .pp-top{grid-template-columns:1fr}.paper.civic .pp-grid.feat .pp-story{grid-column:span 12}
  .paper.civic .pp-line{grid-template-columns:3.6rem minmax(0,1fr)}.paper.civic .pp-line .src{display:none}}
.paper.civic .pp-grid{gap:1rem 1.5rem}
.paper.civic .pp-story{font-family:var(--body)}
.paper.civic .pp-story h3{font:600 19px/1.28 var(--head);letter-spacing:-.005em;color:var(--ink);margin:0 0 .3rem}
.paper.civic .pp-story p{font-size:14px;line-height:1.5;color:var(--mute)}
.paper.civic .pp-story.lead{background:var(--paper);border:1px solid var(--line);border-top:3px solid var(--dom);border-radius:10px;padding:1.2rem 1.4rem}
.paper.civic .pp-story.lead h3{font:700 32px/1.15 var(--head);letter-spacing:-.015em}
.paper.civic .pp-story.lead p{font-size:16px}
.paper.civic .pp-split.open .pp-story.lead,.paper.civic .pp-split.open .pp-story.wide{grid-column:span 12}
.paper.civic .pp-split.open .pp-story.lead h3{font-size:26px}
.paper.civic .pp-story a.go:hover h3{text-decoration:none;color:var(--accent)}
.paper.civic .pp-story .by{font:11.5px var(--data);text-transform:none;letter-spacing:0;color:var(--mute)}
.paper.civic .pp-story .by a{color:var(--accent);text-decoration:none;border-bottom:1px solid color-mix(in srgb,var(--accent) 35%,transparent)}
.paper.civic .pp-story .pic{background:var(--chip);border-radius:6px}
.paper.civic .pp-story .pic.none{background:var(--chip)}
.paper.civic .pp-names{font-family:var(--body);color:var(--mute);margin:.35rem 0 0;display:flex;flex-wrap:wrap;gap:.3rem}
.paper.civic .pp-names a{color:var(--ink);background:var(--chip);border-radius:999px;padding:.1rem .55rem;text-decoration:none;font-size:12px}
.paper.civic .pp-names .sep{display:none}
.paper.civic .pp-names a.also{background:transparent;color:var(--accent);font-size:11.5px;padding:.1rem .2rem;margin-left:-.1rem;
  border-radius:0;text-decoration:underline;text-decoration-color:color-mix(in srgb,var(--accent) 40%,transparent)}
.paper.civic .pp-names .nm{color:var(--ink);background:var(--chip);border-radius:999px;padding:.1rem .55rem;font-size:12px}
.paper.civic .pp-names a:hover{background:color-mix(in srgb,var(--dom) 14%,var(--chip))}
.paper.civic .pp-tags a{font:500 11px var(--body);border:1px solid var(--line);color:var(--mute);background:var(--paper)}
.paper.civic .pp-tags a:hover{background:var(--chip);color:var(--ink)}
.paper.civic .pp-tags a.desk,.paper.civic .pp-tags a.subj{border-color:var(--line);color:var(--mute)}
.paper.civic .pp-col .none{font-family:var(--body);color:var(--mute)}
.paper.civic .pp-cols{gap:0 2.4rem}
.paper.civic .pp-cols .pp-grid.feat .pp-story{grid-column:span 12}
.paper.civic .pp-cols .none{font-size:13px;color:var(--mute)}
/* the inspector: a white card beside the page */
.paper.civic .pp-insp{background:var(--paper);border:1px solid var(--line);border-left:3px solid var(--dom);border-radius:10px;
  padding:1rem 1.2rem 1.2rem;font-family:var(--body)}
.paper.civic .pp-insp .close{color:var(--mute)}
.paper.civic .pp-insp h2{font:700 22px/1.2 var(--head);letter-spacing:-.01em;color:var(--ink)}
.paper.civic .pp-insp h3{font:600 15px/1.3 var(--head);letter-spacing:0;text-transform:none;color:var(--ink);
  border-top:1px solid var(--line);padding-top:.7rem;margin:1.1rem 0 .4rem}
.paper.civic .pp-insp h3 .n{color:var(--mute)}
.paper.civic .pp-insp ul{color:var(--ink)}
.paper.civic .pp-insp li a,.paper.civic .pp-insp .doc a{color:var(--accent)}
.paper.civic .pp-insp .note,.paper.civic .pp-insp .meta{color:var(--mute);font-family:var(--data);font-size:11.5px;font-style:normal}
/* the diaries' grid */
.paper.civic .dg{font:12px var(--data)}
.paper.civic .dg th,.paper.civic .dg td{border-color:var(--line);color:var(--ink)}
.paper.civic .dg th.dg-who{font-family:var(--body);background:var(--paper);position:sticky;left:0}
.paper.civic .dg-none{background:repeating-linear-gradient(135deg,var(--bg) 0 4px,var(--chip) 4px 8px);color:var(--mute)}
.paper.civic .dg-l0{background:var(--paper)}
.paper.civic .dg-l1{background:color-mix(in srgb,var(--dom) 14%,#fff)}
.paper.civic .dg-l2{background:color-mix(in srgb,var(--dom) 32%,#fff)}
.paper.civic .dg-l3{background:color-mix(in srgb,var(--dom) 58%,#fff);color:#fff}
.paper.civic .dg-l4{background:var(--dom);color:#fff}
.paper.civic .dg td a{color:var(--ink)}
.paper.civic .dg-l3 a,.paper.civic .dg-l4 a{color:#fff}
/* the full dossier page: the dossier in a card, as the report's (Arthur, 9 December 2026: "give it the same padding as
   the report") */
.paper.civic .pp-dossier{background:var(--paper);border:1px solid var(--line);border-radius:10px;padding:1rem 1.2rem;
  box-sizing:border-box;width:100%}
/* a dossier in a layered side pane over the page (panoptic.js) */
.paper.civic .po-layer{position:fixed;top:0;bottom:0;right:0;width:min(46rem,94vw);overflow:auto;box-sizing:border-box;
  background:var(--paper);color:var(--ink);border-left:1px solid var(--line);box-shadow:-8px 0 22px rgba(21,32,43,.2);
  padding:.6rem 1.3rem 2rem;transition:right .15s ease}
.paper.civic .po-layer-under{filter:brightness(.97)}
.paper.civic .po-layer-bar{display:flex;align-items:center;justify-content:space-between;position:sticky;top:-.6rem;
  background:var(--paper);padding:.5rem 0;margin:-.6rem 0 .4rem;border-bottom:1px solid var(--line);z-index:1}
.paper.civic .po-layer-full{font-size:12.5px;color:var(--accent,#0f6e6e)}
.paper.civic .po-layer-close{font-size:24px;line-height:1;background:none;border:0;cursor:pointer;color:var(--ink);padding:0 .3rem}
.paper.civic .po-layer .pp-dossier{border:0;border-radius:0;padding:0;min-width:0;background:none}
.paper.civic .po-layer .pp-dossier .pane.dossier{max-width:none}
/* the dossier inside Panoptic: the board's pane, flowed as a page in the paper's colours */
.paper.civic .pp-dossier .pane.dossier{flex:none;width:auto;max-width:60rem;max-height:none;overflow:visible;
  background:var(--paper);color:var(--ink);border:0;padding:.4rem 0 2rem;font:14px/1.5 var(--body)}
.paper.civic .pp-dossier h2{font:600 28px/1.2 var(--head);color:var(--ink);margin:.2rem 0 .6rem}
.paper.civic .pp-dossier h3{font:600 13px var(--body);color:var(--ink);border-bottom:1px solid var(--line);
  padding-bottom:.2rem;margin:1.4rem 0 .5rem}
.paper.civic .pp-dossier h4{font:600 14px var(--body);color:var(--ink);margin:1rem 0 .3rem}
.paper.civic .pp-dossier a{color:var(--ink);text-decoration-color:var(--line)}
.paper.civic .pp-dossier a:hover{text-decoration-color:var(--ink)}
.paper.civic .pp-dossier .reg,.paper.civic .pp-dossier .meta,.paper.civic .pp-dossier .note,
.paper.civic .pp-dossier .small,.paper.civic .pp-dossier .cite{color:var(--mute)}
.paper.civic:has(.dz-find){width:100%;box-sizing:border-box}
.paper.civic .dz-find input[type=search]{min-width:22rem}
.paper.civic .dz-found{max-width:48rem;margin:.6rem 0 1rem;padding:0;list-style:none}
.paper.civic .dz-found li{padding:.4rem 0;border-bottom:1px solid var(--line);font-size:15px}
.paper.civic .dz-found a{color:var(--ink);font-weight:500}
.paper.civic .dz-head{font-size:13px;font-weight:600;color:var(--mute);margin:1rem 0 .2rem}
.paper.civic .dz-gone{margin:.4rem 0 0;font-size:12.5px}
.paper.civic .dz-removed .dz-found{opacity:.72}
.paper.civic .dz-more{font-size:13px;color:var(--mute);margin:.2rem 0 .8rem}
.paper.civic .dz-what{color:var(--mute);font-size:12px;margin-left:.4rem}
.paper.civic .dz-tones{margin:.6rem 0 1rem}
.paper.civic .pp-feed-tones{margin:.4rem 0 1rem}
.paper.civic .pp-feed-tones h3{font:600 13px var(--body);margin:.2rem 0}
"""


def css() -> str:
    from products.board.panoptic import tones
    return font_faces() + "\n" + domain_rules() + "\n" + CSS + tones.CSS
