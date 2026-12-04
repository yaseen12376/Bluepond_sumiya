# Porting a React screen to Angular (frontend/ → frontend-ng/)

The Angular app is a one-for-one port of `frontend/src` (React 19). The FastAPI server, the pipeline and the API do not
change. Parity means: the same DOM structure and Tailwind classes, the same texts, the same behaviour (keys, focus,
toasts, query keys), checked by screenshots against React at 1440 and 390 wide, light and dark (`scripts/parity.py`).

**Read first:** `API_INDEX.md` (generated: every ported component's selector, inputs, outputs and slots; regenerate with
`backend/.venv/Scripts/python -I frontend-ng/scripts/api_index.py > frontend-ng/API_INDEX.md`). Reuse what is there;
never re-create a primitive.

## Toolchain (Windows laptop, shared with other sessions)

- Angular 22.3 needs Node ≥ 24.15. A portable Node lives in `frontend-ng/.node/node-v24.23.0-win-x64` (git-ignored).
  Run every npm, npx, ng and vitest command with it first on PATH, from `frontend-ng/`, in Git Bash:
  `export PATH="$PWD/.node/node-v24.23.0-win-x64:$PATH" && npm run -s typecheck`
  Never change the system PATH or the system Node 24.12 (React's build uses it).
- Three checks must pass after every file you finish: `npm run -s typecheck` (tsc: TypeScript only, it does NOT read
  templates), `npm run -s typecheck:ng` (the Angular compiler with strict templates, ~10 s: bindings, inputs, unknown
  elements) and `npm run -s check:imports` (directives a template uses but its component does not import: `slot=`,
  `uiButton`, `uiAutofocus`, `lucideX`… Angular accepts these plain attributes silently and renders wrong, e.g. a dialog
  without its footer). `npm run -s check:calls` lists API endpoints, query-key words and toast texts that differ
  from the React file (it should print 0). `npm run -s check:spaces`, `check:breaks`, `check:slots`, `check:gaps` and
  `check:wrappers` catch the template traps listed under "Silent template traps" below (each should print 0). `npm test` runs Vitest (node environment, no
  DOM: test pure functions and services only). `ng build` writes to `frontend-ng/dist` only.
- Never touch `frontend/` (React stays the live UI), `backend/`, `backend/static` or port 8000. The dev server
  (`ng serve` on 127.0.0.1:4206, proxying `/api` and `/files` to the parity sandbox on :8006) is already running and
  rebuilds on save; don't start another one.
- `src/app/lib/` holds verbatim copies of React's framework-free files (`types.ts`, `types/*`, `format.ts`, `api.ts`,
  `stages.ts`, `docTypes.ts`, `index.css`, `components/estimate/names.ts`), copied by `scripts/sync-shared.mjs`
  (`npm run check:shared` reports drift). **Never edit them;** import from them.

## File layout

Mirror React's paths and names: `frontend/src/components/review.tsx` → `src/app/components/review.ts`,
`pages/claim/Estimate.tsx` → `src/app/pages/claim/Estimate.ts`, `components/estimate/AllLines.tsx` →
`src/app/components/estimate/AllLines.ts`. One `.ts` file per React file, inline templates, no separate `.html`/`.css`.
Start each file with a comment naming its React source. React's `useX` hooks are `injectX` functions in the same file
(or in `hooks.ts` / `queries/*.ts`, already ported).

## Components

- Standalone components, signals, zoneless (`ChangeDetectionStrategy` is irrelevant: everything is signals). Inputs
  `input()` / `input.required()`, outputs `output()`, two-way `model()` only where React had value + onChange.
  `booleanAttribute` transform for boolean flags (`<x compact>`).
- Control flow `@if / @for (…; track …) / @switch / @let`. Never `*ngIf`. `@for` needs a stable `track` (the React key).
- React `useState` → `signal`; `useMemo` → `computed`; `useEffect` → `effect` (or `afterRenderEffect` for DOM
  measuring, `afterNextRender` once); `useRef` to a DOM node → `viewChild<ElementRef>("name")`; context → a service
  (see "Claim pages").
- Event handlers: `(click)="act()"`. Form fields bind by hand like React: `[value]="v()" (input)="v.set($any($event.target).value)"`;
  `(submit)="$event.preventDefault(); save()"` on forms. No FormsModule.
- **Selector rule (host = React's root).** The component's host element *is* React's root element:
  - a semantic or interactive root → attribute selector on that tag: `button[uiButton]`, `section[uiCard]`,
    `nav[uiStageTracker]`, `li[uiHolderRow]`, `tr[uiFindingRow]`; React's root classes go in `host: { class: "…" }`.
  - a plain `<div>` root → element selector (`ui-name` for shared components, `app-name` for pages) with React's root
    classes plus `block` (or `flex`/`grid` as React had) as host classes.
  - **contents host:** when React's root differs by branch, or the component may render nothing, use an element
    selector with `host: { class: "contents" }` and render the real root(s) inside the template. React's `className`
    prop on such a component becomes an input aimed at the real root (`btnClass`, `boxClass`).
  - Host `class:` must be a string literal (concatenated literals are fine). A dynamic class list is
    `host: { "[class]": "cls()" }` with `cls = computed(() => cx(...))`.
  - A component with a `title` input on a visible host adds `"[attr.title]": "null"` to its host (Angular also writes a
    static `title="…"` to the DOM, which would show a native tooltip).
- **Slots** (React props that take nodes: `title={…}`, `actions={…}`, `icon={…}`): the caller marks content
  `slot="name"` (on an element or `<ng-container slot="name">`), the component projects
  `<ng-content select="[slot=name]" />` and checks `s.has("name")` to render a wrapper only when filled:
  `private readonly slotEls = contentChildren(Slot); protected readonly s = slotSet(this.slotEls);`.
  The `Slot` directive must be in the *caller's* imports (it is in `UI`). Signal queries (`contentChildren`,
  `viewChild` …) must be a field's own initializer (NG8110). A render prop (`render={(x) => …}`) is a
  `TemplateRef` input rendered with `ngTemplateOutlet` and a context.
- Optional attributes: `[attr.aria-label]="x ?? null"` (null removes it). Styles: `[style.--i]="i"`,
  `[style.width.%]="pct"`, `[style]="obj"`. React `vars({"--i": 0})` → `[style.--i]="0"` or `style="--i: 0"`.
- `{{` followed by `{` breaks the template parser: write `{{ x }}` with spaces and never put an object literal in an
  interpolation.
- React `breakable(name)` → `@for (p of breakParts(name); track $index) { @if ($index) {<wbr />} {{ p }} }`.
- Spinner → `<svg lucideLoaderCircle class="size-4 animate-spin text-accent"></svg>`. React's ErrorBoundary has no
  twin; show query errors with `<ui-error-box [error]="q.error()" />` as React does.

- React `autoFocus` → `uiAutofocus` (or `[uiAutofocus]="cond"`). It focuses each time the element joins the page, so
  it works inside `ui-modal` / `ui-drawer` bodies (created with the page, attached when opened); no focus timers.

## Silent template traps (the compiler says nothing)

Each of these compiled cleanly, passed `typecheck:ng`, and showed up only as a screenshot difference. The checks in the
last column find them; run them after every file.

| Trap | What you see | Write it this way | Check |
|---|---|---|---|
| A directive the template uses but the component does not import (`slot=`, `uiButton`, `lucideX`) | Plain attribute, no behaviour: a dialog without its footer, an icon that is not drawn | Import it (most are in `UI`) | `check:imports` |
| A required input read in a field initializer (React `useState(props.x)`) | Runtime error NG0950, the component does not render | `linkedSignal(() => this.x()[0])`: starts from the input and resets when it changes, like React's state plus its effect | — (runtime) |
| Spaces between tags on one line: `</b> <i>` | Angular drops whitespace-only text, so "$627.97under review" | `</b>&ngsp;<i>` (or `{{ " " }}`) | `check:spaces` (`--fix` rewrites them) |
| The mirror case: text, a line break, then an element (`{{ n }}⏎<span>`) | JSX drops a line break between `{n}` and the next element; Angular collapses it to one space, so "0 0% of claims" where React shows "00% of claims" (Leadership), and the settlement letter's date sat a space further right | Keep them on one line as React has them: `{{ n }}@if (…) {<span>…</span>}` | `check:breaks` (text, a line break, then an element with a left margin, or the mirror; a flex or grid parent drops the space itself and is skipped) |
| A wrapper element around `<ng-content>` in a flex component, where React put its children straight into the flex row | An icon and its words, or a count and its label, sit a 3 px space apart instead of the 6 px `gap`; copied text breaks a table row after the pill (the wrapper is a block-level flex item, and innerText puts line breaks around those) | Give the wrapper `class="contents"`, as the pill's `pill-own` has: its content then sits in the row as React's did | `check:wrappers` (a wrapper whose classes React also has is React's own, and passes) |
| A `slot="x"` element two blocks deep under its host, or sharing its block with another node | Lands in the default slot (or nowhere): empty key figures, a missing "2 checks blocking" | One `@if … @else if` chain directly under the host, exactly one element per branch | `check:slots` |
| The same `<ng-content select>` twice in one component (say one per `@if` branch) | Only the first placeholder ever gets the content: the stage bar lost its status line on every stage page | `<ng-template #x><ng-content select="…" /></ng-template>` once, then `<ng-container [ngTemplateOutlet]="x" />` in each branch | `check:slots` |
| A `display: contents` host, or a hidden dialog host, inside a `space-y-*` list | Tailwind's `space-y` puts a bottom margin on every child but the last. A contents host takes it but has no box to show it (the Overview's "Needs your decision" sat 20 px too high); a hidden host at the end gives the visible last child an extra gap | `src/styles.css` hands a contents host's list margin on to what it renders. Not covered: a host with several roots that can end the list (give its roots the gap: `ui-gpu-notices gap="mb-3.5"`). Put hidden dialog hosts first in a spaced list | `check:gaps` |
| A component that renders nothing (React's `return null`) at the end of a `space-y`, `space-x` or `divide-*` list | Its empty contents host is still the list's last child, so the card before it keeps a gap or a divider React does not draw: the first adjuster report ended 16 px low | Nothing to write: `src/styles.css` treats a child followed only by empty contents hosts as the list's end | parity (handled by CSS) |
| A child-combinator chain in React's `index.css` that a host now interrupts (`.card > header + div > .overflow-x-auto:first-child > .tbl-stack …`) | The rule never matches: every flush field table on a phone drew a second line under its card header (Initial Review › FNOL: 1 px) | Copy the rule into `src/styles.css`, same layer and media query, with `.contents:first-child >` allowed where the host sits | parity (pixel row compare) |

Dev-only console noise: `AbortError: Transition was skipped`. `core/transitions.ts` skips the view transition on purpose
when the section does not change (a claim's tabs), and Angular's router logs every skipped transition with
`console.error` while `ngDevMode` is on. `ng serve` shows it; the built app (`ng build`) logs nothing.

## Icons (@lucide/angular 1.86)

- Static: import the icon component and write `<svg lucideFileSearch class="size-4" aria-hidden="true"></svg>`
  (inputs `class`, `strokeWidth`, `title`). Dynamic (an icon in data, a menu item's icon):
  `<svg [lucideIcon]="item.icon" class="size-4"></svg>` with `LucideDynamicIcon` imported; the value is the icon
  component class (`LucideListChecks`), typed `LucideIconInput`.
- Names follow lucide 1.x. React files alias old names (`TriangleExclamationPoint as TriangleAlert`): port to the real
  name. Map: History → `LucideRotateCcwClock`, Trash2 → `LucideTrash`, TriangleAlert → `LucideTriangleExclamationPoint`,
  Unlock → `LucideLockOpen`, CircleAlert → `LucideCircleExclamationPoint`, ShieldAlert → `LucideShieldExclamationPoint`,
  FileQuestion → `LucideFileQuestionMark`, CircleHelp → `LucideCircleQuestionMark`, Filter → `LucideFunnel`,
  ImageIcon → `LucideImage`, Building2 → `LucideBuilding`, FilePlus2 → `LucideFilePlus`. If unsure, grep
  `node_modules/@lucide/angular/fesm2022/*.mjs` for `class Lucide<Name>`.
- An SVG-host component (`svg[uiX]`) writes its children with the `svg:` prefix (`<svg:circle>`).

## Data (TanStack Query, same keys as React)

- `injectQuery(() => ({ queryKey: [...], queryFn: () => api.get<T>(url), ... }))`, `injectMutation(() => ({ ... }))`,
  `inject(QueryClient)` for invalidation. Read results as signals: `q.data()`, `q.isPending()`, `q.error()`,
  `m.mutate(v)`, `m.isPending()`, `m.variables()`. The options function re-runs when a signal it reads changes (the id).
- React `useX(claimId)` is `injectX(() => claimId)` — a getter, so a page that stays mounted while `:id` changes
  follows it. Call `inject*` only in field initializers or the constructor.
- A mutation's `onSuccess`/`onError` params must use the exact vars type of `mutationFn` (declare a shared type).
- Toasts: `toast(text, kind, { action })` and `errText(e)` from `core/toast.ts`, same texts as React.
- **Money:** no arithmetic in the browser. The API sends exact strings; `Number()` only for chart geometry and the
  decorative count-up. Format with the `lib/format.ts` helpers React uses.

## Shell services and helpers (already ported)

- Auth: `inject(Auth)` → `auth.can("perm")`, `auth.user()`; `injectUser()` (a signal, signed in). Theme:
  `inject(Theme)`. Navigation state: `core/navstate.ts` (`listHref()`, `pushRecent`, `setWorkList` …).
- Router: `RouterLink` with `[routerLink]` + `[queryParams]`; `inject(Router).navigateByUrl(url)`; current path / search
  as signals: `injectPath()`, `injectSearch()`, `injectUrl()` (`core/router.ts`). Route params: the route binds them
  as inputs (`withComponentInputBinding`), e.g. `readonly id = input.required<string>()` on a routed page; a child
  component reads them from its parent instead.
- Motion: `presence(open, exitMs)` → `{ mounted, state }` for exit animations; `hotkey(match, handler, enabled?)`;
  `listen(type, fn)`; `prefersReducedMotion()` (`core/motion.ts`). The CSS classes (`reveal`, `anim-fade`, `page-enter`,
  `press`, `ov-*`) come from `lib/index.css`, unchanged.
- Overlays: never place a popup inside a card. Menus, tooltips, popovers, modals and drawers float in the CDK overlay
  (`core/overlay.ts`: `openLayer`, `openAnchored`) — use `ui-menu`, `span[uiTooltip]`, `ui-modal`, `ui-drawer`,
  `ui-reason-modal`. Their z-indexes match React (modal 70, menu 75, toasts 90, tooltip 95). An overlay template's
  components can `inject()` services provided above the component that declares the template.

## Claim pages

- `pages/claim/ClaimLayout.ts` provides, per claim: `ClaimContext` (`pages/claim/claim-context.ts`) and `Evidence`
  (`components/Evidence.ts`). In a page under it: `protected readonly claim = injectClaim();` (a
  `Signal<ClaimDetail>`, React `useClaim()`), `injectShowAllInsights()` (React `useShowAllInsights()`), and
  `injectEvidence()` (React `useEvidence()`), all as field initializers.
- Proof buttons: `<ui-source-button [refs]="r" [documentId]="d" title="…" [value]="v" />` and
  `<ui-proof-chip [refs]="r" … />` (React `SourceButton` / `ProofChip`).

## Ownership while several sessions port at once

- Edit only the files your brief gives you. `ui/*`, `core/*`, `hooks.ts`, `queries/*`, `lib/*`, `app.routes.ts` and the
  already-ported components belong to the lead session: if one needs a change, don't edit it — put a small local
  helper in your own file, and list the wanted change (file, what, why) in your report.
- Routes already point at every page file (a page not yet ported is a stub saying so); replacing the stub with the port
  is all a page needs. Keep the exported class name the stub has.
- Every file you finish must typecheck; never leave the tree failing (the dev server and other porters share it).

## Parity (lead session)

`scripts/parity.py gen <run> --plan scripts/plans/<page>.json`, then `scripts/pw_run.mjs .parity/<run>/run.js` (a
private headless Chrome; never the shared Playwright MCP browser), then `parity.py diff <run>` for the table and
`parity.py crop` to look at a spot. A plan lists signed-out and signed-in routes, each with optional steps (click,
press, fill, hover, wait) for menus, drawers, modals and decisions. `parity_summary.py <run>…` prints one row per page.

The plans in `scripts/plans/`: `shell` (sign-in, 404, menus, palette, shortcuts, rail, drawer, theme), `claim-header` and
`claim-header2` (header, claim menu, remove dialog, insights drawer), `claim-pages` (every claim tab on the demo claim,
the Lens, the document views), `estimate-tabs` (each Estimate tab by its `?tab=` address, Rooms included), `claim2`
(CLM-78500: photos, two adjuster reports, every Adjuster tab), `rest-pages` (Leadership, Intake, Adjuster, Estimate,
Settlement), `actions` (a review row, a settlement fold, a Leadership tab), `lists` (Workbench, Audit Trail), `admin`
(as the super admin), `tabs-a` (Adjuster › Reports and an earlier report, Supporting's five tabs, both claims), `tabs-b`
(Initial Review's seven sections on both claims, Leadership's other tabs), and two small re-checks: `final-fixes` (pills,
the settlement letter, Documents after a scroll) and `lens-recheck` (the source viewer after 4 s). Folded
sections open by address where the page allows it (`?tab=…` opens "All details"): a click step on something folded
times out on both sides and the shot shows the page unchanged. Steps never confirm anything that changes data. Don't
save files under `src/` during a run: the dev server reloads the page mid-shot. Thumbnails are `loading="lazy"` on both
sides, so a full-page shot can catch one side's below-the-fold images still grey: scroll first (`press End`, wait,
`press Home`), as `final-fixes` does for Documents.
