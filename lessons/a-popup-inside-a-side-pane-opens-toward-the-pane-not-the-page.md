A pop-up inside a side pane must open toward the pane's inside edge, and its inputs must name their own colours, or it is clipped and dark.
area: products/board/panoptic theme, details/summary controls, forms inside the inspector
paid-for-by: 2026-12-05, integrator, the multiple-watchlists Watch control

The Watch control's list, anchored right:0, opened leftwards past the inspector's left edge, which clips (overflow on
the pane). The same control at a page's right edge (the watchlist page) must open leftwards, so anchor by where it
sits, not once for all. And a new text box or button inside the civic theme took the board's dark default: give
background and color from the theme's tokens (var(--paper), var(--ink)) every time. Check by screenshot with the
<details> forced open (sed `<details` to `<details open` in the fetched page, a <base href> to the board).
