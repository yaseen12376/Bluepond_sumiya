# Design notes (frontend)

Design system v2, 26–27 Nov 2026: **look A, "refined depth"**, a calm light theme with a **Midnight** dark theme.

It answers the note from the client presentation: users were shown too much. Every screen now shows the answer, what needs a decision, and the proof for it. Everything else is folded away. The user also asked that it not look AI-made or generic: no glows, gradient text, sparkle icons or decorative blur.

The 9-screen board in `docs/reference/` still says what each screen is for, but no longer how it looks.

## Rules for every screen

1. **Answer first:** one line on where things stand and the decision it needs.
2. **Only open items in full**, under **Needs you**. Passed checks become one line, for example "Nothing needs you here · 12 checks passed".
3. **One proof chip per statement** (`ProofChip`), with "+N" for more. The chip opens the cited region first, then the page.
4. **The how lives one click down:** model names, confidence, versions and GPU detail go in **How this was found**, **How the AI read this** or **Admin › System**, never on the face of a screen.
5. **Nothing twice:** one claim title, one stage bar, one next step.
6. **At most 4 key figures** a screen (`Figures` / `Figure`).
7. **One count** (calm review, 2 Dec): open, decided and total come from the server (`workflow.stage_counts`). The stage tracker, the page heading ("0 of 12 decided"), the sign-off bar and the Brief's **Open items** all show that number. Never count items in the browser.

## Screen shapes

- **Shell** (`Layout.tsx`):
  - A light sidebar (Home, Claims, New claim, Reports, Admin). It collapses to an icon rail whose tooltips keep the names, and becomes a drawer on a phone.
  - The header holds the title or breadcrumb, ⌘K search (`CommandPalette`) and the AI status chip. The chip says two words ("AI ready", "AI offline", "AI paused"), its popover has one sentence, and any raw error goes in the tooltip. Then the theme switch and the avatar menu.
- **Claim** (`ClaimLayout.tsx`):
  - A compact header: insured, status, priority, then id · loss line · address.
  - The one next step (`NextStep`) and a ⋯ menu: upload, remove, and delete for the super admin.
  - The 8-segment stage bar (`StageTracker`). Waived stages are hatched (`.bar-waived`).
  - Tabs: Brief · Documents · Photos. The AI-steps banner is one slim line (`jobs.tsx`).
- **Stage pages** (`StageScreen.tsx`), in order:
  - title and status;
  - `lead`, one line;
  - up to 4 figures;
  - **Needs you**: the review list (**Calm review list**, below), or the all-clear line. A page without a list still uses `NeedRow` and `NeedBlock`, with its figures after them;
  - **All details**, folded (`scrollToDetails` opens it and scrolls to it);
  - the sign-off bar (`StageControls`): "N of M decided" over a progress line, then the sign-off. The sign-off is the primary button only when nothing is open ("Complete and go to …"); before that it is a quiet "Sign off with N open".
- **Brief** (`Overview.tsx`), in order:
  - Bottom line;
  - Needs your decision: the top insight cards as one review list, grouped by stage (`InsightList` in `insights.tsx`). A card about a single finding is decided right there; any other card links to the page that decides it;
  - key figures;
  - damage photos;
  - Everything else, folded.
- **Photos** (`Photos.tsx`, `PhotoViewer.tsx`):
  - Three groups: Damage (by area), Needs a look, and Context (folded).
  - The viewer shows the verdict, severity and one proof chip, and the caption only when it matters.
  - Its actions are Looks right · No damage here · Edit, then **How the AI read this**.

## Tokens (`src/index.css`)

**Colour comes in two layers:**
1. **Semantic tokens** on `:root`, redefined under `:root[data-theme="dark"]`:

   | Tokens | Role |
   |---|---|
   | `--bg`, `--sf`, `--sf2`, `--sf3` | canvas and surfaces |
   | `--tx`, `--t2`, `--t3` | text |
   | `--bd`, `--bd2` | lines |
   | `--ac`, `--acx`, `--acs`, `--acf` | accent, its solid fill, its soft fill, and text on it |
   | `--am` / `--ams` | needs you (warn) |
   | `--gn` / `--gns` | ok |
   | `--rd` / `--rds` | danger |
   | `--hl` | evidence highlight |

   `@theme inline` turns them into utilities: `bg-canvas`, `bg-surface(-2/-3)`, `text-fg(-2/-3)`, `border-line(-2)`, `text-accent`, `bg-accent-soft`, `bg-accent-solid`, `text-on-accent`, `text-warn`, `bg-warn-soft`, `text-ok`, `text-danger` and so on. New and rewritten screens use these.
2. **The Tailwind palettes the older screens use** (slate, brand, amber, emerald, red and so on) are remapped step by step in Midnight: 50 becomes a deep tinted background and 900 becomes light text. So a class written for the light theme reads correctly in the dark one. `bg-white` becomes the dark surface; `text-white` stays white, because it sits on solid colours.

**Key values:**

| | Light | Midnight |
|---|---|---|
| Canvas | `#f2f4f7` | `#0a0d13` |
| Surface | `#ffffff` | `#121823` |
| Text | `#0c1322` | `#e9edf3` |
| Accent | `#2d5be3` | `#86a0ff` (solid fill `#4f6ef0`) |

Severity of visible damage: minor `#d4a017`, moderate `#e8862a`, severe `#d64533` (`--sev-*`).

**Type:**
- Geist Variable for the UI, display text, money and KPI numbers.
- Geist Mono for ids and line refs (`.mono-id`).
- `.num` and `.tabular` give tabular figures.
- Both fonts are bundled with @fontsource, so nothing loads from the web.

**Elevation ("refined depth"):**
- `--shadow-card`, `--shadow-raise` and `--shadow-pop` each combine a hairline ring, a contact shadow and a soft ambient drop, tinted with the ink, with one light source from above. In Midnight they add a faint inner top highlight instead. No glows.
- `--shadow-btn` gives the one solid action a crisp edge and a lit top. `--shadow-btn2` sets quiet buttons on a hairline.

**Surfaces:**
- `.card`.
- `.glass`, only for the sticky header and the action bar: the page shows through faintly.
- `.tbl` tables: the outer cells line up with the card's padding, and `.tbl-hover` marks the hovered row with an accent edge.

## Theme

- `data-theme` sits on `<html>`. `index.html` sets it before the first paint, from the stored choice (localStorage `pcr-theme`) or else the system's.
- `theme.tsx` provides `useTheme` and `ThemeToggle` (the sun and the moon trade places). The switch cross-fades with a view transition (`.theme-vt`).

## Building blocks

- **`components/ui.tsx`:**
  - Button (primary, secondary, ghost, danger), IconButton, Card, Pill, Tabs, Kpi, Figures and Figure, Amount, Notice, Field, Modal, Drawer, ReasonModal, Toaster, Empty, Avatar.
  - Disclosure (grid rows 0fr → 1fr), Verdict and Tooltip.
  - Menu: a popover, not portalled, shifted back inside the viewport when it would spill over an edge.
- **`components/Evidence.tsx`:** `ProofChip` and `SourceButton` open the proof panel. The panel shows the cited region first, then the page with its highlight, the cited text, and How this was found.
- **`components/motion.tsx`:** `usePresence`, `CountUp`, `Skeleton`, `Ring`, `Donut`, `BarList`, `vars()` and `useHotkey`.
- **`components/StageScreen.tsx`:** `StageScreen`, `NeedRow`, `NeedBlock` and `OutOf`.
- **`components/reviewlist/`:** `ReviewList` and its view models (`model.ts`), below.

## Calm review list (`components/reviewlist/`)

Calm review, 1–2 Dec 2026. Every stage's review is one column of one-line rows. A page builds view models from its own data (an adapter, such as `findingRow`, `genericRow` or `readingsGroup`), and `ReviewList` draws them.

- **Row** (`ReviewRowVM`): a dot for the tone, a short name, one muted line on why it is here, the server's amount, then ✓ ✕ ⋯ and a chevron. A row opens in place, one at a time, showing the proof (`panel`), the labelled decisions, and **How this was found** (`how`, folded).
  - `finding` decides through the finding endpoints. `own` is for a row decided some other way (an inventory item, a payment to verify), and `own.more` holds its further decisions. A row with neither gets no decide buttons, so permissions can differ row by row within one list.
  - `promote` lifts a decision out of ⋯ onto its own button (a missing document: Waive). `go` turns the row into a link to the page that decides it (a document's readings).
  - `deduct` offers **Accept and deduct**, on estimate findings only (`settlesFromEstimate`: EST.*, except the totals reconciliation), because those are the only findings the settlement deducts. Accepting an invoice finding confirms its leakage; it never changes the net.
- **Group** (`ReviewGroupVM`): a plain label (group decisions quote it), the facts every row shares said once, and the server's total.
  - **Accept all** / **Reject all** appear only when every row is the same kind of finding (`bulk`). The confirm names the scope, and it says "Nothing is deducted" whenever a row could deduct.
  - A row that holds several items says so in the header (`openLabel`, such as "3 to check").
- **Decisions:**
  - Accept takes one click and no reason; every other decision asks for one.
  - The toast offers Undo for 10 s. Its countdown stops while the pointer or the focus is on it.
  - Undo is a second audited change. The server refuses it (409) when someone has changed the item since.
  - Once the toast is gone, **Reopen** on the decided row does the same. A group decision has one Undo for the whole group.
- **Keys:** J and K move, O opens, A accepts, R rejects, I asks for information, U reopens, and N jumps to the next open item.
  - They stay inside the list, and they are off while a dialog or menu is open (`plainKey`).
  - When a group's last open row is decided, the group's heading takes the focus, so focus never drops to the page.
- **Deep links:** `?item=<row key>` or `#<anchor>` opens a row, scrolled to and outlined. The Brief's cards and the findings on the Photos page link this way.
- **Width:** a row responds to its container, not the window (`@container`; `@xl` is 36 rem). At 36 rem and wider a row is one line. Narrower (the Brief's drawer, a phone) it takes two lines, and on a phone its buttons keep 44 px tap targets.
- **Waiting** (`WaitingVM`): a notice that is not a decision, such as a report not filed yet. It has no buttons and no count.
- **Long tables fold:** a long "What changed" table on the estimate (`ChangesOnly`) opens showing the 10 changes that matter most (increases with no new evidence first, then the largest effect), with "Show all N" below.

## Brand

- The **Pond monogram** (`components/Logo.tsx`, `public/favicon.svg`) is a geometric "b" whose bowl holds water like a level gauge. It sits on a 64-unit grid with one 7-unit stroke.
- `animate` draws the stem, then the bowl, then the water rises, once each time the page loads (sign-in and the sidebar). `live` keeps the surface drifting (login page only).

## Motion

CSS and React's `<ViewTransition>`; no animation library.

- **Tokens:**
  - Carbon durations `--d-1…6` = 70/110/150/240/400/700 ms.
  - Easings `--ease-enter`, `-exit`, `-standard`, `-expressive`, `-snap` and `-out-soft`.
  - Springs `--ease-spring` and `--ease-spring-soft`, written with `linear()`: a small overshoot and no wobble.
- **One orchestrated moment per page:** a count-up, the stage bar's fill, boxes drawing, or the highlighter sweep. Everything else responds to input.
- **Staggered rise:** `.reveal` with `--i` (via `vars()`), 45 ms a step.
- **Press and exit:**
  - `.press` scales to 0.97 on `:active`. Never animate from scale 0.
  - Exits are faster than entrances (`usePresence`, `data-state`).
- **Evidence:**
  - Cited lines get a highlighter sweep and a pulse (`.hl-box`).
  - Photo boxes draw themselves (`.mk-rect`); boxes the checks could not confirm are dashed (`.mk-rect-unsure`).
  - The sidebar's active pill glides (`.glide`).
- **Photo morph:** a shared-element morph runs from a photo's thumbnail to the viewer (`::view-transition-group(.morph)`).
- **Count-up is decorative:** the settled text is always the API's exact Decimal string, formatted. There is no client-side money arithmetic. `Number()` is only for geometry such as donut arcs and bar widths.
- **Reduced motion:** `prefers-reduced-motion` turns all of it off, view transitions included.
- **Positioning:** page transitions use a transform, so page-level bars are `sticky`, never `fixed`.

## Status colour

- `STATUS_TONE` in `components/ui.tsx` maps a status word to a tone. One word can mean different things in different places: "confirmed" is a confirmed *finding* (red), while a confirmed *payment* is good news.
- Screens with their own lifecycle pass `tone` explicitly. For example, `PAY_TONE` and `APPROVAL_TONE` in `Settlement.tsx` make paid and approved green.
- **Needs you is amber** everywhere: the sidebar badge, list dots, the Needs you blocks.

## Layout notes

- **Phone width (390 px):**
  - The sidebar becomes a drawer.
  - Every multi-column grid container gets `*:min-w-0`, so one wide row can't widen the page.
  - Secondary table columns hide below `sm` and fold into the first cell (`max-sm:hidden` on the column, a `sm:hidden` line in the cell). Examples: Admin's users and danger zone, the Documents list.
  - Row actions fold into a ⋯ menu (Documents).
  - Long file names break after `_`, `.` and `-` (`<wbr>`).
- **Tables:**
  - Tables sit in `overflow-x-auto` wrappers.
  - `.tbl` cells are `align-top`; tables of one-line rows add `[&_td]:align-middle`.
  - **Stacked rows on phones** (`.tbl-stack`, the field review table `FieldTable`): below 768 px each row is a wrapping flex line. The label and its status take the first line, the value with its reasons the next, then confidence, Source and the review actions share the last. When that last line is too wide (at 360 px: "2 values" beside a Source on two-digit pages, or most corrected rows, which carry four buttons), the review actions take a line of their own, right-aligned; nothing scrolls sideways. The needs-review dot is left out on phones, where the status pill shares its line. The value cell is `wrap-anywhere`, because reasons quote printed values (an e-mail, a URL) verbatim. Under a flush Card header the first row drops its top line, so the header's line isn't doubled. The cells place themselves with `max-md:` classes. The same cells serve both layouts, so nothing remounts when a phone turns: a half-typed correction stays open.
- **Touch targets:** on phones every control in a stacked row can be tapped across at least 44 × 44 px (WCAG 2.5.5). The review actions are one group of 44 px buttons; Source and Use this are drawn 36 px tall and get the rest from `hit-44` (`index.css`), an invisible centred `::after`. Keep 8 px between two `hit-44` controls so their tap areas never overlap.
- **Popovers:** a card that holds a menu must not clip it (no `overflow-hidden`). It raises itself while the menu is open (`has-[[aria-expanded=true]]:z-10`).
- **Errors:** an `ErrorBoundary` around each outlet keeps the shell alive when one screen throws. It offers Reload, and it resets when the section changes.

## Accessibility

- Every icon-only control has a name. Where a control shows a label, its accessible name starts with that label (WCAG 2.5.3), for example the logo link "BluePond.ai home".
- Focus shows a 2 px accent outline; inputs get the `--focus` ring.
- On 27 Nov a DOM sweep of the settlement page, with the sidebar open and as a rail, found no unnamed controls.

## References

- SAP Fiori, explainable AI (answer first, explanation on demand): https://www.sap.com/design-system/fiori-design-web/v1-151/foundations/ai-and-joule-design/guidelines/explainable-ai-building-explanations
- Progressive disclosure for transparency (Springer & Whittaker): https://arxiv.org/abs/1811.02164
- Calm density in the style of Linear: https://www.saasui.design/b2b-saas-ui-design
- Carbon motion: https://carbondesignsystem.com/elements/motion/overview/
- Emil Kowalski, practical animation tips: https://emilkowal.ski/ui/7-practical-animation-tips
- Guidewire Jutro app anatomy (insurance workbench structure): https://docs.guidewire.com/jutro/documentation/10.11/jutro-app-anatomy
- **Calm review list (1–2 Dec):**
  - NN/g on confirmation dialogs (Undo beats a confirm; confirm only the group case): https://www.nngroup.com/articles/confirmation-dialog/
  - WCAG 2.2.1 Timing Adjustable (the Undo countdown pauses): https://www.w3.org/WAI/WCAG22/Understanding/timing-adjustable.html
  - Shopify on bulk actions (the confirm names the real scope): https://shopify.dev/docs/apps/build/app-home/migrate-from-polaris-react/select-all-actions
  - Carbon data table, batch actions: https://carbondesignsystem.com/components/data-table/usage/
  - Linear triage (accept and decline from the keyboard): https://linear.app/docs/triage
  - WAI-ARIA disclosure pattern (rows that open in place): https://www.w3.org/WAI/ARIA/apg/patterns/disclosure/
  - NN/g on accordion icons (the chevron): https://www.nngroup.com/articles/accordion-icons/
  - MDN on live regions (decisions announced politely): https://developer.mozilla.org/en-US/docs/Web/Accessibility/ARIA/ARIA_live_regions
  - Focus after a change (University of Arizona): https://accessibility.arizona.edu/web-apps/focus-management
  - WCAG 2.5.8 Target Size: https://www.w3.org/WAI/WCAG22/Understanding/target-size-minimum.html
