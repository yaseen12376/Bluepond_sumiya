# Design notes (frontend)

Target: `docs/reference/reference_board.jpeg` (9 screens). The reference fixes the layout, the navy sidebar, the pastel KPI tiles and the table style. Everything below fills in what it leaves open.

## Tokens (`src/index.css`)
- **Colour:**
  - Midnight navy 950–600 `#060b1f #0a1230 #0f1a42 #162356 #1f2f6e` for the sidebar and dark surfaces.
  - **Pond blue** `brand-50…900` (500 `#4a76f6`, 600 `#335ce5`) is the one brand accent.
  - Paper `#f5f6fa` (page), ink `#0a1230` (text).
  - Marker `#fcd34d` is used only for evidence highlights and the login underline.
- **Type:** all bundled locally with @fontsource.
  - Geist Variable for UI and display: page titles, claim IDs, KPI numbers and money.
  - Geist Mono for ids and line refs (`.mono-id`).
  - Instrument Serif italic for a few editorial accents (`.serif-accent`: the login headline, empty states, the sidebar motto).
  - `.num` is the display face with tabular figures and tight tracking.
- **Elevation:** `--shadow-card`, `--shadow-raise` and `--shadow-pop` are a hairline, a contact shadow and a soft drop, tinted with the navy ink rather than black.
- **Motion:**
  - Carbon durations `--d-1…6` = 70/110/150/240/400/700 ms.
  - Easings: `--ease-enter`, `--ease-exit`, `--ease-standard`, `--ease-expressive`, `--ease-snap`.
  - Spring approximations `--ease-spring` and `--ease-spring-soft`, written with CSS `linear()`: a small overshoot and no wobble.
- **Surfaces:**
  - `.midnight` sidebar and `.glass` header.
  - `.grain` noise on the brand panel.
  - `.spotlight` cards light up under the cursor. A delegated pointermove listener in `main.tsx` sets `--mx`/`--my`.

## Brand
- The **Pond monogram** (`components/Logo.tsx`, `public/favicon.svg`) is a geometric "b" whose bowl holds water like a level gauge. It sits on a 64-unit grid with one 7-unit stroke.
- `animate` draws the stem, then the bowl, then the water rises. `live` keeps the surface drifting (login page only).

## Signature move: evidence markup
- Cited lines get a highlighter sweep (`.hl-box`, scaleX, multiply blend) when a source is opened.
- Photo damage boxes draw themselves (`.mk-rect`, SVG `pathLength=1` stroke-dashoffset), then their badges pop.
- While a photo or document is being read, a scan beam runs over it (`.scan-grid` + `.scan-beam`).

## Motion rules
- **One orchestrated moment per page:** a KPI count-up, the stage connector fill, the markup draw-in, or the highlighter sweep. Everything else responds to input.
- **Staggered reveals:** `.reveal` with `--i` (via `vars()`).
- **Press and exit:**
  - `.press` scales to 0.97 on `:active`. Never animate from scale 0.
  - Exits are faster than entrances (`usePresence`, `data-state`).
- **Count-up is decorative:** the settled text is always the API's exact Decimal string, formatted. There is no client-side money arithmetic. `Number()` is only for chart geometry such as donut arcs and bar widths.
- **Reduced motion:** `prefers-reduced-motion` disables all of it.
- **Positioning:** page transitions are a keyed `.page-enter`, which uses a transform. So page-level bars use `sticky`, never `fixed` (see `ActionBar`).

## Status colour
- `STATUS_TONE` in `components/ui.tsx` maps a status word to a tone. One word can mean different things in different places: "confirmed" is a confirmed *finding* (red), while a confirmed *payment* is good news.
- Screens with their own lifecycle pass `tone` explicitly. For example, `PAY_TONE` and `APPROVAL_TONE` in `Settlement.tsx` make paid and approved green.
- Money states: unverified is amber, verified green, requested blue, sent indigo, submitted purple, and returned or info-requested orange.

## Layout notes
- **Phone widths:** every multi-column grid container gets `*:min-w-0` (for example `grid gap-4 *:min-w-0 lg:grid-cols-12`).
  - Grid children default to `min-width: auto`. On a phone, the single column then grows to the widest table, `truncate` row or `whitespace-nowrap` label inside it, and the page scrolls sideways.
  - Tables sit in `overflow-x-auto` wrappers and scroll inside their card instead.
- **Panels:** cards that sit in grids of changing width use container queries (`@container` + `@[34rem]:flex-row`) rather than viewport breakpoints. Example: the Financials summary and its leakage donut.
- **Settlement page:**
  - Row 1: the recommendation (7 cols) beside the approvals (5).
  - Row 2: payment (7) beside closure (5).
  - Then full-width exceptions (3 groups) and the history.
- **Errors:** an `ErrorBoundary` around each outlet keeps the shell alive when one screen throws. It offers Reload, and it resets when the section changes.

## References
- Carbon motion: https://carbondesignsystem.com/elements/motion/overview/
- Emil Kowalski, practical animation tips: https://emilkowal.ski/ui/7-practical-animation-tips
- Emil Kowalski, agents with taste: https://emilkowal.ski/ui/agents-with-taste
- Guidewire Jutro app anatomy (insurance workbench structure): https://docs.guidewire.com/jutro/documentation/10.11/jutro-app-anatomy
- Tractable photo-estimate AI (damage-photo UX): https://insuranceaitools.pages.dev/tools/tractable/
