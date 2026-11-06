# Design notes (frontend)

Target: `docs/reference/reference_board.jpeg` (9 screens). The reference fixes layout, navy sidebar, pastel KPI tiles and table style; everything below fills what it leaves open.

## Tokens (`src/index.css`)
- Navy 950–600 `#0b1336 #121c4b #19265c #22327a #2d3f94` (sidebar, dark surfaces). Paper `#f4f6fb` (page). Ink `#0f1a3d` (text).
- Marker `#fcd34d`: the one accent, used only for evidence highlights and the login underline.
- Type: Bricolage Grotesque (display: page titles, claim IDs, KPI numbers, money) + system sans body. `num` = display face with tabular figures.
- Motion (Carbon durations/easings): `--d-1…6` = 70/110/150/240/400/700 ms; `--ease-enter`, `--ease-exit`, `--ease-standard`, `--ease-expressive`, `--ease-snap`.

## Signature move: evidence markup
- Cited lines get a highlighter sweep (`.hl-box`, scaleX, multiply blend) when a source is opened.
- Photo damage boxes draw themselves (`.mk-rect`, SVG `pathLength=1` stroke-dashoffset), then badges pop.
- While a photo or document is being read, a scan beam runs over it (`.scan-grid` + `.scan-beam`).

## Motion rules
- One orchestrated moment per page (KPI count-up, stage connector fill, markup draw-in, highlighter sweep). Everything else is a response to input.
- `.press` scale 0.97 on :active; never animate from scale 0; exits faster than entrances (`usePresence`, `data-state`).
- Count-up is decorative: the settled text is always the API's exact Decimal string, formatted. No client-side money arithmetic.
- `prefers-reduced-motion` disables all of it. Page transitions are a keyed `.page-enter` (transform), so page-level bars use `sticky`, never `fixed` (see `ActionBar`).

## References
- Carbon motion: https://carbondesignsystem.com/elements/motion/overview/
- Emil Kowalski, practical animation tips: https://emilkowal.ski/ui/7-practical-animation-tips
- Guidewire Jutro app anatomy (insurance workbench structure): https://docs.guidewire.com/jutro/documentation/10.11/jutro-app-anatomy
- Tractable photo-estimate AI (damage-photo UX): https://insuranceaitools.pages.dev/tools/tractable/
