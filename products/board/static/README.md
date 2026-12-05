# The board's own files under /static/ (ruling 100)

Served by the board itself (`assets.py`, `GET /static/<name>`), from the
fixed list in `assets.FILES` and nothing else, with a long cache header;
each address carries the file's hash. The page asks nothing of any other
address (hard limit 13; hard limit 10's spirit), and every page's content
security policy says so (`server.POLICY`).

## Vendored, at pinned versions (all three MIT)

The same versions the old estate's graph page locked
(`/home/user/qnz3-ref/gui/package-lock.json`). Each file was taken from its
package's npm registry tarball, read from this box's npm cache, where a
tarball is stored under its own sha512; that sha512 was checked against the
registry's integrity value in the old lock file before the tarball was
opened (26 October 2026, session board-7). The sessions' command list
refuses `curl`, so the jsdelivr address below was not fetched; it names the
same file of the same published package.

| File | Package | Version | From the tarball | Tarball (registry) | Tarball sha512 (registry integrity) | File sha256 | Licence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `cytoscape.min.js` | cytoscape | 3.34.0 | `package/dist/cytoscape.min.js` | https://registry.npmjs.org/cytoscape/-/cytoscape-3.34.0.tgz | `sha512-62rNSrioXw93uliKFBwjukeQyeWwH2PqDrTac31r2P6464u3AUvTk0xS4LVvT251g7IgkFunrI48ZEZGjywSOg==` | `9c2a3bf2592e0b14a1f7bec07c03a54f16dedf32af9cd0af155c716aa6c87bc3` | `LICENSE.cytoscape` (MIT) |
| `cytoscape-cola.js` | cytoscape-cola | 2.5.1 | `package/cytoscape-cola.js` | https://registry.npmjs.org/cytoscape-cola/-/cytoscape-cola-2.5.1.tgz | `sha512-4/2S9bW1LvdsEPmxXN1OEAPFPbk7DvCx2c9d+TblkQAAvptGaSgtPWCByTEGgT8UxCxcVqes2aFPO5pzwo7R2w==` | `bb820d9f649827582d005682e26a0cea915539a0dbda32a17964ad2210bbcd08` | `LICENSE.cytoscape-cola` (MIT) |
| `cola.min.js` | webcola | 3.4.0 | `package/WebCola/cola.min.js` | https://registry.npmjs.org/webcola/-/webcola-3.4.0.tgz | `sha512-4BiLXjXw3SJHo3Xd+rF+7fyClT6n7I+AR6TkBqyQ4kTsePSAMDLRCXY1f3B/kXJeP9tYn4G1TblxTO+jAt0gaw==` | `b45eba3fb02d22d9ea9a2bcad07ddbec8296f807f05e96f8c9d4abbc497f65c7` | `LICENSE.webcola` (MIT) |

The same files on jsdelivr: https://cdn.jsdelivr.net/npm/cytoscape@3.34.0/dist/cytoscape.min.js,
https://cdn.jsdelivr.net/npm/cytoscape-cola@2.5.1/cytoscape-cola.js,
https://cdn.jsdelivr.net/npm/webcola@3.4.0/WebCola/cola.min.js.

Each licence file is the package's own `LICENSE`, beside the file it covers.
`tests/test_canvas.py` holds every sha256 above against the file.

## The board's own

- `webcola-name.js`: WebCola names itself `cola`; cytoscape-cola looks for `webcola`.
- `graph.js`: the canvas (ruling 100) of the graph beside the search tab's results (rulings 108, 111; the graph tab left the bar).
- `panoptic-graph.js`: Panoptic's graph in the dossier (connections and beneficial ownership), drawn in plain SVG from `/panoptic/graph.json`; it keeps the edge categories ticked in this browser and sends nothing else.
- `table.js`: a register table's row height (one line clipped, three lines or whole values wrapped) and column widths, kept for the browser session (ruling 117 (3)); it sends nothing.

To change a version: replace the file and its licence, update this table
and the test's sha256 in the same commit.

## Panoptic's type (Arthur, 5 December 2026: "lets go civic and source serif")

Three typefaces under the SIL Open Font License 1.1, from the Fontsource
packages on npm, each tarball fetched with `npm pack` and its sha512 checked
against the registry's integrity value before it was opened (5 December
2026, the integrator session). The latin and latin-ext files of each are
kept: latin-ext carries the macrons (ā ē ī ō ū) Māori names need.
`products/board/panoptic/theme.py` declares them with the packages' own
unicode ranges.

| File | Package | Version | Tarball sha512 (registry integrity) | File sha256 | Licence |
| --- | --- | --- | --- | --- | --- |
| `source-serif-4-latin-wght-normal.woff2` | @fontsource-variable/source-serif-4 | 5.3.1 | `sha512-4Rtay22SC4lMvw11r/+9kxANB6P3M0X8s1NudBC2v0J1KU2y3DcMoNcT3lBoZ/CqLirzf+StlO6UlJilyrvaUg==` | `382475f38242c52d42a3e5ff8dc69b5d73f10d0d21e4550b5fe232984688779a` | `LICENSE.source-serif-4` (OFL 1.1) |
| `source-serif-4-latin-ext-wght-normal.woff2` | @fontsource-variable/source-serif-4 | 5.3.1 | as above | `d10ccbbd0dc4ebae2938958dc1f622a53460fe297e9c958564742dd684309c3f` | `LICENSE.source-serif-4` |
| `inter-latin-wght-normal.woff2` | @fontsource-variable/inter | 5.3.0 | `sha512-OupL48va4JNofb97w6NYeF9S7W/kHNKM0Er8Dem5nqi4jeOLrVJDoE8tZEpnMJmtkvNbB1EIPPwHcdkF6b1oUA==` | `3100e775e8616cd2611beecfa23a4263d7037586789b43f035236a2e6fbd4c62` | `LICENSE.inter` (OFL 1.1) |
| `inter-latin-ext-wght-normal.woff2` | @fontsource-variable/inter | 5.3.0 | as above | `34b9c504cab7a73e37b746343a449132e56cf7b5481af2cb81dc74dcff25c956` | `LICENSE.inter` |
| `ibm-plex-mono-latin-400-normal.woff2` | @fontsource/ibm-plex-mono | 5.3.0 | `sha512-eTgnZjZEGk1QtD3ZstF+Vclo2HLAni8YMy34/DxllwZvyz1lR/1RF/xTiAquOBO7MvqBx8D2Ig2WCPMVfdZu7Q==` | `08949f728dc52d528e69b1667d15c89a5686a4ee9a296ff90983985f99c380f7` | `LICENSE.ibm-plex-mono` (OFL 1.1) |
| `ibm-plex-mono-latin-ext-400-normal.woff2` | @fontsource/ibm-plex-mono | 5.3.0 | as above | `6bc0f226a5b7884a8170e3f62c63d7675609d4631bdc5931b5cdab81821f00eb` | `LICENSE.ibm-plex-mono` |
