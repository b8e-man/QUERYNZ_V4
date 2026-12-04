"""The front page: one renderer for the paper tab and Panoptic (docs/research/panoptic-plan-2026-12-04.md, tranche 1).

It draws `domain.Story` rows as a newspaper: a masthead, sections of story cards on a twelve-column grid, a card's
picture, headline, blurb, by-line and tags. It never reads the database and never decides order: the caller hands it
the sections already ordered. Every value it prints is escaped here, so a story's fields are text, never markup.
"""
from __future__ import annotations

import urllib.parse
from typing import Callable

from products.board.panes import esc

CSS = """
.paper{max-width:78rem;margin:0 auto;padding:0 1rem 4rem;font-family:Georgia,'Times New Roman',serif;color:#e8e4da}
.pp-mast{text-align:center;border-bottom:3px double #8a8578;padding:.75rem 0 .4rem;margin-bottom:.6rem}
.pp-mast h1{font-size:46px;letter-spacing:.02em;margin:0;font-weight:700;font-family:Georgia,serif}
.pp-mast .line{display:flex;justify-content:space-between;font-size:12px;color:#aaa497;border-top:1px solid #5d594f;
  margin-top:.4rem;padding-top:.25rem;text-transform:uppercase;letter-spacing:.08em}
.pp-sec{margin:1.6rem 0 .5rem;border-top:2px solid #8a8578;padding-top:.3rem}
.pp-sec h2{font-size:13px;text-transform:uppercase;letter-spacing:.14em;margin:0 0 .6rem;color:#d9c9a3}
.pp-grid{display:grid;grid-template-columns:repeat(12,1fr);gap:1.1rem 1.4rem}
.pp-story{grid-column:span 4;display:block;color:inherit;text-decoration:none}
.pp-story.lead{grid-column:span 8;grid-row:span 2}
.pp-story.wide{grid-column:span 6}
.pp-story .pic{aspect-ratio:16/9;background:#24221e;overflow:hidden;margin-bottom:.45rem;border-radius:2px}
.pp-story .pic img{width:100%;height:100%;object-fit:cover;display:block}
.pp-story .pic.none{display:flex;align-items:center;justify-content:center;background:#2b2823}
.pp-story .pic.none::after{content:attr(data-site);font-size:13px;letter-spacing:.12em;text-transform:uppercase;color:#8a8578}
.pp-story h3{font-size:20px;line-height:1.2;margin:.1rem 0 .3rem;font-weight:700}
.pp-story.lead h3{font-size:34px;line-height:1.12}
.pp-story p{font-size:15px;line-height:1.45;margin:0 0 .3rem;color:#cfcabd}
.pp-story.lead p{font-size:17px}
.pp-story .by{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:#9c968a;font-family:system-ui,sans-serif}
.pp-story a.go{color:inherit;text-decoration:none;display:block}
.pp-story a.go:hover h3{text-decoration:underline}
.pp-tags{margin-top:.35rem;display:flex;flex-wrap:wrap;gap:.3rem;font-family:system-ui,sans-serif}
.pp-tags a{font-size:11px;padding:.1rem .45rem;border:1px solid #5d594f;border-radius:10px;color:#d9c9a3;text-decoration:none}
.pp-tags a:hover{background:#3a362f}
.pp-tags a.desk{border-color:#8a7a52}
.pp-tags a.site{color:#aaa497}
.pp-tags a.subj{border-color:#4f6a8a;color:#b9cde6}
.pp-nav{display:flex;flex-wrap:wrap;justify-content:center;gap:.2rem 1rem;font-family:system-ui,sans-serif;font-size:12px;
  text-transform:uppercase;letter-spacing:.1em;padding:.3rem 0 .5rem;border-bottom:1px solid #5d594f}
.pp-nav a{color:#d9c9a3;text-decoration:none}
.pp-nav a.on{color:#fff;border-bottom:2px solid #d9c9a3}
.pp-nav .n{color:#8a8578;margin-left:.2rem}
.pp-filter{font-family:system-ui,sans-serif;font-size:13px;margin:.8rem 0;color:#cfcabd}
.pp-filter a{color:#d9c9a3}
.pp-names{font-family:system-ui,sans-serif;font-size:12px;color:#cfcabd;margin:.2rem 0}
.pp-names a{color:#e8d9b3}
.pp-story .by a{color:#d9c9a3}
.pp-cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(18rem,1fr));gap:0 2rem}
.pp-col .pp-story{margin-bottom:1.1rem}
.pp-col .none{font-family:system-ui,sans-serif;font-size:13px;color:#9c968a}
.pp-split.open{display:grid;grid-template-columns:minmax(0,1fr) minmax(22rem,36rem);gap:1.5rem;align-items:start}
.pp-insp{position:sticky;top:.5rem;max-height:calc(100vh - 1rem);overflow:auto;border-left:2px solid #8a8578;
  padding:0 .2rem 1rem .9rem;font-family:system-ui,sans-serif}
.pp-insp .close{float:right;font-size:22px;color:#d9c9a3;text-decoration:none;margin-left:.5rem}
.pp-insp .doc{font-size:13px;margin:.3rem 0 .6rem}
.pp-insp .doc a{color:#d9c9a3}
.pp-insp h2{font-size:20px;margin:.2rem 0 .2rem;font-family:Georgia,serif}
.pp-insp h3{font-size:12px;text-transform:uppercase;letter-spacing:.1em;color:#d9c9a3;margin:1rem 0 .3rem;
  border-top:1px solid #5d594f;padding-top:.35rem}
.pp-insp h3 .n{color:#8a8578;margin-left:.3rem}
.pp-insp ul{margin:0;padding-left:1.1rem;font-size:13px;line-height:1.45}
.pp-insp li a{color:#e8d9b3}
.pp-insp .note,.pp-insp .meta{color:#9c968a;font-size:12px}
@media (max-width:900px){.pp-split.open{grid-template-columns:1fr}.pp-insp{position:static;max-height:none;border-left:0}}
@media (max-width:900px){.pp-story,.pp-story.lead,.pp-story.wide{grid-column:span 12}}
"""

#: a tag's key → its CSS class (the paper's colours); a key not named is drawn plain
TAG_CLASS = {"desk": "desk", "site": "site", "publisher": "site", "subject": "subj"}


def mast(title: str, *line: str) -> str:
    """The masthead: the title, then a rule with the line's parts spread across it (text, escaped here)."""
    return (f'<div class="pp-mast"><h1>{esc(title)}</h1><div class="line">'
            + "".join(f"<span>{esc(x)}</span>" for x in line) + "</div></div>")


def name_line(s, href_name: Callable, skip: set = frozenset(), also: Callable = None) -> str:
    """The people and organisations a story names: a link where the name has a ref, plain text where not; a name a
    tag already carries (`skip`, lower case) is left to its tag. `also(Name)` → [(label, href)]: the other places the
    same name is printed (Panoptic: another domain this week), each a small link after the name."""
    out = []
    for n in s.names[:8]:
        if n.text.lower() in skip:
            continue
        to = href_name(n) if n.ref else ""
        one = f'<a href="{esc(to)}">{esc(n.text)}</a>' if to else f'<span class="nm">{esc(n.text)}</span>'
        for label, where in (also(n) if also is not None else []):
            one += f'<a class="also" href="{esc(where)}" title="the same name, not necessarily the same one">also named in {esc(label)}</a>'
        out.append(one)
    sep = '<span class="sep"> · </span>'
    return f'<div class="pp-names">{sep.join(out)}</div>' if out else ""


def card(s, cls: str = "", *, href_tag: Callable, by: str = "", href_name: Callable = None, pic_site: str = "",
         new_tab: bool = True, href_open: Callable = None, also: Callable = None) -> str:
    """One story. `by` is the by-line already made safe (the caller escapes its parts); `href_tag(key, value)` is the
    address a tag filters by; `href_name(Name)` is where a name with a ref opens, None for no names line."""
    pic = ""
    if s.picture:
        pic = (f'<div class="pic" data-site="{esc(pic_site)}"><img src="{esc(s.picture)}" '
               f'alt="" loading="lazy" referrerpolicy="no-referrer"></div>')
    blurb = "<br>".join(esc(x) for x in (s.blurb or "").split("\n"))     # a blurb's two lines, each escaped
    head = f'{pic}<h3>{esc(s.headline)}</h3><p>{blurb}</p>'
    if getattr(s, "inspect", "") and href_open is not None:      # the inspector beside the page, same tab
        head = f'<a class="go" href="{esc(href_open(s.inspect))}">{head}</a>'
    elif s.source:
        target = ' target="_blank" rel="noopener noreferrer"' if new_tab else ""
        head = f'<a class="go" href="{esc(s.source)}"{target}>{head}</a>'
    else:
        head = f'<div class="go">{head}</div>'
    tags = []
    for k, v in s.tags:
        c = TAG_CLASS.get(k, "")
        cattr = f' class="{c}"' if c else ""
        tags.append(f'<a{cattr} href="{esc(href_tag(k, v))}">{esc(v)}</a>')
    names = ""
    if href_name is not None:
        names = name_line(s, href_name, {v.lower() for k, v in s.tags if k == "name"}, also)
    return (f'<article class="pp-story {cls}" data-key="{esc(s.key)}" data-on="{s.on.isoformat()}">{head}'
            f'<div class="by">{by}</div>{names}<div class="pp-tags">{"".join(tags)}</div></article>')


def sections(groups: list) -> str:
    """The page's sections: [(heading, [card html, ...]), ...] in the order given, an empty one left out."""
    return "".join(f'<section class="pp-sec"><h2>{esc(name)}</h2><div class="pp-grid">{"".join(cards)}</div></section>'
                   for name, cards in groups if cards)


def columns(groups: list) -> str:
    """The sections side by side: [(heading, [card html, ...]), ...], one column each in the order given; an empty
    one keeps its column and says so."""
    cols = "".join(f'<section class="pp-sec pp-col"><h2>{esc(name)}</h2>'
                   + ("".join(cards) or '<p class="none">none in this window</p>') + "</section>" for name, cards in groups)
    return f'<div class="pp-cols">{cols}</div>'


def query(base: str, f: dict) -> str:
    """`base` with the filters that have a value as its query string."""
    keep = {k: v for k, v in f.items() if v}
    return base + ("?" + urllib.parse.urlencode(keep) if keep else "")
