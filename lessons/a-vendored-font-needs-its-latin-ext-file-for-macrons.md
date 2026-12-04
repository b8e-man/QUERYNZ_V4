A font vendored for a New Zealand page needs its latin-ext file as well as latin: the macrons of Māori names (ā ē ī ō ū) are outside the latin subset and would fall back to another face mid-word.
area: board, panoptic, static, fonts, maori, theme

Why: Panoptic's Civic theme (5 December 2026) took Source Serif 4, Inter and IBM Plex Mono from the Fontsource packages, which split each face into subsets by unicode range. The latin file covers U+0000-00FF; ā (U+0101) and the other macron vowels are in latin-ext. With latin alone, "Ngāi Tahu" or "Te Pāti Māori" would draw the macron letter in the browser's fallback face.

How to apply: vendor latin and latin-ext together and declare each with the package's own unicode-range, so the browser fetches latin-ext only on a page that has such a letter. The board's static folder takes a file only with its package, version, tarball integrity and file hash recorded in static/README.md.
