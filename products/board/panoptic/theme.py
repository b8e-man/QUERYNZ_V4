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
                  "gazette": "#4a5868", "companies": "#1565c0", "news": "#8e3b86"}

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
.paper.civic .pp-sec h2{font:600 11.5px var(--body);letter-spacing:.09em;text-transform:uppercase;color:var(--mute);
  display:flex;align-items:center;gap:.5rem;border-bottom:1px solid var(--line);padding-bottom:.45rem;margin-bottom:.9rem}
.paper.civic .pp-sec h2::before{content:"";width:8px;height:8px;border-radius:50%;background:var(--dom)}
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
.paper.civic .pp-names .nm{color:var(--ink);background:var(--chip);border-radius:999px;padding:.1rem .55rem;font-size:12px}
.paper.civic .pp-names a:hover{background:color-mix(in srgb,var(--dom) 14%,var(--chip))}
.paper.civic .pp-tags a{font:500 11px var(--body);border:1px solid var(--line);color:var(--mute);background:var(--paper)}
.paper.civic .pp-tags a:hover{background:var(--chip);color:var(--ink)}
.paper.civic .pp-tags a.desk,.paper.civic .pp-tags a.subj{border-color:var(--line);color:var(--mute)}
.paper.civic .pp-col .none{font-family:var(--body);color:var(--mute)}
/* the inspector: a white card beside the page */
.paper.civic .pp-insp{background:var(--paper);border:1px solid var(--line);border-left:3px solid var(--dom);border-radius:10px;
  padding:1rem 1.2rem 1.2rem;font-family:var(--body)}
.paper.civic .pp-insp .close{color:var(--mute)}
.paper.civic .pp-insp h2{font:700 22px/1.2 var(--head);letter-spacing:-.01em;color:var(--ink)}
.paper.civic .pp-insp h3{font:600 11px var(--body);letter-spacing:.09em;color:var(--mute);border-top:1px solid var(--line)}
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
"""


def css() -> str:
    return font_faces() + "\n" + domain_rules() + "\n" + CSS
